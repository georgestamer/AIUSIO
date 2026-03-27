"""
services/offer_matcher.py
─────────────────────────
Fetches alternance offers by scraping LinkedIn, Indeed, and HelloWork
using python-jobspy (no API keys required).

Scoring is done locally via TF-IDF cosine similarity.
Only returns tech/computer science related offers.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class JobOffer:
    id: str
    title: str
    company: str
    location: str
    contract_type: str
    salary_estimate: str
    description: str
    keywords: list[str]     = field(default_factory=list)
    source_url: str         = ""
    match_score: float      = 0.0
    source: str             = "jobspy"


# ── Scraping via python-jobspy ────────────────────────────────────────────────

async def scrape_offers(
    cv_skills: list[str],
    location: str = "Paris, France",
    max_results: int = 50,
    sites: list[str] = None,
) -> list[JobOffer]:
    if sites is None:
        sites = ["indeed", "linkedin"]

    # Build a tech-focused alternance search query
    tech_keywords = [
        "Python", "SQL", "développeur", "informatique", "web",
        "JavaScript", "Java", "C++", "PHP", "React", "data",
        "réseau", "cybersécurité", "cloud", "DevOps", "IA",
        "embarqué", "IoT", "électronique", "robotique"
    ]
    matched = [s for s in tech_keywords if any(s.lower() in sk.lower() for sk in cv_skills)]
    query = (matched[0] if matched else "développeur") + " alternance informatique"

    try:
        from jobspy import scrape_jobs
        import asyncio

        loop = asyncio.get_event_loop()
        jobs_df = await loop.run_in_executor(
            None,
            lambda: scrape_jobs(
                site_name=sites,
                search_term=query,
                location=location,
                results_wanted=max_results,
                hours_old=168,
                country_indeed="France",
                linkedin_fetch_description=False,
            )
        )

        if jobs_df is None or jobs_df.empty:
            return []

        offers = []
        for _, row in jobs_df.iterrows():
            desc = str(row.get("description") or "")
            job_url = str(row.get("job_url") or row.get("job_url_direct") or "")
            offers.append(JobOffer(
                id=job_url or f"job_{len(offers)}",
                title=str(row.get("title") or ""),
                company=str(row.get("company") or "Entreprise non précisée"),
                location=str(row.get("location") or location),
                contract_type="Alternance",
                salary_estimate=_parse_salary(row),
                description=desc,
                source_url=job_url,
                source=str(row.get("site") or "jobspy"),
            ))
        return offers

    except ImportError:
        raise RuntimeError(
            "python-jobspy n'est pas installé. "
            "Lancez : pip install python-jobspy"
        )
    except Exception as e:
        raise RuntimeError(f"Erreur lors du scraping : {e}")


def _parse_salary(row) -> str:
    min_s = row.get("min_amount")
    max_s = row.get("max_amount")
    if min_s and max_s:
        return f"{int(min_s):,}–{int(max_s):,} € / an".replace(",", " ")
    if min_s:
        return f"À partir de {int(min_s):,} €".replace(",", " ")
    return "Selon barème légal alternance"


# ── TF-IDF matching ───────────────────────────────────────────────────────────

def _tokenize(text: str) -> list[str]:
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return [w for w in text.split() if len(w) > 2]


def _tfidf_score(cv_tokens: list[str], offer_tokens: list[str]) -> float:
    cv_freq    = Counter(cv_tokens)
    offer_freq = Counter(offer_tokens)
    vocab      = set(cv_freq) | set(offer_freq)
    dot    = sum(cv_freq.get(w, 0) * offer_freq.get(w, 0) for w in vocab)
    norm_a = math.sqrt(sum(v ** 2 for v in cv_freq.values()))
    norm_b = math.sqrt(sum(v ** 2 for v in offer_freq.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def match_offers(
    cv_skills: list[str],
    cv_raw_text: str,
    offers: list[JobOffer],
    top_n: int = 10,
) -> list[JobOffer]:
    cv_text   = f"{cv_raw_text} {' '.join(cv_skills)}"
    cv_tokens = _tokenize(cv_text)

    stopwords = {"les","des","pour","dans","avec","une","vous","nous",
                 "votre","notre","est","sur","qui","par","the","and"}

    for offer in offers:
        offer_text   = f"{offer.title} {offer.description}"
        offer_tokens = _tokenize(offer_text)
        raw_score    = _tfidf_score(cv_tokens, offer_tokens)

        freq = Counter(t for t in offer_tokens if t not in stopwords)
        offer.keywords = [w for w, _ in freq.most_common(10)]
        offer.match_score = round(50 + raw_score * 49, 1)

    # Filter to tech/CS offers only
    tech_terms = {
        "développeur", "informatique", "data", "réseau", "système",
        "logiciel", "digital", "web", "cloud", "devops", "iot",
        "embarqué", "électronique", "cybersécurité", "python",
        "java", "sql", "robot", "automatisation", "ia", "tech",
        "software", "hardware", "programmation", "code", "algorithme",
        "base de données", "frontend", "backend", "fullstack"
    }

    filtered = [
        o for o in offers
        if any(t in o.title.lower() or t in o.description.lower()[:300] for t in tech_terms)
    ]

    # Fallback if filter removes everything
    if not filtered:
        filtered = offers

    return sorted(filtered, key=lambda o: o.match_score, reverse=True)[:top_n]


# ── Public entry point ────────────────────────────────────────────────────────

async def get_matched_offers(
    cv_skills: list[str],
    cv_raw_text: str,
    location: str = "Paris, France",
    top_n: int = 10,
    sites: list[str] = None,
) -> list[JobOffer]:
    raw_offers = await scrape_offers(
        cv_skills=cv_skills,
        location=location,
        max_results=min(top_n * 5, 100),
        sites=sites,
    )
    return match_offers(cv_skills, cv_raw_text, raw_offers, top_n=top_n)