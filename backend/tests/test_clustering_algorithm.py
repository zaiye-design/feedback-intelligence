"""Unit tests for the Stage 3 clustering algorithm (no database)."""

from __future__ import annotations

import pytest

from app.services import clustering
from app.services.clustering import (
    DEFAULT_THRESHOLD,
    LoadedUnit,
    build_candidates,
    cosine,
    duplicate_key,
    duplicate_feedback_groups,
    entity_conflicts,
    normalize_space,
    tfidf_vectors,
)


def make_unit(
    feedback_id: int,
    *,
    title: str,
    body: str,
    name: str,
    unit_index: int = 0,
    analysis_id: int = 1,
    feedback_type: str = "Bug",
    scenario: str | None = None,
) -> LoadedUnit:
    return LoadedUnit(
        feedback_id=feedback_id,
        analysis_id=analysis_id,
        unit_index=unit_index,
        unit={
            "name": name,
            "description": name,
            "user_scenario": scenario,
            "actual_behavior": name,
            "expected_behavior": None,
            "evidence_quote_indexes": [],
        },
        feedback_title=title,
        feedback_body=body,
        feedback_type=feedback_type,
        core_problem=name,
        summary=name,
        labels=["bug"],
        issue_number=feedback_id,
        evidence_quote=None,
        evidence_supports=None,
    )


def clustered_feedback_ids(candidates) -> set[frozenset[int]]:
    return {frozenset(member.feedback_id for member in candidate.members) for candidate in candidates}


# ---------------------------------------------------------------------------
# Layer 1: duplicate detection
# ---------------------------------------------------------------------------


def test_identical_body_is_exact_duplicate() -> None:
    units = [
        make_unit(1, title="启动白屏", body="升级后启动直接白屏，无法进入主界面。", name="启动白屏"),
        make_unit(2, title="开机白屏", body="升级后启动直接白屏，无法进入主界面。", name="启动白屏"),
    ]
    candidates, diagnostics = build_candidates(units)

    assert len(candidates) == 1
    assert candidates[0].relationship == "exact_duplicate"
    assert {member.issue_number for member in candidates[0].members} == {1, 2}
    assert diagnostics["duplicate_groups"] == 1


def test_paraphrase_attaches_to_exact_duplicate_cluster() -> None:
    body = "在设置中配置本地 Ollama 地址后，对话时提示连接失败，日志显示 ECONNREFUSED。"
    paraphrase = "在设置中配置本地 Ollama 地址后，发送对话提示连接失败，错误日志为 ECONNREFUSED。"
    units = [
        make_unit(1, title="无法连接 Ollama", body=body, name="无法连接本地 Ollama 服务"),
        make_unit(2, title="Ollama 连不上", body=body, name="Ollama 一直连接不上"),
        make_unit(3, title="添加 Ollama 后连接失败", body=paraphrase, name="添加 Ollama 地址后连接失败"),
        make_unit(4, title="深色模式", body="深色模式什么时候支持？晚上太刺眼。", name="希望支持深色模式"),
    ]
    # Small corpora produce higher IDF weights; use an explicit low threshold
    # so the test exercises the attachment step rather than corpus size.
    candidates, diagnostics = build_candidates(units, threshold=0.30)

    assert diagnostics["duplicate_groups"] == 1
    assert diagnostics["attached_to_duplicates"] == 1
    target = next(c for c in candidates if c.relationship == "exact_duplicate")
    assert {m.feedback_id for m in target.members} == {1, 2, 3}
    relations = {m.feedback_id: r for m, r in zip(target.members, target.relations or [])}
    scores = {m.feedback_id: s for m, s in zip(target.members, target.scores)}
    assert relations[1] == "exact_duplicate"
    assert relations[2] == "exact_duplicate"
    assert relations[3] in {"same_problem", "related_problem"}
    assert 0.30 <= scores[3] < 1.0
    assert min(target.scores) < 1.0


def test_duplicate_tolerates_whitespace_case_and_width() -> None:
    units = [
        make_unit(1, title="Export fails", body="Export  to Markdown fails.", name="导出失败"),
        make_unit(2, title="导出失败", body="  export to markdown   FAILS． ", name="导出失败"),
    ]
    assert duplicate_key(normalize_space(units[0].feedback_body)) == duplicate_key(
        normalize_space(units[1].feedback_body)
    )
    candidates, _ = build_candidates(units)
    assert len(candidates) == 1
    assert candidates[0].relationship == "exact_duplicate"


