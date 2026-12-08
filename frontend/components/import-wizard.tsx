"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Loader2,
  RotateCcw,
  UploadCloud,
  XCircle,
} from "lucide-react";

import type { CommitResponse, PreviewResponse } from "@/lib/types";
import { formatDateTime, formatFileSize } from "@/lib/format";

const FIELD_LABELS: Record<string, string> = {
  issue_number: "Issue 编号",
  title: "标题",
  body: "正文",
  state: "状态",
  author: "作者",
  labels: "标签",
  comment_count: "评论数",
  created_at: "创建时间",
  updated_at: "更新时间",
  url: "链接",
  repository: "仓库",
  source_name: "来源",
};

type Phase = "idle" | "previewing" | "preview" | "committing" | "done";

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return body?.error?.message ?? `请求失败（HTTP ${response.status}）`;
  } catch {
    return `请求失败（HTTP ${response.status}）`;
  }
}

export function ImportWizard() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);

  const [phase, setPhase] = useState<Phase>("idle");
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [sourceName, setSourceName] = useState("Cherry Studio");
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [result, setResult] = useState<CommitResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [skipInvalid, setSkipInvalid] = useState(true);
  const [showWarnings, setShowWarnings] = useState(false);

  function reset() {
    setPhase("idle");
    setFile(null);
    setPreview(null);
    setResult(null);
    setError(null);
    setShowWarnings(false);
    if (inputRef.current) inputRef.current.value = "";
  }

  async function handleFile(selected: File) {
    setError(null);
    setResult(null);
    setFile(selected);
    setPhase("previewing");
    const form = new FormData();
    form.append("file", selected);
    if (sourceName.trim()) form.append("source_name", sourceName.trim());
    try {
      const response = await fetch("/api/import/preview", { method: "POST", body: form });
      if (!response.ok) {
        setError(await readError(response));
        setPhase("idle");
        return;
      }
      const data = (await response.json()) as PreviewResponse;
      setPreview(data);
      setPhase("preview");
    } catch {
      setError("无法连接后端服务，请确认 API 已启动");
      setPhase("idle");
    }
  }

  async function commit() {
    if (!preview) return;
    setPhase("committing");
    setError(null);
    try {
      const response = await fetch("/api/import/commit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preview_id: preview.preview_id,
          source_name: sourceName.trim() || null,
          skip_invalid: skipInvalid,
          skip_duplicates: true,
        }),
      });
      if (!response.ok) {
        setError(await readError(response));
        setPhase("preview");
        return;
      }
      const data = (await response.json()) as CommitResponse;
      setResult(data);
      setPhase("done");
      router.refresh();
    } catch {
      setError("导入请求失败，请稍后重试");
      setPhase("preview");
    }
  }

  const busy = phase === "previewing" || phase === "committing";

  return (
    <div className="space-y-5">
      <ol className="flex items-center gap-3 text-[12px] text-slate-400">
        {["上传 CSV", "校验与预览", "确认导入"].map((label, index) => {
          const activeIndex =
            phase === "idle" || phase === "previewing"
              ? 0
              : phase === "preview" || phase === "committing"
                ? 1
                : 2;
          const done = index < activeIndex || phase === "done";
          const active = index === activeIndex && phase !== "done";
          return (
            <li key={label} className="flex items-center gap-2">
              <span
                className={[
                  "flex h-5 w-5 items-center justify-center rounded-full text-[10.5px] font-medium",
                  done
                    ? "bg-emerald-100 text-emerald-700"
                    : active
                      ? "bg-slate-900 text-white"
                      : "bg-slate-100 text-slate-400",
                ].join(" ")}
              >
                {done ? "✓" : index + 1}
              </span>
              <span className={active || done ? "text-slate-700" : ""}>{label}</span>
              {index < 2 ? <span className="h-px w-8 bg-slate-200" /> : null}
            </li>
          );
        })}
      </ol>

      {error ? (
        <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-[12.5px] text-red-700">
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {phase === "idle" || phase === "previewing" ? (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
          <div className="mb-4 flex items-end gap-3">
            <div className="w-64">
              <label htmlFor="source-name" className="mb-1 block text-[11.5px] text-slate-500">
                数据来源名称
              </label>
              <input
                id="source-name"
                value={sourceName}
                onChange={(e) => setSourceName(e.target.value)}
                className="h-9 w-full rounded-lg border border-slate-200 px-3 text-[12.5px] text-slate-700 focus:border-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-200"
              />
            </div>
            <p className="pb-2 text-[11.5px] text-slate-400">
              仅支持 .csv 文件，建议使用 UTF-8 编码导出
            </p>
          </div>

          <div
            role="button"
            tabIndex={0}
            aria-label="上传 CSV 文件"
            onClick={() => inputRef.current?.click()}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
            }}
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              const dropped = event.dataTransfer.files?.[0];
              if (dropped) handleFile(dropped);
            }}
            className={[
              "flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-6 py-12 text-center transition-colors",
              dragging
                ? "border-slate-400 bg-slate-50"
                : "border-slate-300 bg-slate-50/60 hover:bg-slate-50",
            ].join(" ")}
          >
            {phase === "previewing" ? (
              <Loader2 size={24} className="animate-spin text-slate-400" />
            ) : (
              <UploadCloud size={24} className="text-slate-400" />
            )}
            <p className="mt-3 text-[13px] font-medium text-slate-700">
              {phase === "previewing" ? "正在解析文件…" : "点击选择或拖拽 CSV 文件到此处"}
            </p>
            <p className="mt-1 text-[11.5px] text-slate-400">
              支持 UTF-8 / UTF-8 BOM / GB18030，单个文件不超过 20 MB
            </p>
            {file ? <p className="mt-2 text-[11.5px] text-slate-500">{file.name}</p> : null}
          </div>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(event) => {
              const selected = event.target.files?.[0];
              if (selected) handleFile(selected);
            }}
          />
        </div>
      ) : null}

      {phase === "preview" || phase === "committing" ? (
        preview ? (
          <>
            <div className="rounded-xl border border-slate-200 bg-white shadow-card">
              <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
                <div className="flex items-start gap-2.5">
                  <FileText size={17} className="mt-0.5 text-slate-400" />
                  <div>
                    <div className="text-[13px] font-medium text-slate-800">{preview.filename}</div>
                    <div className="mt-0.5 text-[11.5px] text-slate-400">
                      {formatFileSize(preview.file_size)} · 编码 {preview.encoding} · 分隔符“
                      {preview.delimiter}” · 校验值 {preview.file_checksum.slice(0, 10)}…
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={reset}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-[12px] text-slate-600 hover:bg-slate-50"
                >
                  <RotateCcw size={13} />
                  重新选择
                </button>
              </div>

              <div className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-4">
                {[
                  { label: "总行数", value: preview.summary.total_rows, tone: "text-slate-900" },
                  { label: "可导入", value: preview.summary.valid_rows, tone: "text-emerald-600" },
                  { label: "重复", value: preview.summary.duplicate_rows, tone: "text-amber-600" },
                  { label: "异常", value: preview.summary.invalid_rows, tone: "text-red-600" },
                ].map((item) => (
                  <div key={item.label} className="bg-white px-5 py-3">
                    <div className="text-[11.5px] text-slate-500">{item.label}</div>
                    <div className={`mt-0.5 text-[20px] font-semibold tabular-nums ${item.tone}`}>
                      {item.value}
                    </div>
                  </div>
                ))}
              </div>

              <div className="border-t border-slate-100 px-5 py-4">
                <div className="mb-2 text-[12px] font-medium text-slate-700">字段识别结果</div>
                <div className="flex flex-wrap gap-1.5">
                  {preview.columns.map((column) => (
                    <span
                      key={column.key}
                      className={[
                        "inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11.5px] ring-1 ring-inset",
                        column.header
                          ? "bg-slate-50 text-slate-600 ring-slate-200"
                          : column.required
                            ? "bg-red-50 text-red-700 ring-red-200"
                            : "bg-slate-50 text-slate-400 ring-slate-200",
                      ].join(" ")}
                    >
                      {FIELD_LABELS[column.key] ?? column.key}
                      {column.required ? <span className="text-red-500">*</span> : null}
                      <span className="text-slate-400">
                        {column.header ? `← ${column.header}` : "未提供"}
                      </span>
                    </span>
                  ))}
                </div>
                {preview.missing_required.length > 0 ? (
                  <p className="mt-2 text-[12px] text-red-600">
                    缺少必需字段：
                    {preview.missing_required.map((f) => FIELD_LABELS[f] ?? f).join("、")}
                  </p>
                ) : null}
                {preview.unknown_headers.length > 0 ? (
                  <p className="mt-1.5 text-[11.5px] text-slate-400">
                    未识别的列：{preview.unknown_headers.join("、")}
                  </p>
                ) : null}
              </div>
            </div>

            {preview.errors.length > 0 ? (
              <div className="rounded-xl border border-red-200 bg-white shadow-card">
                <div className="flex items-center gap-2 border-b border-red-100 px-5 py-3">
                  <XCircle size={15} className="text-red-500" />
                  <span className="text-[12.5px] font-medium text-red-700">
                    {preview.summary.invalid_rows} 行异常数据
                  </span>
                  <span className="text-[11.5px] text-red-500/80">（导入时将跳过这些行）</span>
                </div>
                <ul className="max-h-56 divide-y divide-slate-100 overflow-auto">
                  {preview.errors.map((issue) => (
                    <li key={issue.row_number} className="flex gap-3 px-5 py-2.5 text-[12px]">
                      <span className="w-16 shrink-0 tabular-nums text-slate-400">
                        第 {issue.row_number} 行
                      </span>
                      <span className="text-red-600">{issue.messages.join("；")}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {preview.warnings.length > 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white shadow-card">
                <button
                  type="button"
                  onClick={() => setShowWarnings((v) => !v)}
                  className="flex w-full items-center justify-between px-5 py-3 text-left"
                >
                  <span className="flex items-center gap-2 text-[12.5px] text-slate-700">
                    <AlertCircle size={15} className="text-amber-500" />
                    {preview.summary.warning_rows} 行存在可自动处理的提示
                  </span>
                  <span className="text-[11.5px] text-slate-400">
                    {showWarnings ? "收起" : "展开"}
                  </span>
                </button>
                {showWarnings ? (
                  <ul className="max-h-56 divide-y divide-slate-100 overflow-auto border-t border-slate-100">
                    {preview.warnings.map((issue) => (
                      <li key={issue.row_number} className="flex gap-3 px-5 py-2.5 text-[12px]">
                        <span className="w-16 shrink-0 tabular-nums text-slate-400">
                          第 {issue.row_number} 行
                        </span>
                        <span className="text-slate-600">{issue.messages.join("；")}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}

            <div className="rounded-xl border border-slate-200 bg-white shadow-card">
              <div className="border-b border-slate-100 px-5 py-3 text-[12.5px] font-medium text-slate-700">
                数据预览（前 {preview.rows.length} 行）
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[820px] text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wide text-slate-400">
                      <th className="px-5 py-2 font-medium">行号</th>
                      <th className="px-3 py-2 font-medium">状态</th>
                      <th className="px-3 py-2 font-medium">Issue</th>
                      <th className="px-3 py-2 font-medium">标题</th>
                      <th className="px-3 py-2 font-medium">作者</th>
                      <th className="px-3 py-2 font-medium">标签</th>
                      <th className="px-3 py-2 font-medium">评论</th>
                      <th className="px-3 py-2 font-medium">正文长度</th>
                      <th className="px-5 py-2 font-medium">创建时间</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {preview.rows.map((row) => (
                      <tr key={row.row_number} className={row.status === "invalid" ? "bg-red-50/40" : ""}>
                        <td className="px-5 py-2.5 tabular-nums text-slate-400">{row.row_number}</td>
                        <td className="px-3 py-2.5">
                          <span
                            className={[
                              "inline-flex rounded-full px-1.5 py-0.5 text-[10.5px] font-medium",
                              row.status === "valid"
                                ? "bg-emerald-50 text-emerald-700"
                                : row.status === "duplicate"
                                  ? "bg-amber-50 text-amber-700"
                                  : "bg-red-50 text-red-700",
                            ].join(" ")}
                          >
                            {row.status === "valid" ? "可导入" : row.status === "duplicate" ? "重复" : "异常"}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-slate-600">
                          {row.issue_number ?? "—"}
                        </td>
                        <td className="max-w-[280px] truncate px-3 py-2.5 text-slate-700">
                          {row.title}
                        </td>
                        <td className="px-3 py-2.5 text-slate-600">{row.author ?? "—"}</td>
                        <td className="max-w-[160px] truncate px-3 py-2.5 text-slate-500">
                          {row.labels.length ? row.labels.join("、") : "—"}
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-slate-600">
                          {row.comment_count}
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-slate-500">
                          {row.body_length}
                        </td>
                        <td className="px-5 py-2.5 text-slate-500">
                          {formatDateTime(row.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-5 py-4 shadow-card">
              <label className="flex items-center gap-2 text-[12.5px] text-slate-600">
                <input
                  type="checkbox"
                  checked={skipInvalid}
                  onChange={(e) => setSkipInvalid(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-400"
                />
                跳过异常行（未勾选时存在异常行将中止导入）
              </label>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={reset}
                  disabled={phase === "committing"}
                  className="h-9 rounded-lg border border-slate-200 px-3.5 text-[12.5px] text-slate-600 hover:bg-slate-50 disabled:opacity-50"
                >
                  取消
                </button>
                <button
                  type="button"
                  onClick={commit}
                  disabled={!preview.can_commit || phase === "committing"}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-slate-900 px-4 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {phase === "committing" ? (
                    <>
                      <Loader2 size={14} className="animate-spin" />
                      导入中…
                    </>
                  ) : (
                    <>
                      确认导入 {preview.summary.valid_rows} 条
                    </>
                  )}
                </button>
              </div>
            </div>
          </>
        ) : null
      ) : null}

      {phase === "done" && result ? (
        <div className="rounded-xl border border-slate-200 bg-white shadow-card">
          <div className="flex items-start gap-3 px-5 py-4">
            <CheckCircle2 size={22} className="mt-0.5 text-emerald-500" />
            <div>
              <h3 className="text-[14px] font-semibold text-slate-900">导入完成</h3>
              <p className="mt-1 text-[12.5px] text-slate-600">{result.message}</p>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-px border-y border-slate-100 bg-slate-100">
            {[
              { label: "成功导入", value: result.imported, tone: "text-emerald-600" },
              { label: "跳过（重复）", value: result.skipped, tone: "text-amber-600" },
              { label: "失败（异常）", value: result.failed, tone: "text-red-600" },
            ].map((item) => (
              <div key={item.label} className="bg-white px-5 py-4 text-center">
                <div className="text-[11.5px] text-slate-500">{item.label}</div>
                <div className={`mt-1 text-[24px] font-semibold tabular-nums ${item.tone}`}>
                  {item.value}
                </div>
              </div>
            ))}
          </div>
          <div className="flex items-center justify-between px-5 py-3.5">
            <span className="text-[11.5px] text-slate-400">
              批次 #{result.batch.id} · {result.batch.filename} · 共 {result.batch.total_rows} 行
            </span>
            <div className="flex items-center gap-2">
              <a
                href={`/feedback`}
                className="inline-flex h-8 items-center rounded-lg border border-slate-200 px-3 text-[12px] text-slate-600 hover:bg-slate-50"
              >
                查看反馈列表
              </a>
              <button
                type="button"
                onClick={reset}
                className="inline-flex h-8 items-center rounded-lg bg-slate-900 px-3 text-[12px] font-medium text-white hover:bg-slate-800"
              >
                继续导入
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
