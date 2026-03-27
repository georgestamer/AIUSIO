"""
AlternIA — Backend API
FastAPI application entry point.
"""

import asyncio
import sys

# Fix for Windows asyncio + Playwright
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from db.database import init_db
from api import cv, offers, applications, auth, contacts


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    await init_db()
    yield


app = FastAPI(
    title="AlternIA API",
    version="0.1.0",
    description="AI-powered alternance application engine for French students.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Vite dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────
app.include_router(auth.router,         prefix="/auth",         tags=["Auth"])
app.include_router(cv.router,           prefix="/cv",           tags=["CV"])
app.include_router(offers.router,       prefix="/offers",       tags=["Offers"])
app.include_router(applications.router, prefix="/applications", tags=["Applications"])
app.include_router(contacts.router,     prefix="/contacts",     tags=["Contacts"])


@app.get("/health")
async def health():
    return {"status": "ok", "service": "AlternIA API"}
