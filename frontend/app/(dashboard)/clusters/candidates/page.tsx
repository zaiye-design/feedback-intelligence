import { ClusterCandidateList } from "@/components/cluster-candidate-list";
import { ClusterFilters } from "@/components/cluster-filters";
import { Pagination } from "@/components/pagination";
import { BackendError, Card, PageHeader } from "@/components/ui";
import { api, safeRequest } from "@/lib/api";

export const dynamic = "force-dynamic";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

function single(value: string | string[] | undefined): string | undefined {
  if (Array.isArray(value)) return value[0];
  return value ?? undefined;
}

export default async function ClusterCandidatesPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  const params = await searchParams;
  const status = single(params.status) ?? "proposed";
  const search = single(params.search);
  const feedbackType = single(params.feedback_type);
  const minSimilarity = single(params.min_similarity);
  const sort = single(params.sort) ?? "similarity_desc";
  const page = Math.max(Number(single(params.page) ?? "1") || 1, 1);

  const result = await safeRequest(() =>
    api.clusterList({
      page,
      page_size: 20,
      status,
      search,
      feedback_type: feedbackType,
      min_similarity: minSimilarity,
      sort,
    }),
  );

  return (
    <>
      <PageHeader
        title="聚类候选"
        description="候选组由算法生成，必须人工确认后才代表成立的问题聚类。相似度是算法分数，不是准确率。"
      />

      {!result.ok ? <BackendError message={result.error} /> : null}

      {result.ok ? (
        <Card>
          <ClusterFilters
            facets={result.data.facets}
            initial={{
              status,
              search: search ?? "",
              feedback_type: feedbackType ?? "",
              min_similarity: minSimilarity ?? "",
              sort,
            }}
          />
          <div className="mt-4">
            <ClusterCandidateList items={result.data.items} />
            <Pagination
              page={result.data.pagination.page}
              totalPages={result.data.pagination.total_pages}
              total={result.data.pagination.total}
              pageSize={result.data.pagination.page_size}
            />
          </div>
        </Card>
      ) : null}
    </>
  );
}
