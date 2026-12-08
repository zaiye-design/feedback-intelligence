import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowUpRight, CircleAlert } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { Card, CardHeader, PageHeader } from "@/components/ui";

export const dynamic = "force-dynamic";

export default async function PriorityDetailPage({
  params,
}: {
  params: Promise<{ issue: string }>;
}) {
  const { issue } = await params;
  const result = await safeRequest(() => api.priority(issue));
  if (!result.ok) {
    if (result.code === "priority_not_found") notFound();
    return <div className="rounded-lg border border-slate-200 bg-white p-6 text-[13px] text-slate-600">{result.error}</div>;
  }
  const item = result.data;
  const dimensions = Object.values(item.dimensions);

  return (
    <>
      <Link href="/insights/priorities" className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-slate-500 hover:text-slate-900">
        <ArrowLeft size={14} /> 返回优先级矩阵
      </Link>
      <PageHeader title={`#${item.issue_number}`} description={item.title} />

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card>
            <CardHeader title="评分明细" description="每一维度都公开权重、原始值与折算分。" />
            <div className="space-y-3 px-5 pb-5">
              {dimensions.map((dimension) => (
                <div key={dimension.label}>
                  <div className="flex justify-between text-[12px]">
                    <span className="text-slate-600">
                      {dimension.label}（权重 {dimension.weight}）
                    </span>
                    <span className="text-slate-800">
                      {dimension.value === null || dimension.value === undefined
                        ? "未计分"
                        : `${dimension.value.toFixed(1)} / ${dimension.weight}`}
                    </span>
                  </div>
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                    <div
                      className="h-1.5 rounded-full bg-slate-700"
                      style={{
                        width: `${
                          dimension.value === null || dimension.value === undefined
                            ? 0
                            : Math.min(100, (dimension.value / dimension.weight) * 100)
                        }%`,
                      }}
                    />
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-400">原始值：{String(dimension.raw)}</div>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <CardHeader title="判断依据" />
            <ul className="space-y-1.5 px-5 pb-4 text-[12px] text-slate-600">
              {item.rationale.map((line, index) => <li key={index}>· {line}</li>)}
            </ul>
          </Card>

          <Card>
            <CardHeader title="缺失数据" description="缺失项不参与评分，也没有被估算。" />
            <ul className="space-y-1 px-5 pb-4 text-[12px] text-slate-500">
              {item.missing_dimensions.map((line, index) => <li key={index}>· {line}</li>)}
            </ul>
          </Card>
        </div>

        <div className="space-y-4">
          <Card className="p-5">
            <div className="text-[12px] text-slate-500">优先级</div>
            <div className="mt-1 text-[28px] font-semibold text-slate-900">
              {item.priority_level}
              {item.priority_tentative ? "（暂定）" : ""}
            </div>
            <div className="mt-1 text-[13px] text-slate-600">
              已知分 {item.score.toFixed(1)} · 区间 {item.score_low.toFixed(1)}–{item.score_high.toFixed(1)}
            </div>
            {item.priority_tentative && (
              <div className="mt-1 text-[11.5px] text-amber-600">
                区间跨越阈值，补齐缺失维度后最高可达 {item.priority_level_high}
              </div>
            )}
            <div className="mt-2 text-[11.5px] text-slate-400">方法版本 {item.method_version}</div>
          </Card>

          <Card className="p-5 text-[12px] text-slate-600">
            <div className="text-slate-500">模块 / 类型</div>
            <div className="mt-1">{item.module} · {item.feedback_type}</div>
            <div className="mt-3 text-slate-500">Issue 状态</div>
            <div className="mt-1">{item.state === "open" ? "开放" : "已关闭"}</div>
            <Link
              href={`/feedback/${item.feedback_id}`}
              className="mt-4 inline-flex items-center gap-1 text-blue-700 hover:underline"
            >
              查看原始反馈与分析 <ArrowUpRight size={12} />
            </Link>
          </Card>

          <div className="flex items-start gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-[11.5px] text-amber-700">
            <CircleAlert size={13} className="mt-0.5 shrink-0" />
            这是样本内可解释评分，不是 RICE，也不能当作真实用户规模或商业价值。
          </div>
        </div>
      </div>
    </>
  );
}
