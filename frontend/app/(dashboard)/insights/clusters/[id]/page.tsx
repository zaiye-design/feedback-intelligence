import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowUpRight, CircleAlert, Quote } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { Card, CardHeader, PageHeader, Tag } from "@/components/ui";
import { confidenceLabel, evidenceQualityLabel, tierClass, tierLabel } from "@/lib/insight-format";

export const dynamic = "force-dynamic";

export default async function InsightProblemPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const result = await safeRequest(() => api.insightProblem(id));
  if (!result.ok) {
    if (result.code === "insight_problem_not_found") notFound();
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 text-[13px] text-slate-600">
        {result.error}
      </div>
    );
  }
  const problem = result.data;

  return (
    <>
      <Link href="/insights/clusters" className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-slate-500 hover:text-slate-900">
        <ArrowLeft size={14} /> 返回问题聚类
      </Link>
      <PageHeader
        title={problem.name}
        description={`排名 #${problem.rank} · ${problem.module} · ${problem.status === "merged" ? "多 Issue 聚类" : "独立问题"}`}
      />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className={`inline-flex rounded border px-2 py-0.5 text-[11px] ${tierClass(problem.tier)}`}>
          {tierLabel(problem.tier)} · {problem.score.toFixed(1)}
        </span>
        <Tag tone={problem.confidence === "high" ? "success" : "info"}>{confidenceLabel(problem.confidence)}</Tag>
        <Tag tone={problem.evidence_quality === "strong" ? "success" : problem.evidence_quality === "partial" ? "warning" : "danger"}>
          {evidenceQualityLabel(problem.evidence_quality)}
        </Tag>
        <span className="text-[12px] text-slate-500">
          {problem.issue_count} 个唯一 Issue：{problem.issue_numbers.map((n) => `#${n}`).join("、")}
        </span>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Card>
            <CardHeader title="核心问题" description="由现有分析结果归纳，保留原始证据。" />
            <p className="px-5 pb-5 text-[13px] leading-relaxed text-slate-700">{problem.core_problem}</p>
          </Card>

          <Card>
            <CardHeader title={`关联成员（${problem.members.length}）`} description="成员指向真实 Issue；每个 Issue 只计一次。" />
            <ul className="divide-y divide-slate-100">
              {problem.members.map((member) => (
                <li key={member.issue_number} className="px-5 py-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link href={`/feedback/${member.feedback_id}`} className="text-[13px] font-medium text-slate-900 hover:text-blue-700">
                      #{member.issue_number}
                    </Link>
                    <Tag tone="neutral">{member.state === "open" ? "开放" : "已关闭"}</Tag>
                    <span className="text-[12px] text-slate-500">{member.title}</span>
                  </div>
                  <div className="mt-1.5 text-[12px] text-slate-600">{member.unit_name}</div>
                  {member.evidence_quote && (
                    <blockquote className="mt-2 border-l-2 border-slate-200 pl-3 text-[12px] leading-relaxed text-slate-500">
                      {member.evidence_quote}
                    </blockquote>
                  )}
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            <CardHeader title="原文证据" description="仅展示通过逐字校验的正文引用。" />
            {problem.evidence.length === 0 ? (
              <div className="px-5 py-8 text-center text-[12.5px] text-slate-500">该问题没有可用证据，结论置信度受限。</div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {problem.evidence.map((quote, index) => (
                  <li key={`${quote.issue_number}-${index}`} className="px-5 py-3.5">
                    <div className="flex items-start gap-2">
                      <Quote size={13} className="mt-0.5 shrink-0 text-slate-400" />
                      <div>
                        <p className="text-[12.5px] leading-relaxed text-slate-700">{quote.quote}</p>
                        <div className="mt-1 text-[11px] text-slate-400">
                          #{quote.issue_number} · 支持：{quote.supports || "未标注"}
                        </div>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="评分明细" description="样本内评分，不含 Reach/Effort/商业影响。" />
            <dl className="space-y-2 px-5 pb-4 text-[12px]">
              {[
                ["频次", problem.score_breakdown.frequency, 30],
                ["严重度", problem.score_breakdown.severity, 25],
                ["原始优先级", problem.score_breakdown.priority_label, 15],
                ["证据", problem.score_breakdown.evidence, 15],
                ["置信度", problem.score_breakdown.certainty, 15],
              ].map(([label, value, max]) => (
                <div key={String(label)}>
                  <div className="flex justify-between">
                    <dt className="text-slate-600">{label}</dt>
                    <dd className="text-slate-800">{Number(value).toFixed(1)} / {max}</dd>
                  </div>
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                    <div className="h-1.5 rounded-full bg-slate-700" style={{ width: `${(Number(value) / Number(max)) * 100}%` }} />
                  </div>
                </div>
              ))}
              <div className="flex justify-between border-t border-slate-100 pt-2 text-[12.5px]">
                <dt className="font-medium text-slate-700">总分</dt>
                <dd className="font-semibold text-slate-900">{problem.score.toFixed(1)}</dd>
              </div>
            </dl>
          </Card>

          <Card>
            <CardHeader title="判断依据" />
            <ul className="space-y-1.5 px-5 pb-4 text-[12px] text-slate-600">
              {problem.rationale.map((item, index) => (
                <li key={index}>· {item}</li>
              ))}
            </ul>
          </Card>

          <Card>
            <CardHeader title="不确定性" />
            <div className="px-5 pb-4 text-[12px] leading-relaxed text-slate-600">
              {problem.possible_root_cause && (
                <p className="mb-2">
                  <span className="text-slate-500">可能根因：</span>
                  {problem.possible_root_cause}
                </p>
              )}
              <p className="flex items-start gap-1.5">
                <CircleAlert size={13} className="mt-0.5 shrink-0 text-amber-500" />
                {problem.uncertainty || "暂无额外说明"}
              </p>
            </div>
          </Card>

          <Card>
            <CardHeader title="缺失维度" description="以下数据不可得，未参与评分。" />
            <ul className="space-y-1 px-5 pb-4 text-[12px] text-slate-500">
              {problem.missing_dimensions.map((item, index) => (
                <li key={index}>· {item}</li>
              ))}
            </ul>
          </Card>

          <Link href="/insights/priorities" className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-slate-900">
            查看完整优先级矩阵 <ArrowUpRight size={12} />
          </Link>
        </div>
      </div>
    </>
  );
}
