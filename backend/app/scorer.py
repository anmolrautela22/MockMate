"""Resume Scorer + JD Match: deterministic heuristics first, LLM second.

The heuristic layer always works (no key, no network) and every point is
explained, so the score is never a magic number. The LLM layer (llm.py)
adds judgement — impact, clarity, relevance, structure — plus prioritised
fixes and grounded bullet rewrites. Overall = 50% heuristics + 50% LLM
when the LLM reply is usable; heuristics alone (labelled) otherwise.
"""

import re

from .resume import KNOWN_SKILLS

# Wider dictionary for JD keyword extraction (heuristic layer).
EXTRA_SKILLS = [
    "Go", "Rust", "Kotlin", "Swift", "PHP", "Ruby", "Scala", "R",
    "Angular", "Vue", "Next.js", "Express", "Spring", "GraphQL",
    "Kubernetes", "Terraform", "Jenkins", "CI/CD", "Kafka", "Redis",
    "Elasticsearch", "MySQL", "Firebase", "Supabase", "Hadoop", "Spark",
    "Airflow", "dbt", "Tableau", "Power BI", "Excel", "Figma",
    "Data Structures", "Algorithms", "System Design", "OOP",
    "Operating Systems", "DBMS", "Computer Networks", "Microservices",
    "Unit Testing", "Pytest", "Jest", "Selenium", "Agile", "Scrum",
    "LLM", "RAG", "LangChain", "OpenCV", "YOLO", "Hugging Face",
    "Streamlit", "Tailwind", "Bootstrap", "SASS", "Webpack", "Vite",
    "WebSockets", "gRPC", "RabbitMQ", "Nginx", "Ansible", "Prometheus",
    "Grafana", "Sentry", "Jira", "Confluence", "Notion", "Canva",
    "Communication", "Teamwork", "Leadership", "Problem Solving",
    "Data Analysis", "A/B Testing", "Statistics", "Linear Algebra",
]
ALL_SKILLS = list(dict.fromkeys(KNOWN_SKILLS + EXTRA_SKILLS))

ALIASES = {
    "JavaScript": ["JS"],
    "TypeScript": ["TS"],
    "Machine Learning": ["ML"],
    "Deep Learning": ["DL"],
    "Natural Language Processing": ["NLP"],
    "REST APIs": ["REST", "REST API", "RESTful"],
    "Node.js": ["Node", "NodeJS"],
    "React Native": ["React-Native"],
    "CI/CD": ["CI CD", "Continuous Integration"],
    "Data Structures": ["DSA"],
    "PostgreSQL": ["Postgres"],
    "Kubernetes": ["K8s"],
    "LLM": ["Large Language Models", "Large Language Model"],
}

ACTION_VERBS = {
    "built", "designed", "developed", "implemented", "created", "led",
    "improved", "reduced", "increased", "automated", "deployed",
    "optimised", "optimized", "trained", "engineered", "launched",
    "shipped", "delivered", "analysed", "analyzed", "researched",
    "integrated", "migrated", "refactored", "tested", "debugged",
    "architected", "scaled", "achieved", "won", "published", "mentored",
    "managed", "coordinated", "presented", "wrote", "maintained",
    "contributed", "collaborated", "spearheaded", "drove", "cut",
    "boosted", "streamlined", "prototyped", "evaluated", "modelled",
    "modeled", "visualised", "visualized", "secured", "configured",
}

WEAK_PHRASES = [
    "responsible for", "hardworking", "hard working", "team player",
    "detail-oriented", "detail oriented", "go-getter", "self-motivated",
    "duties included", "worked on various", "helped with", "assisted in",
    "passionate about", "quick learner", "synergy", "think outside the box",
]

