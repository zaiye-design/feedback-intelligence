import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowRight, ExternalLink, History, Scale } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { evaluationStatusClass, evaluationStatusLabel, problemUnitCountLabel, verdictLabel } from "@/lib/evaluation-format";
import { evidenceQualityClass, evidenceQualityLabel } from "@/lib/analysis-format";
import { AutoEvaluationCard } from "@/components/auto-evaluation-card";
import { CalibrationCard } from "@/components/calibration-card";
import { formatDateTime } from "@/lib/format";
import type { StructuredAnalysis } from "@/lib/types";
import { EvaluationForm } from "@/components/evaluation-form";
import { BackendError, Card, CardHeader, Tag } from "@/components/ui";

export const dynamic = "force-dynamic";

type Params = Promise<{ id: string }>;
type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const ACTION_LABELS: Record<string, string> = {
  case_created: "建立评测样本",
  created: "保存人工评测",
  updated: "修改人工评测",
  evaluation_created: "保存人工评测",
  evaluation_updated: "修改人工评测",
};

export default async function EvaluationDetailPage({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: SearchParams;
}) {
  const { id } = await params;
  const query = await searchParams;
  const result = await safeRequest(() => api.evaluationCase(id));
  if (!result.ok) {
    if (result.code === "evaluation_not_found") notFound();
    return (
      <>
        <PageBack />
        <BackendError message={result.error} />
      </>
    );
  }
  const detail = result.data;
  const analyses = detail.analyses ?? [];
  const evaluations = detail.evaluations ?? [];
  const requestedId = Number(Array.isArray(query.analysis) ? query.analysis[0] : query.analysis);
  const selected =
    analyses.find((analysis) => analysis.id === requestedId) ??
    analyses.find((analysis) => analysis.id === detail.latest_analysis_id) ??
    analyses[0];

  if (!selected) {
    return (
      <>
        <PageBack />
        <BackendError message="该评测样本没有可用的 AI 分析结果。" />
      </>
    );
  }

  const [autoResult, calibrationResult] = await Promise.all([
    safeRequest(() => api.analysisAuto(selected.id)),
    safeRequest(() => api.analysisCalibration(selected.id)),
  ]);
  const autoEval = autoResult.ok ? autoResult.data : null;
  const calibration = calibrationResult.ok ? calibrationResult.data : null;

  const structured: StructuredAnalysis = selected.structured_result ?? ({} as StructuredAnalysis);
  const units = structured.problem_units;
  const evidence = selected.evidence_validation ?? null;
  const environment = structured.environment ?? {};
  const rootCauses = structured.root_causes ?? [];
  const feedback = detail.feedback;

  return (
    <>
      <PageBack />

      <div className="mb-5 rounded-lg border border-slate-200 bg-white px-6 py-5">
        <div className="flex flex-wrap items-center gap-2 text-[12px] text-slate-500">
          <span>#{feedback.issue_number}</span>
          <span className={evaluationStatusClass(detail.status)}>{evaluationStatusLabel(detail.status)}</span>
          <span>{detail.sample_group === "multi_version" ? `${detail.analysis_count} 个分析版本` : "单版本样本"}</span>
          {detail.is_badcase && <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[11.5px] text-rose-600">Badcase</span>}
        </div>
        <h1 className="mt-2 text-[21px] font-semibold text-slate-900">{feedback.title}</h1>
        <div className="mt-2 flex flex-wrap items-center gap-3 text-[12px] text-slate-500">
          <span>{feedback.author ?? "未知作者"}</span>
          <span>创建于 {formatDateTime(feedback.issue_created_at)}</span>
          <a
            href={feedback.url ?? "#"}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-800"
          >
            GitHub 原始链接
            <ExternalLink size={12} />
          </a>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-5">
          <Card>
            <CardHeader title="原始反馈" description="评测时以原文为准；正文不会被任何评测操作修改。" />
            <div className="px-5 py-4">
              <div className="mb-3 flex flex-wrap gap-1.5">
                {feedback.labels.length === 0 ? <span className="text-[12px] text-slate-400">无标签</span> : feedback.labels.map((label) => <Tag key={label}>{label}</Tag>)}
                <Tag>{feedback.state === "closed" ? "已关闭" : "开放"}</Tag>
              </div>
              <div className="max-h-[320px] overflow-y-auto whitespace-pre-wrap rounded-md border border-slate-100 bg-slate-50/60 px-4 py-3 text-[12.5px] leading-[1.8] text-slate-700">
                {feedback.body?.trim() || "（原文正文为空）"}
              </div>
            </div>
          </Card>

          <Card>
            <CardHeader
              title="AI 分析结果"
              description="模型输出与自动校验结果，未经人工修改。"
              action={
                detail.analyses.length > 1 ? (
                  <div className="flex items-center gap-1.5">
                    {detail.analyses.map((analysis) => (
                      <Link
                        key={analysis.id}
                        href={`/evaluations/${detail.id}?analysis=${analysis.id}`}
                        className={
                          analysis.id === selected.id
                            ? "rounded-md border border-slate-900 bg-slate-900 px-2 py-1 text-[11.5px] text-white"
                            : "rounded-md border border-slate-200 px-2 py-1 text-[11.5px] text-slate-600 hover:bg-slate-50"
                        }
                      >
                        分析 #{analysis.id}
                      </Link>
                    ))}
                  </div>
                ) : null
              }
            />
            <div className="space-y-4 px-5 py-4">
              <div className="flex flex-wrap items-center gap-1.5 text-[11.5px]">
                <Tag>{selected.feedback_type_label ?? "未分类"}</Tag>
                <Tag>{selected.feedback_nature_label ?? "性质未分类"}</Tag>
                <Tag>{selected.feedback_subtype_label ?? "子类型未分类"}</Tag>
                <Tag>{selected.prompt_version}</Tag>
                <Tag>{selected.model}</Tag>
                {evidence?.quality?.verdict && (
                  <span className={evidenceQualityClass(evidence.quality.verdict)}>
                    自动证据判断：{evidenceQualityLabel(evidence.quality.verdict)}
                  </span>
                )}
              </div>

              <div>
                <div className="mb-1 text-[12px] text-slate-500">核心问题</div>
                <p className="text-[13.5px] leading-[1.75] text-slate-800">{selected.core_problem ?? "—"}</p>
                {selected.summary && <p className="mt-1 text-[12.5px] text-slate-500">{selected.summary}</p>}
              </div>

              <div>
                <div className="mb-2 flex items-center gap-2 text-[12px] text-slate-500">
                  问题拆分
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{problemUnitCountLabel(selected)}</span>
                </div>
                {!units ? (
                  <p className="text-[12px] text-slate-500">未提供问题单元明细</p>
                ) : units.length === 0 ? (
                  <div className="text-[12px] text-slate-400">模型未拆分出问题单元</div>
                ) : (
                  <div className="space-y-2.5">
                    {units.map((unit, index) => (
                      <div key={`${unit.name}-${index}`} className="rounded-md border border-slate-100 bg-slate-50/50 px-3 py-2.5">
                        <div className="flex items-center gap-2 text-[12.5px] font-medium text-slate-800">
                          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-white text-[11px] text-slate-500">{index + 1}</span>
                          {unit.name}
                          <span className="text-[11px] font-normal text-slate-400">置信度 {unit.confidence ?? "—"}</span>
                        </div>
                        <div className="mt-1 text-[12px] text-slate-600">{unit.description}</div>
                        <div className="mt-1.5 grid gap-1 text-[11.5px] text-slate-500 md:grid-cols-3">
                          <span>场景：{unit.user_scenario || "未提及"}</span>
                          <span>实际：{unit.actual_behavior || "未提及"}</span>
                          <span>预期：{unit.expected_behavior || "未提及"}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <div className="mb-2 flex items-center gap-2 text-[12px] text-slate-500">
                  原文证据
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                    逐字匹配 {evidence?.status ?? "—"} · {evidence?.valid ?? 0}/{evidence?.total ?? 0}
                  </span>
                </div>
                {evidence?.checks?.length ? (
                  <div className="space-y-2">
                    {evidence.checks.map((check, index) => (
                      <div key={`${check.quote}-${index}`} className="rounded-md border border-slate-100 px-3 py-2">
                        <div className="flex items-start gap-2">
                          <span className={check.valid ? "mt-0.5 text-emerald-600" : "mt-0.5 text-rose-600"}>{check.valid ? "✓" : "✕"}</span>
                          <div className="text-[12px] text-slate-700">
                            <p className="whitespace-pre-wrap">{check.quote}</p>
                            <p className="mt-1 text-[11px] text-slate-400">
                              {check.valid ? `支持：${check.supports || "未说明"}` : `问题：${check.reason || "未在原文中找到"}`}
                            </p>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-[12px] text-slate-400">无原文证据引用</div>
                )}
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <div className="md:col-span-2">
                  <div className="mb-1.5 text-[12px] text-slate-500">根因判断</div>
                  {rootCauses.length === 0 ? (
                    <div className="text-[12px] text-slate-400">未给出根因</div>
                  ) : (
                    <ul className="grid gap-1.5 md:grid-cols-2">
                      {rootCauses.map((cause, index) => (
                        <li
                          key={`${cause.statement}-${index}`}
                          className="flex items-start gap-1.5 rounded-md border border-slate-100 px-2.5 py-1.5 text-[12px] text-slate-600"
                        >
                          <Tag>{verdictLabel(cause.category)}</Tag>
                          <span className="leading-relaxed">{cause.statement}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <div className="mb-1.5 text-[12px] text-slate-500">环境信息</div>
                  <dl className="space-y-1 text-[12px] text-slate-600">
                    {[
                      ["操作系统", environment.os],
                      ["软件版本", environment.software_version],
                      ["模型供应商", environment.model_provider],
                      ["模型名称", environment.model_name],
                      ["复现步骤", environment.reproduction_steps],
                    ].map(([label, value]) => (
                      <div key={label} className="flex gap-2">
                        <dt className="w-20 shrink-0 text-slate-400">{label}</dt>
                        <dd className="text-slate-600">{value || "未提及"}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              </div>

              <div className="text-[11.5px] text-slate-400">
                信息完整度：{verdictLabel(structured.information_completeness ?? "unknown")} · 分析时间 {formatDateTime(selected.created_at)} · 耗时{" "}
                {selected.latency_ms ? `${Math.round(selected.latency_ms / 100) / 10}s` : "—"}
              </div>
            </div>
          </Card>

          {detail.comparison.length > 0 && (
            <Card>
              <CardHeader title="历史版本对比" description="同一 Issue 的新旧分析并排比较；只有存在多个版本时才显示。" />
              <div className="space-y-4 px-5 py-4">
                {detail.comparison.map((pair) => (
                  <div key={`${pair.from_analysis_id}-${pair.to_analysis_id}`}>
                    <div className="mb-2 flex items-center gap-2 text-[12px] text-slate-500">
                      <span>分析 #{pair.from_analysis_id}（{pair.from_prompt_version}）</span>
                      <ArrowRight size={13} />
                      <span>分析 #{pair.to_analysis_id}（{pair.to_prompt_version}）</span>
                    </div>
                    <div className="overflow-hidden rounded-md border border-slate-100">
                      <table className="w-full text-[12px]">
                        <thead className="bg-slate-50 text-[11px] text-slate-400">
                          <tr>
                            <th className="px-3 py-2 text-left font-medium">维度</th>
                            <th className="px-3 py-2 text-left font-medium">旧版</th>
                            <th className="px-3 py-2 text-left font-medium">新版</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[
                            ["分类", "feedback_type"],
                            ["任务性质", "feedback_nature"],
                            ["子类型", "feedback_subtype"],
                            ["问题单元数", "problem_units"],
                            ["证据判断", "evidence_quality"],
                          ].map(([label, key]) => {
                            const change = pair.changes[key];
                            if (!change) return null;
                            const before =
                              key === "feedback_nature" || key === "feedback_subtype"
                                ? change.before_label ?? change.before
                                : key === "evidence_quality"
                                  ? `${verdictLabel(change.before as string)}（${change.before_usable ?? "—"}/${change.before_total ?? "—"}）`
                                  : change.before;
                            const after =
                              key === "feedback_nature" || key === "feedback_subtype"
                                ? change.after_label ?? change.after
                                : key === "evidence_quality"
                                  ? `${verdictLabel(change.after as string)}（${change.after_usable ?? "—"}/${change.after_total ?? "—"}）`
                                  : change.after;
                            return (
                              <tr key={key} className="border-t border-slate-100">
                                <td className="px-3 py-2 text-slate-500">{label}</td>
                                <td className={`px-3 py-2 ${change.changed ? "text-slate-500" : "text-slate-600"}`}>{String(before ?? "—")}</td>
                                <td className={`px-3 py-2 ${change.changed ? "font-medium text-slate-900" : "text-slate-600"}`}>
                                  {String(after ?? "—")}
                                  {change.changed && <span className="ml-1.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10.5px] text-amber-700">变化</span>}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          <AutoEvaluationCard result={autoEval} analysisId={selected.id} />

          <CalibrationCard calibration={calibration} analysisId={selected.id} />

          <Card>
            <CardHeader title="人工评测" description="人工结论独立保存；未保存的填写不会计入统计。" />
            <EvaluationForm
              caseId={detail.id}
              analyses={analyses}
              selectedAnalysis={selected}
              existing={detail.evaluation}
              existingEvaluations={evaluations}
            />
          </Card>
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader title="样本信息" />
            <dl className="divide-y divide-slate-100 text-[12px]">
              {[
                ["评测编号", `#${detail.id}`],
                ["Issue", `#${detail.issue_number}`],
                ["样本分组", detail.sample_group === "multi_version" ? "多版本样本" : "单版本样本"],
                ["分析版本", `${detail.analysis_count} 个`],
                ["最新版本", detail.latest_prompt_version ?? "—"],
                ["当前分类", detail.feedback_type ?? "—"],
                ["审核状态", evaluationStatusLabel(detail.status)],
                ["更新时间", formatDateTime(detail.updated_at)],
              ].map(([label, value]) => (
                <div key={label} className="flex items-center justify-between px-5 py-2.5">
                  <dt className="text-slate-500">{label}</dt>
                  <dd className="text-slate-700">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card>
            <CardHeader title="审核历史" description="人工评测的每次新建与修改都会记录。" />
            <div className="px-5 py-4">
              {detail.events.length === 0 ? (
                <div className="text-[12px] text-slate-400">暂无记录</div>
              ) : (
                <ol className="space-y-3">
                  {detail.events.map((event) => (
                    <li key={event.id} className="flex gap-2.5">
                      <History size={14} className="mt-0.5 shrink-0 text-slate-300" />
                      <div>
                        <div className="text-[12px] text-slate-600">{ACTION_LABELS[event.action] ?? event.action}</div>
                        <div className="text-[11px] text-slate-400">
                          {event.actor ? `${event.actor} · ` : ""}
                          {formatDateTime(event.created_at)}
                        </div>
                        {event.reason && <div className="mt-0.5 text-[11px] text-slate-400">{event.reason}</div>}
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="评测提示" />
            <div className="space-y-2 px-5 py-4 text-[11.5px] leading-[1.7] text-slate-500">
              <p className="flex gap-1.5"><Scale size={13} className="mt-0.5 shrink-0 text-slate-400" />只有人工确认的结论才进入通过率统计。</p>
              <p>先把原文与 AI 结论对照，再选择各维度结论；不确定时选择「不确定」而不是猜测。</p>
              <p>逐字匹配只说明引用存在于原文，不代表证据足以支撑结论。</p>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

function PageBack() {
  return (
    <Link
      href="/evaluations"
      className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-slate-500 hover:text-slate-900"
    >
      <ArrowLeft size={14} />
      返回评测列表
    </Link>
  );
}
