/** Presentation helpers for Stage 2 analysis data (labels, tones, badges). */

export function analysisStatusLabel(status?: string | null): string {
  if (!status) return "未分析";
  if (status === "success") return "已分析";
  if (status === "failed") return "分析失败";
  if (status === "queued") return "排队中";
  if (status === "running") return "分析中";
  return status;
}

export function analysisStatusClass(status?: string | null): string {
  if (status === "success") return "bg-blue-50 text-blue-700 ring-blue-200";
  if (status === "failed") return "bg-red-50 text-red-600 ring-red-200";
  return "bg-slate-50 text-slate-500 ring-slate-200";
}

export function runStatusLabel(status?: string | null): string {
  switch (status) {
    case "queued":
      return "排队中";
    case "running":
      return "分析中";
    case "completed":
      return "已完成";
    case "partial":
      return "部分完成";
    case "failed":
      return "失败";
    case "interrupted":
      return "已中断";
    default:
      return status ?? "未知";
  }
}

export function runStatusClass(status?: string | null): string {
  switch (status) {
    case "completed":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "partial":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    case "failed":
    case "interrupted":
      return "bg-red-50 text-red-600 ring-red-200";
    case "running":
      return "bg-blue-50 text-blue-700 ring-blue-200";
    default:
      return "bg-slate-50 text-slate-500 ring-slate-200";
  }
}

export function reviewStatusLabel(status?: string | null): string {
  switch (status) {
    case "pending":
      return "待审核";
    case "confirmed":
      return "已确认";
    case "modified":
      return "已修改";
    case "rejected":
      return "已拒绝";
    case "needs_recheck":
      return "需复核";
    default:
      return status ?? "—";
  }
}

export function reviewStatusClass(status?: string | null): string {
  switch (status) {
    case "confirmed":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "modified":
      return "bg-blue-50 text-blue-700 ring-blue-200";
    case "rejected":
      return "bg-red-50 text-red-600 ring-red-200";
    case "needs_recheck":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    default:
      return "bg-slate-50 text-slate-500 ring-slate-200";
  }
}

export function evidenceStatusLabel(status?: string | null): string {
  switch (status) {
    case "valid":
      return "证据有效";
    case "partial":
      return "部分有效";
    case "invalid":
      return "证据无效";
    case "insufficient":
      return "证据不足";
    default:
      return "未校验";
  }
}

export function evidenceStatusClass(status?: string | null): string {
  switch (status) {
    case "valid":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "partial":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    case "invalid":
      return "bg-red-50 text-red-600 ring-red-200";
    case "insufficient":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    default:
      return "bg-slate-50 text-slate-500 ring-slate-200";
  }
}

export function rootCauseLabel(category?: string | null): string {
  switch (category) {
    case "confirmed_fact":
      return "已确认事实";
    case "possible_cause":
      return "可能原因";
    case "hypothesis":
      return "待验证假设";
    case "undetermined":
      return "尚未确定";
    default:
      return "未知";
  }
}

export function rootCauseClass(category?: string | null): string {
  switch (category) {
    case "confirmed_fact":
      return "bg-slate-100 text-slate-700 ring-slate-200";
    case "possible_cause":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    case "hypothesis":
      return "bg-orange-50 text-orange-700 ring-orange-200";
    default:
      return "bg-slate-50 text-slate-500 ring-slate-200";
  }
}

export function completenessClass(value?: string | null): string {
  switch (value) {
    case "充分":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "部分充分":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    case "不足":
      return "bg-red-50 text-red-600 ring-red-200";
    default:
      return "bg-slate-50 text-slate-500 ring-slate-200";
  }
}

export function feedbackTypeClass(type?: string | null): string {
  switch (type) {
    case "Bug":
      return "bg-red-50 text-red-700 ring-red-200";
    case "功能需求":
      return "bg-blue-50 text-blue-700 ring-blue-200";
    case "性能问题":
      return "bg-orange-50 text-orange-700 ring-orange-200";
    case "交互体验":
      return "bg-purple-50 text-purple-700 ring-purple-200";
    case "兼容性问题":
      return "bg-cyan-50 text-cyan-700 ring-cyan-200";
    case "Agent / MCP 工具调用":
      return "bg-indigo-50 text-indigo-700 ring-indigo-200";
    default:
      return "bg-slate-50 text-slate-600 ring-slate-200";
  }
}

export const REVIEW_ACTIONS: { value: string; label: string }[] = [
  { value: "confirm", label: "确认结果" },
  { value: "modify", label: "保存修改" },
  { value: "needs_recheck", label: "标记需复核" },
  { value: "reject", label: "拒绝分析" },
];

export function reviewActionLabel(action?: string | null): string {
  return REVIEW_ACTIONS.find((item) => item.value === action)?.label ?? action ?? "—";
}

export function providerLabel(provider?: string | null, isMock?: boolean): string {
  if (isMock || provider === "mock") return "Mock 模拟";
  if (!provider) return "未配置";
  return provider === "openai_compat" ? "OpenAI 兼容" : provider;
}

export function percent(part: number, total: number): number {
  if (!total) return 0;
  return Math.min(100, Math.max(0, Math.round((part / total) * 100)));
}

const NATURE_LABELS: Record<string, string> = {
  product_feedback: "产品反馈",
  repository_maintenance: "仓库维护",
  documentation: "文档任务",
  internal_audit: "内部审计",
  support_question: "使用咨询",
  unknown: "未判断",
};

export function natureLabel(value: string | null | undefined): string {
  return NATURE_LABELS[value ?? ""] ?? "未判断";
}

export function evidenceQualityLabel(value: string | null | undefined): string {
  if (value === "strong") return "证据充分";
  if (value === "weak") return "证据偏弱";
  if (value === "insufficient") return "证据不足";
  return "未评估";
}

export function evidenceQualityClass(value: string | null | undefined): string {
  if (value === "strong") return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  if (value === "weak") return "bg-amber-50 text-amber-700 ring-amber-200";
  if (value === "insufficient") return "bg-red-50 text-red-700 ring-red-200";
  return "bg-slate-50 text-slate-600 ring-slate-200";
}
