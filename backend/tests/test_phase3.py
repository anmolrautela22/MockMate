"""Phase 3 tests: audio indicators, retry, history/progress, golden judge,
DB migration. Synthetic audio with known pauses/pitch proves the numbers."""

import io
import os
import sqlite3
import wave

os.environ["MOCK_AI"] = "1"

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.audio import analyze_wav_bytes
from app.golden import GOLDEN_ANSWERS
from app.llm import RUBRIC
from app.main import app
from app.questions import QUESTIONS_PER_SESSION

SR = 16000


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("MOCK_AI", "1")
    return TestClient(app)


def tone(freq, seconds, amp=0.5):
    t = np.arange(int(SR * seconds)) / SR
    return amp * np.sin(2 * np.pi * freq * t)


def wav_bytes(samples):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SR)
        wav.writeframes(
            (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
        )
    return buf.getvalue()


def answer(client, session_id, wav=None):
    files = {"audio": ("answer.webm", b"fake-audio", "audio/webm")}
    if wav is not None:
        files["audio_wav"] = ("answer.wav", wav, "audio/wav")
    return client.post(
        f"/api/sessions/{session_id}/answer",
        files=files,
        data={"duration_seconds": "30"},
    )


# ---------- audio indicators on synthetic audio ----------

def test_pause_analysis_known_gaps():
    # speech 1s, pause 1s, speech 1s, pause 2s, speech 1s
    signal = np.concatenate([
        tone(150, 1), np.zeros(SR), tone(150, 1),
        np.zeros(2 * SR), tone(150, 1),
    ])
    result = analyze_wav_bytes(wav_bytes(signal))
    assert result["pause_count"] == 2
    assert result["longest_pause_seconds"] == pytest.approx(2.0, abs=0.15)
    assert result["silence_share_percent"] == pytest.approx(50, abs=6)
    assert any("long pauses" in line for line in result["summary_lines"])


def test_short_gap_is_not_a_long_pause():
    signal = np.concatenate([tone(150, 1), np.zeros(int(SR * 0.3)), tone(150, 1)])
    result = analyze_wav_bytes(wav_bytes(signal))
    assert result["pause_count"] == 0
    assert result["longest_pause_seconds"] == 0.0


def test_pitch_flat_vs_varying():
    flat = analyze_wav_bytes(wav_bytes(tone(150, 3)))
    assert flat["pitch_median_hz"] == pytest.approx(150, abs=8)
    assert flat["pitch_variation_semitones"] < 1.0
    assert flat["pitch_label"] == "mostly flat pitch"

    varying_signal = np.concatenate(
        [tone(f, 0.5) for f in (110, 160, 220, 140, 260, 180)]
    )
    varying = analyze_wav_bytes(wav_bytes(varying_signal))
    assert varying["pitch_variation_semitones"] > 2.0
    assert varying["pitch_label"] == "expressive pitch variation"


def test_volume_variation():
    steady = analyze_wav_bytes(wav_bytes(tone(150, 3, amp=0.5)))
    assert steady["volume_label"] == "steady volume"
    swinging = np.concatenate(
        [tone(150, 0.5, amp=a) for a in (0.08, 0.7, 0.1, 0.8, 0.09, 0.75)]
    )
    result = analyze_wav_bytes(wav_bytes(swinging))
    assert result["volume_variation_db"] > steady["volume_variation_db"] + 3


def test_audio_fallback_never_crashes():
    assert analyze_wav_bytes(b"not a wav at all") is None
    assert analyze_wav_bytes(b"") is None
    assert analyze_wav_bytes(wav_bytes(np.zeros(SR * 2))) is None  # silence


def test_answer_with_wav_sidecar_gets_audio_indicators(client):
    session_id = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    signal = np.concatenate([tone(140, 1), np.zeros(SR), tone(170, 1)])
    data = answer(client, session_id, wav=wav_bytes(signal)).json()
    assert data["metrics"]["audio"]["pause_count"] == 1
    assert data["answer_id"]


def test_answer_without_wav_still_works(client):
    session_id = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    data = answer(client, session_id).json()
    assert data["metrics"]["audio"] is None
    assert data["metrics"]["words_per_minute"] > 0


def test_answer_with_garbage_wav_falls_back(client):
    session_id = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    data = answer(client, session_id, wav=b"garbage").json()
    assert data["metrics"]["audio"] is None
    assert data["scores"]  # flow unharmed


# ---------- retry ----------

def test_retry_flow_and_comparison(client):
    session_id = client.post("/api/sessions", json={"mode": "dsa"}).json()["session_id"]
    first = answer(client, session_id).json()
    assert first["attempt"] == 1
    assert first["next_prompt"]["kind"] == "followup"

    retry = client.post(
        f"/api/sessions/{session_id}/retry/{first['answer_id']}",
        files={"audio": ("answer.webm", b"fake", "audio/webm")},
        data={"duration_seconds": "25"},
    )
    assert retry.status_code == 200
    data = retry.json()
    assert data["attempt"] == 2
    attempts = data["comparison"]["attempts"]
    assert [a["attempt"] for a in attempts] == [1, 2]
    assert attempts[1]["retry_of"] == first["answer_id"]
    assert attempts[0]["question"] == attempts[1]["question"]

    # Session flow untouched: still waiting for the follow-up answer.
    state = client.get(f"/api/sessions/{session_id}").json()
    assert state["prompt"]["kind"] == "followup"
    assert state["prompt"]["question_number"] == 1

    # Retry again -> attempt 3, comparison grows.
    again = client.post(
        f"/api/sessions/{session_id}/retry/{data['answer_id']}",
        files={"audio": ("answer.webm", b"fake", "audio/webm")},
        data={"duration_seconds": "25"},
    ).json()
    assert again["attempt"] == 3
    assert len(again["comparison"]["attempts"]) == 3


def test_retry_unknown_or_foreign_answer(client):
    one = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    two = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    first = answer(client, one).json()
    files = {"audio": ("answer.webm", b"fake", "audio/webm")}
    data = {"duration_seconds": "10"}
    assert client.post(f"/api/sessions/{one}/retry/99999",
                       files=files, data=data).status_code == 404
    assert client.post(f"/api/sessions/{two}/retry/{first['answer_id']}",
                       files=files, data=data).status_code == 404
    assert client.post(f"/api/sessions/missing/retry/{first['answer_id']}",
                       files=files, data=data).status_code == 404


def test_retry_after_completion_and_report_attempts(client):
    session_id = client.post("/api/sessions", json={"mode": "hr"}).json()["session_id"]
    first_id = None
    for _ in range(QUESTIONS_PER_SESSION * 2):
        data = answer(client, session_id).json()
        first_id = first_id or data["answer_id"]
    assert client.get(f"/api/sessions/{session_id}").json()["status"] == "completed"

    retry = client.post(
        f"/api/sessions/{session_id}/retry/{first_id}",
        files={"audio": ("answer.webm", b"fake", "audio/webm")},
        data={"duration_seconds": "20"},
    )
    assert retry.status_code == 200

    report = client.get(f"/api/sessions/{session_id}/report").json()
    assert len(report["answers"]) == QUESTIONS_PER_SESSION * 2 + 1
    retried = [a for a in report["answers"] if a["attempt"] == 2]
    assert len(retried) == 1
    # Averages use latest attempts only: still the exact mock averages.
    assert report["averages"]["scores"] == {
        "structure": 4.0, "technical_depth": 3.0, "clarity": 4.0, "examples": 3.0
    }
    assert report["averages"]["overall_score"] == 3.5


# ---------- history & progress ----------

def complete_session(client, mode="hr"):
    session_id = client.post("/api/sessions", json={"mode": mode}).json()["session_id"]
    for _ in range(QUESTIONS_PER_SESSION * 2):
        assert answer(client, session_id).status_code == 200
    return session_id


def test_history_and_progress(client):
    assert client.get("/api/history").json() == {"sessions": [], "tool_runs": []}
    assert client.get("/api/progress").json() == {
        "sessions": [], "resume_scores": []}  # + platform tool runs

    first = complete_session(client, "hr")
    second = complete_session(client, "dsa")
    # An unfinished session shows in history but not in progress.
    client.post("/api/sessions", json={"mode": "project"})

    history = client.get("/api/history").json()["sessions"]
    assert len(history) == 3
    assert history[0]["status"] == "active"  # newest first
    done = [s for s in history if s["status"] == "completed"]
    assert {s["session_id"] for s in done} == {first, second}
    for s in done:
        assert s["answers_count"] == QUESTIONS_PER_SESSION * 2
        assert s["averages"]["overall_score"] == 3.5
        assert s["averages"]["words_per_minute"] > 0

    progress = client.get("/api/progress").json()["sessions"]
    assert [s["session_id"] for s in progress] == [first, second]  # oldest first
    assert all(s["averages"]["overall_score"] == 3.5 for s in progress)


# ---------- golden judge set ----------

def test_golden_set_structure():
    assert len(GOLDEN_ANSWERS) >= 6
    ids = [case["id"] for case in GOLDEN_ANSWERS]
    assert len(set(ids)) == len(ids)
    for case in GOLDEN_ANSWERS:
        assert case["question"].endswith("?")
        assert len(case["answer"]) > 40
        assert set(case["expected"]) == set(RUBRIC)
        for low, high in case["expected"].values():
            assert 1 <= low <= high <= 5


def test_golden_stub_judge_within_ranges():
    import sys
    from pathlib import Path

    scripts = Path(__file__).resolve().parent.parent / "scripts"
    sys.path.insert(0, str(scripts))
    from check_judge import check_case, stub_scores

    averages = {}
    for case in GOLDEN_ANSWERS:
        scores = stub_scores(case["answer"])
        assert check_case(case, scores) == [], case["id"]
        averages[case["id"]] = sum(scores.values()) / len(scores)
    # Strong answers must clearly outscore weak ones.
    assert averages["project-strong"] > averages["project-weak"] + 1.5
    assert averages["dsa-strong"] > averages["dsa-weak"] + 1.5
    assert averages["hr-strong"] > averages["hr-weak"] + 1.5


# ---------- DB migration ----------

def test_migration_from_pre_phase3_db(tmp_path, monkeypatch):
    db_file = tmp_path / "old.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        """CREATE TABLE sessions (id TEXT PRIMARY KEY, mode TEXT, status TEXT,
           current_index INTEGER, stage TEXT, questions_json TEXT,
           followup_question TEXT, created_at TEXT, completed_at TEXT)"""
    )
    conn.execute(
        """CREATE TABLE answers (id INTEGER PRIMARY KEY AUTOINCREMENT,
           session_id TEXT, question_index INTEGER, kind TEXT, question TEXT,
           transcript TEXT, metrics_json TEXT, scores_json TEXT,
           strength TEXT, improvement TEXT, created_at TEXT)"""
    )
    conn.execute(
        "INSERT INTO sessions VALUES ('s1','hr','completed',5,'main','[]',"
        "NULL,'2026-12-20T00:00:00+00:00','2026-12-20T00:10:00+00:00')"
    )
    conn.execute(
        "INSERT INTO answers (session_id, question_index, kind, question,"
        " transcript, metrics_json, scores_json, strength, improvement,"
        " created_at) VALUES ('s1',0,'main','Q?','old answer',"
        " '{\"words_per_minute\": 120, \"fillers_per_minute\": 2}',"
        " '{\"structure\": 3, \"technical_depth\": 3, \"clarity\": 3,"
        "  \"examples\": 3}', 's', 'i', '2026-12-20T00:01:00+00:00')"
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("MOCKMATE_DB_PATH", str(db_file))
    monkeypatch.setenv("MOCK_AI", "1")
    client = TestClient(app)
    report = client.get("/api/sessions/s1/report").json()
    assert report["answers"][0]["attempt"] == 1
    assert report["answers"][0]["retry_of"] is None
    assert report["averages"]["overall_score"] == 3.0
    # Retry works on the migrated database too.
    answer_id = report["answers"][0]["answer_id"]
    retry = client.post(
        f"/api/sessions/s1/retry/{answer_id}",
        files={"audio": ("answer.webm", b"fake", "audio/webm")},
        data={"duration_seconds": "15"},
    )
    assert retry.status_code == 200
    assert retry.json()["attempt"] == 2
