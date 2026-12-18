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

export interface CriticReview {
  weakest_assumptions: string[];
  unnecessary_ai: string[];
  cheaper_non_ai_alternative: string;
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
  critic_review: CriticReview;
  run_cost: RunCost;
}

export interface SessionState {
  id: string;
  initial_ask: string;
  status: "interviewing" | "completed";
  questions_asked: number;
  min_questions: number;
  max_questions: number;
  messages: Message[];
  report: ScopingReport | null;
  run_cost: RunCost;
  created_at: string;
  updated_at: string;
}
