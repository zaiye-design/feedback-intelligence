"""Offline evaluation for Stage 3.7 (no model calls, no API cost).

Scores the stored real analyses against:

* the controlled subtype vocabulary (canonical key + Chinese label);
* the separate task-nature dimension (rule/dictionary check only);
* evidence quality (exact match + informativeness + lexical relevance).

Everything printed as "auto" is rule/heuristic output, not human judgement.
Human labels come from ``human_labels`` in the dataset and stay
``pending_review`` unless explicitly confirmed.

Run: backend/.venv/Scripts/python.exe scripts/eval_offline.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analysis_taxonomy import (  # noqa: E402
    SUBTYPE_LABELS,
    is_canonical_subtype,
    guess_nature_from_text,
    normalize_nature,
    normalize_subtype,
    normalize_type,
    subtype_label,
)
from app.services.evidence_quality import assess_quotes  # noqa: E402

DATASET = Path(__file__).resolve().parents[1] / "eval" / "stage37_dataset.json"
OUT = Path(__file__).resolve().parents[2] / "artifacts" / "stage-3.7" / "offline-eval-result.json"


def main() -> int:
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    items = data["items"]

    subtype_counter: Counter[str] = Counter()
    verdict_counter: Counter[str] = Counter()
    details = []
    human_checked = 0
    human_matches = 0

    for item in items:
        model = item["model_output"]
        human = item["human_labels"]

        raw_subtype = model.get("feedback_subtype")
        canonical = normalize_subtype(raw_subtype)
        subtype_counter[canonical] += 1

        checks = [
            {
                "index": i,
                "quote": q.get("quote") or "",
                "supports": q.get("supports") or "",
                "valid": True,
                "related_unit": None,
            }
            for i, q in enumerate(model.get("evidence_quotes") or [])
        ]
        quality = assess_quotes(checks, core_problem=model.get("core_problem") or "", units=[])
        verdict_counter[quality["verdict"]] += 1

        human_subtype = human.get("feedback_subtype")
        subtype_match = None
        if human_subtype:
            human_checked += 1
            subtype_match = canonical == human_subtype
            human_matches += 1 if subtype_match else 0

        nature_heuristic = guess_nature_from_text(f"{item['title']}\n{item['body'] or ''}")

        details.append(
            {
                "issue_number": item["issue_number"],
                "analysis_id": item["analysis_id"],
                "type_raw": model.get("feedback_type"),
                "type_normalised": normalize_type(model.get("feedback_type")),
                "nature_raw": model.get("feedback_nature"),
                "nature_normalised": normalize_nature(model.get("feedback_nature")),
                "nature_heuristic_demo": nature_heuristic,
                "subtype_raw": raw_subtype,
                "subtype_canonical": canonical,
                "subtype_label": subtype_label(canonical),
                "subtype_was_canonical": is_canonical_subtype(raw_subtype),
                "evidence_verdict": quality["verdict"],
                "evidence_total": quality["total"],
                "evidence_acceptable": quality["acceptable_count"],
                "evidence_manual_review": quality["requires_manual_review"],
                "human_confirmed": human.get("status") == "confirmed",
                "human_subtype": human_subtype,
                "subtype_match": subtype_match,
                "badcase": bool(item.get("badcase")),
                "human_nature": human.get("feedback_nature"),
            }
        )

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_version": data["version"],
        "sample_count": len(items),
        "real_model_outputs": True,
        "human_confirmed_labels": sum(1 for i in items if i["human_labels"]["status"] == "confirmed"),
        "auto": {
            "all_subtypes_canonical_after_normalisation": all(
                is_canonical_subtype(d["subtype_canonical"]) for d in details
            ),
            "subtype_distribution": dict(subtype_counter),
            "evidence_verdicts": dict(verdict_counter),
        },
        "human_checks": {
            "checked": human_checked,
            "matches": human_matches,
            "note": "只有人工确认过的字段参与比对；其余仍是 pending_review",
        },
        "known_badcases": {
            "19830": "nature 维度新增 internal_audit，产品类型与任务性质分离",
            "19862": "workspace_root_validation → agent_workspace_root（Schema/Prompt/校验/展示统一）",
            "19899": "证据质量规则标记低信息引用为 weak/insufficient，需人工复核",
        },
        "note": "auto 指标为规则/词面启发式，不是准确率，也不是人工评测结论。",
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps({"summary": summary, "details": details}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
