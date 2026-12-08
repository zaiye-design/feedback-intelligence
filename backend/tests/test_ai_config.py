"""Stage 3.5: web-managed model configuration.

Covers encrypted storage, non-leaking responses, priority over environment
variables, dynamic provider resolution and connection test persistence.
"""

from __future__ import annotations

import time

from app.config import Settings, get_settings
from app.llm.base import LLMTimeout
from app.llm.openai_compat import OpenAICompatibleProvider
from app.llm.schema import ConnectionResult
from app.models import AIProviderConfig
from app.services.ai_config import (
    build_provider_from_session,
    resolve_effective_config,
)
from tests.stage2_helpers import seed_feedback

SECRET = "sk-test-secret-1234567890"

SAVE_PAYLOAD = {
    "provider": "openai_compat",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-flash",
    "api_key": SECRET,
    "timeout_seconds": 45,
    "max_retries": 1,
}


def _save(client, **overrides):
    payload = {**SAVE_PAYLOAD, **overrides}
    response = client.put("/api/ai/config", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_save_encrypts_key_and_masks_response(client, db_session):
    body = _save(client)
    assert body["source"] == "database"
    assert body["configured"] is True
    assert body["model"] == "deepseek-flash"
    assert body["has_api_key"] is True
    assert body["api_key_masked"] == "sk-t***7890"
    assert "storage" in body

    row = db_session.query(AIProviderConfig).one()
    assert row.encrypted_api_key != SECRET
    assert SECRET not in row.encrypted_api_key
    assert row.key_scheme in {"dpapi", "fernet"}
    assert row.key_masked == "sk-t***7890"


def test_get_config_never_returns_full_key(client):
    _save(client)
    response = client.get("/api/ai/config")
    assert response.status_code == 200
    assert SECRET not in response.text
    body = response.json()
    assert body["has_api_key"] is True
    assert body["api_key_masked"].endswith("7890")


def test_update_keeps_existing_key_when_blank(client, db_session):
    _save(client)
    before = db_session.query(AIProviderConfig).one().encrypted_api_key
    body = _save(client, api_key=None, model="deepseek-chat")
    assert body["model"] == "deepseek-chat"
    assert body["has_api_key"] is True
    after = db_session.query(AIProviderConfig).one().encrypted_api_key
    assert after == before


def test_changing_model_marks_test_result_stale(client, db_session, monkeypatch):
    _save(client)

    monkeypatch.setattr(
        OpenAICompatibleProvider,
        "test_connection",
        lambda self: ConnectionResult(
            ok=True, latency_ms=12, model=self.model, provider="openai_compat",
            message="连接成功",
        ),
    )
    tested = client.post("/api/ai/test-connection")
    assert tested.status_code == 200
    assert tested.json()["ok"] is True
    assert client.get("/api/ai/config").json()["last_test_stale"] is False

    body = _save(client, model="deepseek-reasoner")
    assert body["last_test_ok"] is True
    assert body["last_test_stale"] is True
    assert body["last_test_message"] == "连接成功"


def test_clear_config_removes_row_and_falls_back(client, db_session):
    _save(client)
    response = client.delete("/api/ai/config")
    assert response.status_code == 200
    body = response.json()
    assert body["has_api_key"] is False
    assert body["source"] in {"none", "mock", "environment"}
    assert db_session.query(AIProviderConfig).count() == 0


def test_database_config_wins_over_environment(client, db_session):
    _save(client, model="deepseek-flash")
    settings = Settings(
        llm_provider="openai_compat",
        llm_base_url="https://env.example.com/v1",
        llm_api_key="env-key",
        llm_model="env-model",
    )
    effective = resolve_effective_config(db_session, settings)
    assert effective.source == "database"
    assert effective.model == "deepseek-flash"
    assert effective.base_url == "https://api.deepseek.com"
    assert effective.api_key == SECRET


def test_environment_fallback_when_no_db_config(db_session):
    settings = Settings(
        llm_provider="openai_compat",
        llm_base_url="https://env.example.com/v1",
        llm_api_key="env-key",
        llm_model="env-model",
    )
    effective = resolve_effective_config(db_session, settings)
    assert effective.source == "environment"
    assert effective.model == "env-model"
    assert effective.api_key == "env-key"

    mock = resolve_effective_config(db_session, Settings(llm_provider="mock"))
    assert mock.source == "mock"
    assert mock.is_mock is True
    assert mock.configured is True


def test_build_provider_uses_saved_config(client, db_session):
    _save(client)
    provider = build_provider_from_session(db_session)
    assert provider.model == "deepseek-flash"
    assert provider.base_url.rstrip("/") == "https://api.deepseek.com"
    assert provider._api_key == SECRET
    assert provider.is_mock is False


def test_provider_switch_without_restart(client, db_session, monkeypatch):
    """Saving a config changes the provider the very next request resolves."""
    _save(client, base_url="https://api.deepseek.com", model="deepseek-flash")
    first = build_provider_from_session(db_session)
    _save(client, model="deepseek-chat")
    second = build_provider_from_session(db_session)
    assert first.model == "deepseek-flash"
    assert second.model == "deepseek-chat"


def test_connection_test_persists_result(client, db_session, monkeypatch):
    _save(client)
    monkeypatch.setattr(
        OpenAICompatibleProvider,
        "test_connection",
        lambda self: ConnectionResult(
            ok=True, latency_ms=88, model=self.model, provider="openai_compat",
            message="连接成功",
        ),
    )
    body = client.post("/api/ai/test-connection").json()
    assert body["ok"] is True
    assert body["model"] == "deepseek-flash"
    assert body["latency_ms"] == 88
    assert body["tested_at"]

    row = db_session.query(AIProviderConfig).one()
    assert row.last_test_ok is True
    assert row.last_test_latency_ms == 88
    assert row.last_test_model == "deepseek-flash"
    assert SECRET not in (row.last_test_message or "")


def test_connection_failure_message_does_not_leak_key(client, monkeypatch):
    _save(client)

    def failing(self):
        raise LLMTimeout("请求超时，请检查网络或接口地址")

    monkeypatch.setattr(OpenAICompatibleProvider, "test_connection", failing)
    response = client.post("/api/ai/test-connection")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["error_code"] == "llm_timeout"
    assert SECRET not in response.text


def test_connection_without_config_reports_unconfigured(client):
    body = client.post("/api/ai/test-connection").json()
    assert body["ok"] is False
    assert body["error_code"] == "llm_not_configured"
    assert "设置" in body["message"]


def test_validation_rules(client):
    assert client.put("/api/ai/config", json={**SAVE_PAYLOAD, "base_url": "ftp://x"}).status_code == 422
    assert client.put("/api/ai/config", json={**SAVE_PAYLOAD, "model": "  "}).status_code == 422
    assert client.put("/api/ai/config", json={**SAVE_PAYLOAD, "timeout_seconds": 0}).status_code == 422
    assert client.put("/api/ai/config", json={**SAVE_PAYLOAD, "max_retries": 9}).status_code == 422


def test_analysis_uses_saved_db_config(client, db_session):
    """A run started after saving uses the DB config, not Mock/env."""
    feedback = seed_feedback(db_session, 990001, title="连接失败", body="Ollama 连接失败")
    db_session.commit()
    _save(client, base_url="http://127.0.0.1:9/v1", model="deepseek-flash", max_retries=0,
          timeout_seconds=2)

    started = client.post(f"/api/feedback/{feedback.id}/analyze")
    assert started.status_code == 202, started.text
    run_id = started.json()["id"]

    for _ in range(60):
        run = client.get(f"/api/analysis/runs/{run_id}").json()
        if run["status"] not in ("queued", "running"):
            break
        time.sleep(0.1)
    assert run["status"] == "failed"
    assert run["failed_count"] == 1
    assert SECRET not in str(run)
