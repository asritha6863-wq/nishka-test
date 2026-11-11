"""pt.509 — sealed form answers: moved out of `responses` so no report / screen / export shows them; only the owner (007) reads, then deletes."""
import uuid
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request

from database import db
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api", tags=["Forms — private answers"])
COL = "form_private_answers"
OWNER_ID = "007"


def _actor(request: Request) -> str:
    eid = str(current_actor(request).get("employee_id") or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return eid


async def _seal_for(seal_id: str, eid: str, projection: Dict[str, Any]) -> Dict[str, Any]:
    s = await db[COL].find_one({"seal_id": seal_id}, {"_id": 0, **projection, "readable_by": 1})
    if not s:
        raise HTTPException(status_code=404, detail="Nothing here — these answers were deleted")
    if eid not in (s.get("readable_by") or []):
        raise HTTPException(status_code=403, detail="Only the owner can read these answers")
    return s


async def seal_form_answers(form_id: str, sealed_by: str, readable_by: tuple = (OWNER_ID,)) -> Dict[str, Any]:
    """Move every submission of the form (+ its reviews) into one sealed record readable only by `readable_by` (the owner 007)."""
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    if not form:
        raise ValueError("form not found")
    responses = await db.responses.find({"form_id": form_id}, {"_id": 0}).to_list(20000)
    if not responses:
        return {"sealed": 0}
    rids = [r["response_id"] for r in responses if r.get("response_id")]
    reviews = await db.reviews.find({"response_id": {"$in": rids}}, {"_id": 0}).to_list(50000) if rids else []
    ids = list({r.get("employee_id") for r in responses if r.get("employee_id")})
    branch = {u["employee_id"]: u.get("branch_id") async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "branch_id": 1})}
    for r in responses:
        r["branch_id"] = branch.get(r.get("employee_id"))
    seal = {"seal_id": str(uuid.uuid4()), "form_id": form_id, "title": form.get("title"), "questions": form.get("questions") or [],
            "responses": responses, "reviews": reviews, "readable_by": list(readable_by), "sealed_by": sealed_by, "sealed_at": datetime.utcnow()}
    await db[COL].insert_one(seal)
    if rids:
        await db.reviews.delete_many({"response_id": {"$in": rids}})
    await db.responses.delete_many({"form_id": form_id})
    await db.forms.update_one({"form_id": form_id}, {"$set": {"answers_sealed": {"seal_id": seal["seal_id"], "count": len(responses), "at": seal["sealed_at"], "readable_by": list(readable_by)}}})
    return {"sealed": len(responses), "seal_id": seal["seal_id"]}


def _answer_text(q: Dict[str, Any], v: Any) -> str:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return "" if v is None else str(v)


@router.get("/forms/private-answers")
async def list_private_answers(request: Request):
    eid = _actor(request)
    rows = await db[COL].find({"readable_by": eid}, {"_id": 0, "seal_id": 1, "form_id": 1, "title": 1, "sealed_at": 1, "responses.employee_id": 1}).sort("sealed_at", -1).to_list(100)
    return [{"seal_id": r["seal_id"], "form_id": r["form_id"], "title": r.get("title"), "sealed_at": r.get("sealed_at"), "count": len(r.get("responses") or [])} for r in rows]


@router.get("/forms/private-answers/{seal_id}")
async def read_private_answers(seal_id: str, request: Request):
    s = await _seal_for(seal_id, _actor(request), {"seal_id": 1, "form_id": 1, "title": 1, "sealed_at": 1, "questions": 1, "responses": 1})
    qs = sorted(s.get("questions") or [], key=lambda q: q.get("order_index") or 0)
    out = []
    for r in sorted(s.get("responses") or [], key=lambda x: (x.get("branch_id") or "", x.get("employee_name") or "")):
        by_q = {a.get("question_id"): a.get("value") for a in r.get("answers") or []}
        out.append({"employee_id": r.get("employee_id"), "employee_name": r.get("employee_name"), "branch_id": r.get("branch_id"), "submitted_at": r.get("submitted_at"),
                    "comments": r.get("comments"), "answers": [{"question": q.get("question_text"), "answer": _answer_text(q, by_q.get(q.get("question_id")))} for q in qs]})
    return {"seal_id": s["seal_id"], "form_id": s["form_id"], "title": s.get("title"), "sealed_at": s.get("sealed_at"), "count": len(out), "responses": out}


@router.post("/forms/private-answers/{seal_id}/delete")
async def delete_private_answers(seal_id: str, request: Request):
    eid = _actor(request)
    s = await _seal_for(seal_id, eid, {"form_id": 1, "responses.employee_id": 1})
    await db[COL].delete_one({"seal_id": seal_id})
    await db.forms.update_one({"form_id": s["form_id"]}, {"$set": {"answers_sealed.deleted_at": datetime.utcnow(), "answers_sealed.deleted_by": eid}})
    return {"deleted": len(s.get("responses") or []), "message": "Answers deleted for good"}
