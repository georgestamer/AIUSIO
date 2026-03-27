"""
api/cv.py
──────────
Routes:
  POST /cv/upload   — Upload CV, parse it, store in DB
  GET  /cv/{cv_id}  — Retrieve parsed CV for a user
"""

import json
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlmodel.ext.asyncio.session import AsyncSession

from db.database import get_session, CV
from core.cv_parser import parse_cv
from services.ai_adapter import enrich_cv_with_ai

router = APIRouter()

MAX_FILE_SIZE_MB = 5


@router.post("/upload")
async def upload_cv(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    # user: User = Depends(get_current_user),   # Uncomment when auth is wired
):
    """
    Upload a CV (PDF or DOCX).
    1. Extract raw text
    2. Regex-parse into CVData
    3. Enrich with Claude (semantic extraction)
    4. Store in DB and return structured data
    """
    # Validate file size
    content = await file.read()
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(413, f"File too large. Max {MAX_FILE_SIZE_MB}MB.")

    # Validate file type
    filename = file.filename or "upload"
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in ("pdf", "docx", "doc"):
        raise HTTPException(400, "Only PDF and DOCX files are accepted.")

    # Parse CV
    cv_data = parse_cv(content, filename)

    # Enrich with Claude
    try:
        enriched = await enrich_cv_with_ai(cv_data)
    except Exception as e:
        # Graceful fallback: use regex-only data
        enriched = {
            "full_name": cv_data.full_name,
            "email":     cv_data.email,
            "phone":     cv_data.phone,
            "location":  cv_data.location,
            "skills":    cv_data.skills,
            "experiences": [],
            "education": [],
            "languages": [],
            "summary":   "",
            "parse_error": str(e),
        }

    # Persist to DB
    db_cv = CV(
        user_id=1,                          # TODO: replace with current user id
        filename=filename,
        raw_text=cv_data.raw_text,
        parsed_json=json.dumps(enriched, ensure_ascii=False),
    )
    session.add(db_cv)
    await session.commit()
    await session.refresh(db_cv)

    return {
        "cv_id":   db_cv.id,
        "parsed":  enriched,
        "message": "CV analysé avec succès.",
    }


@router.get("/{cv_id}")
async def get_cv(
    cv_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Return the parsed CV data for a given cv_id."""
    cv = await session.get(CV, cv_id)
    if not cv:
        raise HTTPException(404, "CV not found.")
    return {
        "cv_id":    cv.id,
        "filename": cv.filename,
        "parsed":   json.loads(cv.parsed_json),
    }
