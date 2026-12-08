"""Model configuration management (Stage 3.5).

The browser writes the effective provider configuration here; API keys are
encrypted with Windows DPAPI before touching the database and are never echoed
back. Connection tests only run when the user clicks the button.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.llm.base import LLMError
from app.schemas import AIConfigOut, AIConfigTestOut, AIConfigUpdate
from app.services.ai_config import (
    config_status,
    clear_config,
    resolve_effective_config,
    save_config,
    test_connection,
)

router = APIRouter(tags=["ai"])


@router.get("/ai/config", response_model=AIConfigOut, summary="当前模型配置（不含密钥）")
def ai_config(db: Session = Depends(get_db)) -> AIConfigOut:
    return AIConfigOut(**config_status(db))


@router.put("/ai/config", response_model=AIConfigOut, summary="保存模型配置")
def update_ai_config(payload: AIConfigUpdate, db: Session = Depends(get_db)) -> AIConfigOut:
    save_config(db, payload)
    return AIConfigOut(**config_status(db))


@router.delete("/ai/config", response_model=AIConfigOut, summary="清除网页保存的模型配置")
def delete_ai_config(db: Session = Depends(get_db)) -> AIConfigOut:
    clear_config(db)
    return AIConfigOut(**config_status(db))


@router.post("/ai/test-connection", response_model=AIConfigTestOut, summary="主动测试模型连接")
def test_connection_endpoint(
    request: Request, db: Session = Depends(get_db)
) -> AIConfigTestOut:
    tested_at = datetime.now(timezone.utc)
    override = getattr(request.app.state, "provider_factory", None)
    if override is not None:
        # Test-only path (scripted provider): never persist a result.
        effective = resolve_effective_config(db)
        try:
            result = override().test_connection()
        except LLMError as exc:
            return AIConfigTestOut(
                ok=False,
                message=exc.message,
                provider=effective.provider,
                model=effective.model,
                error_code=exc.code,
                tested_at=tested_at,
                source=effective.source,
                is_mock=effective.is_mock,
            )
        return AIConfigTestOut(
            ok=result.ok,
            message=result.message,
            provider=result.provider or effective.provider,
            model=result.model or effective.model,
            latency_ms=result.latency_ms,
            error_code=result.error_code,
            tested_at=tested_at,
            source=effective.source,
            is_mock=effective.is_mock,
        )

    effective, result, error = test_connection(db)
    if error is not None:
        return AIConfigTestOut(
            ok=False,
            message=error.message,
            provider=effective.provider,
            model=effective.model,
            error_code=error.code,
            tested_at=tested_at,
            source=effective.source,
            is_mock=effective.is_mock,
        )
    assert result is not None
    return AIConfigTestOut(
        ok=result.ok,
        message=result.message,
        provider=result.provider or effective.provider,
        model=result.model or effective.model,
        latency_ms=result.latency_ms,
        error_code=result.error_code,
        tested_at=tested_at,
        source=effective.source,
        is_mock=effective.is_mock,
    )
