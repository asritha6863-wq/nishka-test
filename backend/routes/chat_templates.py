"""pt.611 — saved wordings for channel notices, so a common notice takes two taps. Three lists (owner's choice — all three):
a poster's own (follows the person into every channel they post in) · the ones the posters of one channel share (any of them
can use, add, change or remove) · one company list kept by HR / admins and usable by every poster in any channel.
Removing only hides a wording — nothing is erased."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request

from helpers.module_gate import gate
from pydantic import BaseModel, Field

from database import db
from routes.team_chat import _iso, _me, can_post, hr_admin, room_access

router = APIRouter(prefix="/api/chat", tags=["chat"], dependencies=[Depends(gate("chat", "Team Chat"))])   # pt.628 — Permission Center line 'Team Chat'
TPL, MAX_EACH = "chat_templates", 30
SCOPES = ("mine", "channel", "company")
_LIVE = {"deleted": {"$ne": True}}


class TemplateIn(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    text: str = Field(min_length=1, max_length=4000)
    important: bool = False
    scope: str = "mine"


async def _poster(a: dict, room_id: str) -> None:
    room, mode = await room_access(a, room_id)
    if mode != "member" or room["kind"] != "channel" or not can_post(room, a["employee_id"]):
        raise HTTPException(status_code=403, detail="Saved wordings are for the channel's posters")


def _bucket(scope: str, a: dict, room_id: str) -> dict:
    return {"scope": scope, **({"by": a["employee_id"]} if scope == "mine" else {"room_id": room_id} if scope == "channel" else {})}


def _fields(body: TemplateIn) -> dict:
    title, text = body.title.strip(), body.text.strip()
    if not title or not text:
        raise HTTPException(status_code=400, detail="Give the wording a short name and its text")
    return {"title": title, "text": text, "important": bool(body.important)}


@router.get("/rooms/{room_id}/templates")
async def templates(room_id: str, request: Request):
    a = _me(request)
    await _poster(a, room_id)
    admin = hr_admin(a)
    rows = [d async for d in db[TPL].find({**_LIVE, "$or": [_bucket(s, a, room_id) for s in SCOPES]}, {"_id": 0})]
    rows.sort(key=lambda d: (SCOPES.index(d["scope"]), d["title"].lower()))
    return {"templates": [{**{k: d.get(k) for k in ("template_id", "scope", "title", "text", "important")}, "can_edit": d["scope"] != "company" or admin} for d in rows],
            "can_company": admin}


@router.post("/rooms/{room_id}/templates")
async def add_template(room_id: str, body: TemplateIn, request: Request):
    a = _me(request)
    await _poster(a, room_id)
    if body.scope not in SCOPES:
        raise HTTPException(status_code=400, detail="Choose who can use this wording: only you, this channel's posters or the company list")
    if body.scope == "company" and not hr_admin(a):
        raise HTTPException(status_code=403, detail="Only HR and admins can change the company list")
    where = _bucket(body.scope, a, room_id)
    if await db[TPL].count_documents({**where, **_LIVE}) >= MAX_EACH:
        raise HTTPException(status_code=400, detail=f"This list already has {MAX_EACH} saved wordings — remove one first")
    doc = {"template_id": str(uuid.uuid4()), **where, "by": a["employee_id"], **_fields(body), "created_at": _iso()}
    await db[TPL].insert_one(dict(doc))
    return {"template": {k: doc.get(k) for k in ("template_id", "scope", "title", "text", "important")}}


async def _editable(template_id: str, request: Request) -> dict:
    """The caller, if this wording is theirs to change: their own · a channel's (its posters) · the company list (HR / admins)."""
    a = _me(request)
    t = await db[TPL].find_one({"template_id": template_id, **_LIVE}, {"_id": 0})
    if not t or (t["scope"] == "mine" and t["by"] != a["employee_id"]):
        raise HTTPException(status_code=404, detail="This saved wording is not there any more")
    if t["scope"] == "company" and not hr_admin(a):
        raise HTTPException(status_code=403, detail="Only HR and admins can change the company list")
    if t["scope"] == "channel":
        await _poster(a, t["room_id"])
    return a


@router.post("/templates/{template_id}")
async def edit_template(template_id: str, body: TemplateIn, request: Request):
    a = await _editable(template_id, request)
    await db[TPL].update_one({"template_id": template_id}, {"$set": {**_fields(body), "updated_at": _iso(), "updated_by": a["employee_id"]}})
    return {"ok": True}


@router.post("/templates/{template_id}/remove")   # hidden, not erased
async def remove_template(template_id: str, request: Request):
    a = await _editable(template_id, request)
    await db[TPL].update_one({"template_id": template_id}, {"$set": {"deleted": True, "deleted_at": _iso(), "deleted_by": a["employee_id"]}})
    return {"ok": True}
