"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Play, RefreshCw } from "lucide-react";

import { clientApi, ClientApiError } from "@/lib/client-api";
import { clusterRunStatusLabel } from "@/lib/cluster-format";
import type { ClusterRun, ClusterRunDetail } from "@/lib/types";

export function ClusterRunPanel({ lastRun }: { lastRun: ClusterRun | null }) {
  const router = useRouter();
  const [threshold, setThreshold] = useState("0.30");
  const [minSize, setMinSize] = useState("2");
  const [running, setRunning] = useState(false);
  const [activeRun, setActiveRun] = useState<ClusterRunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  async function start() {
    setError(null);
    setRunning(true);
    try {
      const parsed = Number(threshold);
      if (Number.isNaN(parsed) || parsed < 0.3 || parsed > 0.95) {
        throw new Error("相似度阈值需要在 0.20 到 0.95 之间");
      }
      const response = await clientApi.createClusterRun({
        threshold: parsed,
        min_cluster_size: Number(minSize),
        idempotency_key: `ui-${Date.now()}`,
      });
      setActiveRun(response.run);
      poll(response.run.id);
    } catch (err) {
      setRunning(false);
      setError(err instanceof ClientApiError ? err.message : err instanceof Error ? err.message : "启动失败");
    }
  }

  function poll(runId: number) {
    timer.current = setTimeout(async () => {
      try {
        const run = await clientApi.clusterRun(runId);
        setActiveRun(run);
        if (run.status === "queued" || run.status === "running") {
          poll(runId);
        } else {
          setRunning(false);
          router.refresh();
        }
      } catch (err) {
        setRunning(false);
        setError(err instanceof ClientApiError ? err.message : "任务状态查询失败");
      }
    }, 1200);
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-card">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-[14px] font-semibold text-slate-900">运行聚类</h2>
          <p className="mt-0.5 text-[12px] text-slate-500">
            基于 Stage 2 问题单元，执行重复检测与 TF-IDF 相似问题候选生成。候选需人工确认。
          </p>
        </div>
        <div className="flex items-end gap-3">
          <label className="text-[11.5px] text-slate-500">
            相似度阈值
            <input
              type="number"
              min={0.2}
              max={0.95}
              step={0.01}
              value={threshold}
              onChange={(event) => setThreshold(event.target.value)}
              className="mt-1 block w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 text-[12.5px] text-slate-800 focus:border-slate-500 focus:outline-none"
            />
          </label>
          <label className="text-[11.5px] text-slate-500">
            最小成员数
            <select
              value={minSize}
              onChange={(event) => setMinSize(event.target.value)}
              className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-[12.5px] text-slate-800 focus:border-slate-500 focus:outline-none"
            >
              {[2, 3, 4, 5].map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={start}
            disabled={running}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800 disabled:opacity-60"
          >
            {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
            {running ? "聚类中…" : "运行聚类"}
          </button>
        </div>
      </div>

      {error ? (
        <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-[12px] text-red-700">{error}</p>
      ) : null}

      {activeRun ? (
        <div className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-[12px] text-slate-600">
          任务 #{activeRun.id} · {clusterRunStatusLabel(activeRun.status)} · 处理{" "}
          {activeRun.processed_items}/{activeRun.total_items} 个问题单元 · 生成{" "}
          {activeRun.candidate_count} 个候选组
          {activeRun.status === "completed" ? (
            <button
              type="button"
              onClick={() => router.refresh()}
              className="ml-3 inline-flex items-center gap-1 text-[11.5px] text-slate-500 hover:text-slate-800"
            >
              <RefreshCw size={12} /> 刷新
            </button>
          ) : null}
        </div>
      ) : lastRun ? (
        <p className="mt-3 text-[11.5px] text-slate-400">
          最近任务 #{lastRun.id} · {clusterRunStatusLabel(lastRun.status)} · 生成 {lastRun.candidate_count} 个候选组
          {lastRun.status === "failed" ? "，失败原因请查看任务记录" : ""}
        </p>
      ) : (
        <p className="mt-3 text-[11.5px] text-slate-400">
          还没有聚类任务。至少需要两条已完成 AI 分析的反馈。
        </p>
      )}
    </div>
  );
}
