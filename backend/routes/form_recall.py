"""pt.482 — recall a published form (keep / reopen / reset), HR send-back of one submission, wording-only edit guard."""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.notifications import create_bulk_notifications
from helpers.permissions import verify_permission
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Forms — recall"])

RECALL_ROLES = {"hr", "superadmin", "coo", "chairman"}
MODES = ("keep", "reopen", "reset")
MODE_LABEL = {"keep": "submissions kept", "reopen": "submissions reopened for re-editing", "reset": "all submissions deleted"}


class FormRecallRequest(BaseModel):
    reason: Optional[str] = None
    mode: str = "reset"   # keep | reopen | reset


class SendBackRequest(BaseModel):
    actor_id: Optional[str] = None
    comment: str


class BulkSendBackRequest(BaseModel):
    actor_id: Optional[str] = None
    response_ids: List[str]
    comment: str


async def _recall_actor(request: Request, legacy_id: Optional[str]) -> Dict[str, Any]:
    eid = str(current_actor(request).get("employee_id") or legacy_id or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password_hash": 0})
    if not u:
        raise HTTPException(status_code=403, detail="User not found")
    if u.get("role") in RECALL_ROLES or eid == "007" or await verify_permission(eid, "hr_forms", "update"):
        return u
    raise HTTPException(status_code=403, detail="Only HR, SuperAdmin or the COO can recall forms")


def _assignee_ids(assignments: List[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    for a in assignments:
        ids = a.get("assigned_to")
        for i in (ids if isinstance(ids, list) else [ids]):
            if i and i != "all" and i not in out:
                out.append(str(i))
    return out


async def _people(ids: List[str]) -> List[Dict[str, Any]]:
    if not ids:
        return []
    return await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "password_hash": 0}).to_list(5000)


async def notify_group(ids: List[str], title: str, message: str, wa_text, *, kind: str, form_id: str, ref_type: str = "form", ref_id: Optional[str] = None) -> Dict[str, Any]:
    """Bell + one WhatsApp per real person (test accounts / no mobile skipped). `wa_text(user) -> str`."""
    from routes.whatsapp_service import send_whatsapp_text
    from helpers.email_settings import normalize_phone_intl
    from routes.otp_auth import _choose_otp_mobile
    tally = {"targets": len(ids), "bell": 0, "sent": 0, "failed": 0, "skipped": 0}
    if not ids:
        return tally
    try:
        await create_bulk_notifications(employee_ids=ids, title=title, message=message, notification_type=kind, reference_type=ref_type, reference_id=ref_id or form_id)
        tally["bell"] = len(ids)
    except Exception as e:  # noqa: BLE001
        logger.warning("[form-recall] bell failed: %s", e)
    seen: set = set()
    for u in await _people(ids):
        if u.get("is_test") or u.get("is_test_account") or u.get("is_active") is False:
            tally["skipped"] += 1
            continue
        raw, _ch = _choose_otp_mobile(u)
        phone = normalize_phone_intl(raw) if raw else None
        if not phone or phone in seen:
            tally["skipped"] += 1
            continue
        seen.add(phone)
        try:
            res = await send_whatsapp_text(phone, wa_text(u), context={"module": "routes.form_recall", "kind": kind, "employee_id": str(u["employee_id"]), "form_id": form_id})
            tally["sent" if res.get("success") or res.get("suppressed") else "failed"] += 1
        except Exception as e:  # noqa: BLE001
            tally["failed"] += 1
            logger.warning("[form-recall] WhatsApp to %s failed: %s", u.get("employee_id"), e)
    return tally


async def _approvers_holding(responses: List[Dict[str, Any]]) -> List[str]:
    """People who currently have one of these responses in their queue (routed → pending ids + stand-ins; legacy → branch manager)."""
    from routes.form_routes import _with_delegates
    from routes.responses import _resolve_branch_manager
    ids: List[str] = []
    for r in responses:
        if r.get("status") == "in_route":
            ids += [str(i) for i in (r.get("pending_reviewer_ids") or [])]
        elif r.get("status") in ("pending_manager_review", "submitted"):
            emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0, "password_hash": 0})
            mgr = await _resolve_branch_manager(emp) if emp else None
            if mgr and mgr.get("employee_id"):
                ids.append(str(mgr["employee_id"]))
    ids = list(dict.fromkeys(ids))
    return list((await _with_delegates(ids)).keys()) if ids else []


