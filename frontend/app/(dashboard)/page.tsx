import Link from "next/link";
import {
  ArrowUpRight,
  CheckCircle2,
  CircleDot,
  Database,
  Inbox,
  MessageSquareText,
  UploadCloud,
} from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import {
  batchStatusClass,
  batchStatusLabel,
  formatDateTime,
  formatNumber,
  stateBadgeClass,
  stateLabel,
} from "@/lib/format";
import { BackendError, Card, CardHeader, EmptyState, PageHeader, StatCard } from "@/components/ui";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const result = await safeRequest(api.stats);

  if (!result.ok) {
    return (
      <>
        <PageHeader title="数据总览" description="平台内真实反馈数据的整体概览。" />
        <BackendError message={result.error} />
      </>
    );
  }

  const stats = result.data;
  const maxSource = Math.max(...stats.by_source.map((s) => s.count), 1);

  return (
    <>
      <PageHeader
        title="数据总览"
        description="以下统计全部来自平台数据库中的真实导入数据。"
        actions={
          <Link
            href="/import"
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800"
          >
            <UploadCloud size={15} strokeWidth={2} />
            导入数据
          </Link>
        }
      />

      {!stats.has_data ? (
        <Card className="mb-5">
          <EmptyState
            icon={Inbox}
            title="还没有任何反馈数据"
            description="平台尚未导入真实数据，因此不会展示虚构的统计数字。请先上传 Cherry Studio 原始反馈 CSV 文件开始使用。"
            actionHref="/import"
            actionLabel="前往数据导入"
          />
        </Card>
      ) : null}

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="反馈总数"
          value={formatNumber(stats.total_feedback)}
          hint="数据库中的全部反馈记录"
          icon={MessageSquareText}
        />
        <StatCard
          label="已导入数量"
          value={formatNumber(stats.imported_total)}
          hint="通过导入批次写入"
          icon={Database}
        />
        <StatCard
          label="开放 Issue"
          value={formatNumber(stats.open_issues)}
          hint="状态为 open 的反馈"
          icon={CircleDot}
        />
        <StatCard
          label="已关闭 Issue"
          value={formatNumber(stats.closed_issues)}
          hint="状态为 closed 的反馈"
          icon={CheckCircle2}
        />
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="不同来源的反馈数量"
            description={`当前共 ${formatNumber(stats.source_count)} 个数据来源`}
          />
          <div className="px-5 py-4">
            {stats.by_source.length === 0 ? (
              <div className="py-6 text-center text-[12.5px] text-slate-400">暂无来源数据</div>
            ) : (
              <ul className="space-y-3.5">
                {stats.by_source.map((source) => (
                  <li key={source.source}>
                    <div className="mb-1.5 flex items-center justify-between text-[12.5px]">
                      <span className="font-medium text-slate-700">{source.source}</span>
                      <span className="tabular-nums text-slate-500">
                        {formatNumber(source.count)} 条
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-slate-800"
                        style={{ width: `${Math.max((source.count / maxSource) * 100, 2)}%` }}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="最近导入记录"
            description={
              stats.last_import_at
                ? `最近一次成功导入：${formatDateTime(stats.last_import_at)}`
                : "尚无导入记录"
            }
            action={
              <Link
                href="/import"
                className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-slate-900"
              >
                全部 <ArrowUpRight size={13} />
              </Link>
            }
          />
          <div className="px-5 py-3">
            {stats.recent_imports.length === 0 ? (
              <div className="py-6 text-center text-[12.5px] text-slate-400">暂无导入记录</div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {stats.recent_imports.map((batch) => (
                  <li key={batch.id} className="flex items-center justify-between gap-4 py-3">
                    <div className="min-w-0">
                      <div className="truncate text-[12.5px] font-medium text-slate-800">
                        {batch.filename}
                      </div>
                      <div className="mt-0.5 text-[11.5px] text-slate-400">
                        {formatDateTime(batch.created_at)} · 新增 {batch.imported_count} · 跳过{" "}
                        {batch.skipped_count} · 失败 {batch.failed_count}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${batchStatusClass(batch.status)}`}
                    >
                      {batchStatusLabel(batch.status)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>

      <Card className="mt-5">
        <CardHeader
          title="最近反馈记录"
          description="按 Issue 创建时间排序的最新 5 条"
          action={
            <Link
              href="/feedback"
              className="inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-slate-900"
            >
              查看全部 <ArrowUpRight size={13} />
            </Link>
          }
        />
        {stats.recent_feedback.length === 0 ? (
          <div className="py-10 text-center text-[12.5px] text-slate-400">暂无反馈数据</div>
        ) : (
          <table className="w-full text-left text-[12.5px]">
            <thead>
              <tr className="border-b border-slate-100 text-[11.5px] uppercase tracking-wide text-slate-400">
                <th className="px-5 py-2.5 font-medium">Issue</th>
                <th className="px-5 py-2.5 font-medium">标题</th>
                <th className="px-5 py-2.5 font-medium">状态</th>
                <th className="px-5 py-2.5 font-medium">作者</th>
                <th className="px-5 py-2.5 font-medium">来源</th>
                <th className="px-5 py-2.5 font-medium">创建时间</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {stats.recent_feedback.map((item) => (
                <tr key={item.id} className="hover:bg-slate-50/70">
                  <td className="px-5 py-3 tabular-nums text-slate-400">#{item.issue_number}</td>
                  <td className="max-w-[420px] px-5 py-3">
                    <Link
                      href={`/feedback/${item.id}`}
                      className="line-clamp-1 font-medium text-slate-800 hover:text-blue-700"
                    >
                      {item.title}
                    </Link>
                  </td>
                  <td className="px-5 py-3">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${stateBadgeClass(item.state)}`}
                    >
                      {stateLabel(item.state)}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-slate-600">{item.author ?? "—"}</td>
                  <td className="px-5 py-3 text-slate-600">{item.source_name}</td>
                  <td className="px-5 py-3 text-slate-500">{formatDateTime(item.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  );
}
