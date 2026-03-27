"""
api/offers.py
─────────────
Routes:
  POST /offers/match  — Scrape and score offers for a given CV
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession
import json

from db.database import get_session, CV
from services.offer_matcher import get_matched_offers

router = APIRouter()


class MatchRequest(BaseModel):
    cv_id:    int
    location: str = "Paris, France"
    top_n:    int = 10
    sites:    list[str] = ["indeed", "linkedin"]


@router.post("/match")
async def match_offers(
    body: MatchRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Scrape alternance offers from job sites and score them against the CV.
    Uses python-jobspy — no API keys required.
    """
    cv = await session.get(CV, body.cv_id)
    if not cv:
        raise HTTPException(404, "CV not found.")

    cv_data = json.loads(cv.parsed_json)
    skills  = cv_data.get("skills", [])

    try:
        offers = await get_matched_offers(
            cv_skills=skills,
            cv_raw_text=cv.raw_text,
            location=body.location,
            top_n=body.top_n,
            sites=body.sites,
        )
    except RuntimeError as e:
        raise HTTPException(503, str(e))

    return {
        "offers": [
            {
                "id":            o.id,
                "title":         o.title,
                "company":       o.company,
                "location":      o.location,
                "contract_type": o.contract_type,
                "salary":        o.salary_estimate,
                "match_score":   o.match_score,
                "keywords":      o.keywords,
                "source_url":    o.source_url,
                "source":        o.source,
                "description":   o.description[:300] + "..." if len(o.description) > 300 else o.description,
            }
            for o in offers
        ],
        "total_scanned": len(offers),
    }
