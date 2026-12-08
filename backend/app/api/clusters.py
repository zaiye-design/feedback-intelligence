"""Stage 3 clustering endpoints: runs, candidates, review, merge/split/move."""

from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import (
    ClusterMembership,
    ClusterReviewEvent,
    ClusterRun,
    FeedbackAnalysis,
    FeedbackItem,
    IssueCluster,
)
from app.schemas import (
    ClusterDetail,
    ClusterEventOut,
    ClusterEventsResponse,
    ClusterListItem,
    ClusterListResponse,
    ClusterMemberAddRequest,
    ClusterMemberMoveRequest,
    ClusterMemberOut,
    ClusterMergeRequest,
    ClusterPairwise,
    ClusterComparison,
    ClusterReviewRequest,
    ClusterRunCreate,
    ClusterRunCreateResponse,
    ClusterRunDetail,
    ClusterRunListResponse,
    ClusterRunOut,
    ClusterSampleIssue,
    ClusterSplitRequest,
    ClusterStatsOut,
    ClusterStatusCount,
    ClusterUpdateRequest,
    FacetValue,
    Pagination,
)
from app.services.clustering import (
    ALGORITHM_VERSION,
    DEFAULT_MIN_CLUSTER_SIZE,
    DEFAULT_THRESHOLD,
    _event,
    _cluster_snapshot,
    _summary,
    archive_old_proposals,
    build_candidates,
    confirmed_conflicts,
    cosine,
    create_run,
    load_units,
    normalize_space,
    process_run,
    recompute_counts,
    run_progress,
    tfidf_vectors,
    tokenize,
)

router = APIRouter(prefix="/clusters", tags=["clusters"])

CLUSTER_STATUSES = ("proposed", "confirmed", "rejected", "archived")
RELATIONSHIP_TYPES = (
    "exact_duplicate",
    "same_problem",
    "related_problem",
    "same_feature_area",
    "not_same_problem",
)


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------


def _cluster_or_404(db: Session, cluster_id: int) -> IssueCluster:
    cluster = db.get(IssueCluster, cluster_id)
    if cluster is None:
        raise ApiError("cluster_not_found", "聚类不存在", 404)
    return cluster


def _run_or_404(db: Session, run_id: int) -> ClusterRun:
    run = db.get(ClusterRun, run_id)
    if run is None:
        raise ApiError("cluster_run_not_found", "聚类任务不存在", 404)
    return run


def _run_out(run: ClusterRun) -> ClusterRunOut:
    return ClusterRunOut.model_validate(run)


def _run_detail(run: ClusterRun) -> ClusterRunDetail:
    return ClusterRunDetail(
        **_run_out(run).model_dump(),
        progress=run_progress(run),
    )


def _member_rows(db: Session, cluster_id: int) -> list[tuple[ClusterMembership, FeedbackItem, FeedbackAnalysis | None]]:
    rows = db.execute(
        select(ClusterMembership, FeedbackItem, FeedbackAnalysis)
        .join(FeedbackItem, FeedbackItem.id == ClusterMembership.feedback_id)
        .outerjoin(FeedbackAnalysis, FeedbackAnalysis.id == ClusterMembership.analysis_id)
        .where(
            ClusterMembership.cluster_id == cluster_id,
            ClusterMembership.membership_status != "removed",
        )
        .order_by(ClusterMembership.similarity_score.desc().nullslast(), ClusterMembership.id)
    ).all()
    return list(rows)


def _body_excerpt(body: str | None, limit: int = 160) -> str:
    text = normalize_space(body)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _member_out(row: tuple[ClusterMembership, FeedbackItem, FeedbackAnalysis | None]) -> ClusterMemberOut:
    membership, feedback, analysis = row
    return ClusterMemberOut(
        id=membership.id,
        cluster_id=membership.cluster_id,
        feedback_id=feedback.id,
        issue_number=feedback.issue_number or 0,
        title=feedback.title or "",
        url=feedback.url,
        body_excerpt=_body_excerpt(feedback.body),
        body=feedback.body or "",
        analysis_id=analysis.id if analysis else membership.analysis_id,
        problem_unit_index=membership.problem_unit_index,
        unit=(membership.unit_snapshot or {}).get("unit") or {},
        similarity_score=membership.similarity_score,
        relationship_type=membership.relationship_type,
        membership_status=membership.membership_status,
        evidence=membership.evidence or {},
        feedback_type=analysis.feedback_type if analysis else None,
        core_problem=analysis.core_problem if analysis else None,
        analysis_status=analysis.analysis_status if analysis else None,
        created_at=membership.created_at,
    )


