"""
db/database.py
──────────────
SQLite database using SQLModel (SQLAlchemy + Pydantic).
Tables: users, cvs, applications

For production, swap DATABASE_URL to PostgreSQL.
"""

import os
from datetime import datetime
from typing import Optional

from sqlmodel import SQLModel, Field
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./alternia.db")

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# ── Tables ────────────────────────────────────────────────────────────────────

class User(SQLModel, table=True):
    id:            Optional[int] = Field(default=None, primary_key=True)
    email:         str           = Field(unique=True, index=True)
    hashed_password: str
    full_name:     str           = ""
    created_at:    datetime      = Field(default_factory=datetime.utcnow)


class CV(SQLModel, table=True):
    id:          Optional[int] = Field(default=None, primary_key=True)
    user_id:     int           = Field(foreign_key="user.id")
    filename:    str
    raw_text:    str
    parsed_json: str           = "{}"   # JSON string of CVData
    created_at:  datetime      = Field(default_factory=datetime.utcnow)


class Application(SQLModel, table=True):
    id:               Optional[int] = Field(default=None, primary_key=True)
    user_id:          int           = Field(foreign_key="user.id")
    cv_id:            int           = Field(foreign_key="cv.id")
    offer_id:         str
    offer_title:      str
    company:          str
    source_url:       str           = ""  # Original job posting URL (used by submitter)
    ats_score_before: int           = 0
    ats_score_after:  int           = 0
    adapted_cv_json:  str           = "{}"
    cover_letter:     str           = ""
    approved:         bool          = False
    submitted:        bool          = False
    submission_status: str          = "pending"   # pending|submitted|failed|skipped
    created_at:       datetime      = Field(default_factory=datetime.utcnow)
    submitted_at:     Optional[datetime] = None


# ── Lifecycle ─────────────────────────────────────────────────────────────────

async def init_db():
    """Create all tables on startup."""
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_session():
    """Dependency injected into FastAPI routes."""
    async with AsyncSessionLocal() as session:
        yield session
