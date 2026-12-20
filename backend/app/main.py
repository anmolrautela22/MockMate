"""MockMate backend — platform v2: voice mock interviews plus Resume
Scorer, JD Match, and a browsable question bank, in one service.
(Phases 1-5 built the interview coach; v2 made it a multi-tool site.)

Phase 1:
  GET  /health          -> {"status": "ok", "mock_ai": bool}
  GET  /api/question    -> one Project deep-dive question
  POST /api/transcribe  -> audio + duration -> transcript + delivery metrics

Phase 2:
  GET  /api/modes                     -> the 3 interview modes
  POST /api/project/github            -> resolve a GitHub repo link {url}
  POST /api/project/manual            -> project from a manual description
  POST /api/sessions                  -> start a 5-question session {mode, project?}
                                         (project deep-dive questions are
                                         generated about the added project)
  GET  /api/sessions/{id}             -> current state / next prompt
  POST /api/sessions/{id}/answer      -> audio answer -> transcript, delivery
                                         indicators, rubric scores, and the
                                         next prompt (follow-up or question)
  GET  /api/sessions/{id}/report      -> all answers + averages

Platform tools:
  POST /api/resume-score              -> heuristic + LLM resume score /100
  POST /api/resume-score/pdf          -> same, from an uploaded PDF resume
  POST /api/jd-match                  -> JD keyword coverage + suggestions
  POST /api/jd-match/pdf              -> same, resume side as uploaded PDF
  POST /api/resume/pdf                -> resume-round profile from a PDF
  GET  /api/questions?category=&group=&difficulty=&q=
                                      -> browse/search the full question
                                         bank (DSA, CS, ML/AI, rounds)
  (JD practice = POST /api/sessions {mode: "jd", project: JD context};
   question practice = {mode, question} asks that question first.)

Phase 3:
  POST /api/sessions/{id}/retry/{answer_id}
                                      -> retry one question; scored the same
                                         way, attempts compared, session
                                         flow untouched
  GET  /api/history                   -> past sessions with averages
  GET  /api/progress                  -> per-session series for the chart

Answers may include an optional `audio_wav` file: the browser decodes its
own webm/opus recording to 16 kHz mono WAV so the backend can measure
pause/pitch/volume delivery indicators without an ffmpeg dependency. If it
is missing or unusable, transcript metrics are returned alone.

Flow per question: main question -> answer -> ONE follow-up based on the
answer -> answer -> next main question. 5 main questions per session.

Speech-to-text and the LLM judge both use Groq's free plan with the same
GROQ_API_KEY. Set MOCK_AI=1 to run the full flow with sample data, no key.
Delivery numbers are "delivery indicators", never a confidence score.
"""

import json
import logging
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db
from .analysis import delivery_metrics
from .audio import analyze_wav_bytes
from .llm import (RUBRIC, extract_jd_keywords, extract_resume_profile,
                  generate_feedback, generate_jd_questions,
                  generate_project_questions, generate_resume_questions,
                  review_resume)
from .scorer import heuristic_score, jd_match, score_label
from .project import (
    MOCK_PROJECT, ProjectError, fetch_github_project, manual_project,
    parse_github_url, project_summary, sanitize_project,
)
from .bank import DIFFICULTIES, bank_categories
from .pdf import PdfError, extract_pdf_text
from .questions import MODES, QUESTIONS_PER_SESSION, pick_questions
from .resume import ResumeError, validate_resume_text

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("mockmate")


def cors_origins() -> list[str]:
    """CORS allowlist from env. Safe local default; never '*' unless the
    operator explicitly sets CORS_ORIGINS=* (single-service deployment
    serves the frontend same-origin, so CORS is only for local dev)."""
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000",
    )
    return [o.strip() for o in raw.split(",") if o.strip()]


app = FastAPI(title="MockMate")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    logger.info(json.dumps({
        "event": "request", "method": request.method,
        "path": request.url.path, "status": response.status_code,
        "latency_ms": round((time.perf_counter() - started) * 1000),
    }))
    return response


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    logger.exception("unhandled_error path=%s", request.url.path)
    return JSONResponse(status_code=500, content={
        "detail": "Something went wrong on our side. Please try again in a moment."
    })

