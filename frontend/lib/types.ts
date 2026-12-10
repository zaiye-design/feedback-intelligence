export type FacetValue = { value: string; count: number };

export type FeedbackListItem = {
  id: number;
  issue_key: string;
  issue_number: number;
  source_type: string;
  source_name: string;
  title: string;
  state: string;
  author: string | null;
  labels: string[];
  comment_count: number;
  url: string | null;
  issue_created_at: string | null;
  issue_updated_at: string | null;
  created_at: string;
  body_excerpt: string;
  analysis?: AnalysisSummary | null;
  analysis_active?: boolean;
};

export type FeedbackDetail = FeedbackListItem & {
  body: string | null;
  repository: string | null;
  raw_payload: Record<string, string>;
  updated_at: string;
  import_batch_id: number | null;
};

export type Pagination = {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};

export type FeedbackListResponse = {
  items: FeedbackListItem[];
  pagination: Pagination;
  facets: {
    states: FacetValue[];
    sources: FacetValue[];
    labels: FacetValue[];
  };
  applied_filters: Record<string, unknown>;
};

export type StatsOverview = {
  total_feedback: number;
  imported_total: number;
  open_issues: number;
  closed_issues: number;
  other_issues: number;
  source_count: number;
  by_source: { source: string; count: number }[];
  by_state: { state: string; count: number }[];
  label_total: number;
  last_import_at: string | null;
  recent_imports: ImportBatch[];
  recent_feedback: {
    id: number;
    issue_number: number;
    title: string;
    state: string;
    source_name: string;
    author: string | null;
    created_at: string;
  }[];
  has_data: boolean;
  analyzed_feedback: number;
  pending_review: number;
  failed_analyses: number;
  analysis_runs: number;
};

export type ImportBatch = {
  id: number;
  filename: string;
  file_size: number;
  file_checksum: string | null;
  source_name: string;
  status: string;
  total_rows: number;
  imported_count: number;
  skipped_count: number;
  failed_count: number;
  duplicate_count: number;
  warning_count: number;
  created_at: string;
  completed_at: string | null;
};

export type ImportBatchListResponse = {
  items: ImportBatch[];
  pagination: Pagination;
};

export type PreviewRow = {
  row_number: number;
  status: "valid" | "invalid" | "duplicate";
  issue_number: number | null;
  title: string;
  state: string;
  author: string | null;
  labels: string[];
  comment_count: number;
  created_at: string | null;
  body_length: number;
  errors: string[];
  warnings: string[];
};

export type PreviewResponse = {
  preview_id: string;
  filename: string;
  encoding: string;
  delimiter: string;
  file_size: number;
  file_checksum: string;
  columns: { key: string; header: string | null; required: boolean }[];
  missing_required: string[];
  unknown_headers: string[];
  summary: {
    total_rows: number;
    valid_rows: number;
    invalid_rows: number;
    duplicate_rows: number;
    duplicate_in_file: number;
    duplicate_in_database: number;
    warning_rows: number;
  };
  rows: PreviewRow[];
  errors: { row_number: number; issue_number: number | null; messages: string[] }[];
  warnings: { row_number: number; issue_number: number | null; messages: string[] }[];
  can_commit: boolean;
  expires_at: string;
  detected_source: string;
};

export type CommitResponse = {
  batch: ImportBatch & { errors: Record<string, unknown>[] };
  imported: number;
  skipped: number;
  failed: number;
  message: string;
};

// ---------------------------------------------------------------------------
// Stage 2: AI analysis
// ---------------------------------------------------------------------------

export type AnalysisSummary = {
  id: number;
  analysis_status: string;
  review_status: string;
  feedback_type: string | null;
  provider: string;
  model: string;
  evidence_validation_status: string;
  created_at: string;
};

export type ProblemUnit = {
  name: string;
  description: string;
  user_scenario: string | null;
  actual_behavior: string | null;
  expected_behavior: string | null;
  evidence_quote_indexes: number[];
  confidence: string;
};

export type EvidenceQuote = {
  quote: string;
  supports: string;
  related_unit: number | null;
};

export type EvidenceCheck = {
  index: number;
  quote: string;
  supports: string;
  valid: boolean;
  reason: string;
};

