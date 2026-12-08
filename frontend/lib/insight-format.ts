export const TIER_LABELS: Record<string, string> = {
  high: "高优先级",
  medium: "中优先级",
  low: "低优先级",
};

export function tierLabel(tier: string): string {
  return TIER_LABELS[tier] || tier;
}

export function tierClass(tier: string): string {
  if (tier === "high") return "bg-red-50 text-red-700 border-red-200";
  if (tier === "medium") return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-slate-50 text-slate-600 border-slate-200";
}

export const CONFIDENCE_LABELS: Record<string, string> = {
  high: "高置信度",
  medium: "中置信度",
  low: "低置信度",
};

export function confidenceLabel(value: string): string {
  return CONFIDENCE_LABELS[value] || value;
}

export function confidenceClass(value: string): string {
  if (value === "high") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (value === "medium") return "bg-sky-50 text-sky-700 border-sky-200";
  return "bg-slate-50 text-slate-600 border-slate-200";
}

export const EVIDENCE_QUALITY_LABELS: Record<string, string> = {
  strong: "证据充分",
  partial: "证据部分有效",
  weak: "证据不足",
};

export function evidenceQualityLabel(value: string): string {
  return EVIDENCE_QUALITY_LABELS[value] || value;
}

export function evidenceQualityClass(value: string): string {
  if (value === "strong") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (value === "partial") return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-red-50 text-red-700 border-red-200";
}

export const STATUS_LABELS: Record<string, string> = {
  merged: "多 Issue 聚类",
  singleton: "独立问题",
};

export function problemStatusLabel(value: string): string {
  return STATUS_LABELS[value] || value;
}