SECTION_PATTERNS = {
    "education": r"education|academic background|qualifications",
    "experience": r"experience|employment|internships?|work history",
    "projects": r"projects?|personal projects|academic projects",
    "skills": r"skills|technical skills|technologies|tech stack|competencies",
}

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE_RE = re.compile(r"(?:\+?\d[\s-]?){10,}")
_LINK_RE = re.compile(r"(linkedin\.com|github\.com|https?://|www\.)", re.I)
_BULLET_RE = re.compile(r"^\s*[•\-\*▪◦·]\s+(.*\S)\s*$")
_NUMBER_RE = re.compile(r"\d|%|₹|\$|x\b|times\b", re.I)
_DATE_RE = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}\b"
    r"|\b\d{1,2}/\d{4}\b|\b(?:19|20)\d{2}\s*[-–—]\s*(?:present|(?:19|20)\d{2})\b",
    re.I,
)


def _skill_present(skill: str, text: str) -> bool:
    names = [skill] + ALIASES.get(skill, [])
    for name in names:
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])",
                     text, re.IGNORECASE):
            return True
    return False


def find_skills(text: str) -> list[str]:
    return [s for s in ALL_SKILLS if _skill_present(s, text)]


def extract_bullets(text: str) -> list[str]:
    bullets = []
    for line in text.splitlines():
        match = _BULLET_RE.match(line)
        if match:
            bullets.append(match.group(1).strip())
    if len(bullets) >= 3:
        return bullets
    # Pasted-from-PDF resumes often lose bullet glyphs: fall back to
    # sentence-like lines under experience/projects as pseudo-bullets.
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip().split()) >= 6]
    return bullets or lines


def _component(key, label, points, maximum, detail):
    points = round(max(0.0, min(float(maximum), points)), 1)
    status = "good" if points >= maximum * 0.8 else (
        "ok" if points >= maximum * 0.45 else "weak")
    return {"key": key, "label": label, "points": points, "max": maximum,
            "status": status, "detail": detail}