def _sample_issues(db: Session, cluster_ids: list[int]) -> dict[int, list[ClusterSampleIssue]]:
    if not cluster_ids:
        return {}
    rows = db.execute(
        select(
            ClusterMembership.cluster_id,
            FeedbackItem.id,
            FeedbackItem.issue_number,
            FeedbackItem.title,
        )
        .join(FeedbackItem, FeedbackItem.id == ClusterMembership.feedback_id)
        .where(
            ClusterMembership.cluster_id.in_(cluster_ids),
            ClusterMembership.membership_status != "removed",
        )
        .order_by(ClusterMembership.cluster_id, FeedbackItem.issue_number)
    ).all()
    grouped: dict[int, list[ClusterSampleIssue]] = {}
    seen: dict[int, set[int]] = {}
    for cluster_id, feedback_id, issue_number, title in rows:
        bucket = grouped.setdefault(cluster_id, [])
        seen.setdefault(cluster_id, set())
        if feedback_id in seen[cluster_id]:
            continue
        seen[cluster_id].add(feedback_id)
        if len(bucket) < 5:
            bucket.append(
                ClusterSampleIssue(
                    feedback_id=feedback_id,
                    issue_number=issue_number or 0,
                    title=title or "",
                )
            )
    return grouped


def _list_out(cluster: IssueCluster, samples: list[ClusterSampleIssue]) -> ClusterListItem:
    return ClusterListItem(
        id=cluster.id,
        name=cluster.name,
        summary=cluster.summary,
        status=cluster.status,
        feedback_type=cluster.feedback_type,
        generation_method=cluster.generation_method,
        algorithm_version=cluster.algorithm_version,
        cluster_run_id=cluster.cluster_run_id,
        member_count=cluster.member_count,
        feedback_count=cluster.feedback_count,
        avg_similarity=cluster.avg_similarity,
        doubts=list(cluster.doubts or []),
        created_at=cluster.created_at,
        updated_at=cluster.updated_at,
        sample_issues=samples,
    )


def _comparison(members: list[ClusterMemberOut]) -> ClusterComparison:
    """Shared terms / differences computed from the stored unit text."""

    if not members:
        return ClusterComparison(
            shared_terms=[], shared_labels=[], feedback_types=[], pairwise=[], differences=[]
        )

    texts = [
        " ".join(
            str(part)
            for part in (
                member.title,
                member.core_problem,
                member.unit.get("name"),
                member.unit.get("description"),
            )
            if part
        )
        for member in members
    ]
    token_sets = [Counter(tokenize(text)) for text in texts]
    shared = set(token_sets[0])
    for counter in token_sets[1:]:
        shared &= set(counter)
    shared_terms = [term for term, _ in Counter(
        {term: sum(counter[term] for counter in token_sets) for term in shared}
    ).most_common(6) if len(term) >= 2]
    shared_terms = [term for term in shared_terms if not term.isdigit()]

    types = sorted({member.feedback_type for member in members if member.feedback_type})
    labels: set[str] = set()
    differences: list[str] = []
    names = {normalize_space(member.unit.get("name")) for member in members}
    names.discard("")
    if len(names) > 1:
        differences.append(f"组内存在 {len(names)} 种不同的问题表述，需要确认是否同一底层问题。")
    if len(types) > 1:
        differences.append("反馈类型不一致：" + "、".join(types) + "。")
    scenarios = {
        normalize_space(member.unit.get("user_scenario")) for member in members
    }
    scenarios.discard("")
    if len(scenarios) > 1:
        differences.append("用户场景描述不完全一致：" + "；".join(sorted(scenarios)[:3]))

    pairwise: list[ClusterPairwise] = []
    if len(members) <= 30:
        vectors = tfidf_vectors(texts)
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                score = cosine(vectors[i], vectors[j])
                pairwise.append(
                    ClusterPairwise(
                        a_feedback_id=members[i].feedback_id,
                        b_feedback_id=members[j].feedback_id,
                        a_issue_number=members[i].issue_number,
                        b_issue_number=members[j].issue_number,
                        score=round(score, 4),
                    )
                )
        pairwise.sort(key=lambda item: item.score, reverse=True)
        pairwise = pairwise[:10]

    return ClusterComparison(
        shared_terms=shared_terms,
        shared_labels=sorted(labels),
        feedback_types=types,
        pairwise=pairwise,
        differences=differences,
    )


