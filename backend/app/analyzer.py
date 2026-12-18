from __future__ import annotations

from pathlib import Path

from typing import Optional

from app.llm import LLMClient
from app.schemas import DataProfile, Message, RunCost, ScopingReportDraft

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "analyzer.md"


def _transcript_text(initial_ask: str, messages: list[Message]) -> str:
    lines = [f"Initial Client Ask: {initial_ask}", "", "Discovery Interview Transcript:"]
    for m in messages:
        speaker = "Client" if m.role == "client" else "Consultant"
        lines.append(f"{speaker}: {m.content}")
    return "\n".join(lines)


def _mock_analyze(initial_ask: str, messages: list[Message]) -> dict:
    client_msgs = [m.content.strip() for m in messages if m.role == "client"]
    answers = client_msgs[1:] if len(client_msgs) > 1 else []
    full_text = (initial_ask + " " + " ".join(answers)).lower()

    is_non_ai = any(
        kw in full_text
        for kw in ["15 emails", "static faq", "password reset", "blank close dates", "spreadsheets"]
    )
    ai_decision = "no" if is_non_ai else "partly"

    a0 = answers[0] if len(answers) > 0 else "unknown"
    a1 = answers[1] if len(answers) > 1 else "unknown"
    a2 = answers[2] if len(answers) > 2 else "unknown"
    a3 = answers[3] if len(answers) > 3 else "unknown"
    a4 = answers[4] if len(answers) > 4 else "unknown"

    return {
        "problem_statement": f"{initial_ask.strip()} — grounded bottleneck: {a0}",
        "affected_users": a1 if a1 != "unknown" else "unknown",
        "current_process": a0,
        "success_metric": a4 if a4 != "unknown" else "unknown",
        "data_available": [a2] if a2 != "unknown" else ["unknown"],
        "data_missing": [
            "Verified clean/current source documentation and labeled golden test examples (not confirmed in interview)."
        ],
        "risks": [
            f"Error / business impact noted in interview: {a3}",
            "Stale or incomplete source data could propagate inaccurate outputs.",
            "Human-in-the-loop review required before any autonomous customer-facing action.",
        ],
        "ai_needed": {
            "decision": ai_decision,
            "reason": (
                "Volume or data-hygiene constraints in the interview indicate workflow/rules/data cleanup should come before AI."
                if is_non_ai
                else "AI is partly useful for drafting/extraction with human review, paired with deterministic rules and clean source docs."
            ),
        },
        "feasibility_score": {
            "score": 5 if is_non_ai else 7,
            "reason": (
                "Low ROI for AI right now; fix underlying rules/data hygiene first."
                if is_non_ai
                else "Feasible as a scoped human-in-the-loop pilot once source data gaps are addressed."
            ),
        },
        "recommended_first_build": (
            "Non-AI baseline: structured templates, searchable knowledge base, and CRM/helpdesk rules before adding any LLM."
            if is_non_ai
            else "Scoped human-in-the-loop copilot pilot with source citations on the top recurring workflow."
        ),
        "estimated_monthly_cost_inr": "unknown",
        "eval_plan": [
            "Build a golden test set from real historical examples provided by the client.",
            "Measure output accuracy and policy adherence offline before live rollout.",
            f"Track the stated success metric during a controlled pilot: {a4}",
        ],
        "open_questions": [
            "Exact monthly operating budget in INR (unknown from interview).",
            "Who owns ongoing maintenance and data freshness after the pilot?",
        ],
    }


def analyze_discovery(
    *,
    llm: LLMClient,
    initial_ask: str,
    messages: list[Message],
    run_cost: RunCost,
    data_profile: Optional[DataProfile] = None,
) -> ScopingReportDraft:
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    profile_block = (
        f"\n\nUploaded Data Sample Profile:\n{data_profile.model_dump_json(indent=2)}\n"
        if data_profile
        else ""
    )
    user_prompt = (
        f"{_transcript_text(initial_ask, messages)}{profile_block}\n\n"
        "Output ONLY valid JSON matching the requested schema. Use only facts from the interview; write \"unknown\" if not stated."
    )
    draft = llm.complete_json(
        stage="analyzer",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_model=ScopingReportDraft,
        run_cost=run_cost,
        mock_factory=lambda: _mock_analyze(initial_ask, messages),
    )
    if data_profile is not None:
        draft.data_readiness = data_profile.readiness
    return draft
