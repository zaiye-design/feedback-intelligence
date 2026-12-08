"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Search } from "lucide-react";

import { NATURE_LABELS } from "@/lib/evaluation-format";

const TYPES = ["Bug", "功能需求", "性能问题", "交互问题", "兼容性问题", "其他"];

export function EvaluationFilters({ promptVersions }: { promptVersions: string[] }) {
  const router = useRouter();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [issue, setIssue] = useState(params.get("issue_number") ?? "");
  const [type, setType] = useState(params.get("feedback_type") ?? "");
  const [badcase, setBadcase] = useState(params.get("badcase") ?? "");
  const [version, setVersion] = useState(params.get("prompt_version") ?? "");
  const [sort, setSort] = useState(params.get("sort") ?? "updated_desc");

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const next = new URLSearchParams();
    if (status) next.set("status", status);
    if (issue.trim()) next.set("issue_number", issue.trim());
    if (type) next.set("feedback_type", type);
    if (badcase) next.set("badcase", badcase);
    if (version) next.set("prompt_version", version);
    if (sort !== "updated_desc") next.set("sort", sort);
    router.push(`/evaluations${next.toString() ? `?${next.toString()}` : ""}`);
  }

  function reset() {
    setStatus("");
    setIssue("");
    setType("");
    setBadcase("");
    setVersion("");
    setSort("updated_desc");
    router.push("/evaluations");
  }

  const selectClass =
    "h-9 w-full rounded-md border border-slate-200 bg-white px-2.5 text-[12.5px] text-slate-700 focus:border-slate-400 focus:outline-none";
  const labelClass = "mb-1.5 block text-[12px] text-slate-500";

  return (
    <form onSubmit={submit} className="grid grid-cols-2 gap-3 px-5 py-4 lg:grid-cols-7">
      <div>
        <label className={labelClass} htmlFor="eval-status">审核状态</label>
        <select id="eval-status" className={selectClass} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">全部状态</option>
          <option value="pending_review">待审核</option>
          <option value="reviewed">已审核</option>
          <option value="needs_recheck">需复核</option>
        </select>
      </div>
      <div>
        <label className={labelClass} htmlFor="eval-issue">Issue 编号</label>
        <input
          id="eval-issue"
          value={issue}
          onChange={(e) => setIssue(e.target.value)}
          inputMode="numeric"
          placeholder="如 25919"
          className="h-9 w-full rounded-md border border-slate-200 bg-white px-2.5 text-[12.5px] text-slate-700 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none"
        />
      </div>
      <div>
        <label className={labelClass} htmlFor="eval-type">问题类型</label>
        <select id="eval-type" className={selectClass} value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">全部类型</option>
          {TYPES.map((value) => (
            <option key={value} value={value}>{value}</option>
          ))}
        </select>
      </div>
      <div>
        <label className={labelClass} htmlFor="eval-badcase">Badcase</label>
        <select id="eval-badcase" className={selectClass} value={badcase} onChange={(e) => setBadcase(e.target.value)}>
          <option value="">全部</option>
          <option value="true">仅 Badcase</option>
          <option value="false">非 Badcase</option>
        </select>
      </div>
      <div>
        <label className={labelClass} htmlFor="eval-version">Prompt 版本</label>
        <select id="eval-version" className={selectClass} value={version} onChange={(e) => setVersion(e.target.value)}>
          <option value="">全部版本</option>
          {promptVersions.map((value) => (
            <option key={value} value={value}>{value}</option>
          ))}
        </select>
      </div>
      <div>
        <label className={labelClass} htmlFor="eval-sort">排序</label>
        <select id="eval-sort" className={selectClass} value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="updated_desc">最近更新</option>
          <option value="updated_asc">最早更新</option>
        </select>
      </div>
      <div className="flex items-end gap-2">
        <button
          type="submit"
          className="inline-flex h-9 items-center gap-1.5 rounded-md bg-slate-900 px-3.5 text-[12.5px] font-medium text-white hover:bg-slate-800"
        >
          <Search size={14} />
          查询
        </button>
        <button
          type="button"
          onClick={reset}
          className="inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-[12.5px] text-slate-600 hover:bg-slate-50"
        >
          重置
        </button>
      </div>
    </form>
  );
}

export const NATURE_OPTIONS = Object.entries(NATURE_LABELS).map(([value, label]) => ({ value, label }));