export type EvidenceValidation = {
  status: string;
  quality?: EvidenceQuality | null;
  total: number;
  valid: number;
  invalid: number;
  checks: EvidenceCheck[];
};

export type RootCause = {
  statement: string;
  category: "confirmed_fact" | "possible_cause" | "hypothesis" | "undetermined";
  basis: string | null;
};

export type EnvironmentInfo = {
  os: string | null;
  software_version: string | null;
  model_provider: string | null;
  model_name: string | null;
  usage_scenario: string | null;
  reproduction_steps: string | null;
  error_messages: string[];
};

export type EvidenceQuality = {
  verdict: "strong" | "weak" | "insufficient";
  total: number;
  acceptable_count: number;
  informative_count: number;
  relevant_count: number;
  unit_count: number;
  covered_units: number;
  requires_manual_review: boolean;
  note?: string;
};

export type StructuredAnalysis = {
  feedback_type: string;
  feedback_type_label?: string | null;
  feedback_nature?: string | null;
  feedback_nature_label?: string | null;
  feedback_subtype: string | null;
  feedback_subtype_label?: string | null;
  summary: string;
  core_problem: string;
  is_multi_problem: boolean | null;
  needs_manual_review: boolean;
  problem_units?: ProblemUnit[] | null;
  evidence_quotes: EvidenceQuote[];
  evidence_status: string;
  environment: EnvironmentInfo;
  root_causes: RootCause[];
  information_completeness: string;
  missing_information: string[];
  model_notes: string | null;
  evidence_validation?: EvidenceValidation;
  evidence_quality?: EvidenceQuality | null;
};

export type ReviewHistoryEntry = {
  action: string;
  previous_status: string;
  next_status: string;
  note: string | null;
  at: string;
};

export type AnalysisDetail = {
  id: number;
  feedback_id: number;
  feedback_issue_number: number;
  feedback_title: string;
  analysis_run_id: number | null;
  prompt_version: string;
  provider: string;
  model: string;
  analysis_status: string;
  feedback_type: string | null;
  feedback_type_label?: string | null;
  feedback_nature?: string | null;
  feedback_nature_label?: string | null;
  feedback_subtype: string | null;
  feedback_subtype_label?: string | null;
  summary: string | null;
  core_problem: string | null;
  structured_result: StructuredAnalysis | null;
  raw_model_output: string | null;
  evidence_validation_status: string;
  evidence_validation: EvidenceValidation | null;
  review_status: string;
  reviewed_result: StructuredAnalysis | null;
  review_note: string | null;
  review_history: ReviewHistoryEntry[];
  reviewed_at: string | null;
  error_message: string | null;
  latency_ms: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  finish_reason: string | null;
  created_at: string;
  updated_at: string;
  effective_result: StructuredAnalysis | null;
};

export type AnalysisRunItem = {
  id: number;
  feedback_id: number;
  issue_number: number;
  title: string;
  status: string;
  analysis_id: number | null;
  error_message: string | null;
  attempts: number;
  created_at: string;
  updated_at: string;
};

export type AnalysisRun = {
  id: number;
  status: string;
  mode: string;
  total_count: number;
  completed_count: number;
  failed_count: number;
  provider: string;
  model: string;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
};

export type AnalysisRunDetail = AnalysisRun & {
  items: AnalysisRunItem[];
  progress: number;
};

export type AnalysisRunList = { items: AnalysisRun[] };

export type AnalysisHistoryResponse = {
  items: AnalysisDetail[];
  latest_id: number | null;
};

export type AIConfig = {
  configured: boolean;
  source: "database" | "environment" | "mock" | "none";
  provider: string;
  model: string;
  base_url: string;
  api_key_masked: string;
  has_api_key: boolean;
  timeout_seconds: number;
  max_retries: number;
  batch_limit: number;
  is_mock: boolean;
  storage: string;
  env_configured: boolean;
  db_config_id: number | null;
  updated_at: string | null;
  last_test_ok: boolean | null;
  last_test_message: string | null;
  last_test_model: string | null;
  last_test_latency_ms: number | null;
  last_test_at: string | null;
  last_test_stale: boolean;
};

export type LLMConfig = AIConfig;

export type AIConfigTestResult = {
  ok: boolean;
  message: string;
  provider: string | null;
  model: string | null;
  latency_ms: number | null;
  error_code: string | null;
  tested_at: string | null;
  source: string | null;
  is_mock: boolean;
};

