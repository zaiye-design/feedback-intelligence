"""SQLAlchemy ORM models for Feedback Intelligence Stage 1."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class FeedbackItem(Base):
    """A single user feedback item (one GitHub issue).

    ``raw_payload`` keeps the original CSV row untouched so no user text is
    ever lost during import or later normalisation.
    """

    __tablename__ = "feedback_items"
    __table_args__ = (
        UniqueConstraint("source_type", "issue_number", name="uq_feedback_items_source_issue"),
        UniqueConstraint("issue_key", name="uq_feedback_items_issue_key"),
        Index("ix_feedback_items_state", "state"),
        Index("ix_feedback_items_source_type", "source_type"),
        Index("ix_feedback_items_issue_created_at", "issue_created_at"),
        Index(
            "ix_feedback_items_labels_gin",
            "labels",
            postgresql_using="gin",
        ),
        Index(
            "ix_feedback_items_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_feedback_items_body_trgm",
            "body",
            postgresql_using="gin",
            postgresql_ops={"body": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    # Canonical dedupe key, e.g. "github_issue:1234". Never empty.
    issue_key: Mapped[str] = mapped_column(String(255), nullable=False)
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)

    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="github_issue")
    source_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Cherry Studio")
    repository: Mapped[str | None] = mapped_column(String(255), nullable=True)

    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    labels: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    comment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    issue_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issue_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    raw_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<FeedbackItem {self.issue_key} {self.title[:30]!r}>"


class ImportBatch(Base):
    """One CSV upload attempt, kept as an audit record."""

    __tablename__ = "import_batches"
    __table_args__ = (Index("ix_import_batches_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)

    source_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Cherry Studio")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")

    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    errors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<ImportBatch {self.id} {self.filename} {self.status}>"


class AnalysisRun(Base):
    """One AI analysis task covering 1..N feedback items.

    Rows are append-only: a retry creates a new run so the history of every
    attempt (and every result) stays auditable.
    """

    __tablename__ = "analysis_runs"
    __table_args__ = (
        Index("ix_analysis_runs_created_at", "created_at"),
        Index("ix_analysis_runs_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="single")
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="unknown")
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False, default="stage2-v1")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AnalysisRunItem(Base):
    """Per-feedback progress row of an analysis run."""

    __tablename__ = "analysis_run_items"
    __table_args__ = (
        UniqueConstraint("run_id", "feedback_id", name="uq_analysis_run_items_run_feedback"),
        Index("ix_analysis_run_items_run_status", "run_id", "status"),
        Index("ix_analysis_run_items_feedback", "feedback_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False
    )
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FeedbackAnalysis(Base):
    """Structured AI analysis of one feedback item.

    ``structured_result`` is immutable model output (plus evidence validation),
    ``reviewed_result`` stores the human-edited version, and ``review_history``
    keeps an audit trail of every review action. The original feedback row is
    never modified by analysis or review.
    """

    __tablename__ = "feedback_analyses"
    __table_args__ = (
        Index("ix_feedback_analyses_feedback_created", "feedback_id", "created_at"),
        Index("ix_feedback_analyses_review_status", "review_status"),
        Index("ix_feedback_analyses_run", "analysis_run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    analysis_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="SET NULL"), nullable=True
    )

    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False, default="stage2-v1")
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="unknown")

    analysis_status: Mapped[str] = mapped_column(String(16), nullable=False, default="success")
    feedback_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    feedback_nature: Mapped[str | None] = mapped_column(String(32), nullable=True)
    feedback_subtype: Mapped[str | None] = mapped_column(String(128), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    core_problem: Mapped[str | None] = mapped_column(Text, nullable=True)

    structured_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    raw_model_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_validation_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="unknown"
    )
    evidence_validation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    reviewed_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_history: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    finish_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<FeedbackAnalysis {self.id} feedback={self.feedback_id} {self.analysis_status}>"



# ---------------------------------------------------------------------------
# Stage 3: cross-issue problem clustering
# ---------------------------------------------------------------------------


class ClusterRun(Base):
    """One execution of the clustering pipeline.

    Runs embed the exact algorithm, version and parameters so every generated
    candidate can be reproduced later. ``idempotency_key`` protects against
    double-submitting the same request (e.g. a double click).
    """

    __tablename__ = "cluster_runs"
    __table_args__ = (
        Index("ix_cluster_runs_created_at", "created_at"),
        Index("ix_cluster_runs_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False, default="tfidf_char_ngram")
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False, default="stage3-v1")
    parameters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IssueCluster(Base):
    """A group of problem units that may describe the same underlying issue.

    Candidate clusters are always created with ``status="proposed"``; only a
    human review can confirm or reject them. Re-runs archive previous
    *unconfirmed* proposals instead of deleting them, so history stays intact.
    """

    __tablename__ = "issue_clusters"
    __table_args__ = (
        Index("ix_issue_clusters_status", "status"),
        Index("ix_issue_clusters_feedback_type", "feedback_type"),
        Index("ix_issue_clusters_run", "cluster_run_id"),
        Index("ix_issue_clusters_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="proposed")
    generation_method: Mapped[str] = mapped_column(
        String(32), nullable=False, default="algorithmic"
    )
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False, default="stage3-v1")
    cluster_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("cluster_runs.id", ondelete="SET NULL"), nullable=True
    )
    feedback_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    member_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feedback_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_similarity: Mapped[float | None] = mapped_column(nullable=True)
    doubts: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ClusterMembership(Base):
    """Links one problem unit of one feedback analysis to a cluster.

    ``unit_snapshot`` freezes the unit text used at clustering time so the
    candidate remains explainable even if a newer analysis is created later.
    A unit can only be *confirmed* in one cluster at a time (partial unique
    index), but it may appear as a proposal in several candidates.
    """

    __tablename__ = "cluster_memberships"
    __table_args__ = (
        UniqueConstraint(
            "cluster_id",
            "feedback_id",
            "analysis_id",
            "problem_unit_index",
            name="uq_cluster_membership_unit",
        ),
        Index("ix_cluster_memberships_cluster", "cluster_id"),
        Index("ix_cluster_memberships_feedback", "feedback_id"),
        Index(
            "uq_confirmed_membership_unit",
            "feedback_id",
            "analysis_id",
            "problem_unit_index",
            unique=True,
            postgresql_where="membership_status = 'confirmed'",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("issue_clusters.id", ondelete="CASCADE"), nullable=False
    )
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="CASCADE"), nullable=True
    )
    problem_unit_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    similarity_score: Mapped[float | None] = mapped_column(nullable=True)
    relationship_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="same_problem"
    )
    membership_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    unit_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ClusterReviewEvent(Base):
    """Append-only audit trail for every human (or automatic) cluster action."""

    __tablename__ = "cluster_review_events"
    __table_args__ = (Index("ix_cluster_review_events_cluster", "cluster_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cluster_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("issue_clusters.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    before_state: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    after_state: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AIProviderConfig(Base):
    """Web-managed model configuration (Stage 3.5).

    Only one row is treated as active: the most recently updated enabled row.
    ``encrypted_api_key`` stores DPAPI/Fernet ciphertext, never plaintext.
    """

    __tablename__ = "ai_provider_configs"
    __table_args__ = (Index("ix_ai_provider_configs_enabled", "is_enabled", "updated_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="openai_compat")
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    encrypted_api_key: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_scheme: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    key_masked: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    timeout_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=60.0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_test_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_test_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

class EvaluationCase(Base):
    """A human evaluation target: one per feedback issue.

    Cases are created explicitly (``/api/evaluations/cases/sync``) and never
    auto-fill any human verdict. One issue may hold several AI analysis
    versions; the case itself stays unique per feedback item.
    """

    __tablename__ = "evaluation_cases"
    __table_args__ = (
        UniqueConstraint("feedback_id", name="uq_evaluation_cases_feedback"),
        Index("ix_evaluation_cases_status", "status"),
        Index("ix_evaluation_cases_issue_number", "issue_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_group: Mapped[str] = mapped_column(String(32), nullable=False, default="single_version")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending_review")
    is_badcase: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class HumanEvaluation(Base):
    """A human verdict for one AI analysis version.

    Completely separate from ``feedback_analyses``: saving a human evaluation
    never mutates model output, and edited values live only here. ``revision``
    supports optimistic concurrency for concurrent reviewer edits.
    """

    __tablename__ = "human_evaluations"
    __table_args__ = (
        UniqueConstraint("case_id", "analysis_id", name="uq_human_evaluations_case_analysis"),
        Index("ix_human_evaluations_case", "case_id"),
        Index("ix_human_evaluations_analysis", "analysis_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("evaluation_cases.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="CASCADE"), nullable=False
    )
    reviewer: Mapped[str] = mapped_column(String(64), nullable=False)

    classification_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    nature_verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    nature_expected: Mapped[str | None] = mapped_column(String(32), nullable=True)
    subtype_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    subtype_expected: Mapped[str | None] = mapped_column(String(128), nullable=True)
    segmentation_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    root_cause_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    completeness_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    overall_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_badcase: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class EvaluationEvent(Base):
    """Append-only audit trail for human evaluation changes."""

    __tablename__ = "evaluation_events"
    __table_args__ = (Index("ix_evaluation_events_case_created", "case_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("evaluation_cases.id", ondelete="CASCADE"), nullable=False
    )
    evaluation_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("human_evaluations.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    actor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    before_state: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    after_state: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )



class AutoEvaluationRun(Base):
    """Batch of LLM-as-judge + rule-based evaluations of analyses."""

    __tablename__ = "auto_evaluation_runs"
    __table_args__ = (
        Index("ix_auto_evaluation_runs_created", "created_at"),
        Index("ix_auto_evaluation_runs_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    judge_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="openai_compat")
    judge_model: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False, default="auto-eval-v1")
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    parameters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AutoEvaluationResult(Base):
    """Per-analysis automatic evaluation (rules + independent LLM judge)."""

    __tablename__ = "auto_evaluation_results"
    __table_args__ = (
        UniqueConstraint("run_id", "analysis_id", name="uq_auto_eval_run_analysis"),
        Index("ix_auto_eval_results_analysis", "analysis_id"),
        Index("ix_auto_eval_results_run_status", "run_id", "status"),
        Index("ix_auto_eval_results_needs_review", "needs_human_review"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auto_evaluation_runs.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="CASCADE"), nullable=False
    )
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    skip_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)

    dimensions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    rule_findings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    overall_verdict: Mapped[str | None] = mapped_column(String(24), nullable=True)
    overall_basis: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)
    needs_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_badcase: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    judge_raw_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AutoCalibrationBatch(Base):
    """Offline, rule-only recalibration batch (no model calls)."""

    __tablename__ = "auto_calibration_batches"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    method_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evaluable_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    partial_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    not_evaluable_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    needs_review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    changed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_by_batch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auto_calibration_batches.id", ondelete="SET NULL"), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AutoEvaluationCalibration(Base):
    """Calibrated view of one Stage 3.10 auto-evaluation result.

    Stage 3.10 rows stay untouched; this table stores the Stage 3.11 method's
    re-derived dimensions, evaluability and review flag.
    """

    __tablename__ = "auto_evaluation_calibrations"
    __table_args__ = (
        UniqueConstraint("result_id", "method_version", name="uq_calibration_result_method"),
        Index("ix_calibration_batch", "batch_id"),
        Index("ix_calibration_analysis", "analysis_id"),
        Index("ix_calibration_needs_review", "needs_human_review"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auto_calibration_batches.id", ondelete="CASCADE"), nullable=False
    )
    result_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auto_evaluation_results.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="CASCADE"), nullable=False
    )
    method_version: Mapped[str] = mapped_column(String(40), nullable=False)
    dimensions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    overall_verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    needs_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evaluability: Mapped[str] = mapped_column(String(20), nullable=False, default="evaluable")
    reason_codes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evidence_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    subtype_original: Mapped[str | None] = mapped_column(String(200), nullable=True)
    subtype_normalized: Mapped[str | None] = mapped_column(String(80), nullable=True)
    subtype_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    subtype_mapping_confidence: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InsightRun(Base):
    """One reproducible product-insight snapshot (Stage 4 P4.1).

    Runs are local/rule-based; the payload keeps the exact sample and totals so
    reports can be audited without calling a model again.
    """

    __tablename__ = "insight_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    method_version: Mapped[str] = mapped_column(String(40), nullable=False)
    superseded_by_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("insight_runs.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed")
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    excluded_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    totals: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    limitations: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InsightProblem(Base):
    __tablename__ = "insight_problems"
    __table_args__ = (
        UniqueConstraint("run_id", "slug", name="uq_insight_problem_slug"),
        Index("ix_insight_problem_run", "run_id"),
        Index("ix_insight_problem_tier", "tier"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("insight_runs.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    core_problem: Mapped[str] = mapped_column(Text, nullable=False)
    module: Mapped[str] = mapped_column(String(80), nullable=False, default="其他")
    issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    issue_numbers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    status: Mapped[str] = mapped_column(String(28), nullable=False, default="singleton")
    common_symptoms: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    possible_root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    uncertainty: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    evidence_quality: Mapped[str] = mapped_column(String(20), nullable=False, default="weak")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tier: Mapped[str] = mapped_column(String(20), nullable=False, default="low")
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score_breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    rationale: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    missing_dimensions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InsightProblemMember(Base):
    __tablename__ = "insight_problem_members"
    __table_args__ = (
        UniqueConstraint("problem_id", "issue_number", "unit_index", name="uq_insight_member"),
        Index("ix_insight_member_problem", "problem_id"),
        Index("ix_insight_member_issue", "issue_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    problem_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("insight_problems.id", ondelete="CASCADE"), nullable=False
    )
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    feedback_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    analysis_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    unit_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unit_name: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="member")
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InsightTheme(Base):
    __tablename__ = "insight_themes"
    __table_args__ = (
        UniqueConstraint("run_id", "key", name="uq_insight_theme_key"),
        Index("ix_insight_theme_run", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("insight_runs.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    issue_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    problem_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    issue_numbers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    stats: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    examples: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InsightRelation(Base):
    """Low-confidence candidate relation that was deliberately NOT merged."""

    __tablename__ = "insight_relations"
    __table_args__ = (
        UniqueConstraint("run_id", "issue_a", "issue_b", name="uq_insight_relation"),
        Index("ix_insight_relation_run", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("insight_runs.id", ondelete="CASCADE"), nullable=False
    )
    issue_a: Mapped[int] = mapped_column(Integer, nullable=False)
    issue_b: Mapped[int] = mapped_column(Integer, nullable=False)
    relation: Mapped[str] = mapped_column(String(30), nullable=False, default="related_not_same")
    similarity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ImpactObservation(Base):
    """Structured impact facts extracted from one analysis (no inference)."""

    __tablename__ = "impact_observations"
    __table_args__ = (
        UniqueConstraint("analysis_id", name="uq_impact_observation_analysis"),
        Index("ix_impact_observation_issue", "issue_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="CASCADE"), nullable=False
    )
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    feedback_type: Mapped[str] = mapped_column(String(40), nullable=False)
    module: Mapped[str] = mapped_column(String(60), nullable=False)
    severity_signal: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_signal: Mapped[str] = mapped_column(String(30), nullable=False)
    workaround: Mapped[str] = mapped_column(String(20), nullable=False, default="unstated")
    recurrence: Mapped[str] = mapped_column(String(20), nullable=False, default="single_issue")
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    signals: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    missing_dimensions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PriorityAssessment(Base):
    """Per-issue priority score with explicit formula and missing-data disclosure."""

    __tablename__ = "priority_assessments"
    __table_args__ = (
        UniqueConstraint("issue_number", name="uq_priority_assessment_issue"),
        Index("ix_priority_assessment_tier", "priority_level"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    issue_number: Mapped[int] = mapped_column(Integer, nullable=False)
    feedback_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_items.id", ondelete="CASCADE"), nullable=False
    )
    analysis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("feedback_analyses.id", ondelete="CASCADE"), nullable=False
    )
    priority_level: Mapped[str] = mapped_column(String(4), nullable=False)
    priority_level_high: Mapped[str] = mapped_column(String(4), nullable=False, default="P3")
    priority_tentative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    score_low: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    score_high: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    dimensions: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    rationale: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    missing_dimensions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    method_version: Mapped[str] = mapped_column(String(40), nullable=False, default="p4.2-v1")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
