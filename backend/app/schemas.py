"""Pydantic schemas for API requests and responses."""

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HealthResponse(BaseModel):
    status: str
    database: str
    database_name: str | None = None
    database_cluster: str | None = None
    app: str
    version: str
    time: datetime


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class AnalysisSummary(BaseModel):
    id: int
    analysis_status: str
    review_status: str
    feedback_type: str | None
    provider: str
    model: str
    evidence_validation_status: str
    created_at: datetime


class FeedbackListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    issue_key: str
    issue_number: int
    source_type: str
    source_name: str
    title: str
    state: str
    author: str | None
    labels: list[str]
    comment_count: int
    url: str | None
    issue_created_at: datetime | None
    issue_updated_at: datetime | None
    created_at: datetime
    body_excerpt: str
    # Stage 2: latest analysis summary + whether a run is currently active.
    analysis: AnalysisSummary | None = None
    analysis_active: bool = False


class FeedbackDetail(FeedbackListItem):
    body: str | None
    repository: str | None
    raw_payload: dict[str, Any]
    updated_at: datetime
    import_batch_id: int | None


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class FacetValue(BaseModel):
    value: str
    count: int


class Facets(BaseModel):
    states: list[FacetValue]
    sources: list[FacetValue]
    labels: list[FacetValue]


class FeedbackListResponse(BaseModel):
    items: list[FeedbackListItem]
    pagination: Pagination
    facets: Facets
    applied_filters: dict[str, Any]


class StateCount(BaseModel):
    state: str
    count: int


class SourceCount(BaseModel):
    source: str
    count: int


class RecentFeedback(BaseModel):
    id: int
    issue_number: int
    title: str
    state: str
    source_name: str
    author: str | None
    created_at: datetime


class RecentImport(BaseModel):
    id: int
    filename: str
    status: str
    total_rows: int
    imported_count: int
    skipped_count: int
    failed_count: int
    created_at: datetime
    completed_at: datetime | None


class StatsOverview(BaseModel):
    total_feedback: int
    imported_total: int
    open_issues: int
    closed_issues: int
    other_issues: int
    source_count: int
    by_source: list[SourceCount]
    by_state: list[StateCount]
    label_total: int
    last_import_at: datetime | None
    recent_imports: list[RecentImport]
    recent_feedback: list[RecentFeedback]
    has_data: bool
    # Stage 2 AI counters (real rows only).
    analyzed_feedback: int = 0
    pending_review: int = 0
    failed_analyses: int = 0
    analysis_runs: int = 0


class ImportColumn(BaseModel):
    key: str
    header: str | None
    required: bool


class PreviewRow(BaseModel):
    row_number: int
    status: Literal["valid", "invalid", "duplicate"]
    issue_number: int | None
    title: str
    state: str
    author: str | None
    labels: list[str]
    comment_count: int
    created_at: datetime | None
    body_length: int
    errors: list[str]
    warnings: list[str]


class RowIssue(BaseModel):
    row_number: int
    issue_number: int | None
    messages: list[str]


