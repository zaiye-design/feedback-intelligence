"""Evidence quality assessment (Stage 3.7).

Verbatim matching (``exact_match``) answers "does this sentence exist in the
body?".  It does not answer "does this sentence support the conclusion?".
This module adds rule-based quality signals:

* ``informative``  — contains meaningful content, not just a version number,
  OS name, heading or generic filler.
* ``relevance_auto`` — lexical overlap with the conclusion it supports.  This is
  a heuristic, not a semantic judgement; anything ambiguous is marked for
  manual review instead of being scored as correct.
* ``sufficient`` — at least one informative + relevant quote per problem unit.

The rules never delete or hide quotes.  Low-quality quotes stay in the list and
lower the verdict; ``exact_match`` status is computed separately.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MIN_INFORMATIVE_CHARS = 8

_VERSION_ONLY = re.compile(r"^v?\d+(?:\.\d+){1,3}(?:[-+][\w.]+)?$", re.I)
_OS_ONLY = re.compile(
    r"^(?:windows|win(?:dows)?\s*\d*|macos|mac os|osx|linux|ubuntu|debian|android|ios|"
    r"harmonyos|鸿蒙)(?:\s*\d+(?:\.\d+)*)?$",
    re.I,
)
_HEADING = re.compile(r"^#{1,6}\s*\S+$|^(?:platform|version|environment|环境|版本|平台)[:：]?$", re.I)
_GENERIC_FILLER = re.compile(
    r"^(?:解决问题|有问题|无法使用|不能使用|报错|失败|不行|没用|同上|一样|me too|\+1)$", re.I
)
_TOKEN_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is",
    "are", "was", "were", "it", "this", "that", "be", "as", "at", "by", "from",
    "问题", "用户", "反馈", "使用", "时候", "出现", "无法", "不能", "可以", "需要",
    "我们", "他们", "这个", "那个", "以及", "但是", "因为", "所以", "如果", "就是",
}


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u3000", " ")).strip()


def _tokens(text: str) -> set[str]:
    """CJK bigrams + latin words, enough for a transparent lexical overlap."""
    lowered = _normalise(text).lower()
    words = {w for w in re.findall(r"[a-z][a-z0-9_\-.]{1,}", lowered)}
    cjk = "".join(re.findall(r"[\u4e00-\u9fff]", lowered))
    bigrams = {cjk[i : i + 2] for i in range(max(0, len(cjk) - 1))}
    return {t for t in words | bigrams if t not in _TOKEN_STOPWORDS and len(t) >= 2}


def is_informative(quote: str) -> tuple[bool, str]:
    q = _normalise(quote)
    if _VERSION_ONLY.match(q):
        return False, "仅为版本号，不能单独作为问题证据"
    if _OS_ONLY.match(q):
        return False, "仅为操作系统名称，不能单独作为问题证据"
    if len(q) < MIN_INFORMATIVE_CHARS:
        return False, "过短，缺少有效信息"
    if _HEADING.match(q):
        return False, "仅为标题或字段名"
    if _GENERIC_FILLER.match(q):
        return False, "仅为通用情绪表达，无具体信息"
    # A string that is only labels separated by punctuation is low value.
    if re.fullmatch(r"[\w\s.,，、/|:：()（）\-]+", q) and len(_tokens(q)) <= 2:
        return False, "仅包含零散词或标签"
    return True, "包含可核对的描述信息"


def relevance_auto(quote: str, conclusion: str) -> tuple[float, bool]:
    """Lexical overlap between a quote and the conclusion it supports.

    Returns (score, relevant).  The score is an auto heuristic only; callers
    must label it as such and route ambiguous cases to manual review.
    """
    q_tokens = _tokens(quote)
    c_tokens = _tokens(conclusion)
    if not q_tokens or not c_tokens:
        return 0.0, False
    overlap = q_tokens & c_tokens
    score = len(overlap) / max(1, min(len(q_tokens), len(c_tokens)))
    return round(score, 3), score >= 0.15 or len(overlap) >= 2


@dataclass
class QuoteAssessment:
    index: int
    exact_match: bool
    informative: bool
    relevance_score: float
    relevant: bool
    notes: list[str] = field(default_factory=list)

    @property
    def acceptable(self) -> bool:
        return self.exact_match and self.informative and self.relevant

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "exact_match": self.exact_match,
            "informative": self.informative,
            "relevance_auto": self.relevance_score,
            "relevant": self.relevant,
            "acceptable": self.acceptable,
            "notes": self.notes,
        }


def evaluate_quote(quote: str, *, supports: str = "") -> dict:
    """Convenience wrapper for a single quote (used by tests and tooling)."""
    informative, reason = is_informative(quote)
    score, relevant = relevance_auto(quote, supports or quote)
    return {
        "quote": quote,
        "exact_match": True,  # caller normally passes an already-verified quote
        "informative": informative,
        "relevance_auto": score,
        "relevant": relevant,
        "reason": reason,
    }


def assess_quotes(
    quotes: list[dict],
    *,
    core_problem: str,
    units: list[dict],
) -> dict:
    """Assess already exact-match-checked quotes.

    ``quotes`` items need ``index``, ``quote``, ``supports``, ``valid`` and
    ``related_unit``.  ``units`` need ``name`` and ``description``.
    """
    assessments: list[QuoteAssessment] = []
    unit_hits: dict[int, int] = {i: 0 for i in range(len(units))}
    for item in quotes:
        index = int(item.get("index", 0))
        quote = item.get("quote") or ""
        supports = item.get("supports") or ""
        exact = bool(item.get("valid"))
        informative, reason = is_informative(quote)
        score, relevant = relevance_auto(quote, f"{supports} {core_problem}")
        notes = [reason]
        if not relevant:
            notes.append("与所支持的结论词面重合不足，需人工判断相关性")

        related = item.get("related_unit")
        if isinstance(related, int) and related in unit_hits:
            target = f"{units[related].get('name', '')} {units[related].get('description', '')}"
            unit_score, unit_relevant = relevance_auto(quote, target)
            if unit_relevant:
                score = max(score, unit_score)
                relevant = True
                if not relevant:
                    notes.append("与问题单元相关")
            if exact and informative and relevant:
                unit_hits[related] += 1

        assessments.append(
            QuoteAssessment(index, exact, informative, score, relevant, notes)
        )

    total = len(assessments)
    exact_count = sum(1 for a in assessments if a.exact_match)
    informative_count = sum(1 for a in assessments if a.informative)
    relevant_count = sum(1 for a in assessments if a.relevant)
    acceptable = sum(1 for a in assessments if a.acceptable)
    covered_units = sum(1 for hits in unit_hits.values() if hits > 0)

    if total == 0 or exact_count == 0 or acceptable == 0:
        verdict = "insufficient"
    elif acceptable == total and (not units or covered_units == len(units)):
        verdict = "strong"
    else:
        verdict = "weak"

    requires_manual_review = bool(
        verdict != "strong"
        or any(not a.informative or not a.relevant for a in assessments)
        or (units and covered_units < len(units))
    )

    return {
        "exact_match_count": exact_count,
        "informative_count": informative_count,
        "relevant_count": relevant_count,
        "acceptable_count": acceptable,
        "total": total,
        "unit_count": len(units),
        "covered_units": covered_units,
        "verdict": verdict,
        "requires_manual_review": requires_manual_review,
        "per_quote": [a.as_dict() for a in assessments],
        "note": "relevance_auto 为词面启发式分数，不是语义判断，也不是人工结论。",
    }
