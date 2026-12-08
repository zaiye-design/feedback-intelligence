"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Play, RotateCcw, Sparkles } from "lucide-react";

import type { AutoEvalRun, AutoEvalStats } from "@/lib/types";
import { clientApi, ClientApiError } from "@/lib/client-api";
import { dimensionLabel, verdictLabel } from "@/lib/evaluation-format";

const RUN_STATUS: Record<string, { label: string; tone: string }> = {
  queued: { label: "排队中", tone: "bg-slate-100 text-slate-600" },
  running: { label: "执行中", tone: "bg-blue-50 text-blue-700" },
  completed: { label: "已完成", tone: "bg-emerald-50 text-emerald-700" },
  partial: { label: "部分完成", tone: "bg-amber-50 text-amber-700" },
  failed: { label: "失败", tone: "bg-rose-50 text-rose-700" },
};

const DIMENSIONS = [
  "classification",
  "nature",
  "subtype",
  "segmentation",
  "evidence",
  "root_cause",
  "completeness",
  "overall",
];

function fmtTime(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("zh-CN", { hour12: false }).replace(/\//g, "/");
}

export function AutoEvalOverview({ initialStats }: { initialStats: AutoEvalStats }) {
  const router = useRouter();
  const stats = initialStats;
  const [run, setRun] = useState<AutoEvalRun | null>(
    stats.runs.find((item) => item.status === "queued" || item.status === "running") ?? null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const polling = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopPolling = () => {
    if (polling.current) {
      clearInterval(polling.current);
      polling.current = null;
    }
  };

  const startPolling = (runId: number) => {
    stopPolling();
    polling.current = setInterval(async () => {
      try {
        const latest = await clientApi.autoRun(runId);
        setRun(latest);
        if (!["queued", "running"].includes(latest.status)) {
          stopPolling();
          setBusy(false);
          router.refresh();
        }
      } catch {
        stopPolling();
        setBusy(false);
      }
    }, 1500);
  };

  useEffect(() => {
    if (run && ["queued", "running"].includes(run.status)) {
      setBusy(true);
      startPolling(run.id);
    }
    return stopPolling;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const trigger = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await clientApi.createAutoRun();
      setRun(created);
      startPolling(created.id);
    } catch (err) {
      setBusy(false);
      setError(err instanceof ClientApiError ? err.message : "自动评测启动失败");
    }
  };

  const retry = async (runId: number) => {
    setBusy(true);
    setError(null);
    try {
      const created = await clientApi.retryAutoRun(runId);
      setRun(created);
      startPolling(created.id);
    } catch (err) {
      setBusy(false);
      setError(err instanceof ClientApiError ? err.message : "重试失败");
    }
  };

  const total = stats.totals;
  const cards = [
    { label: "可评测分析", value: total.analyses_total, hint: "成功完成 AI 分析" },
    { label: "已完成评测", value: total.success, hint: `${total.analyses_covered} 条分析已覆盖` },
    { label: "评测失败", value: total.failed, hint: "可重试" },
    { label: "建议人工复核", value: total.needs_human_review, hint: "规则或评审模型标记" },
    { label: "Badcase", value: total.badcase, hint: "评审模型识别的明显缺陷" },
    {
      label: "Token 消耗",
      value: total.total_tokens.toLocaleString("en-US"),
      hint: `平均耗时 ${(total.avg_latency_ms / 1000).toFixed(1)}s`,
    },
  ];

  return (
    <section className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles size={15} className="text-slate-400" />
              <h2 className="text-[14px] font-semibold text-slate-900">自动评测</h2>
              <span className="rounded-md bg-blue-50 px-1.5 py-0.5 text-[11px] text-blue-700">
                LLM-as-a-Judge + 规则
              </span>
            </div>
            <p className="mt-1 text-[12px] text-slate-500">
              由独立评审模型逐维检查已有 AI 分析，并叠加确定性规则；结果与人工评测分开存储、分开统计。
            </p>
          </div>
          <button
            type="button"
            onClick={trigger}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-[12.5px] font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {busy ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
            {busy ? "评测执行中" : "开始自动评测"}
          </button>
        </div>

        {error && (
          <p className="mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-[12px] text-rose-700">
            {error}
          </p>
        )}
        {run && (
          <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[12px] text-slate-600">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                批次 #{run.id} · {RUN_STATUS[run.status]?.label ?? run.status} · 完成{" "}
                {run.completed_count}/{run.total_count} · 失败 {run.failed_count} · 跳过{" "}
                {run.skipped_count}
              </span>
              <span>{Math.round(run.progress * 100)}%</span>
            </div>
            <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-slate-800 transition-all"
                style={{ width: `${Math.round(run.progress * 100)}%` }}
              />
            </div>
            {run.error_message && <p className="mt-1 text-[11px] text-rose-600">{run.error_message}</p>}
          </div>
        )}
        <p className="mt-3 text-[10.5px] leading-relaxed text-slate-400">{stats.judge.note}</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {cards.map((card) => (
          <div key={card.label} className="rounded-xl border border-slate-200 bg-white px-4 py-3.5 shadow-card">
            <p className="text-[12px] text-slate-500">{card.label}</p>
            <p className="mt-1 text-[22px] font-semibold leading-none text-slate-900">{card.value}</p>
            <p className="mt-1.5 text-[11px] text-slate-400">{card.hint}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
          <h3 className="text-[13px] font-semibold text-slate-900">各维度评价分布</h3>
          <p className="mt-0.5 text-[11px] text-slate-400">仅统计每条分析的最新一次成功自动评测。</p>
          <div className="mt-3 space-y-2.5">
            {DIMENSIONS.map((key) => {
              const bucket = stats.dimensions[key] ?? {};
              const entries = Object.entries(bucket).sort((a, b) => b[1] - a[1]);
              const sum = entries.reduce((acc, [, value]) => acc + value, 0);
              return (
                <div key={key}>
                  <div className="flex items-center justify-between text-[12px]">
                    <span className="text-slate-600">{dimensionLabel(key)}</span>
                    <span className="text-slate-400">{sum} 条</span>
                  </div>
                  {sum === 0 ? (
                    <p className="mt-0.5 text-[11px] text-slate-300">暂无数据</p>
                  ) : (
                    <div className="mt-1 space-y-1">
                      {entries.map(([verdict, count]) => (
                        <div key={verdict} className="flex items-center gap-2">
                          <span className="w-20 text-[11px] text-slate-500">{verdictLabel(verdict)}</span>
                          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                            <div
                              className="h-full rounded-full bg-slate-700"
                              style={{ width: `${Math.round((count / sum) * 100)}%` }}
                            />
                          </div>
                          <span className="w-6 text-right text-[11px] text-slate-500">{count}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
          <h3 className="text-[13px] font-semibold text-slate-900">Prompt 版本对比</h3>
          <p className="mt-0.5 text-[11px] text-slate-400">按被评测分析的 Prompt 版本统计自动结论。</p>
          {stats.prompt_versions.length === 0 ? (
            <p className="mt-6 text-center text-[12px] text-slate-400">暂无数据</p>
          ) : (
            <table className="mt-3 w-full text-[12px]">
              <thead>
                <tr className="border-b border-slate-100 text-left text-[11px] text-slate-400">
                  <th className="pb-2 font-normal">版本</th>
                  <th className="pb-2 text-right font-normal">样本</th>
                  <th className="pb-2 text-right font-normal">通过</th>
                  <th className="pb-2 text-right font-normal">有瑕疵</th>
                  <th className="pb-2 text-right font-normal">不通过</th>
                  <th className="pb-2 text-right font-normal">需复核</th>
                </tr>
              </thead>
              <tbody>
                {stats.prompt_versions.map((row) => (
                  <tr key={row.prompt_version} className="border-b border-slate-50 last:border-0">
                    <td className="py-2 text-slate-700">{row.prompt_version}</td>
                    <td className="py-2 text-right text-slate-600">{row.total}</td>
                    <td className="py-2 text-right text-emerald-600">{row.pass}</td>
                    <td className="py-2 text-right text-amber-600">{row.issues}</td>
                    <td className="py-2 text-right text-rose-600">{row.fail}</td>
                    <td className="py-2 text-right text-slate-500">{row.review}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="mt-3 text-[10.5px] leading-relaxed text-slate-400">
            通过率是评审模型与规则的综合结论，不是模型准确率，也不代表人工 Ground Truth。
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
        <h3 className="text-[13px] font-semibold text-slate-900">自动评测历史</h3>
        <p className="mt-0.5 text-[11px] text-slate-400">每次触发都会生成新批次，旧批次保留用于追溯。</p>
        {stats.runs.length === 0 ? (
          <p className="mt-6 text-center text-[12px] text-slate-400">还没有自动评测批次</p>
        ) : (
          <table className="mt-3 w-full text-[12px]">
            <thead>
              <tr className="border-b border-slate-100 text-left text-[11px] text-slate-400">
                <th className="pb-2 font-normal">批次</th>
                <th className="pb-2 font-normal">状态</th>
                <th className="pb-2 text-right font-normal">完成/总数</th>
                <th className="pb-2 text-right font-normal">失败</th>
                <th className="pb-2 text-right font-normal">Token</th>
                <th className="pb-2 text-right font-normal">耗时</th>
                <th className="pb-2 font-normal">创建时间</th>
                <th className="pb-2 text-right font-normal">操作</th>
              </tr>
            </thead>
            <tbody>
              {stats.runs.map((item) => (
                <tr key={item.id} className="border-b border-slate-50 last:border-0">
                  <td className="py-2 text-slate-700">#{item.id}</td>
                  <td className="py-2">
                    <span className={`rounded-md px-1.5 py-0.5 text-[11px] ${RUN_STATUS[item.status]?.tone}`}>
                      {RUN_STATUS[item.status]?.label ?? item.status}
                    </span>
                  </td>
                  <td className="py-2 text-right text-slate-600">
                    {item.completed_count}/{item.total_count}
                  </td>
                  <td className="py-2 text-right text-slate-600">{item.failed_count}</td>
                  <td className="py-2 text-right text-slate-600">{item.total_tokens.toLocaleString("en-US")}</td>
                  <td className="py-2 text-right text-slate-600">
                    {item.duration_ms ? `${(item.duration_ms / 1000).toFixed(1)}s` : "—"}
                  </td>
                  <td className="py-2 text-slate-500">{fmtTime(item.created_at)}</td>
                  <td className="py-2 text-right">
                    {item.failed_count > 0 && ["failed", "partial"].includes(item.status) ? (
                      <button
                        type="button"
                        onClick={() => retry(item.id)}
                        disabled={busy}
                        className="inline-flex items-center gap-1 text-[11.5px] text-slate-600 hover:text-slate-900 disabled:opacity-50"
                      >
                        <RotateCcw size={12} />
                        重试失败
                      </button>
                    ) : (
                      <span className="text-[11px] text-slate-300">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