def test_same_title_different_body_is_not_duplicate() -> None:
    units = [
        make_unit(1, title="启动白屏", body="升级后启动白屏。", name="启动白屏"),
        make_unit(2, title="启动白屏", body="Windows 下无法连接 Ollama 服务，提示 ECONNREFUSED。", name="Ollama 连接失败"),
    ]
    candidates, _ = build_candidates(units)
    assert all(candidate.relationship != "exact_duplicate" for candidate in candidates)
    assert frozenset({1, 2}) not in clustered_feedback_ids(candidates)


def test_duplicate_groups_ignore_short_bodies() -> None:
    units = [
        make_unit(1, title="a", body="白屏", name="白屏"),
        make_unit(2, title="b", body="白屏", name="白屏"),
    ]
    assert duplicate_feedback_groups(units) == {}


# ---------------------------------------------------------------------------
# Layer 2/3: similarity candidates
# ---------------------------------------------------------------------------


def test_chinese_similar_problems_are_clustered() -> None:
    units = [
        make_unit(
            1,
            title="无法连接 Ollama",
            body="无法连接本地 Ollama 服务，提示连接失败。",
            name="本地模型连接失败",
        ),
        make_unit(
            2,
            title="Ollama 一直连不上",
            body="无法连接本地 Ollama 服务，一直提示连接失败。",
            name="本地模型连接失败",
        ),
    ]
    candidates, _ = build_candidates(units)
    assert frozenset({1, 2}) in clustered_feedback_ids(candidates)
    candidate = next(
        item
        for item in candidates
        if {member.feedback_id for member in item.members} == {1, 2}
    )
    assert candidate.relationship in {"same_problem", "related_problem"}
    assert all(score >= DEFAULT_THRESHOLD for score in candidate.scores)


def test_english_similar_problems_are_clustered() -> None:
    units = [
        make_unit(
            1,
            title="Markdown export fails",
            body="Export to Markdown fails with encoding error.",
            name="Markdown export encoding error",
        ),
        make_unit(
            2,
            title="Markdown export broken",
            body="Export to Markdown failed with an encoding error.",
            name="Markdown export encoding error",
        ),
    ]
    candidates, _ = build_candidates(units)
    assert frozenset({1, 2}) in clustered_feedback_ids(candidates)


def test_mixed_chinese_english_similar_problems_are_clustered() -> None:
    units = [
        make_unit(
            1,
            title="导出 Markdown 乱码",
            body="导出 Markdown 时出现中文乱码。",
            name="Markdown 导出中文乱码",
        ),
        make_unit(
            2,
            title="Markdown 中文乱码",
            body="导出 Markdown 时中文乱码。",
            name="Markdown 导出中文乱码",
        ),
    ]
    candidates, _ = build_candidates(units)
    assert frozenset({1, 2}) in clustered_feedback_ids(candidates)


def test_same_keywords_but_different_provider_not_merged() -> None:
    units = [
        make_unit(
            1,
            title="无法连接 Ollama",
            body="无法连接 Ollama 服务，提示连接失败。",
            name="模型服务连接失败",
        ),
        make_unit(
            2,
            title="无法连接 OpenAI",
            body="无法连接 OpenAI 服务，提示连接失败。",
            name="模型服务连接失败",
        ),
        make_unit(
            3,
            title="无法连接 Ollama 2",
            body="无法连接 Ollama 服务，一直提示连接失败。",
            name="模型服务连接失败",
        ),
    ]
    candidates, diagnostics = build_candidates(units)

    assert diagnostics["skipped_entity_conflict"] >= 1
    for candidate in candidates:
        providers = {
            member.issue_number for member in candidate.members if member.issue_number in (1, 2)
        }
        assert not ({1, 2} <= providers)
    # Ollama issues 1+3 may cluster; OpenAI (2) must stay out.
    for candidate in candidates:
        ids = {member.issue_number for member in candidate.members}
        assert not ({1, 3} <= ids and 2 in ids)


def test_related_but_different_problem_is_not_same_problem() -> None:
    units = [
        make_unit(1, title="希望增加深色模式", body="希望增加深色模式。", name="深色模式需求", feedback_type="功能需求"),
        make_unit(2, title="深色模式文字看不清", body="深色模式导致文字看不清。", name="深色模式显示问题"),
    ]
    candidates, _ = build_candidates(units)
    for candidate in candidates:
        assert candidate.relationship != "same_problem"
        if candidate.relationship == "related_problem":
            assert candidate.doubts


