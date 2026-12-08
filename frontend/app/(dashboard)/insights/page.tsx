import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  Boxes,
  CircleAlert,
  FileText,
  Layers,
  Lightbulb,
  ShieldCheck,
  Tags,
} from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import type { InsightRelation, InsightTheme } from "@/lib/types";
import { EmptyState, PageHeader, Card, CardHeader, Tag } from "@/components/ui";
import { InsightGenerateButton } from "@/components/insight-generate";
import { tierLabel, tierClass, confidenceLabel, evidenceQualityLabel, evidenceQualityClass } from "@/lib/insight-format";

export const dynamic = "force-dynamic";

export default async function InsightsPage() {
  const [overviewResult, themesResult, topResult, relationsResult, priorityResult] = await Promise.all([
    safeRequest(() => api.insightsOverview()),
    safeRequest(() => api.insightThemes()),
    safeRequest(() => api.insightProblems({ tier: "high", page_size: 8 })),
    safeRequest(() => api.insightRelations()),
    safeRequest(() => api.prioritySummary()),
  ]);

  if (!overviewResult.ok) {
    return (
      <>
        <PageHeader
          title="产品洞察"
          description="从真实用户反馈中识别独立问题、需求与产品机会。"
        />
        <EmptyState
          icon={Lightbulb}
          title="尚未生成产品洞察"
          description="洞察完全基于现有分析结果在本地生成，不调用模型、不消耗 Token。"
          actionHref="/insights"
          actionLabel="重新检查"
        />
      </>
    );
  }

  const overview = overviewResult.data;
  const totals = overview.totals;
  const themes: InsightTheme[] = themesResult.ok ? themesResult.data.items : [];
  const top = topResult.ok ? topResult.data.items : [];
  const relations: InsightRelation[] = relationsResult.ok ? relationsResult.data.items : [];
  const priority = priorityResult.ok ? priorityResult.data : null;
  const highPriority = priority?.levels?.P0 ?? totals.high_priority;
  const maxTheme = Math.max(1, ...themes.map((theme) => theme.issue_count));

  return (
    <>
      <PageHeader
        title="产品洞察"
        description="从真实用户反馈中识别独立问题、需求与产品机会。"
        actions={
          <div className="flex items-center gap-2">
            <Link
              href="/insights/report"
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-[13px] text-slate-700 hover:bg-slate-50"
            >
              <FileText size={14} /> 查看完整报告
            </Link>
            <InsightGenerateButton variant="subtle" />
          </div>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2 text-[12px] text-slate-500">
        <span className="rounded border border-amber-200 bg-amber-50 px-2 py-1 text-amber-700">
          49 个唯一 Issue 是分层便利样本，不代表 300 条全量比例
        </span>
        <span className="rounded border border-slate-200 bg-white px-2 py-1">
          方法版本 {overview.method_version}
        </span>
        <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-emerald-700">
          新增模型调用 {totals.model_calls} 次
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 xl:grid-cols-7">
        <Stat label="分析 Issue" value={totals.sample_size} hint={`排除 #${totals.excluded_issue}`} />
        <Stat label="独立问题" value={totals.problem_count} hint="按唯一 Issue 去重" />
        <Stat label="问题聚类" value={totals.merged_clusters} hint={`${totals.singletons} 个独立问题`} />
        <Stat label="产品主题" value={totals.theme_count} hint="多标签、按 Issue 去重" />
        <Stat label="高优先级" value={highPriority} tone="danger" hint="P0，样本内评分 ≥85" />
        <Stat label="待确认候选" value={totals.pending_candidates} tone="warning" hint="未并入聚类统计" />
        <Stat
          label="证据有效率"
          value={`${(totals.evidence_rate * 100).toFixed(1)}%`}
          hint={`${totals.quotes_valid}/${totals.quotes_total} 条逐字校验`}
        />
      </div>

      {priorityResult.ok && (
        <div className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-[12px] text-slate-600">
          <span className="font-medium text-slate-800">P4.2 优先级</span>
          <span>P0 {priorityResult.data.levels.P0 ?? 0}</span>
          <span>P1 {priorityResult.data.levels.P1 ?? 0}</span>
          <span>P2 {priorityResult.data.levels.P2 ?? 0}</span>
          <span>P3 {priorityResult.data.levels.P3 ?? 0}</span>
          <Link href="/insights/priorities" className="ml-auto inline-flex items-center gap-1 text-blue-700 hover:underline">
            查看优先级矩阵 <ArrowUpRight size={12} />
          </Link>
        </div>
      )}

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            title="最值得优先解决的问题"
            description="样本内可解释评分，不含 Reach/Effort/商业影响，不是 RICE。"
            action={
              <Link href="/insights/priorities" className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-slate-900">
                全部优先级 <ArrowUpRight size={12} />
              </Link>
            }
          />
          {top.length === 0 ? (
            <div className="px-5 py-10 text-center text-[12.5px] text-slate-500">暂无高优先级问题</div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {top.map((problem) => (
                <li key={problem.id} className="px-5 py-3.5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] text-slate-400">#{problem.rank}</span>
                        <Link
                          href={`/insights/clusters/${problem.id}`}
                          className="truncate text-[13px] font-medium text-slate-900 hover:text-blue-700"
                        >
                          {problem.name}
                        </Link>
                        <Tag tone="neutral">{problem.module}</Tag>
                        <Tag tone={problem.tier === "high" ? "danger" : "warning"}>
                          P4.1 洞察 · {tierLabel(problem.tier)} · {problem.score.toFixed(1)}
                        </Tag>
                      </div>
                      <div className="mt-1 text-[12px] text-slate-500">
                        {problem.issue_count} 个唯一 Issue · {problem.issue_numbers.map((n) => `#${n}`).join(" ")}
                      </div>
                    </div>
                    <span className="shrink-0 text-[11px] text-slate-400">
                      {confidenceLabel(problem.confidence)}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title="主题分布" description="Issue 可属于多个主题，统计按唯一 Issue 去重。" action={<Link href="/insights/themes" className="text-[12px] text-slate-500 hover:text-slate-900">全部</Link>} />
          <div className="space-y-3 px-5 py-4">
            {themes.slice(0, 9).map((theme) => (
              <div key={theme.id}>
                <div className="flex items-center justify-between text-[12px]">
                  <span className="text-slate-700">{theme.name}</span>
                  <span className="text-slate-500">{theme.issue_count}</span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                  <div
                    className="h-1.5 rounded-full bg-slate-800"
                    style={{ width: `${(theme.issue_count / maxTheme) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader
            title="待确认候选关系"
            description="相似但不足以合并的关系，仅作线索，不计入问题统计。"
            action={<Link href="/insights/clusters" className="text-[12px] text-slate-500 hover:text-slate-900">查看聚类</Link>}
          />
          {relations.length === 0 ? (
            <div className="px-5 py-8 text-center text-[12.5px] text-slate-500">暂无候选关系</div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {relations.map((relation) => (
                <li key={relation.id} className="px-5 py-3 text-[12px] text-slate-600">
                  <div className="flex items-center gap-2">
                    <CircleAlert size={13} className="text-amber-500" />
                    <span className="font-medium text-slate-800">
                      #{relation.issue_a} ↔ #{relation.issue_b}
                    </span>
                    <span className="text-[11px] text-slate-400">相似度 {relation.similarity.toFixed(2)}</span>
                  </div>
                  <p className="mt-1 pl-5 text-slate-500">{relation.note}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title="数据边界与限制" description="以下限制同样展示在完整报告中。" />
          <ul className="space-y-2 px-5 py-4 text-[12px] text-slate-600">
            {overview.limitations.map((item, index) => (
              <li key={index} className="flex items-start gap-2">
                <ShieldCheck size={13} className="mt-0.5 shrink-0 text-slate-400" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="mt-4 flex flex-wrap gap-2 text-[12px]">
        <QuickLink href="/insights/clusters" icon={<Layers size={13} />} label="问题聚类" />
        <QuickLink href="/insights/themes" icon={<Tags size={13} />} label="主题分析" />
        <QuickLink href="/insights/priorities" icon={<Boxes size={13} />} label="优先级矩阵" />
        <QuickLink href="/insights/trends" icon={<Boxes size={13} />} label="历史基线与趋势" />
        <QuickLink href="/insights/report" icon={<FileText size={13} />} label="完整报告与导出" />
      </div>

      <p className="mt-4 flex items-start gap-1.5 text-[11px] text-slate-400">
        <AlertTriangle size={12} className="mt-0.5" />
        所有数字来自本地数据库快照；评论数不代表用户人数，Issue 标签不等同于已验证的语义分类。
      </p>
    </>
  );
}

function Stat({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "default" | "danger" | "warning";
}) {
  const color =
    tone === "danger" ? "text-red-600" : tone === "warning" ? "text-amber-600" : "text-slate-900";
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-4 py-3.5 shadow-card">
      <div className="text-[11.5px] text-slate-500">{label}</div>
      <div className={`mt-1 text-[24px] font-semibold leading-none ${color}`}>{value}</div>
      {hint && <div className="mt-1.5 truncate text-[10.5px] text-slate-400">{hint}</div>}
    </div>
  );
}

function QuickLink({ href, icon, label }: { href: string; icon: React.ReactNode; label: string }) {
  return (
    <Link
      href={href}
      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-slate-600 hover:border-slate-300 hover:text-slate-900"
    >
      {icon}
      {label}
    </Link>
  );
}