async def _notify_recall(form: Dict[str, Any], mode: str, reason: str, actor: Dict[str, Any], not_filled: List[str], submitted: List[str], approvers: List[str]) -> None:
    from helpers.form_whatsapp import _first_name
    title = form.get("title") or "Assessment form"
    by = actor.get("name") or actor.get("employee_id") or "HR"
    why = f" Reason: {reason}" if reason else ""
    sub_line = {"keep": "Your submitted answers are kept — nothing to do.",
                "reopen": "Your submitted form will be reopened for you to update once the revised form is published.",
                "reset": "Your earlier submission has been withdrawn; a fresh form will be issued."}[mode]
    out = {}
    out["not_filled"] = await notify_group(not_filled, "Form recalled", f"'{title}' has been recalled by {by} for changes.{why} Nothing to do now — we will tell you when the updated form is published.",
                                           lambda u: f"Hi {_first_name(u)}. The form *{title}* has been recalled by {by} for changes.{why} Nothing to do now — you will get a message when the updated form is published.",
                                           kind="form_recalled", form_id=form["form_id"])
    out["submitted"] = await notify_group(submitted, "Form recalled", f"'{title}' has been recalled by {by}.{why} {sub_line}",
                                          lambda u: f"Hi {_first_name(u)}. The form *{title}* has been recalled by {by}.{why} {sub_line}",
                                          kind="form_recalled", form_id=form["form_id"])
    out["approvers"] = await notify_group(approvers, "Approvals paused", f"'{title}' was recalled by {by}.{why} The approvals waiting with you for this form are paused.",
                                          lambda u: f"Hi {_first_name(u)}. The form *{title}* was recalled by {by}.{why} The approvals waiting with you for this form are paused — nothing to do until it is republished.",
                                          kind="form_recalled", form_id=form["form_id"])
    try:
        await db.forms.update_one({"form_id": form["form_id"]}, {"$set": {"recall_notify": {**out, "at": datetime.utcnow().isoformat()}}})
    except Exception as e:  # noqa: BLE001
        logger.warning("[form-recall] tally persist failed: %s", e)


@router.post("/forms/{form_id}/recall")
async def recall_form(form_id: str, body: FormRecallRequest, request: Request, coo_id: Optional[str] = None):
    """Recall a published form. mode keep = answers stay (wording-only edits) · reopen = everyone re-edits · reset = delete everything."""
    actor = await _recall_actor(request, coo_id)
    form = await db.forms.find_one({"form_id": form_id}, {"_id": 0})
    if not form:
        raise HTTPException(status_code=404, detail="Form not found")
    if form.get("status") != "published":
        raise HTTPException(status_code=400, detail="Only published forms can be recalled")
    mode = (body.mode or "reset").lower()
    if mode not in MODES:
        raise HTTPException(status_code=400, detail="mode must be keep, reopen or reset")
    reason = (body.reason or "").strip()
    now = datetime.utcnow()
    responses = await db.responses.find({"form_id": form_id}, {"_id": 0, "response_id": 1, "employee_id": 1, "status": 1, "pending_reviewer_ids": 1, "responder_role": 1}).to_list(20000)
    assignments = await db.form_assignments.find({"form_id": form_id, "status": "active"}, {"_id": 0}).to_list(200)
    assignees = _assignee_ids(assignments)
    submitted = list(dict.fromkeys(str(r["employee_id"]) for r in responses if r.get("employee_id") and (r.get("responder_role") or "employee") == "employee"))
    not_filled = [i for i in assignees if i not in set(submitted)]
    approvers = await _approvers_holding(responses)

    deleted_responses = deleted_assignments = reopened = 0
    if mode == "reset":
        rids = [r["response_id"] for r in responses if r.get("response_id")]
        deleted_responses = (await db.responses.delete_many({"form_id": form_id})).deleted_count
        if rids:
            await db.reviews.delete_many({"response_id": {"$in": rids}})
        deleted_assignments = (await db.form_assignments.delete_many({"form_id": form_id})).deleted_count
    elif mode == "reopen":
        ev = {"event": "recalled", "at": now.isoformat(), "by": actor.get("employee_id"), "by_name": actor.get("name"), "step_label": None,
              "comment": f"Form recalled by HR — reopened for re-editing.{(' ' + reason) if reason else ''}", "on_behalf_of": None}
        res = await db.responses.update_many({"form_id": form_id, "status": {"$ne": "returned"}},
                                             {"$set": {"status": "returned", "pending_reviewer_ids": [], "returned_comment": reason or "Form recalled by HR — please update and resubmit.",
                                                       "returned_by": actor.get("employee_id"), "returned_at": now, "updated_at": now, "reopened_by_recall": True},
                                              "$push": {"route_history": ev}})
        reopened = res.modified_count
    await db.forms.update_one({"form_id": form_id}, {"$set": {
        "status": "recalled", "recalled_at": now, "recalled_by": actor.get("employee_id"), "recalled_by_name": actor.get("name"),
        "recall_reason": reason or None, "recall_mode": mode, "published_at": None,
        "recall_counts": {"assignees": len(assignees), "submitted": len(submitted), "not_filled": len(not_filled), "approvers": len(approvers),
                          "deleted_responses": deleted_responses, "deleted_assignments": deleted_assignments, "reopened": reopened}}})
    asyncio.create_task(_notify_recall(form, mode, reason, actor, not_filled, submitted, approvers))
    return {"message": f"Form recalled — {MODE_LABEL[mode]}", "status": "recalled", "mode": mode, "reason": reason or None,
            "deleted_responses": deleted_responses, "deleted_assignments": deleted_assignments, "reopened": reopened,
            "kept_responses": 0 if mode == "reset" else len(responses),
            "notify": {"not_filled": len(not_filled), "submitted": len(submitted), "approvers": len(approvers)}}


