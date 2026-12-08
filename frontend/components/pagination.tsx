"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

function buildHref(pathname: string, searchParams: URLSearchParams, page: number) {
  const next = new URLSearchParams(searchParams.toString());
  next.set("page", String(page));
  return `${pathname}?${next.toString()}`;
}

export function Pagination({
  page,
  totalPages,
  total,
  pageSize,
}: {
  page: number;
  totalPages: number;
  total: number;
  pageSize: number;
}) {
  const pathname = usePathname();
  const searchParams = useSearchParams();

  if (total === 0) return null;

  const start = (page - 1) * pageSize + 1;
  const end = Math.min(page * pageSize, total);
  const windowStart = Math.max(1, Math.min(page - 2, totalPages - 4));
  const windowEnd = Math.min(totalPages, windowStart + 4);
  const pages: number[] = [];
  for (let p = windowStart; p <= windowEnd; p += 1) pages.push(p);

  const baseClass =
    "inline-flex h-8 min-w-8 items-center justify-center rounded-md border px-2 text-[12.5px] transition-colors";
  const enabled = "border-slate-200 bg-white text-slate-600 hover:bg-slate-50";
  const disabled = "border-slate-100 bg-slate-50 text-slate-300 pointer-events-none";

  return (
    <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3">
      <div className="text-[12px] text-slate-500">
        第 {start}–{end} 条，共 {total} 条
      </div>
      <div className="flex items-center gap-1.5">
        <Link
          href={buildHref(pathname, new URLSearchParams(searchParams.toString()), page - 1)}
          aria-label="上一页"
          className={`${baseClass} ${page > 1 ? enabled : disabled}`}
          aria-disabled={page <= 1}
        >
          上一页
        </Link>
        {pages.map((p) => (
          <Link
            key={p}
            href={buildHref(pathname, new URLSearchParams(searchParams.toString()), p)}
            aria-current={p === page ? "page" : undefined}
            className={
              p === page
                ? "inline-flex h-8 min-w-8 items-center justify-center rounded-md border border-slate-900 bg-slate-900 px-2 text-[12.5px] text-white"
                : `${baseClass} ${enabled}`
            }
          >
            {p}
          </Link>
        ))}
        <Link
          href={buildHref(pathname, new URLSearchParams(searchParams.toString()), page + 1)}
          aria-label="下一页"
          className={`${baseClass} ${page < totalPages ? enabled : disabled}`}
          aria-disabled={page >= totalPages}
        >
          下一页
        </Link>
      </div>
    </div>
  );
}