MOCK_TRANSCRIPT = (
    "Um, so basically my project is a web app that helps students practise "
    "interviews out loud. I built it with a Python backend, you know, and "
    "tested it with real users so the feedback actually helps."
)


def mock_mode() -> bool:
    return os.getenv("MOCK_AI") == "1"


# ---------- Phase 1 endpoints (unchanged behaviour) ----------

@app.get("/health")
def health():
    """Platform health check (Render): cheap, no external calls."""
    try:
        db.session_count()
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "mock_ai": mock_mode(),
            "db_ok": db_ok, "version": "2.1.3"}


@app.get("/api/question")
def question(index: int = 0):
    bank = MODES["project"]["questions"]
    return {"index": index % len(bank), "question": bank[index % len(bank)]}


ALLOWED_AUDIO_EXTENSIONS = {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".mp4"}
ALLOWED_AUDIO_TYPES = {
    "audio/webm", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4",
    "audio/x-m4a", "audio/ogg", "video/webm", "application/octet-stream",
}


def max_audio_bytes() -> int:
    return int(float(os.getenv("MAX_AUDIO_MB", "15")) * 1024 * 1024)


async def read_validated_audio(audio: UploadFile, duration_seconds: float) -> bytes:
    """Validate an answer upload; plain-language errors, never a crash."""
    if duration_seconds is None or duration_seconds < 1.5:
        raise HTTPException(
            status_code=400,
            detail="That recording was too short. Hold the answer for a few "
                   "seconds and speak a full sentence or two.",
        )
    if duration_seconds > 600:
        raise HTTPException(
            status_code=400,
            detail="That recording is too long. Keep each answer under a "
                   "few minutes, like a real interview.",
        )
    suffix = Path(audio.filename or "").suffix.lower()
    content_type = (audio.content_type or "").split(";")[0].strip().lower()
    if suffix and suffix not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="That file type is not supported. Record your answer "
                   "with the microphone button instead.",
        )
    if content_type and content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            status_code=400,
            detail="That audio format is not supported. Record your answer "
                   "with the microphone button instead.",
        )
    data = await audio.read(max_audio_bytes() + 1)
    if not data:
        raise HTTPException(
            status_code=400,
            detail="We didn't receive any audio. Check your microphone and "
                   "record your answer again.",
        )
    if len(data) > max_audio_bytes():
        raise HTTPException(
            status_code=413,
            detail="That recording is too large. Keep each answer to a "
                   "couple of minutes and try again.",
        )
    return data


async def transcribe_with_groq(data: bytes, filename: str, content_type: str) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Transcription is not configured yet. The site owner "
                   "needs to set the API key.",
        )
    timeout = float(os.getenv("TRANSCRIBE_TIMEOUT_SECONDS", "45"))
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": (filename or "answer.webm", data,
                                content_type or "audio/webm")},
                data={"model": "whisper-large-v3-turbo"},
            )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Transcription took too long. Check your connection "
                   "and record that answer again.",
        )
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="We couldn't reach the transcription service. Check "
                   "your connection and try again.",
        )
    if resp.status_code == 429:
        raise HTTPException(
            status_code=429,
            detail="The free transcription limit was hit for now. Wait a "
                   "minute and record that answer again.",
        )
    if resp.status_code != 200:
        logger.warning("transcription_failed status=%s", resp.status_code)
        raise HTTPException(
            status_code=502,
            detail="Transcription failed for that recording. Please "
                   "record your answer again.",
        )
    text = str(resp.json().get("text") or "").strip()
    if not text:
        raise HTTPException(
            status_code=400,
            detail="We couldn't hear any speech in that recording. Move "
                   "closer to the microphone and try again.",
        )
    return text


async def transcribe_audio(audio: UploadFile, duration_seconds: float) -> str:
    data = await read_validated_audio(audio, duration_seconds)
    if mock_mode():
        return MOCK_TRANSCRIPT
    return await transcribe_with_groq(
        data, audio.filename or "answer.webm", audio.content_type or "audio/webm")


async def metrics_with_audio(transcript: str, duration_seconds: float,
                             audio_wav: UploadFile | None) -> dict:
    """Transcript metrics plus audio delivery indicators when available."""
    metrics = delivery_metrics(transcript, duration_seconds)
    metrics["audio"] = None
    if audio_wav is not None:
        try:
            metrics["audio"] = analyze_wav_bytes(
                await audio_wav.read(max_audio_bytes() + 1))
        except Exception:
            metrics["audio"] = None  # never crash the answer flow
    return metrics