export type AIConfigUpdatePayload = {
  provider: string;
  base_url: string;
  model: string;
  api_key?: string;
  timeout_seconds: number;
  max_retries: number;
};

// ---------------------------------------------------------------------------
// Stage 3: problem clustering
// ---------------------------------------------------------------------------

export type ClusterRun = {
  id: number;
  status: string;
  total_items: number;
  processed_items: number;
  candidate_count: number;
  algorithm: string;
  algorithm_version: string;
  parameters: Record<string, unknown>;
  error_message: string | null;
  idempotency_key: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
};

export type ClusterRunDetail = ClusterRun & { progress: number };

export type ClusterRunCreateResponse = { run: ClusterRunDetail; reused: boolean };

export type ClusterStatusCount = { value: string; count: number };

export type ClusterStats = {
  confirmed_clusters: number;
  proposed_clusters: number;
  rejected_clusters: number;
  archived_clusters: number;
  total_clusters: number;
  issues_involved: number;
  memberships: number;
  confirmed_memberships: number;
  exact_duplicate_members: number;
  duplicate_feedback_groups: number;
  avg_cluster_size: number;
  last_run: ClusterRun | null;
  recent_runs: ClusterRun[];
  status_distribution: ClusterStatusCount[];
};

export type ClusterSampleIssue = {
  feedback_id: number;
  issue_number: number;
  title: string;
};

export type ClusterMember = {
  id: number;
  cluster_id: number;
  feedback_id: number;
  issue_number: number;
  title: string;
  url: string | null;
  body_excerpt: string;
  body: string;
  analysis_id: number | null;
  problem_unit_index: number;
  unit: Record<string, unknown>;
  similarity_score: number | null;
  relationship_type: string;
  membership_status: string;
  evidence: Record<string, unknown>;
  feedback_type: string | null;
  core_problem: string | null;
  analysis_status: string | null;
  created_at: string;
};

export type ClusterPairwise = {
  a_feedback_id: number;
  b_feedback_id: number;
  a_issue_number: number;
  b_issue_number: number;
  score: number;
};

export type ClusterComparison = {
  shared_terms: string[];
  shared_labels: string[];
  feedback_types: string[];
  pairwise: ClusterPairwise[];
  differences: string[];
};

export type ClusterListItem = {
  id: number;
  name: string;
  summary: string | null;
  status: string;
  feedback_type: string | null;
  generation_method: string;
  algorithm_version: string;
  cluster_run_id: number | null;
  member_count: number;
  feedback_count: number;
  avg_similarity: number | null;
  doubts: unknown[];
  created_at: string;
  updated_at: string;
  sample_issues: ClusterSampleIssue[];
};

export type ClusterListResponse = {
  items: ClusterListItem[];
  pagination: Pagination;
  facets: Record<string, FacetValue[]>;
};

export type ClusterDetail = ClusterListItem & {
  members: ClusterMember[];
  comparison: ClusterComparison;
};

export type ClusterEvent = {
  id: number;
  cluster_id: number;
  action: string;
  reason: string | null;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
  created_at: string;
};

// ---------------------------------------------------------------------------
// Stage 3.9 人工评测
// ---------------------------------------------------------------------------
export type EvaluationStatus = "pending_review" | "reviewed" | "needs_recheck";

export type EvaluationSummaryBrief = {
  id: number;
  overall_verdict: string;
  classification_verdict: string;
  reviewer: string;
  revision: number;
  updated_at: string;
};

export type EvaluationCaseSummary = {
  id: number;
  feedback_id: number;
  issue_number: number;
  title: string;
  state: string | null;
  status: EvaluationStatus;
  sample_group: string;
  is_badcase: boolean;
  analysis_count: number;
  latest_analysis_id: number | null;
  latest_prompt_version: string | null;
  feedback_type: string | null;
  feedback_nature: string | null;
  feedback_subtype: string | null;
  evaluation: EvaluationSummaryBrief | null;
  created_at: string;
  updated_at: string;
};

