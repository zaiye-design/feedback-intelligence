import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ExternalLink, MessageSquare } from "lucide-react";

import { AnalysisPanel } from "@/components/analysis-panel";
import { BackendError, Card, CardHeader, Tag } from "@/components/ui";
import { ApiRequestError, api, safeRequest } from "@/lib/api";
import { formatDateTime, stateBadgeClass, stateLabel } from "@/lib/format";
import type { AnalysisDetail, LLMConfig } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function FeedbackDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  let detail;
  try {
    detail = await api.feedbackDetail(id);
  } catch (error) {
    if (error instanceof ApiRequestError && error.code === "feedback_not_found") {
      notFound();
    }
    const message = error instanceof Error ? error.message : "加载失败";
    return (
      <>
        <BackLink />
        <BackendError message={message} />
      </>
    );
  }

  let latest: AnalysisDetail | null = null;
  try {
    latest = await api.latestAnalysis(id);
  } catch (error) {
    if (!(error instanceof ApiRequestError && error.code === "analysis_not_found")) {
      latest = null;
    }
  }

  const historyResult = await safeRequest(() => api.analysisHistory(id, 20));
  const history = historyResult.ok ? historyResult.data.items : [];
  const configResult = await safeRequest(() => api.aiConfig());
  const config: LLMConfig | null = configResult.ok ? configResult.data : null;

  const meta: { label: string; value: React.ReactNode }[] = [
    { label: "Issue 编号", value: `#${detail.issue_number}` },
    { label: "作者", value: detail.author ?? "—" },
    { label: "来源类型", value: detail.source_type === "github_issue" ? "GitHub Issue" : detail.source_type },
    { label: "来源", value: detail.source_name },
    { label: "创建时间", value: formatDateTime(detail.issue_created_at) },
    { label: "更新时间", value: formatDateTime(detail.issue_updated_at) },
    { label: "评论数量", value: detail.comment_count },
    { label: "导入批次", value: detail.import_batch_id ? `#${detail.import_batch_id}` : "—" },
  ];

  return (
    <>
      <BackLink />

      <div className="mb-5 flex items-start justify-between gap-6">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-[12px] tabular-nums text-slate-400">
              #{detail.issue_number}
            </span>
            <span
              className={`inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${stateBadgeClass(detail.state)}`}
            >
              {stateLabel(detail.state)}
            </span>
          </div>
          <h1 className="mt-1.5 text-[22px] font-semibold leading-8 tracking-tight text-slate-900">
            {detail.title}
          </h1>
        </div>
        {detail.url ? (
          <a
            href={detail.url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800"
          >
            GitHub 原始链接
            <ExternalLink size={13} />
          </a>
        ) : null}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_280px]">
        <div className="space-y-5">
          <AnalysisPanel
            feedbackId={detail.id}
            latest={latest}
            history={history}
            config={config}
          />

          <Card>
            <CardHeader
              title="原始正文"
              description="按导入时的原文完整保存，未做任何改写。"
            />
            {detail.body ? (
              <div className="whitespace-pre-wrap break-words px-5 py-4 text-[13px] leading-7 text-slate-700">
                {detail.body}
              </div>
            ) : (
              <div className="px-5 py-10 text-center text-[12.5px] text-slate-400">
                该反馈没有正文内容
              </div>
            )}
          </Card>

          <Card>
            <CardHeader title="原始数据" description="CSV 中该行的原始字段，用于追溯与校验。" />
            <div className="px-5 py-4">
              <dl className="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2">
                {Object.entries(detail.raw_payload).map(([key, value]) => (
                  <div key={key} className="flex gap-2 text-[12px]">
                    <dt className="w-24 shrink-0 text-slate-400">{key}</dt>
                    <dd className="min-w-0 flex-1 break-words text-slate-600">
                      {String(value) || "—"}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          </Card>
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader title="反馈信息" />
            <dl className="divide-y divide-slate-100 px-5">
              {meta.map((row) => (
                <div key={row.label} className="flex items-center justify-between gap-3 py-2.5">
                  <dt className="text-[12px] text-slate-500">{row.label}</dt>
                  <dd className="text-right text-[12.5px] font-medium text-slate-800">
                    {row.value}
                  </dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card>
            <CardHeader title="标签" />
            <div className="flex flex-wrap gap-1.5 px-5 py-4">
              {detail.labels.length === 0 ? (
                <span className="text-[12px] text-slate-400">无标签</span>
              ) : (
                detail.labels.map((tag) => <Tag key={tag}>{tag}</Tag>)
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="评论" />
            <div className="flex items-start gap-2 px-5 py-4 text-[12.5px] text-slate-600">
              <MessageSquare size={15} className="mt-0.5 shrink-0 text-slate-400" />
              <div>
                <p>该 Issue 共有 {detail.comment_count} 条评论</p>
                <p className="mt-0.5 text-[11px] text-slate-400">评论正文将在后续阶段接入</p>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

function BackLink() {
  return (
    <Link
      href="/feedback"
      className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-slate-500 hover:text-slate-900"
    >
      <ArrowLeft size={14} />
      返回反馈列表
    </Link>
  );
}
