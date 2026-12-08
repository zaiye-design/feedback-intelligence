import Link from "next/link";
import { ArrowUpRight, Filter, Layers } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import type { InsightProblem } from "@/lib/types";
import { Card, EmptyState, PageHeader, Tag } from "@/components/ui";
import { tierClass, tierLabel } from "@/lib/insight-format";

export const dynamic = "force-dynamic";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const PAGE_SIZE = 20;

function pick(params: Record<string, string | string[] | undefined>, key: string): string {
  const value = params[key];
  return Array.isArray(value) ? value[0] || "" : value || "";
}

export default async function InsightClustersPage({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const page = Math.max(1, Number(pick(params, "page") || 1));
  const tier = pick(params, "tier");
  const status = pick(params, "status");
  const module = pick(params, "module");
  const q = pick(params, "q");

  const result = await safeRequest(() =>
    api.insightProblems({
      tier: tier || undefined,
      status: status || undefined,
      module: module || undefined,
      q: q || undefined,
      page,
      page_size: PAGE_SIZE,
    }),
  );

  if (!result.ok) {
    return (
      <>
        <PageHeader title="问题聚类" description="保守规则归并后的独立问题与候选线索。" />
        <EmptyState
          icon={Layers}
          title="尚未生成洞察"
          description={result.error}
          actionHref="/insights"
          actionLabel="返回洞察总览"
        />
      </>
    );
  }

  const { items, pagination, facets } = result.data;
  const query = (extra: Record<string, string | number | undefined>) => {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries({ tier, status, module, q, ...extra })) {
      if (value !== undefined && value !== "") search.set(key, String(value));
    }
    const text = search.toString();
    return text ? `/insights/clusters?${text}` : "/insights/clusters";
  };

  return (
    <>
      <PageHeader
        title="问题聚类"
        description="2 个高置信度聚合并入统计，其余问题保持独立；候选关系只作线索。"
        actions={
          <Link href="/insights" className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-[13px] text-slate-700 hover:bg-slate-50">
            返回总览 <ArrowUpRight size={13} />
          </Link>
        }
      />

      <Card>
        <form method="get" className="flex flex-wrap items-end gap-3 px-5 py-4">
          <label className="flex flex-col gap-1 text-[11.5px] text-slate-500">
            搜索问题
            <input
              name="q"
              defaultValue={q}
              placeholder="输入名称或核心问题"
              className="h-8 w-56 rounded-md border border-slate-300 px-2.5 text-[12.5px] text-slate-800"
            />
          </label>
          <label className="flex flex-col gap-1 text-[11.5px] text-slate-500">
            优先级
            <select name="tier" defaultValue={tier} className="h-8 rounded-md border border-slate-300 px-2 text-[12.5px]">
              <option value="">全部</option>
              <option value="high">高优先级</option>
              <option value="medium">中优先级</option>
              <option value="low">低优先级</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-[11.5px] text-slate-500">
            状态
            <select name="status" defaultValue={status} className="h-8 rounded-md border border-slate-300 px-2 text-[12.5px]">
              <option value="">全部</option>
              <option value="merged">多 Issue 聚类</option>
              <option value="singleton">独立问题</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-[11.5px] text-slate-500">
            模块
            <select name="module" defaultValue={module} className="h-8 rounded-md border border-slate-300 px-2 text-[12.5px]">
              <option value="">全部</option>
              {facets.modules.map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          </label>
          <button type="submit" className="inline-flex h-8 items-center gap-1.5 rounded-md bg-slate-900 px-3 text-[12.5px] text-white hover:bg-slate-800">
            <Filter size={13} /> 查询
          </button>
          <Link href="/insights/clusters" className="text-[12px] text-slate-500 hover:text-slate-900">重置</Link>
        </form>
      </Card>

      <Card className="mt-4 overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-2.5 text-[11.5px] text-slate-500">
          <span>共 {pagination.total} 个问题</span>
          <span>按优先级分数排序</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-[12.5px]">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/60 text-left text-[11px] font-medium text-slate-500">
                <th className="px-4 py-2">排名</th>
                <th className="px-4 py-2">问题</th>
                <th className="px-3 py-2">状态</th>
                <th className="px-3 py-2">模块</th>
                <th className="px-3 py-2">Issue</th>
                <th className="px-3 py-2">置信度</th>
                <th className="px-3 py-2">优先级</th>
                <th className="px-3 py-2">分数</th>
                <th className="px-3 py-2">证据</th>
              </tr>
            </thead>
            <tbody>
              {items.map((problem: InsightProblem) => (
                <tr key={problem.id} className="border-b border-slate-100 align-top last:border-0">
                  <td className="px-4 py-3 text-slate-400">{problem.rank}</td>
                  <td className="max-w-[420px] px-4 py-3">
                    <Link href={`/insights/clusters/${problem.id}`} className="font-medium text-slate-900 hover:text-blue-700">
                      {problem.name}
                    </Link>
                    <div className="mt-0.5 line-clamp-1 text-[11.5px] text-slate-500">{problem.core_problem}</div>
                  </td>
                  <td className="px-3 py-3 text-slate-600">
                    {problem.status === "merged" ? "多 Issue" : "独立"}
                  </td>
                  <td className="px-3 py-3 text-slate-600">{problem.module}</td>
                  <td className="px-3 py-3 text-slate-600">{problem.issue_count}</td>
                  <td className="px-3 py-3 text-slate-600">{problem.confidence === "high" ? "高" : "中"}</td>
                  <td className="px-3 py-3">
                    <span className={`inline-flex rounded border px-1.5 py-0.5 text-[10.5px] ${tierClass(problem.tier)}`}>
                      {tierLabel(problem.tier)}
                    </span>
                  </td>
                  <td className="px-3 py-3 font-medium text-slate-800">{problem.score.toFixed(1)}</td>
                  <td className="px-3 py-3">
                    <Tag tone={problem.evidence_quality === "strong" ? "success" : problem.evidence_quality === "partial" ? "warning" : "danger"}>
                      {problem.evidence_quality === "strong" ? "充分" : problem.evidence_quality === "partial" ? "部分" : "不足"}
                    </Tag>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {pagination.total_pages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-[12px] text-slate-500">
            <span>
              第 {(pagination.page - 1) * pagination.page_size + 1}–{Math.min(pagination.page * pagination.page_size, pagination.total)} 个，共 {pagination.total} 个
            </span>
            <div className="flex gap-2">
              <Link
                href={query({ page: pagination.page - 1 })}
                aria-disabled={pagination.page <= 1}
                className={`rounded border px-2.5 py-1 ${pagination.page <= 1 ? "pointer-events-none border-slate-200 text-slate-300" : "border-slate-300 text-slate-700 hover:bg-slate-50"}`}
              >
                上一页
              </Link>
              <Link
                href={query({ page: pagination.page + 1 })}
                aria-disabled={pagination.page >= pagination.total_pages}
                className={`rounded border px-2.5 py-1 ${pagination.page >= pagination.total_pages ? "pointer-events-none border-slate-200 text-slate-300" : "border-slate-300 text-slate-700 hover:bg-slate-50"}`}
              >
                下一页
              </Link>
            </div>
          </div>
        )}
      </Card>
    </>
  );
}