export type HumanEvaluation = {
  id: number;
  case_id: number;
  analysis_id: number;
  reviewer: string;
  classification_verdict: string;
  nature_verdict: string;
  nature_expected: string | null;
  subtype_verdict: string;
  subtype_expected: string | null;
  segmentation_verdict: string;
  evidence_verdict: string;
  root_cause_verdict: string;
  completeness_verdict: string;
  overall_verdict: string;
  reviewer_notes: string | null;
  is_badcase: boolean;
  revision: number;
  created_at: string;
  updated_at: string;
};

export type EvaluationEvent = {
  id: number;
  action: string;
  actor: string | null;
  reason: string | null;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
  created_at: string;
};

export type EvaluationAnalysis = AnalysisDetail & {
  problem_unit_count?: number | null;
  quality_verdict: string | null;
  quality_usable_quotes: number | null;
  quality_total_quotes: number | null;
};

export type EvaluationChange = {
  before: string | number | null;
  after: string | number | null;
  changed: boolean;
  before_label?: string | null;
  after_label?: string | null;
  before_usable?: number | null;
  after_usable?: number | null;
  before_total?: number | null;
  after_total?: number | null;
};

export type EvaluationComparison = {
  from_analysis_id: number;
  to_analysis_id: number;
  from_prompt_version: string;
  to_prompt_version: string;
  from_created_at?: string;
  to_created_at?: string;
  changes: Record<string, EvaluationChange>;
};

export type EvaluationCaseDetail = EvaluationCaseSummary & {
  feedback: {
    id: number;
    issue_number: number;
    title: string;
    body: string | null;
    state: string | null;
    author: string | null;
    url: string | null;
    labels: string[];
    comment_count: number;
    source_name: string | null;
    issue_created_at: string | null;
    issue_updated_at: string | null;
  };
  analyses: EvaluationAnalysis[];
  comparison: EvaluationComparison[];
  evaluation: HumanEvaluation | null;
  evaluations: HumanEvaluation[];
  events: EvaluationEvent[];
};

export type RateBlock = {
  numerator: number;
  denominator: number;
  rate: number | null;
  sufficient: boolean;
};

export type EvaluationStats = {
  cases: {
    total: number;
    pending_review: number;
    reviewed: number;
    needs_recheck: number;
    badcase: number;
  };
  reviewed_evaluations: number;
  min_samples: number;
  sample_sufficient: boolean;
  rates: Record<string, RateBlock>;
  distributions: Record<string, Record<string, number>>;
  prompt_versions: Array<{
    prompt_version: string;
    reviewed: number;
    classification_correct: number;
    classification_rate: number | null;
    badcase: number;
    sufficient: boolean;
  }>;
  status_distribution: Record<string, number>;
  note: string;
};

export type EvaluationListResponse = {
  items: EvaluationCaseSummary[];
  pagination: Pagination;
};

export type AutoEvalDimension = {
  verdict: string;
  basis: string;
  evidence: string[];
  confidence: string;
  needs_human_review: boolean;
};

export type AutoEvalResult = {
  id: number;
  run_id: number;
  analysis_id: number;
  feedback_id: number;
  status: "pending" | "running" | "success" | "failed" | "skipped";
  skip_reason: string | null;
  dimensions: Record<string, AutoEvalDimension>;
  rule_findings: {
    quote_total?: number;
    quote_matched?: number;
    exact_match_ratio?: number;
    invalid_subtype?: boolean;
    unit_structure_issues?: string[];
    missing_fields?: string[];
    nature_conflict?: boolean;
    error_count?: number;
    warning_count?: number;
    findings?: Array<{ level: string; code: string; message: string }>;
  };
  overall_verdict: string | null;
  overall_basis: string | null;
  confidence: string | null;
  needs_human_review: boolean;
  is_badcase: boolean;
  error_message: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  latency_ms: number | null;
  created_at: string;
  updated_at: string;
  issue_number?: number;
  prompt_version?: string | null;
};

export type AutoEvalRun = {
  id: number;
  status: "queued" | "running" | "completed" | "partial" | "failed";
  mode: string;
  judge_provider: string;
  judge_model: string;
  prompt_version: string;
  total_count: number;
  completed_count: number;
  failed_count: number;
  skipped_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  duration_ms: number | null;
  idempotency_key: string | null;
  parameters: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  progress: number;
};