# ───────────────────────────── wording-only edit guard ─────────────────────────────

_LOCKED = ("question_type", "max_marks", "weightage", "question_category", "rating_scale", "product_category", "measurement_unit")


def ensure_wording_only(old_qs: List[Dict[str, Any]], new_qs: List[Dict[str, Any]], kept: int) -> None:
    """With answers kept, only text / description / order may change: no add / remove, no type / marks / option changes."""
    pre = f"{kept} submission{'s are' if kept != 1 else ' is'} kept, so "
    if len(old_qs) != len(new_qs):
        raise HTTPException(status_code=400, detail=pre + "questions cannot be added or removed — only the wording can change. Recall with 'Start fresh' to restructure.")
    old_by_id = {q.get("question_id"): q for q in old_qs if q.get("question_id")}
    for i, nq in enumerate(new_qs):
        oq = old_by_id.get(nq.get("question_id")) or (old_qs[i] if i < len(old_qs) else None)
        if oq is None or (nq.get("question_id") and oq.get("question_id") != nq.get("question_id")):
            raise HTTPException(status_code=400, detail=pre + f"question {i + 1} cannot be replaced — only its wording can change.")
        for f in _LOCKED:
            if (oq.get(f) or None) != (nq.get(f) or None):
                raise HTTPException(status_code=400, detail=pre + f"'{f.replace('_', ' ')}' of question {i + 1} is locked — only the wording can change.")
        if (oq.get("options") or []) and len(oq.get("options") or []) != len(nq.get("options") or []):
            raise HTTPException(status_code=400, detail=pre + f"the number of options of question {i + 1} is locked — you may only reword them.")
        oc, nc = oq.get("custom_options") or [], nq.get("custom_options") or []
        if oc and ([float(o.get("marks") or 0) for o in oc] != [float(o.get("marks") or 0) for o in nc]):
            raise HTTPException(status_code=400, detail=pre + f"the option marks of question {i + 1} are locked — you may only reword them.")


async def kept_submissions(form_id: str) -> int:
    """Answers that stay as they are (everything not sent back for re-editing)."""
    return await db.responses.count_documents({"form_id": form_id, "status": {"$ne": "returned"}})


# ───────────────────────────── HR / approver send-back of one submission ─────────────────────────────

async def _send_back_actor(request: Request, legacy_id: Optional[str]) -> Dict[str, Any]:
    eid = str(current_actor(request).get("employee_id") or legacy_id or "")
    if not eid:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    actor = await db.users.find_one({"employee_id": eid}, {"_id": 0, "password_hash": 0})
    if not actor:
        raise HTTPException(status_code=403, detail="User not found")
    actor["_is_hr"] = actor.get("role") in RECALL_ROLES or eid == "007" or await verify_permission(eid, "hr_forms", "update")
    return actor


