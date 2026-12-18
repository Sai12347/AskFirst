# Case Study: Client Discovery Copilot

## 1. The Problem
Most AI engagements fail before a single line of code is written. Clients arrive with vague asks (*"we want AI for customer service"* or *"build us an AI forecasting tool"*), and teams jump straight into building RAG or agents without validating volume, data hygiene, failure cost, or whether a simpler non-AI workflow would solve 80% of the problem faster.

## 2. Solution & Architecture
**Client Discovery Copilot** turns a vague ask into a critic-reviewed, one-page scoping report through a structured 4-stage pipeline:

1. **Adaptive Interviewer (`backend/app/interviewer.py`)** — Asks one high-leverage question at a time (5–8 total) covering workflow bottlenecks, daily volume, data sources, error stakes, KPIs, and budget.
2. **Structured Analyzer (`backend/app/analyzer.py`)** — Converts the transcript into a Pydantic-validated `ScopingReportDraft` covering the real problem, required data, risks, feasibility, build/run cost, and phased test plan.
3. **Adversarial Critic Pass (`backend/app/critic.py`)** — Red-teams the draft with one mandatory question: *"Is AI even needed here?"* Returns a verdict (`proceed`, `simplify`, or `non_ai_first`) plus the strongest non-AI alternative.
4. **Cost Tracking & Persistence (`backend/app/llm.py`, `backend/app/db.py`)** — A model-agnostic wrapper (Gemini free tier by default, swappable to OpenAI or Anthropic) logs per-stage tokens, latency, and estimated USD run cost into SQLite.

## 3. Evaluation Harness (`evals/`)
Rather than judging output quality by vibes, `evals/run_evals.py` replays 5 real-world vague asks from `evals/cases.jsonl` (including two deliberate **non-AI-first** traps: a 15-email/day IT FAQ and a dirty-CRM sales forecast) and scores each report with an LLM-as-judge (`evals/judge.py`) across 4 dimensions:
- **Problem clarity** (did it diagnose the root bottleneck?)
- **AI judgment** (did it say "no" when rules/hygiene beat AI?)
- **Data & risks** (did it surface real prerequisites and failure modes?)
- **Testability** (did it define measurable offline + pilot metrics?)

## 4. Key Engineering Takeaways
- **Separation of Analyzer and Critic** dramatically improves honesty: asking a single prompt to both propose and critique a solution produces timid caveats, whereas a dedicated critic pass surfaces concrete non-AI baselines.
- **Pydantic structured outputs + model-agnostic HTTP client** keep provider swaps to a single env var (`LLM_PROVIDER=gemini|openai|anthropic|mock`) and allow deterministic CI testing without live API keys.
- **Per-run cost visibility** in the final report teaches clients to think about token economics from day one.
