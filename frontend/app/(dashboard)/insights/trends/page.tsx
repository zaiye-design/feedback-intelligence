import Link from "next/link";
import { ArrowUpRight, TrendingUp } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { Card, CardHeader, EmptyState, PageHeader } from "@/components/ui";

export const dynamic = "force-dynamic";

export default async function InsightTrendsPage() {
  const [baselineResult, trendResult] = await Promise.all([
    safeRequest(() => api.insightsBaseline()),
    safeRequest(() => api.insightsTrends()),
  ]);

  if (!baselineResult.ok || !trendResult.ok) {
    return (
      <>
        <PageHeader title="历史基线" description="300 条真实 Issue 的客观分布。" />
        <EmptyState
          icon={TrendingUp}
          title="基线暂不可用"
          description={!baselineResult.ok ? baselineResult.error : !trendResult.ok ? trendResult.error : ""}
          actionHref="/insights"
          actionLabel="返回洞察总览"
        />
      </>
    );
  }
  const baseline = baselineResult.data;
  const trend = trendResult.data;
  const maxMonth = Math.max(...baseline.months.map((m) => m.issues), 1);

  return (
    <>
      <PageHeader
        title="历史基线与时间分布"
        description="基线统计全部 300 条真实 Issue；时间趋势仅基于 49 条分层样本，不能当作全量趋势。"
      />

      <div className="grid gap-4 lg:grid-cols-4">
        <Card className="p-5">
          <div className="text-[12px] text-slate-500">库内 Issue</div>
          <div className="mt-1 text-[24px] font-semibold text-slate-900">{baseline.total_issues}</div>
          <div className="mt-1 text-[11.5px] text-slate-500">
            开放 {baseline.states.open || 0} · 已关闭 {baseline.states.closed || 0}
          </div>
        </Card>
        <Card className="p-5">
          <div className="text-[12px] text-slate-500">已分析 Issue</div>
          <div className="mt-1 text-[24px] font-semibold text-slate-900">{baseline.analyzed_issues}</div>
          <div className="mt-1 text-[11.5px] text-slate-500">stage3.7-v1 成功分析</div>
        </Card>
        <Card className="p-5">
          <div className="text-[12px] text-slate-500">洞察样本</div>
          <div className="mt-1 text-[24px] font-semibold text-slate-900">{baseline.sample_issues}</div>
          <div className="mt-1 text-[11.5px] text-slate-500">排除 #19830 内部审计任务</div>
        </Card>
        <Card className="p-5">
          <div className="text-[12px] text-slate-500">分析覆盖率</div>
          <div className="mt-1 text-[24px] font-semibold text-slate-900">
            {(baseline.coverage * 100).toFixed(1)}%
          </div>
          <div className="mt-1 text-[11.5px] text-slate-500">覆盖率不等于统计代表性</div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="300 条 Issue 的月度分布" description="按 Issue 创建时间统计。" />
          <div className="space-y-2 px-5 pb-5">
            {baseline.months.map((month) => (
              <div key={month.month} className="flex items-center gap-3 text-[12px]">
                <span className="w-16 text-slate-500">{month.month}</span>
                <div className="h-2 flex-1 rounded-full bg-slate-100">
                  <div
                    className="h-2 rounded-full bg-slate-700"
                    style={{ width: `${(month.issues / maxMonth) * 100}%` }}
                  />
                </div>
                <span className="w-8 text-right text-slate-700">{month.issues}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="原始标签 Top 12" description="GitHub 标签，未经语义验证。" />
          <div className="grid grid-cols-2 gap-x-6 gap-y-1.5 px-5 pb-5 text-[12px]">
            {baseline.labels.map((label) => (
              <div key={label.label} className="flex justify-between border-b border-slate-50 py-1">
                <span className="text-slate-600">{label.label}</span>
                <span className="text-slate-800">{label.issues}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader title="49 条样本的月度构成" description="样本量小，月度差异不应作为趋势结论。" />
        <div className="overflow-x-auto">
          <table className="w-full text-[12px]">
            <thead>
              <tr className="border-y border-slate-100 bg-slate-50/60 text-left text-[11px] text-slate-500">
                <th className="px-4 py-2">月份</th>
                <th className="px-3 py-2">样本 Issue</th>
                <th className="px-3 py-2">类型构成</th>
                <th className="px-3 py-2">模块构成</th>
              </tr>
            </thead>
            <tbody>
              {trend.points.map((point) => (
                <tr key={point.month} className="border-b border-slate-100 align-top last:border-0">
                  <td className="px-4 py-2.5 text-slate-700">{point.month}</td>
                  <td className="px-3 py-2.5 text-slate-700">{point.sample_issues}</td>
                  <td className="px-3 py-2.5 text-slate-600">
                    {Object.entries(point.types).map(([key, value]) => `${key} ${value}`).join(" · ")}
                  </td>
                  <td className="px-3 py-2.5 text-slate-600">
                    {Object.entries(point.modules).map(([key, value]) => `${key} ${value}`).join(" · ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="px-5 py-3 text-[11.5px] text-slate-500">
          时间窗口使用 Issue 创建月份作为代理，缺少发布版本映射。
        </p>
      </Card>

      <div className="mt-4 flex gap-4 text-[12px]">
        <Link href="/insights/priorities" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
          查看优先级矩阵 <ArrowUpRight size={12} />
        </Link>
        <Link href="/insights" className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-900">
          返回洞察总览
        </Link>
      </div>
    </>
  );
}
