"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, Save } from "lucide-react";

import { clientApi, ClientApiError } from "@/lib/client-api";
import {
  CLASSIFICATION_LABELS,
  COMPLETENESS_LABELS,
  EVIDENCE_LABELS,
  NATURE_LABELS,
  problemUnitCountLabel,
  OVERALL_LABELS,
  ROOT_CAUSE_LABELS,
  SEGMENTATION_LABELS,
  SUBTYPE_VERDICT_LABELS,
} from "@/lib/evaluation-format";
import type { EvaluationAnalysis, HumanEvaluation } from "@/lib/types";

type Props = {
  caseId: number;
  analyses: EvaluationAnalysis[];
  selectedAnalysis: EvaluationAnalysis;
  existing: HumanEvaluation | null;
  existingEvaluations: HumanEvaluation[];
};

type FormState = {
  reviewer: string;
  classification_verdict: string;
  nature_verdict: string;
  nature_expected: string;
  subtype_verdict: string;
  subtype_expected: string;
  segmentation_verdict: string;
  evidence_verdict: string;
  root_cause_verdict: string;
  completeness_verdict: string;
  overall_verdict: string;
  reviewer_notes: string;
  is_badcase: boolean;
};

function emptyState(): FormState {
  return {
    reviewer: "",
    classification_verdict: "",
    nature_verdict: "",
    nature_expected: "",
    subtype_verdict: "",
    subtype_expected: "",
    segmentation_verdict: "",
    evidence_verdict: "",
    root_cause_verdict: "",
    completeness_verdict: "",
    overall_verdict: "",
    reviewer_notes: "",
    is_badcase: false,
  };
}

function fromEvaluation(evaluation: HumanEvaluation | null): FormState {
  if (!evaluation) return emptyState();
  return {
    reviewer: evaluation.reviewer,
    classification_verdict: evaluation.classification_verdict,
    nature_verdict: evaluation.nature_verdict,
    nature_expected: evaluation.nature_expected ?? "",
    subtype_verdict: evaluation.subtype_verdict,
    subtype_expected: evaluation.subtype_expected ?? "",
    segmentation_verdict: evaluation.segmentation_verdict,
    evidence_verdict: evaluation.evidence_verdict,
    root_cause_verdict: evaluation.root_cause_verdict,
    completeness_verdict: evaluation.completeness_verdict,
    overall_verdict: evaluation.overall_verdict,
    reviewer_notes: evaluation.reviewer_notes ?? "",
    is_badcase: evaluation.is_badcase,
  };
}

