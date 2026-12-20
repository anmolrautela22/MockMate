"""Add-your-project: resolve a GitHub repo link, or a manual description.

Only public github.com repositories are fetched, with no auth token, via
GitHub's REST API. The URL is validated strictly (github.com host only,
owner/repo path only) so this endpoint can never be pointed at arbitrary
internal or external URLs. Private or missing repos get a plain-language
error suggesting the manual description instead.
"""

import re
from urllib.parse import urlparse

import httpx

GITHUB_API = "https://api.github.com"
README_CHAR_CAP = 6000  # enough context for the LLM, small enough for free tiers

_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

MOCK_PROJECT = {
    "name": "Sample Project (mock)",
    "full_name": "sample/sample-project",
    "url": "https://github.com/sample/sample-project",
    "description": "Mock sample project used in mock mode — no real repo was fetched.",
    "language": "Python",
    "topics": ["mock", "sample"],
    "tech_stack": "Python, FastAPI",
    "readme_excerpt": (
        "Sample Project is a demo app used to test MockMate without an API key. "
        "It has a FastAPI backend, a simple web frontend, and automated tests."
    ),
    "source": "github",
    "mock": True,
}


class ProjectError(Exception):
    """Plain-language problem the user can act on (shown in the UI)."""


def parse_github_url(url: str) -> tuple[str, str]:
    """Return (owner, repo) from a github.com URL, or raise ProjectError."""
    text = (url or "").strip()
    if not text:
        raise ProjectError("Paste a GitHub repo link first, like https://github.com/you/your-project")
    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ("github.com", "www.github.com"):
        raise ProjectError(
            "That doesn't look like a GitHub link. Paste a github.com repo link, "
            "or describe your project manually below."
        )
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        raise ProjectError(
            "That link is missing the repository name. It should look like "
            "https://github.com/you/your-project"
        )
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not _OWNER_RE.match(owner) or not _REPO_RE.match(repo) or repo in (".", ".."):
        raise ProjectError("That GitHub link looks invalid. Check it and try again.")
    return owner, repo


def clean_readme(text: str, cap: int = README_CHAR_CAP) -> str:
    """Strip badge/image noise from a README and cap its size for the LLM."""
    if not text:
        return ""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("![") or "<img" in stripped.lower():
            continue  # badges and screenshots tell the interviewer nothing
        line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)  # inline images
        line = re.sub(r"<[^>]+>", "", line)  # html tags
        lines.append(line.rstrip())
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(cleaned) > cap:
        cleaned = cleaned[:cap].rsplit(" ", 1)[0] + "…"
    return cleaned


async def fetch_github_project(url: str, client: httpx.AsyncClient | None = None) -> dict:
    """Fetch public repo metadata + README. Raises ProjectError with a
    plain-language message on 404 / rate limit / network problems."""
    owner, repo = parse_github_url(url)
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "MockMate",
    }
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=20)
    try:
        try:
            resp = await client.get(f"{GITHUB_API}/repos/{owner}/{repo}", headers=headers)
        except (httpx.HTTPError, httpx.InvalidURL):
            raise ProjectError(
                "Could not reach GitHub just now. Check your connection, or "
                "describe your project manually below."
            )
        if resp.status_code == 404:
            raise ProjectError(
                f"We couldn't find {owner}/{repo} on GitHub. It may be private "
                "or the link may have a typo — check the link, or describe "
                "your project manually below."
            )
        if resp.status_code in (403, 429):
            raise ProjectError(
                "GitHub is rate-limiting us right now (free, no-login limit). "
                "Wait a few minutes, or describe your project manually below."
            )
        if resp.status_code != 200:
            raise ProjectError(
                "GitHub returned an unexpected error. Try again, or describe "
                "your project manually below."
            )
        data = resp.json()

        readme = ""
        try:
            readme_resp = await client.get(
                f"{GITHUB_API}/repos/{owner}/{repo}/readme",
                headers={**headers, "Accept": "application/vnd.github.raw+json"},
            )
            if readme_resp.status_code == 200:
                readme = clean_readme(readme_resp.text)
        except (httpx.HTTPError, httpx.InvalidURL):
            readme = ""  # metadata alone is still enough to interview on
    finally:
        if own_client:
            await client.aclose()

    return {
        "name": data.get("name") or repo,
        "full_name": data.get("full_name") or f"{owner}/{repo}",
        "url": data.get("html_url") or f"https://github.com/{owner}/{repo}",
        "description": (data.get("description") or "").strip(),
        "language": data.get("language") or "",
        "topics": data.get("topics") or [],
        "tech_stack": data.get("language") or "",
        "readme_excerpt": readme,
        "source": "github",
        "mock": False,
    }


def manual_project(name: str, description: str, tech_stack: str = "") -> dict:
    """Build a project context from the user's own description."""
    name = (name or "").strip()
    description = (description or "").strip()
    if not name:
        raise ProjectError("Give your project a name first.")
    if len(description) < 20:
        raise ProjectError(
            "Add a sentence or two about what your project does, so the "
            "questions can be about your actual work."
        )
    return {
        "name": name[:100],
        "full_name": "",
        "url": "",
        "description": description[:1000],
        "language": "",
        "topics": [],
        "tech_stack": (tech_stack or "").strip()[:300],
        "readme_excerpt": description[:README_CHAR_CAP],
        "source": "manual",
        "mock": False,
    }


def sanitize_project(project: dict | None) -> dict | None:
    """Cap and clean a project dict sent by the frontend before storing it."""
    if not project or not isinstance(project, dict):
        return None
    name = str(project.get("name") or "").strip()
    if not name:
        return None
    url = str(project.get("url") or "").strip()
    if url:
        try:
            owner, repo = parse_github_url(url)
            url = f"https://github.com/{owner}/{repo}"
        except ProjectError:
            url = ""
    topics = project.get("topics")
    return {
        "name": name[:100],
        "full_name": str(project.get("full_name") or "")[:150],
        "url": url,
        "description": str(project.get("description") or "")[:1000],
        "language": str(project.get("language") or "")[:60],
        "topics": [str(t)[:40] for t in topics[:10]] if isinstance(topics, list) else [],
        "tech_stack": str(project.get("tech_stack") or "")[:300],
        "readme_excerpt": clean_readme(str(project.get("readme_excerpt") or "")),
        "source": project.get("source") if project.get("source") in ("github", "manual", "resume", "jd") else "manual",
        "projects": [str(x)[:120] for x in project.get("projects", [])[:8]] if isinstance(project.get("projects"), list) else [],
        "skills": [str(x)[:60] for x in project.get("skills", [])[:14]] if isinstance(project.get("skills"), list) else [],
        "mock": bool(project.get("mock")),
    }


def project_summary(project: dict | None) -> dict | None:
    """What the frontend/report shows — no README bulk."""
    if not project:
        return None
    return {
        key: project.get(key)
        for key in ("name", "full_name", "url", "description", "language",
                    "topics", "tech_stack", "source", "mock", "projects", "skills")
    }
