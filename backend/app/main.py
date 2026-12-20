"""MockMate backend — Phase 1 voice loop.

Endpoints:
  GET  /health          -> {"status": "ok"}
  GET  /api/question    -> one interview question (Project deep-dive mode)
  POST /api/transcribe  -> audio file + duration -> transcript + delivery metrics

Speech-to-text uses Groq's free Whisper plan. Set MOCK_AI=1 to run the full
loop with a sample transcript and no API key.
"""

import os
import time

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .analysis import delivery_metrics

app = FastAPI(title="MockMate")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten before public deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

MOCK_TRANSCRIPT = (
    "Um, so basically ToneSense is a speech emotion recognition project. "
    "I trained a CNN plus BiGRU model on RAVDESS, you know, with a "
    "speaker-independent split so the model generalises to new voices."
)

QUESTIONS = [
    "Explain your ToneSense project. What problem does it solve, and how did you build it?",
    "Tell me about a time your model failed in the real world. How did you debug it?",
    "Why did you choose a speaker-independent split for your dataset?",
]


@app.get("/health")
def health():
    return {"status": "ok", "mock_ai": os.getenv("MOCK_AI") == "1"}


@app.get("/api/question")
def question(index: int = 0):
    return {"index": index % len(QUESTIONS), "question": QUESTIONS[index % len(QUESTIONS)]}


async def transcribe_with_groq(audio: UploadFile) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="GROQ_API_KEY is not set. Add it to .env, or run with MOCK_AI=1.",
        )
    data = await audio.read()
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": (audio.filename or "answer.webm", data, audio.content_type)},
            data={"model": "whisper-large-v3-turbo"},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Transcription failed: {resp.text[:200]}")
    return resp.json()["text"]


@app.post("/api/transcribe")
async def transcribe(audio: UploadFile = File(...), duration_seconds: float = Form(...)):
    started = time.perf_counter()
    if os.getenv("MOCK_AI") == "1":
        transcript = MOCK_TRANSCRIPT
    else:
        transcript = await transcribe_with_groq(audio)
    return {
        "transcript": transcript,
        "metrics": delivery_metrics(transcript, duration_seconds),
        "latency_seconds": round(time.perf_counter() - started, 2),
    }
