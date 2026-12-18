from __future__ import annotations

import json
import os
import secrets
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.analyzer import analyze_discovery
from app.client_brief import generate_client_brief
from app.cost_model import calculate_monthly_estimate
from app.critic import run_critic_pass
from app.data_check import profile_uploaded_file
from app.db import EvalRunStore, SessionStore
from app.interviewer import next_interview_turn
from app.llm import LLMClient
from app.schemas import (
    AnswerRequest,
    CostEstimateRequest,
    CostEstimateResponse,
    EvalRunRecord,
    FeedbackRequest,
    Message,
    PublicBriefResponse,
    ReportFeedback,
    RunCost,
    SessionCreateRequest,
    SessionState,
)

load_dotenv()

app = FastAPI(
    title="AskFirst API",
    version="1.1.0",
    description="AskFirst — adaptive client discovery interviews, critic-checked scoping reports, and session history.",
)

cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_store() -> SessionStore:
    return SessionStore()


def get_llm() -> LLMClient:
    return LLMClient()


@app.get("/api/health")
def health() -> dict:
    llm = get_llm()
    return {
        "ok": True,
        "provider": llm.provider,
        "model": llm.model,
        "database": get_store().db_path,
    }


@app.get("/api/sessions", response_model=list[SessionState])
def list_sessions() -> list[SessionState]:
    return get_store().list_recent(limit=50)


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    deleted = get_store().delete(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"ok": True, "deleted_id": session_id}


@app.post("/api/sessions", response_model=SessionState, status_code=201)
def create_session(payload: SessionCreateRequest) -> SessionState:
    store = get_store()
    llm = get_llm()
    now = datetime.now(timezone.utc).isoformat()
    run_cost = RunCost()

    messages = [Message(role="client", content=payload.initial_ask.strip(), topic="intake")]
    turn = next_interview_turn(
        llm=llm,
        initial_ask=payload.initial_ask.strip(),
        messages=messages,
        questions_asked=0,
        run_cost=run_cost,
        language=payload.language,
    )
    messages.append(Message(role="interviewer", content=turn.question, topic=turn.topic))

    session = SessionState(
        id=uuid.uuid4().hex[:12],
        initial_ask=payload.initial_ask.strip(),
        language=payload.language,
        status="interviewing",
        questions_asked=1,
        messages=messages,
        report=None,
        run_cost=run_cost,
        created_at=now,
        updated_at=now,
    )
    return store.save(session)


@app.get("/api/sessions/{session_id}", response_model=SessionState)
def get_session(session_id: str) -> SessionState:
    session = get_store().get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


def _finalize_report(session: SessionState, llm: LLMClient) -> SessionState:
    draft = analyze_discovery(
        llm=llm,
        initial_ask=session.initial_ask,
        messages=session.messages,
        run_cost=session.run_cost,
        language=session.language,
        data_profile=session.data_profile,
    )
    report = run_critic_pass(
        llm=llm,
        initial_ask=session.initial_ask,
        messages=session.messages,
        draft=draft,
        run_cost=session.run_cost,
    )
    report.client_brief = generate_client_brief(
        llm=llm,
        report=report,
        run_cost=session.run_cost,
    )
    session.report = report
    session.share_token = session.share_token or secrets.token_urlsafe(12)
    session.status = "completed"
    return session


