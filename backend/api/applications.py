"""
api/applications.py
────────────────────
The core application flow routes:

  POST /applications/adapt      — AI adapts CV for selected offers
  POST /applications/approve    — Student approves/rejects each application
  POST /applications/submit     — Submit all approved applications
  GET  /applications/           — List all applications for current user
"""

import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import select

from db.database import get_session, CV, Application
from services.ai_adapter import process_application_batch
from services.submitter import submit_approved_applications

router = APIRouter()


# ── Request / Response models ─────────────────────────────────────────────────

class AdaptRequest(BaseModel):
    cv_id:            int
    selected_offers:  list[dict]   # List of JobOffer dicts from /offers
    tone:             str = "professional"


class ApprovalItem(BaseModel):
    application_id: int
    approved:       bool
    edited_cover_letter: str | None = None   # Student may have edited the LM


class ApproveRequest(BaseModel):
    approvals: list[ApprovalItem]


class SubmitRequest(BaseModel):
    application_ids: list[int]    # Only approved ones
    student_profile: dict         # {email, phone, full_name}


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/adapt")
async def adapt_applications(
    body: AdaptRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Step 3 of the flow.
    Take the student's CV and selected offers, run AI adaptation batch,
    persist Application rows with status "ready_for_review".
    """
    # Load CV from DB
    cv = await session.get(CV, body.cv_id)
    if not cv:
        raise HTTPException(404, "CV not found.")

    cv_data = json.loads(cv.parsed_json)

    # Run AI batch concurrently — offers are processed in parallel
    results = await process_application_batch(
        cv_data=cv_data,
        selected_offers=body.selected_offers,
        tone=body.tone,
    )

    # Persist each result as an Application row
    saved = []
    for r in results:
        app = Application(
            user_id=1,             # TODO: replace with current user id
            cv_id=body.cv_id,
            offer_id=r["offer_id"] or "",
            offer_title=r["offer_title"],
            company=r["company"],
            source_url=r["source_url"],
            ats_score_before=r["ats_score_before"],
            ats_score_after=r["ats_score_after"],
            adapted_cv_json=json.dumps(r["adapted_cv"], ensure_ascii=False),
            cover_letter=r["cover_letter"],
            approved=False,
            submitted=False,
            submission_status="pending",
        )
        session.add(app)
        await session.flush()   # Get the id before commit
        await session.refresh(app)

        saved.append({
            "application_id":   app.id,
            "offer_id":         r["offer_id"],
            "offer_title":      r["offer_title"],
            "company":          r["company"],
            "ats_score_before": r["ats_score_before"],
            "ats_score_after":  r["ats_score_after"],
            "diff":             r["diff"],
            "tips":             r["tips"],
            "cover_letter":     r["cover_letter"],
            "status":           "ready_for_review",
	    "error":            r.get("error"),

        })

    await session.commit()
    return {"applications": saved}


@router.post("/approve")
async def approve_applications(
    body: ApproveRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Step 4 of the flow (Review Mode).
    Student approves or rejects each application.
    Optionally saves an edited cover letter.
    """
    updated = []
    for item in body.approvals:
        app = await session.get(Application, item.application_id)
        if not app:
            continue

        app.approved = item.approved
        if item.edited_cover_letter is not None:
            app.cover_letter = item.edited_cover_letter

        session.add(app)
        updated.append({
            "application_id": app.id,
            "approved":       app.approved,
            "company":        app.company,
        })

    await session.commit()
    approved_count = sum(1 for u in updated if u["approved"])
    return {
        "updated":        updated,
        "approved_count": approved_count,
        "message":        f"{approved_count} candidature(s) approuvée(s).",
    }


@router.post("/submit")
async def submit_applications(
    body: SubmitRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Step 5 of the flow.
    Submit all approved applications via browser automation.
    Only processes applications where approved=True.
    """
    # Load application records
    stmt = select(Application).where(
        Application.id.in_(body.application_ids),
        Application.approved == True,
    )
    result = await session.execute(stmt)
    apps = result.scalars().all()

    if not apps:
        raise HTTPException(400, "No approved applications found to submit.")

    # Build submission payload
    app_dicts = []
    for app in apps:
        app_dicts.append({
            "offer_id":    app.offer_id,
            "offer_title": app.offer_title,
            "company":     app.company,
            "source_url":  app.source_url,
            "adapted_cv":  json.loads(app.adapted_cv_json),
            "cover_letter": app.cover_letter,
            "approved":    True,
        })

    # Submit (async, with delays between submissions)
    submission_results = await submit_approved_applications(
        applications=app_dicts,
        student_profile=body.student_profile,
    )

    # Update DB with submission status
    for sr, app in zip(submission_results, apps):
        app.submitted         = sr.status.value == "submitted"
        app.submission_status = sr.status.value
        app.submitted_at      = datetime.utcnow() if app.submitted else None
        session.add(app)

    await session.commit()

    submitted_count = sum(1 for sr in submission_results if sr.status.value == "submitted")
    return {
        "submitted_count": submitted_count,
        "results": [
            {
                "offer_id":   sr.offer_id,
                "company":    sr.company,
                "status":     sr.status.value,
                "platform":   sr.platform,
                "error":      sr.error_message,
            }
            for sr in submission_results
        ],
        "message": f"{submitted_count} candidature(s) envoyée(s) avec succès.",
    }


@router.get("/")
async def list_applications(
    session: AsyncSession = Depends(get_session),
):
    """Return all applications for the current user (dashboard view)."""
    stmt = select(Application).where(Application.user_id == 1)  # TODO: current user
    result = await session.execute(stmt)
    apps = result.scalars().all()

    return {
        "applications": [
            {
                "id":               a.id,
                "offer_title":      a.offer_title,
                "company":          a.company,
                "ats_score_before": a.ats_score_before,
                "ats_score_after":  a.ats_score_after,
                "approved":         a.approved,
                "submitted":        a.submitted,
                "submission_status": a.submission_status,
                "created_at":       a.created_at.isoformat(),
            }
            for a in apps
        ]
    }
@router.post("/save-session")
async def save_session(body: dict):
    """
    Open a visible browser for the student to log in manually.
    Saves cookies to a file for future Playwright sessions.
    """
    platform = body.get("platform", "indeed")
    
    urls = {
        "indeed": "https://secure.indeed.com/auth",
        "linkedin": "https://www.linkedin.com/login",
    }
    url = urls.get(platform, urls["indeed"])

    import asyncio
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, lambda: _capture_session_sync(url, platform))
    return result


def _capture_session_sync(url: str, platform: str) -> dict:
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_capture_session_async(url, platform))
    finally:
        loop.close()


async def _capture_session_async(url: str, platform: str) -> dict:
    from playwright.async_api import async_playwright
    import json, os

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto(url)

        print(f"\n>>> Connectez-vous à {platform} dans le navigateur qui vient de s'ouvrir.")
        print(">>> Appuyez sur Entrée ici une fois connecté...")
        input()

        cookies = await context.cookies()
        cookies_path = os.path.join(os.path.dirname(__file__), f"../cookies_{platform}.json")
        with open(cookies_path, "w") as f:
            json.dump(cookies, f)

        await browser.close()
        return {"status": "ok", "message": f"Session {platform} sauvegardée.", "cookies_count": len(cookies)}
