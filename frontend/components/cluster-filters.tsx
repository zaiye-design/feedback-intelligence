"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Search } from "lucide-react";

import type { FacetValue } from "@/lib/types";

const STATUS_OPTIONS = [
  { value: "all", label: "全部状态" },
  { value: "proposed", label: "待审核" },
  { value: "confirmed", label: "已确认" },
  { value: "rejected", label: "已拒绝" },
  { value: "archived", label: "已归档" },
];

const SORT_OPTIONS = [
  { value: "similarity_desc", label: "相似度从高到低" },
  { value: "size_desc", label: "成员数从多到少" },
  { value: "created_desc", label: "最新生成" },
  { value: "name_asc", label: "名称排序" },
];

export function ClusterFilters({
  facets,
  initial,
}: {
  facets: Record<string, FacetValue[]>;
  initial: {
    status: string;
    search: string;
    feedback_type: string;
    min_similarity: string;
    sort: string;
  };
}) {
  const router = useRouter();
  const params = useSearchParams();
  const [search, setSearch] = useState(initial.search);
  const [status, setStatus] = useState(initial.status);
  const [feedbackType, setFeedbackType] = useState(initial.feedback_type);
  const [minSimilarity, setMinSimilarity] = useState(initial.min_similarity);
  const [sort, setSort] = useState(initial.sort);

  function apply() {
    const next = new URLSearchParams(params.toString());
    const values: Record<string, string> = {
      status,
      search,
      feedback_type: feedbackType,
      min_similarity: minSimilarity,
      sort,
    };
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    next.delete("page");
    router.push(`/clusters/candidates?${next.toString()}`);
  }

  function reset() {
    router.push("/clusters/candidates");
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
      <div className="grid gap-3 lg:grid-cols-5">
        <label className="block text-[11.5px] text-slate-500">
          搜索问题名称
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && apply()}
            placeholder="输入聚类名称关键词"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-[12.5px] text-slate-800 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
          />
        </label>
        <label className="block text-[11.5px] text-slate-500">
          聚类状态
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-[12.5px] text-slate-700 focus:border-slate-500 focus:outline-none"
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-[11.5px] text-slate-500">
          问题类型
          <select
            value={feedbackType}
            onChange={(event) => setFeedbackType(event.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-[12.5px] text-slate-700 focus:border-slate-500 focus:outline-none"
          >
            <option value="">全部类型</option>
            {(facets.feedback_types ?? []).map((facet) => (
              <option key={facet.value} value={facet.value}>
                {facet.value}（{facet.count}）
              </option>
            ))}
          </select>
        </label>
        <label className="block text-[11.5px] text-slate-500">
          最低相似度
          <input
            type="number"
            min={0}
            max={1}
            step={0.01}
            value={minSimilarity}
            onChange={(event) => setMinSimilarity(event.target.value)}
            placeholder="0.30"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-[12.5px] text-slate-800 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
          />
        </label>
        <label className="block text-[11.5px] text-slate-500">
          排序
          <select
            value={sort}
            onChange={(event) => setSort(event.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-[12.5px] text-slate-700 focus:border-slate-500 focus:outline-none"
          >
            {SORT_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="mt-3 flex items-center gap-2">
        <button
          type="button"
          onClick={apply}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800"
        >
          <Search size={13} /> 查询
        </button>
        <button
          type="button"
          onClick={reset}
          className="rounded-lg border border-slate-300 px-3.5 py-2 text-[12.5px] text-slate-600 transition-colors hover:bg-slate-50"
        >
          重置
        </button>
        <span className="text-[11.5px] text-slate-400">
          相似度为算法分数，不代表问题相同的概率。
        </span>
      </div>
    </div>
  );
}
