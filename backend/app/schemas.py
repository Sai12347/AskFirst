from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


LanguageCode = Literal["en", "hi", "te"]


class Message(BaseModel):
    role: Literal["client", "interviewer"]
    content: str
    topic: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class UsageRecord(BaseModel):
    stage: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


class RunCost(BaseModel):
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    calls: list[UsageRecord] = Field(default_factory=list)


class AINeededAssessment(BaseModel):
    decision: Literal["yes", "no", "partly"]
    reason: str


class FeasibilityAssessment(BaseModel):
    score: int = Field(..., ge=1, le=10)
    reason: str


class PIIDetection(BaseModel):
    emails: int = 0
    phones: int = 0
    aadhaar_like: int = 0
    samples_redacted: list[str] = Field(default_factory=list)


class DataReadiness(BaseModel):
    score: int = Field(..., ge=1, le=10)
    issues: list[str] = Field(default_factory=list)
    fixes: list[str] = Field(default_factory=list)


class DataProfile(BaseModel):
    filename: str
    file_type: Literal["csv", "xlsx", "pdf"]
    row_count: int = 0
    column_count: int = 0
    columns: list[str] = Field(default_factory=list)
    missing_value_rate: float = 0.0
    duplicate_rate: float = 0.0
    pii_detected: PIIDetection = Field(default_factory=PIIDetection)
    readiness: DataReadiness


class CriticReview(BaseModel):
    weakest_assumptions: list[str] = Field(default_factory=list)
    unnecessary_ai: list[str] = Field(default_factory=list)
    cheaper_non_ai_alternative: str

    @field_validator("weakest_assumptions", "unnecessary_ai", mode="before")
    @classmethod
    def normalize_critic_lists(cls, v: Any) -> list[str]:
        return _ensure_str_list(v)


def _ensure_str_list(v: Any) -> list[str]:
    if v is None:
        return ["unknown"]
    if isinstance(v, str):
        return [v.strip() or "unknown"]
    if isinstance(v, list):
        out: list[str] = []
        for item in v:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                out.append(" — ".join(f"{k}: {val}" for k, val in item.items()))
            else:
                out.append(str(item))
        return out or ["unknown"]
    return [str(v)]


class ScopingReportDraft(BaseModel):
    problem_statement: str
    affected_users: str
    current_process: str
    success_metric: str
    data_available: list[str] = Field(default_factory=lambda: ["unknown"])
    data_missing: list[str] = Field(default_factory=lambda: ["unknown"])
    risks: list[str] = Field(default_factory=list)
    ai_needed: AINeededAssessment
    feasibility_score: FeasibilityAssessment
    recommended_first_build: str
    estimated_monthly_cost_inr: str = "unknown"
    eval_plan: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    translated_summary: Optional[str] = None
    summary_language: LanguageCode = "en"
    data_readiness: DataReadiness = Field(
        default_factory=lambda: DataReadiness(
            score=4,
            issues=["No real data sample uploaded yet; readiness is unverified."],
            fixes=["Upload a representative CSV, XLSX, or PDF sample to profile missing values, duplicates, and PII."],
        )
    )

    @field_validator("data_available", "data_missing", "risks", "eval_plan", "open_questions", mode="before")
    @classmethod
    def normalize_list(cls, v: Any) -> list[str]:
        return _ensure_str_list(v)


class CriticPassOutput(BaseModel):
    weakest_assumptions: list[str] = Field(default_factory=list)
    unnecessary_ai: list[str] = Field(default_factory=list)
    cheaper_non_ai_alternative: str
    corrected_report: ScopingReportDraft

    @field_validator("weakest_assumptions", "unnecessary_ai", mode="before")
    @classmethod
    def normalize_critic_lists(cls, v: Any) -> list[str]:
        return _ensure_str_list(v)


class ClientBrief(BaseModel):
    headline: str
    what_will_work: str
    what_wont: str
    what_it_will_cost: str
    word_count: int = Field(..., ge=1, lt=250)


class PublicBriefResponse(BaseModel):
    share_token: str
    created_at: str
    client_brief: ClientBrief


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=1500)


class ReportFeedback(BaseModel):
    rating: Literal["up", "down"]
    comment: str = ""
    saved_eval_case_id: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class EvalRunCase(BaseModel):
    id: str
    vague_ask: str
    overall_score: float
    problem_accuracy: int
    missing_risks: int
    realistic_cost: int
    usefulness_of_first_build: int
    ai_needed: str
    gold_ai_needed: bool
    cost_usd: float


class EvalRunRecord(BaseModel):
    id: str
    prompt_version: str
    provider: str
    model: str
    case_count: int
    avg_overall: float
    avg_problem_accuracy: float
    avg_missing_risks: float
    avg_realistic_cost: float
    avg_usefulness_of_first_build: float
    total_cost_usd: float
    cases: list[EvalRunCase] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ScopingReport(ScopingReportDraft):
    critic_review: CriticReview
    client_brief: Optional[ClientBrief] = None
    run_cost: RunCost


class InterviewTurn(BaseModel):
    done: bool
    question: str
    topic: str = "general"
    rationale: str = ""


class SessionCreateRequest(BaseModel):
    initial_ask: str = Field(..., min_length=5, max_length=2000)
    language: LanguageCode = "en"


class AnswerRequest(BaseModel):
    answer: str = Field(..., min_length=1, max_length=3000)


class CostEstimateRequest(BaseModel):
    daily_volume: int = Field(..., ge=1, le=100_000_000)
    avg_tokens: Optional[int] = Field(default=None, ge=10, le=1_000_000)
    avg_input_tokens: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    avg_output_tokens: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    cheap_model: Optional[str] = None
    strong_model: Optional[str] = None


class ModelMonthlyCost(BaseModel):
    model: str
    provider: str
    label: str
    tier: Literal["cheap", "strong"]
    input_per_million_usd: float
    output_per_million_usd: float
    monthly_cost_usd: float
    monthly_cost_inr: float


class RoutingMonthlyCost(BaseModel):
    cheap_model: str
    strong_model: str
    cheap_share: float = 0.70
    strong_share: float = 0.30
    monthly_cost_usd: float
    monthly_cost_inr: float
    savings_vs_strong_inr: float
    savings_vs_strong_pct: float


class CostEstimateResponse(BaseModel):
    daily_volume: int
    monthly_requests: int
    avg_input_tokens: int
    avg_output_tokens: int
    usd_to_inr: float
    models: list[ModelMonthlyCost]
    routing: RoutingMonthlyCost


class SessionState(BaseModel):
    id: str
    initial_ask: str
    language: LanguageCode = "en"
    status: Literal["interviewing", "completed"]
    questions_asked: int
    min_questions: int = 5
    max_questions: int = 8
    messages: list[Message]
    data_profile: Optional[DataProfile] = None
    cost_estimate: Optional[CostEstimateResponse] = None
    report: Optional[ScopingReport] = None
    share_token: Optional[str] = None
    feedback: Optional[ReportFeedback] = None
    run_cost: RunCost
    created_at: str
    updated_at: str
