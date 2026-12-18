from __future__ import annotations

from pathlib import Path

from app.llm import LLMClient
from app.schemas import InterviewTurn, LanguageCode, Message, RunCost

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "interviewer.md"

LANGUAGE_LABELS: dict[str, str] = {
    "en": "English",
    "hi": "Hindi (हिन्दी)",
    "te": "Telugu (తెలుగు)",
}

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

MOCK_QUESTIONS_HI: list[tuple[str, str, str]] = [
    (
        "affected",
        "इस समस्या से रोज़ाना सबसे ज़्यादा कौन प्रभावित होता है? क्या आप हाल की किसी एक घटना का उदाहरण दे सकते हैं?",
        "Identify affected users in Hindi.",
    ),
    (
        "today",
        "अभी यह काम कैसे होता है—रोज़ लगभग कितने अनुरोध या केस आते हैं और आपकी टीम उन्हें कैसे संभालती है?",
        "Understand workflow and volume in Hindi.",
    ),
    (
        "outcome",
        "अगले 90 दिनों में आप किस ठोस संख्या (जैसे बचाए गए घंटे, रिस्पॉन्स टाइम या त्रुटि दर) को सफलता मानेंगे?",
        "Anchor numeric success metric in Hindi.",
    ),
    (
        "data",
        "आज आपके पास कौन-सा डेटा उपलब्ध है (किस सिस्टम या फ़ॉर्मेट में) और वह कितना सही व अपडेटेड है?",
        "Assess data readiness in Hindi.",
    ),
    (
        "constraints",
        "बजट (रुपये में), डेटा प्राइवेसी/सुरक्षा और समय-सीमा को लेकर आपकी क्या सीमाएँ हैं?",
        "Capture constraints in Hindi.",
    ),
    (
        "risk",
        "अगर कोई ऑटोमेटेड जवाब 5% बार गलत हो जाए, तो बिज़नेस या ग्राहकों पर इसका क्या असर पड़ेगा?",
        "Assess error stakes in Hindi.",
    ),
]

MOCK_QUESTIONS_TE: list[tuple[str, str, str]] = [
    (
        "affected",
        "ఈ సమస్య వల్ల రోజూ ఎవరు ఎక్కువగా ఇబ్బంది పడుతున్నారు? ఇటీవల జరిగిన ఒక నిర్దిష్ట ఉదాహరణ చెప్పగలరా?",
        "Identify affected users in Telugu.",
    ),
    (
        "today",
        "ప్రస్తుతం ఈ పని ఎలా జరుగుతోంది—రోజుకు సుమారు ఎన్ని అభ్యర్థనలు లేదా కేసులు వస్తాయి మరియు మీ బృందం వాటిని ఎలా నిర్వహిస్తోంది?",
        "Understand workflow and volume in Telugu.",
    ),
    (
        "outcome",
        "రాబోయే 90 రోజుల్లో ఏ ఖచ్చితమైన సంఖ్య (ఉదాహరణకు ఆదా అయిన గంటలు, స్పందన సమయం, తప్పుల శాతం) మారితే దీనిని విజయంగా భావిస్తారు?",
        "Anchor numeric success metric in Telugu.",
    ),
    (
        "data",
        "ప్రస్తుతం మీ వద్ద ఎలాంటి డేటా ఉంది (ఏ సిస్టమ్ లేదా ఫార్మాట్‌లో), అది ఎంతవరకు ఖచ్చితంగా మరియు అప్‌డేట్‌గా ఉంది?",
        "Assess data readiness in Telugu.",
    ),
    (
        "constraints",
        "బడ్జెట్ (రూపాయల్లో), డేటా గోప్యత/నిబంధనలు మరియు గడువు విషయంలో మనం పాటించాల్సిన పరిమితులు ఏమిటి?",
        "Capture constraints in Telugu.",
    ),
    (
        "risk",
        "ఆటోమేటెడ్ సిస్టమ్ 5% సార్లు తప్పు సమాధానం ఇస్తే, వ్యాపారం లేదా కస్టమర్లపై దాని అసలు ప్రభావం ఏమిటి?",
        "Assess error stakes in Telugu.",
    ),
]


def _questions_for_language(language: LanguageCode) -> list[tuple[str, str, str]]:
    if language == "hi":
        return MOCK_QUESTIONS_HI
    if language == "te":
        return MOCK_QUESTIONS_TE
    return MOCK_QUESTIONS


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
    language: LanguageCode = "en",
    min_questions: int = 5,
    max_questions: int = 8,
) -> InterviewTurn:
    q_bank = _questions_for_language(language)
    lang_label = LANGUAGE_LABELS.get(language, "English")

    if questions_asked >= max_questions:
        return InterviewTurn(
            done=True,
            question="READY. Generating your one-page scoping report and running the critic pass.",
            topic="complete",
            rationale="Reached max question limit.",
        )

    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        f"Interview language: {lang_label}. Ask your question strictly in {lang_label} "
        "(unless you have enough information, in which case reply exactly: READY.).\n\n"
        f"{_format_transcript(initial_ask, messages)}\n\n"
        f"Questions asked so far: {questions_asked} of max {max_questions}.\n"
        f"Ask your next single question in {lang_label}, or reply exactly READY. if you have enough."
    )

    def _mock() -> str:
        if questions_asked >= 6:
            return "READY."
        _, q, _ = q_bank[min(questions_asked, len(q_bank) - 1)]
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
            topic, q, why = q_bank[min(questions_asked, len(q_bank) - 1)]
            return InterviewTurn(done=False, question=q, topic=topic, rationale=why)
        return InterviewTurn(
            done=True,
            question="READY. Generating your one-page scoping report and running the critic pass.",
            topic="complete",
            rationale="Interviewer returned READY.",
        )

    topic = q_bank[min(questions_asked, len(q_bank) - 1)][0]
    return InterviewTurn(done=False, question=reply, topic=topic, rationale="")
