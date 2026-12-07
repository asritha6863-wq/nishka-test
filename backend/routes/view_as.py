"""pt.617 — View As Staff (Super Admin and 007 only): pick a person, get a 60-minute view-only grant, end it. The gate that answers
as the other person lives in helpers/session_auth.py + helpers/view_as.py; the list of views is GET /api/security/view-as.
pt.620 — the same people keep the list of ready reasons (GET / PUT /api/view-as/reasons)."""
import os
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from database import db
from helpers import view_as
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api/view-as", tags=["View As"])


class StartIn(BaseModel):
    employee_id: str
    surface: str = "app"   # app | portal
    reason: str = ""       # pt.619 — why (a ready reason or the viewer's own words)


class StopIn(BaseModel):
    grant: str


class RedeemIn(BaseModel):
    code: str


class ReasonsIn(BaseModel):
    reasons: list   # required — a call without it must not empty the list


def _viewer(request: Request) -> dict:
    actor = dict(current_actor(request) or {})
    if not actor.get("employee_id"):
        raise HTTPException(401, "Please sign in to continue")
    if not view_as.can_use(actor):
        raise HTTPException(403, view_as.ONLY)
    return actor


@router.get("/access")
async def access(request: Request):
    """Whether this person may view as others (the apps show the entry only then)."""
    from routes.procurement_alerts import app_url
    return {"allowed": view_as.can_use(current_actor(request)), "minutes": view_as.MINUTES, "app_url": app_url() if os.environ.get("RENDER") else "",
            "reasons": await view_as.reasons()}


@router.get("/reasons")
async def get_reasons(request: Request):
    """pt.620 — the ready reasons as the editor needs them (the list, the standard list, who changed it last)."""
    _viewer(request)
    return await view_as.reasons_info()


@router.put("/reasons")
async def put_reasons(body: ReasonsIn, request: Request):
    """pt.620 — Super Admin and 007 add, reword or remove the ready reasons shown before a view starts."""
    actor = _viewer(request)
    if request.headers.get(view_as.HEADER):
        raise HTTPException(403, "You are viewing as somebody else — press Exit view first, then change the list")
    return await view_as.save_reasons(body.reasons, actor)


@router.get("/people")
async def people(request: Request, q: str = ""):
    """Staff search for the picker — name, ID, role, designation and store."""
    actor = _viewer(request)
    me = str(actor["employee_id"])
    if len(q.strip()) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    qa = bool((await db.users.find_one({"employee_id": me}, {"_id": 0, "is_test_account": 1}) or {}).get("is_test_account"))
    flt = {"is_active": {"$ne": False}, "employee_id": {"$ne": me}, "is_test_account": True if qa else {"$ne": True}, "$or": [{"name": rx}, {"employee_id": rx}]}
    cur = db.users.find(flt, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "branch_id": 1, "department": 1}).sort("name", 1).limit(20)
    return {"people": [u async for u in cur]}


@router.post("/start")
async def start(body: StartIn, request: Request):
    actor = _viewer(request)
    return await view_as.start(actor, getattr(request.state, "auth_claims", None) or {}, body.employee_id, body.surface, request, body.reason)


@router.post("/handoff")
async def handoff(body: StartIn, request: Request):
    """pt.619 — one click from the portal: a single-use, 60-second code that opens the staff app as the person (view only)."""
    from routes.procurement_alerts import app_url
    out = await view_as.handoff(_viewer(request), body.employee_id, request, body.reason)
    return {**out, "app_url": app_url() if os.environ.get("RENDER") else ""}


@router.post("/redeem")
async def redeem(body: RedeemIn, request: Request):
    """Public: the code is the key. Gives the staff app a token that can only look as that one person."""
    return await view_as.redeem(body.code, request)


@router.get("/me")
async def me(request: Request):
    """The person being viewed, for a page that opens with a grant (the portal's View As tab)."""
    actor = _viewer(request)
    view, why = await view_as.resolve(request.headers.get(view_as.HEADER) or "", actor, getattr(request.state, "auth_claims", None) or {})
    if not view:
        return JSONResponse(status_code=403, content={"detail": why, "code": "view_as_ended"})
    return {"user": await view_as.profile(view["target"]), "by": {"employee_id": view["by"], "name": view["by_name"]}, "vid": view["vid"], "expires": view["exp"]}


@router.post("/stop")
async def stop(body: StopIn, request: Request):
    actor = dict(current_actor(request) or {})
    g = view_as.read_grant(body.grant)
    if not g or str(g.get("by")) != str(actor.get("employee_id")):
        return {"success": True, "ended": False}
    return {"success": True, "ended": await view_as.stop(g["vid"], str(actor["employee_id"]))}
