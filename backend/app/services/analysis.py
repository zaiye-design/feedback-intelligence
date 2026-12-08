"""Stage 2 analysis pipeline: prompt -> provider -> validate -> persist.

Design notes
------------
* Every run is persisted before the model is called, so the UI can recover
  progress after a refresh or a server restart.
* Each item is committed independently: one failed item can never roll back
  the results of its siblings.
* Provider errors are recorded on a ``FeedbackAnalysis`` row (status failed)
  and on the run item; old successful analyses are never overwritten.
* Evidence quotes are verified as exact substrings of the original body after
  whitespace normalisation only. Rewritten quotes are marked invalid.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import SessionLocal
from app.llm.base import LLMError, LLMInvalidJSON, LLMInvalidSchema, LLMProvider
from app.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPT, FeedbackPromptInput, build_user_prompt
from app.llm.schema import AnalysisResult
from app.models import AnalysisRun, AnalysisRunItem, FeedbackAnalysis, FeedbackItem
from app.services.evidence_quality import assess_quotes

logger = logging.getLogger(__name__)

MAX_RAW_OUTPUT_CHARS = 200_000
MIN_QUOTE_CHARS = 2


# ---------------------------------------------------------------------------
# Parsing + evidence validation
# ---------------------------------------------------------------------------
def _strip_code_fence(raw: str) -> str:
    text = raw.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S | re.I)
    if fence:
        return fence.group(1).strip()
    return text


def parse_analysis(raw: str) -> AnalysisResult:
    """Parse the model output into the strict schema or raise a typed error."""
    if not raw or not raw.strip():
        raise LLMInvalidJSON("模型返回内容为空")
    candidate = _strip_code_fence(raw)
    if not candidate.startswith("{"):
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end <= start:
            raise LLMInvalidJSON("模型输出中未找到 JSON 对象")
        candidate = candidate[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise LLMInvalidJSON(f"模型输出不是合法 JSON：{exc.msg}（位置 {exc.pos}）") from None
    if not isinstance(data, dict):
        raise LLMInvalidSchema("模型输出的 JSON 顶层必须是对象")
    try:
        return AnalysisResult.model_validate(data)
    except Exception as exc:  # pydantic ValidationError
        details = str(exc).splitlines()
        summary = "；".join(line.strip() for line in details[1:6] if line.strip())[:400]
        raise LLMInvalidSchema(f"模型输出缺少必要字段或类型不符：{summary}") from None


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u3000", " ")).strip()


def validate_evidence(
    result: AnalysisResult, body: str | None, title: str | None = None
) -> dict:
    """Check each quote is an exact substring of the original body.

    Only whitespace is normalised; wording, punctuation and language must be
    preserved, so paraphrased quotes fail validation.  The issue title is a
    separate field: a quote copied from the title is marked ``source=title``
    and never counts as body evidence.
    """
    source = _normalise(body or "")
    title_source = _normalise(title or "")
    checks: list[dict] = []
    valid_count = 0
    for index, quote in enumerate(result.evidence_quotes):
        q = _normalise(quote.quote)
        source_kind: str | None = None
        if len(q) < MIN_QUOTE_CHARS:
            valid, reason = False, "引用过短，无法验证"
        elif not source:
            valid, reason = False, "原文正文为空，无法验证引用"
        elif q in source:
            valid, reason = True, "与原文完全匹配"
            source_kind = "body"
        elif title_source and q in title_source:
            valid, reason = False, "引用来自 Issue 标题，不能作为正文证据"
            source_kind = "title"
        else:
            valid, reason = False, "未能在原文中找到该引用（可能被改写或拼接）"
        if valid:
            valid_count += 1
        checks.append(
            {
                "index": index,
                "quote": quote.quote,
                "supports": quote.supports,
                "valid": valid,
                "source": source_kind,
                "reason": reason,
            }
        )

    total = len(checks)
    if result.evidence_status == "insufficient_evidence" or total == 0:
        status = "insufficient"
    elif valid_count == total:
        status = "valid"
    elif valid_count > 0:
        status = "partial"
    else:
        status = "invalid"

    quality = assess_quotes(
        checks,
        core_problem=result.core_problem,
        units=[unit.model_dump(mode="json") for unit in result.problem_units],
    )
    return {
        "status": status,
        "total": total,
        "valid": valid_count,
        "invalid": total - valid_count,
        "checks": checks,
        "quality": quality,
    }


def prompt_input(feedback: FeedbackItem) -> FeedbackPromptInput:
    return FeedbackPromptInput(
        issue_number=feedback.issue_number,
        title=feedback.title,
        body=feedback.body or "",
        labels=list(feedback.labels or []),
        author=feedback.author,
        state=feedback.state,
        comment_count=feedback.comment_count,
    )


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def busy_feedback_ids(db: Session, feedback_ids: list[int]) -> list[int]:
    """Feedbacks that already have a queued/running item (duplicate-click guard)."""
    if not feedback_ids:
        return []
    rows = db.execute(
        select(AnalysisRunItem.feedback_id)
        .join(AnalysisRun, AnalysisRun.id == AnalysisRunItem.run_id)
        .where(
            AnalysisRunItem.feedback_id.in_(feedback_ids),
            AnalysisRun.status.in_(("queued", "running")),
            AnalysisRunItem.status.in_(("pending", "running")),
        )
        .distinct()
    ).scalars()
    return sorted(set(rows))


def create_run(
    db: Session,
    feedback_ids: list[int],
    *,
    mode: str,
    provider_name: str,
    model: str,
    prompt_version: str = PROMPT_VERSION,
) -> AnalysisRun:
    run = AnalysisRun(
        status="queued",
        mode=mode,
        total_count=len(feedback_ids),
        provider=provider_name,
        model=model,
        prompt_version=prompt_version,
    )
    db.add(run)
    db.flush()
    for feedback_id in feedback_ids:
        db.add(AnalysisRunItem(run_id=run.id, feedback_id=feedback_id, status="pending"))
    db.commit()
    db.refresh(run)
    return run


def _persist_success(
    db: Session,
    *,
    feedback: FeedbackItem,
    run: AnalysisRun,
    result: AnalysisResult,
    validation: dict,
    raw: str,
    provider: LLMProvider,
    latency_ms: int,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    total_tokens: int | None = None,
    finish_reason: str | None = None,
) -> FeedbackAnalysis:
    structured = result.model_dump(mode="json")
    structured["evidence_validation"] = validation
    analysis = FeedbackAnalysis(
        feedback_id=feedback.id,
        analysis_run_id=run.id,
        prompt_version=run.prompt_version,
        provider=provider.name,
        model=provider.model,
        analysis_status="success",
        feedback_type=result.feedback_type,
        feedback_nature=result.feedback_nature,
        feedback_subtype=result.feedback_subtype,
        summary=result.summary,
        core_problem=result.core_problem,
        structured_result=structured,
        raw_model_output=raw[:MAX_RAW_OUTPUT_CHARS],
        evidence_validation_status=validation["status"],
        evidence_validation=validation,
        review_status="pending",
        latency_ms=latency_ms,
        prompt_tokens=input_tokens,
        completion_tokens=output_tokens,
        total_tokens=total_tokens,
        finish_reason=finish_reason,
    )
    db.add(analysis)
    db.flush()
    return analysis


def _persist_failure(
    db: Session,
    *,
    feedback: FeedbackItem,
    run: AnalysisRun,
    provider: LLMProvider,
    error: LLMError,
    raw: str | None,
) -> FeedbackAnalysis:
    analysis = FeedbackAnalysis(
        feedback_id=feedback.id,
        analysis_run_id=run.id,
        prompt_version=run.prompt_version,
        provider=provider.name,
        model=provider.model,
        analysis_status="failed",
        evidence_validation_status="unknown",
        review_status="pending",
        raw_model_output=(raw or "")[:MAX_RAW_OUTPUT_CHARS] or None,
        error_message=f"[{error.code}] {error.message}"[:2000],
    )
    db.add(analysis)
    db.flush()
    return analysis


# ---------------------------------------------------------------------------
# Run execution (invoked from a FastAPI background task)
# ---------------------------------------------------------------------------
def process_run(run_id: int, provider_factory=None) -> None:
    """Process every pending item of a run with its own transaction per item."""
    db = SessionLocal()
    try:
        run = db.get(AnalysisRun, run_id)
        if run is None or run.status not in ("queued", "running"):
            return
        run.status = "running"
        run.started_at = run.started_at or _now()
        db.commit()

        try:
            if provider_factory is None:
                from app.services.ai_config import build_provider_from_session

                provider = build_provider_from_session(db)
            else:
                provider = provider_factory()
        except LLMError as exc:
            _fail_all(db, run, exc)
            return

        items = list(
            db.execute(
                select(AnalysisRunItem)
                .where(AnalysisRunItem.run_id == run_id, AnalysisRunItem.status == "pending")
                .order_by(AnalysisRunItem.id)
            ).scalars()
        )

        for item in items:
            _process_item(db, run, item, provider)

        db.refresh(run)
        if run.failed_count == 0:
            run.status = "completed"
        elif run.completed_count == 0:
            run.status = "failed"
        else:
            run.status = "partial"
        run.finished_at = _now()
        db.commit()
    except Exception:  # pragma: no cover - defensive: never leave run "running"
        logger.exception("analysis run %s crashed", run_id)
        db.rollback()
        run = db.get(AnalysisRun, run_id)
        if run is not None and run.status in ("queued", "running"):
            run.status = "failed"
            run.error_message = "分析任务内部错误，请查看服务日志"
            run.finished_at = _now()
            db.commit()
    finally:
        db.close()


def _fail_all(db: Session, run: AnalysisRun, exc: LLMError) -> None:
    items = list(
        db.execute(
            select(AnalysisRunItem).where(
                AnalysisRunItem.run_id == run.id, AnalysisRunItem.status == "pending"
            )
        ).scalars()
    )
    for item in items:
        item.status = "failed"
        item.error_message = f"[{exc.code}] {exc.message}"
        item.attempts += 1
        run.failed_count += 1
    run.status = "failed"
    run.error_message = f"[{exc.code}] {exc.message}"
    run.finished_at = _now()
    db.commit()


def _process_item(db: Session, run: AnalysisRun, item: AnalysisRunItem, provider: LLMProvider) -> None:
    feedback = db.get(FeedbackItem, item.feedback_id)
    item.status = "running"
    item.attempts += 1
    db.commit()

    if feedback is None:
        item.status = "failed"
        item.error_message = "反馈不存在或已被删除"
        run.failed_count += 1
        db.commit()
        return

    raw: str | None = None
    try:
        prompt = build_user_prompt(prompt_input(feedback))
        response = provider.complete(SYSTEM_PROMPT, prompt)
        raw = response.raw_text
        result = parse_analysis(raw)
        validation = validate_evidence(result, feedback.body, feedback.title)
        analysis = _persist_success(
            db,
            feedback=feedback,
            run=run,
            result=result,
            validation=validation,
            raw=raw,
            provider=provider,
            latency_ms=response.latency_ms,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            total_tokens=response.total_tokens,
            finish_reason=response.finish_reason,
        )
        if validation["status"] != "valid":
            raise LLMError(
                "证据校验未通过：引用必须逐字匹配正文"
                f"（有效 {validation.get('valid', 0)}/{validation.get('total', 0)}）",
                code="evidence_invalid",
            )
        item.status = "success"
        item.analysis_id = analysis.id
        item.error_message = None
        run.completed_count += 1
        db.commit()
    except LLMError as exc:
        db.rollback()
        analysis = _persist_failure(
            db, feedback=feedback, run=run, provider=provider, error=exc, raw=raw
        )
        item = db.get(AnalysisRunItem, item.id)
        run = db.get(AnalysisRun, run.id)
        assert item is not None and run is not None
        item.status = "failed"
        item.analysis_id = analysis.id
        item.error_message = f"[{exc.code}] {exc.message}"[:2000]
        run.failed_count += 1
        db.commit()
        logger.warning("analysis item %s failed: %s", item.id, exc.code)
    except Exception as exc:  # pragma: no cover - defensive
        db.rollback()
        item = db.get(AnalysisRunItem, item.id)
        run = db.get(AnalysisRun, run.id)
        if item is not None and run is not None:
            item.status = "failed"
            item.error_message = f"[internal_error] {exc.__class__.__name__}"
            run.failed_count += 1
            db.commit()
        logger.exception("analysis item %s crashed", item.id if item else "?")


def recover_interrupted_runs() -> int:
    """Mark runs left running by a previous process as interrupted."""
    db = SessionLocal()
    try:
        runs = list(
            db.execute(
                select(AnalysisRun).where(AnalysisRun.status.in_(("queued", "running")))
            ).scalars()
        )
        for run in runs:
            items = list(
                db.execute(
                    select(AnalysisRunItem).where(
                        AnalysisRunItem.run_id == run.id,
                        AnalysisRunItem.status.in_(("pending", "running")),
                    )
                ).scalars()
            )
            for item in items:
                item.status = "failed"
                item.error_message = "[interrupted] 服务重启导致任务中断，可重试"
                run.failed_count += 1
            run.status = "interrupted"
            run.error_message = "服务重启导致任务中断"
            run.finished_at = _now()
        db.commit()
        return len(runs)
    finally:
        db.close()


def latest_analysis(db: Session, feedback_id: int) -> FeedbackAnalysis | None:
    return db.execute(
        select(FeedbackAnalysis)
        .where(FeedbackAnalysis.feedback_id == feedback_id)
        .order_by(FeedbackAnalysis.created_at.desc(), FeedbackAnalysis.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def effective_result(analysis: FeedbackAnalysis) -> dict | None:
    """Human-reviewed result when present, otherwise the raw AI result."""
    return analysis.reviewed_result or analysis.structured_result


def append_review_history(
    analysis: FeedbackAnalysis, entry: dict
) -> list:
    history = list(analysis.review_history or [])
    history.append(entry)
    return history


__all__ = [
    "parse_analysis",
    "validate_evidence",
    "busy_feedback_ids",
    "create_run",
    "process_run",
    "recover_interrupted_runs",
    "latest_analysis",
    "effective_result",
    "append_review_history",
    "PROMPT_VERSION",
    "update",
]
