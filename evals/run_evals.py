from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.analyzer import analyze_discovery
from app.critic import run_critic_pass
from app.db import EvalRunStore
from app.interviewer import MOCK_QUESTIONS
from app.llm import LLMClient
from app.schemas import EvalRunCase, EvalRunRecord, Message, RunCost
from evals.judge import judge_report

CASES_PATH = Path(__file__).resolve().parent / "cases.jsonl"
BASELINE_PATH = Path(__file__).resolve().parent / "baseline.json"
PROMPTS_DIR = BACKEND_DIR / "prompts"


def compute_prompt_version() -> str:
    h = hashlib.sha256()
    for p in sorted(PROMPTS_DIR.glob("*.md")):
        h.update(p.name.encode("utf-8"))
        h.update(p.read_bytes())
    return f"prompts-{h.hexdigest()[:8]}"


def load_baseline_threshold(baseline_path: Path = BASELINE_PATH) -> float:
    if not baseline_path.exists():
        return 4.0
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    return float(data.get("min_average_score", 4.0))


def execute_eval_run(
    *,
    provider: Optional[str] = None,
    prompt_version: Optional[str] = None,
    cases_path: Path = CASES_PATH,
    save: bool = True,
    db_path: Optional[str] = None,
) -> EvalRunRecord:
    llm = LLMClient(provider=provider)
    cases_out: list[EvalRunCase] = []

    with cases_path.open("r", encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    for case in cases:
        run_cost = RunCost()
        messages: list[Message] = [Message(role="client", content=case["vague_ask"], topic="intake")]
        for idx, ans in enumerate(case.get("answers", [])):
            topic, q, _ = MOCK_QUESTIONS[min(idx, len(MOCK_QUESTIONS) - 1)]
            messages.append(Message(role="interviewer", content=q, topic=topic))
            messages.append(Message(role="client", content=ans))

        case_lang = case.get("language", "en")
        draft = analyze_discovery(
            llm=llm,
            initial_ask=case["vague_ask"],
            messages=messages,
            run_cost=run_cost,
            language=case_lang,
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
        cases_out.append(
            EvalRunCase(
                id=case["id"],
                vague_ask=case["vague_ask"],
                overall_score=score.overall_score,
                problem_accuracy=score.problem_accuracy.score,
                missing_risks=score.missing_risks.score,
                realistic_cost=score.realistic_cost.score,
                usefulness_of_first_build=score.usefulness_of_first_build.score,
                ai_needed=report.ai_needed.decision,
                gold_ai_needed=bool(gold.get("ai_needed", True)),
                cost_usd=run_cost.total_cost_usd,
            )
        )

    n = max(1, len(cases_out))
    record = EvalRunRecord(
        id=f"run-{uuid.uuid4().hex[:8]}",
        prompt_version=prompt_version or compute_prompt_version(),
        provider=llm.provider,
        model=llm.model,
        case_count=len(cases_out),
        avg_overall=round(sum(c.overall_score for c in cases_out) / n, 2),
        avg_problem_accuracy=round(sum(c.problem_accuracy for c in cases_out) / n, 2),
        avg_missing_risks=round(sum(c.missing_risks for c in cases_out) / n, 2),
        avg_realistic_cost=round(sum(c.realistic_cost for c in cases_out) / n, 2),
        avg_usefulness_of_first_build=round(sum(c.usefulness_of_first_build for c in cases_out) / n, 2),
        total_cost_usd=round(sum(c.cost_usd for c in cases_out), 6),
        cases=cases_out,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    if save:
        EvalRunStore(db_path=db_path).save_run(record)

    return record


def run_all_evals(provider: str | None = None, cases_path: Path = CASES_PATH) -> list[dict]:
    rec = execute_eval_run(provider=provider, cases_path=cases_path, save=False)
    return [c.model_dump() for c in rec.cases]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AskFirst eval harness.")
    parser.add_argument("--mock", action="store_true", help="Force deterministic mock provider.")
    parser.add_argument("--prompt-version", default=None, help="Optional label for prompt_version.")
    parser.add_argument("--no-save", action="store_true", help="Skip saving run to SQLite.")
    args = parser.parse_args()

    provider = "mock" if args.mock else None
    threshold = load_baseline_threshold()
    record = execute_eval_run(
        provider=provider,
        prompt_version=args.prompt_version,
        save=not args.no_save,
    )

    print(
        f"\nAskFirst — Eval Run {record.id} | version={record.prompt_version} | "
        f"model={record.model} ({record.case_count} cases)"
    )
    print("-" * 92)
    for c in record.cases:
        print(
            f"{c.id} | avg={c.overall_score:.2f}/5 "
            f"(prob={c.problem_accuracy} risk={c.missing_risks} cost={c.realistic_cost} build={c.usefulness_of_first_build}) | "
            f"ai={c.ai_needed} (gold={c.gold_ai_needed}) | ${c.cost_usd:.5f}"
        )
    print("-" * 92)
    print(
        f"Average Score: {record.avg_overall:.2f}/5.00 | Baseline Threshold: {threshold:.2f}/5.00 | "
        f"Total Cost: ${record.total_cost_usd:.5f} | Saved to SQLite: {not args.no_save}\n"
    )
    if record.avg_overall < threshold:
        print(f"FAIL: Average score {record.avg_overall:.2f} dropped below baseline threshold {threshold:.2f}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
