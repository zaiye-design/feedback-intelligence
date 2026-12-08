import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, History, Info } from "lucide-react";

import { api, ApiRequestError, safeRequest } from "@/lib/api";
import {
  clusterActionLabel,
  clusterStatusClass,
  clusterStatusLabel,
  generationMethodLabel,
  similarityText,
} from "@/lib/cluster-format";
import { formatDateTime } from "@/lib/format";
import { ClusterDetailActions } from "@/components/cluster-detail-actions";
import { BackendError, Card, CardHeader, PageHeader, Tag } from "@/components/ui";

export const dynamic = "force-dynamic";

export default async function ClusterDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  let detail;
  try {
    detail = await api.clusterDetail(id);
  } catch (error) {
    if (error instanceof ApiRequestError && error.code === "cluster_not_found") {
      notFound();
    }
    return (
      <>
        <PageHeader title="聚类详情" />
        <BackendError message={error instanceof Error ? error.message : "加载失败"} />
      </>
    );
  }

  const [eventsResult, othersResult] = await Promise.all([
    safeRequest(() => api.clusterEvents(id)),
    safeRequest(() => api.clusterList({ page_size: 50, sort: "created_desc" })),
  ]);

  const events = eventsResult.ok ? eventsResult.data.items : [];
  const others = othersResult.ok
    ? othersResult.data.items.filter((item) => item.id !== detail.id)
    : [];

  return (
    <>
      <Link
        href="/clusters/candidates"
        className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-slate-500 hover:text-slate-900"
      >
        <ArrowLeft size={14} />
        返回聚类候选
      </Link>

      <div className="mb-5 flex items-start justify-between gap-6">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-[12px] text-slate-400">聚类 #{detail.id}</span>
            <span
              className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] ring-1 ring-inset ${clusterStatusClass(detail.status)}`}
            >
              {clusterStatusLabel(detail.status)}
            </span>
            <span className="text-[11.5px] text-slate-400">
              {generationMethodLabel(detail.generation_method)} · {detail.algorithm_version}
            </span>
          </div>
          <h1 className="mt-1 text-[22px] font-semibold tracking-tight text-slate-900">
            {detail.name}
          </h1>
          <p className="mt-2 max-w-3xl text-[13px] leading-6 text-slate-600">
            {detail.summary ?? "暂无摘要"}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11.5px] text-slate-500">
            <span>涉及 {detail.feedback_count} 条反馈</span>
            <span>{detail.member_count} 个问题单元</span>
            <span>平均相似度 {similarityText(detail.avg_similarity)}（算法分数）</span>
            <span>创建于 {formatDateTime(detail.created_at)}</span>
          </div>
        </div>
      </div>

      {detail.doubts.length > 0 ? (
        <Card className="mb-4 border-amber-200 bg-amber-50/40">
          <div className="flex gap-2 px-5 py-3.5">
            <Info size={15} className="mt-0.5 shrink-0 text-amber-600" />
            <div>
              <p className="text-[12.5px] font-medium text-amber-800">需要人工确认的疑点</p>
              <ul className="mt-1 space-y-0.5 text-[11.5px] leading-5 text-amber-700">
                {detail.doubts.map((doubt, index) => (
                  <li key={index}>· {typeof doubt === "string" ? doubt : JSON.stringify(doubt)}</li>
                ))}
              </ul>
            </div>
          </div>
        </Card>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">
          <ClusterDetailActions cluster={detail} otherClusters={others} />
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader title="相似点与差异点" description="基于问题单元文本与标签的统计，不代表因果判断。" />
            <div className="space-y-3 px-5 py-4 text-[12px] text-slate-600">
              <div>
                <p className="text-[11.5px] text-slate-400">共同关键词（TF-IDF 文本）</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {detail.comparison.shared_terms.length === 0 ? (
                    <span className="text-slate-400">无</span>
                  ) : (
                    detail.comparison.shared_terms.map((term) => <Tag key={term}>{term}</Tag>)
                  )}
                </div>
              </div>
              <div>
                <p className="text-[11.5px] text-slate-400">共同标签</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {detail.comparison.shared_labels.length === 0 ? (
                    <span className="text-slate-400">无</span>
                  ) : (
                    detail.comparison.shared_labels.map((label) => <Tag key={label}>{label}</Tag>)
                  )}
                </div>
              </div>
              <div>
                <p className="text-[11.5px] text-slate-400">反馈类型</p>
                <p className="mt-0.5">
                  {detail.comparison.feedback_types.length === 0
                    ? "—"
                    : detail.comparison.feedback_types.join(" / ")}
                </p>
              </div>
              <div>
                <p className="text-[11.5px] text-slate-400">成员两两相似度（Top 5）</p>
                {detail.comparison.pairwise.length === 0 ? (
                  <p className="mt-0.5 text-slate-400">无</p>
                ) : (
                  <ul className="mt-1 space-y-1">
                    {detail.comparison.pairwise.slice(0, 5).map((pair) => (
                      <li key={`${pair.a_feedback_id}-${pair.b_feedback_id}`} className="flex justify-between">
                        <span>
                          #{pair.a_issue_number} ↔ #{pair.b_issue_number}
                        </span>
                        <span className="text-slate-900">{pair.score.toFixed(3)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <p className="text-[11.5px] text-slate-400">差异点</p>
                <ul className="mt-1 space-y-0.5">
                  {detail.comparison.differences.length === 0 ? (
                    <li className="text-slate-400">未发现明显差异</li>
                  ) : (
                    detail.comparison.differences.map((item, index) => (
                      <li key={index}>· {item}</li>
                    ))
                  )}
                </ul>
              </div>
            </div>
          </Card>

          <Card>
            <CardHeader title="操作历史" description="所有人工与自动操作均可追溯。" />
            {events.length === 0 ? (
              <p className="px-5 py-6 text-center text-[12px] text-slate-400">暂无记录</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {events.map((event) => (
                  <li key={event.id} className="flex gap-2.5 px-5 py-3">
                    <History size={14} className="mt-0.5 shrink-0 text-slate-300" />
                    <div className="min-w-0">
                      <p className="text-[12px] text-slate-700">{clusterActionLabel(event.action)}</p>
                      {event.reason ? (
                        <p className="mt-0.5 text-[11px] leading-5 text-slate-500">{event.reason}</p>
                      ) : null}
                      <p className="mt-0.5 text-[10.5px] text-slate-400">
                        {formatDateTime(event.created_at)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
