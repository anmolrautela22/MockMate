"""LLM question generation, follow-ups + rubric scoring via Groq chat API.

Uses the same GROQ_API_KEY as Whisper transcription; no second key needed.
Default model is Groq's current free production chat model; override with
the GROQ_LLM_MODEL environment variable if Groq changes its catalogue.

One LLM call per answer returns scores, one strength, one improvement, and
(for main questions) one follow-up question based on the actual transcript.
If anything goes wrong, we fall back to a labelled generic feedback instead
of crashing the interview.
"""

import json
import os
import re

import httpx
import logging

logger = logging.getLogger('mockmate.llm')

from .questions import QUESTIONS_PER_SESSION, generic_project_questions

DEFAULT_MODEL = "openai/gpt-oss-20b"
RUBRIC = ["structure", "technical_depth", "clarity", "examples"]

MOCK_FOLLOWUPS = [
    "Mock follow-up: can you give one concrete example or number that proves that worked?",
    "Mock follow-up: what was the hardest trade-off you faced there, and why did you choose that option?",
    "Mock follow-up: if an interviewer pushed back on that answer, what would you say?",
    "Mock follow-up: how would you explain that same thing to a non-technical person?",
    "Mock follow-up: what would you do differently if you started that again today?",
]


def mock_feedback(question_index: int, want_followup: bool) -> dict:
    """Deterministic sample feedback for MOCK_AI=1 (no key, no network)."""
    return {
        "scores": {"structure": 4, "technical_depth": 3, "clarity": 4, "examples": 3},
        "strength": "Mock feedback: clear opening that states the problem first.",
        "improvement": "Mock feedback: add one concrete number or example to back the claim.",
        "followup_question": (
            MOCK_FOLLOWUPS[question_index % len(MOCK_FOLLOWUPS)] if want_followup else None
        ),
        "mock": True,
    }


def fallback_feedback(want_followup: bool) -> dict:
    """Used when the LLM reply cannot be parsed or the call fails."""
    return {
        "scores": {key: 3 for key in RUBRIC},
        "strength": "You gave a complete answer; detailed feedback was unavailable this time.",
        "improvement": "Try again with a clear structure: problem, approach, result.",
        "followup_question": (
            "Can you give a concrete example that supports your answer?"
            if want_followup else None
        ),
        "mock": False,
        "fallback": True,
    }


def _clamp_score(value) -> int:
    try:
        return max(1, min(5, int(round(float(value)))))
    except (TypeError, ValueError):
        return 3


def parse_feedback(text: str, want_followup: bool) -> dict:
    """Parse the LLM's JSON reply defensively; never raises."""
    if not text:
        return fallback_feedback(want_followup)
    # Strip markdown fences, then grab the outermost {...} block.
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return fallback_feedback(want_followup)
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return fallback_feedback(want_followup)
    if not isinstance(data, dict):
        return fallback_feedback(want_followup)

    raw_scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
    feedback = {
        "scores": {key: _clamp_score(raw_scores.get(key)) for key in RUBRIC},
        "strength": str(data.get("strength") or "You answered the question directly."),
        "improvement": str(data.get("improvement") or "Add a concrete example or number."),
        "followup_question": None,
        "mock": False,
    }
    if want_followup:
        followup = str(data.get("followup_question") or "").strip()
        feedback["followup_question"] = (
            followup or "Can you give a concrete example that supports your answer?"
        )
    return feedback


def _project_block(project: dict | None) -> str:
    """Grounding context so follow-ups/scoring probe the real project."""
    if not project:
        return ""
    bits = [f"Project name: {project.get('name', '')}"]
    if project.get("description"):
        bits.append(f"Description: {project['description']}")
    tech = project.get("tech_stack") or project.get("language")
    if tech:
        bits.append(f"Tech stack: {tech}")
    if project.get("topics"):
        bits.append("Topics: " + ", ".join(project["topics"]))
    if project.get("readme_excerpt"):
        bits.append("README excerpt:\n" + project["readme_excerpt"][:2500])
    return (
        "\nThe candidate is being interviewed about THEIR project:\n"
        + "\n".join(bits)
        + "\nUse only facts from this context and the candidate's answer; "
          "do not invent features the project does not have.\n"
    )


