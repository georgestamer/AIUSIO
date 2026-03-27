"""
api/auth.py  — stub for JWT auth (expand as needed)
"""
from fastapi import APIRouter
router = APIRouter()

@router.get("/me")
async def me():
    return {"user": "demo", "message": "Auth not yet implemented — add JWT here."}
