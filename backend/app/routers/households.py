"""Household/group sharing endpoints: create, list, join by code, members, rotate code."""

from __future__ import annotations

import secrets
import string
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.db import get_conn
from app.deps import AuthContext, get_auth_context
from app.services.db_helpers import ensure_household_access, serialize_row

router = APIRouter(prefix="/api/households", tags=["households"])


class CreateHouseholdRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class JoinHouseholdRequest(BaseModel):
    invite_code: str = Field(min_length=4, max_length=16)


def _gen_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


@router.get("")
async def list_households(
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> List[Dict[str, Any]]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select
                  h.*,
                  hm.role as my_role,
                  (select count(*)::int from public.household_members m2 where m2.household_id = h.id) as member_count
                from public.households h
                join public.household_members hm on hm.household_id = h.id
                where hm.user_id = %s
                order by h.created_at asc
                """,
                (auth.user_id,),
            )
            return [serialize_row(r) for r in cur.fetchall()]


@router.post("")
async def create_household(
    payload: CreateHouseholdRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            code = _gen_code()
            cur.execute(
                """
                insert into public.households (name, created_by, invite_code)
                values (%s, %s, %s)
                returning *
                """,
                (payload.name.strip(), auth.user_id, code),
            )
            h = serialize_row(cur.fetchone())
            cur.execute(
                """
                insert into public.household_members (household_id, user_id, role)
                values (%s, %s, 'owner')
                """,
                (h["id"], auth.user_id),
            )
        conn.commit()
    h["my_role"] = "owner"
    h["member_count"] = 1
    return h


@router.post("/join")
async def join_household(
    payload: JoinHouseholdRequest,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    code = payload.invite_code.strip().upper()
    with get_conn(settings) as conn:
        with conn.cursor() as cur:
            cur.execute("select * from public.households where upper(invite_code) = %s", (code,))
            h_raw = cur.fetchone()
            if not h_raw:
                raise HTTPException(status_code=400, detail="Invalid invite code.")
            h = serialize_row(h_raw)
            cur.execute(
                """
                insert into public.household_members (household_id, user_id, role)
                values (%s, %s, 'member')
                on conflict (household_id, user_id) do nothing
                """,
                (h["id"], auth.user_id),
            )
        conn.commit()
    return {"joined": True, "household": h}


@router.get("/{household_id}/members")
async def list_members(
    household_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> List[Dict[str, Any]]:
    with get_conn(settings) as conn:
        ensure_household_access(conn, auth.user_id, household_id)
        with conn.cursor() as cur:
            cur.execute(
                """
                select hm.user_id, hm.role, hm.joined_at, u.full_name
                from public.household_members hm
                join public.users u on u.id = hm.user_id
                where hm.household_id = %s
                order by hm.joined_at asc
                """,
                (household_id,),
            )
            rows = [serialize_row(r) for r in cur.fetchall()]
            for r in rows:
                r["is_me"] = r["user_id"] == auth.user_id
            return rows


@router.delete("/{household_id}/members/{member_user_id}")
async def remove_member(
    household_id: str,
    member_user_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        role = ensure_household_access(conn, auth.user_id, household_id)
        if member_user_id != auth.user_id and role != "owner":
            raise HTTPException(status_code=403, detail="Only the owner can remove other members.")
        with conn.cursor() as cur:
            cur.execute(
                "delete from public.household_members where household_id = %s and user_id = %s",
                (household_id, member_user_id),
            )
        conn.commit()
    return {"removed": True, "user_id": member_user_id}


@router.post("/{household_id}/regenerate-code")
async def regenerate_invite_code(
    household_id: str,
    auth: AuthContext = Depends(get_auth_context),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    with get_conn(settings) as conn:
        role = ensure_household_access(conn, auth.user_id, household_id)
        if role != "owner":
            raise HTTPException(status_code=403, detail="Only the household owner can regenerate the invite code.")
        new_code = _gen_code()
        with conn.cursor() as cur:
            cur.execute("update public.households set invite_code = %s where id = %s", (new_code, household_id))
        conn.commit()
    return {"invite_code": new_code}