def heuristic_score(text: str) -> dict:
    """Transparent 0-100 heuristic score with an explained breakdown."""
    text = text or ""
    bullets = extract_bullets(text)
    words = len(text.split())
    components = []

    has_email = bool(_EMAIL_RE.search(text))
    has_phone = bool(_PHONE_RE.search(text))
    has_link = bool(_LINK_RE.search(text))
    contact_points = (4 if has_email else 0) + (3 if has_phone else 0) \
        + (3 if has_link else 0)
    missing = [n for n, ok in (("email", has_email), ("phone", has_phone),
                               ("a profile link (GitHub/LinkedIn)", has_link))
               if not ok]
    components.append(_component(
        "contact", "Contact details", contact_points, 10,
        "Email, phone and a profile link are all present."
        if not missing else "Missing: " + ", ".join(missing) + "."))

    sections = {name: bool(re.search(r"(?im)^[^\n]{0,40}?\b(?:" + pat + r")\b", text))
                for name, pat in SECTION_PATTERNS.items()}
    found = [n for n, ok in sections.items() if ok]
    components.append(_component(
        "sections", "Sections", 5 * len(found), 20,
        ("Found: " + ", ".join(found) + ".") if found else "No clear section headings found."
        + ("" if len(found) == 4 else
           " Add clear headings for: " +
           ", ".join(n for n in SECTION_PATTERNS if n not in found) + ".")))

    quantified = [b for b in bullets if _NUMBER_RE.search(b)]
    q_share = len(quantified) / len(bullets) if bullets else 0
    components.append(_component(
        "quantified", "Quantified impact", 20 * min(1.0, q_share / 0.5), 20,
        f"{len(quantified)} of {len(bullets)} bullet points carry a number, "
        f"metric or scale. Strong resumes quantify at least half."))

    verb_starts = [b for b in bullets
                   if b.split() and b.split()[0].strip(",:").lower() in ACTION_VERBS]
    v_share = len(verb_starts) / len(bullets) if bullets else 0
    components.append(_component(
        "action_verbs", "Action verbs", 15 * min(1.0, v_share / 0.7), 15,
        f"{len(verb_starts)} of {len(bullets)} bullets start with a strong "
        f"action verb (built, reduced, shipped…). Aim for most of them."))

    sane = [b for b in bullets if 6 <= len(b.split()) <= 35]
    s_share = len(sane) / len(bullets) if bullets else 0
    components.append(_component(
        "bullet_length", "Bullet length", 10 * s_share, 10,
        f"{len(sane)} of {len(bullets)} bullets are a scannable length "
        f"(6–35 words). Very long bullets get skipped by recruiters."))

    if 300 <= words <= 900:
        length_points, length_detail = 10, f"{words} words — a good one-page length."
    elif 200 <= words < 300 or 900 < words <= 1200:
        length_points, length_detail = 6, f"{words} words — workable; 300–900 reads best for one page."
    elif words < 200:
        length_points, length_detail = 3, f"Only {words} words — too thin to prove your work. Add project detail and results."
    else:
        length_points, length_detail = 3, f"{words} words — likely over one page. Cut the weakest third."
    components.append(_component("length", "Length", length_points, 10, length_detail))

    skills = find_skills(text)
    components.append(_component(
        "skills", "Skills listed", 10 * min(1.0, len(skills) / 10), 10,
        f"{len(skills)} recognisable skills found"
        + (": " + ", ".join(skills[:12]) + "." if skills else ". List your tools explicitly.")))

    weak_hits = [p for p in WEAK_PHRASES if p in text.lower()]
    dates = _DATE_RE.findall(text)
    polish = 5 - min(3, len(weak_hits)) - (0 if dates else 2)
    detail_bits = []
    if weak_hits:
        detail_bits.append("Weak filler phrases: " + ", ".join(f'"{p}"' for p in weak_hits[:4]) + ".")
    detail_bits.append(
        f"{len(dates)} date ranges found, consistently formatted."
        if dates else "No clear date ranges found — add months/years to experience and education.")
    components.append(_component("polish", "Polish", polish, 5, " ".join(detail_bits)))

    total = round(sum(c["points"] for c in components))
    return {
        "score": total,
        "components": components,
        "stats": {
            "word_count": words,
            "bullet_count": len(bullets),
            "quantified_bullets": len(quantified),
            "action_verb_bullets": len(verb_starts),
            "skills_found": skills,
            "sections_found": found,
            "weak_phrases": weak_hits,
        },
    }


def score_label(score: int) -> str:
    if score >= 85:
        return "Strong — ready to send"
    if score >= 70:
        return "Good — a few fixes from strong"
    if score >= 55:
        return "Decent start — impact needs work"
    if score >= 40:
        return "Needs work — structure and proof are thin"
    return "Early draft — rebuild with the fixes below"


# ---------- JD match ----------

def jd_match(resume_text: str, jd_text: str,
             extra_keywords: list[str] | None = None) -> dict:
    """Keyword coverage of a JD by a resume. Honest, not a guarantee."""
    jd_skills = find_skills(jd_text)
    for keyword in extra_keywords or []:
        keyword = str(keyword).strip()[:60]
        if keyword and keyword.lower() not in {s.lower() for s in jd_skills}:
            if keyword.lower() in jd_text.lower():
                jd_skills.append(keyword)
    matched = [s for s in jd_skills if _skill_present(s, resume_text)]
    missing = [s for s in jd_skills if s not in matched]
    percent = round(100 * len(matched) / len(jd_skills)) if jd_skills else 0
    suggestions = []
    for skill in missing[:6]:
        suggestions.append(
            f"If you genuinely have {skill}, name it where you used it — "
            f"a project bullet or your skills line — with one concrete detail. "
            f"If you don't have it yet, leave it out and learn the basics instead.")
    return {
        "match_percent": percent,
        "jd_keywords": jd_skills,
        "matched": matched,
        "missing": missing,
        "suggestions": suggestions,
        "caveat": (
            "This is keyword coverage, not a hiring prediction. Recruiters "
            "and ATS filters look for the JD's language, but stuffing skills "
            "you can't defend in the interview backfires — add only what is true."
        ),
    }
