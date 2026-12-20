"""SQLite storage for sessions and answers. Standard library only.

The database file defaults to backend/mockmate.db and can be moved with the
MOCKMATE_DB_PATH environment variable (tests use a temporary file).
"""

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "mockmate.db"


def db_path() -> str:
    return os.getenv("MOCKMATE_DB_PATH") or str(DEFAULT_DB_PATH)


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            mode TEXT NOT NULL,
            status TEXT NOT NULL,
            current_index INTEGER NOT NULL,
            stage TEXT NOT NULL,
            questions_json TEXT NOT NULL,
            project_json TEXT,
            followup_question TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        )"""
    )
    # Migrate databases created before add-your-project existed.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "project_json" not in columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN project_json TEXT")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            question_index INTEGER NOT NULL,
            kind TEXT NOT NULL,
            question TEXT NOT NULL,
            transcript TEXT NOT NULL,
            metrics_json TEXT NOT NULL,
            scores_json TEXT NOT NULL,
            strength TEXT NOT NULL,
            improvement TEXT NOT NULL,
            attempt INTEGER NOT NULL DEFAULT 1,
            retry_of INTEGER,
            created_at TEXT NOT NULL
        )"""
    )
    # Migrate databases created before Phase 3 retries existed.
    answer_columns = {row[1] for row in conn.execute("PRAGMA table_info(answers)")}
    if "attempt" not in answer_columns:
        conn.execute(
            "ALTER TABLE answers ADD COLUMN attempt INTEGER NOT NULL DEFAULT 1"
        )
    if "retry_of" not in answer_columns:
        conn.execute("ALTER TABLE answers ADD COLUMN retry_of INTEGER")
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def session_count() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]


def create_session(mode: str, questions: list[str], project: dict | None = None) -> dict:
    session = {
        "id": uuid.uuid4().hex,
        "mode": mode,
        "status": "active",
        "current_index": 0,  # 0-based; question 1 of 5
        "stage": "main",  # "main" -> answer -> "followup" -> answer -> next main
        "questions": questions,
        "project": project,
        "followup_question": None,
        "created_at": _now(),
        "completed_at": None,
    }
    with _connect() as conn:
        conn.execute(
            """INSERT INTO sessions (id, mode, status, current_index, stage,
               questions_json, project_json, followup_question, created_at,
               completed_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                session["id"], mode, "active", 0, "main",
                json.dumps(questions),
                json.dumps(project) if project else None,
                None, session["created_at"], None,
            ),
        )
    return session


def get_session(session_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
    if row is None:
        return None
    session = dict(row)
    session["questions"] = json.loads(session.pop("questions_json"))
    raw_project = session.pop("project_json", None)
    session["project"] = json.loads(raw_project) if raw_project else None
    return session


def update_session(session: dict) -> None:
    with _connect() as conn:
        conn.execute(
            """UPDATE sessions SET status=?, current_index=?, stage=?,
               followup_question=?, completed_at=? WHERE id=?""",
            (
                session["status"], session["current_index"], session["stage"],
                session["followup_question"], session["completed_at"], session["id"],
            ),
        )


def add_answer(session_id: str, question_index: int, kind: str, question: str,
               transcript: str, metrics: dict, feedback: dict,
               attempt: int = 1, retry_of: int | None = None) -> int:
    """Store one answer attempt; returns its id (used by the retry flow)."""
    with _connect() as conn:
        cursor = conn.execute(
            """INSERT INTO answers (session_id, question_index, kind, question,
               transcript, metrics_json, scores_json, strength, improvement,
               attempt, retry_of, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                session_id, question_index, kind, question, transcript,
                json.dumps(metrics), json.dumps(feedback["scores"]),
                feedback["strength"], feedback["improvement"],
                attempt, retry_of, _now(),
            ),
        )
        return cursor.lastrowid


def list_answers(session_id: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM answers WHERE session_id = ? ORDER BY id", (session_id,)
        ).fetchall()
    return [_answer_row(row) for row in rows]


def _answer_row(row) -> dict:
    answer = dict(row)
    answer["metrics"] = json.loads(answer.pop("metrics_json"))
    answer["scores"] = json.loads(answer.pop("scores_json"))
    answer.setdefault("attempt", 1)
    answer.setdefault("retry_of", None)
    return answer


def get_answer(answer_id: int) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM answers WHERE id = ?", (answer_id,)
        ).fetchone()
    return _answer_row(row) if row else None


def attempts_for(session_id: str, question_index: int, kind: str) -> list[dict]:
    """Every attempt at one question slot, oldest first (retry comparison)."""
    with _connect() as conn:
        rows = conn.execute(
            """SELECT * FROM answers
               WHERE session_id = ? AND question_index = ? AND kind = ?
               ORDER BY attempt, id""",
            (session_id, question_index, kind),
        ).fetchall()
    return [_answer_row(row) for row in rows]


def list_sessions(limit: int = 100) -> list[dict]:
    """All sessions, newest first, with their answers (history/progress)."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    sessions = []
    for row in rows:
        session = dict(row)
        session["questions"] = json.loads(session.pop("questions_json"))
        raw_project = session.pop("project_json", None)
        session["project"] = json.loads(raw_project) if raw_project else None
        session["answers"] = list_answers(session["id"])
        sessions.append(session)
    return sessions


# ---------- platform tools: resume scorer / JD match runs ----------

def _ensure_tool_runs(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS tool_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            score INTEGER NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            detail_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        )"""
    )


def add_tool_run(kind: str, score: int, label: str = "",
                 detail: dict | None = None) -> int:
    """Store one Resume Scorer / JD Match run for history + trend."""
    with _connect() as conn:
        _ensure_tool_runs(conn)
        cursor = conn.execute(
            """INSERT INTO tool_runs (kind, score, label, detail_json, created_at)
               VALUES (?,?,?,?,?)""",
            (kind, int(score), (label or "")[:160],
             json.dumps(detail or {}), _now()),
        )
        return cursor.lastrowid


def list_tool_runs(kind: str | None = None, limit: int = 100) -> list[dict]:
    """Tool runs newest first; empty on databases predating the platform."""
    with _connect() as conn:
        _ensure_tool_runs(conn)
        if kind:
            rows = conn.execute(
                "SELECT * FROM tool_runs WHERE kind = ? "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tool_runs ORDER BY created_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    runs = []
    for row in rows:
        run = dict(row)
        run["detail"] = json.loads(run.pop("detail_json") or "{}")
        runs.append(run)
    return runs
