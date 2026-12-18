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
    assert len(results) == 10
    avg = sum(r["overall_score"] for r in results) / len(results)
    assert avg >= 4.0


def test_data_check_csv_xlsx_pdf_endpoints(client: TestClient) -> None:
    import io
    from openpyxl import Workbook
    from pypdf import PdfWriter

    create = client.post("/api/sessions", json={"initial_ask": "We want AI for support triage"})
    assert create.status_code == 201
    session_id = create.json()["id"]

    # 1. CSV upload via POST /sessions/{id}/data (with duplicates, missing cells, email, phone, Aadhaar)
    csv_bytes = (
        "customer,email,phone,id_doc,ticket\n"
        "Asha,asha@example.com,+91 9876543210,2345 6789 0123,Refund delayed\n"
        "Asha,asha@example.com,+91 9876543210,2345 6789 0123,Refund delayed\n"
        "Ravi,,9123456789,,Login broken\n"
    ).encode("utf-8")
    res_csv = client.post(
        f"/sessions/{session_id}/data",
        files={"file": ("tickets.csv", csv_bytes, "text/csv")},
    )
    assert res_csv.status_code == 200
    profile = res_csv.json()["data_profile"]
    assert profile["file_type"] == "csv"
    assert profile["row_count"] == 3
    assert profile["missing_value_rate"] > 0
    assert profile["duplicate_rate"] > 0
    assert profile["pii_detected"]["emails"] == 2
    assert profile["pii_detected"]["phones"] == 3
    assert profile["pii_detected"]["aadhaar_like"] == 2
    assert 1 <= profile["readiness"]["score"] <= 10
    assert len(profile["readiness"]["issues"]) >= 2
    assert len(profile["readiness"]["fixes"]) >= 2

    # Generate report and confirm data_readiness flows into the Pydantic report
    gen = client.post(f"/api/sessions/{session_id}/generate")
    assert gen.status_code == 200
    assert gen.json()["report"]["data_readiness"]["score"] == profile["readiness"]["score"]

    # 2. XLSX upload via POST /api/sessions/{id}/data
    wb = Workbook()
    ws = wb.active
    ws.append(["name", "email", "notes"])
    ws.append(["Kiran", "kiran@corp.in", "Order status"])
    ws.append(["Meera", None, "Address change"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    res_xlsx = client.post(
        f"/api/sessions/{session_id}/data",
        files={"file": ("sample.xlsx", xlsx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res_xlsx.status_code == 200
    assert res_xlsx.json()["data_profile"]["file_type"] == "xlsx"
    assert res_xlsx.json()["data_profile"]["row_count"] == 2
    assert res_xlsx.json()["data_profile"]["pii_detected"]["emails"] == 1

    # 3. PDF upload
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    res_pdf = client.post(
        f"/sessions/{session_id}/data",
        files={"file": ("sample.pdf", pdf_buf.getvalue(), "application/pdf")},
    )
    assert res_pdf.status_code == 200
    assert res_pdf.json()["data_profile"]["file_type"] == "pdf"
    assert 1 <= res_pdf.json()["data_profile"]["readiness"]["score"] <= 10


def test_monthly_cost_estimate_and_routing(client: TestClient) -> None:
    create = client.post("/api/sessions", json={"initial_ask": "We want AI for support triage"})
    assert create.status_code == 201
    session_id = create.json()["id"]

    # Shorthand avg_tokens payload via POST /sessions/{id}/estimate
    res = client.post(
        f"/sessions/{session_id}/estimate",
        json={"daily_volume": 1000, "avg_tokens": 1500},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["monthly_requests"] == 30000
    assert data["avg_input_tokens"] + data["avg_output_tokens"] == 1500
    assert len(data["models"]) >= 6
    assert data["routing"]["cheap_share"] == 0.7
    assert data["routing"]["strong_share"] == 0.3
    assert data["routing"]["monthly_cost_inr"] > 0
    assert data["routing"]["savings_vs_strong_pct"] > 50

    # Explicit avg_input_tokens + avg_output_tokens via POST /api/sessions/{id}/estimate
    res2 = client.post(
        f"/api/sessions/{session_id}/estimate",
        json={
            "daily_volume": 500,
            "avg_input_tokens": 800,
            "avg_output_tokens": 300,
            "cheap_model": "gpt-4o-mini",
            "strong_model": "gpt-4o",
        },
    )
    assert res2.status_code == 200
    d2 = res2.json()
    assert d2["routing"]["cheap_model"] == "GPT-4o mini"
    assert d2["routing"]["strong_model"] == "GPT-4o"

    # Verify persisted on session
    fetched = client.get(f"/api/sessions/{session_id}").json()
    assert fetched["cost_estimate"]["monthly_requests"] == 15000


def test_client_brief_and_public_share_route(client: TestClient) -> None:
    create = client.post("/api/sessions", json={"initial_ask": "We want AI for customer service"})
    assert create.status_code == 201
    session_id = create.json()["id"]

    gen = client.post(f"/api/sessions/{session_id}/generate")
    assert gen.status_code == 200
    session = gen.json()
    token = session["share_token"]
    assert token

    brief = session["report"]["client_brief"]
    assert brief is not None
    assert brief["word_count"] < 250
    assert brief["what_will_work"]
    assert brief["what_wont"]
    assert brief["what_it_will_cost"]

    # Public read-only route /share/{token} returns ONLY the client brief
    pub = client.get(f"/share/{token}")
    assert pub.status_code == 200
    body = pub.json()
    assert set(body.keys()) == {"share_token", "created_at", "client_brief"}
    assert body["client_brief"]["what_will_work"] == brief["what_will_work"]
    assert "messages" not in body
    assert "critic_review" not in body

    # /api/share/{token} also works; unknown token returns 404
    assert client.get(f"/api/share/{token}").status_code == 200
    assert client.get("/share/nonexistent-token").status_code == 404


def test_feedback_thumbs_down_appends_eval_case(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    temp_cases = tmp_path / "cases.jsonl"
    monkeypatch.setenv("EVAL_CASES_PATH", str(temp_cases))

    create = client.post("/api/sessions", json={"initial_ask": "We want AI for invoice approval"})
    assert create.status_code == 201
    session_id = create.json()["id"]
    client.post(f"/api/sessions/{session_id}/answer", json={"answer": "Finance checks 300 invoices per week."})
    client.post(f"/api/sessions/{session_id}/generate")

    # Thumbs-up does not append to cases.jsonl
    up = client.post(
        f"/api/sessions/{session_id}/feedback",
        json={"rating": "up", "comment": "Looks great"},
    )
    assert up.status_code == 200
    assert up.json()["feedback"]["rating"] == "up"
    assert up.json()["feedback"]["saved_eval_case_id"] is None
    assert not temp_cases.exists()

    # Thumbs-down appends session + note to cases.jsonl
    down = client.post(
        f"/sessions/{session_id}/feedback",
        json={"rating": "down", "comment": "Missed ERP approval threshold risk"},
    )
    assert down.status_code == 200
    fb = down.json()["feedback"]
    assert fb["rating"] == "down"
    assert fb["saved_eval_case_id"] == f"fb-{session_id}"
    assert temp_cases.exists()

    lines = [json.loads(line) for line in temp_cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    assert lines[0]["id"] == f"fb-{session_id}"
    assert lines[0]["note"] == "Missed ERP approval threshold risk"
    assert lines[0]["vague_ask"] == "We want AI for invoice approval"


def test_eval_runs_saved_to_sqlite_and_listed(client: TestClient) -> None:
    r1 = client.post("/api/evals/run?prompt_version=v1.0-baseline&mock=true")
    assert r1.status_code == 201
    run1 = r1.json()
    assert run1["prompt_version"] == "v1.0-baseline"
    assert run1["case_count"] == 10
    assert run1["avg_overall"] >= 4.0

    r2 = client.post("/api/evals/run?prompt_version=v1.1-candidate&mock=true")
    assert r2.status_code == 201

    listed = client.get("/api/evals")
    assert listed.status_code == 200
    runs = listed.json()
    assert len(runs) == 2
    assert runs[0]["prompt_version"] == "v1.0-baseline"
    assert runs[1]["prompt_version"] == "v1.1-candidate"


def test_multilingual_telugu_and_hindi_interview_with_english_report(client: TestClient) -> None:
    # Telugu interview
    te_res = client.post(
        "/api/sessions",
        json={"initial_ask": "మా క్లినిక్ అపాయింట్‌మెంట్ల కోసం AI కావాలి", "language": "te"},
    )
    assert te_res.status_code == 201
    te_session = te_res.json()
    assert te_session["language"] == "te"
    # First interviewer question should be in Telugu script
    assert any("\u0c00" <= ch <= "\u0c7f" for ch in te_session["messages"][1]["content"])

    te_gen = client.post(f"/api/sessions/{te_session['id']}/generate").json()
    assert te_gen["report"]["summary_language"] == "te"
    assert te_gen["report"]["translated_summary"]
    assert any("\u0c00" <= ch <= "\u0c7f" for ch in te_gen["report"]["translated_summary"])

    # Hindi interview
    hi_res = client.post(
        "/api/sessions",
        json={"initial_ask": "हमें ग्राहक सहायता के लिए AI चाहिए", "language": "hi"},
    )
    assert hi_res.status_code == 201
    hi_session = hi_res.json()
    assert hi_session["language"] == "hi"
    assert any("\u0900" <= ch <= "\u097f" for ch in hi_session["messages"][1]["content"])

    hi_gen = client.post(f"/api/sessions/{hi_session['id']}/generate").json()
    assert hi_gen["report"]["summary_language"] == "hi"
    assert any("\u0900" <= ch <= "\u097f" for ch in hi_gen["report"]["translated_summary"])


def test_fastest_wins_multi_key_race_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    import time
    from app.llm import LLMClient
    from app.schemas import RunCost

    monkeypatch.setenv("LLM_PROVIDER", "race")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")

    llm = LLMClient()
    assert llm.provider == "race"
    assert len(llm.candidates) == 2

    def fake_call_single(self, provider, model, api_key, system_prompt, user_prompt, json_mode):
        if provider == "gemini":
            time.sleep(0.25)
            return "Slow Gemini answer", model, 10, 5
        return "Fast Groq answer", model, 10, 5

    monkeypatch.setattr(LLMClient, "_call_single", fake_call_single)
    rc = RunCost()
    ans = llm.complete_text(stage="interviewer", system_prompt="sys", user_prompt="usr", run_cost=rc)
    assert ans == "Fast Groq answer"
    assert rc.calls[0].provider == "groq"
