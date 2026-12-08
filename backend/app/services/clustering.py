"""Stage 3: algorithmic cross-issue problem clustering.

Pipeline
--------
1. **Load problem units** – take the latest *successful* Stage 2 analysis for
   every feedback item and read its ``problem_units`` (falling back to a single
   synthetic unit when the model returned none). Feedbacks without a successful
   analysis are skipped and counted, never invented.
2. **Exact duplicates** – normalise body text (Unicode NFKC, casefold, strip
   whitespace and punctuation) and group feedbacks whose normalised body is
   identical. Original rows are never modified or deleted.
3. **Similarity candidates** – build TF-IDF vectors over CJK character
   bigrams/trigrams plus latin/number tokens, computed over a concatenation of
   title, core problem, summary and the unit's own fields. Cosine similarity
   gives a pair score.
4. **Cluster proposals** – greedy, *strict-link* growth: a unit may join a
   cluster only when its similarity to **every** existing member is at least
   the threshold. Clusters never grow transitively (A~B and B~C does not pull
   A and C together), which is the main guard against over-merging.
5. **Explainability** – every cluster stores its basis, doubts, per-member
   similarity, relationship type and a frozen snapshot of the unit text used.

Similarity is a text-algorithm score, not a probability and not accuracy.
Candidates are always persisted as ``proposed`` until a human reviews them.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import (
    ClusterMembership,
    ClusterReviewEvent,
    ClusterRun,
    FeedbackAnalysis,
    FeedbackItem,
    IssueCluster,
)

ALGORITHM = "tfidf_char_ngram"
ALGORITHM_VERSION = "stage3-v1"

DEFAULT_THRESHOLD = 0.30
DEFAULT_MIN_CLUSTER_SIZE = 2
HIGH_SIMILARITY = 0.60
MAX_UNITS_FOR_PAIRWISE = 4000

RELATIONSHIP_TYPES = (
    "exact_duplicate",
    "same_problem",
    "related_problem",
    "same_feature_area",
    "not_same_problem",
)

# Different entities in the same category (providers, file formats, operating
# systems) are a strong signal that two similar-sounding issues are *not* the
# same problem.  The guard only downgrades the proposed relationship and adds a
# doubt; it never silently merges.
ENTITY_GROUPS: dict[str, tuple[str, ...]] = {
    "模型服务商": (
        "ollama",
        "openai",
        "anthropic",
        "claude",
        "gemini",
        "deepseek",
        "azure",
        "智谱",
        "通义",
        "文心",
        "kimi",
        "siliconflow",
    ),
    "文件格式": ("pdf", "markdown", "word", "docx", "excel", "csv", "txt", "html"),
    "操作系统": ("windows", "macos", "mac os", "linux", "ubuntu", "android", "ios"),
}


# ---------------------------------------------------------------------------
# Text normalisation + tokenisation
# ---------------------------------------------------------------------------


def normalize_space(text: str | None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


def duplicate_key(text: str | None) -> str:
    """Case/width/punctuation-insensitive key for duplicate detection."""

    text = unicodedata.normalize("NFKC", text or "").casefold()
    return "".join(ch for ch in text if ch.isalnum())


_CJK_RUN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
_WORD = re.compile(r"[a-z][a-z0-9_+.#-]*|\d+(?:\.\d+)*")


def tokenize(text: str | None) -> list[str]:
    """Mixed Chinese/English tokens.

    CJK text is represented by character bigrams (single characters only for
    one-character runs), which measured better separation between Chinese
    paraphrases and unrelated reports than unigram+bigram+trigram mixtures.
    Latin text is tokenised by word.
    """

    text = normalize_space(text).lower()
    tokens: list[str] = []
    for match in _CJK_RUN.finditer(text):
        run = match.group()
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    tokens.extend(_WORD.findall(text))
    return tokens


def mentioned_entities(text: str | None) -> dict[str, set[str]]:
    """Return {category: {entity}} for known provider/format/OS entities."""

    lowered = normalize_space(text).lower()
    found: dict[str, set[str]] = {}
    for category, values in ENTITY_GROUPS.items():
        hits = {value for value in values if value in lowered}
        if hits:
            found[category] = hits
    return found


def entity_conflicts(texts: list[str]) -> list[str]:
    """Categories where different members mention different known entities."""

    per_text = [mentioned_entities(text) for text in texts]
    conflicts: list[str] = []
    for category in ENTITY_GROUPS:
        seen: set[str] = set()
        for entities in per_text:
            seen |= entities.get(category, set())
        if len(seen) >= 2:
            conflicts.append(f"{category}：" + "、".join(sorted(seen)))
    return conflicts


def tfidf_vectors(texts: list[str]) -> list[dict[str, float]]:
    """Small dependency-free TF-IDF with L2 normalisation."""

    docs = [Counter(tokenize(text)) for text in texts]
    df: Counter[str] = Counter()
    for doc in docs:
        df.update(doc.keys())
    n = len(docs) or 1
    vectors: list[dict[str, float]] = []
    for doc in docs:
        vector: dict[str, float] = {}
        for token, tf in doc.items():
            idf = math.log((1 + n) / (1 + df[token])) + 1.0
            vector[token] = (1.0 + math.log(tf)) * idf
        norm = math.sqrt(sum(value * value for value in vector.values())) or 1.0
        vectors.append({token: value / norm for token, value in vector.items()})
    return vectors


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(token, 0.0) for token, value in a.items())


# ---------------------------------------------------------------------------
# Loading problem units
# ---------------------------------------------------------------------------


@dataclass
class LoadedUnit:
    feedback_id: int
    analysis_id: int
    unit_index: int
    unit: dict[str, Any]
    feedback_title: str
    feedback_body: str
    feedback_type: str | None
    core_problem: str | None
    summary: str | None
    labels: list[str]
    issue_number: int
    evidence_quote: str | None
    evidence_supports: str | None
    vector: dict[str, float] = field(default_factory=dict)

    @property
    def key(self) -> tuple[int, int, int]:
        return (self.feedback_id, self.analysis_id, self.unit_index)

    @property
    def display_name(self) -> str:
        name = normalize_space(self.unit.get("name")) or normalize_space(self.core_problem)
        return name or normalize_space(self.feedback_title) or f"反馈 #{self.issue_number}"

    @property
    def text(self) -> str:
        """Text used for similarity: issue title, original body and unit fields.

        The original body is included because a problem unit is frequently a
        one-line summary of it; without the body, two paraphrases of the same
        report can look unrelated. It is truncated to keep long issues from
        dominating the TF-IDF vector.
        """

        parts = [
            self.feedback_title,
            self.feedback_body[:800],
            self.core_problem or "",
            self.summary or "",
            self.unit.get("name") or "",
            self.unit.get("description") or "",
            self.unit.get("user_scenario") or "",
            self.unit.get("actual_behavior") or "",
            self.unit.get("expected_behavior") or "",
            self.evidence_quote or "",
        ]
        return normalize_space(" ".join(str(part) for part in parts if part))


def _latest_analyses(db: Session) -> list[tuple[FeedbackAnalysis, FeedbackItem]]:
    latest = (
        select(FeedbackAnalysis.id)
        .where(
            FeedbackAnalysis.analysis_status == "success",
            FeedbackAnalysis.feedback_id == FeedbackItem.id,
        )
        .order_by(FeedbackAnalysis.created_at.desc(), FeedbackAnalysis.id.desc())
        .limit(1)
        .correlate(FeedbackItem)
        .scalar_subquery()
    )
    rows = db.execute(
        select(FeedbackAnalysis, FeedbackItem)
        .join(FeedbackItem, FeedbackItem.id == FeedbackAnalysis.feedback_id)
        .where(
            FeedbackAnalysis.analysis_status == "success",
            FeedbackAnalysis.id == latest,
        )
        .order_by(FeedbackAnalysis.feedback_id)
    ).all()
    return list(rows)


def _valid_quotes(analysis: FeedbackAnalysis) -> dict[int, dict[str, Any]]:
    validation = analysis.evidence_validation or {}
    checks = validation.get("checks") or []
    valid = {check.get("index"): check for check in checks if check.get("valid")}
    return {index: check for index, check in valid.items() if isinstance(index, int)}


def _unit_evidence(analysis: FeedbackAnalysis, unit: dict[str, Any]) -> tuple[str | None, str | None]:
    quotes = (analysis.structured_result or {}).get("evidence_quotes") or []
    valid = _valid_quotes(analysis)
    indexes = unit.get("evidence_quote_indexes") or []
    candidates: Iterable[int] = [idx for idx in indexes if isinstance(idx, int)]
    for index in candidates:
        if index in valid and 0 <= index < len(quotes):
            quote = quotes[index]
            return quote.get("quote"), quote.get("supports")
    if valid:
        index = sorted(valid)[0]
        if 0 <= index < len(quotes):
            quote = quotes[index]
            return quote.get("quote"), quote.get("supports")
    return None, None


def load_units(db: Session) -> tuple[list[LoadedUnit], int]:
    """Return (units, feedbacks_without_analysis)."""

    units: list[LoadedUnit] = []
    rows = _latest_analyses(db)
    analyzed_ids = {feedback.id for _, feedback in rows}
    total_ids = set(db.scalars(select(FeedbackItem.id)).all())
    skipped = len(total_ids - analyzed_ids)

    for analysis, feedback in rows:
        result = analysis.structured_result or {}
        raw_units = result.get("problem_units") or []
        if not isinstance(raw_units, list) or not raw_units:
            raw_units = [
                {
                    "name": analysis.core_problem or feedback.title,
                    "description": analysis.summary or (feedback.body or "")[:300],
                    "user_scenario": None,
                    "actual_behavior": None,
                    "expected_behavior": None,
                    "evidence_quote_indexes": [],
                    "confidence": None,
                }
            ]
        for index, unit in enumerate(raw_units):
            if not isinstance(unit, dict):
                continue
            quote, supports = _unit_evidence(analysis, unit)
            units.append(
                LoadedUnit(
                    feedback_id=feedback.id,
                    analysis_id=analysis.id,
                    unit_index=index,
                    unit=unit,
                    feedback_title=feedback.title or "",
                    feedback_body=feedback.body or "",
                    feedback_type=analysis.feedback_type,
                    core_problem=analysis.core_problem,
                    summary=analysis.summary,
                    labels=list(feedback.labels or []),
                    issue_number=feedback.issue_number or 0,
                    evidence_quote=quote,
                    evidence_supports=supports,
                )
            )
    return units, skipped


# ---------------------------------------------------------------------------
# Duplicate detection
# ---------------------------------------------------------------------------


def duplicate_feedback_groups(units: list[LoadedUnit]) -> dict[str, list[int]]:
    """Map normalised body key -> feedback ids sharing identical body text."""

    groups: dict[str, set[int]] = defaultdict(set)
    bodies: dict[int, str] = {}
    for unit in units:
        body = normalize_space(unit.feedback_body)
        if len(duplicate_key(body)) < 8:
            continue
        groups[duplicate_key(body)].add(unit.feedback_id)
        bodies[unit.feedback_id] = body
    return {key: sorted(ids) for key, ids in groups.items() if len(ids) > 1}


# ---------------------------------------------------------------------------
# Candidate generation
# ---------------------------------------------------------------------------


@dataclass
class Candidate:
    members: list[LoadedUnit]
    relationship: str
    scores: list[float]
    doubts: list[str]
    basis: dict[str, Any]
    relations: list[str] | None = None


def _clean_display_name(value: str) -> str:
    return value.strip().strip("。；;，,、 ").strip()


def _cluster_name(members: list[LoadedUnit]) -> str:
    names = [_clean_display_name(member.display_name) for member in members if member.display_name]
    names = [name for name in names if name]
    if not names:
        return "未命名问题组"
    counter = Counter(names)
    name = counter.most_common(1)[0][0]
    if len(name) > 42:
        name = name[:41] + "…"
    return name


def _majority_type(members: list[LoadedUnit]) -> str | None:
    types = [member.feedback_type for member in members if member.feedback_type]
    if not types:
        return None
    return Counter(types).most_common(1)[0][0]


def _cluster_doubts(
    members: list[LoadedUnit], scores: list[float], threshold: float
) -> list[str]:
    doubts: list[str] = []
    low = min(scores) if scores else 0.0
    if low < threshold + 0.08:
        doubts.append(
            f"组内最低文本相似度 {low:.2f}，接近阈值 {threshold:.2f}，建议人工核对是否同一问题。"
        )
    types = {member.feedback_type for member in members if member.feedback_type}
    if len(types) > 1:
        doubts.append("组内包含不同反馈类型：" + "、".join(sorted(types)) + "，可能只是相关而非同一问题。")
    scenarios = {normalize_space(member.unit.get("user_scenario")) for member in members}
    scenarios.discard("")
    if len(scenarios) > 1:
        doubts.append("不同成员描述的用户场景不完全一致，合并前需确认场景是否相同。")
    if len(members) >= 4:
        doubts.append("成员数较多，算法采用严格全连接约束，仍建议逐条抽查证据。")
    return doubts


def _relationship(score: float, duplicate: bool, conflicts: list[str] | None = None) -> str:
    if duplicate:
        return "exact_duplicate"
    if conflicts:
        # Same wording but different provider/format/OS: propose as related,
        # never as the same problem.
        return "related_problem"
    if score >= HIGH_SIMILARITY:
        return "same_problem"
    return "related_problem"


def build_candidates(
    units: list[LoadedUnit],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    min_cluster_size: int = DEFAULT_MIN_CLUSTER_SIZE,
) -> tuple[list[Candidate], dict[str, Any]]:
    """Generate candidate clusters.

    Returns ``(candidates, diagnostics)``. Diagnostics record how many pairs
    were skipped by the transitivity guard, which is surfaced to the reviewer.
    """

    groups = duplicate_feedback_groups(units)
    duplicate_of: dict[int, str] = {}
    for key, feedback_ids in groups.items():
        for feedback_id in feedback_ids:
            duplicate_of[feedback_id] = key

    # One TF-IDF space for every unit so duplicate candidates and the
    # near-duplicate attachment step compare vectors from the same model.
    for unit, vector in zip(units, tfidf_vectors([item.text for item in units])):
        unit.vector = vector

    candidates: list[Candidate] = []
    claimed: set[tuple[int, int, int]] = set()

    # Layer 1: exact duplicates (feedback level, all units included).
    for key, feedback_ids in sorted(groups.items()):
        members = [unit for unit in units if unit.feedback_id in feedback_ids]
        if len({unit.feedback_id for unit in members}) < 2:
            continue
        candidates.append(
            Candidate(
                members=members,
                relationship="exact_duplicate",
                relations=["exact_duplicate"] * len(members),
                scores=[1.0] * len(members),
                doubts=["正文在标准化后完全一致；请确认是否同一用户重复提交或转载。"],
                basis={
                    "method": "normalized_body_equality",
                    "note": "Unicode NFKC + casefold + 去空白/标点后正文完全相同",
                },
            )
        )
        claimed.update(unit.key for unit in members)

    # Layer 2: similarity candidates over the remaining units.
    remaining = [unit for unit in units if unit.key not in claimed]

    pairs: list[tuple[float, int, int]] = []
    truncated = len(remaining) > MAX_UNITS_FOR_PAIRWISE
    if not truncated:
        for i in range(len(remaining)):
            for j in range(i + 1, len(remaining)):
                a, b = remaining[i], remaining[j]
                if a.feedback_id == b.feedback_id:
                    continue
                key_a = duplicate_of.get(a.feedback_id)
                key_b = duplicate_of.get(b.feedback_id)
                if key_a is not None and key_a == key_b:
                    continue
                score = cosine(a.vector, b.vector)
                if score >= threshold:
                    pairs.append((score, i, j))
    pairs.sort(reverse=True)

    cluster_members: dict[int, list[int]] = {}
    assignment: dict[int, int] = {}
    cluster_scores: dict[int, list[float]] = defaultdict(list)
    skipped_transitive = 0
    skipped_entity_conflict = 0
    next_cluster = 0

    def similarity_to_all(index: int, members: list[int]) -> float:
        return min(cosine(remaining[index].vector, remaining[other].vector) for other in members)

    for score, i, j in pairs:
        ci, cj = assignment.get(i), assignment.get(j)
        if ci is not None and cj is not None:
            if ci != cj:
                skipped_transitive += 1
            continue
        if ci is None and cj is None:
            if entity_conflicts([remaining[i].text, remaining[j].text]):
                skipped_entity_conflict += 1
                continue
            cluster_id = next_cluster
            next_cluster += 1
            cluster_members[cluster_id] = [i, j]
            assignment[i] = assignment[j] = cluster_id
            cluster_scores[cluster_id].extend([score, score])
            continue
        anchor, newcomer = (i, j) if ci is not None else (j, i)
        cluster_id = assignment[anchor]
        members = cluster_members[cluster_id]
        if entity_conflicts([remaining[other].text for other in members] + [remaining[newcomer].text]):
            skipped_entity_conflict += 1
            continue
        if similarity_to_all(newcomer, members) < threshold:
            skipped_transitive += 1
            continue
        score_to_members = similarity_to_all(newcomer, members)
        members.append(newcomer)
        assignment[newcomer] = cluster_id
        cluster_scores[cluster_id].append(score_to_members)

    for cluster_id, indexes in cluster_members.items():
        if len(indexes) < min_cluster_size:
            continue
        members = [remaining[index] for index in indexes]
        scores = [round(value, 4) for value in cluster_scores[cluster_id]]
        avg = sum(scores) / len(scores)
        conflicts = entity_conflicts([member.text for member in members])
        doubts = _cluster_doubts(members, scores, threshold)
        if conflicts:
            doubts.append(
                "组内提到不同实体（" + "；".join(conflicts) + "），可能只是相似表述而非同一问题。"
            )
        relation = _relationship(min(scores), False, conflicts)
        candidates.append(
            Candidate(
                members=members,
                relations=[relation] * len(members),
                relationship=relation,
                scores=scores,
                doubts=doubts,
                basis={
                    "method": "tfidf_cosine",
                    "threshold": threshold,
                    "link_mode": "strict_all_members",
                    "avg_similarity": round(avg, 4),
                    "min_similarity": round(min(scores), 4),
                    "entity_conflicts": conflicts,
                    "note": "TF-IDF（中文字符 bigram + 英文词）× 余弦相似度；加入新成员需与组内所有成员均达到阈值",
                },
            )
        )

    # Attach near-duplicate units to exact-duplicate candidates when the whole
    # group is similar enough. Exact pairs are never used to seed Layer 2, so
    # without this step a paraphrase of a duplicated report would stay orphaned.
    exact_indexes = [
        index for index, candidate in enumerate(candidates) if candidate.relationship == "exact_duplicate"
    ]
    assigned = {unit.key for indexes in cluster_members.values() for unit in [remaining[i] for i in indexes]}
    attached = 0
    for unit in remaining:
        if unit.key in assigned:
            continue
        for index in exact_indexes:
            candidate = candidates[index]
            if entity_conflicts([member.text for member in candidate.members] + [unit.text]):
                continue
            scores_to_group = [cosine(unit.vector, member.vector) for member in candidate.members]
            if not scores_to_group or min(scores_to_group) < threshold:
                continue
            score = round(min(scores_to_group), 4)
            candidate.members.append(unit)
            candidate.scores.append(score)
            candidate.relations.append(_relationship(score, False))
            candidate.basis["avg_similarity"] = round(
                sum(candidate.scores) / len(candidate.scores), 4
            )
            candidate.basis["min_similarity"] = round(min(candidate.scores), 4)
            assigned.add(unit.key)
            attached += 1
            break

    diagnostics = {
        "duplicate_groups": len(groups),
        "attached_to_duplicates": attached,
        "units": len(units),
        "candidate_pairs": len(pairs),
        "skipped_transitive": skipped_transitive,
        "skipped_entity_conflict": skipped_entity_conflict,
        "truncated": truncated,
        "threshold": threshold,
        "min_cluster_size": min_cluster_size,
    }
    return candidates, diagnostics


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


def _event(
    db: Session,
    cluster_id: int,
    action: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
) -> None:
    db.add(
        ClusterReviewEvent(
            cluster_id=cluster_id,
            action=action,
            reason=reason,
            before_state=before or {},
            after_state=after or {},
            created_at=datetime.now(timezone.utc),
        )
    )


def _cluster_snapshot(cluster: IssueCluster) -> dict[str, Any]:
    return {
        "id": cluster.id,
        "name": cluster.name,
        "summary": cluster.summary,
        "status": cluster.status,
        "member_count": cluster.member_count,
        "feedback_count": cluster.feedback_count,
    }


def _summary(members: list[LoadedUnit], avg: float) -> str:
    names = [_clean_display_name(unit.display_name) for unit in members]
    names = [name for name in names if name]
    distinct = len(set(names))
    feedbacks = len({unit.feedback_id for unit in members})
    head = "；".join(list(dict.fromkeys(names))[:3])
    if len(head) > 120:
        head = head[:119] + "…"
    return (
        f"{feedbacks} 条反馈的 {len(members)} 个问题单元指向同一类问题：{head}。"
        f"算法平均相似度 {avg:.2f}（文本相似度，非概率）。"
        + (f"组内共 {distinct} 种不同表述。" if distinct > 1 else "")
    )


def _persist_candidate(db: Session, run: ClusterRun, candidate: Candidate, threshold: float) -> IssueCluster:
    members = candidate.members
    scores = candidate.scores
    avg = sum(scores) / len(scores)
    cluster = IssueCluster(
        name=_cluster_name(members),
        summary=_summary(members, avg),
        status="proposed",
        generation_method="algorithmic",
        algorithm_version=ALGORITHM_VERSION,
        cluster_run_id=run.id,
        feedback_type=_majority_type(members),
        member_count=len(members),
        feedback_count=len({unit.feedback_id for unit in members}),
        avg_similarity=round(avg, 4),
        doubts=candidate.doubts,
    )
    db.add(cluster)
    db.flush()
    for position, (unit, score) in enumerate(zip(members, scores)):
        db.add(
            ClusterMembership(
                cluster_id=cluster.id,
                feedback_id=unit.feedback_id,
                analysis_id=unit.analysis_id,
                problem_unit_index=unit.unit_index,
                similarity_score=round(float(score), 4),
                relationship_type=(
                    candidate.relations[position]
                    if candidate.relations
                    else candidate.relationship
                ),
                membership_status="pending",
                evidence={
                    "quote": unit.evidence_quote,
                    "supports": unit.evidence_supports,
                    "unit_name": unit.unit.get("name"),
                    "core_problem": unit.core_problem,
                    "issue_number": unit.issue_number,
                    "title": unit.feedback_title,
                },
                unit_snapshot={
                    "unit": unit.unit,
                    "feedback_title": unit.feedback_title,
                    "feedback_type": unit.feedback_type,
                    "issue_number": unit.issue_number,
                },
            )
        )
    db.add(
        ClusterReviewEvent(
            cluster_id=cluster.id,
            action="created",
            before_state={},
            after_state={
                **_cluster_snapshot(cluster),
                "status": "proposed",
                "member_count": len(members),
                "basis": candidate.basis,
                "scores": scores,
            },
            reason="算法生成的候选聚类，等待人工审核",
        )
    )
    return cluster


def archive_old_proposals(db: Session, reason: str = "新的聚类任务已生成，旧候选自动归档") -> int:
    old = db.scalars(select(IssueCluster).where(IssueCluster.status == "proposed")).all()
    for cluster in old:
        before = _cluster_snapshot(cluster)
        cluster.status = "archived"
        db.flush()
        _event(db, cluster.id, "auto_archive", before, _cluster_snapshot(cluster), reason)
    return len(old)


def create_run(
    db: Session,
    *,
    parameters: dict[str, Any],
    idempotency_key: str | None = None,
) -> ClusterRun:
    run = ClusterRun(
        status="queued",
        algorithm=ALGORITHM,
        algorithm_version=ALGORITHM_VERSION,
        parameters=parameters,
        idempotency_key=idempotency_key,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def process_run(run_id: int) -> None:
    """Execute one clustering run in a background task."""

    with SessionLocal() as db:
        run = db.get(ClusterRun, run_id)
        if run is None:
            return
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        db.commit()
        try:
            params = run.parameters or {}
            threshold = float(params.get("threshold", DEFAULT_THRESHOLD))
            min_size = int(params.get("min_cluster_size", DEFAULT_MIN_CLUSTER_SIZE))

            units, skipped = load_units(db)
            run.total_items = len(units)
            db.flush()

            if params.get("archive_existing", True):
                archive_old_proposals(db)

            candidates, diagnostics = build_candidates(
                units, threshold=threshold, min_cluster_size=min_size
            )
            for candidate in candidates:
                _persist_candidate(db, run, candidate, threshold)

            run.candidate_count = len(candidates)
            run.processed_items = len(units)
            run.parameters = {
                **params,
                "skipped_unanalyzed_feedbacks": skipped,
                "diagnostics": diagnostics,
            }
            run.status = "completed"
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:  # noqa: BLE001 - persist any failure for the UI
            db.rollback()
            run = db.get(ClusterRun, run_id)
            if run is not None:
                run.status = "failed"
                run.error_message = f"{type(exc).__name__}: {exc}"
                run.finished_at = datetime.now(timezone.utc)
                db.commit()


def run_progress(run: ClusterRun) -> float:
    if run.status == "completed":
        return 1.0
    if run.total_items <= 0:
        return 0.0
    return round(run.processed_items / run.total_items, 4)


# ---------------------------------------------------------------------------
# Membership helpers used by the API
# ---------------------------------------------------------------------------


def recompute_counts(db: Session, cluster: IssueCluster) -> None:
    members = db.scalars(
        select(ClusterMembership).where(
            ClusterMembership.cluster_id == cluster.id,
            ClusterMembership.membership_status != "removed",
        )
    ).all()
    cluster.member_count = len(members)
    cluster.feedback_count = len({member.feedback_id for member in members})
    scores = [member.similarity_score for member in members if member.similarity_score is not None]
    cluster.avg_similarity = round(sum(scores) / len(scores), 4) if scores else None
    db.flush()


def confirmed_conflicts(
    db: Session, members: list[ClusterMembership], exclude_cluster_id: int | None = None
) -> list[dict[str, Any]]:
    """Return members already confirmed in a different cluster."""

    conflicts: list[dict[str, Any]] = []
    for member in members:
        query = select(ClusterMembership).where(
            ClusterMembership.feedback_id == member.feedback_id,
            ClusterMembership.analysis_id == member.analysis_id,
            ClusterMembership.problem_unit_index == member.problem_unit_index,
            ClusterMembership.membership_status == "confirmed",
        )
        if exclude_cluster_id is not None:
            query = query.where(ClusterMembership.cluster_id != exclude_cluster_id)
        existing = db.scalars(query).first()
        if existing is not None:
            conflicts.append(
                {
                    "feedback_id": member.feedback_id,
                    "problem_unit_index": member.problem_unit_index,
                    "cluster_id": existing.cluster_id,
                }
            )
    return conflicts
