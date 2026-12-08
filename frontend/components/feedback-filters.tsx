"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, useTransition } from "react";
import { Search, RotateCcw } from "lucide-react";

import type { FacetValue } from "@/lib/types";

export function FeedbackFilters({
  states,
  sources,
  labels,
}: {
  states: FacetValue[];
  sources: FacetValue[];
  labels: FacetValue[];
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [isPending, startTransition] = useTransition();

  const [title, setTitle] = useState(searchParams.get("title") ?? "");
  const [body, setBody] = useState(searchParams.get("body") ?? "");
  const [state, setState] = useState(searchParams.get("state") ?? "");
  const [source, setSource] = useState(searchParams.get("source") ?? "");
  const [label, setLabel] = useState(searchParams.get("label") ?? "");
  const [analysisStatus, setAnalysisStatus] = useState(
    searchParams.get("analysis_status") ?? "",
  );

  function apply(next?: Partial<Record<string, string>>) {
    const params = new URLSearchParams(searchParams.toString());
    const values: Record<string, string> = {
      title,
      body,
      state,
      source,
      label,
      analysis_status: analysisStatus,
      ...next,
    };
    for (const [key, value] of Object.entries(values)) {
      if (value) params.set(key, value);
      else params.delete(key);
    }
    params.delete("page");
    const query = params.toString();
    startTransition(() => router.push(query ? `/feedback?${query}` : "/feedback"));
  }

  function reset() {
    setTitle("");
    setBody("");
    setState("");
    setSource("");
    setLabel("");
    setAnalysisStatus("");
    startTransition(() => router.push("/feedback"));
  }

  const inputClass =
    "h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-[12.5px] text-slate-700 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-200";
  const selectClass =
    "h-9 w-full appearance-none rounded-lg border border-slate-200 bg-white px-3 text-[12.5px] text-slate-700 focus:border-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-200";

  return (
    <form
      className="border-b border-slate-100 px-5 py-4"
      onSubmit={(event) => {
        event.preventDefault();
        apply();
      }}
      role="search"
      aria-label="反馈筛选"
    >
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        <div>
          <label className="mb-1 block text-[11.5px] text-slate-500" htmlFor="filter-title">
            标题搜索
          </label>
          <input
            id="filter-title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="输入标题关键词"
            className={inputClass}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11.5px] text-slate-500" htmlFor="filter-body">
            正文搜索
          </label>
          <input
            id="filter-body"
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="输入正文关键词"
            className={inputClass}
          />
        </div>
        <div>
          <label className="mb-1 block text-[11.5px] text-slate-500" htmlFor="filter-state">
            状态
          </label>
          <select
            id="filter-state"
            value={state}
            onChange={(e) => {
              setState(e.target.value);
              apply({ state: e.target.value });
            }}
            className={selectClass}
          >
            <option value="">全部状态</option>
            {states.map((item) => (
              <option key={item.value} value={item.value}>
                {item.value === "open" ? "开放" : item.value === "closed" ? "已关闭" : item.value}（
                {item.count}）
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-[11.5px] text-slate-500" htmlFor="filter-source">
            来源
          </label>
          <select
            id="filter-source"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              apply({ source: e.target.value });
            }}
            className={selectClass}
          >
            <option value="">全部来源</option>
            {sources.map((item) => (
              <option key={item.value} value={item.value}>
                {item.value}（{item.count}）
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-[11.5px] text-slate-500" htmlFor="filter-analysis">
            AI 分析状态
          </label>
          <select
            id="filter-analysis"
            value={analysisStatus}
            onChange={(e) => {
              setAnalysisStatus(e.target.value);
              apply({ analysis_status: e.target.value });
            }}
            className={selectClass}
          >
            <option value="">全部 AI 状态</option>
            <option value="none">未分析</option>
            <option value="analyzed">已分析</option>
            <option value="running">分析中</option>
            <option value="failed">分析失败</option>
            <option value="pending">待审核</option>
            <option value="confirmed">已确认</option>
            <option value="modified">已修改</option>
            <option value="rejected">已拒绝</option>
            <option value="needs_recheck">需复核</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-[11.5px] text-slate-500" htmlFor="filter-label">
            标签
          </label>
          <select
            id="filter-label"
            value={label}
            onChange={(e) => {
              setLabel(e.target.value);
              apply({ label: e.target.value });
            }}
            className={selectClass}
          >
            <option value="">全部标签</option>
            {labels.map((item) => (
              <option key={item.value} value={item.value}>
                {item.value}（{item.count}）
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-2">
        <button
          type="submit"
          disabled={isPending}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800 disabled:opacity-60"
        >
          <Search size={14} />
          {isPending ? "查询中…" : "查询"}
        </button>
        <button
          type="button"
          onClick={reset}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-[12.5px] text-slate-600 transition-colors hover:bg-slate-50"
        >
          <RotateCcw size={13} />
          重置
        </button>
        <span className="ml-1 text-[11.5px] text-slate-400">
          支持中英文关键词；标题与正文可分别检索
        </span>
      </div>
    </form>
  );
}
