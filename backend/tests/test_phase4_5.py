"""Phase 4 hardening + Phase 5 resume/company-mode tests (mock, no network)."""

import os

os.environ["MOCK_AI"] = "1"

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.main import app, cors_origins
from app.questions import MODES, QUESTIONS_PER_SESSION
from app.resume import (
    ResumeError, heuristic_profile, parse_resume_profile, validate_resume_text,
)

RESUME = """
Jane Student
Skills: Python, FastAPI, React, Machine Learning, SQL, Docker
Projects
Interview Coach App
Built a voice interview practice app with FastAPI and React. Scored answers
with an LLM rubric and improved user scores by 25 percent in testing.
Movie Recommender
Content-based recommender using embeddings and FAISS over 20000 movies.
Education
B.Tech Computer Science, 2028
"""


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("MOCK_AI", "1")
    main._session_hits.clear()
    return TestClient(app)


def answer(client, session_id, duration="30", data=b"fake-audio",
           filename="answer.webm", content_type="audio/webm"):
    return client.post(
        f"/api/sessions/{session_id}/answer",
        files={"audio": (filename, data, content_type)},
        data={"duration_seconds": duration},
    )


# ---------- Phase 5: company modes + resume ----------

def test_company_modes_exist_with_full_banks():
    for mode in ("faang_dsa", "startup", "service_hr", "resume"):
        assert mode in MODES
        assert len(MODES[mode]["questions"]) >= QUESTIONS_PER_SESSION
        assert all(q.endswith("?") for q in MODES[mode]["questions"])


def test_company_mode_session_runs(client):
    session = client.post("/api/sessions", json={"mode": "faang_dsa"}).json()
    assert session["mode_label"] == "Big-tech DSA style"
    res = answer(client, session["session_id"])
    assert res.status_code == 200
    assert res.json()["next_prompt"]["kind"] == "followup"


def test_resume_validation():
    with pytest.raises(ResumeError):
        validate_resume_text("too short")
    assert "Interview Coach" in validate_resume_text(RESUME)
    assert len(validate_resume_text("x" * 50000)) == 20000


def test_heuristic_resume_profile():
    profile = heuristic_profile(RESUME)
    assert "Python" in profile["skills"]
    assert "FastAPI" in profile["skills"]
    assert any("Interview Coach" in p for p in profile["projects"])
    assert profile["source"] == "resume"


def test_parse_resume_profile_llm_and_fallback():
    good = parse_resume_profile(
        '{"summary": "ML student.", "projects": ["Coach"], "skills": ["Python"]}',
        RESUME)
    assert good["projects"] == ["Coach"] and good["description"] == "ML student."
    bad = parse_resume_profile("not json at all", RESUME)
    assert bad["skills"]  # heuristic fallback filled in
    assert parse_resume_profile(None, RESUME)["projects"]


def test_resume_endpoint_and_session(client):
    res = client.post("/api/resume", json={"text": RESUME})
    assert res.status_code == 200
    profile = res.json()["resume"]
    assert profile["mock"] is True
    session = client.post(
        "/api/sessions", json={"mode": "resume", "project": profile}).json()
    assert session["mode_label"] == "Resume round"
    assert "Mock question" in session["prompt"]["question"]
    assert answer(client, session["session_id"]).status_code == 200
    report = client.get(f"/api/sessions/{session['session_id']}/report").json()
    assert report["project"]["source"] == "resume"


def test_resume_endpoint_rejects_short_text(client):
    res = client.post("/api/resume", json={"text": "hi"})
    assert res.status_code == 400
    assert "resume" in res.json()["detail"].lower()


# ---------- Phase 4: hardening ----------

def test_empty_and_short_and_bad_type_audio(client):
    sid = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    assert answer(client, sid, data=b"").status_code == 400
    short = answer(client, sid, duration="0.5")
    assert short.status_code == 400 and "too short" in short.json()["detail"]
    bad = answer(client, sid, filename="notes.txt", content_type="text/plain")
    assert bad.status_code == 400
    # Session still usable after rejected uploads.
    assert answer(client, sid).status_code == 200


def test_oversized_upload_rejected(client, monkeypatch):
    monkeypatch.setenv("MAX_AUDIO_MB", "0.00001")  # ~10 bytes
    sid = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    res = answer(client, sid, data=b"x" * 100)
    assert res.status_code == 413
    assert "too large" in res.json()["detail"]


def test_latency_stages_returned(client):
    sid = client.post("/api/sessions", json={"mode": "dsa"}).json()["session_id"]
    data = answer(client, sid).json()
    assert set(data["latency"]) == {
        "transcribe_seconds", "judge_seconds", "total_seconds"}
    assert data["latency"]["total_seconds"] >= data["latency"]["transcribe_seconds"]


def test_session_rate_limit(client, monkeypatch):
    monkeypatch.setenv("SESSION_RATE_LIMIT_PER_HOUR", "2")
    main._session_hits.clear()
    assert client.post("/api/sessions", json={"mode": "hr"}).status_code == 200
    assert client.post("/api/sessions", json={"mode": "hr"}).status_code == 200
    res = client.post("/api/sessions", json={"mode": "hr"})
    assert res.status_code == 429
    assert "break" in res.json()["detail"]


def test_cors_default_is_not_wildcard(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    origins = cors_origins()
    assert "*" not in origins
    assert any("5173" in o for o in origins)
    monkeypatch.setenv("CORS_ORIGINS", "https://example.com")
    assert cors_origins() == ["https://example.com"]


def test_health_and_frontend_served(client):
    health = client.get("/health").json()
    assert health["status"] == "ok" and health["db_ok"] is True
    page = client.get("/")
    assert page.status_code == 200
    assert "MockMate" in page.text
    # Cache-busting: versioned assets + revalidated HTML, so a browser
    # can never pair new HTML with a previous release's CSS/JS.
    assert "styles.css?v=2.1.3" in page.text
    assert "app.js?v=2.1.3" in page.text
    assert page.headers["cache-control"] == "no-cache"
    for asset in ("/styles.css?v=2.1.3", "/app.js?v=2.1.3"):
        res = client.get(asset)
        assert res.status_code == 200
        assert "immutable" in res.headers["cache-control"]
    assert client.get("/app.js").status_code == 200


def test_unknown_api_route_is_json_404(client):
    res = client.get("/api/nope")
    assert res.status_code == 404
