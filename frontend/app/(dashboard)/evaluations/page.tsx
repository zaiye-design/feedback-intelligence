import Link from "next/link";
import { AlertTriangle, CheckCircle2, ClipboardCheck, Clock3 } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import {
  dimensionLabel,
  evaluationStatusClass,
  evaluationStatusLabel,
  verdictLabel,
} from "@/lib/evaluation-format";
import { formatDateTime, formatNumber } from "@/lib/format";
import type { AutoEvalStats, CalibrationBatchList, CalibrationStats } from "@/lib/types";
import { AutoEvalOverview } from "@/components/auto-eval-overview";
import { CalibrationOverview } from "@/components/calibration-overview";
import { EvaluationFilters } from "@/components/evaluation-filters";
import { Pagination } from "@/components/pagination";
import { BackendError, Card, CardHeader, EmptyState, PageHeader, StatCard, Tag } from "@/components/ui";

export const dynamic = "force-dynamic";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

function first(value: string | string[] | undefined): string {
  return Array.isArray(value) ? value[0] ?? "" : value ?? "";
}

const EMPTY_AUTO_STATS = {
  totals: {
    results: 0, success: 0, failed: 0, skipped: 0, needs_human_review: 0,
    badcase: 0, analyses_covered: 0, analyses_total: 0, runs: 0,
    total_tokens: 0, avg_latency_ms: 0,
  },
  dimensions: {},
  prompt_versions: [],
  runs: [],
  judge: { provider: null, model: null, prompt_version: "auto-eval-v1", note: "" },
} as AutoEvalStats;

