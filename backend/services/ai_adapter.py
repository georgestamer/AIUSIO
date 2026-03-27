"""
services/ai_adapter.py
──────────────────────
Heart of AlternIA.
Uses the Kimi (Moonshot AI) API — OpenAI-compatible — to:
  1. Semantically parse a raw CV into structured JSON
  2. Rewrite CV sections to match a specific job offer (ATS optimisation)
  3. Generate a personalised cover letter
  4. Compute a before/after ATS compatibility score

All calls are async. Batch processing runs offers concurrently
(bounded by MAX_CONCURRENT_CALLS) for a significant speed improvement.

Setup:
  - pip install openai>=1.0        (replaces anthropic)
  - Set MOONSHOT_API_KEY in your .env
  - Get a key at https://platform.moonshot.cn
"""

import asyncio
import json
import os
from dotenv import load_dotenv
import re

from typing import Any

from openai import AsyncOpenAI

from core.cv_parser import CVData

load_dotenv()

# ── Client ────────────────────────────────────────────────────────────────────

_client = AsyncOpenAI(
    api_key=os.environ["GROQ_API_KEY"],
    base_url="https://api.groq.com/openai/v1",
)
MODEL = "llama-3.3-70b-versatile"
# Max simultaneous Kimi calls — stay well within rate limits
MAX_CONCURRENT_CALLS = 5


# ── Internal helper ───────────────────────────────────────────────────────────

async def _chat(prompt: str, max_tokens: int = 1500) -> str:
    """Send a single-turn request and return the text reply."""
    response = await _client.chat.completions.create(
        model=MODEL,
        max_tokens=max_tokens,
        temperature=0.4,
        messages=[
            {
                "role": "system",
                "content": "You are an expert French HR and career coach specialising in alternance applications.",
            },
            {"role": "user", "content": prompt},
        ],
    )
    return response.choices[0].message.content.strip()


