"""Add-your-project tests: URL validation, mocked GitHub fetch, question
generation parsing/fallback, and mock-mode sessions with project context.
No live network anywhere in this file.
"""

import asyncio
import os
import sqlite3

os.environ["MOCK_AI"] = "1"

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.llm import parse_generated_questions
from app.main import app
from app.project import (
    ProjectError,
    clean_readme,
    fetch_github_project,
    manual_project,
    parse_github_url,
    sanitize_project,
)
from app.questions import MODES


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


# ---------- URL validation ----------

@pytest.mark.parametrize("url,expected", [
    ("https://github.com/anmolrautela22/CineVibe", ("anmolrautela22", "CineVibe")),
    ("https://github.com/anmolrautela22/CineVibe.git", ("anmolrautela22", "CineVibe")),
    ("https://github.com/anmolrautela22/CineVibe/tree/main", ("anmolrautela22", "CineVibe")),
    ("github.com/owner/repo-name_1", ("owner", "repo-name_1")),
    ("https://www.github.com/owner/repo/", ("owner", "repo")),
])
def test_parse_github_url_valid(url, expected):
    assert parse_github_url(url) == expected


@pytest.mark.parametrize("url", [
    "https://gitlab.com/owner/repo",          # other host
    "https://evil.example.com/owner/repo",    # other host
    "https://github.com.evil.com/owner/repo", # lookalike host
    "https://github.com/onlyowner",           # missing repo
    "https://github.com/",                    # missing both
    "not a url at all ///",
    "",
])
def test_parse_github_url_invalid(url):
    with pytest.raises(ProjectError):
        parse_github_url(url)


def test_clean_readme_strips_badges_and_caps():
    raw = (
        "# MyApp\n\n![build](https://img.shields.io/badge/build-passing-green)\n"
        '<img src="logo.png">\n\nMyApp recommends movies. ' + "word " * 3000
    )
    cleaned = clean_readme(raw, cap=500)
    assert "shields.io" not in cleaned and "<img" not in cleaned
    assert cleaned.startswith("# MyApp")
    assert len(cleaned) <= 501


# ---------- GitHub fetch with mocked HTTP ----------

def mock_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_fetch_github_project_success():
    def handler(request):
        if request.url.path == "/repos/you/myapp":
            return httpx.Response(200, json={
                "name": "myapp", "full_name": "you/myapp",
                "html_url": "https://github.com/you/myapp",
                "description": "Recommends movies by mood",
                "language": "Python", "topics": ["ml", "recommender"],
            })
        if request.url.path == "/repos/you/myapp/readme":
            return httpx.Response(
                200, text="# myapp\n\n![badge](x.png)\nUses FAISS embeddings.")
        return httpx.Response(404)

    project = asyncio.run(fetch_github_project(
        "https://github.com/you/myapp", client=mock_client(handler)))
    assert project["name"] == "myapp"
    assert project["language"] == "Python"
    assert project["topics"] == ["ml", "recommender"]
    assert "FAISS" in project["readme_excerpt"]
    assert "badge" not in project["readme_excerpt"]
    assert project["source"] == "github" and project["mock"] is False


def test_fetch_github_project_no_readme_still_works():
    def handler(request):
        if request.url.path.endswith("/readme"):
            return httpx.Response(404)
        return httpx.Response(200, json={"name": "bare", "description": None})

    project = asyncio.run(fetch_github_project(
        "https://github.com/you/bare", client=mock_client(handler)))
    assert project["name"] == "bare" and project["readme_excerpt"] == ""


def test_fetch_github_project_404_suggests_manual():
    handler = lambda request: httpx.Response(404, json={"message": "Not Found"})
    with pytest.raises(ProjectError, match="private|manually"):
        asyncio.run(fetch_github_project(
            "https://github.com/you/secret", client=mock_client(handler)))


def test_fetch_github_project_rate_limit():
    handler = lambda request: httpx.Response(403, json={"message": "rate limit"})
    with pytest.raises(ProjectError, match="rate-limiting|manually"):
        asyncio.run(fetch_github_project(
            "https://github.com/you/myapp", client=mock_client(handler)))


# ---------- manual + sanitize ----------

def test_manual_project_validation():
    project = manual_project("Chat App", "A real-time chat app for study groups.", "React, Node")
    assert project["source"] == "manual" and project["tech_stack"] == "React, Node"
    with pytest.raises(ProjectError):
        manual_project("", "A real-time chat app for study groups.")
    with pytest.raises(ProjectError):
        manual_project("Chat App", "too short")


