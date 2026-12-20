"""Platform v2: resume scorer, JD match, question bank, tool history."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["MOCK_AI"] = "1"

import pytest
from fastapi.testclient import TestClient

from app import db
from app.llm import parse_jd_keywords, parse_resume_review
from app.main import app
from app.scorer import heuristic_score, jd_match

STRONG_RESUME = """Priya Sharma
priya.sharma@example.com | +91 98765 43210 | github.com/priyasharma | linkedin.com/in/priyasharma

Education
B.Tech Computer Science, Example Institute, 2024 - 2028. CGPA 8.7.

Experience
Software Intern, Example Labs, Jun 2026 - Jul 2026
- Built a FastAPI service handling 12,000 requests/day with 99.9% uptime
- Reduced API latency by 43% by adding Redis caching and query indexes
- Automated deployment with Docker and CI/CD, cutting release time from 2 hours to 15 minutes
- Wrote 85 unit tests with Pytest, raising coverage from 41% to 88%

Projects
Movie Recommender (Python, FAISS, Streamlit)
- Designed a recommender over 196,000 titles using SentenceTransformers embeddings
- Improved top-10 relevance by 18% with MMR re-ranking on 500 test queries
- Deployed a public demo used by 300+ students in the first month
Speech Emotion Classifier (PyTorch, NumPy, Pandas)
- Trained a CNN+BiGRU model reaching 68% accuracy on a speaker-independent split
- Processed 1,440 audio files into log-mel spectrograms with a custom pipeline

Skills
Python, C++, JavaScript, React, Node.js, FastAPI, SQL, PostgreSQL, Docker,
Git, PyTorch, TensorFlow, Scikit-learn, Pandas, NumPy, Machine Learning,
REST APIs, Linux, Data Structures, Algorithms
""" + ("Additional coursework and achievements with measurable outcomes. " * 12)

WEAK_RESUME = """Rahul Verma
Hardworking and passionate about coding. A team player and quick learner
looking for opportunities to grow and use my skills in a good company.

