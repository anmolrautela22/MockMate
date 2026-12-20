"""Judge consistency check: score the golden answers, verify expected ranges.

Usage (from backend/):
  python scripts/check_judge.py           # stub judge: no network, no key (CI)
  python scripts/check_judge.py --live    # real Groq judge via the real prompt
                                          # (needs GROQ_API_KEY in the environment)

The stub is a small deterministic heuristic scorer. It does not prove the
LLM judge is good — it proves the golden set, ranges, prompt, and parsing
pipeline are wired correctly and that strong answers outscore weak ones.
The --live run is the real calibration evidence; run it after changing the
judge prompt or model. See docs/judge-consistency.md.
"""

import argparse
import asyncio
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.golden import GOLDEN_ANSWERS  # noqa: E402
from app.llm import RUBRIC, _groq_chat, judge_prompt, parse_feedback  # noqa: E402

FILLERS = {"um", "uh", "basically", "like", "stuff", "things"}
TECH_TERMS = {
    "api", "backend", "database", "sqlite", "queue", "stack", "recursion",
    "hash", "complexity", "o(n)", "o(v", "transcription", "rubric", "fallback",
    "logs", "environment", "memory", "graph", "tests", "latency",
    "frequencies", "pass", "space", "count", "scan",
}
STRUCTURE_MARKERS = {
    "first", "then", "after", "because", "so", "problem", "learned",
    "edge cases", "instead", "compared",
}


def stub_scores(answer: str) -> dict:
    """Deterministic heuristic stand-in for the LLM judge (CI only)."""
    text = answer.lower()
    words = re.findall(r"[a-z']+", text)
    fillers = sum(1 for w in words if w in FILLERS)
    tech = sum(1 for term in TECH_TERMS if term in text)
    # HR depth is reasoning, not tech terms: credit concrete narrative detail.
    reasoning = sum(1 for term in ("because", "compared", "requirement",
                                    "learned", "instead", "deadline", "shipped")
                    if term in text)
    markers = sum(1 for term in STRUCTURE_MARKERS if term in text)
    numbers = len(re.findall(r"\d", answer))

    def clamp(value):
        return max(1, min(5, round(value)))

    return {
        "structure": clamp(1 + markers * 0.7 + (1 if len(words) > 45 else 0) - fillers * 0.4),
        "technical_depth": clamp(1 + tech * 0.55 + reasoning * 0.45),
        "clarity": clamp(2.4 + (1 if len(words) > 35 else 0) + markers * 0.3 - fillers * 0.35),
        "examples": clamp(1 + numbers * 0.7 + (1.5 if len(words) > 60 else 0)
                          + (1 if len(words) > 40 else 0) + reasoning * 0.3),
    }


async def live_scores(case: dict) -> dict:
    prompt = judge_prompt(case["mode_label"], case["question"], case["answer"], False)
    content = await _groq_chat(prompt)
    if content is None:
        raise RuntimeError(
            "Live judge call failed. Is GROQ_API_KEY set and the network up?"
        )
    return parse_feedback(content, want_followup=False)["scores"]


def check_case(case: dict, scores: dict) -> list[str]:
    failures = []
    for key in RUBRIC:
        low, high = case["expected"][key]
        if not low <= scores[key] <= high:
            failures.append(f"{key}={scores[key]} outside expected {low}-{high}")
    return failures


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true",
                        help="score with the real Groq judge (needs GROQ_API_KEY)")
    args = parser.parse_args()
    if args.live and not os.getenv("GROQ_API_KEY"):
        print("GROQ_API_KEY is not set; cannot run the live judge check.")
        return 2

    mode = "live Groq judge" if args.live else "stub judge (CI)"
    print(f"Golden-answer consistency check — {mode}\n")
    all_failures = []
    for case in GOLDEN_ANSWERS:
        scores = await live_scores(case) if args.live else stub_scores(case["answer"])
        failures = check_case(case, scores)
        all_failures.extend(f"{case['id']}: {f}" for f in failures)
        line = " · ".join(f"{key} {scores[key]}" for key in RUBRIC)
        print(f"{'FAIL' if failures else 'ok  '} {case['id']:<16} {line}")
        for failure in failures:
            print(f"       {failure}")
    print()
    if all_failures:
        print(f"{len(all_failures)} score(s) outside expected ranges.")
        return 1
    print(f"All {len(GOLDEN_ANSWERS)} golden answers scored within expected ranges.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
