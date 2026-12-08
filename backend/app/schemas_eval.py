"""Pydantic payloads for the Stage 3.9 evaluation workbench."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EvaluationSaveRequest(BaseModel):
    analysis_id: int = Field(..., ge=1)
    reviewer: str = Field(..., min_length=1, max_length=64)
    classification_verdict: str
    nature_verdict: str
    nature_expected: str | None = Field(default=None, max_length=32)
    subtype_verdict: str
    subtype_expected: str | None = Field(default=None, max_length=128)
    segmentation_verdict: str
    evidence_verdict: str
    root_cause_verdict: str
    completeness_verdict: str
    overall_verdict: str
    reviewer_notes: str | None = Field(default=None, max_length=4000)
    is_badcase: bool = False
    expected_revision: int | None = Field(default=None, ge=1)


class CaseCreateRequest(BaseModel):
    feedback_id: int = Field(..., ge=1)


class CaseSyncRequest(BaseModel):
    feedback_ids: list[int] | None = None
