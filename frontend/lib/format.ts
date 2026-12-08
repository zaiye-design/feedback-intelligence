export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "0";
  return new Intl.NumberFormat("zh-CN").format(value);
}

export function formatFileSize(bytes: number): string {
  if (!bytes) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const STATE_LABELS: Record<string, string> = {
  open: "开放",
  closed: "已关闭",
  unknown: "未知",
};

export function stateLabel(state: string): string {
  return STATE_LABELS[state] ?? state;
}

export function stateBadgeClass(state: string): string {
  if (state === "open") return "bg-emerald-50 text-emerald-700 ring-emerald-600/20";
  if (state === "closed") return "bg-slate-100 text-slate-600 ring-slate-500/20";
  return "bg-amber-50 text-amber-700 ring-amber-600/20";
}

export function batchStatusLabel(status: string): string {
  const map: Record<string, string> = {
    completed: "已完成",
    processing: "进行中",
    failed: "失败",
    pending: "待处理",
  };
  return map[status] ?? status;
}

export function batchStatusClass(status: string): string {
  if (status === "completed") return "bg-emerald-50 text-emerald-700 ring-emerald-600/20";
  if (status === "failed") return "bg-red-50 text-red-700 ring-red-600/20";
  return "bg-amber-50 text-amber-700 ring-amber-600/20";
}