def _detail(db: Session, cluster: IssueCluster) -> ClusterDetail:
    members = [_member_out(row) for row in _member_rows(db, cluster.id)]
    samples = _sample_issues(db, [cluster.id]).get(cluster.id, [])
    base = _list_out(cluster, samples)
    return ClusterDetail(**base.model_dump(), members=members, comparison=_comparison(members))


def _record(
    db: Session,
    cluster: IssueCluster,
    action: str,
    before: dict[str, Any],
    reason: str | None = None,
) -> None:
    _event(db, cluster.id, action, before, _cluster_snapshot(cluster), reason)


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


@router.post("/runs", response_model=ClusterRunCreateResponse, status_code=202)
def create_clustering_run(
    payload: ClusterRunCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> ClusterRunCreateResponse:
    if payload.idempotency_key:
        existing = db.scalars(
            select(ClusterRun).where(ClusterRun.idempotency_key == payload.idempotency_key)
        ).first()
        if existing is not None:
            return ClusterRunCreateResponse(run=_run_detail(existing), reused=True)

    active = db.scalars(
        select(ClusterRun).where(ClusterRun.status.in_(["queued", "running"]))
    ).first()
    if active is not None:
        raise ApiError(
            "cluster_run_in_progress",
            "已有聚类任务正在执行，请等待完成",
            409,
            {"run_id": active.id},
        )

    parameters = {
        "threshold": payload.threshold,
        "min_cluster_size": payload.min_cluster_size,
        "archive_existing": payload.archive_existing,
        "algorithm": "tfidf_char_ngram",
        "link_mode": "strict_all_members",
    }
    run = create_run(db, parameters=parameters, idempotency_key=payload.idempotency_key)
    background_tasks.add_task(process_run, run.id)
    return ClusterRunCreateResponse(run=_run_detail(run), reused=False)


@router.get("/runs", response_model=ClusterRunListResponse)
def list_cluster_runs(
    limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)
) -> ClusterRunListResponse:
    runs = db.scalars(select(ClusterRun).order_by(ClusterRun.created_at.desc()).limit(limit)).all()
    return ClusterRunListResponse(items=[_run_out(run) for run in runs])


@router.get("/runs/{run_id}", response_model=ClusterRunDetail)
def get_cluster_run(run_id: int = Path(ge=1), db: Session = Depends(get_db)) -> ClusterRunDetail:
    return _run_detail(_run_or_404(db, run_id))