@app.post("/api/transcribe")
async def transcribe(audio: UploadFile = File(...), duration_seconds: float = Form(...),
                     audio_wav: UploadFile | None = File(None)):
    started = time.perf_counter()
    transcript = await transcribe_audio(audio, duration_seconds)
    transcribe_done = time.perf_counter()
    metrics = await metrics_with_audio(transcript, duration_seconds, audio_wav)
    total = time.perf_counter() - started
    return {
        "transcript": transcript,
        "metrics": metrics,
        "latency_seconds": round(total, 2),
        "latency": {
            "transcribe_seconds": round(transcribe_done - started, 2),
            "total_seconds": round(total, 2),
        },
    }


# ---------- Phase 2: sessions ----------

class StartSession(BaseModel):
    mode: str
    project: dict | None = None
    question: str | None = None  # question-bank practice: asked first


class ResumeScoreRequest(BaseModel):
    text: str
    target_role: str = ""


class JdMatchRequest(BaseModel):
    resume_text: str
    jd_text: str
    role_label: str = ""


class GithubProject(BaseModel):
    url: str


class ManualProject(BaseModel):
    name: str
    description: str
    tech_stack: str = ""


class ResumeText(BaseModel):
    text: str


# Basic per-IP session-creation cap (abuse/cost guard on the free tier).
_session_hits: dict[str, deque] = defaultdict(deque)


def check_session_rate_limit(request: Request) -> None:
    limit = int(os.getenv("SESSION_RATE_LIMIT_PER_HOUR", "120"))
    if limit <= 0:
        return
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    hits = _session_hits[ip]
    while hits and hits[0] < now - 3600:
        hits.popleft()
    if len(hits) >= limit:
        raise HTTPException(
            status_code=429,
            detail="You've started a lot of sessions in the last hour. "
                   "Take a short break and come back soon.",
        )
    hits.append(now)


@app.post("/api/resume")
async def resume_profile(body: ResumeText):
    """Extract projects/skills from pasted resume text for a Resume round."""
    try:
        text = validate_resume_text(body.text)
    except ResumeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    profile = await extract_resume_profile(text)
    return {"resume": profile, "mock_ai": mock_mode()}


async def _read_pdf_upload(file: UploadFile) -> dict:
    """Read + extract an uploaded PDF resume, plain-language errors."""
    data = await file.read()
    try:
        return extract_pdf_text(data, file.filename or "",
                                file.content_type or "")
    except PdfError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/resume/pdf")
async def resume_profile_pdf(file: UploadFile = File(...)):
    """Resume-round profile from an uploaded PDF (text extracted here)."""
    extracted = await _read_pdf_upload(file)
    try:
        text = validate_resume_text(extracted["text"])
    except ResumeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    profile = await extract_resume_profile(text)
    return {"resume": profile, "mock_ai": mock_mode(),
            "extracted": {k: extracted[k] for k in
                          ("filename", "pages", "word_count", "preview")},
            "extracted_text": text}


@app.post("/api/project/github")
async def project_from_github(body: GithubProject):
    """Fetch a public repo's metadata + README to interview about it."""
    try:
        parse_github_url(body.url)  # validate even in mock mode
    except ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if mock_mode():
        return {"project": dict(MOCK_PROJECT), "mock_ai": True}
    try:
        project = await fetch_github_project(body.url)
    except ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"project": project, "mock_ai": False}


@app.post("/api/project/manual")
def project_from_manual(body: ManualProject):
    """Project context from the user's own words (private repo, no repo...)."""
    try:
        project = manual_project(body.name, body.description, body.tech_stack)
    except ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if mock_mode():
        project = {**project, "mock": True}
    return {"project": project, "mock_ai": mock_mode()}


def current_prompt(session: dict) -> dict | None:
    """What the candidate should answer next, or None when finished."""
    if session["status"] == "completed":
        return None
    index = session["current_index"]
    if session["stage"] == "followup":
        return {
            "kind": "followup",
            "question_number": index + 1,
            "total_questions": QUESTIONS_PER_SESSION,
            "question": session["followup_question"],
        }
    return {
        "kind": "main",
        "question_number": index + 1,
        "total_questions": QUESTIONS_PER_SESSION,
        "question": session["questions"][index],
    }


