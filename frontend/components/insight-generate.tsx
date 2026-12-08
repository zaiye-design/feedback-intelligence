"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Sparkles } from "lucide-react";

import { clientApi, ClientApiError } from "@/lib/client-api";

export function InsightGenerateButton({
  variant = "primary",
  force = false,
}: {
  variant?: "primary" | "subtle";
  force?: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await clientApi.generateInsights(force);
      startTransition(() => router.refresh());
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : "生成失败，请稍后重试");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={run}
        disabled={busy || pending}
        className={
          variant === "primary"
            ? "inline-flex h-9 items-center gap-1.5 rounded-md bg-slate-900 px-3.5 text-[13px] font-medium text-white hover:bg-slate-800 disabled:opacity-60"
            : "inline-flex h-9 items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-[13px] text-slate-700 hover:bg-slate-50 disabled:opacity-60"
        }
      >
        {busy || pending ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
        {busy || pending ? "生成中…" : force ? "重新生成洞察" : "生成产品洞察"}
      </button>
      {error && <span className="max-w-[240px] text-right text-[11px] text-red-600">{error}</span>}
    </div>
  );
}
