export type LanguageCode = "en" | "hi" | "te";

export interface Message {
  role: "client" | "interviewer";
  content: string;
  topic?: string | null;
  created_at: string;
}

export interface UsageRecord {
  stage: string;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  latency_ms: number;
}

export interface RunCost {
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: number;
  calls: UsageRecord[];
}

export interface AINeededAssessment {
  decision: "yes" | "no" | "partly";
  reason: string;
}

export interface FeasibilityAssessment {
  score: number;
  reason: string;
}

export interface PIIDetection {
  emails: number;
  phones: number;
  aadhaar_like: number;
  samples_redacted: string[];
}

export interface DataReadiness {
  score: number;
  issues: string[];
  fixes: string[];
}

export interface DataProfile {
  filename: string;
  file_type: "csv" | "xlsx" | "pdf";
  row_count: number;
  column_count: number;
  columns: string[];
  missing_value_rate: number;
  duplicate_rate: number;
  pii_detected: PIIDetection;
  readiness: DataReadiness;
}

export interface ModelMonthlyCost {
  model: string;
  provider: string;
  label: string;
  tier: "cheap" | "strong";
  input_per_million_usd: number;
  output_per_million_usd: number;
  monthly_cost_usd: number;
  monthly_cost_inr: number;
}

export interface RoutingMonthlyCost {
  cheap_model: string;
  strong_model: string;
  cheap_share: number;
  strong_share: number;
  monthly_cost_usd: number;
  monthly_cost_inr: number;
  savings_vs_strong_inr: number;
  savings_vs_strong_pct: number;
}

export interface CostEstimateResponse {
  daily_volume: number;
  monthly_requests: number;
  avg_input_tokens: number;
  avg_output_tokens: number;
  usd_to_inr: number;
  models: ModelMonthlyCost[];
  routing: RoutingMonthlyCost;
}

export interface CriticReview {
  weakest_assumptions: string[];
  unnecessary_ai: string[];
  cheaper_non_ai_alternative: string;
}

export interface ClientBrief {
  headline: string;
  what_will_work: string;
  what_wont: string;
  what_it_will_cost: string;
  word_count: number;
}

export interface PublicBriefResponse {
  share_token: string;
  created_at: string;
  client_brief: ClientBrief;
}

export interface ReportFeedback {
  rating: "up" | "down";
  comment: string;
  saved_eval_case_id: string | null;
  created_at: string;
}

export interface EvalRunCase {
  id: string;
  vague_ask: string;
  overall_score: number;
  problem_accuracy: number;
  missing_risks: number;
  realistic_cost: number;
  usefulness_of_first_build: number;
  ai_needed: string;
  gold_ai_needed: boolean;
  cost_usd: number;
}

export interface EvalRunRecord {
  id: string;
  prompt_version: string;
  provider: string;
  model: string;
  case_count: number;
  avg_overall: number;
  avg_problem_accuracy: number;
  avg_missing_risks: number;
  avg_realistic_cost: number;
  avg_usefulness_of_first_build: number;
  total_cost_usd: number;
  cases: EvalRunCase[];
  created_at: string;
}

export interface ScopingReport {
  problem_statement: string;
  affected_users: string;
  current_process: string;
  success_metric: string;
  data_available: string[];
  data_missing: string[];
  risks: string[];
  ai_needed: AINeededAssessment;
  feasibility_score: FeasibilityAssessment;
  recommended_first_build: string;
  estimated_monthly_cost_inr: string;
  eval_plan: string[];
  open_questions: string[];
  translated_summary: string | null;
  summary_language: LanguageCode;
  data_readiness: DataReadiness;
  critic_review: CriticReview;
  client_brief: ClientBrief | null;
  run_cost: RunCost;
}

export interface SessionState {
  id: string;
  initial_ask: string;
  language: LanguageCode;
  status: "interviewing" | "completed";
  questions_asked: number;
  min_questions: number;
  max_questions: number;
  messages: Message[];
  data_profile: DataProfile | null;
  cost_estimate: CostEstimateResponse | null;
  report: ScopingReport | null;
  share_token: string | null;
  feedback: ReportFeedback | null;
  run_cost: RunCost;
  created_at: string;
  updated_at: string;
}
