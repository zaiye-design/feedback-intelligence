"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckCheck, Loader2, X } from "lucide-react";

import { clientApi, ClientApiError } from "@/lib/client-api";
import {
  clusterStatusClass,
  clusterStatusLabel,
  similarityText,
} from "@/lib/cluster-format";
import type { ClusterListItem } from "@/lib/types";

export function ClusterCandidateList({ items }: { items: ClusterListItem[] }) {
  const router = useRouter();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState<"confirm" | "reject" | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const allSelected = items.length > 0 && items.every((item) => selected.has(item.id));

  function toggle(id: number) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll() {
    setSelected(allSelected ? new Set() : new Set(items.map((item) => item.id)));
  }

  async function batch(action: "confirm" | "reject") {
    if (selected.size === 0) return;
    setBusy(action);
    setMessage(null);
    let ok = 0;
    const failures: string[] = [];
    for (const id of selected) {
      try {
        await clientApi.reviewCluster(id, {
          action,
          reason: action === "reject" ? "批量拒绝：候选组不构成同一问题" : "批量确认：人工核对成员一致",
        });
        ok += 1;
      } catch (error) {
        failures.push(
          error instanceof ClientApiError ? `#${id} ${error.message}` : `#${id} 操作失败`,
        );
      }
    }
    setBusy(null);
    setSelected(new Set());
    setMessage(
      failures.length === 0
        ? `已${action === "confirm" ? "确认" : "拒绝"} ${ok} 个聚类`
        : `成功 ${ok} 个，失败 ${failures.length} 个：${failures.slice(0, 2).join("；")}`,
    );
    router.refresh();
  }

  if (items.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white px-6 py-14 text-center shadow-card">
        <h3 className="text-[14px] font-medium text-slate-900">没有匹配的聚类候选</h3>
        <p className="mt-1 text-[12.5px] text-slate-500">
          调整筛选条件，或先运行一次聚类任务。
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
      {selected.size > 0 ? (
        <div className="flex items-center justify-between gap-3 border-b border-sky-100 bg-sky-50 px-4 py-2.5">
          <span className="text-[12.5px] text-sky-800">已选择 {selected.size} 个候选组</span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => batch("confirm")}
              disabled={busy !== null}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-[12px] font-medium text-white disabled:opacity-60"
            >
              {busy === "confirm" ? <Loader2 size={13} className="animate-spin" /> : <CheckCheck size={13} />}
              批量确认
            </button>
            <button
              type="button"
              onClick={() => batch("reject")}
              disabled={busy !== null}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-[12px] text-slate-700 disabled:opacity-60"
            >
              {busy === "reject" ? <Loader2 size={13} className="animate-spin" /> : <X size={13} />}
              批量拒绝
            </button>
            <button
              type="button"
              onClick={() => setSelected(new Set())}
              className="text-[12px] text-slate-500 hover:text-slate-800"
            >
              取消选择
            </button>
          </div>
        </div>
      ) : null}

      {message ? (
        <p className="border-b border-slate-100 bg-slate-50 px-4 py-2 text-[11.5px] text-slate-600">
          {message}
        </p>
      ) : null}

      <table className="w-full text-left">
        <thead className="border-b border-slate-100 bg-slate-50/60 text-[11.5px] text-slate-500">
          <tr>
            <th className="w-10 px-4 py-2.5">
              <input
                type="checkbox"
                checked={allSelected}
                onChange={toggleAll}
                aria-label="全选当前页"
                className="h-3.5 w-3.5 rounded border-slate-300"
              />
            </th>
            <th className="px-2 py-2.5 font-medium">聚类 / 核心问题</th>
            <th className="px-2 py-2.5 font-medium">状态</th>
            <th className="px-2 py-2.5 font-medium">类型</th>
            <th className="px-2 py-2.5 font-medium">成员 / Issue</th>
            <th className="px-2 py-2.5 font-medium">平均相似度</th>
            <th className="px-2 py-2.5 font-medium">关联 Issue</th>
            <th className="px-2 py-2.5 font-medium">操作</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((item) => (
            <tr key={item.id} className="align-top hover:bg-slate-50/60">
              <td className="px-4 py-3">
                <input
                  type="checkbox"
                  checked={selected.has(item.id)}
                  onChange={() => toggle(item.id)}
                  aria-label={`选择 ${item.name}`}
                  className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300"
                />
              </td>
              <td className="max-w-[320px] px-2 py-3">
                <Link
                  href={`/clusters/${item.id}`}
                  className="text-[13px] font-medium text-slate-900 hover:underline"
                >
                  {item.name}
                </Link>
                <p className="mt-0.5 line-clamp-2 text-[11.5px] leading-5 text-slate-500">
                  {item.summary ?? "暂无摘要"}
                </p>
                {item.doubts.length > 0 ? (
                  <p className="mt-1 text-[11px] text-amber-600">疑点 {item.doubts.length} 条待核</p>
                ) : null}
              </td>
              <td className="px-2 py-3">
                <span
                  className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] ring-1 ring-inset ${clusterStatusClass(item.status)}`}
                >
                  {clusterStatusLabel(item.status)}
                </span>
              </td>
              <td className="px-2 py-3 text-[12px] text-slate-600">{item.feedback_type ?? "—"}</td>
              <td className="px-2 py-3 text-[12px] text-slate-600">
                {item.member_count} 个单元 / {item.feedback_count} 条
              </td>
              <td className="px-2 py-3 text-[12px] text-slate-600">
                {similarityText(item.avg_similarity)}
                <div className="text-[10.5px] text-slate-400">算法分数</div>
              </td>
              <td className="px-2 py-3">
                <div className="flex flex-wrap gap-1">
                  {item.sample_issues.slice(0, 3).map((issue) => (
                    <Link
                      key={issue.feedback_id}
                      href={`/feedback/${issue.feedback_id}`}
                      className="rounded bg-slate-100 px-1.5 py-0.5 text-[10.5px] text-slate-600 hover:bg-slate-200"
                      title={issue.title}
                    >
                      #{issue.issue_number}
                    </Link>
                  ))}
                  {item.sample_issues.length > 3 ? (
                    <span className="text-[10.5px] text-slate-400">
                      +{item.sample_issues.length - 3}
                    </span>
                  ) : null}
                </div>
              </td>
              <td className="px-2 py-3">
                <Link
                  href={`/clusters/${item.id}`}
                  className="text-[12px] text-slate-600 hover:text-slate-900 hover:underline"
                >
                  查看详情
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
