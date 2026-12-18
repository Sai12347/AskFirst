from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel

from app.llm import LLMClient
from app.schemas import ClientBrief, RunCost, ScopingReport

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "client_brief.md"


class _BriefDraft(BaseModel):
    headline: str
    what_will_work: str
    what_wont: str
    what_it_will_cost: str


def _count_words(*parts: str) -> int:
    return sum(len(re.findall(r"\S+", p or "")) for p in parts)


def _trim_to_words(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text.strip()
    return " ".join(words[:max_words]).rstrip(".,;:") + "."


def generate_client_brief(
    *,
    llm: LLMClient,
    report: ScopingReport,
    run_cost: RunCost,
) -> ClientBrief:
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        f"Corrected Scoping Report:\n{report.model_dump_json(indent=2)}\n\n"
        "Write the plain-English client brief under 250 words with What will work, What won't, and What it will cost."
    )

    def _mock_brief() -> dict:
        ai_dec = report.ai_needed.decision
        if ai_dec == "no":
            what_will_work = (
                "Cleaning up your current forms, shared guides, and simple step-by-step rules will solve most of the delay right away. "
                "Your team can get faster results in a couple of weeks using the tools you already pay for."
            )
            what_wont = (
                "Jumping straight into an automated helper will not pay off yet because daily volume is low or the underlying records need cleanup first. "
                "Skipping basic housekeeping would only repeat existing mistakes faster."
            )
        else:
            what_will_work = (
                "Starting with a small assistant that drafts replies or checks documents while a team member approves the final result. "
                "Testing it on a handful of real past examples first will confirm quality before rolling it out widely."
            )
            what_wont = (
                "Letting software handle sensitive customer promises or messy, outdated records completely on its own will cause costly errors. "
                "Cleaning up outdated guides and keeping a person in charge of final sign-off is required."
            )

        cost_text = report.estimated_monthly_cost_inr
        if not cost_text or cost_text.strip().lower() == "unknown":
            what_it_will_cost = (
                "Exact monthly cost is not known yet because daily volume and budget still need to be confirmed. "
                "Once we have a rough daily count, we can give a clear monthly estimate in rupees before you commit."
            )
        else:
            what_it_will_cost = (
                f"Expected running cost is around {cost_text}, with room to keep bills lower by handling routine cases with simpler tools first."
            )

        return {
            "headline": "Plain-English Summary Before Building",
            "what_will_work": what_will_work,
            "what_wont": what_wont,
            "what_it_will_cost": what_it_will_cost,
        }

    draft = llm.complete_json(
        stage="client_brief",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_model=_BriefDraft,
        run_cost=run_cost,
        mock_factory=_mock_brief,
    )

    # Hard cap to guarantee strictly under 250 words total
    w1 = _trim_to_words(draft.what_will_work, 80)
    w2 = _trim_to_words(draft.what_wont, 80)
    w3 = _trim_to_words(draft.what_it_will_cost, 70)
    total = _count_words(draft.headline, w1, w2, w3)

    return ClientBrief(
        headline=_trim_to_words(draft.headline, 12),
        what_will_work=w1,
        what_wont=w2,
        what_it_will_cost=w3,
        word_count=total,
    )
