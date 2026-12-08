"""Build artifacts/stage-3.10/auto-evaluation-report.json + Markdown summary."""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.llm.judge import DIMENSIONS
from app.models import (
    AutoEvaluationResult,
    AutoEvaluationRun,
    EvaluationCase,
    FeedbackAnalysis,
    FeedbackItem,
    HumanEvaluation,
)

BASE_DIR = Path(__file__).resolve().parents[2]
OUT_DIR = BASE_DIR / "artifacts" / "stage-3.10"
LABELS = {
    "classification": "分类正确性",
    "nature": "任务性质",
    "subtype": "子类型",
    "segmentation": "问题拆分",
    "evidence": "证据质量",
    "root_cause": "根因判断",
    "completeness": "信息完整度",
    "overall": "总体评价",
}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db: Session = SessionLocal()
    try:
        runs = list(db.scalars(select(AutoEvaluationRun).order_by(AutoEvaluationRun.id)))
        if not runs:
            print("no run")
            return 1
        run = runs[-1]
        results = list(db.scalars(select(AutoEvaluationResult)))
        latest: dict[int, AutoEvaluationResult] = {}
        latest_any: dict[int, AutoEvaluationResult] = {}
        for item in sorted(results, key=lambda value: (value.created_at, value.id)):
            latest_any[item.analysis_id] = item
            if item.status == "success":
                latest[item.analysis_id] = item

        samples = []
        for analysis_id, item in sorted(latest.items()):
            analysis = db.get(FeedbackAnalysis, analysis_id)
            feedback = db.get(FeedbackItem, analysis.feedback_id) if analysis else None
            samples.append(
                {
                    "analysis_id": analysis_id,
                    "issue_number": feedback.issue_number if feedback else None,
                    "title": feedback.title if feedback else None,
                    "prompt_version": analysis.prompt_version if analysis else None,
                    "overall_verdict": item.overall_verdict,
                    "needs_human_review": item.needs_human_review,
                    "is_badcase": item.is_badcase,
                    "confidence": item.confidence,
                    "dimensions": {
                        key: {
                            "verdict": (item.dimensions.get(key) or {}).get("verdict"),
                            "basis": (item.dimensions.get(key) or {}).get("basis"),
                            "confidence": (item.dimensions.get(key) or {}).get("confidence"),
                            "evidence": (item.dimensions.get(key) or {}).get("evidence") or [],
                        }
                        for key in DIMENSIONS
                    },
                    "rule_findings": item.rule_findings,
                    "tokens": item.total_tokens,
                    "latency_ms": item.latency_ms,
                }
            )

        distributions = {
            key: dict(Counter((item.dimensions.get(key) or {}).get("verdict") for item in latest.values()))
            for key in DIMENSIONS
        }
        versions: dict[str, Counter] = {}
        for analysis_id, item in latest.items():
            analysis = db.get(FeedbackAnalysis, analysis_id)
            version = (analysis.prompt_version if analysis else None) or "unknown"
            versions.setdefault(version, Counter())[item.overall_verdict or "unknown"] += 1

        # Human vs automatic comparison for analyses that have human evaluations.
        human_rows = list(db.scalars(select(HumanEvaluation)))
        comparisons = []
        for human in human_rows:
            case = db.get(EvaluationCase, human.case_id)
            auto = latest.get(human.analysis_id)
            comparisons.append(
                {
                    "case_id": human.case_id,
                    "issue_number": case.issue_number if case else None,
                    "analysis_id": human.analysis_id,
                    "reviewer": human.reviewer,
                    "human_overall": human.overall_verdict,
                    "human_evidence": human.evidence_verdict,
                    "auto_overall": auto.overall_verdict if auto else None,
                    "auto_evidence": ((auto.dimensions.get("evidence") or {}).get("verdict") if auto else None),
                    "auto_analysis_in_run": auto is not None,
                }
            )

        success = list(latest.values())
        failed = [
            item
            for analysis_id, item in latest_any.items()
            if item.status == "failed" and analysis_id not in latest
        ]
        skipped = [item for item in results if item.status == "skipped"]
        total_tokens = sum(item.total_tokens or 0 for item in success)
        latencies = [item.latency_ms for item in success if item.latency_ms]
        report = {
            "generated_at": datetime.now().astimezone().isoformat(),
            "runs": [
                {
                    "id": item.id,
                    "status": item.status,
                    "mode": item.mode,
                    "total_count": item.total_count,
                    "completed_count": item.completed_count,
                    "failed_count": item.failed_count,
                    "total_tokens": item.total_tokens,
                    "duration_ms": item.duration_ms,
                }
                for item in runs
            ],
            "run": {
                "id": run.id,
                "status": run.status,
                "judge_provider": run.judge_provider,
                "judge_model": run.judge_model,
                "prompt_version": run.prompt_version,
                "total_count": run.total_count,
                "completed_count": run.completed_count,
                "failed_count": run.failed_count,
                "skipped_count": run.skipped_count,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "duration_ms": run.duration_ms,
            },
            "totals": {
                "samples": len(latest) + len({item.analysis_id for item in skipped}),
                "success": len(latest),
                "failed": len(failed),
                "skipped": len(skipped),
                "needs_human_review": sum(1 for item in latest.values() if item.needs_human_review),
                "badcase": sum(1 for item in latest.values() if item.is_badcase),
                "total_tokens": total_tokens,
                "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else 0,
            },
            "skipped_reasons": [
                {"analysis_id": item.analysis_id, "reason": item.skip_reason} for item in skipped
            ],
            "dimension_distribution": distributions,
            "prompt_versions": {key: dict(value) for key, value in versions.items()},
            "badcases": [sample for sample in samples if sample["is_badcase"]],
            "needs_review": [
                {
                    "issue_number": sample["issue_number"],
                    "analysis_id": sample["analysis_id"],
                    "overall_verdict": sample["overall_verdict"],
                    "dimensions_flagged": [
                        key for key, value in sample["dimensions"].items() if value["verdict"] in {"incorrect", "weak", "insufficient", "fail", "uncertain", "missed_problem", "over_split", "under_split"}
                    ],
                }
                for sample in samples
                if sample["needs_human_review"]
            ],
            "human_comparison": comparisons,
            "samples": samples,
            "limitations": [
                "自动评测是 LLM-as-a-Judge 与确定性规则的组合，不是 Ground Truth，也不是模型准确率。",
                "评审模型与被评测模型来自同一供应商（DeepSeek），可能存在同源偏好。",
                "规则层只检查逐字匹配、词典、结构与字段完整性，无法判断语义是否真正支持结论。",
                "样本仅覆盖已有 16 条成功分析，不能外推到 300 条反馈或整体模型质量。",
                "人工评测仅有 1 条历史记录，且与自动评测不是同一时间点，对照只作参考。",
            ],
        }

        (OUT_DIR / "auto-evaluation-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        lines = [
            "# Stage 3.10 自动评测报告",
            "",
            f"- 生成时间：{report['generated_at']}",
            f"- 批次：{'/'.join(f'#{item.id} {item.status}' for item in runs)}，评审模型：{run.judge_model}，Prompt：{run.prompt_version}",
            f"- 样本：{report['totals']['samples']}，成功 {report['totals']['success']}，失败 {report['totals']['failed']}，跳过 {report['totals']['skipped']}",
            f"- Token：{total_tokens:,}，平均耗时：{report['totals']['avg_latency_ms'] / 1000:.1f}s",
            f"- 建议人工复核：{report['totals']['needs_human_review']}，Badcase：{report['totals']['badcase']}",
            "",
            "> 自动评测是评审模型的判断，不是 Ground Truth，也不是模型准确率。",
            "",
            "## 各维度分布",
            "",
            "| 维度 | 分布 |",
            "| --- | --- |",
        ]
        for key in DIMENSIONS:
            dist = distributions.get(key) or {}
            pretty = "，".join(f"{name} {count}" for name, count in sorted(dist.items()))
            lines.append(f"| {LABELS[key]} | {pretty or '—'} |")
        lines += ["", "## Prompt 版本对比", "", "| 版本 | 结论分布 |", "| --- | --- |"]
        for version, counter in versions.items():
            lines.append(f"| {version} | {'，'.join(f'{k} {v}' for k, v in counter.items())} |")
        lines += ["", "## Badcase", ""]
        if report["badcases"]:
            for sample in report["badcases"]:
                lines.append(f"- #{sample['issue_number']} 分析 #{sample['analysis_id']}：{sample['overall_verdict']}")
        else:
            lines.append("- 本批次评审模型未标记 Badcase；这不等于没有质量问题。")
        lines += ["", "## 与人工评测对照", ""]
        if comparisons:
            for row in comparisons:
                lines.append(
                    f"- #{row['issue_number']}（分析 #{row['analysis_id']}）：人工 {row['human_overall']} / {row['human_evidence']}；"
                    f"自动 {row['auto_overall'] or '未覆盖'} / {row['auto_evidence'] or '未覆盖'}"
                )
        else:
            lines.append("- 暂无可对照的人工评测记录。")
        lines += ["", "## 局限性", ""]
        lines += [f"- {item}" for item in report["limitations"]]
        (OUT_DIR / "auto-evaluation-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"report written: {len(samples)} samples, run #{run.id} {run.status}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
