import Link from "next/link";
import { ArrowUpRight, BarChart3 } from "lucide-react";

import { api, safeRequest } from "@/lib/api";
import { Card, CardHeader, EmptyState, PageHeader, Tag } from "@/components/ui";

export const dynamic = "force-dynamic";

export default async function InsightThemesPage() {
  const result = await safeRequest(() => api.insightThemes());
  if (!result.ok) {
    return (
      <>
        <PageHeader title="主题分析" description="按产品模块聚合真实反馈。" />
        <EmptyState
          icon={BarChart3}
          title="尚未生成洞察"
          description={result.error}
          actionHref="/insights"
          actionLabel="返回洞察总览"
        />
      </>
    );
  }
  const themes = result.data.items;

  return (
    <>
      <PageHeader
        title="主题分析"
        description="主题为多标签统计，Issue 总数按唯一 Issue 去重；同一 Issue 可属于多个主题。"
      />

      <Card>
        <CardHeader title={`${themes.length} 个主题`} description="按涉及 Issue 数排序。" />
        <div className="divide-y divide-slate-100">
          {themes.map((theme) => (
            <div key={theme.id} className="grid gap-4 px-5 py-4 md:grid-cols-[220px_1fr]">
              <div>
                <div className="text-[13.5px] font-medium text-slate-900">{theme.name}</div>
                <div className="mt-1 text-[11.5px] text-slate-500">
                  {theme.issue_count} 个 Issue · {theme.problem_count} 个独立问题
                </div>
                <div className="mt-2 flex gap-1.5">
                  <Tag tone="info">Bug {Math.round((theme.stats.bug_share || 0) * 100)}%</Tag>
                  <Tag tone="neutral">证据 {Math.round((theme.stats.avg_evidence_ratio || 0) * 100)}%</Tag>
                </div>
              </div>
              <div>
                <ul className="space-y-1.5 text-[12px] text-slate-600">
                  {theme.examples.map((example) => (
                    <li key={example.issue_number} className="flex items-start gap-2">
                      <Link
                        href={`/feedback?keyword=${example.issue_number}`}
                        className="shrink-0 text-slate-500 hover:text-blue-700"
                      >
                        #{example.issue_number}
                      </Link>
                      <span className="line-clamp-1">{example.title}</span>
                      <span className="ml-auto shrink-0 text-[11px] text-slate-400">{example.type}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-2 text-[11px] text-slate-400">
                  涉及 Issue：{theme.issue_numbers.slice(0, 12).map((n) => `#${n}`).join("、")}
                  {theme.issue_numbers.length > 12 ? " 等" : ""}
                </div>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Link href="/insights/clusters" className="mt-4 inline-flex items-center gap-1 text-[12px] text-slate-500 hover:text-slate-900">
        查看问题聚类 <ArrowUpRight size={12} />
      </Link>
    </>
  );
}