@router.post("/runs/{run_id}/retry", response_model=ClusterRunCreateResponse, status_code=202)
def retry_cluster_run(
    background_tasks: BackgroundTasks,
    run_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterRunCreateResponse:
    run = _run_or_404(db, run_id)
    if run.status not in ("failed", "completed"):
        raise ApiError("cluster_run_not_retryable", "仅失败或已完成的任务可以重试", 409)
    parameters = dict(run.parameters or {})
    parameters.pop("diagnostics", None)
    parameters.pop("skipped_unanalyzed_feedbacks", None)
    new_run = create_run(db, parameters=parameters)
    background_tasks.add_task(process_run, new_run.id)
    return ClusterRunCreateResponse(run=_run_detail(new_run), reused=False)


# ---------------------------------------------------------------------------
# Stats + list
# ---------------------------------------------------------------------------


@router.get("/stats", response_model=ClusterStatsOut)
def cluster_stats(db: Session = Depends(get_db)) -> ClusterStatsOut:
    status_rows = db.execute(
        select(IssueCluster.status, func.count()).group_by(IssueCluster.status)
    ).all()
    counts = {status: count for status, count in status_rows}

    active_scope = (
        ClusterMembership.membership_status != "removed",
        IssueCluster.status.in_(["proposed", "confirmed"]),
    )
    memberships = db.scalar(
        select(func.count())
        .select_from(ClusterMembership)
        .join(IssueCluster, IssueCluster.id == ClusterMembership.cluster_id)
        .where(*active_scope)
    ) or 0
    confirmed_memberships = db.scalar(
        select(func.count()).select_from(ClusterMembership).where(
            ClusterMembership.membership_status == "confirmed"
        )
    ) or 0
    issues_involved = db.scalar(
        select(func.count(func.distinct(ClusterMembership.feedback_id)))
        .join(IssueCluster, IssueCluster.id == ClusterMembership.cluster_id)
        .where(
            ClusterMembership.membership_status != "removed",
            IssueCluster.status.in_(["proposed", "confirmed"]),
        )
    ) or 0
    duplicate_members = db.scalar(
        select(func.count(func.distinct(ClusterMembership.feedback_id)))
        .join(IssueCluster, IssueCluster.id == ClusterMembership.cluster_id)
        .where(
            ClusterMembership.relationship_type == "exact_duplicate",
            *active_scope,
        )
    ) or 0
    # One duplicate group per active cluster that still contains exact duplicates;
    # archived proposals must not inflate the current duplicate count.
    duplicate_groups = db.scalar(
        select(func.count(func.distinct(ClusterMembership.cluster_id)))
        .join(IssueCluster, IssueCluster.id == ClusterMembership.cluster_id)
        .where(
            ClusterMembership.relationship_type == "exact_duplicate",
            *active_scope,
        )
    ) or 0
    active_clusters = (counts.get("proposed", 0) + counts.get("confirmed", 0)) or 0
    avg_size = round(memberships / active_clusters, 2) if active_clusters else 0.0

    recent_runs = db.scalars(
        select(ClusterRun).order_by(ClusterRun.created_at.desc()).limit(5)
    ).all()
    last_run = recent_runs[0] if recent_runs else None

    return ClusterStatsOut(
        confirmed_clusters=counts.get("confirmed", 0),
        proposed_clusters=counts.get("proposed", 0),
        rejected_clusters=counts.get("rejected", 0),
        archived_clusters=counts.get("archived", 0),
        total_clusters=sum(counts.values()),
        issues_involved=issues_involved,
        memberships=memberships,
        confirmed_memberships=confirmed_memberships,
        exact_duplicate_members=duplicate_members,
        duplicate_feedback_groups=duplicate_groups,
        avg_cluster_size=avg_size,
        last_run=_run_out(last_run) if last_run else None,
        recent_runs=[_run_out(run) for run in recent_runs],
        status_distribution=[
            ClusterStatusCount(value=status, count=count)
            for status, count in sorted(counts.items())
        ],
    )


@router.get("", response_model=ClusterListResponse)
def list_clusters(
    status: str | None = Query(default=None, description="proposed,confirmed,..."),
    search: str | None = Query(default=None, max_length=200),
    feedback_type: str | None = Query(default=None, max_length=64),
    min_similarity: float | None = Query(default=None, ge=0.0, le=1.0),
    sort: str = Query(default="similarity_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ClusterListResponse:
    if sort not in ("similarity_desc", "size_desc", "created_desc", "name_asc"):
        raise ApiError("invalid_sort", "不支持的排序方式", 422)

    query = select(IssueCluster)
    statuses = [value.strip() for value in (status or "proposed").split(",") if value.strip()]
    if "all" not in statuses:
        invalid = [value for value in statuses if value not in CLUSTER_STATUSES]
        if invalid:
            raise ApiError("invalid_status", "无效的聚类状态", 422, {"invalid": invalid})
        query = query.where(IssueCluster.status.in_(statuses))
    if search:
        like = f"%{search.strip()}%"
        query = query.where(or_(IssueCluster.name.ilike(like), IssueCluster.summary.ilike(like)))
    if feedback_type:
        query = query.where(IssueCluster.feedback_type == feedback_type)
    if min_similarity is not None:
        query = query.where(IssueCluster.avg_similarity >= min_similarity)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    if sort == "similarity_desc":
        query = query.order_by(IssueCluster.avg_similarity.desc().nullslast(), IssueCluster.id)
    elif sort == "size_desc":
        query = query.order_by(IssueCluster.member_count.desc(), IssueCluster.id)
    elif sort == "name_asc":
        query = query.order_by(IssueCluster.name.asc())
    else:
        query = query.order_by(IssueCluster.created_at.desc(), IssueCluster.id.desc())

    clusters = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    samples = _sample_issues(db, [cluster.id for cluster in clusters])
    total_pages = max(1, (total + page_size - 1) // page_size)

    type_rows = db.execute(
        select(IssueCluster.feedback_type, func.count())
        .where(IssueCluster.feedback_type.is_not(None))
        .group_by(IssueCluster.feedback_type)
        .order_by(func.count().desc())
    ).all()

    return ClusterListResponse(
        items=[_list_out(cluster, samples.get(cluster.id, [])) for cluster in clusters],
        pagination=Pagination(page=page, page_size=page_size, total=total, total_pages=total_pages),
        facets={
            "feedback_types": [
                FacetValue(value=value, count=count) for value, count in type_rows
            ]
        },
    )


# ---------------------------------------------------------------------------
# Detail + review
# ---------------------------------------------------------------------------


@router.get("/{cluster_id}", response_model=ClusterDetail)
def get_cluster(cluster_id: int = Path(ge=1), db: Session = Depends(get_db)) -> ClusterDetail:
    return _detail(db, _cluster_or_404(db, cluster_id))


@router.patch("/{cluster_id}", response_model=ClusterDetail)
def update_cluster(
    payload: ClusterUpdateRequest,
    cluster_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterDetail:
    cluster = _cluster_or_404(db, cluster_id)
    if cluster.status == "archived":
        raise ApiError("invalid_cluster_state", "已归档的聚类不能修改", 409)
    if payload.name is None and payload.summary is None:
        raise ApiError("empty_update", "至少需要修改一个字段", 422)
    before = _cluster_snapshot(cluster)
    if payload.name is not None:
        cluster.name = payload.name.strip()
    if payload.summary is not None:
        cluster.summary = payload.summary.strip()
    db.flush()
    _record(db, cluster, "rename", before, "人工修改聚类名称或摘要")
    db.commit()
    db.refresh(cluster)
    return _detail(db, cluster)


@router.post("/{cluster_id}/review", response_model=ClusterDetail)
def review_cluster(
    payload: ClusterReviewRequest,
    cluster_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterDetail:
    cluster = _cluster_or_404(db, cluster_id)
    before = _cluster_snapshot(cluster)
    members = db.scalars(
        select(ClusterMembership).where(
            ClusterMembership.cluster_id == cluster.id,
            ClusterMembership.membership_status != "removed",
        )
    ).all()

    if payload.action == "confirm":
        if cluster.status not in ("proposed", "rejected"):
            raise ApiError("invalid_cluster_state", "仅候选或已拒绝的聚类可以确认", 409)
        if not members:
            raise ApiError("empty_cluster", "聚类没有成员，无法确认", 409)
        conflicts = confirmed_conflicts(db, list(members), exclude_cluster_id=cluster.id)
        if conflicts:
            raise ApiError(
                "membership_conflict",
                "部分问题单元已在其他聚类中确认",
                409,
                {"conflicts": conflicts},
            )
        for member in members:
            member.membership_status = "confirmed"
        cluster.status = "confirmed"
        action = "confirm"
        reason = payload.reason
    elif payload.action == "reject":
        if cluster.status not in ("proposed", "confirmed"):
            raise ApiError("invalid_cluster_state", "仅候选或已确认的聚类可以拒绝", 409)
        for member in members:
            member.membership_status = "rejected"
        cluster.status = "rejected"
        action = "reject"
        reason = payload.reason or "人工判定这些反馈不是同一个问题"
    else:  # archive
        if cluster.status == "archived":
            raise ApiError("invalid_cluster_state", "聚类已经是归档状态", 409)
        cluster.status = "archived"
        action = "archive"
        reason = payload.reason or "人工归档"

    db.flush()
    _record(db, cluster, action, before, reason)
    db.commit()
    db.refresh(cluster)
    return _detail(db, cluster)


# ---------------------------------------------------------------------------
# Merge / split
# ---------------------------------------------------------------------------


@router.post("/merge", response_model=ClusterDetail)
def merge_clusters(payload: ClusterMergeRequest, db: Session = Depends(get_db)) -> ClusterDetail:
    target = _cluster_or_404(db, payload.target_id)
    if target.status == "archived":
        raise ApiError("invalid_cluster_state", "目标聚类已归档", 409)
    source_ids = [value for value in payload.source_ids if value != target.id]
    if not source_ids:
        raise ApiError("invalid_merge", "至少需要一个不同于目标聚类的来源聚类", 422)
    sources = [_cluster_or_404(db, source_id) for source_id in source_ids]
    if any(source.status == "archived" for source in sources):
        raise ApiError("invalid_cluster_state", "来源聚类中包含已归档的聚类", 409)

    target_members = db.scalars(
        select(ClusterMembership).where(ClusterMembership.cluster_id == target.id)
    ).all()
    existing_keys = {
        (member.feedback_id, member.analysis_id, member.problem_unit_index)
        for member in target_members
        if member.membership_status != "removed"
    }
    moved: list[int] = []
    for source in sources:
        source_members = db.scalars(
            select(ClusterMembership).where(
                ClusterMembership.cluster_id == source.id,
                ClusterMembership.membership_status != "removed",
            )
        ).all()
        if target.status == "confirmed":
            conflicts = confirmed_conflicts(
                db, list(source_members), exclude_cluster_id=source.id
            )
            if conflicts:
                raise ApiError(
                    "membership_conflict",
                    "来源聚类中的问题单元已在其他聚类确认",
                    409,
                    {"conflicts": conflicts},
                )
        before_source = _cluster_snapshot(source)
        for member in source_members:
            key = (member.feedback_id, member.analysis_id, member.problem_unit_index)
            if key in existing_keys:
                continue
            member.cluster_id = target.id
            if target.status == "confirmed":
                member.membership_status = "confirmed"
            existing_keys.add(key)
            moved.append(member.id)
        source.status = "archived"
        db.flush()
        _record(db, source, "merge_out", before_source, f"合并到聚类 #{target.id}")
    before_target = _cluster_snapshot(target)
    if payload.name:
        target.name = payload.name
    if payload.summary:
        target.summary = payload.summary
    db.flush()
    recompute_counts(db, target)
    _record(
        db,
        target,
        "merge_in",
        before_target,
        payload.reason or f"合并 {len(sources)} 个聚类，移入 {len(moved)} 个成员",
    )
    db.commit()
    db.refresh(target)
    return _detail(db, target)


@router.post("/{cluster_id}/split", response_model=ClusterDetail)
def split_cluster(
    payload: ClusterSplitRequest,
    cluster_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterDetail:
    cluster = _cluster_or_404(db, cluster_id)
    if cluster.status == "archived":
        raise ApiError("invalid_cluster_state", "已归档的聚类不能拆分", 409)
    all_members = db.scalars(
        select(ClusterMembership).where(
            ClusterMembership.cluster_id == cluster.id,
            ClusterMembership.membership_status != "removed",
        )
    ).all()
    selected = [member for member in all_members if member.id in set(payload.membership_ids)]
    if not selected:
        raise ApiError("invalid_split", "未找到可拆分的问题单元", 422)
    if len(selected) >= len(all_members):
        raise ApiError("invalid_split", "至少需要保留一个成员在原聚类中", 422)

    before = _cluster_snapshot(cluster)
    new_cluster = IssueCluster(
        name=(payload.name or f"{cluster.name}（拆分）")[:255],
        summary=payload.summary or cluster.summary,
        status="proposed",
        generation_method="manual_split",
        algorithm_version=ALGORITHM_VERSION,
        cluster_run_id=cluster.cluster_run_id,
        feedback_type=cluster.feedback_type,
        doubts=["人工拆分生成的聚类，建议补充确认。"],
    )
    db.add(new_cluster)
    db.flush()
    for member in selected:
        member.cluster_id = new_cluster.id
        member.membership_status = "pending"
    db.flush()
    recompute_counts(db, new_cluster)
    recompute_counts(db, cluster)
    _record(db, cluster, "split_out", before, payload.reason or f"拆分出聚类 #{new_cluster.id}")
    _record(
        db, new_cluster, "split_in", {}, payload.reason or f"从聚类 #{cluster.id} 拆分"
    )
    db.commit()
    db.refresh(new_cluster)
    return _detail(db, new_cluster)


# ---------------------------------------------------------------------------
# Membership management
# ---------------------------------------------------------------------------


@router.post("/{cluster_id}/members", response_model=ClusterDetail)
def add_member(
    payload: ClusterMemberAddRequest,
    cluster_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterDetail:
    cluster = _cluster_or_404(db, cluster_id)
    if cluster.status == "archived":
        raise ApiError("invalid_cluster_state", "已归档的聚类不能添加成员", 409)
    feedback = db.get(FeedbackItem, payload.feedback_id)
    if feedback is None:
        raise ApiError("feedback_not_found", "反馈不存在", 404)

    analysis = None
    if payload.analysis_id is not None:
        analysis = db.get(FeedbackAnalysis, payload.analysis_id)
        if analysis is None or analysis.feedback_id != feedback.id:
            raise ApiError("analysis_not_found", "该反馈下不存在此分析记录", 404)
        if analysis.analysis_status != "success":
            raise ApiError("analysis_not_successful", "只能使用成功的分析记录", 409)
    else:
        analysis = db.scalars(
            select(FeedbackAnalysis)
            .where(
                FeedbackAnalysis.feedback_id == feedback.id,
                FeedbackAnalysis.analysis_status == "success",
            )
            .order_by(FeedbackAnalysis.created_at.desc(), FeedbackAnalysis.id.desc())
            .limit(1)
        ).first()
        if analysis is None:
            raise ApiError("analysis_not_found", "该反馈还没有成功的 AI 分析", 404)

    result = analysis.structured_result or {}
    units = result.get("problem_units") or []
    unit = None
    if 0 <= payload.problem_unit_index < len(units) and isinstance(units[payload.problem_unit_index], dict):
        unit = units[payload.problem_unit_index]
    elif not units and payload.problem_unit_index == 0:
        unit = {
            "name": analysis.core_problem or feedback.title,
            "description": analysis.summary or (feedback.body or "")[:300],
        }
    if unit is None:
        raise ApiError("problem_unit_not_found", "该问题单元不存在", 404)

    duplicate = db.scalars(
        select(ClusterMembership).where(
            ClusterMembership.cluster_id == cluster.id,
            ClusterMembership.feedback_id == feedback.id,
            ClusterMembership.analysis_id == analysis.id,
            ClusterMembership.problem_unit_index == payload.problem_unit_index,
        )
    ).first()
    if duplicate is not None:
        raise ApiError("duplicate_membership", "该问题单元已在此聚类中", 409)

    relationship = payload.relationship_type or "same_problem"
    if relationship not in RELATIONSHIP_TYPES:
        raise ApiError("invalid_relationship", "无效的关系类型", 422)

    membership = ClusterMembership(
        cluster_id=cluster.id,
        feedback_id=feedback.id,
        analysis_id=analysis.id,
        problem_unit_index=payload.problem_unit_index,
        similarity_score=None,
        relationship_type=relationship,
        membership_status="confirmed" if cluster.status == "confirmed" else "pending",
        evidence={
            "quote": None,
            "supports": "人工添加的问题单元",
            "unit_name": unit.get("name"),
            "core_problem": analysis.core_problem,
            "issue_number": feedback.issue_number,
            "title": feedback.title,
        },
        unit_snapshot={
            "unit": unit,
            "feedback_title": feedback.title,
            "feedback_type": analysis.feedback_type,
            "issue_number": feedback.issue_number,
        },
    )
    db.add(membership)
    db.flush()
    recompute_counts(db, cluster)
    _record(
        db,
        cluster,
        "add_member",
        {},
        f"人工添加反馈 #{feedback.issue_number} 的问题单元 {payload.problem_unit_index}",
    )
    db.commit()
    db.refresh(cluster)
    return _detail(db, cluster)


@router.delete("/{cluster_id}/members/{membership_id}", response_model=ClusterDetail)
def remove_member(
    cluster_id: int = Path(ge=1),
    membership_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterDetail:
    cluster = _cluster_or_404(db, cluster_id)
    membership = db.get(ClusterMembership, membership_id)
    if membership is None or membership.cluster_id != cluster.id:
        raise ApiError("membership_not_found", "聚类成员不存在", 404)
    if membership.membership_status == "removed":
        raise ApiError("membership_already_removed", "该成员已被移除", 409)
    before = {
        "membership_id": membership.id,
        "feedback_id": membership.feedback_id,
        "status": membership.membership_status,
    }
    membership.membership_status = "removed"
    db.flush()
    recompute_counts(db, cluster)
    _record(db, cluster, "remove_member", before, "人工移除错误成员")
    db.commit()
    db.refresh(cluster)
    return _detail(db, cluster)


@router.post("/{cluster_id}/members/{membership_id}/move", response_model=ClusterDetail)
def move_member(
    payload: ClusterMemberMoveRequest,
    cluster_id: int = Path(ge=1),
    membership_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ClusterDetail:
    source = _cluster_or_404(db, cluster_id)
    target = _cluster_or_404(db, payload.target_cluster_id)
    if source.id == target.id:
        raise ApiError("invalid_move", "目标聚类与来源聚类相同", 422)
    if target.status == "archived":
        raise ApiError("invalid_cluster_state", "目标聚类已归档", 409)
    membership = db.get(ClusterMembership, membership_id)
    if membership is None or membership.cluster_id != source.id:
        raise ApiError("membership_not_found", "聚类成员不存在", 404)
    if membership.membership_status == "removed":
        raise ApiError("membership_already_removed", "该成员已被移除", 409)

    duplicate = db.scalars(
        select(ClusterMembership).where(
            ClusterMembership.cluster_id == target.id,
            ClusterMembership.feedback_id == membership.feedback_id,
            ClusterMembership.analysis_id == membership.analysis_id,
            ClusterMembership.problem_unit_index == membership.problem_unit_index,
        )
    ).first()
    if duplicate is not None:
        raise ApiError("duplicate_membership", "目标聚类已包含该问题单元", 409)

    if target.status == "confirmed":
        conflicts = confirmed_conflicts(
            db, [membership], exclude_cluster_id=target.id
        )
        if conflicts:
            raise ApiError(
                "membership_conflict",
                "该问题单元已在其他聚类确认",
                409,
                {"conflicts": conflicts},
            )

    before_source = _cluster_snapshot(source)
    before_target = _cluster_snapshot(target)
    membership.cluster_id = target.id
    if target.status == "confirmed":
        membership.membership_status = "confirmed"
    db.flush()
    recompute_counts(db, source)
    recompute_counts(db, target)
    _record(db, source, "move_out", before_source, f"成员移动到聚类 #{target.id}")
    _record(db, target, "move_in", before_target, f"从聚类 #{source.id} 移入成员")
    db.commit()
    db.refresh(target)
    return _detail(db, target)


@router.get("/{cluster_id}/events", response_model=ClusterEventsResponse)
def list_events(
    cluster_id: int = Path(ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> ClusterEventsResponse:
    _cluster_or_404(db, cluster_id)
    events = db.scalars(
        select(ClusterReviewEvent)
        .where(ClusterReviewEvent.cluster_id == cluster_id)
        .order_by(ClusterReviewEvent.created_at.desc(), ClusterReviewEvent.id.desc())
        .limit(limit)
    ).all()
    return ClusterEventsResponse(
        items=[ClusterEventOut.model_validate(event) for event in events]
    )