def session_view(session: dict) -> dict:
    return {
        "session_id": session["id"],
        "mode": session["mode"],
        "mode_label": MODES[session["mode"]]["label"],
        "status": session["status"],
        "mock_ai": mock_mode(),
        "project": project_summary(session.get("project")),
        "prompt": current_prompt(session),
    }


@app.get("/api/modes")
def modes():
    """The interview rounds for the picker (7 rounds + JD practice).

    The hidden "practice" mode backs question-bank practise sessions and
    is deliberately not a round card.
    """
    return {
        "modes": [
            {"id": mode_id, "label": info["label"],
             "description": info["description"],
             "questions_per_session": QUESTIONS_PER_SESSION}
            for mode_id, info in MODES.items() if not info.get("hidden")
        ]
    }


@app.post("/api/sessions")
async def start_session(body: StartSession, request: Request):
    check_session_rate_limit(request)
    if body.mode not in MODES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown mode '{body.mode}'. Pick one of: {', '.join(MODES)}",
        )
    if not mock_mode() and not os.getenv("GROQ_API_KEY"):
        raise HTTPException(
            status_code=503,
            detail="The interview service is not configured yet. The site "
                   "owner needs to set the API key.",
        )
    project = (sanitize_project(body.project)
               if body.mode in ("project", "resume", "jd") else None)
    custom = (body.question or "").strip()[:500]
    if custom:
        # Question-bank practice: this question first, then the mode bank.
        bank = [q for q in pick_questions(body.mode, offset=db.session_count())
                if q != custom]
        questions = ([custom] + bank)[:QUESTIONS_PER_SESSION]
    elif project and body.mode == "resume":
        questions = await generate_resume_questions(project)
    elif project and body.mode == "jd":
        questions = await generate_jd_questions(project)
    elif project:
        # Questions grounded in the project the user added.
        questions = await generate_project_questions(project)
    else:
        # Generic bank (also the skip path: no project added, never blocked).
        questions = pick_questions(body.mode, offset=db.session_count())
    return session_view(db.create_session(body.mode, questions, project))


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    session = db.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session_view(session)


@app.post("/api/sessions/{session_id}/answer")
async def answer(session_id: str, audio: UploadFile = File(...),
                 duration_seconds: float = Form(...),
                 audio_wav: UploadFile | None = File(None)):
    started = time.perf_counter()
    session = db.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session["status"] == "completed":
        raise HTTPException(status_code=409, detail="This session is already finished.")

    prompt = current_prompt(session)
    transcript = await transcribe_audio(audio, duration_seconds)
    transcribe_done = time.perf_counter()
    metrics = await metrics_with_audio(transcript, duration_seconds, audio_wav)
    want_followup = prompt["kind"] == "main"
    feedback = await generate_feedback(
        MODES[session["mode"]]["label"], prompt["question"], transcript,
        session["current_index"], want_followup,
        project=session.get("project"),
    )
    answer_id = db.add_answer(
        session_id, session["current_index"], prompt["kind"], prompt["question"],
        transcript, metrics, feedback,
    )

    # Advance the state machine.
    if want_followup:
        session["stage"] = "followup"
        session["followup_question"] = feedback["followup_question"]
    else:
        session["stage"] = "main"
        session["followup_question"] = None
        session["current_index"] += 1
        if session["current_index"] >= QUESTIONS_PER_SESSION:
            session["status"] = "completed"
            session["completed_at"] = datetime.now(timezone.utc).isoformat()
    db.update_session(session)

    return {
        "answer_id": answer_id,
        "attempt": 1,
        "transcript": transcript,
        "metrics": metrics,  # delivery indicators, not a confidence score
        "scores": feedback["scores"],
        "strength": feedback["strength"],
        "improvement": feedback["improvement"],
        "mock_ai": mock_mode(),
        "done": session["status"] == "completed",
        "next_prompt": current_prompt(session),
        "latency_seconds": round(time.perf_counter() - started, 2),
        "latency": {
            "transcribe_seconds": round(transcribe_done - started, 2),
            "judge_seconds": round(time.perf_counter() - transcribe_done, 2),
            "total_seconds": round(time.perf_counter() - started, 2),
        },
    }


