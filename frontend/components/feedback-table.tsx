"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Sparkles,
  XCircle,
} from "lucide-react";

import { clientApi, ClientApiError } from "@/lib/client-api";
import {
  analysisStatusClass,
  analysisStatusLabel,
  percent,
  reviewStatusClass,
  reviewStatusLabel,
  runStatusLabel,
} from "@/lib/analysis-format";
import { formatDateTime, stateBadgeClass, stateLabel } from "@/lib/format";
import type { AnalysisRun, AnalysisRunDetail, FeedbackListItem } from "@/lib/types";

import { Tag } from "./ui";

type Props = {
  items: FeedbackListItem[];
  latestRun: AnalysisRun | null;
  batchLimit: number;
};

const ACTIVE = new Set(["queued", "running"]);

export function FeedbackTable({ items, latestRun, batchLimit }: Props) {
  const router = useRouter();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [run, setRun] = useState<AnalysisRunDetail | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const selectedIds = useMemo(() => Array.from(selected), [selected]);
  const activeRun = run ?? (latestRun && ACTIVE.has(latestRun.status) ? (latestRun as AnalysisRunDetail) : null);
  const done = activeRun ? activeRun.completed_count + activeRun.failed_count : 0;

  const stopPolling = useCallback(() => {
    if (timer.current) {
      clearTimeout(timer.current);
      timer.current = null;
    }
  }, []);

  const poll = useCallback(
    async (runId: number) => {
      try {
        const detail = await clientApi.run(runId);
        setRun(detail);
        if (ACTIVE.has(detail.status)) {
          timer.current = setTimeout(() => void poll(runId), 1200);
        } else {
          setStarting(false);
          setSelected(new Set());
          router.refresh();
        }
      } catch (err) {
        setStarting(false);
        setError(err instanceof Error ? err.message : "获取任务进度失败");
      }
    },
    [router],
  );

  useEffect(() => {
    if (latestRun && ACTIVE.has(latestRun.status)) {
      void poll(latestRun.id);
    }
    return stopPolling;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function start(action: () => Promise<AnalysisRunDetail>) {
    setError(null);
    setStarting(true);
    try {
      const created = await action();
      setRun(created);
      void poll(created.id);
    } catch (err) {
      setStarting(false);
      if (err instanceof ClientApiError && err.status === 0) {
        setError("无法连接后端服务");
      } else {
        setError(err instanceof Error ? err.message : "发起分析失败");
      }
    }
  }

  async function retryFailed(runId: number) {
    await start(() => clientApi.retryRun(runId));
  }

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else if (next.size < batchLimit) {
        next.add(id);
      }
      return next;
    });
  }

  function toggleAll() {
    if (selected.size === items.length) {
      setSelected(new Set());
    } else {
      setSelected(new Set(items.slice(0, batchLimit).map((item) => item.id)));
    }
  }

  const allSelected = items.length > 0 && selected.size === Math.min(items.length, batchLimit);
  const failedItems = run?.items.filter((item) => item.status === "failed") ?? [];

  return (
    <>
      {error ? (
        <div className="flex items-start gap-2 border-b border-red-100 bg-red-50 px-5 py-2.5 text-[12px] text-red-700">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          {error}
        </div>
      ) : null}

      {selected.size > 0 ? (
        <div className="flex items-center justify-between gap-3 border-b border-blue-100 bg-blue-50/70 px-5 py-2.5">
          <div className="text-[12.5px] text-blue-900">
            已选择 <span className="font-semibold tabular-nums">{selected.size}</span> 条反馈
            {selected.size >= batchLimit ? `（单次最多 ${batchLimit} 条）` : ""}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSelected(new Set())}
              className="rounded-md px-2 py-1 text-[12px] text-slate-500 hover:text-slate-800"
            >
              取消选择
            </button>
            <button
              type="button"
              disabled={starting}
              onClick={() => void start(() => clientApi.batchAnalyze(selectedIds))}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-[12px] font-medium text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {starting ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
              批量 AI 分析（{selected.size}）
            </button>
          </div>
        </div>
      ) : null}

      {activeRun ? (
        <div className="border-b border-slate-100 bg-white px-5 py-3">
          <div className="flex items-center justify-between text-[12px]">
            <div className="flex items-center gap-2 text-slate-600">
              {ACTIVE.has(activeRun.status) ? (
                <Loader2 size={14} className="animate-spin text-blue-600" />
              ) : activeRun.status === "completed" ? (
                <CheckCircle2 size={14} className="text-emerald-600" />
              ) : (
                <XCircle size={14} className="text-red-600" />
              )}
              <span>
                分析任务 #{activeRun.id} · {runStatusLabel(activeRun.status)} · 共{" "}
                <span className="tabular-nums">{activeRun.total_count}</span> 条，完成{" "}
                <span className="tabular-nums text-emerald-700">{activeRun.completed_count}</span>
                ，失败{" "}
                <span className="tabular-nums text-red-600">{activeRun.failed_count}</span>
              </span>
            </div>
            <div className="flex items-center gap-3">
              <span className="tabular-nums text-slate-400">{percent(done, activeRun.total_count)}%</span>
              {activeRun.status !== "running" && activeRun.status !== "queued" && failedItems.length > 0 ? (
                <button
                  type="button"
                  onClick={() => void retryFailed(activeRun.id)}
                  disabled={starting}
                  className="inline-flex items-center gap-1 text-[12px] font-medium text-blue-700 hover:text-blue-800 disabled:opacity-60"
                >
                  <RefreshCw size={12} /> 重试失败项
                </button>
              ) : null}
            </div>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100">
            <div
              className={`h-full rounded-full transition-all ${activeRun.failed_count ? "bg-blue-500" : "bg-emerald-500"}`}
              style={{ width: `${percent(done, activeRun.total_count)}%` }}
            />
          </div>
          {failedItems.length > 0 ? (
            <ul className="mt-2 space-y-1">
              {failedItems.map((item) => (
                <li key={item.id} className="flex items-center gap-2 text-[11.5px] text-slate-500">
                  <span className="tabular-nums">#{item.issue_number}</span>
                  <span className="truncate">{item.title}</span>
                  <span className="text-red-500">{item.error_message ?? "分析失败"}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      <div className="overflow-x-auto">
      <table className="w-full min-w-[1040px] table-fixed text-left text-[12.5px]">
        <thead>
          <tr className="border-b border-slate-100 text-[11.5px] text-slate-400">
            <th className="w-[38px] px-5 py-2.5">
              <input
                type="checkbox"
                aria-label="全选当前页"
                checked={allSelected}
                onChange={toggleAll}
                className="h-3.5 w-3.5 rounded border-slate-300"
              />
            </th>
            <th className="w-[82px] py-2.5 font-medium">Issue</th>
            <th className="px-3 py-2.5 font-medium">标题 / 正文摘要</th>
            <th className="w-[74px] px-3 py-2.5 font-medium">状态</th>
            <th className="w-[136px] px-3 py-2.5 font-medium">AI 分析</th>
            <th className="w-[150px] px-3 py-2.5 font-medium">标签</th>
            <th className="w-[96px] px-3 py-2.5 font-medium">作者</th>
            <th className="w-[60px] px-3 py-2.5 text-right font-medium">评论</th>
            <th className="w-[132px] px-3 py-2.5 font-medium">创建时间</th>
            <th className="w-[88px] px-5 py-2.5 text-right font-medium">操作</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((item) => {
            const active = item.analysis_active ?? false;
            const analysis = item.analysis;
            return (
              <tr key={item.id} className="align-top hover:bg-slate-50/70">
                <td className="px-5 py-3.5">
                  <input
                    type="checkbox"
                    aria-label={`选择 ${item.title}`}
                    checked={selected.has(item.id)}
                    onChange={() => toggle(item.id)}
                    className="h-3.5 w-3.5 rounded border-slate-300"
                  />
                </td>
                <td className="py-3.5 tabular-nums text-slate-400">#{item.issue_number}</td>
                <td className="px-3 py-3.5">
                  <Link
                    href={`/feedback/${item.id}`}
                    className="line-clamp-1 font-medium text-slate-800 hover:text-blue-700"
                  >
                    {item.title}
                  </Link>
                  <p className="mt-1 line-clamp-1 text-[11.5px] leading-5 text-slate-400">
                    {item.body_excerpt || "（无正文）"}
                  </p>
                </td>
                <td className="px-3 py-3.5">
                  <span
                    className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${stateBadgeClass(item.state)}`}
                  >
                    {stateLabel(item.state)}
                  </span>
                </td>
                <td className="px-3 py-3.5">
                  {active ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700 ring-1 ring-inset ring-blue-200">
                      <Loader2 size={10} className="animate-spin" /> 分析中
                    </span>
                  ) : analysis ? (
                    <div className="space-y-1">
                      <Link
                        href={`/analyses/${analysis.id}`}
                        className={`inline-flex whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${analysisStatusClass(analysis.analysis_status)}`}
                      >
                        {analysisStatusLabel(analysis.analysis_status)}
                        {analysis.feedback_type ? ` · ${analysis.feedback_type}` : ""}
                      </Link>
                      <div>
                        <span
                          className={`inline-flex whitespace-nowrap rounded-full px-1.5 py-0.5 text-[10.5px] ring-1 ring-inset ${reviewStatusClass(analysis.review_status)}`}
                        >
                          {reviewStatusLabel(analysis.review_status)}
                        </span>
                      </div>
                    </div>
                  ) : (
                    <span className="text-[11px] text-slate-300">未分析</span>
                  )}
                </td>
                <td className="px-3 py-3.5">
                  <div className="flex flex-wrap gap-1">
                    {item.labels.length === 0 ? (
                      <span className="text-[11.5px] text-slate-300">—</span>
                    ) : (
                      <>
                        {item.labels.slice(0, 2).map((tag) => (
                          <Tag key={tag}>{tag}</Tag>
                        ))}
                        {item.labels.length > 2 ? (
                          <span className="text-[11px] text-slate-400">+{item.labels.length - 2}</span>
                        ) : null}
                      </>
                    )}
                  </div>
                </td>
                <td className="truncate px-3 py-3.5 text-slate-600">{item.author ?? "—"}</td>
                <td className="px-3 py-3.5 text-right tabular-nums text-slate-600">
                  {item.comment_count}
                </td>
                <td className="px-3 py-3.5 text-[11.5px] text-slate-500">
                  {formatDateTime(item.issue_created_at)}
                </td>
                <td className="px-5 py-3.5 text-right">
                  <button
                    type="button"
                    disabled={starting || active}
                    onClick={() => void start(() => clientApi.analyze(item.id))}
                    className="whitespace-nowrap rounded-md border border-slate-200 px-2 py-1 text-[11.5px] font-medium text-slate-600 hover:border-slate-300 hover:text-slate-900 disabled:opacity-40"
                  >
                    {active ? "分析中" : "AI 分析"}
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      </div>
    </>
  );
}
