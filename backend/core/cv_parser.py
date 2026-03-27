"""
core/cv_parser.py
─────────────────
Extracts structured data from a student's CV (PDF or DOCX).
Returns a CVData object with skills, experience, education, etc.
"""

import re
import io
from dataclasses import dataclass, field
from typing import Optional

import pdfplumber          # pip install pdfplumber
import docx                # pip install python-docx


# ── Data model ───────────────────────────────────────────────────────────────

@dataclass
class Experience:
    title: str
    company: str
    duration: str
    description: str


@dataclass
class Education:
    degree: str
    school: str
    year: str


@dataclass
class CVData:
    raw_text: str
    full_name: str              = ""
    email: str                  = ""
    phone: str                  = ""
    location: str               = ""
    skills: list[str]           = field(default_factory=list)
    experiences: list[Experience] = field(default_factory=list)
    education: list[Education]  = field(default_factory=list)
    languages: list[str]        = field(default_factory=list)
    summary: str                = ""


# ── Extraction entry point ────────────────────────────────────────────────────

def parse_cv(file_bytes: bytes, filename: str) -> CVData:
    """
    Parse a CV file (PDF or DOCX) and return structured CVData.
    
    Args:
        file_bytes: Raw file bytes from upload
        filename:   Original filename (used to detect format)
    
    Returns:
        CVData with all extracted fields populated.
    """
    ext = filename.rsplit(".", 1)[-1].lower()

    if ext == "pdf":
        raw_text = _extract_text_pdf(file_bytes)
    elif ext in ("docx", "doc"):
        raw_text = _extract_text_docx(file_bytes)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Use PDF or DOCX.")

    return _parse_text(raw_text)


# ── Text extraction ───────────────────────────────────────────────────────────

def _extract_text_pdf(file_bytes: bytes) -> str:
    """Extract full text from PDF using pdfplumber."""
    text_parts = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text(x_tolerance=2, y_tolerance=2)
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def _extract_text_docx(file_bytes: bytes) -> str:
    """Extract full text from DOCX using python-docx."""
    doc = docx.Document(io.BytesIO(file_bytes))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


# ── Parsing logic ─────────────────────────────────────────────────────────────

def _parse_text(text: str) -> CVData:
    """
    Regex + heuristic parsing to extract structured fields from raw CV text.
    This is intentionally simple for v1 — in production you'd call Claude
    for semantic extraction (see services/ai_adapter.py).
    """
    cv = CVData(raw_text=text)

    cv.email    = _find_email(text)
    cv.phone    = _find_phone(text)
    cv.location = _find_location(text)
    cv.skills   = _find_skills(text)

    # Name heuristic: first non-empty line that looks like a name
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if lines:
        first = lines[0]
        if len(first.split()) <= 4 and first[0].isupper():
            cv.full_name = first

    return cv


def _find_email(text: str) -> str:
    match = re.search(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}", text)
    return match.group(0) if match else ""


def _find_phone(text: str) -> str:
    # Matches French mobile/landline patterns: 06 xx xx xx xx, +33 6 xx...
    match = re.search(
        r"(?:\+33\s?|0)(?:[67]\s?\d{2}\s?\d{2}\s?\d{2}\s?\d{2}|\d[\s.-]\d{2}[\s.-]\d{2}[\s.-]\d{2}[\s.-]\d{2})",
        text
    )
    return match.group(0).strip() if match else ""


def _find_location(text: str) -> str:
    # Looks for common French city names or département patterns
    cities = [
        "Paris", "Lyon", "Marseille", "Bordeaux", "Lille", "Nantes",
        "Toulouse", "Strasbourg", "Rennes", "Montpellier", "Nice",
        "Grenoble", "Angers", "Caen", "Dijon", "Reims",
    ]
    for city in cities:
        if re.search(rf"\b{city}\b", text, re.IGNORECASE):
            return city
    return ""


# Skills keyword bank — extend as needed
_SKILL_KEYWORDS = [
    # Marketing digital
    "SEO", "SEA", "SEM", "Google Ads", "Google Analytics", "Google Analytics 4",
    "Meta Ads", "Facebook Ads", "HubSpot", "Salesforce", "CRM",
    "email marketing", "inbound marketing", "marketing automation",
    "community management", "social media", "content marketing",
    "rédaction web", "copywriting",
    # Data / BI
    "Python", "SQL", "Excel", "Power BI", "Tableau", "Looker Studio",
    "A/B testing", "data analysis", "KPI", "dashboard",
    # Design
    "Canva", "Figma", "Adobe", "Photoshop", "Illustrator", "InDesign",
    # Web
    "WordPress", "Webflow", "HTML", "CSS", "JavaScript",
    # Soft
    "gestion de projet", "Agile", "Scrum", "Trello", "Notion", "Asana",
]


def _find_skills(text: str) -> list[str]:
    """Scan raw text for known skill keywords (case-insensitive)."""
    found = []
    text_lower = text.lower()
    for skill in _SKILL_KEYWORDS:
        if skill.lower() in text_lower and skill not in found:
            found.append(skill)
    return found
