"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRightLeft, Check, Loader2, Pencil, Scissors, Trash2, X } from "lucide-react";

import { clientApi, ClientApiError } from "@/lib/client-api";
import {
  clusterStatusClass,
  clusterStatusLabel,
  generationMethodLabel,
  membershipStatusLabel,
  relationshipClass,
  relationshipLabel,
  similarityText,
} from "@/lib/cluster-format";
import type { ClusterDetail, ClusterListItem } from "@/lib/types";

export function ClusterDetailActions({
  cluster,
  otherClusters,
}: {
  cluster: ClusterDetail;
  otherClusters: ClusterListItem[];
}) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(cluster.name);
  const [summary, setSummary] = useState(cluster.summary ?? "");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [splitName, setSplitName] = useState("");
  const [mergeTarget, setMergeTarget] = useState("");

  const locked = cluster.status === "archived";

  function toggleMember(id: number) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function run(key: string, action: () => Promise<unknown>, success: string) {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(success);
      setSelected(new Set());
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : "操作失败，请稍后重试");
    } finally {
      setBusy(null);
    }
  }

  const canConfirm = cluster.status === "proposed" || cluster.status === "rejected";
  const canReject = cluster.status === "proposed" || cluster.status === "confirmed";

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] ring-1 ring-inset ${clusterStatusClass(cluster.status)}`}
            >
              {clusterStatusLabel(cluster.status)}
            </span>
            <span className="text-[11.5px] text-slate-400">
              {generationMethodLabel(cluster.generation_method)} · {cluster.algorithm_version} · 平均相似度{" "}
              {similarityText(cluster.avg_similarity)}（算法分数）
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setEditing((value) => !value)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-[12px] text-slate-700 hover:bg-slate-50"
            >
              <Pencil size={13} /> 编辑名称/摘要
            </button>
            {canConfirm ? (
              <button
                type="button"
                onClick={() => run("confirm", () => clientApi.reviewCluster(cluster.id, { action: "confirm", reason: "人工确认聚类成立" }), "已确认该聚类")}
                disabled={busy !== null}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-[12px] font-medium text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                {busy === "confirm" ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />}
                确认聚类
              </button>
            ) : null}
            {canReject ? (
              <button
                type="button"
                onClick={() => {
                  const reason = window.prompt("请输入拒绝原因（可留空）", "成员不构成同一问题");
                  if (reason === null) return;
                  run("reject", () => clientApi.reviewCluster(cluster.id, { action: "reject", reason }), "已拒绝该聚类");
                }}
                disabled={busy !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 px-3 py-1.5 text-[12px] text-red-700 hover:bg-red-50 disabled:opacity-60"
              >
                {busy === "reject" ? <Loader2 size={13} className="animate-spin" /> : <X size={13} />}
                拒绝聚类
              </button>
            ) : null}
          </div>
        </div>

        {editing ? (
          <div className="mt-4 space-y-3 rounded-lg bg-slate-50 p-3">
            <label className="block text-[11.5px] text-slate-500">
              聚类名称
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={255}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-[12.5px] focus:border-slate-500 focus:outline-none"
              />
            </label>
            <label className="block text-[11.5px] text-slate-500">
              核心问题摘要
              <textarea
                value={summary}
                onChange={(event) => setSummary(event.target.value)}
                rows={3}
                maxLength={5000}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-[12.5px] focus:border-slate-500 focus:outline-none"
              />
            </label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => run("rename", () => clientApi.updateCluster(cluster.id, { name: name.trim(), summary: summary.trim() || null }), "已保存名称与摘要")}
                disabled={busy !== null || !name.trim()}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-[12px] font-medium text-white disabled:opacity-60"
              >
                保存修改
              </button>
              <button
                type="button"
                onClick={() => setEditing(false)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-[12px] text-slate-600"
              >
                取消
              </button>
            </div>
          </div>
        ) : null}

        {error ? <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-[12px] text-red-700">{error}</p> : null}
        {notice ? <p className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-[12px] text-emerald-700">{notice}</p> : null}

        {!locked ? (
          <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-slate-100 pt-4">
            <div className="flex items-end gap-2">
              <label className="text-[11.5px] text-slate-500">
                拆分名称
                <input
                  value={splitName}
                  onChange={(event) => setSplitName(event.target.value)}
                  placeholder="可选，默认自动生成"
                  className="mt-1 block w-52 rounded-lg border border-slate-300 px-2.5 py-1.5 text-[12px]"
                />
              </label>
              <button
                type="button"
                disabled={selected.size === 0 || selected.size >= cluster.members.length || busy !== null}
                onClick={() =>
                  run(
                    "split",
                    () =>
                      clientApi.splitCluster(cluster.id, {
                        membership_ids: Array.from(selected),
                        name: splitName.trim() || undefined,
                        reason: "人工拆分：选中成员组成新的候选组",
                      }),
                    "已拆分为新的候选聚类",
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-[12px] text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <Scissors size={13} /> 拆分选中成员（{selected.size}）
              </button>
            </div>
            <div className="flex items-end gap-2">
              <label className="text-[11.5px] text-slate-500">
                合并到
                <select
                  value={mergeTarget}
                  onChange={(event) => setMergeTarget(event.target.value)}
                  className="mt-1 block w-56 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[12px]"
                >
                  <option value="">选择目标聚类</option>
                  {otherClusters.map((item) => (
                    <option key={item.id} value={item.id}>
                      #{item.id} {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                disabled={!mergeTarget || busy !== null}
                onClick={() =>
                  run(
                    "merge",
                    () =>
                      clientApi.mergeClusters({
                        source_ids: [cluster.id],
                        target_id: Number(mergeTarget),
                        reason: "人工合并：本组并入目标聚类",
                      }).then(() => {
                        router.push(`/clusters/${mergeTarget}`);
                      }),
                    "已合并到目标聚类",
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-[12px] text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <ArrowRightLeft size={13} /> 合并
              </button>
            </div>
          </div>
        ) : (
          <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-[11.5px] text-slate-500">
            该聚类已归档，仅可查看历史记录。
          </p>
        )}
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-[14px] font-semibold text-slate-900">
            关联成员（{cluster.members.length} 个问题单元）
          </h2>
          <p className="mt-0.5 text-[12px] text-slate-500">
            每条成员都指向原始 Issue 与问题单元，可单独移动或移除。
          </p>
        </div>
        <table className="w-full text-left">
          <thead className="border-b border-slate-100 bg-slate-50/60 text-[11.5px] text-slate-500">
            <tr>
              <th className="w-10 px-4 py-2.5"></th>
              <th className="px-2 py-2.5 font-medium">Issue / 问题单元</th>
              <th className="px-2 py-2.5 font-medium">相似度 / 关系</th>
              <th className="px-2 py-2.5 font-medium">原文证据</th>
              <th className="px-2 py-2.5 font-medium">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {cluster.members.map((member) => (
              <tr key={member.id} className="align-top">
                <td className="px-4 py-3">
                  <input
                    type="checkbox"
                    checked={selected.has(member.id)}
                    onChange={() => toggleMember(member.id)}
                    aria-label={`选择成员 #${member.issue_number}`}
                    className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300"
                  />
                </td>
                <td className="max-w-[340px] px-2 py-3">
                  <div className="flex items-center gap-2">
                    <Link
                      href={`/feedback/${member.feedback_id}`}
                      className="text-[12.5px] font-medium text-slate-900 hover:underline"
                    >
                      #{member.issue_number} {member.title}
                    </Link>
                    {member.analysis_id ? (
                      <Link
                        href={`/analyses/${member.analysis_id}`}
                        className="text-[10.5px] text-slate-400 hover:text-slate-700"
                      >
                        AI 分析
                      </Link>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    单元 {member.problem_unit_index + 1} ·{" "}
                    {typeof member.unit?.name === "string" ? member.unit.name : "未命名单元"} ·{" "}
                    {member.feedback_type ?? "未分类"} · {membershipStatusLabel(member.membership_status)}
                  </p>
                  <p className="mt-1 line-clamp-2 text-[11px] leading-5 text-slate-400">
                    {member.body_excerpt}
                  </p>
                </td>
                <td className="px-2 py-3 text-[12px] text-slate-600">
                  {similarityText(member.similarity_score)}
                  <div className="mt-1">
                    <span
                      className={`inline-flex rounded-full px-1.5 py-0.5 text-[10.5px] ring-1 ring-inset ${relationshipClass(member.relationship_type)}`}
                    >
                      {relationshipLabel(member.relationship_type)}
                    </span>
                  </div>
                </td>
                <td className="max-w-[300px] px-2 py-3 text-[11px] leading-5 text-slate-500">
                  {typeof member.evidence?.quote === "string" ? `“${member.evidence.quote}”` : "—"}
                </td>
                <td className="px-2 py-3">
                  {!locked ? (
                    <div className="flex flex-col gap-1.5">
                      <select
                        aria-label={`移动成员 #${member.issue_number}`}
                        defaultValue=""
                        onChange={(event) => {
                          const target = Number(event.target.value);
                          if (!target) return;
                          run(
                            `move-${member.id}`,
                            () => clientApi.moveMember(cluster.id, member.id, target),
                            "成员已移动",
                          );
                          event.target.value = "";
                        }}
                        className="w-40 rounded border border-slate-300 px-1.5 py-1 text-[11px] text-slate-600"
                      >
                        <option value="">移动到…</option>
                        {otherClusters.map((item) => (
                          <option key={item.id} value={item.id}>
                            #{item.id} {item.name.slice(0, 14)}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() =>
                          run(
                            `remove-${member.id}`,
                            () => clientApi.removeMember(cluster.id, member.id),
                            "成员已移除",
                          )
                        }
                        className="inline-flex items-center gap-1 text-[11px] text-red-600 hover:underline"
                      >
                        <Trash2 size={11} /> 移除
                      </button>
                    </div>
                  ) : (
                    <span className="text-[11px] text-slate-400">已归档</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
