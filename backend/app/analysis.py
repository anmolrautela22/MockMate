"""Basic delivery metrics from a transcript. Pure functions, easy to test."""

import re

FILLER_WORDS = {"um", "uh", "er", "like", "actually", "basically", "literally"}
FILLER_PHRASES = ["you know", "i mean", "sort of", "kind of"]


def count_fillers(transcript: str) -> int:
    text = transcript.lower()
    count = sum(text.count(phrase) for phrase in FILLER_PHRASES)
    words = re.findall(r"[a-z']+", text)
    count += sum(1 for w in words if w in FILLER_WORDS)
    return count


def delivery_metrics(transcript: str, duration_seconds: float) -> dict:
    words = re.findall(r"[A-Za-z']+", transcript)
    word_count = len(words)
    minutes = max(duration_seconds, 1.0) / 60.0
    fillers = count_fillers(transcript)
    return {
        "word_count": word_count,
        "duration_seconds": round(duration_seconds, 1),
        "words_per_minute": round(word_count / minutes) if word_count else 0,
        "filler_count": fillers,
        "fillers_per_minute": round(fillers / minutes, 1),
    }