def test_sanitize_project_caps_and_rejects_bad_url():
    project = sanitize_project({
        "name": "X" * 200, "url": "https://evil.com/a/b",
        "description": "d" * 5000, "topics": ["a"] * 20,
        "readme_excerpt": "r" * 9000, "source": "github",
    })
    assert len(project["name"]) == 100
    assert project["url"] == ""  # non-github URL dropped
    assert len(project["description"]) == 1000
    assert len(project["topics"]) == 10
    assert len(project["readme_excerpt"]) <= 6001
    assert sanitize_project(None) is None
    assert sanitize_project({"name": "  "}) is None


# ---------- question generation parsing ----------

def test_parse_generated_questions_valid():
    text = ('{"questions": ["What problem does MyApp solve?", '
            '"How does the ranking work?", "Hardest bug?", '
            '"How did you evaluate it?", "How would it scale?"]}')
    questions = parse_generated_questions(text, "MyApp")
    assert len(questions) == 5
    assert questions[0] == "What problem does MyApp solve?"


def test_parse_generated_questions_partial_tops_up_with_generic():
    text = '{"questions": ["What does MyApp do", "How does it work?"]}'
    questions = parse_generated_questions(text, "MyApp")
    assert len(questions) == 5
    assert questions[0] == "What does MyApp do?"  # ? added
    assert any("MyApp" in q for q in questions[2:])  # generic fill names it


def test_parse_generated_questions_malformed_falls_back():
    for bad in ["", "not json", "{broken", '{"questions": "nope"}', None]:
        questions = parse_generated_questions(bad, "MyApp")
        assert len(questions) == 5
        assert all("MyApp" in q for q in questions)


def test_generic_bank_has_no_hardcoded_projects():
    bank = " ".join(MODES["project"]["questions"])
    assert "ToneSense" not in bank and "CineVibe" not in bank


# ---------- endpoints + sessions in mock mode ----------

def test_github_endpoint_mock_sample_and_validation(client):
    res = client.post("/api/project/github",
                      json={"url": "https://github.com/anmolrautela22/CineVibe"})
    assert res.status_code == 200
    data = res.json()
    assert data["mock_ai"] is True
    assert data["project"]["mock"] is True  # clearly labelled sample

    bad = client.post("/api/project/github",
                      json={"url": "https://gitlab.com/you/repo"})
    assert bad.status_code == 400
    assert "GitHub" in bad.json()["detail"]


def test_manual_endpoint(client):
    res = client.post("/api/project/manual", json={
        "name": "Study Chat",
        "description": "A real-time chat app for study groups with rooms.",
        "tech_stack": "React, Node.js",
    })
    assert res.status_code == 200
    assert res.json()["project"]["name"] == "Study Chat"

    bad = client.post("/api/project/manual",
                      json={"name": "X", "description": "short"})
    assert bad.status_code == 400


def test_session_with_project_context_end_to_end(client):
    project = client.post("/api/project/manual", json={
        "name": "Study Chat",
        "description": "A real-time chat app for study groups with rooms.",
        "tech_stack": "React, Node.js",
    }).json()["project"]

    created = client.post("/api/sessions",
                          json={"mode": "project", "project": project})
    assert created.status_code == 200
    session = created.json()
    assert session["project"]["name"] == "Study Chat"
    assert "readme_excerpt" not in session["project"]  # summary only
    assert "Study Chat" in session["prompt"]["question"]  # grounded in it
    session_id = session["session_id"]

    for _ in range(10):  # 5 main + 5 follow-ups
        res = answer(client, session_id)
        assert res.status_code == 200
    assert res.json()["done"] is True

    report = client.get(f"/api/sessions/{session_id}/report").json()
    assert report["project"]["name"] == "Study Chat"
    assert len(report["answers"]) == 10
    main_questions = [a["question"] for a in report["answers"] if a["kind"] == "main"]
    assert all("Study Chat" in q for q in main_questions)


def test_generic_fallback_session_without_project(client):
    created = client.post("/api/sessions", json={"mode": "project"})
    assert created.status_code == 200
    session = created.json()
    assert session["project"] is None
    assert "ToneSense" not in session["prompt"]["question"]
    assert "CineVibe" not in session["prompt"]["question"]
    # Flow still works end to end.
    for _ in range(10):
        assert answer(client, session["session_id"]).status_code == 200


def test_db_migration_adds_project_column(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute(
        """CREATE TABLE sessions (
            id TEXT PRIMARY KEY, mode TEXT NOT NULL, status TEXT NOT NULL,
            current_index INTEGER NOT NULL, stage TEXT NOT NULL,
            questions_json TEXT NOT NULL, followup_question TEXT,
            created_at TEXT NOT NULL, completed_at TEXT)"""
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(path))
    session = db.create_session("project", ["Q?"] * 5, {"name": "Old DB App"})
    fetched = db.get_session(session["id"])
    assert fetched["project"]["name"] == "Old DB App"