export default async function EvaluationsPage({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const page = Math.max(1, Number(first(params.page) || 1));
  const badcaseRaw = first(params.badcase);
  const query = {
    status: first(params.status) || undefined,
    issue_number: first(params.issue_number) || undefined,
    feedback_type: first(params.feedback_type) || undefined,
    badcase: badcaseRaw === "true" ? "true" : badcaseRaw === "false" ? "false" : undefined,
    prompt_version: first(params.prompt_version) || undefined,
    sort: first(params.sort) || "updated_desc",
    page,
    page_size: 20,
  };

  const [statsResult, listResult, versionsResult, autoResult, calibrationResult, batchResult] = await Promise.all([
    safeRequest(api.evaluationStats),
    safeRequest(() => api.evaluationCases(query)),
    safeRequest(api.promptVersions),
    safeRequest(api.autoStats),
    safeRequest(api.calibrationStats),
    safeRequest<CalibrationBatchList>(api.calibrationBatches),
  ]);

  if (!statsResult.ok) {
    return (
      <>
        <PageHeader title="人工评测" description="人工判断 AI 分析质量，逐步形成可信 Ground Truth。" />
        <BackendError message={statsResult.error} />
      </>
    );
  }
  const stats = statsResult.data;
  const list = listResult.ok ? listResult.data : { items: [], pagination: { page, page_size: 20, total: 0 } };
  const versions = versionsResult.ok ? versionsResult.data.items : [];
  const totalPages = Math.max(1, Math.ceil(list.pagination.total / 20));

  return (
    <>
      <PageHeader
        title="人工评测"
        description="人工判断 AI 分析质量，逐步形成可信 Ground Truth。未保存的人工判断不会进入统计。"
      />

      <AutoEvalOverview initialStats={autoResult.ok ? autoResult.data : EMPTY_AUTO_STATS} />

      <div className="mt-4">
        <CalibrationOverview
          stats={calibrationResult.ok ? calibrationResult.data : null}
          batches={batchResult.ok ? batchResult.data : null}
        />
      </div>

      <div className="mt-10 flex items-end justify-between">
        <div>
          <h2 className="text-[15px] font-semibold text-slate-900">人工评测</h2>
          <p className="mt-0.5 text-[12px] text-slate-500">
            人工判断是独立数据源，与自动评测分开存储、分开统计。
          </p>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="评测样本" value={formatNumber(stats.cases.total)} hint="每个 Issue 一个样本" icon={ClipboardCheck} />
        <StatCard label="待审核" value={formatNumber(stats.cases.pending_review)} hint="尚未人工评价" icon={Clock3} />
        <StatCard label="已审核" value={formatNumber(stats.cases.reviewed)} hint="已保存人工结论" icon={CheckCircle2} />
        <StatCard label="需复核" value={formatNumber(stats.cases.needs_recheck)} hint="结论待复核或版本已更新" icon={AlertTriangle} />
        <StatCard label="Badcase" value={formatNumber(stats.cases.badcase)} hint="人工标记的问题样本" icon={AlertTriangle} />
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            title="人工通过率"
            description={`仅统计已保存的人工评测；样本量小于 ${stats.min_samples} 时显示数据不足。`}
          />
          <div className="grid grid-cols-2 gap-px bg-slate-100 lg:grid-cols-4">
            {Object.entries(stats.rates).map(([key, rate]) => (
              <div key={key} className="bg-white px-5 py-4">
                <div className="text-[12px] text-slate-500">{dimensionLabel(key)}</div>
                <div className="mt-1 text-[20px] font-semibold text-slate-900">
                  {rate.rate === null ? "—" : `${Math.round(rate.rate * 100)}%`}
                </div>
                <div className="mt-0.5 text-[11.5px] text-slate-400">
                  {rate.numerator} / {rate.denominator}
                </div>
                {!rate.sufficient && (
                  <div className="mt-1 text-[11px] text-amber-600">数据不足</div>
                )}
              </div>
            ))}
          </div>
          <div className="border-t border-slate-100 px-5 py-3 text-[11.5px] text-slate-400">{stats.note}</div>
        </Card>

        <Card>
          <CardHeader title="审核状态分布" description="按样本当前状态统计。" />
          <div className="space-y-3 px-5 py-4 text-[12.5px]">
            {["pending_review", "reviewed", "needs_recheck"].map((status) => {
              const count = stats.status_distribution[status] ?? 0;
              const width = stats.cases.total ? Math.round((count / stats.cases.total) * 100) : 0;
              return (
                <div key={status}>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-slate-600">{evaluationStatusLabel(status)}</span>
                    <span className="text-slate-500">{count}</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-slate-100">
                    <div className="h-1.5 rounded-full bg-slate-800" style={{ width: `${width}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="维度分布" description="只包含已保存的人工评测结论。" />
          <div className="grid gap-4 px-5 py-4 md:grid-cols-2">
            {Object.entries(stats.distributions).map(([key, values]) => (
              <div key={key}>
                <div className="mb-1.5 text-[12px] text-slate-500">{dimensionLabel(key)}</div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.keys(values).length === 0 && <span className="text-[12px] text-slate-400">暂无数据</span>}
                  {Object.entries(values).map(([value, count]) => (
                    <Tag key={value}>
                      {verdictLabel(value)} · {count}
                    </Tag>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="Prompt 版本对比" description="按分析版本统计人工结论。" />
          <div className="px-5 py-4">
            {stats.prompt_versions.length === 0 ? (
              <div className="text-[12.5px] text-slate-400">暂无已人工评测的版本</div>
            ) : (
              <table className="w-full text-[12.5px]">
                <thead>
                  <tr className="text-left text-[11.5px] text-slate-400">
                    <th className="pb-2 font-medium">版本</th>
                    <th className="pb-2 font-medium">已评</th>
                    <th className="pb-2 font-medium">分类正确</th>
                    <th className="pb-2 font-medium">Badcase</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.prompt_versions.map((row) => (
                    <tr key={row.prompt_version} className="border-t border-slate-100">
                      <td className="py-2 text-slate-700">{row.prompt_version}</td>
                      <td className="py-2 text-slate-600">{row.reviewed}</td>
                      <td className="py-2 text-slate-600">
                        {row.classification_correct} / {row.reviewed}
                        {!row.sufficient && <span className="ml-1 text-[11px] text-amber-600">数据不足</span>}
                      </td>
                      <td className="py-2 text-slate-600">{row.badcase}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
      </div>

      <Card className="mt-5">
        <CardHeader
          title="评测列表"
          description="每个 Issue 仅一个评测样本；同一 Issue 的多个分析版本在详情内对比。"
        />
        <EvaluationFilters promptVersions={versions} />
        {list.items.length === 0 ? (
          <EmptyState
            title="暂无评测样本"
            description="先为已有 AI 分析的反馈建立评测样本，再从列表进入详情进行人工评价。"
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[980px] text-left text-[12.5px]">
                <thead>
                  <tr className="border-y border-slate-100 bg-slate-50/60 text-[11.5px] text-slate-500">
                    <th className="px-5 py-2.5 font-medium">Issue</th>
                    <th className="px-3 py-2.5 font-medium">标题</th>
                    <th className="px-3 py-2.5 font-medium">分析版本</th>
                    <th className="px-3 py-2.5 font-medium">AI 分类</th>
                    <th className="px-3 py-2.5 font-medium">人工状态</th>
                    <th className="px-3 py-2.5 font-medium">Badcase</th>
                    <th className="px-3 py-2.5 font-medium">更新时间</th>
                    <th className="px-3 py-2.5 font-medium" />
                  </tr>
                </thead>
                <tbody>
                  {list.items.map((item) => (
                    <tr key={item.id} className="border-b border-slate-100 align-top last:border-0">
                      <td className="px-5 py-3.5 text-slate-500">#{item.issue_number}</td>
                      <td className="max-w-[360px] px-3 py-3.5">
                        <Link href={`/evaluations/${item.id}`} className="line-clamp-1 font-medium text-slate-800 hover:text-slate-950">
                          {item.title}
                        </Link>
                        <div className="mt-0.5 text-[11.5px] text-slate-400">
                          {item.analysis_count} 个分析版本
                          {item.sample_group === "multi_version" ? " · 含新旧对比" : ""}
                        </div>
                      </td>
                      <td className="px-3 py-3.5 text-slate-500">{item.latest_prompt_version ?? "—"}</td>
                      <td className="px-3 py-3.5 text-slate-600">
                        {item.feedback_type ?? "—"}
                        {item.feedback_nature ? (
                          <span className="block text-[11px] text-slate-400">{verdictLabel(item.feedback_nature)}</span>
                        ) : null}
                      </td>
                      <td className="px-3 py-3.5">
                        <span className={evaluationStatusClass(item.status)}>{evaluationStatusLabel(item.status)}</span>
                        {item.evaluation && (
                          <div className="mt-1 text-[11px] text-slate-400">{verdictLabel(item.evaluation.overall_verdict)}</div>
                        )}
                      </td>
                      <td className="px-3 py-3.5">
                        {item.is_badcase ? (
                          <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[11px] text-rose-600">Badcase</span>
                        ) : (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                      <td className="px-3 py-3.5 text-slate-500">{formatDateTime(item.updated_at)}</td>
                      <td className="px-3 py-3.5 text-right">
                        <Link href={`/evaluations/${item.id}`} className="text-[12.5px] text-slate-600 hover:text-slate-900">
                          开始评测
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} totalPages={totalPages} total={list.pagination.total} pageSize={20} />
          </>
        )}
      </Card>
    </>
  );
}