def judge_prompt(mode_label: str, question: str, transcript: str, want_followup: bool,
            project: dict | None = None) -> str:
    followup_line = (
        '"followup_question": "<one short follow-up question that digs into '
        'something specific the candidate actually said>"'
        if want_followup
        else '"followup_question": null'
    )
    return f"""You are a friendly but honest interview coach for a third-year engineering
student targeting software / AI-ML internships. Mode: {mode_label}.{_project_block(project)}

Question asked: {question}
Candidate's spoken answer (transcribed): {transcript}

Score the answer 1-5 on each rubric item:
- structure: clear flow (problem -> approach -> result, or claim -> example -> conclusion)
- technical_depth: correct, specific technical detail (for HR, depth of reasoning)
- clarity: easy to follow when heard once
- examples: concrete examples, numbers, or evidence instead of vague claims

Reply with ONLY a JSON object, no markdown, in exactly this shape:
{{"scores": {{"structure": 3, "technical_depth": 3, "clarity": 3, "examples": 3}},
 "strength": "<one specific strength, one sentence>",
 "improvement": "<one specific improvement, one sentence>",
 {followup_line}}}"""


async def _groq_chat(prompt: str, max_tokens: int = 600) -> str | None:
    """One Groq chat call asking for a JSON object. None on any failure."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return None
    model = os.getenv("GROQ_LLM_MODEL") or DEFAULT_MODEL
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"  # keep latency and token use down
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
        if resp.status_code != 200:
            logger.warning("groq_chat_failed status=%s", resp.status_code)
            return None
        return resp.json()["choices"][0]["message"]["content"]
    except Exception as exc:
        logger.warning("groq_chat_error type=%s", type(exc).__name__)
        return None


async def generate_feedback(mode_label: str, question: str, transcript: str,
                            question_index: int, want_followup: bool,
                            project: dict | None = None) -> dict:
    """Mock, real Groq call, or fallback. Always returns a feedback dict."""
    if os.getenv("MOCK_AI") == "1":
        return mock_feedback(question_index, want_followup)
    content = await _groq_chat(
        judge_prompt(mode_label, question, transcript, want_followup, project)
    )
    if content is None:
        return fallback_feedback(want_followup)
    return parse_feedback(content, want_followup)


# ---------- project question generation ----------

def mock_project_questions(project: dict) -> list[str]:
    """Deterministic sample questions for mock mode, using the project name."""
    name = project.get("name") or "your project"
    return [
        f"Mock question: explain {name}. What problem does it solve, and who is it for?",
        f"Mock question: walk me through how {name} works under the hood.",
        f"Mock question: what was the hardest bug or design decision in {name}?",
        f"Mock question: how did you evaluate {name} \u2014 what proves it works?",
        f"Mock question: how would {name} scale, and what are its current limits?",
    ]


def parse_generated_questions(text: str | None, project_name: str) -> list[str]:
    """Parse the LLM's question list defensively; fill/fall back to generic.

    Always returns exactly QUESTIONS_PER_SESSION questions.
    """
    fallback = generic_project_questions(project_name)
    if not text:
        return fallback
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    data = None
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = cleaned.find(opener), cleaned.rfind(closer)
        if start != -1 and end > start:
            try:
                data = json.loads(cleaned[start:end + 1])
                break
            except json.JSONDecodeError:
                continue
    raw = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        return fallback
    questions = []
    for item in raw:
        q = str(item).strip()
        if len(q) < 10:
            continue
        if not q.endswith("?"):
            q += "?"
        if q not in questions:
            questions.append(q)
    for q in fallback:  # top up if the model returned too few
        if len(questions) >= QUESTIONS_PER_SESSION:
            break
        if q not in questions:
            questions.append(q)
    return questions[:QUESTIONS_PER_SESSION]


def _questions_prompt(project: dict) -> str:
    return f"""You are an interviewer preparing a project deep-dive round for a
third-year engineering student targeting software / AI-ML internships.
{_project_block(project)}
Write exactly {QUESTIONS_PER_SESSION} main interview questions about THIS
project, in this order of themes:
1. The problem it solves and who it is for
2. Architecture / how it works under the hood, naming its actual tech
3. The hardest bug, failure, or design trade-off
4. Metrics / evaluation \u2014 how they know it works
5. Scaling, limits, and what they would build next

Rules: be specific to this project's real features and tech from the context
above; do not invent features, numbers, or tools that are not mentioned.
Each question is one or two sentences, spoken-interview style, ending in "?".

