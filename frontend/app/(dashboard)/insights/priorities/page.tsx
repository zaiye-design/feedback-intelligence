import Link from "next/link";
import { ArrowUpRight, Scale } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { Card, EmptyState, PageHeader, Tag } from "@/components/ui";

export const dynamic = "force-dynamic";

const LEVEL_TONE: Record<string, string> = {
  P0: "border-red-200 bg-red-50 text-red-700",
  P1: "border-orange-200 bg-orange-50 text-orange-700",
  P2: "border-blue-200 bg-blue-50 text-blue-700",
  P3: "border-slate-200 bg-slate-50 text-slate-600",
};

export default async function InsightPrioritiesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const level = typeof params.level === "string" ? params.level : "";
  const page = Math.max(1, Number(typeof params.page === "string" ? params.page : 1));

  const result = await safeRequest(() => api.priorities({ level: level || undefined, page, page_size: 30 }));
  if (!result.ok) {
    return (
      <>
        <PageHeader title="优先级矩阵" description="样本内可解释评分，不含 Reach/Effort。" />
        <EmptyState
          icon={Scale}
          title="优先级尚未计算"
          description={result.error}
          actionHref="/insights"
          actionLabel="返回洞察总览"
        />
      </>
    );
  }
  const { items, pagination, summary } = result.data;

  return (
    <>
      <PageHeader
        title="优先级矩阵"
        description="评分 = 严重度 30 + 影响范围 25 + 样本频次 20 + 证据置信度 15 + 规避手段 10；缺失维度不计分，显示已知分与区间；不是 RICE。"
      />

      {summary && (
        <div className="grid gap-3 sm:grid-cols-4">
          {(["P0", "P1", "P2", "P3"] as const).map((name) => (
            <Card key={name} className="p-4">
              <div className="flex items-center justify-between">
                <span className={`rounded border px-1.5 py-0.5 text-[11px] ${LEVEL_TONE[name]}`}>{name}</span>
                <span className="text-[11px] text-slate-400">个议题</span>
              </div>
              <div className="mt-2 text-[22px] font-semibold text-slate-900">{summary.levels[name] ?? 0}</div>
            </Card>
          ))}
        </div>
      )}
      {summary && (
        <div className="mt-2 text-[11.5px] text-slate-500">
          共 {summary.total} 条；其中 {summary.tentative_count ?? 0} 条因缺失规避成本为暂定等级（区间跨阈值）。
        </div>
      )}

      <Card className="mt-4">
        <form method="get" className="flex flex-wrap items-center gap-3 px-5 py-4 text-[12px]">
          <label className="flex items-center gap-2 text-slate-500">
            优先级
            <select name="level" defaultValue={level} className="h-8 rounded-md border border-slate-300 px-2 text-[12.5px]">
              <option value="">全部</option>
              {["P0", "P1", "P2", "P3"].map((name) => (
                <option key={name} value={name}>{name}</option>
              ))}
            </select>
          </label>
          <button type="submit" className="h-8 rounded-md bg-slate-900 px-3 text-white hover:bg-slate-800">筛选</button>
          <Link href="/insights/priorities" className="text-slate-500 hover:text-slate-900">重置</Link>
          <span className="ml-auto text-[11px] text-slate-400">共 {pagination.total} 个议题</span>
        </form>
        <div className="overflow-x-auto">
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-y border-slate-100 bg-slate-50/60 text-left text-[11px] text-slate-500">
                <th className="px-4 py-2">#</th>
                <th className="px-3 py-2">Issue</th>
                <th className="px-3 py-2">议题</th>
                <th className="px-3 py-2">模块</th>
                <th className="px-3 py-2">等级</th>
                <th className="px-3 py-2">分数</th>
                <th className="px-3 py-2">主要依据</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item, index) => (
                <tr key={item.issue_number} className="border-b border-slate-100 align-top last:border-0">
                  <td className="px-4 py-3 text-slate-400">{(pagination.page - 1) * pagination.page_size + index + 1}</td>
                  <td className="px-3 py-3">
                    <Link href={`/insights/priorities/${item.issue_number}`} className="text-slate-600 hover:text-blue-700">
                      #{item.issue_number}
                    </Link>
                  </td>
                  <td className="max-w-[380px] px-3 py-3">
                    <Link href={`/insights/priorities/${item.issue_number}`} className="line-clamp-2 text-slate-900 hover:text-blue-700">
                      {item.title}
                    </Link>
                  </td>
                  <td className="px-3 py-3 text-slate-600">{item.module}</td>
                  <td className="px-3 py-3">
                    <span className={`rounded border px-1.5 py-0.5 text-[10.5px] ${LEVEL_TONE[item.priority_level] ?? LEVEL_TONE.P3}`}>
                      {item.priority_level}
                      {item.priority_tentative ? "（暂定）" : ""}
                    </span>
                    {item.priority_tentative && (
                      <div className="mt-1 text-[10px] text-amber-600">上限可达 {item.priority_level_high}</div>
                    )}
                  </td>
                  <td className="px-3 py-3 font-medium text-slate-800">
                    {item.score.toFixed(1)}
                    <div className="text-[10.5px] font-normal text-slate-400">
                      区间 {item.score_low.toFixed(1)}–{item.score_high.toFixed(1)}
                    </div>
                  </td>
                  <td className="max-w-[280px] px-3 py-3 text-[11.5px] text-slate-500">
                    {item.rationale.slice(0, 2).join(" ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-[12px]">
        <div className="flex gap-3">
          <a href="/api/insights/export/priorities.csv" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
            导出 CSV <ArrowUpRight size={12} />
          </a>
          <a href="/api/insights/export/priorities.json" className="inline-flex items-center gap-1 text-blue-700 hover:underline">
            导出 JSON <ArrowUpRight size={12} />
          </a>
        </div>
        <div className="flex gap-2 text-slate-500">
          <Link
            href={`/insights/priorities?${new URLSearchParams({ ...(level ? { level } : {}), page: String(Math.max(1, pagination.page - 1)) }).toString()}`}
            aria-disabled={pagination.page <= 1}
            className={pagination.page <= 1 ? "pointer-events-none text-slate-300" : "hover:text-slate-900"}
          >
            上一页
          </Link>
          <span>{pagination.page} / {pagination.total_pages}</span>
          <Link
            href={`/insights/priorities?${new URLSearchParams({ ...(level ? { level } : {}), page: String(Math.min(pagination.total_pages, pagination.page + 1)) }).toString()}`}
            aria-disabled={pagination.page >= pagination.total_pages}
            className={pagination.page >= pagination.total_pages ? "pointer-events-none text-slate-300" : "hover:text-slate-900"}
          >
            下一页
          </Link>
        </div>
      </div>

      {summary && (
        <Card className="mt-4">
          <div className="px-5 py-4">
            <div className="text-[12.5px] font-medium text-slate-800">评分口径与缺失数据</div>
            <ul className="mt-2 space-y-1 text-[11.5px] text-slate-500">
              {summary.notes.map((note, index) => <li key={index}>· {note}</li>)}
              {summary.missing_dimensions.map((item, index) => <li key={`m-${index}`}>· 缺失：{item}</li>)}
            </ul>
          </div>
        </Card>
      )}
    </>
  );
}
