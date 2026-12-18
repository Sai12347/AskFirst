from __future__ import annotations

import sys
from pathlib import Path

from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.llm import LLMClient
from app.schemas import RunCost, ScopingReport

JUDGE_PROMPT_PATH = BACKEND_DIR / "prompts" / "judge.md"


class CriterionScore(BaseModel):
    score: int = Field(..., ge=1, le=5)
    justification: str


class JudgeScore(BaseModel):
    problem_accuracy: CriterionScore
    missing_risks: CriterionScore
    realistic_cost: CriterionScore
    usefulness_of_first_build: CriterionScore
    overall_score: float = Field(..., ge=1.0, le=5.0)


def judge_report(
    *,
    llm: LLMClient,
    vague_ask: str,
    report: ScopingReport,
    gold: dict,
    run_cost: RunCost,
) -> JudgeScore:
    system_prompt = JUDGE_PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        f"Vague Ask: {vague_ask}\n\n"
        f"Gold Answer (real client ground truth):\n{gold}\n\n"
        f"Generated Scoping Report JSON:\n{report.model_dump_json(indent=2)}\n\n"
        "Score 1-5 on problem_accuracy, missing_risks, realistic_cost, and usefulness_of_first_build "
        "with one sentence of justification per score."
    )

    def _mock_judge() -> dict:
        report_blob = report.model_dump_json().lower()
        ai_needed_bool = report.ai_needed.decision != "no"
        ai_match = ai_needed_bool == bool(gold.get("ai_needed", True))
        must_terms = [t.lower() for t in gold.get("must_mention", [])]
        hits = sum(1 for t in must_terms if t in report_blob)

        prob_score = 5 if (len(report.problem_statement) > 30 and ai_match) else 4 if ai_match else 3
        risk_score = 5 if len(report.risks) >= 3 else 4 if len(report.risks) >= 2 else 3
        cost_score = 5 if report.estimated_monthly_cost_inr else 3
        build_score = 5 if (len(report.recommended_first_build) > 25 and ai_match) else 3
        overall = round((prob_score + risk_score + cost_score + build_score) / 4, 2)

        return {
            "problem_accuracy": {
                "score": prob_score,
                "justification": f"Diagnosed the underlying bottleneck and matched gold AI-need={ai_match} with {hits}/{len(must_terms)} key terms covered.",
            },
            "missing_risks": {
                "score": risk_score,
                "justification": f"Surfaced {len(report.risks)} concrete operational/data risks and {len(report.critic_review.weakest_assumptions)} critic assumptions.",
            },
            "realistic_cost": {
                "score": cost_score,
                "justification": f"Reported estimated monthly INR cost as '{report.estimated_monthly_cost_inr}' without inventing unsupported numbers.",
            },
            "usefulness_of_first_build": {
                "score": build_score,
                "justification": f"Proposed a concrete, testable first build backed by {len(report.eval_plan)} eval steps and a non-AI alternative.",
            },
            "overall_score": overall,
        }

    return llm.complete_json(
        stage="judge",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_model=JudgeScore,
        run_cost=run_cost,
        mock_factory=_mock_judge,
    )