def _strip_fences(raw: str) -> str:
    """Remove accidental markdown code fences around JSON."""
    return re.sub(r"^```json\s*|^```\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()


# ── 1. Semantic CV parsing ────────────────────────────────────────────────────

async def enrich_cv_with_ai(cv: CVData) -> dict[str, Any]:
    """
    Send raw CV text to Kimi and get back a fully structured JSON object.
    Complements the regex parser with semantic understanding.

    Returns dict with keys: full_name, email, phone, location, summary,
    skills, experiences, education, languages.
    """
    prompt = f"""
You are a French HR expert. Extract all information from the CV below and return ONLY valid JSON.
No markdown, no explanation — just the JSON object.

Required JSON structure:
{{
  "full_name": "string",
  "email": "string",
  "phone": "string",
  "location": "string",
  "summary": "2-sentence professional summary in French",
  "skills": ["skill1", "skill2", ...],
  "experiences": [
    {{
      "title": "string",
      "company": "string",
      "duration": "string",
      "description": "string (2-3 sentences max)"
    }}
  ],
  "education": [
    {{
      "degree": "string",
      "school": "string",
      "year": "string"
    }}
  ],
  "languages": ["Français (natif)", "Anglais (B2)", ...]
}}

CV TEXT:
{cv.raw_text}
"""
    raw = await _chat(prompt, max_tokens=1500)
    return json.loads(_strip_fences(raw))


# ── 2. CV rewriting for a specific offer ─────────────────────────────────────

async def adapt_cv_for_offer(
    cv_data: dict[str, Any],
    offer: dict[str, Any],
) -> dict[str, Any]:
    """
    Rewrite the CV to maximise ATS match for a given job offer.

    Returns:
        {
          "adapted_cv": { ...same structure as cv_data, rewritten },
          "diff": [{"section", "original", "adapted", "reason"}, ...],
          "ats_score_before": int,
          "ats_score_after": int,
          "tips": ["conseil 1", ...]
        }
    """
    prompt = f"""
You are an expert French career coach specialising in alternance applications and ATS optimisation.

Your task: adapt the student's CV to maximise its ATS compatibility score for the specific job offer below.

RULES:
- Keep all information TRUE — never invent experience or qualifications
- Rewrite bullet points to use the offer's exact keywords where genuinely applicable
- Reorder skills to put the most relevant ones first
- Strengthen quantified achievements (add numbers if mentioned in original, don't invent them)
- Keep French professional register
- Output ONLY valid JSON, no explanation

JOB OFFER:
Title: {offer.get('title')}
Company: {offer.get('company')}
Description: {offer.get('description')}
Key ATS keywords: {', '.join(offer.get('keywords', []))}

STUDENT CV:
{json.dumps(cv_data, ensure_ascii=False, indent=2)}

Return this exact JSON structure:
{{
  "adapted_cv": {{ ...full CV with rewritten fields... }},
  "diff": [
    {{
      "section": "skills | experiences | summary | education",
      "original": "original text",
      "adapted": "rewritten text",
      "reason": "short explanation in French"
    }}
  ],
  "ats_score_before": <integer 0-100>,
  "ats_score_after": <integer 0-100>,
  "tips": ["conseil concis en français", ...]
}}
"""
    raw = await _chat(prompt, max_tokens=2500)
    return json.loads(_strip_fences(raw))


# ── 3. Cover letter generation ────────────────────────────────────────────────

async def generate_cover_letter(
    cv_data: dict[str, Any],
    offer: dict[str, Any],
    tone: str = "professional",
) -> str:
    """
    Generate a personalised cover letter in French.

    Args:
        cv_data:  Structured CV (adapted version preferred)
        offer:    Job offer dict
        tone:     "professional" | "warm" | "dynamic"

    Returns:
        Cover letter as a plain string (ready to display/edit).
    """
    tone_instruction = {
        "professional": "Formel, structuré, sobre. Pas d'enthousiasme excessif.",
        "warm":         "Chaleureux et humain, tout en restant professionnel.",
        "dynamic":      "Dynamique, direct, moderne. Phrases courtes et percutantes.",
    }.get(tone, "Formel et professionnel.")

    prompt = f"""
You are a French career coach. Write a cover letter (lettre de motivation) for an alternance application.

TONE: {tone_instruction}

STUDENT PROFILE:
Name: {cv_data.get('full_name', 'Le/La candidat(e)')}
Degree: {cv_data.get('education', [{}])[0].get('degree', '') if cv_data.get('education') else ''}
School: {cv_data.get('education', [{}])[0].get('school', '') if cv_data.get('education') else ''}
Top skills: {', '.join(cv_data.get('skills', [])[:6])}
Summary: {cv_data.get('summary', '')}
Key experience: {cv_data.get('experiences', [{}])[0].get('description', '') if cv_data.get('experiences') else ''}

JOB OFFER:
Title: {offer.get('title')}
Company: {offer.get('company')}
Description: {offer.get('description', '')[:400]}

CONSTRAINTS:
- Maximum 350 words
- 3 paragraphs: hook + value proposition + call to action
- Do NOT start with "Je me permets de..."
- Use "vous" form throughout
- End with a professional sign-off
- Output the letter text ONLY — no JSON, no explanation

Write the cover letter now:
"""
    return await _chat(prompt, max_tokens=800)


# ── 4. Single offer processing ────────────────────────────────────────────────

async def _process_single_offer(
    cv_data: dict[str, Any],
    offer: dict[str, Any],
    tone: str,
    semaphore: asyncio.Semaphore,
) -> dict[str, Any]:
    """
    Adapt CV + generate cover letter for one offer, bounded by semaphore.
    Returns a full application dict, or an error dict on failure — so one
    bad offer never aborts the whole batch.
    """
    async with semaphore:
        try:
            adaptation = await adapt_cv_for_offer(cv_data, offer)
            cover_letter = await generate_cover_letter(
                adaptation["adapted_cv"], offer, tone=tone
            )
            return {
                "offer_id":         offer.get("id"),
                "offer_title":      offer.get("title"),
                "company":          offer.get("company"),
                "source_url":       offer.get("source_url", ""),
                "adapted_cv":       adaptation["adapted_cv"],
                "diff":             adaptation["diff"],
                "ats_score_before": adaptation["ats_score_before"],
                "ats_score_after":  adaptation["ats_score_after"],
                "tips":             adaptation.get("tips", []),
                "cover_letter":     cover_letter,
                "status":           "ready_for_review",
                "error":            None,
            }
        except Exception as exc:
            return {
                "offer_id":         offer.get("id"),
                "offer_title":      offer.get("title"),
                "company":          offer.get("company"),
                "source_url":       offer.get("source_url", ""),
                "adapted_cv":       cv_data,
                "diff":             [],
                "ats_score_before": 0,
                "ats_score_after":  0,
                "tips":             [],
                "cover_letter":     "",
                "status":           "error",
                "error":            str(exc),
            }


# ── 5. Concurrent batch processing ───────────────────────────────────────────

async def process_application_batch(
    cv_data: dict[str, Any],
    selected_offers: list[dict[str, Any]],
    tone: str = "professional",
) -> list[dict[str, Any]]:
    """
    Process multiple offers concurrently (up to MAX_CONCURRENT_CALLS at once).

    With 10 offers and MAX_CONCURRENT_CALLS=5, this runs in ~2 parallel waves
    instead of sequentially — cutting wall-clock time roughly in half.

    Returns a list of application dicts ordered to match selected_offers.
    """
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_CALLS)
    tasks = [
        _process_single_offer(cv_data, offer, tone, semaphore)
        for offer in selected_offers
    ]
    return list(await asyncio.gather(*tasks))
