import type { AutoEvalResult } from "@/lib/types";
import { dimensionLabel, verdictLabel } from "@/lib/evaluation-format";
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

const CONFIDENCE_LABEL: Record<string, string> = {
  high: "高置信",
  medium: "中置信",
  low: "低置信",
};

function verdictTone(verdict: string | undefined): string {
  switch (verdict) {
    case "correct":
    case "strong":
    case "sufficient":
    case "pass":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "partially_correct":
    case "pass_with_issues":
    case "weak":
    case "partially_sufficient":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "incorrect":
    case "fail":
    case "insufficient":
    case "over_split":
    case "under_split":
    case "missed_problem":
      return "bg-rose-50 text-rose-700 border-rose-200";
    default:
      return "bg-slate-50 text-slate-600 border-slate-200";
  }
}

export function AutoEvaluationCard({
  result,
  analysisId,
}: {
  result: AutoEvalResult | null;
  analysisId: number;
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <h2 className="text-[14px] font-semibold text-slate-900">自动评测</h2>
          <Tag tone="info">LLM-as-a-Judge + 规则</Tag>
          <span className="text-[11px] text-slate-400">分析 #{analysisId}</span>
        </div>
        {result ? (
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
            <span className={`rounded-md border px-2 py-0.5 ${verdictTone(result.overall_verdict ?? "")}`}>
              {verdictLabel(result.overall_verdict)}
            </span>
            {result.needs_human_review && <Tag tone="warning">建议人工复核</Tag>}
            {result.is_badcase && <Tag tone="danger">Badcase</Tag>}
            <span>
              {result.prompt_tokens} 入 / {result.completion_tokens} 出 · {result.latency_ms ?? 0}ms
            </span>
          </div>
        ) : (
          <a
            href={`/evaluations?auto=1`}
            className="text-[12px] text-slate-500 hover:text-slate-900"
          >
            去触发自动评测 →
          </a>
        )}
      </div>

      {!result ? (
        <div className="px-5 py-8 text-center text-[12.5px] text-slate-500">
          该分析尚未执行自动评测。自动评测由独立评审模型执行，不会修改 AI 分析或人工结论。
        </div>
      ) : (
        <div className="space-y-4 px-5 py-4">
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-[12px] text-slate-600">
            <p>
              规则层：引用逐字匹配 {result.rule_findings.quote_matched ?? 0}/
              {result.rule_findings.quote_total ?? 0}，规则错误 {result.rule_findings.error_count ?? 0}，
              警告 {result.rule_findings.warning_count ?? 0}。
            </p>
            {result.rule_findings.findings && result.rule_findings.findings.length > 0 && (
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[11.5px] text-slate-500">
                {result.rule_findings.findings.slice(0, 6).map((finding) => (
                  <li key={finding.code + finding.message}>{finding.message}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            {DIMENSIONS.map((key) => {
              const dimension = result.dimensions[key];
              if (!dimension) return null;
              return (
                <div key={key} className="rounded-lg border border-slate-200 px-3 py-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[12.5px] font-medium text-slate-800">
                      {dimensionLabel(key)}
                    </span>
                    <span className="flex items-center gap-1">
                      {dimension.needs_human_review && <Tag tone="warning">复核</Tag>}
                      <span
                        className={`rounded-md border px-1.5 py-0.5 text-[11px] ${verdictTone(dimension.verdict)}`}
                      >
                        {verdictLabel(dimension.verdict)}
                      </span>
                    </span>
                  </div>
                  <p className="mt-1 text-[12px] leading-relaxed text-slate-600">{dimension.basis || "—"}</p>
                  {dimension.evidence.length > 0 && (
                    <ul className="mt-1.5 space-y-1 border-l-2 border-slate-200 pl-2">
                      {dimension.evidence.slice(0, 3).map((quote, index) => (
                        <li key={index} className="text-[11.5px] text-slate-500">
                          “{quote}”
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="mt-1.5 text-[10.5px] text-slate-400">
                    {CONFIDENCE_LABEL[dimension.confidence] ?? dimension.confidence}
                  </p>
                </div>
              );
            })}
          </div>

          <p className="text-[10.5px] leading-relaxed text-slate-400">
            自动评测是评审模型的判断，不是 Ground Truth，也不能作为模型准确率。与人工评测分开展示、分开统计。
          </p>
        </div>
      )}
    </section>
  );
}
