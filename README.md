# AskFirst

**Scope the real problem before writing code.**

A client types a vague ask (*"we want AI for customer service"*). **AskFirst** interviews them one sharp question at a time (up to 8), synthesizes only stated facts into a strict Pydantic JSON scoping report, runs a skeptical critic pass (*"3 weakest assumptions, where AI is unnecessary, one cheaper non-AI alternative, and a corrected report"*), and saves full session history + token/cost tracking in SQLite.

## Features
- **Adaptive Discovery Interviewer** — One question at a time (max 8), never suggests solutions mid-interview, stops on `READY.`
- **Fact-Grounded Analyzer** — Strict Pydantic schema (`problem_statement`, `affected_users`, `current_process`, `success_metric`, `data_available`, `data_missing`, `risks[]`, `ai_needed`, `feasibility_score` 1–10, `recommended_first_build`, `estimated_monthly_cost_inr`, `eval_plan[]`, `open_questions[]`)
- **Skeptical Critic Pass** — Flags 3 weakest assumptions, where AI is unnecessary, proposes a cheaper non-AI alternative, and outputs a corrected report
- **Session History Sidebar** — Search, filter (`All` / `Done` / `Active`), resume in-progress interviews, view past reports, or delete sessions from SQLite
- **Report Exports & Transcript Drawer** — Copy Markdown, download `.md` / `.json`, Print / Save PDF, and inspect the exact Q&A transcript
- **Model-Agnostic LLM + Cost Tracking** — Gemini free tier by default, swappable to OpenAI or Anthropic via `LLM_PROVIDER`, with per-stage token/latency/USD tracking and built-in deterministic `mock` mode
- **Pytest + LLM-as-Judge Evals** — Scores reports against real client gold answers on problem accuracy, missing risks, realistic cost, and usefulness of the first build

## Quick Start

### 1. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173`.

### 3. Tests & Evals
```bash
pytest -c backend/pytest.ini backend/tests/test_api.py -v
python evals/run_evals.py
```
