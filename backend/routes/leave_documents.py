# ruff: noqa: E501
"""pt.634 — documents on leave requests. Sick leave needs the medical certificate, annual leave the ticket (or another travel
document). Owner's rule (both ticked): a new request cannot be SENT without it, and a request that has none (sent before this
rule, or a leave type HR set to 'before approval') cannot be APPROVED until it is uploaded. HR / Super Admin / 007 set the
rule per leave type: send · approve · none.
Files: photo or PDF, 10 MB, up to 5 per request. Seen only by the person, the approver of that leave and HR / leadership."""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel

from database import db
from helpers import object_storage
from helpers.session_auth import actor_rank, current_actor

router = APIRouter(prefix="/api/leave", tags=["leave-documents"])
logger = logging.getLogger(__name__)
FILES, SETTINGS, KEY = "leave_files", "leave_settings", "documents"
TYPES = ("annual", "sick", "emergency", "unpaid")
NEEDS = ("send", "approve", "none")
DEFAULT_NEED = {"annual": "send", "sick": "send", "emergency": "none", "unpaid": "none"}
LABEL = {"annual": "Ticket or travel document", "sick": "Medical certificate", "emergency": "Supporting document", "unpaid": "Supporting document"}
LEAVE_NAME = {"annual": "Annual leave", "sick": "Sick leave", "emergency": "Emergency leave", "unpaid": "Unpaid leave"}
CHOICES = [{"key": "send", "label": "Before the request can be sent"}, {"key": "approve", "label": "Can be sent, not approved without it"}, {"key": "none", "label": "Not needed"}]
CTYPE = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "heic": "image/heic", "heif": "image/heif", "pdf": "application/pdf"}
MAX_FILES, MAX_MB, STAGED_PER_DAY = 5, 10, 20
OPEN = ("pending", "approved")                       # documents can still be added
HR_ROLES = {"hr", "coo", "superadmin", "chairman"}   # the people who may decide any leave (attendance._LEAVE_DECIDER_ROLES)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _actor(request: Request) -> dict:
    actor = current_actor(request)
    if not actor.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


def is_hr(actor: Optional[dict]) -> bool:
    return bool(actor) and (actor_rank(actor) >= 999 or (actor.get("role") or "").strip().lower() in HR_ROLES)


async def rules() -> Dict[str, str]:
    saved = (await db[SETTINGS].find_one({"_id": KEY}, {"_id": 0, "rules": 1}) or {}).get("rules") or {}
    return {t: saved[t] if saved.get(t) in NEEDS else DEFAULT_NEED[t] for t in TYPES}


def _public(f: dict) -> dict:
    return {k: f.get(k) for k in ("file_id", "name", "size", "content_type", "at", "by", "by_name")}


def state(leave_type: Optional[str], n_files: int, need_by_type: Dict[str, str]) -> dict:
    need = need_by_type.get(str(leave_type), "none")
    return {"need": need, "label": LABEL.get(str(leave_type), "Supporting document"), "count": n_files, "missing": need != "none" and n_files == 0}


async def files_of(leave_ids: List[str]) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    if leave_ids:
        async for f in db[FILES].find({"leave_id": {"$in": leave_ids}, "removed_at": None}, {"_id": 0}).sort("at", 1):
            out.setdefault(f["leave_id"], []).append(f)
    return out


async def decorate(rows: List[dict], viewer: Optional[dict] = None) -> List[dict]:
    """Each leave row gets attachments[], document{need, label, count, missing} and can_upload (in place)."""
    by_leave = await files_of([r["leave_id"] for r in rows if r.get("leave_id")])
    need = await rules()
    me, hr = str((viewer or {}).get("employee_id") or ""), is_hr(viewer)
    for r in rows:
        fs = by_leave.get(r.get("leave_id"), [])
        r["attachments"] = [_public(f) for f in fs]
        r["document"] = state(r.get("leave_type"), len(fs), need)
        r["can_upload"] = r.get("status") in OPEN and len(fs) < MAX_FILES and (me == str(r.get("employee_id")) or hr)
    return rows


# ───────────────────────── used by the leave endpoints (routes/attendance.py) ─────────────────────────
async def staged(ids: Optional[List[str]], uploaders: set) -> List[dict]:
    """The files picked on the request form: uploaded by this person (or by HR applying for them) and not on a request yet."""
    ids = [str(i) for i in (ids or []) if i][:MAX_FILES]
    if not ids:
        return []
    return await db[FILES].find({"file_id": {"$in": ids}, "leave_id": None, "removed_at": None, "by": {"$in": sorted(uploaders)}}, {"_id": 0}).sort("at", 1).to_list(MAX_FILES)


