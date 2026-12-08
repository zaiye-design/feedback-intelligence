import type {
  AnalysisDetail,
  CalibrationResult,
  CalibrationStats,
  CalibrationBatchList,
  AnalysisHistoryResponse,
  AnalysisRunList,
  ClusterDetail,
  ClusterEvent,
  ClusterListResponse,
  ClusterRun,
  ClusterRunDetail,
  ClusterStats,
  EvaluationCaseDetail,
  EvaluationListResponse,
  EvaluationStats,
  AutoEvalStats,
  AutoEvalResult,
  FeedbackDetail,
  FeedbackListResponse,
  ImportBatchListResponse,
  InsightProblemDetail,
  InsightProblemList,
  InsightRelation,
  InsightReport,
  InsightBaseline,
  InsightNarrative,
  InsightRun,
  InsightTheme,
  InsightTrend,
  PriorityAssessment,
  PriorityList,
  PrioritySummary,
  LLMConfig,
  StatsOverview,
} from "./types";

export const API_INTERNAL_URL =
  process.env.API_INTERNAL_URL || "http://127.0.0.1:8103";

export class ApiRequestError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "request_failed") {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_INTERNAL_URL}/api${path}`, {
      cache: "no-store",
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiRequestError(
      "无法连接后端服务，请确认 API 已在 8103 端口启动",
      0,
      "backend_unreachable",
    );
  }

  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`;
    let code = "request_failed";
    try {
      const body = await response.json();
      message = body?.error?.message ?? message;
      code = body?.error?.code ?? code;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiRequestError(message, response.status, code);
  }
  return (await response.json()) as T;
}

export function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

export const api = {
  health: () =>
    request<{ status: string; database: string; app: string; version: string }>("/health"),
  stats: () => request<StatsOverview>("/stats/overview"),
  feedbackList: (params: Record<string, string | number | undefined | null>) =>
    request<FeedbackListResponse>(`/feedback${buildQuery(params)}`),
  feedbackDetail: (id: number | string) => request<FeedbackDetail>(`/feedback/${id}`),
  batches: (page = 1, pageSize = 20) =>
    request<ImportBatchListResponse>(`/import/batches${buildQuery({ page, page_size: pageSize })}`),
  aiConfig: () => request<LLMConfig>("/ai/config"),
  analysisRuns: (limit = 5) =>
    request<AnalysisRunList>(`/analysis/runs${buildQuery({ limit })}`),
  latestAnalysis: (id: number | string) =>
    request<AnalysisDetail>(`/feedback/${id}/analysis`),
  analysisHistory: (id: number | string, limit = 20) =>
    request<AnalysisHistoryResponse>(`/feedback/${id}/analyses${buildQuery({ limit })}`),
  analysis: (id: number | string) => request<AnalysisDetail>(`/analyses/${id}`),
  clusterStats: () => request<ClusterStats>("/clusters/stats"),
  clusterRuns: (limit = 8) =>
    request<{ items: ClusterRun[] }>(`/clusters/runs${buildQuery({ limit })}`),
  clusterRun: (id: number | string) => request<ClusterRunDetail>(`/clusters/runs/${id}`),
  clusterList: (params: Record<string, string | number | undefined | null>) =>
    request<ClusterListResponse>(`/clusters${buildQuery(params)}`),
  clusterDetail: (id: number | string) => request<ClusterDetail>(`/clusters/${id}`),
  clusterEvents: (id: number | string) =>
    request<{ items: ClusterEvent[] }>(`/clusters/${id}/events`),
  evaluationStats: () => request<EvaluationStats>("/evaluations/stats"),
  autoStats: () => request<AutoEvalStats>("/auto-evaluations/stats"),
  calibrationStats: () => request<CalibrationStats>("/auto-evaluations/calibrations/stats"),
  calibrationBatches: () =>
    request<CalibrationBatchList>("/auto-evaluations/calibrations/batches"),
  analysisCalibration: (analysisId: number) =>
    request<CalibrationResult>(`/auto-evaluations/analyses/${analysisId}/calibration`),
  analysisAuto: (analysisId: number) => request<AutoEvalResult>(`/auto-evaluations/analyses/${analysisId}`),
  evaluationCases: (params: Record<string, string | number | boolean | undefined | null>) =>
    request<EvaluationListResponse>(`/evaluations/cases${buildQuery(params)}`),
  evaluationCase: (id: number | string) => request<EvaluationCaseDetail>(`/evaluations/cases/${id}`),
  promptVersions: () => request<{ items: string[] }>("/evaluations/prompt-versions"),
  insightsOverview: () => request<InsightRun>("/insights/overview"),
  insightProblems: (params: Record<string, string | number | undefined | null>) =>
    request<InsightProblemList>(`/insights/problems${buildQuery(params)}`),
  insightProblem: (id: number | string) =>
    request<InsightProblemDetail>(`/insights/problems/${id}`),
  insightThemes: () => request<{ items: InsightTheme[]; total: number }>("/insights/themes"),
  insightRelations: () =>
    request<{ items: InsightRelation[]; total: number }>("/insights/relations"),
  insightReport: () => request<InsightReport>("/insights/report"),
  insightsBaseline: () => request<InsightBaseline>("/insights/baseline"),
  insightsTrends: () => request<InsightTrend>("/insights/trends"),
  priorities: (params: { level?: string; module?: string; page?: number; page_size?: number } = {}) =>
    request<PriorityList>(`/insights/priorities${buildQuery({ ...params })}`),
  priority: (issueNumber: number | string) =>
    request<PriorityAssessment>(`/insights/priorities/${issueNumber}`),
  prioritySummary: () => request<PrioritySummary>("/insights/priorities/summary"),
  insightsNarrative: () => request<InsightNarrative>("/insights/narrative"),
};

export type AsyncResult<T> =
  | { ok: true; data: T }
  | { ok: false; error: string; code?: string };

export async function safeRequest<T>(fn: () => Promise<T>): Promise<AsyncResult<T>> {
  try {
    return { ok: true, data: await fn() };
  } catch (error) {
    if (error instanceof ApiRequestError) {
      return { ok: false, error: error.message, code: error.code };
    }
    return { ok: false, error: "服务暂时不可用，请稍后重试" };
  }
}
