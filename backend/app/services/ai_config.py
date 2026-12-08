"""Effective model configuration: database first, environment second.

The web UI writes to ``ai_provider_configs``; every analysis run and connection
test resolves the provider through this module, so a saved configuration takes
effect immediately without restarting the backend.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.llm import LLMNotConfigured, LLMProvider, MockProvider
from app.llm.base import LLMError
from app.llm.openai_compat import OpenAICompatibleProvider
from app.models import AIProviderConfig
from app.schemas import AIConfigUpdate
from app.services.secret_store import (
    SecretStoreError,
    decrypt_secret,
    encrypt_secret,
    key_scheme,
    mask_key,
)

logger = logging.getLogger(__name__)

SOURCE_DATABASE = "database"
SOURCE_ENVIRONMENT = "environment"
SOURCE_MOCK = "mock"
SOURCE_NONE = "none"


@dataclass
class EffectiveConfig:
    provider: str
    base_url: str
    model: str
    api_key: str
    timeout_seconds: float
    max_retries: int
    source: str
    is_mock: bool
    row: AIProviderConfig | None = None

    @property
    def configured(self) -> bool:
        if self.is_mock:
            return True
        return bool(self.api_key)

    @property
    def api_key_masked(self) -> str:
        if self.is_mock:
            return ""
        return mask_key(self.api_key)


def config_fingerprint(
    provider: str, base_url: str, model: str, timeout_seconds: float, max_retries: int
) -> str:
    raw = f"{provider}|{base_url.rstrip('/')}|{model}|{timeout_seconds:g}|{max_retries}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def get_active_row(db: Session) -> AIProviderConfig | None:
    return db.scalar(
        select(AIProviderConfig)
        .where(AIProviderConfig.is_enabled.is_(True))
        .order_by(AIProviderConfig.updated_at.desc(), AIProviderConfig.id.desc())
        .limit(1)
    )


def _row_key(row: AIProviderConfig) -> str:
    if not row.encrypted_api_key:
        return ""
    try:
        return decrypt_secret(row.encrypted_api_key)
    except (SecretStoreError, ValueError):
        # A key encrypted by another Windows user cannot be decrypted; do not
        # crash the whole app. The UI will show it as unavailable.
        logger.warning("stored model API key could not be decrypted; ignoring it")
        return ""


def resolve_effective_config(db: Session, settings: Settings | None = None) -> EffectiveConfig:
    """Database configuration wins over environment variables."""
    settings = settings or get_settings()
    row = get_active_row(db)
    if row is not None:
        api_key = _row_key(row)
        return EffectiveConfig(
            provider=row.provider or "openai_compat",
            base_url=row.base_url,
            model=row.model,
            api_key=api_key,
            timeout_seconds=float(row.timeout_seconds),
            max_retries=int(row.max_retries),
            source=SOURCE_DATABASE,
            is_mock=False,
            row=row,
        )

    provider = (settings.llm_provider or "openai_compat").strip().lower()
    if provider == "mock":
        mock = MockProvider()
        return EffectiveConfig(
            provider="mock",
            base_url="mock://local",
            model=mock.model,
            api_key="",
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            source=SOURCE_MOCK,
            is_mock=True,
        )
    return EffectiveConfig(
        provider=settings.llm_provider,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        api_key=settings.llm_api_key.strip(),
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        source=SOURCE_ENVIRONMENT if settings.llm_configured else SOURCE_NONE,
        is_mock=False,
    )


def build_provider(effective: EffectiveConfig, settings: Settings | None = None) -> LLMProvider:
    settings = settings or get_settings()
    if effective.is_mock:
        return MockProvider()
    if not effective.api_key:
        raise LLMNotConfigured(
            "尚未配置模型服务：请在「设置 → AI 模型服务」中填写 Base URL、模型名称和 API Key"
        )
    return OpenAICompatibleProvider(
        base_url=effective.base_url,
        api_key=effective.api_key,
        model=effective.model,
        timeout_seconds=effective.timeout_seconds,
        max_retries=effective.max_retries,
        max_tokens=settings.llm_max_tokens,
        temperature=settings.llm_temperature,
        json_mode=settings.llm_json_mode,
    )


def build_provider_from_session(db: Session, settings: Settings | None = None) -> LLMProvider:
    return build_provider(resolve_effective_config(db, settings), settings)


def save_config(db: Session, payload: AIConfigUpdate, settings: Settings | None = None) -> AIProviderConfig:
    settings = settings or get_settings()
    row = get_active_row(db)
    new_key = (payload.api_key or "").strip()
    if row is None:
        row = AIProviderConfig(provider=payload.provider, is_enabled=True)
        db.add(row)

    changed = (
        row.base_url != payload.base_url
        or row.model != payload.model
        or row.provider != payload.provider
        or float(row.timeout_seconds) != float(payload.timeout_seconds)
        or int(row.max_retries) != int(payload.max_retries)
    )

    row.provider = payload.provider
    row.base_url = payload.base_url
    row.model = payload.model
    row.timeout_seconds = float(payload.timeout_seconds)
    row.max_retries = int(payload.max_retries)
    row.is_enabled = True

    if new_key:
        row.encrypted_api_key = encrypt_secret(new_key)
        row.key_scheme = key_scheme(row.encrypted_api_key)
        row.key_masked = mask_key(new_key)
        changed = True
    elif not row.encrypted_api_key:
        row.encrypted_api_key = ""
        row.key_scheme = ""
        row.key_masked = ""

    # 修改模型或接口地址后保留上次测试记录，但通过 fingerprint 不匹配
    # 将状态标记为“待重新验证”（last_test_stale），而不是直接抹掉历史结果。

    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def clear_config(db: Session) -> int:
    rows = list(db.scalars(select(AIProviderConfig)))
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)


def config_status(db: Session, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    effective = resolve_effective_config(db, settings)
    row = effective.row
    fingerprint = config_fingerprint(
        effective.provider, effective.base_url, effective.model,
        effective.timeout_seconds, effective.max_retries,
    )
    stale = bool(
        row is not None
        and row.last_test_fingerprint
        and row.last_test_fingerprint != fingerprint
    )
    env_mock = (settings.llm_provider or "").strip().lower() == "mock"
    return {
        "configured": effective.configured,
        "source": effective.source,
        "provider": effective.provider,
        "model": effective.model,
        "base_url": effective.base_url,
        "api_key_masked": effective.api_key_masked,
        "has_api_key": bool(effective.api_key),
        "timeout_seconds": effective.timeout_seconds,
        "max_retries": effective.max_retries,
        "batch_limit": settings.analysis_batch_limit,
        "is_mock": effective.is_mock,
        "storage": (row.key_scheme if row is not None else ("dpapi" if False else "")),
        "env_configured": bool(env_mock or settings.llm_configured),
        "db_config_id": row.id if row is not None else None,
        "updated_at": row.updated_at if row is not None else None,
        "last_test_ok": row.last_test_ok if row is not None else None,
        "last_test_message": row.last_test_message if row is not None else None,
        "last_test_model": row.last_test_model if row is not None else None,
        "last_test_latency_ms": row.last_test_latency_ms if row is not None else None,
        "last_test_at": row.last_test_at if row is not None else None,
        "last_test_stale": stale,
    }


def record_test_result(db: Session, effective: EffectiveConfig, ok: bool, message: str,
                       model: str | None, latency_ms: int | None) -> None:
    """Persist the test outcome only for web-managed configuration."""
    row = effective.row
    if row is None:
        return
    row.last_test_ok = ok
    row.last_test_message = (message or "")[:1000]
    row.last_test_model = model
    row.last_test_latency_ms = latency_ms
    row.last_test_at = datetime.now(timezone.utc)
    row.last_test_fingerprint = config_fingerprint(
        row.provider, row.base_url, row.model, float(row.timeout_seconds), int(row.max_retries)
    )
    db.commit()


def test_connection(db: Session, settings: Settings | None = None):
    settings = settings or get_settings()
    effective = resolve_effective_config(db, settings)
    try:
        provider = build_provider(effective, settings)
    except LLMError as exc:
        if effective.row is not None:
            record_test_result(db, effective, False, exc.message, None, None)
        return effective, None, exc
    try:
        result = provider.test_connection()
    except LLMError as exc:
        if effective.row is not None:
            record_test_result(db, effective, False, exc.message, None, None)
        return effective, None, exc
    record_test_result(
        db, effective, result.ok, result.message, result.model, result.latency_ms
    )
    return effective, result, None