class PreviewSummary(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicate_rows: int
    duplicate_in_file: int
    duplicate_in_database: int
    warning_rows: int


class PreviewResponse(BaseModel):
    preview_id: str
    filename: str
    encoding: str
    delimiter: str
    file_size: int
    file_checksum: str
    columns: list[ImportColumn]
    missing_required: list[str]
    unknown_headers: list[str]
    summary: PreviewSummary
    rows: list[PreviewRow]
    errors: list[RowIssue]
    warnings: list[RowIssue]
    can_commit: bool
    expires_at: datetime
    detected_source: str


class CommitRequest(BaseModel):
    preview_id: str = Field(min_length=8, max_length=64)
    source_name: str | None = Field(default=None, max_length=128)
    skip_invalid: bool = True
    skip_duplicates: bool = True


class ImportBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    file_size: int
    file_checksum: str | None
    source_name: str
    status: str
    total_rows: int
    imported_count: int
    skipped_count: int
    failed_count: int
    duplicate_count: int
    warning_count: int
    created_at: datetime
    completed_at: datetime | None


class ImportBatchDetail(ImportBatchOut):
    errors: list[dict[str, Any]]


class ImportBatchListResponse(BaseModel):
    items: list[ImportBatchOut]
    pagination: Pagination


class CommitResponse(BaseModel):
    batch: ImportBatchDetail
    imported: int
    skipped: int
    failed: int
    message: str


# ---------------------------------------------------------------------------
# Stage 2: AI analysis
# ---------------------------------------------------------------------------
class AnalysisOut(BaseModel):
    id: int
    feedback_id: int
    analysis_run_id: int | None
    prompt_version: str
    provider: str
    model: str
    analysis_status: str
    feedback_type: str | None
    feedback_nature: str | None = None
    feedback_nature_label: str | None = None
    feedback_type_label: str | None = None
    feedback_subtype: str | None
    feedback_subtype_label: str | None = None
    summary: str | None
    core_problem: str | None
    structured_result: dict[str, Any] | None
    evidence_validation_status: str
    evidence_validation: dict[str, Any] | None
    review_status: str
    reviewed_result: dict[str, Any] | None
    review_note: str | None
    review_history: list[dict[str, Any]]
    reviewed_at: datetime | None
    error_message: str | None
    latency_ms: int | None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    effective_result: dict[str, Any] | None = None
    feedback_issue_number: int | None = None
    feedback_title: str | None = None


class AnalysisDetail(AnalysisOut):
    raw_model_output: str | None = None


class AnalysisHistoryResponse(BaseModel):
    items: list[AnalysisOut]
    latest_id: int | None


class AnalysisRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    mode: str
    total_count: int
    completed_count: int
    failed_count: int
    provider: str
    model: str
    prompt_version: str
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class AnalysisRunItemOut(BaseModel):
    id: int
    feedback_id: int
    issue_number: int | None
    title: str | None
    status: str
    analysis_id: int | None
    error_message: str | None
    attempts: int
    created_at: datetime
    updated_at: datetime


class AnalysisRunDetail(AnalysisRunOut):
    items: list[AnalysisRunItemOut]
    progress: float


class AnalysisRunListResponse(BaseModel):
    items: list[AnalysisRunOut]


class AnalysisCreateRequest(BaseModel):
    feedback_ids: list[int] = Field(min_length=1)


class ReviewRequest(BaseModel):
    action: Literal["confirm", "modify", "reject", "needs_recheck"]
    reviewed_result: dict[str, Any] | None = None
    note: str | None = Field(default=None, max_length=2000)


class LLMConfigOut(BaseModel):
    configured: bool
    provider: str
    model: str
    base_url: str
    api_key_masked: str
    timeout_seconds: float
    max_retries: int
    max_tokens: int
    json_mode: bool
    prompt_version: str
    batch_limit: int
    is_mock: bool


class ConnectionTestOut(BaseModel):
    ok: bool
    message: str
    provider: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    error_code: str | None = None


# ---------------------------------------------------------------------------
# Stage 3: clustering
# ---------------------------------------------------------------------------


class ClusterRunCreate(BaseModel):
    threshold: float = Field(default=0.30, ge=0.20, le=0.95)
    min_cluster_size: int = Field(default=2, ge=2, le=10)
    archive_existing: bool = True
    idempotency_key: str | None = Field(default=None, max_length=128)


class ClusterRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    total_items: int
    processed_items: int
    candidate_count: int
    algorithm: str
    algorithm_version: str
    parameters: dict[str, Any]
    error_message: str | None = None
    idempotency_key: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class ClusterRunDetail(ClusterRunOut):
    progress: float


class ClusterRunListResponse(BaseModel):
    items: list[ClusterRunOut]


class ClusterRunCreateResponse(BaseModel):
    run: ClusterRunDetail
    reused: bool = False


class ClusterMemberOut(BaseModel):
    id: int
    cluster_id: int
    feedback_id: int
    issue_number: int
    title: str
    url: str | None = None
    body_excerpt: str
    body: str
    analysis_id: int | None = None
    problem_unit_index: int
    unit: dict[str, Any]
    similarity_score: float | None = None
    relationship_type: str
    membership_status: str
    evidence: dict[str, Any]
    feedback_type: str | None = None
    core_problem: str | None = None
    analysis_status: str | None = None
    created_at: datetime


class ClusterSampleIssue(BaseModel):
    feedback_id: int
    issue_number: int
    title: str


class ClusterListItem(BaseModel):
    id: int
    name: str
    summary: str | None = None
    status: str
    feedback_type: str | None = None
    generation_method: str
    algorithm_version: str
    cluster_run_id: int | None = None
    member_count: int
    feedback_count: int
    avg_similarity: float | None = None
    doubts: list[Any]
    created_at: datetime
    updated_at: datetime
    sample_issues: list[ClusterSampleIssue] = Field(default_factory=list)


class ClusterListResponse(BaseModel):
    items: list[ClusterListItem]
    pagination: Pagination
    facets: dict[str, list[FacetValue]] = Field(default_factory=dict)


class ClusterPairwise(BaseModel):
    a_feedback_id: int
    b_feedback_id: int
    a_issue_number: int
    b_issue_number: int
    score: float


class ClusterComparison(BaseModel):
    shared_terms: list[str]
    shared_labels: list[str]
    feedback_types: list[str]
    pairwise: list[ClusterPairwise]
    differences: list[str]


class ClusterDetail(ClusterListItem):
    members: list[ClusterMemberOut]
    comparison: ClusterComparison


class ClusterReviewRequest(BaseModel):
    action: Literal["confirm", "reject", "archive"]
    reason: str | None = Field(default=None, max_length=1000)


class ClusterUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = Field(default=None, max_length=5000)


class ClusterMergeRequest(BaseModel):
    source_ids: list[int] = Field(min_length=1)
    target_id: int
    name: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = Field(default=None, max_length=5000)
    reason: str | None = Field(default=None, max_length=1000)


class ClusterSplitRequest(BaseModel):
    membership_ids: list[int] = Field(min_length=1)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = Field(default=None, max_length=5000)
    reason: str | None = Field(default=None, max_length=1000)


class ClusterMemberAddRequest(BaseModel):
    feedback_id: int
    analysis_id: int | None = None
    problem_unit_index: int = Field(default=0, ge=0)
    relationship_type: str | None = None


class ClusterMemberMoveRequest(BaseModel):
    target_cluster_id: int


class ClusterEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cluster_id: int
    action: str
    reason: str | None = None
    before_state: dict[str, Any]
    after_state: dict[str, Any]
    created_at: datetime


class ClusterEventsResponse(BaseModel):
    items: list[ClusterEventOut]


class ClusterStatusCount(BaseModel):
    value: str
    count: int


class ClusterStatsOut(BaseModel):
    confirmed_clusters: int
    proposed_clusters: int
    rejected_clusters: int
    archived_clusters: int
    total_clusters: int
    issues_involved: int
    memberships: int
    confirmed_memberships: int
    exact_duplicate_members: int
    duplicate_feedback_groups: int
    avg_cluster_size: float
    last_run: ClusterRunOut | None = None
    recent_runs: list[ClusterRunOut] = Field(default_factory=list)
    status_distribution: list[ClusterStatusCount] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 3.5: web-managed model configuration
# ---------------------------------------------------------------------------


class AIConfigUpdate(BaseModel):
    provider: Literal["openai_compat"] = "openai_compat"
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = Field(default=None, max_length=4096)
    timeout_seconds: float = Field(default=60.0, ge=1, le=600)
    max_retries: int = Field(default=2, ge=0, le=5)

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        text = value.strip().rstrip("/")
        if not re.match(r"^https?://[^\s]+$", text):
            raise ValueError("Base URL 必须是 http(s) 地址")
        return text

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("模型名称不能为空")
        return text


class AIConfigOut(BaseModel):
    configured: bool
    source: Literal["database", "environment", "mock", "none"]
    provider: str
    model: str
    base_url: str
    api_key_masked: str
    has_api_key: bool
    timeout_seconds: float
    max_retries: int
    batch_limit: int = 20
    is_mock: bool
    storage: str
    env_configured: bool
    db_config_id: int | None = None
    updated_at: datetime | None = None
    last_test_ok: bool | None = None
    last_test_message: str | None = None
    last_test_model: str | None = None
    last_test_latency_ms: int | None = None
    last_test_at: datetime | None = None
    last_test_stale: bool = False


class AIConfigTestOut(BaseModel):
    ok: bool
    message: str
    provider: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    error_code: str | None = None
    tested_at: datetime | None = None
    source: str | None = None
    is_mock: bool = False