About me
I am responsible for various tasks and helped with projects in college.
Duties included working on assignments and assisted in group work.
I have knowledge of computers and I am detail-oriented and self-motivated.
I want to work in a reputed organisation where I can learn new things
and contribute to the team with my hard work and dedication always.
My hobbies include watching movies, playing cricket and listening to music.
I have done some courses online and I am interested in technology fields.
"""

JD_TEXT = """Software Engineering Intern. We are looking for a student with
strong Python and Data Structures skills. You will build REST APIs with
FastAPI, work with PostgreSQL and Docker, and write unit testing with
Pytest. Experience with React, Kubernetes, Kafka and AWS is a plus.
Familiarity with Machine Learning and CI/CD pipelines is preferred.
Strong Communication and Problem Solving skills are essential."""


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_AI", "1")
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(tmp_path / "test.db"))
    return TestClient(app)


# ---------- heuristic scorer ----------

def test_strong_resume_beats_weak_resume():
    strong = heuristic_score(STRONG_RESUME)
    weak = heuristic_score(WEAK_RESUME)
    assert strong["score"] > weak["score"] + 25
    assert strong["score"] >= 70


def test_quantified_and_verb_detection():
    result = heuristic_score(STRONG_RESUME)
    stats = result["stats"]
    assert stats["bullet_count"] >= 8
    assert stats["quantified_bullets"] >= 6
    assert stats["action_verb_bullets"] >= 6
    quantified = next(c for c in result["components"] if c["key"] == "quantified")
    assert quantified["status"] == "good"


def test_section_and_contact_detection():
    strong = heuristic_score(STRONG_RESUME)
    assert set(strong["stats"]["sections_found"]) == {
        "education", "experience", "projects", "skills"}
    contact = next(c for c in strong["components"] if c["key"] == "contact")
    assert contact["points"] == 10
    weak = heuristic_score(WEAK_RESUME)
    weak_contact = next(c for c in weak["components"] if c["key"] == "contact")
    assert weak_contact["points"] == 0
    assert "hardworking" in weak["stats"]["weak_phrases"]


def test_breakdown_points_sum_to_score():
    result = heuristic_score(STRONG_RESUME)
    assert round(sum(c["points"] for c in result["components"])) == result["score"]
    assert sum(c["max"] for c in result["components"]) == 100


# ---------- LLM parsing ----------

def test_parse_resume_review_valid_and_clamped():
    review = parse_resume_review(
        '{"scores": {"impact": 12, "clarity": 7, "relevance": -2, "structure": 8},'
        ' "strengths": ["a"], "fixes": ["f1", "f2"],'
        ' "rewrites": [{"before": "worked on x", "after": "Built x for [X] users"}]}')
    assert review["scores"] == {"impact": 10, "clarity": 7,
                                "relevance": 0, "structure": 8}
    assert review["rewrites"][0]["after"].endswith("[X] users")


def test_parse_resume_review_garbage_is_none():
    assert parse_resume_review(None) is None
    assert parse_resume_review("not json") is None
    assert parse_resume_review('{"strengths": []}') is None


def test_parse_jd_keywords():
    assert parse_jd_keywords('{"keywords": ["Kafka", "AWS"]}') == ["Kafka", "AWS"]
    assert parse_jd_keywords("garbage") == []
    assert parse_jd_keywords(None) == []


# ---------- JD match ----------

def test_jd_match_matched_and_missing():
    result = jd_match(STRONG_RESUME, JD_TEXT)
    assert "Python" in result["matched"]
    assert "FastAPI" in result["matched"]
    assert "Kubernetes" in result["missing"]
    assert "Kafka" in result["missing"]
    assert 0 < result["match_percent"] < 100
    assert result["suggestions"]
    assert "keyword coverage" in result["caveat"]


def test_jd_match_aliases():
    result = jd_match("Built ML models and REST services in JS.",
                      "Needs Machine Learning, REST APIs and JavaScript experience "
                      "for this internship role on our platform team this summer.")
    assert set(result["matched"]) >= {"Machine Learning", "REST APIs", "JavaScript"}


# ---------- endpoints (mock mode) ----------

def test_resume_score_endpoint_and_history(client):
    resp = client.post("/api/resume-score", json={
        "text": STRONG_RESUME, "target_role": "AI/ML intern"})
    assert resp.status_code == 200
    data = resp.json()
    assert 0 <= data["overall_score"] <= 100
    assert data["review"]["mock"] is True
    assert data["llm_score"] is not None
    assert data["components"] and data["basis"]
    assert "latency_seconds" in data

    history = client.get("/api/history").json()
    assert history["tool_runs"][0]["kind"] == "resume_score"
    assert history["tool_runs"][0]["score"] == data["overall_score"]
    progress = client.get("/api/progress").json()
    assert progress["resume_scores"][0]["score"] == data["overall_score"]


def test_resume_score_rejects_tiny_text(client):
    resp = client.post("/api/resume-score", json={"text": "too short"})
    assert resp.status_code == 400
    assert "resume" in resp.json()["detail"].lower()


def test_jd_match_endpoint_and_history(client):
    resp = client.post("/api/jd-match", json={
        "resume_text": STRONG_RESUME, "jd_text": JD_TEXT,
        "role_label": "SDE Intern — Example"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["matched"] and data["missing"]
    assert data["caveat"]
    history = client.get("/api/history").json()
    assert history["tool_runs"][0]["kind"] == "jd_match"


def test_jd_match_rejects_tiny_jd(client):
    resp = client.post("/api/jd-match", json={
        "resume_text": STRONG_RESUME, "jd_text": "need a dev"})
    assert resp.status_code == 400


def test_question_bank_browse_and_search(client):
    data = client.get("/api/questions").json()
    assert data["total"] >= 120
    assert len(data["categories"]) >= 20
    search = client.get("/api/questions", params={"q": "hash map"}).json()
    assert search["total"] >= 1
    assert all("hash" in q["text"].lower()
               for c in search["categories"] for q in c["questions"])
    only_hr = client.get("/api/questions", params={"mode": "hr"}).json()
    assert [c["id"] for c in only_hr["categories"]] == ["hr"]


def test_practice_specific_question_starts_first(client):
    question = "What does Big-O notation actually tell you, and what does it hide?"
    resp = client.post("/api/sessions",
                       json={"mode": "dsa", "question": question})
    assert resp.status_code == 200
    assert resp.json()["prompt"]["question"] == question


def test_jd_practice_session_mock(client):
    context = {
        "name": "SDE Intern — Example",
        "description": "Candidate with Python and FastAPI projects.",
        "tech_stack": "Python, FastAPI",
        "readme_excerpt": JD_TEXT,
        "source": "jd",
        "skills": ["Python", "FastAPI"],
        "projects": [],
    }
    resp = client.post("/api/sessions", json={"mode": "jd", "project": context})
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "jd"
    assert "SDE Intern" in data["prompt"]["question"]


def test_tool_runs_migration_on_old_db(tmp_path, monkeypatch):
    """A pre-platform database gains tool_runs without losing sessions."""
    import sqlite3
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE sessions (
        id TEXT PRIMARY KEY, mode TEXT, status TEXT, current_index INTEGER,
        stage TEXT, questions_json TEXT, followup_question TEXT,
        created_at TEXT, completed_at TEXT)""")
    conn.commit()
    conn.close()
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(path))
    assert db.list_tool_runs() == []
    db.add_tool_run("resume_score", 72, "AI/ML intern", {"llm_score": 70})
    runs = db.list_tool_runs(kind="resume_score")
    assert runs[0]["score"] == 72
    assert runs[0]["detail"]["llm_score"] == 70
