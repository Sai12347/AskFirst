from __future__ import annotations

from pathlib import Path

from app.llm import LLMClient
from app.schemas import InterviewTurn, Message, RunCost

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "interviewer.md"

MOCK_QUESTIONS: list[tuple[str, str, str]] = [
    (
        "affected",
        "Who is most affected by this problem day to day, and can you share a specific recent example of when it broke down?",
        "Identify who is impacted and ground the ask in a concrete recent example.",
    ),
    (
        "today",
        "Walk me through what happens today step by step—how many requests or cases hit this workflow, and how does the team handle them?",
        "Understand current workflow and volume.",
    ),
    (
        "outcome",
        "What would a good outcome look like as a concrete number in 90 days (e.g., hours saved, response time, error rate)?",
        "Anchor discovery to a measurable numeric target.",
    ),
    (
        "data",
        "What data already exists today (systems, formats, history), and how accurate or up to date is it?",
        "Assess data readiness and quality.",
    ),
    (
        "constraints",
        "What constraints do we need to respect around budget, data privacy/compliance, and target timeline?",
        "Capture hard constraints before scoping.",
    ),
    (
        "risk",
        "If an automated step gets an answer wrong 5% of the time, what is the real-world consequence?",
        "Determine accuracy stakes and human-in-the-loop requirement.",
    ),
]


def _format_transcript(initial_ask: str, messages: list[Message]) -> str:
    lines = [f"Initial client request: {initial_ask}", "", "Interview transcript so far:"]
    for m in messages:
        speaker = "Client" if m.role == "client" else "Consultant"
        lines.append(f"- {speaker}: {m.content}")
    return "\n".join(lines)


def _is_ready_reply(text: str) -> bool:
    normalized = text.strip().strip('"\'`').upper()
    return normalized in {"READY", "READY."}


def next_interview_turn(
    *,
    llm: LLMClient,
    initial_ask: str,
    messages: list[Message],
    questions_asked: int,
    run_cost: RunCost,
    min_questions: int = 5,
    max_questions: int = 8,
) -> InterviewTurn:
    if questions_asked >= max_questions:
        return InterviewTurn(
            done=True,
            question="READY. Generating your one-page scoping report and running the critic pass.",
            topic="complete",
            rationale="Reached max question limit.",
        )

    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        f"{_format_transcript(initial_ask, messages)}\n\n"
        f"Questions asked so far: {questions_asked} of max {max_questions}.\n"
        "Ask your next single question, or reply exactly READY. if you have enough."
    )

    def _mock() -> str:
        if questions_asked >= 6:
            return "READY."
        _, q, _ = MOCK_QUESTIONS[min(questions_asked, len(MOCK_QUESTIONS) - 1)]
        return q

    reply = llm.complete_text(
        stage="interviewer",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        run_cost=run_cost,
        mock_factory=_mock,
    )

    if _is_ready_reply(reply):
        if questions_asked < min_questions:
            topic, q, why = MOCK_QUESTIONS[min(questions_asked, len(MOCK_QUESTIONS) - 1)]
            return InterviewTurn(done=False, question=q, topic=topic, rationale=why)
        return InterviewTurn(
            done=True,
            question="READY. Generating your one-page scoping report and running the critic pass.",
            topic="complete",
            rationale="Interviewer returned READY.",
        )

    topic = MOCK_QUESTIONS[min(questions_asked, len(MOCK_QUESTIONS) - 1)][0]
    return InterviewTurn(done=False, question=reply, topic=topic, rationale="")
