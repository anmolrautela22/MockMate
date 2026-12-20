"""Phase 2 tests: full session flow in mock mode, scoring parser, bank."""

import os

os.environ["MOCK_AI"] = "1"  # no key, no network, deterministic sample data

import pytest
from fastapi.testclient import TestClient

from app.llm import parse_feedback
from app.main import app
from app.questions import MODES, QUESTIONS_PER_SESSION, pick_questions


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("MOCK_AI", "1")
    return TestClient(app)


def answer(client, session_id):
    return client.post(
        f"/api/sessions/{session_id}/answer",
        files={"audio": ("answer.webm", b"fake-audio", "audio/webm")},
        data={"duration_seconds": "30"},
    )


def test_question_bank_integrity():
    assert {"project", "hr", "dsa"} <= set(MODES)  # + resume/company modes (Phase 5)
    for info in MODES.values():
        assert len(info["questions"]) >= QUESTIONS_PER_SESSION
        assert len(set(info["questions"])) == len(info["questions"])
        assert all(q.strip().endswith("?") for q in info["questions"])


def test_pick_questions_rotates():
    first = pick_questions("hr", offset=0)
    second = pick_questions("hr", offset=1)
    assert len(first) == QUESTIONS_PER_SESSION
    assert first != second
    assert second[0] == MODES["hr"]["questions"][1]


def test_modes_endpoint(client):
    data = client.get("/api/modes").json()
    assert [m["id"] for m in data["modes"]][:3] == ["project", "hr", "dsa"]


def test_invalid_mode_and_unknown_session(client):
    assert client.post("/api/sessions", json={"mode": "nope"}).status_code == 400
    assert client.get("/api/sessions/missing").status_code == 404
    assert client.get("/api/sessions/missing/report").status_code == 404
    assert answer(client, "missing").status_code == 404


def test_full_session_flow_with_followups(client):
    created = client.post("/api/sessions", json={"mode": "project"})
    assert created.status_code == 200
    session = created.json()
    assert session["mock_ai"] is True
    assert session["prompt"]["kind"] == "main"
    assert session["prompt"]["question_number"] == 1
    session_id = session["session_id"]

    for question_number in range(1, QUESTIONS_PER_SESSION + 1):
        # Main answer -> scores + a follow-up prompt.
        res = answer(client, session_id)
        assert res.status_code == 200
        data = res.json()
        assert data["transcript"]  # mock sample transcript
        assert set(data["scores"]) == {
            "structure", "technical_depth", "clarity", "examples"
        }
        assert data["strength"] and data["improvement"]
        assert data["done"] is False
        assert data["next_prompt"]["kind"] == "followup"
        assert data["next_prompt"]["question_number"] == question_number
        assert "follow-up" in data["next_prompt"]["question"].lower()

        # Follow-up answer -> next main question, or done after question 5.
        res = answer(client, session_id)
        assert res.status_code == 200
        data = res.json()
        if question_number < QUESTIONS_PER_SESSION:
            assert data["done"] is False
            assert data["next_prompt"]["kind"] == "main"
            assert data["next_prompt"]["question_number"] == question_number + 1
        else:
            assert data["done"] is True
            assert data["next_prompt"] is None

    # Answering a finished session is rejected.
    assert answer(client, session_id).status_code == 409
    state = client.get(f"/api/sessions/{session_id}").json()
    assert state["status"] == "completed"
    assert state["prompt"] is None


def test_report_aggregation(client):
    session_id = client.post("/api/sessions", json={"mode": "dsa"}).json()["session_id"]
    for _ in range(QUESTIONS_PER_SESSION * 2):
        assert answer(client, session_id).status_code == 200

    report = client.get(f"/api/sessions/{session_id}/report").json()
    assert report["status"] == "completed"
    assert len(report["answers"]) == QUESTIONS_PER_SESSION * 2
    kinds = [a["kind"] for a in report["answers"]]
    assert kinds == ["main", "followup"] * QUESTIONS_PER_SESSION
    # Mock scores are fixed, so averages are exact.
    assert report["averages"]["scores"] == {
        "structure": 4.0, "technical_depth": 3.0, "clarity": 4.0, "examples": 3.0
    }
    assert report["averages"]["words_per_minute"] > 0
    assert report["averages"]["fillers_per_minute"] >= 0


def test_phase1_endpoints_still_work(client):
    health = client.get("/health").json()
    assert health["status"] == "ok" and health["mock_ai"] is True
    assert client.get("/api/question").json()["question"]
    res = client.post(
        "/api/transcribe",
        files={"audio": ("a.webm", b"x", "audio/webm")},
        data={"duration_seconds": "20"},
    )
    assert res.status_code == 200
    assert res.json()["metrics"]["word_count"] > 0


def test_parse_feedback_valid_and_fenced():
    text = (
        '```json\n{"scores": {"structure": 5, "technical_depth": 4, '
        '"clarity": 3, "examples": 2}, "strength": "Clear.", '
        '"improvement": "Add numbers.", '
        '"followup_question": "What metric proved it?"}\n```'
    )
    feedback = parse_feedback(text, want_followup=True)
    assert feedback["scores"]["structure"] == 5
    assert feedback["followup_question"] == "What metric proved it?"


def test_parse_feedback_clamps_and_defaults():
    text = '{"scores": {"structure": 99, "clarity": "bad"}}'
    feedback = parse_feedback(text, want_followup=True)
    assert feedback["scores"]["structure"] == 5
    assert feedback["scores"]["clarity"] == 3
    assert feedback["scores"]["examples"] == 3
    assert feedback["followup_question"]  # generic fallback follow-up


def test_parse_feedback_malformed_falls_back():
    for bad in ["", "not json at all", "{broken", "[1,2,3]"]:
        feedback = parse_feedback(bad, want_followup=True)
        assert feedback.get("fallback") is True
        assert all(1 <= s <= 5 for s in feedback["scores"].values())
        assert feedback["followup_question"]
    # No follow-up wanted -> none returned even on fallback.
    assert parse_feedback("junk", want_followup=False)["followup_question"] is None
