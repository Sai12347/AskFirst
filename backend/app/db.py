from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.schemas import (
    CostEstimateResponse,
    DataProfile,
    EvalRunCase,
    EvalRunRecord,
    Message,
    ReportFeedback,
    RunCost,
    ScopingReport,
    SessionState,
)


def get_db_path() -> str:
    return os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parent.parent / "discovery.db"))


class SessionStore:
    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or get_db_path()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    initial_ask TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'en',
                    status TEXT NOT NULL,
                    questions_asked INTEGER NOT NULL DEFAULT 0,
                    messages_json TEXT NOT NULL,
                    data_profile_json TEXT,
                    cost_estimate_json TEXT,
                    report_json TEXT,
                    share_token TEXT,
                    feedback_json TEXT,
                    cost_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "language" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN language TEXT NOT NULL DEFAULT 'en'")
            if "data_profile_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN data_profile_json TEXT")
            if "cost_estimate_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN cost_estimate_json TEXT")
            if "share_token" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN share_token TEXT")
            if "feedback_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN feedback_json TEXT")
            conn.commit()

    def save(self, session: SessionState) -> SessionState:
        session.updated_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    id, initial_ask, language, status, questions_asked,
                    messages_json, data_profile_json, cost_estimate_json, report_json, share_token, feedback_json, cost_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    language = excluded.language,
                    status = excluded.status,
                    questions_asked = excluded.questions_asked,
                    messages_json = excluded.messages_json,
                    data_profile_json = excluded.data_profile_json,
                    cost_estimate_json = excluded.cost_estimate_json,
                    report_json = excluded.report_json,
                    share_token = excluded.share_token,
                    feedback_json = excluded.feedback_json,
                    cost_json = excluded.cost_json,
                    updated_at = excluded.updated_at
                """,
                (
                    session.id,
                    session.initial_ask,
                    session.language,
                    session.status,
                    session.questions_asked,
                    json.dumps([m.model_dump() for m in session.messages]),
                    session.data_profile.model_dump_json() if session.data_profile else None,
                    session.cost_estimate.model_dump_json() if session.cost_estimate else None,
                    session.report.model_dump_json() if session.report else None,
                    session.share_token,
                    session.feedback.model_dump_json() if session.feedback else None,
                    session.run_cost.model_dump_json(),
                    session.created_at,
                    session.updated_at,
                ),
            )
            conn.commit()
        return session

    def get(self, session_id: str) -> Optional[SessionState]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        return self._row_to_session(row)

    def get_by_share_token(self, token: str) -> Optional[SessionState]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE share_token = ?", (token,)).fetchone()
        if not row:
            return None
        return self._row_to_session(row)

    def list_recent(self, limit: int = 50) -> list[SessionState]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_session(r) for r in rows]

    def delete(self, session_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> SessionState:
        messages = [Message(**m) for m in json.loads(row["messages_json"])]
        data_profile = (
            DataProfile.model_validate_json(row["data_profile_json"])
            if row["data_profile_json"]
            else None
        )
        cost_estimate = (
            CostEstimateResponse.model_validate_json(row["cost_estimate_json"])
            if row["cost_estimate_json"]
            else None
        )
        report = ScopingReport.model_validate_json(row["report_json"]) if row["report_json"] else None
        feedback = ReportFeedback.model_validate_json(row["feedback_json"]) if row["feedback_json"] else None
        run_cost = RunCost.model_validate_json(row["cost_json"])
        return SessionState(
            id=row["id"],
            initial_ask=row["initial_ask"],
            language=row["language"] if "language" in row.keys() and row["language"] else "en",
            status=row["status"],
            questions_asked=row["questions_asked"],
            messages=messages,
            data_profile=data_profile,
            cost_estimate=cost_estimate,
            report=report,
            share_token=row["share_token"],
            feedback=feedback,
            run_cost=run_cost,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class EvalRunStore:
    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or get_db_path()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS eval_runs (
                    id TEXT PRIMARY KEY,
                    prompt_version TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    case_count INTEGER NOT NULL,
                    avg_overall REAL NOT NULL,
                    avg_problem_accuracy REAL NOT NULL,
                    avg_missing_risks REAL NOT NULL,
                    avg_realistic_cost REAL NOT NULL,
                    avg_usefulness_of_first_build REAL NOT NULL,
                    total_cost_usd REAL NOT NULL,
                    cases_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_run(self, run: EvalRunRecord) -> EvalRunRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO eval_runs (
                    id, prompt_version, provider, model, case_count,
                    avg_overall, avg_problem_accuracy, avg_missing_risks,
                    avg_realistic_cost, avg_usefulness_of_first_build,
                    total_cost_usd, cases_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.id,
                    run.prompt_version,
                    run.provider,
                    run.model,
                    run.case_count,
                    run.avg_overall,
                    run.avg_problem_accuracy,
                    run.avg_missing_risks,
                    run.avg_realistic_cost,
                    run.avg_usefulness_of_first_build,
                    run.total_cost_usd,
                    json.dumps([c.model_dump() for c in run.cases]),
                    run.created_at,
                ),
            )
            conn.commit()
        return run

    def list_runs(self, limit: int = 50) -> list[EvalRunRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM eval_runs ORDER BY created_at ASC LIMIT ?", (limit,)
            ).fetchall()
        out: list[EvalRunRecord] = []
        for r in rows:
            cases = [EvalRunCase(**c) for c in json.loads(r["cases_json"])]
            out.append(
                EvalRunRecord(
                    id=r["id"],
                    prompt_version=r["prompt_version"],
                    provider=r["provider"],
                    model=r["model"],
                    case_count=r["case_count"],
                    avg_overall=r["avg_overall"],
                    avg_problem_accuracy=r["avg_problem_accuracy"],
                    avg_missing_risks=r["avg_missing_risks"],
                    avg_realistic_cost=r["avg_realistic_cost"],
                    avg_usefulness_of_first_build=r["avg_usefulness_of_first_build"],
                    total_cost_usd=r["total_cost_usd"],
                    cases=cases,
                    created_at=r["created_at"],
                )
            )
        return out
