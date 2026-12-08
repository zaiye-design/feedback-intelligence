"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckCircle2, Loader2, PencilLine, RotateCcw, XCircle } from "lucide-react";

import { clientApi } from "@/lib/client-api";
import { reviewActionLabel } from "@/lib/analysis-format";
import { formatDateTime } from "@/lib/format";
import type { AnalysisDetail, ProblemUnit, EvidenceQuote } from "@/lib/types";

import { Card, CardHeader } from "./ui";

const FEEDBACK_TYPES = [
  "Bug",
  "功能需求",
  "性能问题",
  "交互体验",
  "兼容性问题",
  "Agent / MCP 工具调用",
  "其他",
  "无法判断",
];

type Action = "confirm" | "modify" | "needs_recheck" | "reject";

export function ReviewPanel({ analysis }: { analysis: AnalysisDetail }) {
  const router = useRouter();
  const effective = analysis.effective_result;
  const [feedbackType, setFeedbackType] = useState(
    effective?.feedback_type ?? analysis.feedback_type ?? "无法判断",
  );
  const [coreProblem, setCoreProblem] = useState(
    effective?.core_problem ?? analysis.core_problem ?? "",
  );
  const [unitsText, setUnitsText] = useState(
    JSON.stringify(effective?.problem_units ?? [], null, 2),
  );
  const [quotesText, setQuotesText] = useState(
    JSON.stringify(effective?.evidence_quotes ?? [], null, 2),
  );
  const [note, setNote] = useState("");
  const [pending, setPending] = useState<Action | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const reviewable = analysis.analysis_status === "success";

  function buildReviewedResult() {
    let units: ProblemUnit[];
    let quotes: EvidenceQuote[];
    try {
      units = JSON.parse(unitsText || "[]");
    } catch {
      throw new Error("问题拆分必须是合法 JSON 数组");
    }
    try {
      quotes = JSON.parse(quotesText || "[]");
    } catch {
      throw new Error("原文证据必须是合法 JSON 数组");
    }
    if (!Array.isArray(units) || !Array.isArray(quotes)) {
      throw new Error("问题拆分与原文证据必须是 JSON 数组");
    }
    return {
      ...(effective ?? {}),
      feedback_type: feedbackType,
      core_problem: coreProblem,
      problem_units: units,
      evidence_quotes: quotes,
    };
  }

  async function submit(action: Action) {
    setError(null);
    setDone(null);
    if (action === "reject" && !note.trim()) {
      setError("拒绝分析结果时必须填写原因");
      return;
    }
    setPending(action);
    try {
      const payload =
        action === "modify" ? { action, reviewed_result: buildReviewedResult(), note } : { action, note };
      await clientApi.review(analysis.id, payload);
      setDone(`已提交：${reviewActionLabel(action)}`);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "提交失败");
    } finally {
      setPending(null);
    }
  }

  return (
    <Card>
      <CardHeader
        title="人工审核"
        description="审核 AI 结果：确认、修改、标记复核或拒绝。修改会保存为审核结果，原始 AI 输出保持不变。"
      />

      {!reviewable ? (
        <div className="px-5 py-6 text-[12.5px] text-slate-500">
          本次分析未成功完成，只能查看错误信息，无法审核。
        </div>
      ) : (
        <div className="space-y-4 px-5 py-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-[12px] text-slate-500">反馈分类</span>
              <select
                value={feedbackType}
                onChange={(event) => setFeedbackType(event.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[12.5px] text-slate-700"
              >
                {FEEDBACK_TYPES.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block text-[12px] text-slate-500">审核说明 / 拒绝原因</span>
              <input
                value={note}
                onChange={(event) => setNote(event.target.value)}
                placeholder="拒绝时必填"
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[12.5px] text-slate-700"
              />
            </label>
          </div>

          <label className="block">
            <span className="mb-1 block text-[12px] text-slate-500">核心问题</span>
            <textarea
              value={coreProblem}
              onChange={(event) => setCoreProblem(event.target.value)}
              rows={2}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-[12.5px] leading-6 text-slate-700"
            />
          </label>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-[12px] text-slate-500">
                问题拆分（JSON 数组，可修改）
              </span>
              <textarea
                value={unitsText}
                onChange={(event) => setUnitsText(event.target.value)}
                rows={8}
                spellCheck={false}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[11.5px] leading-5 text-slate-700"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[12px] text-slate-500">
                原文证据（JSON 数组，引用须与原文一致）
              </span>
              <textarea
                value={quotesText}
                onChange={(event) => setQuotesText(event.target.value)}
                rows={8}
                spellCheck={false}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-[11.5px] leading-5 text-slate-700"
              />
            </label>
          </div>

          {error ? (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
              {error}
            </div>
          ) : null}
          {done ? (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-[12px] text-emerald-700">
              {done}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <ActionButton
              onClick={() => void submit("confirm")}
              pending={pending === "confirm"}
              icon={<CheckCircle2 size={13} />}
              className="bg-slate-900 text-white hover:bg-slate-800"
            >
              确认结果
            </ActionButton>
            <ActionButton
              onClick={() => void submit("modify")}
              pending={pending === "modify"}
              icon={<PencilLine size={13} />}
              className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            >
              保存修改
            </ActionButton>
            <ActionButton
              onClick={() => void submit("needs_recheck")}
              pending={pending === "needs_recheck"}
              icon={<RotateCcw size={13} />}
              className="border border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100"
            >
              标记需复核
            </ActionButton>
            <ActionButton
              onClick={() => void submit("reject")}
              pending={pending === "reject"}
              icon={<XCircle size={13} />}
              className="border border-red-200 bg-red-50 text-red-700 hover:bg-red-100"
            >
              拒绝分析
            </ActionButton>
          </div>

          {analysis.review_history.length > 0 ? (
            <div className="border-t border-slate-100 pt-3">
              <p className="mb-2 text-[12px] text-slate-500">审核记录</p>
              <ul className="space-y-1.5">
                {[...analysis.review_history]
                  .slice()
                  .reverse()
                  .map((entry, index) => (
                    <li key={index} className="text-[11.5px] text-slate-500">
                      <span className="text-slate-700">{reviewActionLabel(entry.action)}</span>
                      {" · "}
                      {formatDateTime(entry.at)}
                      {entry.note ? ` · ${entry.note}` : ""}
                    </li>
                  ))}
              </ul>
            </div>
          ) : null}
        </div>
      )}
    </Card>
  );
}

function ActionButton({
  onClick,
  pending,
  icon,
  className,
  children,
}: {
  onClick: () => void;
  pending: boolean;
  icon: React.ReactNode;
  className: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={pending}
      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-[12px] font-medium transition-colors disabled:opacity-60 ${className}`}
    >
      {pending ? <Loader2 size={13} className="animate-spin" /> : icon}
      {children}
    </button>
  );
}