function OptionRow({
  label,
  hint,
  options,
  value,
  onChange,
  name,
}: {
  label: string;
  hint?: string;
  options: Record<string, string>;
  value: string;
  onChange: (value: string) => void;
  name: string;
}) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline gap-2">
        <span className="text-[12.5px] text-slate-600">{label}</span>
        {hint && <span className="text-[11px] text-slate-400">{hint}</span>}
      </div>
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={label}>
        {Object.entries(options).map(([key, text]) => {
          const active = value === key;
          return (
            <button
              key={key}
              type="button"
              role="radio"
              aria-checked={active}
              data-option={name}
              onClick={() => onChange(active ? "" : key)}
              className={
                active
                  ? "rounded-md border border-slate-900 bg-slate-900 px-2.5 py-1 text-[12px] text-white"
                  : "rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[12px] text-slate-600 hover:border-slate-300 hover:bg-slate-50"
              }
            >
              {text}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function EvaluationForm({ caseId, analyses, selectedAnalysis, existing, existingEvaluations }: Props) {
  const router = useRouter();
  const [form, setForm] = useState<FormState>(() => fromEvaluation(existing));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  const previous = useMemo(
    () => (existingEvaluations ?? []).find((row) => row.analysis_id === selectedAnalysis.id) ?? null,
    [existingEvaluations, selectedAnalysis.id],
  );
  const evaluation = existing && existing.analysis_id === selectedAnalysis.id ? existing : previous;

  const natureChanged = form.nature_expected && form.nature_expected !== (selectedAnalysis.feedback_nature ?? "");
  const missing = [
    !form.reviewer.trim(),
    !form.classification_verdict,
    !form.nature_verdict,
    !form.subtype_verdict,
    !form.segmentation_verdict,
    !form.evidence_verdict,
    !form.root_cause_verdict,
    !form.completeness_verdict,
    !form.overall_verdict,
  ].filter(Boolean).length;

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    setSaved(null);
    setError(null);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (missing > 0) {
      setError(`还有 ${missing} 项未填写，请完成后再保存。`);
      return;
    }
    if (natureChanged && !form.reviewer_notes.trim()) {
      setError("修改任务性质时必须填写人工备注。");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await clientApi.saveEvaluation(caseId, {
        analysis_id: selectedAnalysis.id,
        reviewer: form.reviewer.trim(),
        classification_verdict: form.classification_verdict,
        nature_verdict: form.nature_verdict,
        nature_expected: form.nature_expected || null,
        subtype_verdict: form.subtype_verdict,
        subtype_expected: form.subtype_expected || null,
        segmentation_verdict: form.segmentation_verdict,
        evidence_verdict: form.evidence_verdict,
        root_cause_verdict: form.root_cause_verdict,
        completeness_verdict: form.completeness_verdict,
        overall_verdict: form.overall_verdict,
        reviewer_notes: form.reviewer_notes.trim() || null,
        is_badcase: form.is_badcase,
        expected_revision: evaluation?.revision ?? null,
      });
      setSaved("人工评测已保存，本次结论计入统计。");
      router.refresh();
    } catch (cause) {
      if (cause instanceof ClientApiError) {
        if (cause.code === "evaluation_conflict") {
          setError("该评测已被其他操作更新，请刷新页面后重新填写。");
        } else {
          setError(cause.message);
        }
      } else {
        setError("保存失败，请稍后重试。");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5 px-5 py-4">
      {evaluation && (
        <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[12px] text-slate-500">
          已存在人工评测（版本 {evaluation.revision}，评测人 {evaluation.reviewer}）。修改后会保留历史版本。
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label className="mb-1.5 block text-[12.5px] text-slate-600" htmlFor="eval-reviewer">评测人</label>
          <input
            id="eval-reviewer"
            value={form.reviewer}
            onChange={(event) => update("reviewer", event.target.value)}
            placeholder="填写姓名或代号"
            className="h-9 w-full rounded-md border border-slate-200 bg-white px-2.5 text-[12.5px] text-slate-700 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none"
          />
        </div>
        <div>
          <label className="mb-1.5 block text-[12.5px] text-slate-600" htmlFor="eval-nature">人工判定任务性质</label>
          <select
            id="eval-nature"
            value={form.nature_expected}
            onChange={(event) => update("nature_expected", event.target.value)}
            className="h-9 w-full rounded-md border border-slate-200 bg-white px-2.5 text-[12.5px] text-slate-700 focus:border-slate-400 focus:outline-none"
          >
            <option value="">保持 AI 判断（{selectedAnalysis.feedback_nature_label ?? "未分类"}）</option>
            {Object.entries(NATURE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
          <div className="mt-1 text-[11px] text-slate-400">修改任务性质时必须在备注中说明理由。</div>
        </div>
      </div>

      <OptionRow
        label="分类正确性"
        hint={`AI：${selectedAnalysis.feedback_type ?? "未分类"}`}
        options={CLASSIFICATION_LABELS}
        value={form.classification_verdict}
        onChange={(value) => update("classification_verdict", value)}
        name="classification"
      />
      <OptionRow
        label="任务性质正确性"
        hint={`AI：${selectedAnalysis.feedback_nature_label ?? "未分类"}`}
        options={{ correct: "正确", partially_correct: "部分正确", incorrect: "错误", uncertain: "不确定" }}
        value={form.nature_verdict}
        onChange={(value) => update("nature_verdict", value)}
        name="nature"
      />
      <div>
        <OptionRow
          label="子类型正确性"
          hint={`AI：${selectedAnalysis.feedback_subtype_label ?? "未分类"}`}
          options={SUBTYPE_VERDICT_LABELS}
          value={form.subtype_verdict}
          onChange={(value) => update("subtype_verdict", value)}
          name="subtype"
        />
        {(form.subtype_verdict === "incorrect" || form.subtype_verdict === "partially_correct") && (
          <input
            value={form.subtype_expected}
            onChange={(event) => update("subtype_expected", event.target.value)}
            placeholder="正确的 canonical key（如 agent_workspace_root）"
            className="mt-2 h-8 w-full max-w-md rounded-md border border-slate-200 bg-white px-2.5 text-[12px] text-slate-700 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none"
          />
        )}
      </div>
      <OptionRow
        label="问题拆分质量"
        hint={`AI：${problemUnitCountLabel(selectedAnalysis)}`}
        options={SEGMENTATION_LABELS}
        value={form.segmentation_verdict}
        onChange={(value) => update("segmentation_verdict", value)}
        name="segmentation"
      />
      <OptionRow
        label="证据质量（人工最终结论）"
        hint={`逐字匹配 ${selectedAnalysis.evidence_validation_status ?? "—"}；自动判断 ${selectedAnalysis.quality_verdict ?? "—"}（${selectedAnalysis.quality_usable_quotes ?? 0}/${selectedAnalysis.quality_total_quotes ?? 0} 条可支撑）`}
        options={EVIDENCE_LABELS}
        value={form.evidence_verdict}
        onChange={(value) => update("evidence_verdict", value)}
        name="evidence"
      />
      <OptionRow
        label="根因判断"
        hint="确认事实/可能原因/假设/未确定是否区分正确"
        options={ROOT_CAUSE_LABELS}
        value={form.root_cause_verdict}
        onChange={(value) => update("root_cause_verdict", value)}
        name="root"
      />
      <OptionRow
        label="信息完整度"
        options={COMPLETENESS_LABELS}
        value={form.completeness_verdict}
        onChange={(value) => update("completeness_verdict", value)}
        name="completeness"
      />
      <OptionRow
        label="总体评价"
        options={OVERALL_LABELS}
        value={form.overall_verdict}
        onChange={(value) => update("overall_verdict", value)}
        name="overall"
      />

      <div>
        <label className="mb-1.5 flex items-center gap-2 text-[12.5px] text-slate-600" htmlFor="eval-notes">
          人工备注 / 修改理由
          <span className="text-[11px] text-slate-400">标记 Badcase 时建议写明原因</span>
        </label>
        <textarea
          id="eval-notes"
          value={form.reviewer_notes}
          onChange={(event) => update("reviewer_notes", event.target.value)}
          rows={3}
          placeholder="记录判断依据、发现的 badcase 或需要复核的原因"
          className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-[12.5px] text-slate-700 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none"
        />
      </div>

      <label className="flex w-fit items-center gap-2 text-[12.5px] text-slate-600">
        <input
          type="checkbox"
          checked={form.is_badcase}
          onChange={(event) => update("is_badcase", event.target.checked)}
          className="h-4 w-4 rounded border-slate-300"
        />
        标记为 Badcase
      </label>

      {error && (
        <div className="flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-[12px] text-rose-700">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          {error}
        </div>
      )}
      {saved && (
        <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-[12px] text-emerald-700">
          <CheckCircle2 size={14} />
          {saved}
        </div>
      )}

      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={saving}
          className="inline-flex h-9 items-center gap-1.5 rounded-md bg-slate-900 px-4 text-[12.5px] font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
          {evaluation ? "保存人工评测修改" : "保存人工评测"}
        </button>
        {missing > 0 && <span className="text-[11.5px] text-slate-400">还有 {missing} 项未选择</span>}
      </div>

      <div className="text-[11px] text-slate-400">
        评测对象：分析 #{selectedAnalysis.id}（{selectedAnalysis.prompt_version}，{selectedAnalysis.model}）。
        人工结论与 AI 结果分开保存，不会修改原始分析。
      </div>
    </form>
  );
}
