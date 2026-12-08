import Link from "next/link";
import { ArrowUpRight, CheckCircle2, Layers, ListChecks, Users } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { clusterRunStatusClass, clusterRunStatusLabel, similarityText } from "@/lib/cluster-format";
import { formatDateTime, formatNumber } from "@/lib/format";
import { ClusterRunPanel } from "@/components/cluster-run-panel";
import { BackendError, Card, CardHeader, EmptyState, PageHeader, StatCard } from "@/components/ui";

export const dynamic = "force-dynamic";

export default async function ClustersOverviewPage() {
  const [statsResult, candidatesResult] = await Promise.all([
    safeRequest(api.clusterStats),
    safeRequest(() => api.clusterList({ status: "proposed", page_size: 5, sort: "similarity_desc" })),
  ]);

  if (!statsResult.ok) {
    return (
      <>
        <PageHeader title="问题聚类" description="跨 Issue 的问题聚类与人工审核。" />
        <BackendError message={statsResult.error} />
      </>
    );
  }

  const stats = statsResult.data;
  const candidates = candidatesResult.ok ? candidatesResult.data.items : [];
  const distribution = new Map(stats.status_distribution.map((item) => [item.value, item.count]));
  const maxCount = Math.max(...stats.status_distribution.map((item) => item.count), 1);
  const lastRun = stats.last_run;

  return (
    <>
      <PageHeader
        title="问题聚类"
        description="基于 AI 分析出的问题单元，识别重复反馈与相似问题候选，所有候选必须人工确认后才算成立。"
        actions={
          <Link
            href="/clusters/candidates"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-[12.5px] font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            查看候选列表
            <ArrowUpRight size={14} />
          </Link>
        }
      />

      <div className="mb-4">
        <ClusterRunPanel lastRun={lastRun} />
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="已确认问题组"
          value={formatNumber(stats.confirmed_clusters)}
          hint={`共 ${formatNumber(stats.confirmed_memberships)} 个问题单元`}
          icon={CheckCircle2}
        />
        <StatCard
          label="待审核候选组"
          value={formatNumber(stats.proposed_clusters)}
          hint="算法生成，等待人工判断"
          icon={ListChecks}
        />
        <StatCard
          label="涉及的 Issue"
          value={formatNumber(stats.issues_involved)}
          hint={`成员总数 ${formatNumber(stats.memberships)} 个单元`}
          icon={Users}
        />
        <StatCard
          label="重复反馈组"
          value={formatNumber(stats.duplicate_feedback_groups)}
          hint={`完全重复成员 ${formatNumber(stats.exact_duplicate_members)} 个`}
          icon={Layers}
        />
      </div>

      {stats.total_clusters === 0 ? (
        <Card className="mt-4">
          <EmptyState
            icon={Layers}
            title="还没有聚类结果"
            description="聚类基于 Stage 2 已完成的 AI 分析。请先确认至少两条反馈完成分析，然后点击上方「运行聚类」。候选组不会自动确认。"
            actionHref="/clusters/candidates"
            actionLabel="查看候选列表"
          />
        </Card>
      ) : (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="聚类状态分布" description="所有聚类组按当前审核状态统计。" />
            <div className="space-y-3 px-5 py-4">
              {[
                { key: "proposed", label: "待审核" },
                { key: "confirmed", label: "已确认" },
                { key: "rejected", label: "已拒绝" },
                { key: "archived", label: "已归档" },
              ].map((row) => {
                const count = distribution.get(row.key) ?? 0;
                return (
                  <div key={row.key}>
                    <div className="mb-1 flex items-center justify-between text-[12px] text-slate-600">
                      <span>{row.label}</span>
                      <span className="text-slate-900">{formatNumber(count)}</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100">
                      <div
                        className={`h-1.5 rounded-full ${
                          row.key === "confirmed"
                            ? "bg-emerald-500"
                            : row.key === "proposed"
                              ? "bg-amber-400"
                              : row.key === "rejected"
                                ? "bg-red-400"
                                : "bg-slate-300"
                        }`}
                        style={{ width: `${Math.round((count / maxCount) * 100)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
              <p className="pt-1 text-[11px] text-slate-400">
                平均每组 {stats.avg_cluster_size.toFixed(2)} 个问题单元。
              </p>
            </div>
          </Card>

          <Card>
            <CardHeader
              title="待审核候选"
              description="按算法相似度排序，仅供参考，不代表问题相同的概率。"
              action={
                <Link
                  href="/clusters/candidates?status=proposed"
                  className="text-[12px] text-slate-500 hover:text-slate-900"
                >
                  全部
                </Link>
              }
            />
            {candidates.length === 0 ? (
              <p className="px-5 py-8 text-center text-[12.5px] text-slate-400">暂无待审核候选</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {candidates.map((item) => (
                  <li key={item.id} className="flex items-start justify-between gap-3 px-5 py-3">
                    <div className="min-w-0">
                      <Link
                        href={`/clusters/${item.id}`}
                        className="text-[12.5px] font-medium text-slate-900 hover:underline"
                      >
                        {item.name}
                      </Link>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {item.feedback_count} 条反馈 · {item.member_count} 个问题单元 ·{" "}
                        相似度 {similarityText(item.avg_similarity)}
                      </p>
                    </div>
                    <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10.5px] text-slate-600">
                      {item.feedback_type ?? "未分类"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}

      <Card className="mt-4">
        <CardHeader title="最近聚类任务" description="每次运行都会保留参数与结果，便于追溯。" />
        {stats.recent_runs.length === 0 ? (
          <p className="px-5 py-8 text-center text-[12.5px] text-slate-400">还没有聚类任务</p>
        ) : (
          <table className="w-full text-left">
            <thead className="border-y border-slate-100 bg-slate-50/60 text-[11.5px] text-slate-500">
              <tr>
                <th className="px-5 py-2.5 font-medium">任务</th>
                <th className="px-2 py-2.5 font-medium">状态</th>
                <th className="px-2 py-2.5 font-medium">问题单元 / 候选组</th>
                <th className="px-2 py-2.5 font-medium">参数</th>
                <th className="px-2 py-2.5 font-medium">创建时间</th>
                <th className="px-2 py-2.5 font-medium">说明</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {stats.recent_runs.map((run) => {
                const params = run.parameters ?? {};
                const threshold =
                  typeof params.threshold === "number" ? params.threshold.toFixed(2) : "—";
                return (
                  <tr key={run.id} className="text-[12px] text-slate-600">
                    <td className="px-5 py-3">#{run.id}</td>
                    <td className="px-2 py-3">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] ring-1 ring-inset ${clusterRunStatusClass(run.status)}`}
                      >
                        {clusterRunStatusLabel(run.status)}
                      </span>
                    </td>
                    <td className="px-2 py-3">
                      {run.processed_items}/{run.total_items} · {run.candidate_count}
                    </td>
                    <td className="px-2 py-3">
                      阈值 {threshold} · 最小{" "}
                      {typeof params.min_cluster_size === "number" ? params.min_cluster_size : "—"}
                    </td>
                    <td className="px-2 py-3">{formatDateTime(run.created_at)}</td>
                    <td className="max-w-[260px] px-2 py-3 text-[11px] text-slate-500">
                      {run.error_message ?? `${run.algorithm} ${run.algorithm_version}`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </>
  );
}
