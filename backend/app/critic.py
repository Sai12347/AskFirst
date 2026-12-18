from __future__ import annotations

from pathlib import Path

from app.llm import LLMClient
from app.schemas import CriticPassOutput, CriticReview, Message, RunCost, ScopingReport, ScopingReportDraft

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "critic.md"


def run_critic_pass(
    *,
    llm: LLMClient,
    initial_ask: str,
    messages: list[Message],
    draft: ScopingReportDraft,
    run_cost: RunCost,
) -> ScopingReport:
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    transcript = "\n".join(
        f"{'Client' if m.role == 'client' else 'Consultant'}: {m.content}" for m in messages
    )
    user_prompt = (
        f"Initial Ask: {initial_ask}\n\n"
        f"Interview Transcript:\n{transcript}\n\n"
        f"Draft Scoping Report JSON:\n{draft.model_dump_json(indent=2)}\n\n"
        "List the 3 weakest assumptions, any place where AI is unnecessary, one cheaper non-AI alternative, "
        "and output a corrected_report in the exact same JSON schema."
    )

    def _mock_critic() -> dict:
        corrected = draft.model_dump()
        if corrected["ai_needed"]["decision"] == "yes":
            corrected["ai_needed"]["decision"] = "partly"
            corrected["ai_needed"]["reason"] = (
                corrected["ai_needed"]["reason"]
                + " (Critic pass: start with human-in-the-loop drafting + rules rather than full autonomy.)"
            )
        if "Unverified data freshness before pilot launch." not in corrected["risks"]:
            corrected["risks"].append("Unverified data freshness before pilot launch.")

        return {
            "weakest_assumptions": [
                "Assumes existing source docs/data are clean and current enough to ground outputs without manual cleanup first.",
                "Assumes frontline users will trust and adopt the tool without changing existing workflow habits.",
                "Assumes ongoing prompt/eval maintenance has a dedicated owner after the initial pilot.",
            ],
            "unnecessary_ai": [
                "Deterministic routing, intake categorization, and static FAQ/template responses do not need an LLM.",
                "Basic data validation and missing-field checks should be enforced in the existing CRM/helpdesk form instead of AI.",
            ],
            "cheaper_non_ai_alternative": (
                "Clean the top 20 recurring SOPs, add structured intake forms with dropdowns, and deploy keyword search + canned macros in the existing toolset for 2 weeks before spending on AI."
            ),
            "corrected_report": corrected,
        }

    result = llm.complete_json(
        stage="critic",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_model=CriticPassOutput,
        run_cost=run_cost,
        mock_factory=_mock_critic,
    )

    review = CriticReview(
        weakest_assumptions=result.weakest_assumptions,
        unnecessary_ai=result.unnecessary_ai,
        cheaper_non_ai_alternative=result.cheaper_non_ai_alternative,
    )
    corrected = result.corrected_report.model_dump()
    corrected["data_readiness"] = draft.data_readiness.model_dump()
    corrected["translated_summary"] = draft.translated_summary
    corrected["summary_language"] = draft.summary_language
    return ScopingReport(
        **corrected,
        critic_review=review,
        run_cost=run_cost,
    )
