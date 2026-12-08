"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AlertTriangle, ArrowRight, Loader2, Sparkles } from "lucide-react";

import { ClientApiError, clientApi } from "@/lib/client-api";
import {
  evidenceStatusClass,
  evidenceStatusLabel,
  feedbackTypeClass,
  providerLabel,
  reviewStatusClass,
  reviewStatusLabel,
  runStatusLabel,
} from "@/lib/analysis-format";
import { formatDateTime } from "@/lib/format";
import type { AnalysisDetail, AnalysisRunDetail, LLMConfig } from "@/lib/types";

import { Card, CardHeader } from "./ui";

const ACTIVE = new Set(["queued", "running"]);

export function AnalysisPanel({
  feedbackId,
  latest,
  history,
  config,
}: {
  feedbackId: number;
  latest: AnalysisDetail | null;
  history: AnalysisDetail[];
  config: LLMConfig | null;
}) {
  const router = useRouter();
  const [running, setRunning] = useState<AnalysisRunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  const configured = config?.configured ?? true;
  const isMock = config?.is_mock ?? false;
  const busy = running ? ACTIVE.has(running.status) : false;
  const result = busy ? null : latest;

  async function poll(runId: number) {
    try {
      const detail = await clientApi.run(runId);
      setRunning(detail);
      if (ACTIVE.has(detail.status)) {
        timer.current = setTimeout(() => void poll(runId), 1200);
      } else {
        router.refresh();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "获取分析进度失败");
    }
  }

  async function start() {
    setError(null);
    try {
      const created = await clientApi.analyze(feedbackId);
      setRunning(created);
      void poll(created.id);
    } catch (err) {
      if (err instanceof ClientApiError) {
        setError(err.message);
      } else {
        setError("发起分析失败");
      }
    }
  }

  const failed = running?.status === "failed";

  return (
    <Card>
      <CardHeader
        title="AI 分析"
        description="调用配置的大模型，识别问题类型、拆分问题单元并校验原文证据。"
        action={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void start()}
              disabled={busy || !configured}
              title={!configured ? "尚未配置模型服务" : undefined}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-[12px] font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {busy ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
              {busy ? "分析中" : latest ? "再次分析" : "开始分析"}
            </button>
          </div>
        }
      />

      {!configured ? (
        <div className="mx-5 mt-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-[12px] text-amber-800">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          <div>
            尚未配置模型服务，无法调用真实模型。请在 <code className="font-mono">backend/.env</code>{" "}
            中设置 <code className="font-mono">LLM_BASE_URL</code>、<code className="font-mono">LLM_API_KEY</code>、
            <code className="font-mono">LLM_MODEL</code> 后重启后端。开发环境可使用{" "}
            <code className="font-mono">LLM_PROVIDER=mock</code> 体验完整流程（结果会明确标注 Mock）。
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="mx-5 mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
          {error}
        </div>
      ) : null}

      {busy ? (
        <div className="px-5 py-5">
          <div className="flex items-center gap-2 text-[12.5px] text-slate-600">
            <Loader2 size={14} className="animate-spin text-blue-600" />
            任务 #{running?.id} · {runStatusLabel(running?.status)} · 完成{" "}
            {running?.completed_count ?? 0} / {running?.total_count ?? 1}
          </div>
        </div>
      ) : null}

      {failed && !busy ? (
        <div className="mx-5 mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
          分析失败：{running?.items[0]?.error_message ?? "模型调用异常"}。可点击“再次分析”单独重试。
        </div>
      ) : null}

      {result && !busy ? (
        <div className="px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${feedbackTypeClass(result.effective_result?.feedback_type ?? result.feedback_type)}`}
            >
              {result.effective_result?.feedback_type ?? result.feedback_type ?? "无法判断"}
            </span>
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${reviewStatusClass(result.review_status)}`}
            >
              {reviewStatusLabel(result.review_status)}
            </span>
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${evidenceStatusClass(result.evidence_validation_status)}`}
            >
              {evidenceStatusLabel(result.evidence_validation_status)}
            </span>
            <span className="text-[11px] text-slate-400">
              {providerLabel(result.provider)} · {result.model} · {formatDateTime(result.created_at)}
            </span>
          </div>

          <p className="mt-3 text-[13px] font-medium leading-6 text-slate-800">
            {result.effective_result?.core_problem ?? result.core_problem ?? "（无核心问题）"}
          </p>
          <p className="mt-1 line-clamp-2 text-[12px] leading-5 text-slate-500">
            {result.effective_result?.summary ?? result.summary ?? ""}
          </p>

          <div className="mt-3 flex items-center justify-between">
            <Link
              href={`/analyses/${result.id}`}
              className="inline-flex items-center gap-1 text-[12.5px] font-medium text-blue-700 hover:text-blue-800"
            >
              查看完整分析与审核
              <ArrowRight size={13} />
            </Link>
            {history.length > 1 ? (
              <span className="text-[11.5px] text-slate-400">共 {history.length} 次分析记录</span>
            ) : null}
          </div>
        </div>
      ) : null}

      {!result && !busy && !failed ? (
        <div className="px-5 py-8 text-center text-[12.5px] text-slate-400">
          尚未进行 AI 分析。点击右上角“开始分析”调用模型。
        </div>
      ) : null}

      {history.length > 1 ? (
        <div className="border-t border-slate-100 px-5 py-3">
          <details>
            <summary className="cursor-pointer text-[12px] text-slate-500">历史分析记录</summary>
            <ul className="mt-2 space-y-1.5">
              {history.map((row) => (
                <li key={row.id} className="flex items-center justify-between gap-3 text-[11.5px]">
                  <Link href={`/analyses/${row.id}`} className="text-slate-600 hover:text-blue-700">
                    #{row.id} · {formatDateTime(row.created_at)} · {providerLabel(row.provider)}
                  </Link>
                  <span className="text-slate-400">
                    {row.analysis_status === "success"
                      ? (row.effective_result?.feedback_type ?? row.feedback_type ?? "已分析")
                      : "失败"}
                    {" · "}
                    {reviewStatusLabel(row.review_status)}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        </div>
      ) : null}

      {isMock ? (
        <div className="border-t border-slate-100 px-5 py-2.5 text-[11px] text-amber-700">
          Mock 模式：结果由确定性模拟器生成，仅用于流程验证，不代表真实模型质量。
        </div>
      ) : null}
    </Card>
  );
}
