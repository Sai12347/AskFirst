from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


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


class ScopingReport(ScopingReportDraft):
    critic_review: CriticReview
    run_cost: RunCost


class InterviewTurn(BaseModel):
    done: bool
    question: str
    topic: str = "general"
    rationale: str = ""


class SessionCreateRequest(BaseModel):
    initial_ask: str = Field(..., min_length=5, max_length=2000)


class AnswerRequest(BaseModel):
    answer: str = Field(..., min_length=1, max_length=3000)


class SessionState(BaseModel):
    id: str
    initial_ask: str
    status: Literal["interviewing", "completed"]
    questions_asked: int
    min_questions: int = 5
    max_questions: int = 8
    messages: list[Message]
    data_profile: Optional[DataProfile] = None
    report: Optional[ScopingReport] = None
    run_cost: RunCost
    created_at: str
    updated_at: str
