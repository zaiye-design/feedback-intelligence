/** Labels and badge classes for the Stage 3 clustering module. */

export function clusterStatusLabel(status?: string | null): string {
  switch (status) {
    case "proposed":
      return "待审核";
    case "confirmed":
      return "已确认";
    case "rejected":
      return "已拒绝";
    case "archived":
      return "已归档";
    default:
      return status || "未知";
  }
}

export function clusterStatusClass(status?: string | null): string {
  switch (status) {
    case "proposed":
      return "bg-amber-50 text-amber-700 ring-amber-600/20";
    case "confirmed":
      return "bg-emerald-50 text-emerald-700 ring-emerald-600/20";
    case "rejected":
      return "bg-red-50 text-red-700 ring-red-600/20";
    case "archived":
      return "bg-slate-100 text-slate-500 ring-slate-400/20";
    default:
      return "bg-slate-100 text-slate-600 ring-slate-400/20";
  }
}

export function relationshipLabel(type?: string | null): string {
  switch (type) {
    case "exact_duplicate":
      return "完全重复";
    case "same_problem":
      return "同一问题";
    case "related_problem":
      return "相关问题";
    case "same_feature_area":
      return "同功能领域";
    case "not_same_problem":
      return "不同问题";
    default:
      return type || "未分类";
  }
}

export function relationshipClass(type?: string | null): string {
  switch (type) {
    case "exact_duplicate":
      return "bg-rose-50 text-rose-700 ring-rose-600/20";
    case "same_problem":
      return "bg-emerald-50 text-emerald-700 ring-emerald-600/20";
    case "related_problem":
      return "bg-amber-50 text-amber-700 ring-amber-600/20";
    case "same_feature_area":
      return "bg-sky-50 text-sky-700 ring-sky-600/20";
    case "not_same_problem":
      return "bg-slate-100 text-slate-600 ring-slate-400/20";
    default:
      return "bg-slate-100 text-slate-600 ring-slate-400/20";
  }
}

export function membershipStatusLabel(status?: string | null): string {
  switch (status) {
    case "pending":
      return "待确认";
    case "confirmed":
      return "已确认";
    case "rejected":
      return "已拒绝";
    case "removed":
      return "已移除";
    default:
      return status || "未知";
  }
}

export function clusterRunStatusLabel(status?: string | null): string {
  switch (status) {
    case "queued":
      return "排队中";
    case "running":
      return "运行中";
    case "completed":
      return "已完成";
    case "failed":
      return "失败";
    case "interrupted":
      return "已中断";
    default:
      return status || "未知";
  }
}

export function clusterRunStatusClass(status?: string | null): string {
  switch (status) {
    case "queued":
      return "bg-slate-100 text-slate-600 ring-slate-400/20";
    case "running":
      return "bg-sky-50 text-sky-700 ring-sky-600/20";
    case "completed":
      return "bg-emerald-50 text-emerald-700 ring-emerald-600/20";
    case "failed":
      return "bg-red-50 text-red-700 ring-red-600/20";
    case "interrupted":
      return "bg-amber-50 text-amber-700 ring-amber-600/20";
    default:
      return "bg-slate-100 text-slate-600 ring-slate-400/20";
  }
}

export function generationMethodLabel(method?: string | null): string {
  switch (method) {
    case "algorithmic":
      return "算法生成";
    case "manual_split":
      return "人工拆分";
    case "manual_merge":
      return "人工合并";
    case "manual":
      return "人工创建";
    default:
      return method || "算法生成";
  }
}

export function clusterActionLabel(action?: string | null): string {
  switch (action) {
    case "created":
      return "生成候选";
    case "confirm":
      return "确认聚类";
    case "reject":
      return "拒绝聚类";
    case "archive":
      return "归档";
    case "rename":
      return "修改名称/摘要";
    case "merge_in":
      return "合并入本组";
    case "merge_out":
      return "被合并到其他组";
    case "split_out":
      return "拆出成员";
    case "split_in":
      return "由拆分产生";
    case "add_member":
      return "添加成员";
    case "remove_member":
      return "移除成员";
    case "move_in":
      return "成员移入";
    case "move_out":
      return "成员移出";
    case "auto_archive":
      return "自动归档";
    default:
      return action || "操作";
  }
}

export function similarityText(score?: number | null): string {
  if (score === null || score === undefined) return "—";
  return score.toFixed(2);
}
