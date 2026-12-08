import Link from "next/link";
import { ArrowUpRight, Download, FileText } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { Card, CardHeader, PageHeader } from "@/components/ui";
import { tierLabel } from "@/lib/insight-format";

export const dynamic = "force-dynamic";

export default async function InsightReportPage() {
  const [reportResult, narrativeResult, priorityResult] = await Promise.all([
    safeRequest(() => api.insightReport()),
    safeRequest(() => api.insightsNarrative()),
    safeRequest(() => api.prioritySummary()),
  ]);

  if (!reportResult.ok) {
    return (
      <>
        <PageHeader title="产品洞察报告" description="可追溯、可导出的完整报告。" />
        <Card className="p-6 text-[13px] text-slate-600">{reportResult.error}</Card>
      </>
    );
  }
  const report = reportResult.data;
  const narrative = narrativeResult.ok ? narrativeResult.data : null;
  const totals = report.totals;
  const prioritySummary = priorityResult.ok ? priorityResult.data : null;
  const p0 = prioritySummary?.levels?.P0 ?? 0;
  const tentative = prioritySummary?.tentative_count ?? 0;
  const high = report.problems.filter((p) => p.tier === "high");

  return (
    <>
      <PageHeader
        title="产品洞察报告"
        description="统计口径统一为唯一 Issue；49 条是分层便利样本，不代表全部 300 条。"
        actions={
          <div className="flex gap-2">
            <a
              href="/api/insights/export/markdown"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-[12.5px] text-slate-700 hover:bg-slate-50"
            >
              <FileText size={13} /> Markdown
            </a>
            <a
              href="/api/insights/export/priorities.csv"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-[12.5px] text-slate-700 hover:bg-slate-50"
            >
              <Download size={13} /> 优先级 CSV
            </a>
            <a
              href="/api/insights/export/priorities.json"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-[12.5px] text-slate-700 hover:bg-slate-50"
            >
              <Download size={13} /> JSON
            </a>
          </div>
        }
      />

      <div className="grid gap-4 lg:grid-cols-4">
        {[
          ["样本 Issue", totals.sample_size],
          ["独立问题", report.problems.length],
          ["产品主题", report.themes.length],
          ["P4.2 P0（≥85）", p0],
        ].map(([label, value]) => (
          <Card key={String(label)} className="p-4">
            <div className="text-[11.5px] text-slate-500">{label}</div>
            <div className="mt-1 text-[22px] font-semibold text-slate-900">{value}</div>
          </Card>
        ))}
      </div>

      <Card className="mt-4">
        <CardHeader title="执行摘要" description="结论均可回溯到 Issue。" />
        <div className="space-y-2 px-5 pb-5 text-[12.5px] leading-relaxed text-slate-700">
          <p>
            本报告基于 {totals.sample_size} 个唯一 Issue（已排除内部审计任务），识别出 {report.problems.length} 个独立问题；
            按 P4.2 可解释评分，已知分 ≥85 的 P0 问题 {p0} 个，另有 {tentative} 个暂定等级（缺失规避成本，区间跨阈值）。
            问题来自现有 stage3.7-v1 分析，未新增模型调用。
          </p>
          <p>
            证据只采用通过逐字校验的正文引用（共 {totals.quotes_valid}/{totals.quotes_total} 条有效）。
            相似度是文本/规则信号，不是准确率；本轮只保留 1 组保守合并，其余保持独立。
            P4.1 的「洞察等级」与 P4.2 的 P0–P3 是两套口径，本页统计卡只使用 P4.2。
          </p>
          {narrative && <p>{narrative.sections.find((s) => s.key === "priority")?.body}</p>}
        </div>
      </Card>

      {narrative && (
        <Card className="mt-4">
          <CardHeader title="历史基线" description="300 条真实 Issue 的客观事实，与 49 条样本分开。" />
          <div className="grid gap-4 px-5 pb-5 text-[12px] sm:grid-cols-3">
            <div>
              <div className="text-slate-500">库内 Issue</div>
              <div className="text-[18px] font-semibold text-slate-900">{narrative.baseline.total_issues}</div>
              <div className="text-[11px] text-slate-400">开放 {narrative.baseline.states.open} / 关闭 {narrative.baseline.states.closed}</div>
            </div>
            <div>
              <div className="text-slate-500">已分析</div>
              <div className="text-[18px] font-semibold text-slate-900">{narrative.baseline.analyzed_issues}</div>
              <div className="text-[11px] text-slate-400">覆盖率 {(narrative.baseline.coverage * 100).toFixed(1)}%</div>
            </div>
            <div>
              <div className="text-slate-500">月度分布</div>
              <div className="text-[12px] text-slate-700">
                {narrative.baseline.months.map((m) => `${m.month} ${m.issues}`).join(" · ")}
              </div>
            </div>
          </div>
        </Card>
      )}

      <Card className="mt-4">
        <CardHeader title="问题聚类（P4.1 洞察排序）" description="展示历史洞察等级，不等同于 P4.2 优先级；每个问题列出唯一 Issue 数与证据。" />
        <div className="divide-y divide-slate-100">
          {report.problems.slice(0, 15).map((problem) => (
            <div key={problem.id} className="px-5 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] text-slate-400">#{problem.rank}</span>
                <Link href={`/insights/clusters/${problem.id}`} className="text-[13px] font-medium text-slate-900 hover:text-blue-700">
                  {problem.name}
                </Link>
                <span className="rounded border border-slate-200 px-1.5 py-0.5 text-[10.5px] text-slate-600">
                  洞察 {tierLabel(problem.tier)} · {problem.score.toFixed(1)}
                </span>
                <span className="text-[11px] text-slate-500">{problem.issue_count} 个 Issue</span>
              </div>
              <p className="mt-1 line-clamp-2 text-[12px] text-slate-600">{problem.core_problem}</p>
              <div className="mt-1 text-[11px] text-slate-400">
                {problem.issue_numbers.map((n) => `#${n}`).join("、")}
              </div>
            </div>
          ))}
        </div>
        <div className="border-t border-slate-100 px-5 py-3 text-[12px]">
          <span className="mr-3 text-[11px] text-slate-400">P4.1 洞察等级仅用于历史排序</span>
          <Link href="/insights/clusters" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
            查看全部 {report.problems.length} 个问题 <ArrowUpRight size={12} />
          </Link>
        </div>
      </Card>

      <Card className="mt-4">
        <CardHeader title="主题分布" description="多标签，Issue 总数去重。" />
        <div className="grid gap-x-8 gap-y-1.5 px-5 pb-5 text-[12px] sm:grid-cols-2">
          {report.themes.map((theme) => (
            <div key={theme.id} className="flex justify-between border-b border-slate-50 py-1">
              <span className="text-slate-600">{theme.name}</span>
              <span className="text-slate-800">{theme.issue_count} 个 Issue</span>
            </div>
          ))}
        </div>
      </Card>

      <Card className="mt-4">
        <CardHeader title="数据局限与风险" />
        <ul className="space-y-1.5 px-5 pb-5 text-[12px] text-slate-600">
          {report.limitations.map((item, index) => <li key={index}>· {item}</li>)}
          {narrative?.missing_dimensions.map((item, index) => <li key={`m-${index}`}>· 缺失：{item}</li>)}
        </ul>
      </Card>

      <div className="mt-4 flex flex-wrap gap-4 text-[12px]">
        <Link href="/insights/priorities" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
          优先级矩阵 <ArrowUpRight size={12} />
        </Link>
        <Link href="/insights/trends" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
          历史基线与趋势 <ArrowUpRight size={12} />
        </Link>
        <a href="/api/insights/export/clusters" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
          聚类 CSV <ArrowUpRight size={12} />
        </a>
        <a href="/api/insights/export/themes" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
          主题 CSV <ArrowUpRight size={12} />
        </a>
      </div>
    </>
  );
}