export type AutoEvalStats = {
  totals: {
    results: number;
    success: number;
    failed: number;
    skipped: number;
    needs_human_review: number;
    badcase: number;
    analyses_covered: number;
    analyses_total: number;
    runs: number;
    total_tokens: number;
    avg_latency_ms: number;
  };
  dimensions: Record<string, Record<string, number>>;
  prompt_versions: Array<{
    prompt_version: string;
    total: number;
    pass: number;
    issues: number;
    fail: number;
    review: number;
  }>;
  runs: AutoEvalRun[];
  judge: {
    provider: string | null;
    model: string | null;
    prompt_version: string;
    note: string;
  };
};

// ---- Stage 3.11 校准 ----
export type CalibrationConfidence = "high" | "medium" | "low";
export type Evaluability = "evaluable" | "partial" | "not_evaluable";

export interface CalibrationDimension {
  verdict: string;
  label: string;
  basis: string;
  confidence: CalibrationConfidence;
  needs_human_review: boolean;
  evidence: string[];
  reason_code: string | null;
  metrics?: Record<string, unknown> | null;
}

export interface EvidenceRatio {
  count: number;
  ratio: number | null;
}

export interface CalibrationEvidenceMetrics {
  total: number;
  exact_match: EvidenceRatio;
  support: EvidenceRatio;
  coverage: {
    covered_units: number;
    unit_count: number;
    ratio: number | null;
    note: string;
  };
  low_information_quotes: number;
  heuristic_note: string;
}

export interface CalibrationResult {
  id: number;
  batch_id: number;
  method_version: string;
  analysis_id: number;
  feedback_id: number;
  dimensions: Record<string, CalibrationDimension>;
  overall_verdict: string;
  overall_label: string;
  needs_human_review: boolean;
  evaluability: Evaluability;
  reason_codes: string[];
  evidence_metrics: CalibrationEvidenceMetrics;
  subtype_original: string | null;
  subtype_normalized: string | null;
  subtype_label: string | null;
  subtype_mapping_confidence: string | null;
  created_at: string;
}

export interface CalibrationBatch {
  id: number;
  method_version: string;
  status: string;
  status_label?: string;
  is_current?: boolean;
  superseded_by_batch_id?: number | null;
  result_count?: number;
  error_message?: string | null;
  total: number;
  evaluable: number;
  partial: number;
  not_evaluable: number;
  needs_review: number;
  changed: number;
  created_at: string;
  notes: { overall_changed?: number[]; legacy_nature?: number } | null;
}

export interface CalibrationBatchList {
  items: CalibrationBatch[];
  current_batch_id: number | null;
}

export interface CalibrationStats {
  batch: CalibrationBatch | null;
  latest: {
    total: number;
    evaluable: number;
    partial: number;
    not_evaluable: number;
    needs_review: number;
    changed: number;
  };
  raw: { needs_review: number; overall: Record<string, number> };
  calibrated: { needs_review: number; overall: Record<string, number> };
  reason_codes: Record<string, number>;
  dimensions: Record<string, Record<string, number>>;
  evidence_metrics: {
    exact_match_ratio: number | null;
    support_ratio: number | null;
    coverage_ratio: number | null;
    low_information_quotes: number;
  };
}

export interface CalibrationBatchDetail {
  batch: CalibrationBatch;
  items: CalibrationResult[];
}

/* Stage 4 P4.1 - product insights */

export interface InsightTotals {
  sample_size: number;
  excluded_issue: number;
  problem_count: number;
  merged_clusters: number;
  singletons: number;
  theme_count: number;
  high_priority: number;
  medium_priority: number;
  low_priority: number;
  pending_candidates: number;
  evidence_rate: number;
  problem_evidence: Record<string, number>;
  confidence: Record<string, number>;
  types: Record<string, number>;
  states: Record<string, number>;
  languages: { contains_chinese: number; english_only: number };
  priority_labels: Record<string, number>;
  quotes_total: number;
  quotes_valid: number;
  model_calls: number;
  notes: string[];
}

export interface InsightRun {
  id: number;
  method_version: string;
  status: string;
  sample_size: number;
  excluded_count: number;
  totals: InsightTotals;
  limitations: string[];
  created_at: string | null;
  tiers: Record<string, number>;
}

export interface InsightEvidence {
  issue_number: number;
  analysis_id: number;
  quote: string;
  supports: string;
  source: string;
  informative: boolean;
}

export interface InsightScoreBreakdown {
  frequency: number;
  severity: number;
  priority_label: number;
  evidence: number;
  certainty: number;
}

