import Link from "next/link";
import { notFound } from "next/navigation";
import { AlertTriangle, ArrowLeft, CheckCircle2, ExternalLink, Quote, XCircle } from "lucide-react";

import { ReviewPanel } from "@/components/review-panel";
import { BackendError, Card, CardHeader, Tag } from "@/components/ui";
import { ApiRequestError, api } from "@/lib/api";
import {
  analysisStatusLabel,
  completenessClass,
  evidenceQualityClass,
  evidenceQualityLabel,
  evidenceStatusClass,
  evidenceStatusLabel,
  natureLabel,
  feedbackTypeClass,
  providerLabel,
  reviewStatusClass,
  reviewStatusLabel,
  rootCauseClass,
  rootCauseLabel,
} from "@/lib/analysis-format";
import { formatDateTime } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function AnalysisDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const analysisId = Number(id);
  if (!Number.isFinite(analysisId)) notFound();

  let analysis;
  try {
    analysis = await api.analysis(analysisId);
  } catch (error) {
    if (error instanceof ApiRequestError && error.code === "analysis_not_found") {
      notFound();
    }
    const message = error instanceof Error ? error.message : "加载失败";
    return <BackendError message={message} />;
  }

  const result = analysis.effective_result;
  const evidence = analysis.evidence_validation ?? result?.evidence_validation ?? null;
  const units = result?.problem_units ?? [];
  const quotes = result?.evidence_quotes ?? [];
  const environment = result?.environment ?? null;
  const causes = result?.root_causes ?? [];
  const isMock = analysis.provider === "mock";

  return (
    <>
      <Link
        href={`/feedback/${analysis.feedback_id}`}
        className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-slate-500 hover:text-slate-900"
      >
        <ArrowLeft size={14} />
        返回反馈详情
      </Link>

      <div className="mb-5 flex items-start justify-between gap-6">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[12px] tabular-nums text-slate-400">
              #{analysis.feedback_issue_number}
            </span>
            <span className="text-[12px] text-slate-400">分析 #{analysis.id}</span>
            {isMock ? (
              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700 ring-1 ring-inset ring-amber-200">
                Mock 模拟结果
              </span>
            ) : null}
          </div>
          <h1 className="mt-1.5 text-[22px] font-semibold leading-8 tracking-tight text-slate-900">
            {analysis.feedback_title}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${feedbackTypeClass(result?.feedback_type ?? analysis.feedback_type)}`}
            >
              {result?.feedback_type_label ??
                result?.feedback_type ??
                analysis.feedback_type_label ??
                analysis.feedback_type ??
                "无法判断"}
            </span>
            {analysis.feedback_nature && analysis.feedback_nature !== "product_feedback" ? (
              <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[11.5px] font-medium text-slate-700 ring-1 ring-inset ring-slate-200">
                任务性质：{natureLabel(analysis.feedback_nature)}
              </span>
            ) : null}
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${reviewStatusClass(analysis.review_status)}`}
            >
              {reviewStatusLabel(analysis.review_status)}
            </span>
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${evidenceStatusClass(analysis.evidence_validation_status)}`}
            >
              原文匹配：{evidenceStatusLabel(analysis.evidence_validation_status)}
            </span>
            {result?.information_completeness ? (
              <span
                className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${completenessClass(result.information_completeness)}`}
              >
                信息{result.information_completeness}
              </span>
            ) : null}
          </div>
        </div>
        <Link
          href={`/feedback/${analysis.feedback_id}`}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-[12.5px] font-medium text-slate-700 hover:bg-slate-50"
        >
          查看原始反馈
          <ExternalLink size={13} />
        </Link>
      </div>

      {analysis.analysis_status !== "success" ? (
        <div className="mb-5 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-[12.5px] text-red-700">
          <AlertTriangle size={15} className="mt-0.5 shrink-0" />
          <div>
            <p className="font-medium">本次分析失败</p>
            <p className="mt-0.5 text-[12px]">{analysis.error_message ?? "模型调用异常"}</p>
            <Link
              href={`/feedback/${analysis.feedback_id}`}
              className="mt-1 inline-block text-[12px] font-medium underline"
            >
              前往反馈详情重试分析
            </Link>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_300px]">
        <div className="space-y-5">
          <Card>
            <CardHeader title="核心问题" description="AI 归纳的核心问题与一句话摘要。" />
            <div className="px-5 py-4">
              <p className="text-[14px] font-medium leading-6 text-slate-900">
                {result?.core_problem ?? analysis.core_problem ?? "—"}
              </p>
              <p className="mt-2 text-[12.5px] leading-6 text-slate-500">
                {result?.summary ?? analysis.summary ?? "—"}
              </p>
              {result?.feedback_subtype ? (
                <p className="mt-2 text-[12px] text-slate-400">
                  细分类型：{analysis.feedback_subtype_label ?? result.feedback_subtype_label ?? result.feedback_subtype}
                </p>
              ) : null}
              {result?.model_notes ? (
                <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-[11.5px] leading-5 text-slate-500">
                  模型备注：{result.model_notes}
                </p>
              ) : null}
            </div>
          </Card>

          <Card>
            <CardHeader
              title={`问题拆分（${units.length} 个问题单元）`}
              description="判断该反馈是否包含多个独立问题，并拆解每个问题的场景、实际与预期表现。"
            />
            {units.length === 0 ? (
              <div className="px-5 py-8 text-center text-[12.5px] text-slate-400">
                未拆分出问题单元
              </div>
            ) : (
              <ol className="divide-y divide-slate-100">
                {units.map((unit, index) => (
                  <li key={index} className="px-5 py-4">
                    <div className="flex items-center gap-2">
                      <span className="flex h-5 w-5 items-center justify-center rounded-md bg-slate-100 text-[11px] font-medium text-slate-600">
                        {index + 1}
                      </span>
                      <p className="text-[13px] font-medium text-slate-900">{unit.name}</p>
                      {unit.confidence ? (
                        <span className="text-[11px] text-slate-400">置信度 {unit.confidence}</span>
                      ) : null}
                    </div>
                    {unit.description ? (
                      <p className="mt-2 text-[12.5px] leading-6 text-slate-600">{unit.description}</p>
                    ) : null}
                    <dl className="mt-2 grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-3">
                      {[
                        ["用户场景", unit.user_scenario],
                        ["实际表现", unit.actual_behavior],
                        ["预期表现", unit.expected_behavior],
                      ].map(([label, value]) => (
                        <div key={label} className="text-[12px]">
                          <dt className="text-slate-400">{label}</dt>
                          <dd className="mt-0.5 leading-5 text-slate-600">{value || "未提及"}</dd>
                        </div>
                      ))}
                    </dl>
                  </li>
                ))}
              </ol>
            )}
          </Card>

          <Card>
            <CardHeader
              title={`原文证据（${evidence?.valid ?? quotes.filter((q) => q).length} 条有效）`}
              description="后端逐条校验引用是否为原始正文的准确子串；被改写或不存在的引用不计为有效证据。"
            />
            {evidence?.quality ? (
              <div className="border-b border-slate-100 bg-slate-50/60 px-5 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${evidenceQualityClass(evidence.quality.verdict)}`}
                  >
                    {evidenceQualityLabel(evidence.quality.verdict)}
                  </span>
                  <span className="text-[11.5px] text-slate-500">
                    原文匹配 {evidence.quality.total} 条，其中可有效支撑 {evidence.quality.acceptable_count} 条
                  </span>
                  {evidence.quality.requires_manual_review ? (
                    <span className="text-[11.5px] text-amber-700">需要人工复核</span>
                  ) : null}
                </div>
                <p className="mt-1 text-[11px] leading-5 text-slate-400">
                  相关性为词面启发式评估，不是语义判断，也不替代人工审核。
                </p>
              </div>
            ) : null}
            {quotes.length === 0 ? (
              <div className="px-5 py-8 text-center text-[12.5px] text-slate-400">
                证据不足：模型未给出可引用的原文
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {quotes.map((quote, index) => {
                  const check = evidence?.checks.find((item) => item.index === index);
                  const valid = check ? check.valid : null;
                  return (
                    <li key={index} className="px-5 py-3.5">
                      <div className="flex items-start gap-2">
                        {valid === true ? (
                          <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-emerald-600" />
                        ) : valid === false ? (
                          <XCircle size={14} className="mt-0.5 shrink-0 text-red-500" />
                        ) : (
                          <Quote size={14} className="mt-0.5 shrink-0 text-slate-400" />
                        )}
                        <div className="min-w-0">
                          <p className="border-l-2 border-slate-200 pl-2.5 text-[12.5px] leading-6 text-slate-700">
                            {quote.quote}
                          </p>
                          <p className="mt-1 text-[11.5px] text-slate-400">
                            支持判断：{quote.supports || "—"}
                          </p>
                          {check && !check.valid ? (
                            <p className="mt-1 text-[11.5px] text-red-600">
                              校验失败：{check.reason ?? "引用与原文不一致"}
                            </p>
                          ) : null}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader title="根因判断" description="严格区分已确认事实、可能原因、待验证假设与未确定根因。" />
            {causes.length === 0 ? (
              <div className="px-5 py-8 text-center text-[12.5px] text-slate-400">未给出根因判断</div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {causes.map((cause, index) => (
                  <li key={index} className="px-5 py-3">
                    <div className="flex items-start gap-2">
                      <span
                        className={`mt-0.5 inline-flex shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${rootCauseClass(cause.category)}`}
                      >
                        {rootCauseLabel(cause.category)}
                      </span>
                      <div className="min-w-0">
                        <p className="text-[12.5px] leading-6 text-slate-700">{cause.statement}</p>
                        {cause.basis ? (
                          <p className="mt-0.5 text-[11.5px] text-slate-400">依据：{cause.basis}</p>
                        ) : null}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <ReviewPanel analysis={analysis} />
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader title="分析信息" />
            <dl className="divide-y divide-slate-100 px-5">
              {[
                ["分析编号", `#${analysis.id}`],
                ["Provider", providerLabel(analysis.provider)],
                ["模型", analysis.model],
                ["Prompt 版本", analysis.prompt_version],
                ["分析状态", analysisStatusLabel(analysis.analysis_status)],
                ["耗时", analysis.latency_ms != null ? `${analysis.latency_ms} ms` : "—"],
                [
                  "Token 用量",
                  analysis.total_tokens != null
                    ? `${analysis.prompt_tokens ?? "?"} 入 / ${analysis.completion_tokens ?? "?"} 出（共 ${analysis.total_tokens}）`
                    : "—",
                ],
                ["结束原因", analysis.finish_reason ?? "—"],
                ["创建时间", formatDateTime(analysis.created_at)],
                ["更新时间", formatDateTime(analysis.updated_at)],
              ].map(([label, value]) => (
                <div key={label} className="flex items-center justify-between gap-3 py-2.5">
                  <dt className="text-[12px] text-slate-500">{label}</dt>
                  <dd className="text-right text-[12px] font-medium text-slate-800">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card>
            <CardHeader title="信息完整度" />
            <div className="px-5 py-4">
              {result?.information_completeness ? (
                <span
                  className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${completenessClass(result.information_completeness)}`}
                >
                  {result.information_completeness}
                </span>
              ) : (
                <span className="text-[12px] text-slate-400">未知</span>
              )}
              <p className="mt-2 text-[11.5px] leading-5 text-slate-400">
                缺少版本号等信息不等于反馈无效，仅表示需要补充信息。
              </p>
              {result?.missing_information?.length ? (
                <ul className="mt-2 list-disc space-y-1 pl-4 text-[12px] text-slate-600">
                  {result.missing_information.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-[12px] text-slate-400">无缺失信息</p>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="环境信息" />
            <dl className="divide-y divide-slate-100 px-5">
              {[
                ["操作系统", environment?.os],
                ["软件版本", environment?.software_version],
                ["模型供应商", environment?.model_provider],
                ["模型名称", environment?.model_name],
                ["使用场景", environment?.usage_scenario],
                ["复现步骤", environment?.reproduction_steps],
                ["错误信息", environment?.error_messages?.join("；")],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex items-start justify-between gap-3 py-2.5">
                  <dt className="shrink-0 text-[12px] text-slate-500">{label}</dt>
                  <dd className="text-right text-[12px] text-slate-700">{value || "未提及"}</dd>
                </div>
              ))}
            </dl>
          </Card>

          {analysis.raw_model_output ? (
            <Card>
              <CardHeader title="原始模型输出" description="保留原始输出，便于追溯与复核。" />
              <details className="px-5 py-3">
                <summary className="cursor-pointer text-[12px] text-slate-500">展开查看</summary>
                <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 font-mono text-[11px] leading-5 text-slate-600">
                  {analysis.raw_model_output}
                </pre>
              </details>
            </Card>
          ) : null}
        </div>
      </div>
    </>
  );
}
