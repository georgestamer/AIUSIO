"""
api/contacts.py
───────────────
Find the hiring manager or tech lead for a job offer.

Strategy:
  1. Google search  → find their LinkedIn profile URL
  2. Scrape the LinkedIn public profile page → extract name, title, email

GET /contacts/find?company=Thales&job_title=Developpeur+Web
"""

import re
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


# ── Response model ────────────────────────────────────────────────────────────

class ContactResult(BaseModel):
    name:         str | None = None
    job_title:    str | None = None
    linkedin_url: str | None = None
    email:        str | None = None
    source:       str | None = None   # how we found them
    found:        bool = False


# ── Helpers ───────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}


async def _google_search_linkedin(company: str, job_title: str) -> str | None:
    """
    Search Google for:
      site:linkedin.com/in "<company>" ("hiring manager" OR "tech lead" OR "responsable recrutement")
    Returns the first LinkedIn profile URL found, or None.
    """
    # Try several query variants to maximise the chance of finding someone
    queries = [
        f'site:linkedin.com/in "{company}" "recrutement" OR "talent acquisition" OR "RH"',
        f'site:linkedin.com/in "{company}" "{job_title}" responsable OR lead OR manager',
        f'site:linkedin.com/in "{company}" hiring manager OR tech lead',
    ]

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15) as client:
        for query in queries:
            try:
                resp = await client.get(
                    "https://www.google.com/search",
                    params={"q": query, "num": 5, "hl": "fr"},
                )
                # Extract linkedin.com/in/ URLs from the HTML
                urls = re.findall(
                    r'https://(?:www\.)?linkedin\.com/in/[a-zA-Z0-9\-_%]+',
                    resp.text,
                )
                # Deduplicate and return the first real profile URL
                seen = set()
                for url in urls:
                    clean = url.split("?")[0].rstrip("/")
                    if clean not in seen:
                        seen.add(clean)
                        return clean
            except Exception:
                continue

    return None


async def _scrape_linkedin_profile(profile_url: str) -> dict:
    """
    Scrape a LinkedIn public profile page.
    Returns dict with name, job_title, email (if visible).

    Note: LinkedIn aggressively blocks scrapers. We get what we can
    from the public page without logging in.
    """
    result = {"name": None, "job_title": None, "email": None}

    try:
        async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15) as client:
            resp = await client.get(profile_url)
            html = resp.text

            # Name — usually in <title> as "Firstname Lastname | LinkedIn"
            title_match = re.search(r"<title>([^|<]+)\|", html)
            if title_match:
                result["name"] = title_match.group(1).strip()

            # Job title — look for top-card subtitle
            subtitle_match = re.search(
                r'class="[^"]*top-card-layout__headline[^"]*"[^>]*>([^<]+)<', html
            )
            if subtitle_match:
                result["job_title"] = subtitle_match.group(1).strip()

            # Email — only visible if public (rare but worth trying)
            email_match = re.search(
                r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', html
            )
            if email_match:
                email = email_match.group(0)
                # Filter out LinkedIn's own emails
                if "linkedin" not in email and "example" not in email:
                    result["email"] = email

    except Exception:
        pass

    return result


# ── Route ─────────────────────────────────────────────────────────────────────

@router.get("/find", response_model=ContactResult)
async def find_contact(company: str, job_title: str = ""):
    """
    Find the hiring manager / tech lead for a company and job title.

    Query params:
      company   — company name (e.g. "Thales")
      job_title — job title from the offer (e.g. "Développeur Web")
    """
    if not company:
        raise HTTPException(status_code=400, detail="company is required")

    # Step 1 — Google for their LinkedIn
    linkedin_url = await _google_search_linkedin(company, job_title)

    if not linkedin_url:
        return ContactResult(
            found=False,
            source="Google search returned no LinkedIn profiles for this company.",
        )

    # Step 2 — Scrape the LinkedIn profile
    profile = await _scrape_linkedin_profile(linkedin_url)

    return ContactResult(
        name=profile.get("name"),
        job_title=profile.get("job_title"),
        linkedin_url=linkedin_url,
        email=profile.get("email"),
        source="Google → LinkedIn",
        found=True,
    )
