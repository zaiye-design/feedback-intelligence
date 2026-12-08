"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, ShieldCheck } from "lucide-react";

import type { CalibrationBatchList, CalibrationStats } from "@/lib/types";
import { clientApi, ClientApiError } from "@/lib/client-api";
import { Tag } from "@/components/ui";

const REASON_LABELS: Record<string, string> = {
  legacy_missing_field: "旧版缺少字段",
  legacy_subtype_normalized: "子类型归一化",
  legacy_subtype_ambiguous: "子类型映射歧义",
  legacy_subtype_unknown: "子类型无法识别",
  evidence_support_low: "证据支撑不足",
  evidence_exact_mismatch: "引用不逐字匹配",
  evidence_missing: "缺少引用",
  core_error: "核心维度错误",
  confidence: "低置信度",
  multiple_core_partials: "多个核心维度部分正确",
};

function pct(value: number | null): string {
  return value === null ? "—" : `${Math.round(value * 100)}%`;
}

export function CalibrationOverview({
  stats,
  batches,
}: {
  stats: CalibrationStats | null;
  batches?: CalibrationBatchList | null;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!stats) return null;
  const latest = stats.latest;

  async function runCalibration() {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const response = await clientApi.createCalibration();
      setMessage(
        response.reused
          ? "当前方法版本已存在校准批次，直接复用，未重复生成。"
          : `校准完成：共 ${response.batch.total} 条，需复核 ${response.batch.needs_review} 条。`,
      );
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : "校准失败，请检查后端服务。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-lg border border-slate-200 bg-white shadow-card">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <ShieldCheck size={15} className="text-slate-500" />
          <h2 className="text-[13.5px] font-semibold text-slate-800">Stage 3.11 离线校准</h2>
          {stats.batch && <Tag tone="neutral">{stats.batch.method_version}</Tag>}
        </div>
        <button
          type="button"
          onClick={runCalibration}
          disabled={busy}
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-[12.5px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
        >
          {busy ? <Loader2 size={13} className="animate-spin" /> : <ShieldCheck size={13} />}
          {busy ? "校准中…" : "运行离线校准"}
        </button>
      </header>

      <div className="space-y-4 px-5 py-4">
        <p className="text-[12px] leading-relaxed text-slate-500">
          仅重放确定性规则与历史子类型映射，不调用任何模型，不修改 Stage 3.10 原始结果。旧版缺失字段判为
          not_evaluable，不计入错误。
        </p>

        {(message || error) && (
          <div
            className={`rounded-md border px-3 py-2 text-[11.5px] ${
              error
                ? "border-rose-100 bg-rose-50 text-rose-700"
                : "border-emerald-100 bg-emerald-50 text-emerald-700"
            }`}
          >
            {error ?? message}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {[
            { label: "校准条目", value: latest.total, hint: "每条分析一条" },
            { label: "可评价", value: latest.evaluable, hint: "全部维度可判" },
            { label: "部分可评价", value: latest.partial, hint: "含 not_evaluable" },
            { label: "需人工复核", value: latest.needs_review, hint: "按新规则" },
            { label: "结论变化", value: latest.changed, hint: "相对 Stage 3.10" },
          ].map((item) => (
            <div key={item.label} className="rounded-md border border-slate-100 bg-slate-50/50 px-3 py-2.5">
              <p className="text-[11px] text-slate-500">{item.label}</p>
              <p className="mt-0.5 text-[19px] font-semibold tabular-nums text-slate-900">{item.value}</p>
              <p className="mt-0.5 text-[10.5px] text-slate-400">{item.hint}</p>
            </div>
          ))}
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-md border border-slate-100 px-3 py-2.5">
            <p className="text-[11.5px] font-medium text-slate-600">证据指标（最新批次）</p>
            <dl className="mt-2 space-y-1 text-[11.5px] text-slate-600">
              <div className="flex justify-between">
                <dt>逐字匹配</dt>
                <dd className="tabular-nums">{pct(stats.evidence_metrics.exact_match_ratio)}</dd>
              </div>
              <div className="flex justify-between">
                <dt>语义支撑（启发式）</dt>
                <dd className="tabular-nums">{pct(stats.evidence_metrics.support_ratio)}</dd>
              </div>
              <div className="flex justify-between">
                <dt>覆盖核心单元</dt>
                <dd className="tabular-nums">{pct(stats.evidence_metrics.coverage_ratio)}</dd>
              </div>
              <div className="flex justify-between">
                <dt>低信息量引用</dt>
                <dd className="tabular-nums">{stats.evidence_metrics.low_information_quotes}</dd>
              </div>
            </dl>
          </div>

          <div className="rounded-md border border-slate-100 px-3 py-2.5">
            <p className="text-[11.5px] font-medium text-slate-600">复核标记变化</p>
            <dl className="mt-2 space-y-1 text-[11.5px] text-slate-600">
              <div className="flex justify-between">
                <dt>Stage 3.10 原始</dt>
                <dd className="tabular-nums">{stats.raw.needs_review}</dd>
              </div>
              <div className="flex justify-between">
                <dt>Stage 3.11 校准后</dt>
                <dd className="tabular-nums">{latest.needs_review}</dd>
              </div>
            </dl>
          </div>

          <div className="rounded-md border border-slate-100 px-3 py-2.5">
            <p className="text-[11.5px] font-medium text-slate-600">not_evaluable 原因</p>
            <ul className="mt-2 space-y-1 text-[11.5px] text-slate-600">
              {Object.entries(stats.reason_codes)
                .filter(([code]) => code.startsWith("legacy"))
                .map(([code, count]) => (
                  <li key={code} className="flex justify-between">
                    <span>{REASON_LABELS[code] ?? code}</span>
                    <span className="tabular-nums">{count}</span>
                  </li>
                ))}
              {Object.keys(stats.reason_codes).filter((code) => code.startsWith("legacy")).length === 0 && (
                <li className="text-slate-400">暂无</li>
              )}
            </ul>
          </div>
        </div>

        <div className="mt-4 overflow-hidden rounded-md border border-slate-100">
          <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50/60 px-3 py-2">
            <p className="text-[11.5px] font-medium text-slate-600">校准批次历史</p>
            <p className="text-[10.5px] text-slate-400">
              历史批次保留，仅当前有效批次计入总览
            </p>
          </div>
          <table className="w-full text-left text-[11.5px]">
            <thead className="bg-white text-[10.5px] text-slate-400">
              <tr>
                <th className="px-3 py-1.5 font-medium">批次</th>
                <th className="px-3 py-1.5 font-medium">方法版本</th>
                <th className="px-3 py-1.5 font-medium">状态</th>
                <th className="px-3 py-1.5 font-medium">结果行</th>
                <th className="px-3 py-1.5 font-medium">复核</th>
                <th className="px-3 py-1.5 font-medium">创建时间</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(batches?.items ?? []).map((batch) => (
                <tr key={batch.id} className={batch.is_current ? "bg-emerald-50/30" : ""}>
                  <td className="px-3 py-1.5 tabular-nums text-slate-700">
                    #{batch.id}
                    {batch.is_current && (
                      <span className="ml-1.5 rounded bg-emerald-50 px-1 py-0.5 text-[10px] text-emerald-700">
                        当前有效
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-1.5 font-mono text-[10.5px] text-slate-500">
                    {batch.method_version}
                  </td>
                  <td className="px-3 py-1.5 text-slate-600">
                    {batch.status_label ?? batch.status}
                  </td>
                  <td className="px-3 py-1.5 tabular-nums text-slate-700">
                    {batch.result_count ?? 0}
                  </td>
                  <td className="px-3 py-1.5 tabular-nums text-slate-600">{batch.needs_review}</td>
                  <td className="px-3 py-1.5 tabular-nums text-slate-500">
                    {new Date(batch.created_at).toLocaleString("zh-CN", { hour12: false })}
                  </td>
                </tr>
              ))}
              {(!batches || batches.items.length === 0) && (
                <tr>
                  <td colSpan={6} className="px-3 py-3 text-center text-slate-400">
                    暂无校准批次
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
