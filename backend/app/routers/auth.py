"""Authentication endpoints backed directly by Postgres (DATABASE_URL)."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=4, max_length=160)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=4, max_length=160)
    password: str = Field(min_length=1, max_length=128)


def _require_db(settings: Settings) -> None:
    if not settings.db_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured yet. Set your real Supabase Postgres password in backend/.env.",
        )


@router.post("/register")
async def register(
    payload: RegisterRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    _require_db(settings)
    email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    pw_hash = hash_password(payload.password)

    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select id from public.users where email = %s", (email,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="An account with this email already exists.")
            cur.execute(
                """
                insert into public.users (email, password_hash, full_name)
                values (%s, %s, %s)
                returning id, email, full_name
                """,
                (email, pw_hash, full_name),
            )
            user = cur.fetchone()
        conn.commit()

    uid = str(user["id"])
    token = create_access_token(uid, user["email"], user["full_name"], settings)
    return {
        "access_token": token,
        "user": {"id": uid, "email": user["email"], "full_name": user["full_name"]},
    }


@router.post("/login")
async def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    _require_db(settings)
    email = payload.email.strip().lower()

    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, email, full_name, password_hash from public.users where email = %s",
                (email,),
            )
            user = cur.fetchone()

    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    uid = str(user["id"])
    token = create_access_token(uid, user["email"], user["full_name"], settings)
    return {
        "access_token": token,
        "user": {"id": uid, "email": user["email"], "full_name": user["full_name"]},
    }


@router.get("/me")
async def get_me(auth: AuthContext = Depends(get_auth_context)) -> Dict[str, Any]:
    return {
        "id": auth.user_id,
        "email": auth.email,
        "full_name": auth.full_name,
    }
