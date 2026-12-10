import type { EvaluationAnalysis, StructuredAnalysis } from "./types";

export function problemUnitCountLabel(analysis: {
  problem_unit_count?: EvaluationAnalysis["problem_unit_count"];
  structured_result: Pick<StructuredAnalysis, "problem_units"> | null;
}): string {
  const units = analysis.structured_result?.problem_units;
  const count = analysis.problem_unit_count ?? (Array.isArray(units) ? units.length : null);
  return count == null ? "未提供" : `${count} 个问题单元`;
}

export const EVALUATION_STATUS_LABELS: Record<string, string> = {
  pending_review: "待审核",
  reviewed: "已审核",
  needs_recheck: "需复核",
};

export function evaluationStatusLabel(status: string): string {
  return EVALUATION_STATUS_LABELS[status] ?? status;
}

export function evaluationStatusClass(status: string): string {
  if (status === "reviewed") return "rounded-full bg-emerald-50 px-2 py-0.5 text-[11.5px] text-emerald-700";
  if (status === "needs_recheck") return "rounded-full bg-amber-50 px-2 py-0.5 text-[11.5px] text-amber-700";
  return "rounded-full bg-slate-100 px-2 py-0.5 text-[11.5px] text-slate-600";
}

export const OVERALL_LABELS: Record<string, string> = {
  pass: "通过",
  pass_with_issues: "通过但有瑕疵",
  fail: "不通过",
  needs_review: "需要复核",
};

export const CLASSIFICATION_LABELS: Record<string, string> = {
  correct: "正确",
  not_evaluable: "不可评价",
  partially_correct: "部分正确",
  incorrect: "错误",
  uncertain: "不确定",
};

export const SEGMENTATION_LABELS: Record<string, string> = {
  correct: "拆分正确",
  over_split: "过度拆分",
  under_split: "拆分不足",
  missed_problem: "遗漏问题",
  uncertain: "不确定",
};

export const EVIDENCE_LABELS: Record<string, string> = {
  strong: "证据充分",
  weak: "证据偏弱",
  insufficient: "证据不足",
  uncertain: "不确定",
};

export const ROOT_CAUSE_LABELS: Record<string, string> = {
  correct: "正确",
  not_evaluable: "不可评价",
  partially_correct: "部分正确",
  incorrect: "错误",
  uncertain: "不确定",
};

export const COMPLETENESS_LABELS: Record<string, string> = {
  sufficient: "充分",
  partially_sufficient: "部分充分",
  insufficient: "不足",
};

export const SUBTYPE_VERDICT_LABELS: Record<string, string> = {
  correct: "正确",
  not_evaluable: "不可评价",
  partially_correct: "部分正确",
  incorrect: "错误",
  unknown: "无法判断",
};

export const NATURE_LABELS: Record<string, string> = {
  product_feedback: "产品反馈",
  repository_maintenance: "仓库维护",
  documentation: "文档",
  internal_audit: "内部审计",
  support_question: "使用提问",
  unknown: "未知",
};

export function verdictLabel(value: string | null | undefined): string {
  if (!value) return "未填写";
  return (
    OVERALL_LABELS[value] ??
    CLASSIFICATION_LABELS[value] ??
    SEGMENTATION_LABELS[value] ??
    EVIDENCE_LABELS[value] ??
    ROOT_CAUSE_LABELS[value] ??
    COMPLETENESS_LABELS[value] ??
    SUBTYPE_VERDICT_LABELS[value] ??
    NATURE_LABELS[value] ??
    value
  );
}

export function dimensionLabel(key: string): string {
  return (
    {
      classification: "分类正确性",
      nature: "任务性质",
      subtype: "子类型",
      segmentation: "问题拆分",
      evidence: "证据质量",
      root_cause: "根因判断",
      completeness: "信息完整度",
      overall: "总体评价",
    }[key] ?? key
  );
}