async def check_send(leave_type: str, files: List[dict]) -> dict:
    need = await rules()
    if need.get(leave_type) == "send" and not files:
        raise HTTPException(status_code=400, detail=f"{LEAVE_NAME[leave_type]} needs the {LABEL[leave_type].lower()} — attach a photo or PDF before you send the request. "
                                                    "No upload button on your screen? Reload or update the app.")
    return state(leave_type, len(files), need)


async def link(leave: dict, files: List[dict]) -> None:
    if files:
        await db[FILES].update_many({"file_id": {"$in": [f["file_id"] for f in files]}, "leave_id": None},
                                    {"$set": {"leave_id": leave["leave_id"], "employee_id": str(leave["employee_id"]), "linked_at": _now()}})


async def require_for_approval(leave: dict) -> None:
    """No medical certificate / ticket, no approval — also for requests that were sent before the rule."""
    lt = str(leave.get("leave_type"))
    if (await rules()).get(lt, "none") == "none" or await db[FILES].count_documents({"leave_id": leave["leave_id"], "removed_at": None}):
        return
    who = leave.get("employee_name") or leave.get("employee_id")
    raise HTTPException(status_code=400, detail=f"No {LABEL[lt].lower()} is attached — this {LEAVE_NAME[lt].lower()} cannot be approved until {who} uploads it "
                                                "(app → Attendance → My Leaves). You can still reject it.")


async def _is_test(eid) -> bool:
    """What a QA test account does only ever reaches QA test accounts."""
    return bool((await db.users.find_one({"employee_id": str(eid or "")}, {"_id": 0, "is_test_account": 1}) or {}).get("is_test_account"))


def note_meta(f: dict) -> dict:
    """The same file in the shape the sick-note records keep (duty_sick_notes.file)."""
    return {"path": f["path"], "content_type": f["content_type"], "name": f["name"], "size": f["size"], "at": f["at"], "by": f["by"]}


async def add_from_sick_note(note: dict, meta: dict, by: str) -> None:
    """A sick note uploaded in My Duty for a sick-leave request is that request's medical certificate too."""
    if not note.get("leave_id") or await db[FILES].find_one({"leave_id": note["leave_id"], "path": meta["path"]}, {"_id": 1}):
        return
    u = await db.users.find_one({"employee_id": str(by)}, {"_id": 0, "name": 1}) or {}
    await db[FILES].insert_one({"file_id": "LF-" + uuid.uuid4().hex[:10].upper(), "leave_id": note["leave_id"], "employee_id": str(note["employee_id"]), "path": meta["path"],
                                "name": meta.get("name") or "sick-note.jpg", "size": meta.get("size") or 0, "content_type": meta.get("content_type") or "image/jpeg", "at": _now(),
                                "by": str(by), "by_name": u.get("name"), "removed_at": None, "source": "sick_note"})


