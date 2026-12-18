# AskFirst

> **Scope the real problem before writing a single line of code.**
>
> A client types a vague ask (*"we want AI for customer service"*). **AskFirst** interviews them one sharp question at a time in **English, Hindi, or Telugu**, turns only stated facts into a Pydantic-validated scoping report, red-teams it with a skeptical **Critic pass** (*"is AI even needed here?"*), profiles real **CSV / XLSX / PDF** data samples for quality & PII, estimates **monthly INR production costs** (including 70/30 model routing), and writes a **<250-word plain-English Client Brief** shareable via a read-only link.

### Live Links
- **Live Demo (Render):** [https://askfirst-yqiz.onrender.com](https://askfirst-yqiz.onrender.com) *(free tier may take ~30–50s to wake on first visit)*
- **Live Evals Dashboard:** [https://askfirst-yqiz.onrender.com/evals](https://askfirst-yqiz.onrender.com/evals)
- **API Health Check:** [https://askfirst-yqiz.onrender.com/api/health](https://askfirst-yqiz.onrender.com/api/health)
- **GitHub Repository:** [https://github.com/Sai12347/AskFirst](https://github.com/Sai12347/AskFirst)

---

## Screenshots

| Multilingual Intake & Session History | Public Read-Only Client Brief (`/share/{token}`) |
|---|---|
| ![AskFirst Intake & History](docs/screenshots/intake.png) | ![AskFirst Public Client Brief](docs/screenshots/share-brief.png) |

| Evals Dashboard (`/evals` — Line Chart & Side-by-Side Run Comparison) |
|---|
| ![AskFirst Evals Dashboard](docs/screenshots/evals.png) |

---

## Eval Results (10 Real-World Cases)

AskFirst ships with a Pytest + LLM-as-judge evaluation harness (`evals/cases.jsonl`, `evals/judge.py`, `evals/run_evals.py`) that runs on every push via [GitHub Actions](.github/workflows/evals.yml) and fails CI if the average score drops below `evals/baseline.json` (**4.00 / 5.00**).

| Eval Suite | Cases | Languages | Avg Overall | Problem Accuracy | Missing Risks | Realistic Cost | First Build | Avg Cost / Session |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| **CI Mock Baseline (`v1.2-multilingual`)** | **10** (6 AI-fit, 4 non-AI traps) | 5 EN · 2 HI · 3 TE | **5.00 / 5.00** | 5.00 | 5.00 | 5.00 | 5.00 | `$0.00000` (mock) / `~$0.0018` (`gemini-2.5-flash` ref) |

- **Non-AI traps tested (`ai_needed: no`):** 15-email/day internal IT FAQ (`cs-02`), dirty-CRM sales forecasting (`cs-04`), 12-msg/day coaching institute FAQ in Hindi (`cs-07`), and 10-bill/day hardware shop stock notebook in Telugu (`cs-10`).
- **Thumbs-down regression flywheel:** Clicking **👎 Needs Work** on any generated report automatically appends the session and reviewer note to `evals/cases.jsonl` as a new regression case (`fb-<session_id>`).

---

## How It Works (Architecture & Pipeline)

```mermaid
flowchart LR
  Intake["1. Intake (EN / HI / TE)"] --> Int["2. Interviewer Agent (5–8 Qs, stops on READY.)"]
  Int --> Ana["3. Analyzer Agent (Strict Pydantic JSON, no invented numbers)"]
  Data["CSV / XLSX / PDF Sample"] --> Prof["data_check.py (Rows, Missing %, Dup %, PII)"]
  Prof --> Ana
  Ana --> Crit["4. Critic Pass (3 weakest assumptions + non-AI alt + corrected report)"]
  Crit --> Brief["5. Client Brief (<250 words, plain English)"]
  Brief --> Share["Read-Only /share/{token}"]
  Crit --> Cost["cost_model.py (Monthly INR + 70/30 Routing)"]
  Crit --> FB["Thumbs Up/Down -> evals/cases.jsonl -> GitHub Actions CI"]
```

### Core Capabilities
1. **Multilingual Adaptive Interviewer (`backend/app/interviewer.py`, `backend/prompts/interviewer.md`)**
   - Asks **one question at a time** (max 8) in **English**, **Hindi (`हिन्दी`)**, or **Telugu (`తెలుగు`)**.
   - Never suggests solutions during discovery; probes vague answers for a specific recent example; stops early with `READY.` when enough facts are gathered.
2. **Fact-Grounded Analyzer (`backend/app/analyzer.py`, `backend/prompts/analyzer.md`)**
   - Outputs strict Pydantic v2 JSON (`problem_statement`, `affected_users`, `current_process`, `success_metric`, `data_available`, `data_missing`, `risks[]`, `ai_needed` `yes/no/partly`, `feasibility_score` `1–10`, `recommended_first_build`, `estimated_monthly_cost_inr`, `eval_plan[]`, `open_questions[]`).
   - Enforces grounding: uses only facts from the interview and writes `"unknown"` instead of inventing numbers.
   - Keeps the structured report in English and adds a `translated_summary` in Hindi or Telugu for non-English sessions.
3. **Skeptical Critic Pass (`backend/app/critic.py`, `backend/prompts/critic.md`)**
   - Lists the **3 weakest assumptions**, flags **where AI is unnecessary**, proposes **one cheaper non-AI alternative**, and returns a **corrected report** in the same JSON schema.
4. **Plain-English Client Brief & Public Share Route (`backend/app/client_brief.py`, `/share/{token}`)**
   - Summarizes the corrected report in **under 250 words** with zero technical jargon under three headings: **What will work**, **What won't**, and **What it will cost**.
   - Generates a read-only public URL (`/share/{token}`) showing **only** this brief, with a one-click **Copy Link** button.
5. **Data Readiness Profiler (`backend/app/data_check.py`, `POST /sessions/{id}/data`)**
   - Accepts **CSV**, **XLSX** (`openpyxl`), or **PDF** (`pypdf`) samples up to 10 MB.
   - Profiles row count, missing-value rate, duplicate rate, and detects personal data (**email**, **phone**, and **12-digit Aadhaar-like patterns** without storing raw PII).
   - Produces a `data_readiness` score (`1–10`), `issues[]`, and `fixes[]` directly inside the scoping report.
6. **Monthly INR Cost Model & 70/30 Routing (`backend/app/cost_model.py`, `backend/app/model_pricing.json`)**
   - Takes daily volume and average tokens (`POST /sessions/{id}/estimate`) and computes monthly USD & **INR** spend across 6 models (`Gemini 2.5 Flash`, `GPT-4o mini`, `Claude 3.5 Haiku`, `Gemini 2.5 Pro`, `GPT-4o`, `Claude 3.5 Sonnet`) plus a **70% cheap / 30% strong routing setup** with savings percentage.
7. **Session History, Exports & Evals Dashboard (`SQLite` + `/evals`)**
   - Persists sessions, reports, data profiles, cost estimates, feedback, and eval runs in SQLite.
   - History sidebar with search, status filters (`All` / `Done` / `Active`), transcript viewer, and **Copy MD / Export `.md` / Export `.json` / Print PDF**.
   - `/evals` dashboard plots average scores per run on an SVG line chart and compares any two runs side by side with deltas.

---

## Tech Stack & Project Structure

- **Backend:** Python 3.10+, FastAPI, Pydantic v2, SQLite, `httpx`, `openpyxl`, `pypdf`
- **LLM Layer:** Model-agnostic wrapper (`backend/app/llm.py`) supporting **Gemini** (free tier default), **OpenAI**, **Anthropic**, and deterministic **`mock`** mode with per-stage token/latency/USD tracking
- **Frontend:** React 19 + TypeScript + Vite
- **Testing & CI:** Pytest (9 automated tests), LLM-as-judge eval harness (10 cases), GitHub Actions (`.github/workflows/evals.yml`)
- **Deploy:** Single-URL multi-stage `Dockerfile` + `render.yaml` (and optional `frontend/vercel.json`)

```text
AskFirst/
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI routes + SPA static serving
│   │   ├── llm.py              # Model-agnostic wrapper (Gemini/OpenAI/Anthropic/Mock) + cost tracker
│   │   ├── interviewer.py      # Adaptive EN/HI/TE interviewer (max 8 Qs, READY. stop)
│   │   ├── analyzer.py         # Fact-grounded Pydantic scoping report synthesis
│   │   ├── critic.py           # Skeptical critic pass + corrected report
│   │   ├── client_brief.py     # <250-word plain-English brief generator
│   │   ├── data_check.py       # CSV / XLSX / PDF profiler + PII detector
│   │   ├── cost_model.py       # Monthly INR estimator + 70/30 routing calculator
│   │   ├── model_pricing.json  # Configurable $/1M token price table
│   │   ├── db.py               # SQLite persistence (sessions + eval_runs)
│   │   └── schemas.py          # Pydantic v2 models
│   ├── prompts/                # interviewer.md, analyzer.md, critic.md, client_brief.md, judge.md
│   ├── tests/test_api.py       # 9 automated API, pipeline, data-check, cost, share, and eval tests
│   ├── .env.example            # Env template (no secrets committed)
│   └── requirements.txt
├── evals/
│   ├── cases.jsonl             # 10 vague asks (5 EN, 2 HI, 3 TE) + gold answers
│   ├── baseline.json           # CI score threshold (4.00/5.00)
│   ├── judge.py                # 4-criterion LLM-as-judge scorer
│   └── run_evals.py            # CLI eval runner + SQLite run logger
├── frontend/src/
│   ├── App.tsx                 # Multilingual intake, chat UI, history sidebar, routing
│   ├── components/
│   │   ├── ReportView.tsx      # Overview, Client Brief, Cost tabs + Data Readiness + Feedback
│   │   ├── PublicBriefView.tsx # Read-only /share/{token} view
│   │   └── EvalsPage.tsx       # /evals line chart + side-by-side comparison table
│   ├── api.ts & types.ts
├── docs/
│   ├── case-study.md           # 1-page architecture write-up
│   └── screenshots/            # UI screenshots
├── .github/workflows/evals.yml # CI workflow running Pytest + mock eval baseline gate
├── Dockerfile                  # Multi-stage Node + Python production build
└── render.yaml                 # Render Blueprint config
```

---

## REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Active LLM provider, model, and SQLite DB status |
| `GET` | `/api/sessions` | List recent discovery sessions (for History sidebar) |
| `POST` | `/api/sessions` | Start a new discovery session (`initial_ask`, `language`: `en\|hi\|te`) |
| `GET` | `/api/sessions/{id}` | Fetch session state, transcript, data profile, cost estimate, and report |
| `DELETE` | `/api/sessions/{id}` | Delete a saved session |
| `POST` | `/api/sessions/{id}/answer` | Submit client answer; returns next question or auto-generates report |
| `POST` | `/api/sessions/{id}/generate` | Run Analyzer → Critic → Client Brief immediately |
| `POST` | `/sessions/{id}/data` | Upload CSV, XLSX, or PDF sample; profiles quality, PII, and `data_readiness` |
| `POST` | `/sessions/{id}/estimate` | Calculate monthly INR cost per model + 70/30 routing setup |
| `POST` | `/sessions/{id}/feedback` | Save thumbs up/down + note (thumbs-down appends to `evals/cases.jsonl`) |
| `GET` | `/share/{token}` | Public read-only plain-English Client Brief (HTML in browser, JSON via API) |
| `GET` | `/api/evals` | List saved eval runs from SQLite |
| `POST` | `/api/evals/run` | Trigger and persist a new eval run |

---

## Local Setup & Running

### 1. Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env            # Optional: add GEMINI_API_KEY (runs in mock mode without it)
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173` (and `http://127.0.0.1:5173/evals`).

### 3. Run Tests & Evals
```bash
# Run all 9 automated tests
pytest -c backend/pytest.ini backend/tests/test_api.py -v

# Run 10-case eval harness in mock mode (saves run to SQLite & checks baseline.json)
python evals/run_evals.py --mock
```

### 4. Deploy on Render (Single URL)
Connect this repo in Render as a **Docker Web Service** using `./Dockerfile` (or **New → Blueprint** with `render.yaml`) and set `GEMINI_API_KEY` (optional).

---

## Where It Fails (Known Limitations)

Being honest about failure modes matters more than hiding them:

1. **Mock-mode evals test pipeline integrity, not live LLM quality:** CI runs `--mock` so builds stay free and deterministic (`5.00/5.00`), which catches schema, routing, and regression bugs—but real prompt quality must still be periodically measured with a live `GEMINI_API_KEY` or `OPENAI_API_KEY`.
2. **Scanned / image-only PDFs:** `data_check.py` extracts embedded text via `pypdf`. Purely scanned PDFs without an OCR text layer will report `0` extractable rows and a low readiness score until run through OCR.
3. **Regex-based PII detection has edge cases:** Email, Indian/international phone, and 12-digit Aadhaar-like patterns catch common leaks quickly, but can trigger false positives on 12-digit order/tracking IDs or miss unstructured PII like street addresses and names.
4. **Ephemeral SQLite on Render's free tier:** SQLite (`discovery.db`) resets whenever Render restarts or redeploys a free-tier container; production multi-user use should attach a persistent disk or PostgreSQL.
5. **No authentication on History or `/evals`:** Currently built as a single-team/demo workspace; multi-tenant deployments should add auth before exposing session history.
6. **Static model pricing table:** `backend/app/model_pricing.json` and the `USD -> INR` exchange rate are maintained in config rather than fetched live, so pricing should be updated as providers revise rates.

---

*See [docs/case-study.md](docs/case-study.md) for the 1-page design & engineering write-up.*
