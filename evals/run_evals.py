from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.analyzer import analyze_discovery
from app.critic import run_critic_pass
from app.interviewer import MOCK_QUESTIONS
from app.llm import LLMClient
from app.schemas import Message, RunCost
from evals.judge import judge_report

CASES_PATH = Path(__file__).resolve().parent / "cases.jsonl"
BASELINE_PATH = Path(__file__).resolve().parent / "baseline.json"


def load_baseline_threshold(baseline_path: Path = BASELINE_PATH) -> float:
    if not baseline_path.exists():
        return 4.0
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    return float(data.get("min_average_score", 4.0))


def run_all_evals(provider: str | None = None, cases_path: Path = CASES_PATH) -> list[dict]:
    llm = LLMClient(provider=provider)
    results: list[dict] = []

    with cases_path.open("r", encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    for case in cases:
        run_cost = RunCost()
        messages: list[Message] = [Message(role="client", content=case["vague_ask"], topic="intake")]
        for idx, ans in enumerate(case.get("answers", [])):
            topic, q, _ = MOCK_QUESTIONS[min(idx, len(MOCK_QUESTIONS) - 1)]
            messages.append(Message(role="interviewer", content=q, topic=topic))
            messages.append(Message(role="client", content=ans))

        draft = analyze_discovery(
            llm=llm,
            initial_ask=case["vague_ask"],
            messages=messages,
            run_cost=run_cost,
        )
        report = run_critic_pass(
            llm=llm,
            initial_ask=case["vague_ask"],
            messages=messages,
            draft=draft,
            run_cost=run_cost,
        )
        gold = case.get("gold") or {"real_problem": case.get("note", ""), "ai_needed": True, "must_mention": []}
        score = judge_report(
            llm=llm,
            vague_ask=case["vague_ask"],
            report=report,
            gold=gold,
            run_cost=run_cost,
        )
        results.append(
            {
                "id": case["id"],
                "vague_ask": case["vague_ask"],
                "overall_score": score.overall_score,
                "problem_accuracy": score.problem_accuracy.score,
                "missing_risks": score.missing_risks.score,
                "realistic_cost": score.realistic_cost.score,
                "usefulness_of_first_build": score.usefulness_of_first_build.score,
                "verdict": report.ai_needed.decision,
                "ai_needed": report.ai_needed.decision,
                "gold_ai_needed": gold.get("ai_needed", True),
                "cost_usd": run_cost.total_cost_usd,
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AskFirst eval harness.")
    parser.add_argument("--mock", action="store_true", help="Force deterministic mock provider.")
    args = parser.parse_args()

    provider = "mock" if args.mock else None
    threshold = load_baseline_threshold()
    results = run_all_evals(provider=provider)
    avg = sum(r["overall_score"] for r in results) / max(1, len(results))
    total_cost = sum(r["cost_usd"] for r in results)

    print(f"\nAskFirst — Eval Results ({len(results)} cases)")
    print("-" * 92)
    for r in results:
        print(
            f"{r['id']} | avg={r['overall_score']:.2f}/5 "
            f"(prob={r['problem_accuracy']} risk={r['missing_risks']} cost={r['realistic_cost']} build={r['usefulness_of_first_build']}) | "
            f"ai={r['ai_needed']} (gold={r['gold_ai_needed']}) | ${r['cost_usd']:.5f}"
        )
    print("-" * 92)
    print(
        f"Average Score: {avg:.2f}/5.00 | Baseline Threshold: {threshold:.2f}/5.00 | "
        f"Total Eval Run Cost: ${total_cost:.5f}\n"
    )
    if avg < threshold:
        print(f"FAIL: Average score {avg:.2f} dropped below baseline threshold {threshold:.2f}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
