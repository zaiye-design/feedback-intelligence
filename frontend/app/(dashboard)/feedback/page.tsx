import Link from "next/link";

import { FeedEmpty } from "@/components/feed-empty";
import { FeedbackFilters } from "@/components/feedback-filters";
import { FeedbackTable } from "@/components/feedback-table";
import { Pagination } from "@/components/pagination";
import { BackendError, Card, PageHeader } from "@/components/ui";
import { api, safeRequest } from "@/lib/api";

export const dynamic = "force-dynamic";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

function single(value: string | string[] | undefined): string | undefined {
  if (Array.isArray(value)) return value[0];
  return value ?? undefined;
}

export default async function FeedbackPage({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const title = single(params.title);
  const body = single(params.body);
  const state = single(params.state);
  const source = single(params.source);
  const label = single(params.label);
  const analysisStatus = single(params.analysis_status);
  const page = Math.max(Number(single(params.page) ?? "1") || 1, 1);
  const sort = single(params.sort) ?? "created_desc";

  const [result, runsResult, configResult] = await Promise.all([
    safeRequest(() =>
      api.feedbackList({
        page,
        page_size: 20,
        title,
        body,
        state,
        source,
        label,
        analysis_status: analysisStatus,
        sort,
      }),
    ),
    safeRequest(() => api.analysisRuns(5)),
    safeRequest(() => api.aiConfig()),
  ]);

  const hasFilters = Boolean(title || body || state || source || label || analysisStatus);
  const runs = runsResult.ok ? runsResult.data.items : [];
  const latestRun = runs.find((run) => run.status === "running" || run.status === "queued") ?? runs[0] ?? null;
  const batchLimit = configResult.ok ? configResult.data.batch_limit : 20;

  return (
    <>
      <PageHeader
        title="用户反馈"
        description="检索、筛选原始用户反馈，并对单条或批量反馈发起 AI 分析。"
        actions={
          <Link
            href="/import"
            className="inline-flex items-center rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-[12.5px] font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            导入反馈
          </Link>
        }
      />

      {!result.ok ? <BackendError message={result.error} /> : null}

      {result.ok ? (
        <Card>
          <FeedbackFilters
            states={result.data.facets.states}
            sources={result.data.facets.sources}
            labels={result.data.facets.labels}
          />

          {result.data.pagination.total === 0 ? (
            <FeedEmpty filtered={hasFilters} />
          ) : (
            <>
              <FeedbackTable
                items={result.data.items}
                latestRun={latestRun}
                batchLimit={batchLimit}
              />
              <Pagination
                page={result.data.pagination.page}
                totalPages={result.data.pagination.total_pages}
                total={result.data.pagination.total}
                pageSize={result.data.pagination.page_size}
              />
            </>
          )}
        </Card>
      ) : null}
    </>
  );
}
