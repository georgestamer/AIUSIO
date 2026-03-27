"""
services/submitter.py
──────────────────────
Submits approved applications via Playwright browser automation.
Uses saved cookies for authenticated sessions.
"""

import asyncio
import json
import os
from dataclasses import dataclass
from enum import Enum
from typing import Optional


# ── Models ────────────────────────────────────────────────────────────────────

class SubmissionStatus(str, Enum):
    PENDING   = "pending"
    SUBMITTED = "submitted"
    FAILED    = "failed"
    SKIPPED   = "skipped"


@dataclass
class SubmissionResult:
    offer_id:        str
    company:         str
    status:          SubmissionStatus
    confirmation_id: Optional[str] = None
    error_message:   Optional[str] = None
    platform:        str           = "unknown"


# ── Platform detection ────────────────────────────────────────────────────────

def _detect_platform(url: str) -> str:
    url = url.lower()
    if "indeed.com" in url or "indeed.fr" in url:
        return "indeed"
    if "linkedin.com" in url:
        return "linkedin"
    if "hellowork.com" in url:
        return "hellowork"
    if "francetravail.fr" in url or "pole-emploi.fr" in url:
        return "france_travail"
    return "generic"


def _cookies_path(platform: str) -> str:
    base = os.path.join(os.path.dirname(__file__), "..")
    return os.path.abspath(os.path.join(base, f"cookies_{platform}.json"))


# ── Public entry point ────────────────────────────────────────────────────────

async def submit_via_browser(
    offer: dict,
    adapted_cv_text: str,
    cover_letter: str,
    student_profile: dict,
) -> SubmissionResult:
    source_url = offer.get("source_url", "")
    if not source_url:
        return SubmissionResult(
            offer_id=offer.get("id", ""),
            company=offer.get("company", ""),
            status=SubmissionStatus.SKIPPED,
            error_message="Aucune URL source disponible pour cette offre.",
            platform="browser_automation",
        )

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        lambda: _submit_sync(offer, adapted_cv_text, cover_letter, student_profile)
    )
    return result


def _submit_sync(offer, adapted_cv_text, cover_letter, student_profile) -> SubmissionResult:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(
            _submit_async(offer, adapted_cv_text, cover_letter, student_profile)
        )
    finally:
        loop.close()


