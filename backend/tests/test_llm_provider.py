"""Provider layer tests: parsing, retries, timeouts, HTTP errors, swapping."""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.llm import build_provider, provider_status
from app.llm.base import (
    LLMHTTPError,
    LLMOutputTruncated,
    LLMInvalidJSON,
    LLMInvalidSchema,
    LLMNotConfigured,
    LLMTimeout,
)
from app.llm.mock import MockProvider
from app.llm.openai_compat import OpenAICompatibleProvider
from app.llm.prompts import SYSTEM_PROMPT, FeedbackPromptInput, build_user_prompt
from app.services.analysis import parse_analysis

API_KEY = "sk-test-secret-key-123456"
PROMPT = build_user_prompt(
    FeedbackPromptInput(
        issue_number=42,
        title="无法连接本地 Ollama 服务",
        body="在设置中配置本地 Ollama 地址后，对话提示连接失败，日志显示 ECONNREFUSED。",
        labels=["bug"],
        author="tester",
        state="open",
        comment_count=2,
    )
)


def _chat_response(content: str, *, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        },
    )


def _provider(handler, *, max_retries: int = 0, api_key: str = API_KEY):
    return OpenAICompatibleProvider(
        base_url="https://llm.example.com/v1",
        api_key=api_key,
        model="test-model",
        timeout_seconds=5,
        max_retries=max_retries,
        transport=httpx.MockTransport(handler),
    )


def test_mock_provider_returns_structured_result():
    provider = MockProvider()
    response = provider.complete(SYSTEM_PROMPT, PROMPT)
    result = parse_analysis(response.raw_text)
    assert result.feedback_type == "Bug"
    assert result.evidence_quotes
    assert result.evidence_quotes[0].quote in PROMPT
    assert response.provider == "mock"


def test_mock_test_connection_is_explicitly_mock():
    result = MockProvider().test_connection()
    assert result.ok is True
    assert "Mock" in result.message


def test_parse_accepts_json_code_fence():
    raw = '```json\n{"feedback_type": "Bug", "core_problem": "x"}\n```'
    with pytest.raises(LLMInvalidSchema):
        # fence is stripped, then schema validation fails with a Chinese message
        parse_analysis(raw)


def test_parse_invalid_json_raises():
    with pytest.raises(LLMInvalidJSON):
        parse_analysis("这不是 JSON")


def test_parse_missing_required_field_raises():
    with pytest.raises(LLMInvalidSchema) as exc:
        parse_analysis('{"feedback_type": "Bug"}')
    assert "缺少必要字段" in str(exc.value)


def test_openai_compatible_success(monkeypatch):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _chat_response(MockProvider().build_result(PROMPT).__str__())

    # Use a real JSON payload instead of repr.
    payload = MockProvider().build_result(PROMPT)

    def handler_json(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        import json

        return _chat_response(json.dumps(payload, ensure_ascii=False))

    provider = _provider(handler_json)
    response = provider.complete(SYSTEM_PROMPT, PROMPT)
    assert response.provider == "openai_compat"
    assert response.model == "test-model"
    assert response.latency_ms >= 0
    assert len(calls) == 1
    assert calls[0].headers["authorization"] == f"Bearer {API_KEY}"
    assert response.input_tokens == 10
    assert response.output_tokens == 20
    assert response.total_tokens == 30
    assert response.finish_reason == "stop"
    assert parse_analysis(response.raw_text).feedback_type == "Bug"


def test_openai_compatible_truncated_output_raises():
    """finish_reason=length must never be persisted as a successful analysis."""

    def handler(request: httpx.Request) -> httpx.Response:  # noqa: ARG001
        return _chat_response('{"feedback_type": "Bug"', finish_reason="length")

    provider = _provider(handler)
    with pytest.raises(LLMOutputTruncated) as exc:
        provider.complete(SYSTEM_PROMPT, PROMPT)
    assert exc.value.code == "llm_output_truncated"
    assert "max_tokens" in str(exc.value)


def test_openai_compatible_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr("app.llm.openai_compat.time.sleep", lambda _seconds: None)
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(503, json={"error": "unavailable"})
        return _chat_response(
            '{"feedback_type":"Bug","summary":"s","core_problem":"c",'
            '"problem_units":[],"evidence_quotes":[]}'
        )

    provider = _provider(handler, max_retries=2)
    response = provider.complete(SYSTEM_PROMPT, PROMPT)
    assert attempts["n"] == 3
    assert response.raw_text.startswith("{")
    assert provider.max_retries == 2


def test_openai_compatible_timeout_after_retries(monkeypatch):
    monkeypatch.setattr("app.llm.openai_compat.time.sleep", lambda _seconds: None)
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        raise httpx.ReadTimeout("simulated timeout", request=request)

    provider = _provider(handler, max_retries=1)
    with pytest.raises(LLMTimeout):
        provider.complete(SYSTEM_PROMPT, PROMPT)
    assert attempts["n"] == 2


def test_openai_compatible_4xx_not_retried_and_key_scrubbed():
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(
            401,
            json={"error": {"message": f"Incorrect API key provided: {API_KEY}"}},
        )

    provider = _provider(handler, max_retries=2)
    with pytest.raises(LLMHTTPError) as exc:
        provider.complete(SYSTEM_PROMPT, PROMPT)
    assert attempts["n"] == 1
    message = str(exc.value)
    assert API_KEY not in message
    assert "401" in message


def test_openai_compatible_requires_api_key():
    with pytest.raises(LLMNotConfigured):
        OpenAICompatibleProvider(base_url="https://x/v1", api_key="  ", model="m")


def test_connection_test_success_and_failure():
    ok_provider = _provider(lambda request: _chat_response("ok"))
    ok = ok_provider.test_connection()
    assert ok.ok is True
    assert ok.latency_ms is not None

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    bad = _provider(failing, max_retries=0).test_connection()
    assert bad.ok is False
    assert bad.error_code == "llm_http_error"


def test_build_provider_swap_and_status():
    mock_settings = Settings(llm_provider="mock")
    assert isinstance(build_provider(mock_settings), MockProvider)

    configured = Settings(llm_provider="openai_compat", llm_api_key=API_KEY)
    provider = build_provider(configured)
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider.model == configured.llm_model

    unconfigured = Settings(llm_provider="openai_compat", llm_api_key="")
    with pytest.raises(LLMNotConfigured):
        build_provider(unconfigured)

    status = provider_status(unconfigured)
    assert status["configured"] is False
    assert "sk-test" not in str(status)
    mock_status = provider_status(mock_settings)
    assert mock_status["configured"] is True
    assert mock_status["is_mock"] is True