async def _handle_data_upload(session_id: str, file: UploadFile) -> SessionState:
    store = get_store()
    session = store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    content = await file.read()
    try:
        profile = profile_uploaded_file(file.filename or "sample", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session.data_profile = profile
    if session.report is not None:
        session.report.data_readiness = profile.readiness
    return store.save(session)


@app.post("/api/sessions/{session_id}/data", response_model=SessionState)
@app.post("/sessions/{session_id}/data", response_model=SessionState)
async def upload_session_data(session_id: str, file: UploadFile = File(...)) -> SessionState:
    return await _handle_data_upload(session_id, file)


@app.post("/api/sessions/{session_id}/estimate", response_model=CostEstimateResponse)
@app.post("/sessions/{session_id}/estimate", response_model=CostEstimateResponse)
def estimate_session_cost(session_id: str, payload: CostEstimateRequest) -> CostEstimateResponse:
    store = get_store()
    session = store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if payload.avg_input_tokens is not None and payload.avg_output_tokens is not None:
        avg_in = payload.avg_input_tokens
        avg_out = payload.avg_output_tokens
    elif payload.avg_tokens is not None:
        avg_in = max(1, int(round(payload.avg_tokens * 0.70)))
        avg_out = max(1, payload.avg_tokens - avg_in)
    else:
        raise HTTPException(
            status_code=422,
            detail="Provide either avg_tokens or both avg_input_tokens and avg_output_tokens.",
        )

    try:
        estimate = calculate_monthly_estimate(
            daily_volume=payload.daily_volume,
            avg_input_tokens=avg_in,
            avg_output_tokens=avg_out,
            cheap_model_id=payload.cheap_model,
            strong_model_id=payload.strong_model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session.cost_estimate = estimate
    if session.report is not None:
        session.report.estimated_monthly_cost_inr = (
            f"₹{estimate.routing.monthly_cost_inr:,.2f}/mo (70/30 routing: "
            f"{estimate.routing.cheap_model} + {estimate.routing.strong_model})"
        )
    store.save(session)
    return estimate


@app.post("/api/sessions/{session_id}/answer", response_model=SessionState)
def submit_answer(session_id: str, payload: AnswerRequest) -> SessionState:
    store = get_store()
    session = store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status == "completed":
        return session

    llm = get_llm()
    session.messages.append(Message(role="client", content=payload.answer.strip()))

    turn = next_interview_turn(
        llm=llm,
        initial_ask=session.initial_ask,
        messages=session.messages,
        questions_asked=session.questions_asked,
        run_cost=session.run_cost,
        language=session.language,
        min_questions=session.min_questions,
        max_questions=session.max_questions,
    )

    if turn.done:
        session.messages.append(Message(role="interviewer", content=turn.question, topic="complete"))
        _finalize_report(session, llm)
    else:
        session.messages.append(Message(role="interviewer", content=turn.question, topic=turn.topic))
        session.questions_asked += 1

    return store.save(session)


@app.post("/api/sessions/{session_id}/generate", response_model=SessionState)
def generate_report_now(session_id: str) -> SessionState:
    store = get_store()
    session = store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status == "completed" and session.report is not None:
        return session

    llm = get_llm()
    _finalize_report(session, llm)
    return store.save(session)


@app.get("/api/share/{token}", response_model=PublicBriefResponse)
def get_public_brief_api(token: str) -> PublicBriefResponse:
    session = get_store().get_by_share_token(token)
    if not session or not session.report or not session.report.client_brief:
        raise HTTPException(status_code=404, detail="Shared brief not found")
    return PublicBriefResponse(
        share_token=token,
        created_at=session.updated_at,
        client_brief=session.report.client_brief,
    )


@app.get("/share/{token}")
def get_public_brief_or_spa(token: str, request: Request):
    accept = request.headers.get("accept", "")
    spa_index = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist" / "index.html"
    if "text/html" in accept and spa_index.exists():
        return FileResponse(spa_index)
    return get_public_brief_api(token)


def _get_eval_cases_path() -> Path:
    override = os.getenv("EVAL_CASES_PATH")
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent.parent / "evals" / "cases.jsonl"


def _append_thumbs_down_case(session: SessionState, note: str) -> str:
    case_id = f"fb-{session.id}"
    client_msgs = [m.content for m in session.messages if m.role == "client"]
    answers = client_msgs[1:] if len(client_msgs) > 1 else []
    ai_needed_bool = (
        session.report.ai_needed.decision != "no" if session.report else True
    )
    record = {
        "id": case_id,
        "source": "thumbs_down",
        "vague_ask": session.initial_ask,
        "answers": answers,
        "note": note,
        "gold": {
            "real_problem": session.report.problem_statement if session.report else session.initial_ask,
            "ai_needed": ai_needed_bool,
            "must_mention": [],
            "reviewer_note": note,
        },
    }
    cases_path = _get_eval_cases_path()
    cases_path.parent.mkdir(parents=True, exist_ok=True)
    with cases_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return case_id


@app.post("/api/sessions/{session_id}/feedback", response_model=SessionState)
@app.post("/sessions/{session_id}/feedback", response_model=SessionState)
def submit_feedback(session_id: str, payload: FeedbackRequest) -> SessionState:
    store = get_store()
    session = store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    note = payload.comment.strip()
    saved_case_id = None
    if payload.rating == "down":
        saved_case_id = _append_thumbs_down_case(session, note)

    session.feedback = ReportFeedback(
        rating=payload.rating,
        comment=note,
        saved_eval_case_id=saved_case_id,
    )
    return store.save(session)


@app.get("/api/evals", response_model=list[EvalRunRecord])
def list_eval_runs() -> list[EvalRunRecord]:
    return EvalRunStore().list_runs(limit=50)


@app.post("/api/evals/run", response_model=EvalRunRecord, status_code=201)
def trigger_eval_run(prompt_version: str | None = None, mock: bool = True) -> EvalRunRecord:
    repo_root = str(Path(__file__).resolve().parent.parent.parent)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    from evals.run_evals import execute_eval_run

    return execute_eval_run(
        provider="mock" if mock else None,
        prompt_version=prompt_version,
        save=True,
    )


_FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (_FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")


@app.get("/")
@app.get("/evals")
@app.get("/evals/")
def serve_spa_routes():
    index_file = _FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"name": "AskFirst API", "status": "running", "health": "/api/health"}