async def _submit_async(offer, adapted_cv_text, cover_letter, student_profile) -> SubmissionResult:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return SubmissionResult(
            offer_id=offer.get("id", ""),
            company=offer.get("company", ""),
            status=SubmissionStatus.FAILED,
            error_message="Playwright non installé. Lancez : playwright install chromium",
            platform="browser_automation",
        )

    source_url = offer.get("source_url", "")
    platform = _detect_platform(source_url)
    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

    async with async_playwright() as p:
        launch_args = {
            "headless": True,
            "args": ["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        }
        if os.path.exists(chrome_path):
            launch_args["executable_path"] = chrome_path

        browser = await p.chromium.launch(**launch_args)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            locale="fr-FR",
        )

        # Load saved cookies if available
        cookies_file = _cookies_path(platform)
        if os.path.exists(cookies_file):
            with open(cookies_file) as f:
                cookies = json.load(f)
            await context.add_cookies(cookies)
            print(f"Loaded {len(cookies)} cookies for {platform}")
        else:
            print(f"No cookies found for {platform} at {cookies_file}")

        page = await context.new_page()
        try:
            await page.goto(source_url, wait_until="domcontentloaded", timeout=25000)
            await page.wait_for_timeout(2000)

            if platform == "indeed":
                result = await _submit_indeed(page, adapted_cv_text, cover_letter, student_profile)
            elif platform == "linkedin":
                result = await _submit_linkedin(page, adapted_cv_text, cover_letter, student_profile)
            elif platform == "hellowork":
                result = await _submit_hellowork(page, adapted_cv_text, cover_letter, student_profile)
            elif platform == "france_travail":
                result = await _submit_france_travail(page, adapted_cv_text, cover_letter, student_profile)
            else:
                result = await _submit_generic(page, adapted_cv_text, cover_letter, student_profile)

            result.offer_id = offer.get("id", "")
            result.company  = offer.get("company", "")
            result.platform = platform
            return result

        except Exception as e:
            return SubmissionResult(
                offer_id=offer.get("id", ""),
                company=offer.get("company", ""),
                status=SubmissionStatus.FAILED,
                error_message=str(e),
                platform=platform,
            )
        finally:
            await browser.close()


# ── Indeed ────────────────────────────────────────────────────────────────────

async def _submit_indeed(page, cv_text, cover_letter, profile) -> SubmissionResult:
    apply_selectors = [
        "button[id*='apply']",
        "a[id*='apply']",
        "button:has-text('Postuler')",
        "a:has-text('Postuler')",
        "[data-testid='apply-button']",
        "button:has-text('Apply')",
    ]
    clicked = False
    for sel in apply_selectors:
        btn = page.locator(sel).first
        if await btn.count() > 0:
            await btn.click()
            await page.wait_for_load_state("domcontentloaded")
            await page.wait_for_timeout(1500)
            clicked = True
            break

    if not clicked:
        return SubmissionResult(
            offer_id="", company="",
            status=SubmissionStatus.FAILED,
            error_message="Bouton Postuler introuvable sur Indeed.",
        )

    email_field = page.locator("input[type='email'], input[name='email']").first
    if await email_field.count() > 0:
        await email_field.fill(profile.get("email", ""))

    phone_field = page.locator("input[type='tel'], input[name*='phone']").first
    if await phone_field.count() > 0:
        await phone_field.fill(profile.get("phone", ""))

    lm_selectors = [
        "textarea[name*='cover']",
        "textarea[name*='letter']",
        "textarea[name*='motiv']",
        "textarea[placeholder*='lettre']",
        "textarea",
    ]
    for sel in lm_selectors:
        field = page.locator(sel).first
        if await field.count() > 0:
            await field.fill(cover_letter)
            break

    submit_selectors = [
        "button[type='submit']",
        "input[type='submit']",
        "button:has-text('Envoyer')",
        "button:has-text('Soumettre')",
        "button:has-text('Submit')",
    ]
    for sel in submit_selectors:
        btn = page.locator(sel).first
        if await btn.count() > 0:
            await btn.click()
            await page.wait_for_timeout(2000)
            break

    return SubmissionResult(
        offer_id="", company="",
        status=SubmissionStatus.SUBMITTED,
        platform="indeed",
    )


# ── LinkedIn ──────────────────────────────────────────────────────────────────

async def _submit_linkedin(page, cv_text, cover_letter, profile) -> SubmissionResult:
    if await page.locator("input[id='username'], .login__form").count() > 0:
        return SubmissionResult(
            offer_id="", company="",
            status=SubmissionStatus.FAILED,
            error_message="LinkedIn nécessite une connexion. Sauvegardez d'abord votre session.",
            platform="linkedin",
        )

    easy_apply = page.locator("button.jobs-apply-button, button:has-text('Candidature simplifiée')").first
    if await easy_apply.count() == 0:
        return SubmissionResult(
            offer_id="", company="",
            status=SubmissionStatus.FAILED,
            error_message="Bouton Easy Apply introuvable.",
            platform="linkedin",
        )

    await easy_apply.click()
    await page.wait_for_timeout(2000)

    phone = page.locator("input[id*='phone'], input[name*='phone']").first
    if await phone.count() > 0:
        await phone.fill(profile.get("phone", ""))

    lm = page.locator("textarea").first
    if await lm.count() > 0:
        await lm.fill(cover_letter)

    for _ in range(5):
        next_btn   = page.locator("button:has-text('Suivant'), button:has-text('Next')").first
        submit_btn = page.locator("button:has-text('Soumettre'), button:has-text('Submit')").first

        if await submit_btn.count() > 0:
            await submit_btn.click()
            await page.wait_for_timeout(2000)
            return SubmissionResult(
                offer_id="", company="",
                status=SubmissionStatus.SUBMITTED,
                platform="linkedin",
            )
        elif await next_btn.count() > 0:
            await next_btn.click()
            await page.wait_for_timeout(1500)
        else:
            break

    return SubmissionResult(
        offer_id="", company="",
        status=SubmissionStatus.FAILED,
        error_message="Impossible de terminer le formulaire LinkedIn.",
        platform="linkedin",
    )


# ── HelloWork ─────────────────────────────────────────────────────────────────

async def _submit_hellowork(page, cv_text, cover_letter, profile) -> SubmissionResult:
    apply_btn = page.locator("[data-testid='apply-button'], button:has-text('Postuler')").first
    if await apply_btn.count() > 0:
        await apply_btn.click()
        await page.wait_for_timeout(2000)

    email = page.locator("input[type='email']").first
    if await email.count() > 0:
        await email.fill(profile.get("email", ""))

    lm = page.locator("textarea").first
    if await lm.count() > 0:
        await lm.fill(cover_letter)

    submit = page.locator("button[type='submit']").first
    if await submit.count() > 0:
        await submit.click()
        await page.wait_for_timeout(2000)
        return SubmissionResult(
            offer_id="", company="",
            status=SubmissionStatus.SUBMITTED,
            platform="hellowork",
        )

    return SubmissionResult(
        offer_id="", company="",
        status=SubmissionStatus.FAILED,
        error_message="Formulaire HelloWork introuvable.",
        platform="hellowork",
    )


# ── France Travail ────────────────────────────────────────────────────────────

async def _submit_france_travail(page, cv_text, cover_letter, profile) -> SubmissionResult:
    postuler = page.locator("button:has-text('Postuler'), a:has-text('Postuler')").first
    if await postuler.count() > 0:
        await postuler.click()
        await page.wait_for_timeout(2000)

    email = page.locator("input[type='email']").first
    if await email.count() > 0:
        await email.fill(profile.get("email", ""))

    lm = page.locator("textarea").first
    if await lm.count() > 0:
        await lm.fill(cover_letter)

    submit = page.locator("button[type='submit']").first
    if await submit.count() > 0:
        await submit.click()
        await page.wait_for_timeout(2000)
        return SubmissionResult(
            offer_id="", company="",
            status=SubmissionStatus.SUBMITTED,
            platform="france_travail_browser",
        )

    return SubmissionResult(
        offer_id="", company="",
        status=SubmissionStatus.FAILED,
        error_message="Formulaire France Travail introuvable.",
        platform="france_travail_browser",
    )


# ── Generic fallback ──────────────────────────────────────────────────────────

async def _submit_generic(page, cv_text, cover_letter, profile) -> SubmissionResult:
    email = page.locator("input[type='email']").first
    if await email.count() > 0:
        await email.fill(profile.get("email", ""))

    for sel in ["textarea[name*='motiv']", "textarea[name*='lettre']", "textarea"]:
        field = page.locator(sel).first
        if await field.count() > 0:
            await field.fill(cover_letter)
            break

    submit = page.locator("button[type='submit'], input[type='submit']").first
    if await submit.count() > 0:
        await submit.click()
        await page.wait_for_timeout(2000)
        return SubmissionResult(
            offer_id="", company="",
            status=SubmissionStatus.SUBMITTED,
            platform="generic_browser",
        )

    return SubmissionResult(
        offer_id="", company="",
        status=SubmissionStatus.FAILED,
        error_message="Aucun formulaire détecté sur cette page.",
        platform="generic_browser",
    )


# ── Batch submission ──────────────────────────────────────────────────────────

async def submit_approved_applications(
    applications: list[dict],
    student_profile: dict,
) -> list[SubmissionResult]:
    results = []
    for app in applications:
        if not app.get("approved", False):
            results.append(SubmissionResult(
                offer_id=app.get("offer_id", ""),
                company=app.get("company", ""),
                status=SubmissionStatus.SKIPPED,
            ))
            continue

        result = await submit_via_browser(
            offer={
                "id":         app.get("offer_id"),
                "title":      app.get("offer_title"),
                "company":    app.get("company"),
                "source_url": app.get("source_url", ""),
            },
            adapted_cv_text=_cv_to_plain_text(app.get("adapted_cv", {})),
            cover_letter=app.get("cover_letter", ""),
            student_profile=student_profile,
        )
        results.append(result)
        await asyncio.sleep(3)

    return results


def _cv_to_plain_text(cv_dict: dict) -> str:
    parts = [
        cv_dict.get("full_name", ""),
        cv_dict.get("summary", ""),
        "Compétences : " + ", ".join(cv_dict.get("skills", [])),
    ]
    for exp in cv_dict.get("experiences", []):
        parts.append(f"{exp.get('title')} — {exp.get('company')} : {exp.get('description')}")
    for edu in cv_dict.get("education", []):
        parts.append(f"{edu.get('degree')} — {edu.get('school')} ({edu.get('year')})")
    return "\n\n".join(filter(None, parts))