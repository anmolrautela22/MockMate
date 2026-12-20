"""Resume round: paste resume text, get interviewed on your own claims.

Text paste is the supported input (copy from any PDF/Doc). The profile is
extracted by the LLM when available and by a deterministic heuristic
otherwise, so the flow never blocks. The profile is stored in the same
context shape as an added project, which lets follow-ups and scoring probe
the resume exactly like a project deep-dive.
"""

import json
import os
import re

MAX_RESUME_CHARS = 20000
MIN_RESUME_CHARS = 80

KNOWN_SKILLS = [
    "Python", "C++", "C", "Java", "JavaScript", "TypeScript", "React",
    "React Native", "Node.js", "FastAPI", "Flask", "Django", "SQL",
    "PostgreSQL", "SQLite", "MongoDB", "Docker", "Git", "AWS", "Azure",
    "GCP", "Machine Learning", "Deep Learning", "PyTorch", "TensorFlow",
    "Scikit-learn", "Pandas", "NumPy", "FAISS", "Transformers", "NLP",
    "Computer Vision", "REST APIs", "HTML", "CSS", "MATLAB", "Linux",
]

MOCK_RESUME_PROFILE = {
    "name": "Your resume (mock)",
    "description": "Mock resume profile — sample projects and skills for testing.",
    "projects": ["Sample interview coach", "Sample recommender"],
    "skills": ["Python", "FastAPI", "Machine Learning"],
    "tech_stack": "Python, FastAPI, Machine Learning",
    "readme_excerpt": "Mock resume: built a sample interview coach and recommender.",
    "source": "resume",
    "mock": True,
}


class ResumeError(Exception):
    """Plain-language problem the user can act on."""


def validate_resume_text(text: str) -> str:
    cleaned = re.sub(r"\n{3,}", "\n\n", (text or "").strip())
    if len(cleaned) < MIN_RESUME_CHARS:
        raise ResumeError(
            "Paste a bit more of your resume — at least your projects and "
            "skills sections — so the questions can be about your real work."
        )
    return cleaned[:MAX_RESUME_CHARS]


def heuristic_profile(text: str) -> dict:
    """Deterministic extraction fallback: skills by keyword, project-ish lines."""
    skills = [s for s in KNOWN_SKILLS
              if re.search(r"(?<![A-Za-z])" + re.escape(s) + r"(?![A-Za-z])",
                           text, re.IGNORECASE)]
    projects = []
    in_projects = False
    for line in text.splitlines():
        stripped = line.strip(" \t•-*")
        if re.match(r"(?i)^(projects?|personal projects|academic projects)\b", stripped):
            in_projects = True
            continue
        if in_projects and re.match(
                r"(?i)^(education|experience|skills|achievements|certifications)\b",
                stripped):
            in_projects = False
        if in_projects and 3 <= len(stripped) <= 90 and not stripped.endswith("."):
            # Title-like lines only: skip long description sentences.
            if len(stripped.split()) <= 10:
                projects.append(stripped)
        if len(projects) >= 6:
            break
    summary_bits = []
    if projects:
        summary_bits.append("Projects: " + "; ".join(projects[:4]))
    if skills:
        summary_bits.append("Skills: " + ", ".join(skills[:10]))
    return {
        "name": "Your resume",
        "description": ". ".join(summary_bits) or "Resume provided by the candidate.",
        "projects": projects,
        "skills": skills,
        "tech_stack": ", ".join(skills[:12]),
        "readme_excerpt": text[:6000],
        "source": "resume",
        "mock": os.getenv("MOCK_AI") == "1",
    }


def parse_resume_profile(text: str | None, resume_text: str) -> dict:
    """Parse LLM extraction JSON defensively; heuristic fallback."""
    fallback = heuristic_profile(resume_text)
    if not text:
        return fallback
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return fallback
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return fallback
    if not isinstance(data, dict):
        return fallback

    def str_list(key, cap=8):
        raw = data.get(key)
        if not isinstance(raw, list):
            return []
        return [str(x).strip()[:120] for x in raw if str(x).strip()][:cap]

    projects = str_list("projects") or fallback["projects"]
    skills = str_list("skills", 14) or fallback["skills"]
    summary = str(data.get("summary") or "").strip()[:600] or fallback["description"]
    return {
        "name": "Your resume",
        "description": summary,
        "projects": projects,
        "skills": skills,
        "tech_stack": ", ".join(skills[:12]),
        "readme_excerpt": resume_text[:6000],
        "source": "resume",
        "mock": False,
    }