export interface InsightProblem {
  id: number;
  slug: string;
  name: string;
  core_problem: string;
  module: string;
  issue_count: number;
  issue_numbers: number[];
  confidence: string;
  status: string;
  common_symptoms: string[];
  possible_root_cause: string | null;
  uncertainty: string | null;
  evidence: InsightEvidence[];
  evidence_quality: string;
  score: number;
  tier: string;
  rank: number;
  score_breakdown: InsightScoreBreakdown;
  rationale: string[];
  missing_dimensions: string[];
}

export interface InsightProblemMember {
  issue_number: number;
  feedback_id: number;
  analysis_id: number;
  unit_name: string;
  role: string;
  evidence_quote: string | null;
  title: string;
  state: string;
}

export interface InsightProblemDetail extends InsightProblem {
  members: InsightProblemMember[];
}

export interface InsightProblemList {
  items: InsightProblem[];
  pagination: { page: number; page_size: number; total: number; total_pages: number };
  facets: { modules: string[]; tiers: string[]; statuses: string[] };
}

export interface InsightTheme {
  id: number;
  key: string;
  name: string;
  issue_count: number;
  problem_count: number;
  issue_numbers: number[];
  stats: {
    types: Record<string, number>;
    states: Record<string, number>;
    avg_evidence_ratio: number;
    bug_share: number;
  };
  examples: { issue_number: number; title: string; type: string }[];
}

export interface InsightRelation {
  id: number;
  issue_a: number;
  issue_b: number;
  relation: string;
  similarity: number;
  note: string;
}

export interface InsightReport extends InsightRun {
  problems: InsightProblem[];
  themes: InsightTheme[];
  relations: InsightRelation[];
}

// Stage 4 P4.2
export type InsightBaseline = {
  total_issues: number;
  states: Record<string, number>;
  months: { month: string; issues: number }[];
  labels: { label: string; issues: number }[];
  analyzed_issues: number;
  sample_issues: number;
  coverage: number;
  notes: string[];
};

export type InsightTrendPoint = {
  month: string;
  sample_issues: number;
  types: Record<string, number>;
  modules: Record<string, number>;
};

export type InsightTrend = {
  points: InsightTrendPoint[];
  baseline_months: { month: string; issues: number }[];
  notes: string[];
};

export type PriorityDimension = {
  label: string;
  weight: number;
  raw: string | number;
  max_raw: number;
  known?: boolean;
  value: number | null;
};

export type PriorityAssessment = {
  issue_number: number;
  feedback_id: number;
  analysis_id: number;
  title: string;
  state: string;
  module: string;
  feedback_type: string;
  priority_level: string;
  priority_level_high: string;
  priority_tentative: boolean;
  score: number;
  score_low: number;
  score_high: number;
  dimensions: Record<string, PriorityDimension>;
  rationale: string[];
  missing_dimensions: string[];
  review_status?: string;
  evidence_quotes?: string[];
  method_version: string;
  computed_at: string | null;
};

export type PrioritySummary = {
  method_version: string;
  total: number;
  levels: Record<string, number>;
  dimension_averages: Record<string, number>;
  tentative_count?: number;
  top?: {
    issue_number: number;
    title: string;
    priority_level: string;
    priority_tentative?: boolean;
    priority_level_high?: string;
    score: number;
    score_low?: number;
    score_high?: number;
  }[];
  missing_dimensions: string[];
  notes: string[];
};

export type PriorityList = {
  items: PriorityAssessment[];
  pagination: { page: number; page_size: number; total: number; total_pages: number };
  summary: PrioritySummary | null;
};

export type InsightNarrative = {
  method_version: string;
  baseline: InsightBaseline;
  priority: PrioritySummary | null;
  items: {
    issue_number: number;
    title: string;
    module: string;
    type: string;
    level: string;
    level_high?: string;
    tentative?: boolean;
    score: number;
    score_low?: number;
    score_high?: number;
    issue_count: number;
    dimensions?: Record<string, PriorityDimension>;
    rationale?: string[];
    missing_dimensions?: string[];
    review_status?: string;
    evidence_quotes?: string[];
  }[];
  sections: { key: string; title: string; body: string; issues: number[] }[];
  missing_dimensions: string[];
};