async def _send_back_one(actor: Dict[str, Any], r: Dict[str, Any], comment: str) -> Dict[str, Any]:
    """Shared by the single and bulk endpoints. Raises HTTPException with the reason when it cannot be done."""
    from routes.form_routes import _with_delegates, _hist
    from routes.responses import _resolve_branch_manager
    from helpers.form_whatsapp import _first_name
    eid = str(actor["employee_id"])
    response_id = r["response_id"]
    if r.get("status") == "returned":
        raise HTTPException(status_code=400, detail="This form is already with the employee for re-editing")
    is_hr = bool(actor.get("_is_hr"))
    holding = False
    if not is_hr:
        if r.get("status") == "in_route":
            holding = eid in (await _with_delegates([str(i) for i in (r.get("pending_reviewer_ids") or [])]))
        elif r.get("status") in ("pending_manager_review", "submitted"):
            emp = await db.users.find_one({"employee_id": r.get("employee_id")}, {"_id": 0, "password_hash": 0})
            mgr = await _resolve_branch_manager(emp) if emp else None
            holding = bool(mgr and str(mgr.get("employee_id")) == eid)
        if not holding:
            raise HTTPException(status_code=403, detail="Only HR or the approver currently holding this form can send it back")
    form = await db.forms.find_one({"form_id": r.get("form_id")}, {"_id": 0, "title": 1, "form_id": 1}) or {}
    now = datetime.utcnow()
    route = r.get("route")
    if isinstance(route, dict) and route.get("current") is not None:
        try:
            step = route["steps"][route["current"]]
            step.update(status="returned", acted_by=eid, acted_by_name=actor.get("name"), acted_at=now.isoformat(), comment=comment)
        except (IndexError, KeyError, TypeError):
            pass
    fields = {"status": "returned", "pending_reviewer_ids": [], "returned_comment": comment, "returned_by": eid, "returned_at": now, "updated_at": now,
              "sent_back_by_hr": is_hr and not holding}
    if route is not None:
        fields["route"] = route
    await db.responses.update_one({"response_id": response_id}, {"$set": fields,
                                                                "$push": {"route_history": _hist("returned", eid, actor.get("name"), "HR" if (is_hr and not holding) else None, comment, None)}})
    title = form.get("title") or "Your form"
    by = actor.get("name") or eid
    tally = await notify_group([str(r["employee_id"])], "Form sent back to you", f"'{title}' was sent back by {by}: {comment} — please update and resubmit.",
                               lambda u: f"Hi {_first_name(u)}. Your form *{title}* was sent back by {by}: {comment}. Please open Nishka One → Assessments, update it and resubmit.",
                               kind="form_sent_back", form_id=str(r.get("form_id")), ref_type="response", ref_id=response_id)
    return {"ok": True, "status": "returned", "response_id": response_id, "employee_id": r.get("employee_id"), "notify": tally}


@router.post("/responses/send-back-bulk")
async def send_back_bulk(body: BulkSendBackRequest, request: Request):
    """pt.483 — HR ticks several submissions and sends them all back with one note."""
    comment = (body.comment or "").strip()
    if not comment:
        raise HTTPException(status_code=400, detail="Tell the employees what to change (comment required)")
    ids = list(dict.fromkeys([str(i) for i in (body.response_ids or []) if i]))
    if not ids:
        raise HTTPException(status_code=400, detail="Pick at least one submission")
    if len(ids) > 200:
        raise HTTPException(status_code=400, detail="Up to 200 submissions at a time")
    actor = await _send_back_actor(request, body.actor_id)
    docs = {d["response_id"]: d async for d in db.responses.find({"response_id": {"$in": ids}}, {"_id": 0})}
    done, skipped = [], []
    for rid in ids:
        r = docs.get(rid)
        if not r:
            skipped.append({"response_id": rid, "reason": "not found"})
            continue
        try:
            res = await _send_back_one(actor, r, comment)
            done.append({"response_id": rid, "employee_id": res["employee_id"]})
        except HTTPException as e:
            skipped.append({"response_id": rid, "employee_id": r.get("employee_id"), "reason": e.detail})
    return {"ok": True, "sent_back": len(done), "skipped": len(skipped), "done": done, "skipped_items": skipped}


@router.post("/responses/{response_id}/send-back")
async def send_back_response(response_id: str, body: SendBackRequest, request: Request):
    """HR (or the approver currently holding it) sends one submission back to the employee to re-edit."""
    comment = (body.comment or "").strip()
    if not comment:
        raise HTTPException(status_code=400, detail="Tell the employee what to change (comment required)")
    actor = await _send_back_actor(request, body.actor_id)
    r = await db.responses.find_one({"response_id": response_id}, {"_id": 0})
    if not r:
        raise HTTPException(status_code=404, detail="Response not found")
    return await _send_back_one(actor, r, comment)
