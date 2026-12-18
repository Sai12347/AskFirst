from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app
from evals.run_evals import run_all_evals


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test_discovery.db"))
    return TestClient(app)


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["provider"] == "mock"


def test_full_interview_to_critic_report_flow(client: TestClient) -> None:
    create = client.post("/api/sessions", json={"initial_ask": "We want AI for customer service"})
    assert create.status_code == 201
    session = create.json()
    session_id = session["id"]
    assert session["status"] == "interviewing"
    assert session["questions_asked"] == 1
    assert len(session["messages"]) == 2

    answers = [
        "Agents manually answer 60% repetitive refund and shipping questions in Zendesk.",
        "About 800 tickets per day with 12 agents.",
        "Knowledge base is in Notion, some articles are outdated.",
        "Wrong refund info causes chargebacks so accuracy matters a lot.",
        "Reduce first response time by 35% in 90 days.",
        "Pilot budget $12k, 4 weeks, one backend engineer.",
    ]

    latest = session
    for ans in answers:
        resp = client.post(f"/api/sessions/{session_id}/answer", json={"answer": ans})
        assert resp.status_code == 200
        latest = resp.json()
        if latest["status"] == "completed":
            break

    assert latest["status"] == "completed"
    report = latest["report"]
    assert report is not None
    assert report["problem_statement"]
    assert report["affected_users"]
    assert report["current_process"]
    assert report["success_metric"]
    assert len(report["data_available"]) >= 1
    assert len(report["data_missing"]) >= 1
    assert len(report["risks"]) >= 2
    assert report["ai_needed"]["decision"] in {"yes", "no", "partly"}
    assert 1 <= report["feasibility_score"]["score"] <= 10
    assert report["recommended_first_build"]
    assert "estimated_monthly_cost_inr" in report
    assert len(report["eval_plan"]) >= 2
    assert len(report["open_questions"]) >= 1
    assert len(report["critic_review"]["weakest_assumptions"]) == 3
    assert len(report["critic_review"]["unnecessary_ai"]) >= 1
    assert report["critic_review"]["cheaper_non_ai_alternative"]
    assert report["run_cost"]["total_input_tokens"] > 0
    assert len(report["run_cost"]["calls"]) >= 3

    # Verify SQLite persistence & history listing + delete
    fetched = client.get(f"/api/sessions/{session_id}")
    assert fetched.status_code == 200
    assert fetched.json()["report"]["problem_statement"] == report["problem_statement"]

    listed = client.get("/api/sessions")
    assert listed.status_code == 200
    assert any(s["id"] == session_id for s in listed.json())

    deleted = client.delete(f"/api/sessions/{session_id}")
    assert deleted.status_code == 200
    assert deleted.json()["ok"] is True
    assert client.get(f"/api/sessions/{session_id}").status_code == 404


def test_eval_harness_passes_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    results = run_all_evals(provider="mock")
    assert len(results) == 5
    avg = sum(r["overall_score"] for r in results) / len(results)
    assert avg >= 4.0