Reply with ONLY a JSON object, no markdown, in exactly this shape:
{{"questions": ["<question 1>", "<question 2>", "<question 3>", "<question 4>", "<question 5>"]}}"""


async def generate_project_questions(project: dict) -> list[str]:
    """Grounded questions for an added project. Mock/generic fallbacks included."""
    if os.getenv("MOCK_AI") == "1":
        return mock_project_questions(project)
    content = await _groq_chat(_questions_prompt(project), max_tokens=800)
    return parse_generated_questions(content, project.get("name") or "your project")


# ---------- resume round (Phase 5) ----------

async def extract_resume_profile(resume_text: str) -> dict:
    """LLM extraction of projects/skills; heuristic fallback, never raises."""
    from .resume import MOCK_RESUME_PROFILE, heuristic_profile, parse_resume_profile

    if os.getenv("MOCK_AI") == "1":
        return dict(MOCK_RESUME_PROFILE)
    prompt = f"""Extract interview context from this resume. Reply with ONLY a JSON
object, no markdown, in exactly this shape:
{{"summary": "<two sentences: who this candidate is and their strongest area>",
 "projects": ["<project name>"], "skills": ["<skill>"]}}
Use only facts present in the resume. Do not invent projects or skills.

Resume:
{resume_text[:8000]}"""
    content = await _groq_chat(prompt, max_tokens=500)
    if content is None:
        return heuristic_profile(resume_text)
    return parse_resume_profile(content, resume_text)


def mock_resume_questions(profile: dict) -> list[str]:
    projects = profile.get("projects") or ["your strongest project"]
    first = projects[0]
    return [
        f"Mock question: walk me through {first}. What exactly did you build?",
        "Mock question: which skill on your resume can you defend most deeply, and why?",
        "Mock question: pick a number or result on your resume. How was it measured?",
        "Mock question: what was the hardest technical problem behind your resume projects?",
        "Mock question: how does your resume prepare you for this exact role?",
    ]


def _resume_questions_prompt(profile: dict) -> str:
    return f"""You are an interviewer preparing a resume round for a student
targeting software / AI-ML internships. Interview them on THEIR resume:
projects: {", ".join(profile.get("projects") or []) or "not listed"}
skills: {", ".join(profile.get("skills") or []) or "not listed"}
summary: {profile.get("description", "")}
Resume excerpt:
{str(profile.get("readme_excerpt") or "")[:4000]}

Write exactly {QUESTIONS_PER_SESSION} main questions, in this order:
1. Their strongest listed project, end to end
2. A listed skill, probed deeply
3. A result/number/claim on the resume and how it was measured
4. The hardest technical problem behind their work
5. Fit for the role and what they would improve next
Be specific to names and claims actually present. Do not invent facts.
Each question one or two sentences, spoken style, ending in "?".

Reply with ONLY a JSON object, no markdown:
{{"questions": ["<q1>", "<q2>", "<q3>", "<q4>", "<q5>"]}}"""


async def generate_resume_questions(profile: dict) -> list[str]:
    if os.getenv("MOCK_AI") == "1":
        return mock_resume_questions(profile)
    content = await _groq_chat(_resume_questions_prompt(profile), max_tokens=800)
    # Reuse the defensive parser; generic fallback names the resume.
    return parse_generated_questions(content, "your strongest resume project")


# ---------- platform tools: resume scorer, JD match, JD practice ----------

RESUME_RUBRIC = ["impact", "clarity", "relevance", "structure"]

MOCK_RESUME_REVIEW = {
    "scores": {"impact": 7, "clarity": 8, "relevance": 7, "structure": 8},
    "strengths": [
        "Mock review: projects are named with their tech stack.",
        "Mock review: skills section is easy to scan.",
        "Mock review: education details are complete.",
    ],
    "fixes": [
        "Mock fix: add a number to your strongest project bullet.",
        "Mock fix: start every bullet with an action verb.",
        "Mock fix: cut filler phrases like 'responsible for'.",
        "Mock fix: move your strongest project to the top.",
        "Mock fix: link your GitHub next to your email.",
    ],
    "rewrites": [
        {"before": "Mock before: worked on a movie recommender project.",
         "after": "Mock after: Built a mood-aware movie recommender over [X] titles; "
                  "ranked results with embeddings and measured quality on [X] test queries."},
        {"before": "Mock before: responsible for testing the model.",
         "after": "Mock after: Evaluated the model on a held-out set, reaching [X]% accuracy "
                  "and cutting false positives by [X]%."},
    ],
    "mock": True,
}


def _clamp10(value) -> int:
    try:
        return max(0, min(10, int(round(float(value)))))
    except (TypeError, ValueError):
        return 5


def _str_items(raw, cap, length=300):
    if not isinstance(raw, list):
        return []
    return [str(x).strip()[:length] for x in raw if str(x).strip()][:cap]


def parse_resume_review(text: str | None) -> dict | None:
    """Parse the LLM resume review defensively. None -> heuristics only."""
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    raw_scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
    if not raw_scores:
        return None
    rewrites = []
    for item in data.get("rewrites") or []:
        if isinstance(item, dict) and item.get("before") and item.get("after"):
            rewrites.append({"before": str(item["before"])[:400],
                             "after": str(item["after"])[:500]})
    return {
        "scores": {key: _clamp10(raw_scores.get(key)) for key in RESUME_RUBRIC},
        "strengths": _str_items(data.get("strengths"), 3),
        "fixes": _str_items(data.get("fixes"), 5),
        "rewrites": rewrites[:3],
        "mock": False,
    }


async def review_resume(resume_text: str, target_role: str = "") -> dict | None:
    """LLM judgement layer for the Resume Scorer. None on any failure."""
    if os.getenv("MOCK_AI") == "1":
        return dict(MOCK_RESUME_REVIEW)
    role_line = f"Target role: {target_role[:120]}\n" if target_role.strip() else ""
    prompt = f"""You are an honest resume coach for a third-year engineering
