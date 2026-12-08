import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { Inbox } from "lucide-react";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex items-start justify-between gap-6">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight text-slate-900">{title}</h1>
        {description ? (
          <p className="mt-1 text-[13px] leading-6 text-slate-500">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="shrink-0">{actions}</div> : null}
    </div>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-xl border border-slate-200 bg-white shadow-card ${className}`}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
      <div>
        <h2 className="text-[14px] font-semibold text-slate-900">{title}</h2>
        {description ? <p className="mt-0.5 text-[12px] text-slate-500">{description}</p> : null}
      </div>
      {action}
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
}: {
  label: string;
  value: string;
  hint?: string;
  icon: LucideIcon;
}) {
  return (
    <Card className="px-5 py-4">
      <div className="flex items-center justify-between">
        <span className="text-[12.5px] text-slate-500">{label}</span>
        <Icon size={16} strokeWidth={1.8} className="text-slate-400" />
      </div>
      <div className="mt-2 text-[26px] font-semibold leading-8 tracking-tight text-slate-900">
        {value}
      </div>
      {hint ? <div className="mt-1 text-[11.5px] text-slate-400">{hint}</div> : null}
    </Card>
  );
}

export function EmptyState({
  title,
  description,
  actionHref,
  actionLabel,
  icon: Icon = Inbox,
}: {
  title: string;
  description: string;
  actionHref?: string;
  actionLabel?: string;
  icon?: LucideIcon;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-slate-100">
        <Icon size={20} strokeWidth={1.7} className="text-slate-400" />
      </div>
      <h3 className="mt-3 text-[14px] font-medium text-slate-900">{title}</h3>
      <p className="mt-1 max-w-md text-[12.5px] leading-6 text-slate-500">{description}</p>
      {actionHref && actionLabel ? (
        <Link
          href={actionHref}
          className="mt-4 inline-flex items-center rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white transition-colors hover:bg-slate-800"
        >
          {actionLabel}
        </Link>
      ) : null}
    </div>
  );
}

export function BackendError({ message }: { message: string }) {
  return (
    <Card className="border-red-200 bg-red-50/40 px-5 py-4">
      <div className="text-[13px] font-medium text-red-800">数据加载失败</div>
      <p className="mt-1 text-[12.5px] leading-6 text-red-700">{message}</p>
      <p className="mt-2 text-[11.5px] text-red-600/80">
        请确认后端服务已启动：uvicorn app.main:app --port 8103
      </p>
    </Card>
  );
}

export function StateBadge({ state, label }: { state: string; label: string }) {
  const cls =
    state === "open"
      ? "bg-emerald-50 text-emerald-700 ring-emerald-600/20"
      : state === "closed"
        ? "bg-slate-100 text-slate-600 ring-slate-500/20"
        : "bg-amber-50 text-amber-700 ring-amber-600/20";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset ${cls}`}
    >
      {label}
    </span>
  );
}

export function Tag({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "info" | "warning" | "danger" | "success";
}) {
  const tones: Record<string, string> = {
    neutral: "bg-slate-100 text-slate-600",
    info: "bg-blue-50 text-blue-700",
    warning: "bg-amber-50 text-amber-700",
    danger: "bg-rose-50 text-rose-700",
    success: "bg-emerald-50 text-emerald-700",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] ${tones[tone]}`}
    >
      {children}
    </span>
  );
}