# ---------- Phase 3: retry, history, progress, report ----------

def _average(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def _latest_attempts(answers: list[dict]) -> list[dict]:
    """One answer per question slot: the latest attempt (final performance)."""
    latest = {}
    for a in answers:
        key = (a["question_index"], a["kind"])
        if key not in latest or a.get("attempt", 1) >= latest[key].get("attempt", 1):
            latest[key] = a
    return [latest[key] for key in sorted(latest)]


def _averages(answers: list[dict]) -> dict:
    latest = _latest_attempts(answers)
    audio = [a["metrics"].get("audio") for a in latest]
    audio = [a for a in audio if a]
    return {
        "scores": {key: _average([a["scores"][key] for a in latest]) for key in RUBRIC},
        "overall_score": _average(
            [sum(a["scores"][key] for key in RUBRIC) / len(RUBRIC) for a in latest]
        ),
        "words_per_minute": _average([a["metrics"]["words_per_minute"] for a in latest]),
        "fillers_per_minute": _average(
            [a["metrics"]["fillers_per_minute"] for a in latest]
        ),
        "pause_count": _average([a["pause_count"] for a in audio]),
        "longest_pause_seconds": _average(
            [a["longest_pause_seconds"] for a in audio]
        ),
    }


def _answer_view(a: dict) -> dict:
    return {
        "answer_id": a["id"],
        "question_number": a["question_index"] + 1,
        "kind": a["kind"],
        "attempt": a.get("attempt", 1),
        "retry_of": a.get("retry_of"),
        "question": a["question"],
        "transcript": a["transcript"],
        "metrics": a["metrics"],
        "scores": a["scores"],
        "strength": a["strength"],
        "improvement": a["improvement"],
    }


@app.post("/api/sessions/{session_id}/retry/{answer_id}")
async def retry(session_id: str, answer_id: int, audio: UploadFile = File(...),
                duration_seconds: float = Form(...),
                audio_wav: UploadFile | None = File(None)):
    """Retry one already-answered question without disturbing session flow.

    Works mid-session (right after feedback) and after completion (from the
    report). The new attempt is scored the same way and returned with every
    attempt at that question for side-by-side comparison.
    """
    started = time.perf_counter()
    session = db.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    original = db.get_answer(answer_id)
    if original is None or original["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Answer not found in this session.")

    transcript = await transcribe_audio(audio, duration_seconds)
    transcribe_done = time.perf_counter()
    metrics = await metrics_with_audio(transcript, duration_seconds, audio_wav)
    feedback = await generate_feedback(
        MODES[session["mode"]]["label"], original["question"], transcript,
        original["question_index"], want_followup=False,
        project=session.get("project"),
    )
    existing = db.attempts_for(
        session_id, original["question_index"], original["kind"]
    )
    attempt_number = max(a.get("attempt", 1) for a in existing) + 1
    new_id = db.add_answer(
        session_id, original["question_index"], original["kind"],
        original["question"], transcript, metrics, feedback,
        attempt=attempt_number, retry_of=original["id"],
    )
    attempts = db.attempts_for(
        session_id, original["question_index"], original["kind"]
    )
    return {
        "answer_id": new_id,
        "attempt": attempt_number,
        "transcript": transcript,
        "metrics": metrics,
        "scores": feedback["scores"],
        "strength": feedback["strength"],
        "improvement": feedback["improvement"],
        "mock_ai": mock_mode(),
        "comparison": {
            "question_number": original["question_index"] + 1,
            "kind": original["kind"],
            "question": original["question"],
            "attempts": [_answer_view(a) for a in attempts],
        },
        "latency_seconds": round(time.perf_counter() - started, 2),
        "latency": {
            "transcribe_seconds": round(transcribe_done - started, 2),
            "judge_seconds": round(time.perf_counter() - transcribe_done, 2),
            "total_seconds": round(time.perf_counter() - started, 2),
        },
    }


def _session_summary(session: dict) -> dict:
    answers = session.get("answers", [])
    return {
        "session_id": session["id"],
        "mode": session["mode"],
        "mode_label": MODES[session["mode"]]["label"],
        "status": session["status"],
        "project": project_summary(session.get("project")),
        "created_at": session["created_at"],
        "completed_at": session["completed_at"],
        "answers_count": len(_latest_attempts(answers)),
        "attempts_count": len(answers),
        "averages": _averages(answers),
    }


@app.get("/api/history")
def history():
    """Past sessions + tool runs, newest first."""
    return {
        "sessions": [_session_summary(s) for s in db.list_sessions()],
        "tool_runs": db.list_tool_runs(),
    }


@app.get("/api/progress")
def progress():
    """Oldest-to-newest series of completed sessions for the progress chart."""
    sessions = [
        s for s in reversed(db.list_sessions()) if s["status"] == "completed"
    ]
    resume_runs = list(reversed(db.list_tool_runs(kind="resume_score")))
    return {
        "sessions": [_session_summary(s) for s in sessions],
        "resume_scores": [
            {"score": r["score"], "label": r["label"],
             "created_at": r["created_at"]} for r in resume_runs
        ],
    }


@app.get("/api/sessions/{session_id}/report")
def report(session_id: str):
    session = db.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    answers = db.list_answers(session_id)
    return {
        "session_id": session_id,
        "mode": session["mode"],
        "mode_label": MODES[session["mode"]]["label"],
        "status": session["status"],
        "mock_ai": mock_mode(),
        "project": project_summary(session.get("project")),
        # Every attempt, so retries show in the report; averages use the
        # latest attempt per question (final performance).
        "answers": [_answer_view(a) for a in answers],
        "averages": _averages(answers),
    }


# ---------- Platform tools: resume scorer, JD match, question bank ----------

MAX_JD_CHARS = 20000
MIN_JD_CHARS = 80


async def _score_resume(text: str, target_role: str) -> dict:
    started = time.perf_counter()
    heuristics = heuristic_score(text)
    review = await review_resume(text, target_role)
    if review:
        llm_score = round(sum(review["scores"].values())
                          / len(review["scores"]) * 10)
        overall = round(0.5 * heuristics["score"] + 0.5 * llm_score)
        basis = ("50% measurable checks + 50% reviewer judgement "
                 "(impact, clarity, relevance, structure).")
    else:
        llm_score = None
        overall = heuristics["score"]
        basis = ("Measurable checks only this time — the reviewer layer "
                 "was unavailable, so treat this as a floor, not a verdict.")
    run_id = db.add_tool_run(
        "resume_score", overall, target_role.strip()[:160] or "Resume",
        {"heuristic_score": heuristics["score"], "llm_score": llm_score})
    return {
        "run_id": run_id,
        "overall_score": overall,
        "label": score_label(overall),
        "basis": basis,
        "heuristic_score": heuristics["score"],
        "llm_score": llm_score,
        "components": heuristics["components"],
        "stats": heuristics["stats"],
        "review": review,
        "mock_ai": mock_mode(),
        "latency_seconds": round(time.perf_counter() - started, 2),
    }


@app.post("/api/resume-score")
async def resume_score(body: ResumeScoreRequest, request: Request):
    """Score a resume: transparent heuristics + LLM judgement layer."""
    check_session_rate_limit(request)
    try:
        text = validate_resume_text(body.text)
    except ResumeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await _score_resume(text, body.target_role)


@app.post("/api/resume-score/pdf")
async def resume_score_pdf(request: Request,
                           file: UploadFile = File(...),
                           target_role: str = Form("")):
    """Score an uploaded PDF resume; returns the extracted-text preview
    alongside the score so the user can see exactly what was read."""
    check_session_rate_limit(request)
    extracted = await _read_pdf_upload(file)
    try:
        text = validate_resume_text(extracted["text"])
    except ResumeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = await _score_resume(text, target_role)
    result["extracted"] = {k: extracted[k] for k in
                           ("filename", "pages", "word_count", "preview")}
    result["extracted_text"] = text
    return result


async def _jd_match(resume_text: str, jd_text: str,
                    role_label: str) -> dict:
    started = time.perf_counter()
    jd_text = (jd_text or "").strip()
    if len(jd_text) < MIN_JD_CHARS:
        raise HTTPException(
            status_code=400,
            detail="Paste more of the job description — at least the "
                   "requirements/skills section — so the match means something.")
    jd_text = jd_text[:MAX_JD_CHARS]
    extra = await extract_jd_keywords(jd_text)
    result = jd_match(resume_text, jd_text, extra)
    if not result["jd_keywords"]:
        raise HTTPException(
            status_code=400,
            detail="We couldn't find recognisable skills in that job "
                   "description. Paste the requirements section and try again.")
    run_id = db.add_tool_run(
        "jd_match", result["match_percent"],
        role_label.strip()[:160] or "Job description",
        {"matched": result["matched"], "missing": result["missing"]})
    return {
        "run_id": run_id,
        **result,
        "mock_ai": mock_mode(),
        "latency_seconds": round(time.perf_counter() - started, 2),
    }


@app.post("/api/jd-match")
async def jd_match_endpoint(body: JdMatchRequest, request: Request):
    """Keyword coverage of a job description by the user's resume."""
    check_session_rate_limit(request)
    try:
        resume_text = validate_resume_text(body.resume_text)
    except ResumeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await _jd_match(resume_text, body.jd_text, body.role_label)


@app.post("/api/jd-match/pdf")
async def jd_match_pdf(request: Request,
                       file: UploadFile = File(...),
                       jd_text: str = Form(...),
                       role_label: str = Form("")):
    """JD match with the resume side as an uploaded PDF."""
    check_session_rate_limit(request)
    extracted = await _read_pdf_upload(file)
    try:
        resume_text = validate_resume_text(extracted["text"])
    except ResumeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = await _jd_match(resume_text, jd_text, role_label)
    result["extracted"] = {k: extracted[k] for k in
                           ("filename", "pages", "word_count", "preview")}
    result["extracted_text"] = resume_text
    return result


@app.get("/api/questions")
def question_bank(mode: str = "", category: str = "", group: str = "",
                  difficulty: str = "", q: str = ""):
    """Browse/search the full question bank.

    Categories cover DSA topics, CS fundamentals, ML/AI basics, and the
    interview rounds. Filters: category id, group, difficulty
    (Easy/Medium/Hard), free-text q. `mode` is the legacy spelling of
    category for round banks. Each question carries its difficulty and
    each category the session mode "Practise this" should start.
    """
    needle = q.strip().lower()
    wanted_diff = difficulty.strip().capitalize()
    categories = []
    for cat in bank_categories(MODES):
        if category and category != cat["id"]:
            continue
        if mode and mode != cat["id"]:
            continue
        if group and group.lower() != cat["group"].lower():
            continue
        questions = [
            item for item in cat["questions"]
            if (not needle or needle in item["text"].lower())
            and (wanted_diff not in DIFFICULTIES
                 or item["difficulty"] == wanted_diff)
        ]
        if questions:
            categories.append({**cat, "questions": questions})
    return {"categories": categories,
            "groups": sorted({c["group"] for c in bank_categories(MODES)},
                             key=["DSA", "CS fundamentals", "ML / AI",
                                  "Interview rounds"].index),
            "difficulties": list(DIFFICULTIES),
            "total": sum(len(c["questions"]) for c in categories)}


# ---------- Single-service deployment: serve the frontend ----------
# In production one service serves API + website (same origin, HTTPS from
# the platform, so the microphone works). Locally the frontend can still
# be served separately on :5173; the API routes above take precedence.
_frontend_dir = Path(os.getenv(
    "FRONTEND_DIR",
    str(Path(__file__).resolve().parent.parent.parent / "frontend"),
))
class _FrontendFiles(StaticFiles):
    """Static frontend with cache rules that prevent stale-UI bugs:
    the HTML page is always revalidated (so new asset versions are
    picked up immediately), while versioned assets (?v=...) may be
    cached hard because their URL changes with every release."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        query = scope.get("query_string", b"").decode("latin-1")
        if path in ("", ".", "index.html") or path.endswith(".html"):
            response.headers["Cache-Control"] = "no-cache"
        elif "v=" in query:
            response.headers["Cache-Control"] = (
                "public, max-age=31536000, immutable")
        return response


if _frontend_dir.is_dir():
    app.mount("/", _FrontendFiles(directory=str(_frontend_dir), html=True),
              name="frontend")