def test_units_from_same_feedback_are_never_clustered() -> None:
    units = [
        make_unit(1, title="多问题反馈", body="界面卡顿。另外导出失败。", name="界面卡顿", unit_index=0),
        make_unit(1, title="多问题反馈", body="界面卡顿。另外导出失败。", name="界面卡顿", unit_index=1),
    ]
    candidates, _ = build_candidates(units)
    assert candidates == []


def test_empty_dataset() -> None:
    candidates, diagnostics = build_candidates([])
    assert candidates == []
    assert diagnostics["units"] == 0
    assert diagnostics["candidate_pairs"] == 0


def test_missing_analysis_units_are_not_invented() -> None:
    # load_units() is covered by API tests; here we only ensure a single unit
    # can never form a cluster on its own.
    units = [make_unit(1, title="只有一条", body="只有一条反馈。", name="孤立问题")]
    candidates, _ = build_candidates(units)
    assert candidates == []


def test_threshold_boundary_controls_candidate_generation() -> None:
    first = make_unit(1, title="界面卡顿", body="切换话题时界面明显卡顿。", name="切换话题卡顿")
    second = make_unit(2, title="界面很卡", body="切换话题时界面会卡顿。", name="切换话题卡顿")
    vectors = tfidf_vectors([first.text, second.text])
    score = cosine(vectors[0], vectors[1])

    above, _ = build_candidates([first, second], threshold=round(score - 0.01, 4))
    below, _ = build_candidates([first, second], threshold=round(score + 0.05, 4))

    assert len(above) == 1
    assert below == []


def test_min_cluster_size_filters_pairs() -> None:
    units = [
        make_unit(1, title="界面卡顿", body="切换话题时界面明显卡顿。", name="切换话题卡顿"),
        make_unit(2, title="界面很卡", body="切换话题时界面会卡顿。", name="切换话题卡顿"),
    ]
    candidates, _ = build_candidates(units, min_cluster_size=3)
    assert candidates == []


def test_transitivity_guard_does_not_merge_indirect_neighbours(monkeypatch: pytest.MonkeyPatch) -> None:
    a = make_unit(1, title="A", body="alpha beta gamma", name="A")
    b = make_unit(2, title="B", body="beta gamma delta", name="B")
    c = make_unit(3, title="C", body="gamma delta epsilon", name="C")
    vectors = {
        a.text: {"a": 1.0},
        b.text: {"a": 0.8, "b": 0.6},
        c.text: {"b": 1.0},
    }

    def fake_vectors(texts: list[str]) -> list[dict[str, float]]:
        return [vectors[text] for text in texts]

    monkeypatch.setattr(clustering, "tfidf_vectors", fake_vectors)

    candidates, diagnostics = build_candidates([a, b, c], threshold=0.6)

    assert diagnostics["skipped_transitive"] >= 1
    for candidate in candidates:
        ids = {member.feedback_id for member in candidate.members}
        assert not ({1, 3} <= ids)


def test_entity_conflicts_are_detected() -> None:
    conflicts = entity_conflicts(
        [
            "无法连接 Ollama 服务",
            "无法连接 OpenAI 服务",
        ]
    )
    assert conflicts and "模型服务商" in conflicts[0]
    assert entity_conflicts(["导出 PDF 失败", "导出 PDF 时乱码"]) == []


def test_candidate_contains_traceable_evidence() -> None:
    units = [
        make_unit(1, title="无法连接 Ollama", body="无法连接本地 Ollama 服务，提示连接失败。", name="本地模型连接失败"),
        make_unit(2, title="Ollama 连不上", body="无法连接本地 Ollama 服务，一直提示连接失败。", name="本地模型连接失败"),
    ]
    candidates, _ = build_candidates(units)
    assert candidates
    candidate = candidates[0]
    assert candidate.basis["method"] == "tfidf_cosine"
    assert candidate.basis["link_mode"] == "strict_all_members"
    assert candidate.basis["min_similarity"] >= DEFAULT_THRESHOLD
    for member in candidate.members:
        assert member.feedback_id and member.analysis_id
        assert member.unit_index >= 0