student targeting software / AI-ML internships. {role_line}
Review this resume. Score 0-10 on: impact (results and numbers, not duties),
clarity (scannable, specific language), relevance (fit for the target role /
software-AI internships), structure (sections, ordering, consistency).

Rules: use only facts in the resume. NEVER invent metrics — in rewrites use
[X] placeholders where a number is missing. Fixes must be specific and
prioritised (biggest win first). Rewrites must start from actual bullet text.

Reply with ONLY a JSON object, no markdown, exactly this shape:
{{"scores": {{"impact": 5, "clarity": 5, "relevance": 5, "structure": 5}},
 "strengths": ["<s1>", "<s2>", "<s3>"],
 "fixes": ["<f1>", "<f2>", "<f3>", "<f4>", "<f5>"],
 "rewrites": [{{"before": "<actual bullet>", "after": "<stronger bullet with [X] for missing numbers>"}},
              {{"before": "<actual bullet>", "after": "<stronger bullet>"}}]}}

Resume:
{resume_text[:9000]}"""
    content = await _groq_chat(prompt, max_tokens=1100)
    return parse_resume_review(content)


def parse_jd_keywords(text: str | None) -> list[str]:
    """Extra JD keywords from the LLM, defensively parsed."""
    if not text:
        return []
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return []
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    return _str_items(data.get("keywords"), 15, length=60)


async def extract_jd_keywords(jd_text: str) -> list[str]:
    """LLM keyword extraction to widen the heuristic dictionary. [] on failure."""
    if os.getenv("MOCK_AI") == "1":
        return []
    prompt = f"""Extract the concrete skills, tools, and technologies this job
description asks for. Only things actually named or clearly required.
Reply with ONLY a JSON object, no markdown:
{{"keywords": ["<skill>", "<skill>"]}}

Job description:
{jd_text[:6000]}"""
    content = await _groq_chat(prompt, max_tokens=400)
    return parse_jd_keywords(content)


def mock_jd_questions(context: dict) -> list[str]:
    name = context.get("name") or "this role"
    return [
        f"Mock question: why are you a fit for {name}? Connect your projects to it.",
        "Mock question: which required skill from the job description is your strongest, and what proves it?",
        "Mock question: the JD asks for skills you may not have yet. How would you close that gap in the first month?",
        "Mock question: tell me about a project that matches what this team builds.",
        "Mock question: what would you build or improve first if you joined this team?",
    ]


async def generate_jd_questions(context: dict) -> list[str]:
    """Interview questions seeded with a job description (+ resume context)."""
    if os.getenv("MOCK_AI") == "1":
        return mock_jd_questions(context)
    prompt = f"""You are an interviewer for this role:
{context.get('name', 'Target role')}
{str(context.get('readme_excerpt') or '')[:5000]}

The candidate's background: {context.get('description', '')}
Skills they match: {context.get('tech_stack', '')}

Write exactly {QUESTIONS_PER_SESSION} main interview questions tailored to
THIS job description: fit for the role, depth in the required skills they
claim, how they would handle a required area they are weaker in, a project
that matches the team's work, and what they would do first in the role.
Use only facts above; do not invent company details. Each question one or
two sentences, spoken style, ending in "?".

Reply with ONLY a JSON object, no markdown:
{{"questions": ["<q1>", "<q2>", "<q3>", "<q4>", "<q5>"]}}"""
    content = await _groq_chat(prompt, max_tokens=800)
    return parse_generated_questions(content, context.get("name") or "this role")
