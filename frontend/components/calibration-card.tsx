import { ShieldCheck } from "lucide-react";

import { dimensionLabel, verdictLabel } from "@/lib/evaluation-format";
import type { CalibrationDimension, CalibrationResult } from "@/lib/types";
import { Tag } from "@/components/ui";

const DIMENSIONS = [
  "classification",
  "nature",
  "subtype",
  "segmentation",
  "evidence",
  "root_cause",
  "completeness",
  "overall",
];

const REASON_LABELS: Record<string, string> = {
  legacy_missing_field: "旧版分析缺少该字段",
  legacy_subtype_normalized: "历史子类型已归一化",
  legacy_subtype_ambiguous: "历史子类型映射存在歧义",
  legacy_subtype_unknown: "历史子类型无法识别",
  evidence_support_low: "证据语义支撑不足",
  evidence_exact_mismatch: "引用与原文不逐字匹配",
  evidence_missing: "缺少原文引用",
  core_error: "核心维度存在明确错误",
  low_confidence: "存在低置信度判断",
  overall_changed: "总体评价已调整",
};

const EVALUABILITY: Record<string, { label: string; tone: "neutral" | "warning" | "danger" }> = {
  evaluable: { label: "可评价", tone: "neutral" },
  partial: { label: "部分可评价", tone: "warning" },
  not_evaluable: { label: "不可评价", tone: "danger" },
};

function verdictTone(verdict: string): "success" | "warning" | "danger" | "neutral" {
  if (["correct", "strong", "pass", "sufficient"].includes(verdict)) return "success";
  if (["partially_correct", "weak", "pass_with_issues", "partially_sufficient"].includes(verdict)) {
    return "warning";
  }
  if (["incorrect", "insufficient", "fail"].includes(verdict)) return "danger";
  return "neutral";
}

function ratioText(value: number | null): string {
  return value === null ? "—" : `${Math.round(value * 100)}%`;
}

function MetricBar({ label, value, hint }: { label: string; value: number | null; hint: string }) {
  return (
    <div>
      <div className="flex items-center justify-between text-[12px]">
        <span className="text-slate-600">{label}</span>
        <span className="font-medium text-slate-800">{ratioText(value)}</span>
      </div>
      <div className="mt-1 h-1.5 w-full rounded-full bg-slate-100">
        <div
          className="h-1.5 rounded-full bg-slate-800"
          style={{ width: `${Math.max(0, Math.min(100, (value ?? 0) * 100))}%` }}
        />
      </div>
      <p className="mt-1 text-[11px] leading-relaxed text-slate-400">{hint}</p>
    </div>
  );
}

export function CalibrationCard({
  calibration,
  analysisId,
}: {
  calibration: CalibrationResult | null;
  analysisId: number;
}) {
  if (!calibration) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white px-5 py-4">
        <div className="flex items-center gap-2">
          <ShieldCheck size={15} className="text-slate-400" />
          <h2 className="text-[13.5px] font-semibold text-slate-800">Stage 3.11 校准</h2>
        </div>
        <p className="mt-2 text-[12px] text-slate-500">
          该分析尚无校准结果。可在评测总览页运行离线校准（不调用真实模型）。
        </p>
      </div>
    );
  }

  const evaluability = EVALUABILITY[calibration.evaluability] ?? EVALUABILITY.partial;
  const dimensions = calibration.dimensions ?? {};
  const metrics = calibration.evidence_metrics;

  return (
    <section className="rounded-lg border border-slate-200 bg-white shadow-card">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <ShieldCheck size={15} className="text-slate-500" />
          <h2 className="text-[13.5px] font-semibold text-slate-800">Stage 3.11 离线校准</h2>
          <Tag tone="neutral">{calibration.method_version}</Tag>
          <Tag tone={evaluability.tone}>{evaluability.label}</Tag>
          {calibration.needs_human_review ? (
            <Tag tone="warning">建议人工复核</Tag>
          ) : (
            <Tag tone="success">无需复核</Tag>
          )}
        </div>
        <span className="text-[11px] text-slate-400">分析 #{analysisId} · 不调用模型，仅重放规则</span>
      </header>

      <div className="space-y-4 px-5 py-4">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[12px] text-slate-600">
          <span>
            总体评价（校准后）：
            <Tag tone={verdictTone(calibration.overall_verdict)}>{calibration.overall_label}</Tag>
          </span>
          <span className="text-slate-500">
            子类型：{calibration.subtype_original ?? "—"}
            {calibration.subtype_normalized && calibration.subtype_normalized !== calibration.subtype_original
              ? ` → ${calibration.subtype_label ?? calibration.subtype_normalized}`
              : ""}
            {calibration.subtype_mapping_confidence && calibration.subtype_mapping_confidence !== "exact"
              ? `（${calibration.subtype_mapping_confidence === "alias" ? "别名归一化" : "映射有歧义"}）`
              : ""}
          </span>
        </div>

        {calibration.reason_codes.length > 0 && (
          <div className="rounded-md border border-amber-100 bg-amber-50/60 px-3 py-2 text-[11.5px] leading-relaxed text-amber-800">
            {calibration.reason_codes
              .map((code) => REASON_LABELS[code] ?? code)
              .join("；")}
          </div>
        )}

        {metrics && (
          <div className="rounded-md border border-slate-100 bg-slate-50/60 px-4 py-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[12px] font-medium text-slate-700">证据三指标（规则层）</span>
              <span className="text-[11px] text-slate-400">
                引用 {metrics.total} 条 · 低信息量 {metrics.low_information_quotes} 条
              </span>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <MetricBar
                label="逐字匹配 exact_match"
                value={metrics.exact_match.ratio}
                hint="引用是否为原文真实子串，与语义是否正确无关。"
              />
              <MetricBar
                label="语义支撑 support"
                value={metrics.support.ratio}
                hint="引用是否真正支持对应结论；自动判断为启发式。"
              />
              <MetricBar
                label="覆盖 coverage"
                value={metrics.coverage.ratio}
                hint={metrics.coverage.note || "证据是否覆盖核心问题单元。"}
              />
            </div>
          </div>
        )}

        <div className="grid gap-3 md:grid-cols-2">
          {DIMENSIONS.map((key) => {
            const dim: CalibrationDimension | undefined = dimensions[key];
            if (!dim) return null;
            return (
              <div key={key} className="rounded-md border border-slate-200 px-3.5 py-3">
                <div className="flex items-center justify-between">
                  <span className="text-[12.5px] font-medium text-slate-700">{dimensionLabel(key)}</span>
                  <div className="flex items-center gap-1">
                    {dim.needs_human_review && <Tag tone="warning">复核</Tag>}
                    <Tag tone={verdictTone(dim.verdict)}>{dim.label ?? verdictLabel(dim.verdict)}</Tag>
                  </div>
                </div>
                <p className="mt-2 text-[11.5px] leading-relaxed text-slate-600">{dim.basis}</p>
                {dim.reason_code && (
                  <p className="mt-1 text-[11px] text-amber-700">
                    原因：{REASON_LABELS[dim.reason_code] ?? dim.reason_code}
                  </p>
                )}
                <p className="mt-1 text-[11px] text-slate-400">置信度：{dim.confidence}</p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
