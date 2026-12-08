/** Browser-side API helper. Requests go through the Next.js /api rewrite. */

import type {
  AnalysisDetail,
  AnalysisHistoryResponse,
  AnalysisRunDetail,
  ClusterDetail,
  ClusterEvent,
  ClusterRunCreateResponse,
  ClusterRunDetail,
  AIConfig,
  AIConfigTestResult,
  AIConfigUpdatePayload,
  EvaluationCaseDetail,
  AutoEvalResult,
  AutoEvalRun,
  AutoEvalStats,
  CalibrationBatch,
  CalibrationBatchList,
  CalibrationResult,
  CalibrationStats,
} from "./types";

export class ClientApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(message: string, status: number, code = "request_failed", details?: unknown) {
    super(message);
    this.name = "ClientApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ClientApiError("无法连接后端服务，请稍后重试", 0, "backend_unreachable");
  }

  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`;
    let code = "request_failed";
    let details: unknown;
    try {
      const body = await response.json();
      message = body?.error?.message ?? message;
      code = body?.error?.code ?? code;
      details = body?.error?.details;
    } catch {
      /* non-JSON error body */
    }
    throw new ClientApiError(message, response.status, code, details);
  }
  return (await response.json()) as T;
}

export const clientApi = {
  config: () => request<AIConfig>("/ai/config"),
  generateInsights: (force = false) =>
    request<{ id: number; reused: boolean }>(`/insights/generate?force=${force ? "true" : "false"}`, {
      method: "POST",
    }),
  saveConfig: (payload: AIConfigUpdatePayload) =>
    request<AIConfig>("/ai/config", { method: "PUT", body: JSON.stringify(payload) }),
  clearConfig: () => request<AIConfig>("/ai/config", { method: "DELETE" }),
  saveEvaluation: (caseId: number | string, payload: Record<string, unknown>) =>
    request<EvaluationCaseDetail>(`/evaluations/cases/${caseId}/evaluation`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  syncEvaluationCases: (feedbackIds?: number[]) =>
    request<{ created: number; existing: number; total: number }>("/evaluations/cases/sync", {
      method: "POST",
      body: JSON.stringify(feedbackIds ? { feedback_ids: feedbackIds } : {}),
    }),
  testConnection: () => request<AIConfigTestResult>("/ai/test-connection", { method: "POST" }),
  analyze: (feedbackId: number) =>
    request<AnalysisRunDetail>(`/feedback/${feedbackId}/analyze`, { method: "POST" }),
  batchAnalyze: (feedbackIds: number[]) =>
    request<AnalysisRunDetail>("/analysis/runs", {
      method: "POST",
      body: JSON.stringify({ feedback_ids: feedbackIds }),
    }),
  run: (runId: number) => request<AnalysisRunDetail>(`/analysis/runs/${runId}`),
  retryRun: (runId: number) =>
    request<AnalysisRunDetail>(`/analysis/runs/${runId}/retry`, { method: "POST" }),
  latest: (feedbackId: number) => request<AnalysisDetail>(`/feedback/${feedbackId}/analysis`),
  history: (feedbackId: number) =>
    request<AnalysisHistoryResponse>(`/feedback/${feedbackId}/analyses`),
  analysis: (analysisId: number | string) => request<AnalysisDetail>(`/analyses/${analysisId}`),
  review: (
    analysisId: number,
    payload: { action: string; reviewed_result?: unknown; note?: string | null },
  ) =>
    request<AnalysisDetail>(`/analyses/${analysisId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createClusterRun: (payload: {
    threshold?: number;
    min_cluster_size?: number;
    archive_existing?: boolean;
    idempotency_key?: string;
  }) =>
    request<ClusterRunCreateResponse>("/clusters/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  clusterRun: (runId: number) => request<ClusterRunDetail>(`/clusters/runs/${runId}`),
  reviewCluster: (
    clusterId: number,
    payload: { action: "confirm" | "reject" | "archive"; reason?: string | null },
  ) =>
    request<ClusterDetail>(`/clusters/${clusterId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateCluster: (
    clusterId: number,
    payload: { name?: string; summary?: string | null },
  ) =>
    request<ClusterDetail>(`/clusters/${clusterId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  mergeClusters: (payload: {
    source_ids: number[];
    target_id: number;
    name?: string;
    summary?: string;
    reason?: string;
  }) =>
    request<ClusterDetail>("/clusters/merge", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  splitCluster: (
    clusterId: number,
    payload: { membership_ids: number[]; name?: string; summary?: string; reason?: string },
  ) =>
    request<ClusterDetail>(`/clusters/${clusterId}/split`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  removeMember: (clusterId: number, membershipId: number) =>
    request<ClusterDetail>(`/clusters/${clusterId}/members/${membershipId}`, {
      method: "DELETE",
    }),
  moveMember: (clusterId: number, membershipId: number, targetClusterId: number) =>
    request<ClusterDetail>(
      `/clusters/${clusterId}/members/${membershipId}/move`,
      { method: "POST", body: JSON.stringify({ target_cluster_id: targetClusterId }) },
    ),
  clusterEvents: (clusterId: number) =>
    request<{ items: ClusterEvent[] }>(`/clusters/${clusterId}/events`),
  autoStats: () => request<AutoEvalStats>("/auto-evaluations/stats"),
  createAutoRun: (analysisIds?: number[], idempotencyKey?: string) =>
    request<AutoEvalRun & { reused: boolean }>("/auto-evaluations/runs", {
      method: "POST",
      body: JSON.stringify({
        analysis_ids: analysisIds ?? null,
        idempotency_key: idempotencyKey ?? null,
      }),
    }),
  autoRuns: (limit = 20) =>
    request<{ items: AutoEvalRun[] }>(`/auto-evaluations/runs?limit=${limit}`),
  autoRun: (runId: number) =>
    request<AutoEvalRun & { items: AutoEvalResult[] }>(`/auto-evaluations/runs/${runId}`),
  retryAutoRun: (runId: number) =>
    request<AutoEvalRun>(`/auto-evaluations/runs/${runId}/retry`, { method: "POST" }),
  analysisAuto: (analysisId: number) =>
    request<AutoEvalResult>(`/auto-evaluations/analyses/${analysisId}`),
  calibrationStats: () => request<CalibrationStats>("/auto-evaluations/calibrations/stats"),
  calibrationBatches: () =>
    request<CalibrationBatchList>("/auto-evaluations/calibrations/batches"),
  createCalibration: (force = false) =>
    request<{ batch: CalibrationBatch; reused: boolean }>(
      `/auto-evaluations/calibrations${force ? "?force=true" : ""}`,
      { method: "POST" },
    ),
  analysisCalibration: (analysisId: number) =>
    request<CalibrationResult>(`/auto-evaluations/analyses/${analysisId}/calibration`),
};

export type { AnalysisHistoryResponse };
