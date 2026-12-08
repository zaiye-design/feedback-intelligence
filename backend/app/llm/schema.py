"""Structured output schema for Stage 2 feedback analysis.

The model is instructed to return exactly this JSON shape. Anything that does
not validate is treated as a failed analysis and the raw output is kept for
debugging, never silently coerced into a "successful" result.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.analysis_taxonomy import (
    FEEDBACK_TYPES,
    normalize_nature,
    normalize_subtype,
    normalize_type,
)

Completeness = Literal["充分", "部分充分", "不足"]
RootCauseCategory = Literal["confirmed_fact", "possible_cause", "hypothesis", "undetermined"]
Confidence = Literal["high", "medium", "low"]


class ProblemUnit(BaseModel):
    """One independently actionable problem inside a feedback item."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    user_scenario: str | None = Field(default=None, max_length=2000)
    actual_behavior: str | None = Field(default=None, max_length=2000)
    expected_behavior: str | None = Field(default=None, max_length=2000)
    evidence_quote_indexes: list[int] = Field(default_factory=list)
    confidence: Confidence = "medium"

    @field_validator("name", "description")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class EvidenceQuote(BaseModel):
    """A verbatim quote from the original feedback body."""

    model_config = ConfigDict(extra="ignore")

    quote: str = Field(min_length=1, max_length=4000)
    supports: str = Field(min_length=1, max_length=1000)
    related_unit: int | None = None


class EnvironmentInfo(BaseModel):
    """Facts extracted from the feedback. Unknown values must stay null."""

    model_config = ConfigDict(extra="ignore")

    os: str | None = Field(default=None, max_length=200)
    software_version: str | None = Field(default=None, max_length=200)
    model_provider: str | None = Field(default=None, max_length=200)
    model_name: str | None = Field(default=None, max_length=200)
    usage_scenario: str | None = Field(default=None, max_length=2000)
    reproduction_steps: str | None = Field(default=None, max_length=4000)
    error_messages: list[str] = Field(default_factory=list)


class RootCause(BaseModel):
    """A root-cause statement with an explicit epistemic category.

    ``confirmed_fact`` means the user text literally proves it. Everything
    inferred is ``possible_cause`` / ``hypothesis`` / ``undetermined`` so that
    correlation is never presented as causation.
    """

    model_config = ConfigDict(extra="ignore")

    statement: str = Field(min_length=1, max_length=2000)
    category: RootCauseCategory = "hypothesis"
    basis: str | None = Field(default=None, max_length=2000)


class AnalysisResult(BaseModel):
    """Validated structure of one AI analysis."""

    model_config = ConfigDict(extra="ignore")

    feedback_type: str = Field(min_length=1, max_length=64)
    # Stage 3.7: task nature is orthogonal to the product problem type.
    feedback_nature: str = Field(default="unknown", max_length=32)
    feedback_subtype: str | None = Field(default=None, max_length=128)
    summary: str = Field(min_length=1, max_length=1000)
    core_problem: str = Field(min_length=1, max_length=2000)

    is_multi_problem: bool | None = None
    needs_manual_review: bool = False

    problem_units: list[ProblemUnit] = Field(default_factory=list)
    evidence_quotes: list[EvidenceQuote] = Field(default_factory=list)
    evidence_status: Literal["sufficient", "insufficient_evidence"] = "sufficient"

    environment: EnvironmentInfo = Field(default_factory=EnvironmentInfo)
    root_causes: list[RootCause] = Field(default_factory=list)
    information_completeness: Completeness = "部分充分"
    missing_information: list[str] = Field(default_factory=list)

    model_notes: str | None = Field(default=None, max_length=2000)

    @field_validator("feedback_type")
    @classmethod
    def _known_or_other(cls, value: str) -> str:
        return normalize_type(value)

    @field_validator("feedback_nature")
    @classmethod
    def _known_nature(cls, value: str) -> str:
        return normalize_nature(value)

    @field_validator("feedback_subtype")
    @classmethod
    def _canonical_subtype(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_subtype(value)

    @field_validator("summary", "core_problem")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("字段不能为空")
        return value


class ConnectionResult(BaseModel):
    ok: bool
    latency_ms: int | None = None
    model: str | None = None
    provider: str | None = None
    message: str
    error_code: str | None = None