async def _after_added(leave: dict, f: dict, first: bool) -> None:
    if leave.get("leave_type") == "sick":   # the 48-hour sick-note request of this leave is answered by the certificate
        try:
            from routes.duty_roster_cover import uploaded_with_leave
            await uploaded_with_leave(leave["leave_id"], note_meta(f), f["by"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[leave-docs] sick note sync failed: %s", e)
    approver = str(leave.get("approver_id") or "")
    if first and leave.get("status") == "pending" and approver and approver != f["by"] and not (await _is_test(leave.get("employee_id")) and not await _is_test(approver)):
        try:
            from helpers.notifications import create_notification
            lt = str(leave.get("leave_type"))
            await create_notification(f"{LABEL.get(lt, 'Document')} uploaded", f"{leave.get('employee_name') or leave.get('employee_id')}'s {LEAVE_NAME.get(lt, 'leave').lower()} "
                                      f"{leave.get('start_date')} → {leave.get('end_date')} now has its {LABEL.get(lt, 'document').lower()} — you can decide it.",
                                      "leave_document_added", recipient_employee_id=approver, reference_type="leave", reference_id=leave["leave_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[leave-docs] approver note failed: %s", e)


# ───────────────────────── endpoints ─────────────────────────
@router.get("/document-rules")
async def get_rules(request: Request):
    actor = _actor(request)
    r = await rules()
    return {"rules": [{"leave_type": t, "name": LEAVE_NAME[t], "need": r[t], "label": LABEL[t]} for t in TYPES], "choices": CHOICES,
            "can_edit": is_hr(actor), "max_files": MAX_FILES, "max_mb": MAX_MB}


class RulesIn(BaseModel):
    rules: Dict[str, str]


@router.put("/document-rules")
async def put_rules(body: RulesIn, request: Request):
    actor = _actor(request)
    if not is_hr(actor):
        raise HTTPException(status_code=403, detail="Only HR or an administrator can change which leave needs a document")
    bad = [t for t, n in body.rules.items() if t not in TYPES or n not in NEEDS]
    if bad or not body.rules:
        raise HTTPException(status_code=400, detail="Pick 'before sending', 'before approval' or 'not needed' for annual, sick, emergency or unpaid leave")
    before = await rules()
    after = {**before, **body.rules}
    change = {"at": _now(), "by": str(actor["employee_id"]), "by_name": actor.get("name"), "from": before, "to": after}
    await db[SETTINGS].update_one({"_id": KEY}, {"$set": {"rules": after, "updated_at": change["at"], "updated_by": change["by"]}, "$push": {"history": {"$each": [change], "$slice": -50}}}, upsert=True)
    return await get_rules(request)


@router.post("/files")
async def upload(request: Request, leave_id: Optional[str] = None, file: UploadFile = File(...)):
    """A photo or PDF for a leave request: without leave_id it waits for the request the person is writing; with leave_id it is
    added to that request (the person, or HR for them) while it is pending or approved."""
    actor = _actor(request)
    me = str(actor["employee_id"])
    leave = None
    if leave_id:
        leave = await db.leave_requests.find_one({"leave_id": leave_id}, {"_id": 0})
        if not leave or not (me == str(leave.get("employee_id")) or is_hr(actor)):
            raise HTTPException(status_code=404, detail="Leave request not found")
        if leave.get("status") not in OPEN:
            raise HTTPException(status_code=400, detail=f"This leave request is {leave.get('status')} — documents can no longer be added")
        count = await db[FILES].count_documents({"leave_id": leave_id, "removed_at": None})
        if count >= MAX_FILES:
            raise HTTPException(status_code=400, detail=f"A leave request holds up to {MAX_FILES} files")
    else:
        count = 0
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        if await db[FILES].count_documents({"leave_id": None, "by": me, "at": {"$gte": since}}) >= STAGED_PER_DAY:
            raise HTTPException(status_code=429, detail="Too many uploads today — send the request with the files you already attached")
    name = (file.filename or "document.jpg").replace("\\", "/").rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in CTYPE:
        raise HTTPException(status_code=400, detail="Please upload a photo (jpg, png, webp, heic) or a PDF")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_MB} MB")
    file_id = "LF-" + uuid.uuid4().hex[:10].upper()
    owner = str(leave["employee_id"]) if leave else me
    path = f"{object_storage.APP_NAME}/leave-documents/{owner}/{file_id}.{ext}"
    stored = await run_in_threadpool(object_storage.put_object, path, data, CTYPE[ext])
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — please try again shortly")
    doc = {"file_id": file_id, "leave_id": leave_id or None, "employee_id": owner, "path": stored.get("path") or path, "name": name[:120], "size": len(data),
           "content_type": CTYPE[ext], "at": _now(), "by": me, "by_name": actor.get("name"), "removed_at": None, "source": "upload"}
    await db[FILES].insert_one(dict(doc))
    if leave:
        await _after_added(leave, doc, first=count == 0)
    return {**_public(doc), "leave_id": leave_id or None}


async def _visible(file_id: str, actor: dict) -> tuple:
    """(file, leave) when this person may see the file: it is theirs / they uploaded it, they approve that leave, or HR."""
    me = str(actor["employee_id"])
    f = await db[FILES].find_one({"file_id": file_id, "removed_at": None}, {"_id": 0})
    leave = await db.leave_requests.find_one({"leave_id": f["leave_id"]}, {"_id": 0, "approver_id": 1, "status": 1}) if f and f.get("leave_id") else None
    if not f or not (me in (f["by"], f["employee_id"]) or is_hr(actor) or (leave and me == str(leave.get("approver_id") or ""))):
        raise HTTPException(status_code=404, detail="File not found")
    return f, leave


@router.post("/files/{file_id}/remove")
async def remove(file_id: str, request: Request):
    actor = _actor(request)
    f, leave = await _visible(file_id, actor)
    me = str(actor["employee_id"])
    if not (me in (f["by"], f["employee_id"]) or is_hr(actor)):
        raise HTTPException(status_code=403, detail="Only the person or HR can take a document off a leave request")
    if leave and leave.get("status") != "pending":
        raise HTTPException(status_code=400, detail="The documents of a decided leave request are kept")
    await db[FILES].update_one({"file_id": file_id}, {"$set": {"removed_at": _now(), "removed_by": me}})
    return {"removed": True}


@router.get("/files/{file_id}")
async def open_file(file_id: str, request: Request):
    f, _ = await _visible(file_id, _actor(request))
    res = await run_in_threadpool(object_storage.get_object, f["path"])
    if not res:
        raise HTTPException(status_code=404, detail="File is not available in storage")
    safe = "".join(c if c.isalnum() or c in "._- " else "_" for c in f.get("name") or "document")
    return Response(content=res[0], media_type=f.get("content_type") or "application/octet-stream",
                    headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff", "Content-Disposition": f'inline; filename="{safe}"'})
