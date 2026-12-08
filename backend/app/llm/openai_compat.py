"""OpenAI-compatible chat completions provider with timeout and retries."""

from __future__ import annotations

import logging
import time

import httpx

from app.config import Settings
from app.llm.base import (
    LLMHTTPError,
    LLMInvalidJSON,
    LLMOutputTruncated,
    LLMNotConfigured,
    LLMProvider,
    LLMResponse,
    LLMTimeout,
    _elapsed_ms,
)
from app.llm.schema import ConnectionResult

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class OpenAICompatibleProvider(LLMProvider):
    """Talks to any ``/chat/completions`` endpoint that follows OpenAI's shape."""

    name = "openai_compat"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        max_tokens: int = 3000,
        temperature: float = 0.1,
        json_mode: bool = True,
        transport: httpx.BaseTransport | None = None,
    ):
        if not api_key.strip():
            raise LLMNotConfigured("未配置 LLM_API_KEY，无法调用模型服务")
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key.strip()
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(0, max_retries)
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.json_mode = json_mode
        self._transport = transport

    @classmethod
    def from_settings(cls, settings: Settings) -> "OpenAICompatibleProvider":
        return cls(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
            json_mode=settings.llm_json_mode,
        )

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/chat/completions"

    def _scrub(self, text: str) -> str:
        """Never leak the configured key into errors or logs."""
        if self._api_key and self._api_key in text:
            text = text.replace(self._api_key, "***")
        return text[:800]

    def _post(self, payload: dict) -> httpx.Response:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(self.timeout_seconds)
        kwargs = {"timeout": timeout, "headers": headers}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        with httpx.Client(**kwargs) as client:
            return client.post(self.endpoint, json=payload)

    def _chat(self, messages: list[dict], *, max_tokens: int | None = None) -> dict:
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}

        attempts = self.max_retries + 1
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                response = self._post(payload)
            except httpx.TimeoutException as exc:
                last_error = LLMTimeout(f"模型服务超时（{self.timeout_seconds:g}s）")
                logger.warning("llm timeout attempt %s/%s: %s", attempt, attempts, exc.__class__.__name__)
            except httpx.HTTPError as exc:
                last_error = LLMHTTPError(f"模型服务连接失败：{exc.__class__.__name__}")
                logger.warning("llm transport error attempt %s/%s: %s", attempt, attempts, exc.__class__.__name__)
            else:
                if response.status_code in RETRYABLE_STATUS:
                    detail = self._scrub(response.text)
                    last_error = LLMHTTPError(f"模型服务返回 {response.status_code}：{detail}")
                    logger.warning("llm http %s attempt %s/%s", response.status_code, attempt, attempts)
                elif response.status_code >= 400:
                    detail = self._scrub(response.text)
                    raise LLMHTTPError(f"模型服务返回 {response.status_code}：{detail}")
                else:
                    try:
                        body = response.json()
                        choice = body["choices"][0]
                        usage = body.get("usage") or {}
                        return {
                            "content": choice["message"]["content"] or "",
                            "model": body.get("model") or self.model,
                            "finish_reason": choice.get("finish_reason"),
                            "input_tokens": usage.get("prompt_tokens"),
                            "output_tokens": usage.get("completion_tokens"),
                            "total_tokens": usage.get("total_tokens"),
                        }
                    except (ValueError, KeyError, IndexError, TypeError) as exc:
                        raise LLMHTTPError(f"模型服务返回格式异常：{exc.__class__.__name__}") from None

            if attempt < attempts:
                time.sleep(min(0.4 * (2 ** (attempt - 1)), 3.0))

        assert last_error is not None
        raise last_error

    def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        started = time.perf_counter()
        result = self._chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )
        finish_reason = result.get("finish_reason")
        if finish_reason == "length":
            raise LLMOutputTruncated(
                "模型输出达到 max_tokens 被截断，未保存为成功结果，可调大 LLM_MAX_TOKENS 后重试"
            )
        if finish_reason == "content_filter":
            raise LLMInvalidJSON("模型输出被内容过滤中断，未返回完整 JSON")
        return LLMResponse(
            raw_text=result["content"],
            latency_ms=_elapsed_ms(started),
            model=result["model"],
            provider=self.name,
            input_tokens=result.get("input_tokens"),
            output_tokens=result.get("output_tokens"),
            total_tokens=result.get("total_tokens"),
            finish_reason=finish_reason or "stop",
        )

    def test_connection(self) -> ConnectionResult:
        started = time.perf_counter()
        try:
            self._chat(
                [
                    {"role": "system", "content": "你是一个连通性测试助手，只输出 JSON。"},
                    {"role": "user", "content": '返回 JSON：{"ok": true}'},
                ],
                max_tokens=32,
            )
        except LLMNotConfigured as exc:
            return ConnectionResult(
                ok=False, message=exc.message, error_code=exc.code, provider=self.name, model=self.model
            )
        except LLMTimeout as exc:
            return ConnectionResult(
                ok=False,
                message=exc.message,
                error_code=exc.code,
                provider=self.name,
                model=self.model,
                latency_ms=_elapsed_ms(started),
            )
        except LLMHTTPError as exc:
            return ConnectionResult(
                ok=False,
                message=exc.message,
                error_code=exc.code,
                provider=self.name,
                model=self.model,
                latency_ms=_elapsed_ms(started),
            )
        return ConnectionResult(
            ok=True,
            message="模型服务连接成功",
            provider=self.name,
            model=self.model,
            latency_ms=_elapsed_ms(started),
        )
