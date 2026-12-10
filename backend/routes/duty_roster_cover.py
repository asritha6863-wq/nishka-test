"""pt.535 — Emergencies on an approved duty roster: the manager marks someone absent (with a reason type) and arranges cover —
names one colleague, lets free colleagues volunteer and picks one, or gives the shift to the first to accept. Medical absences
and sick leave need a sick-note photo within 48 h; without it HR is told and the day turns unpaid (HR can restore it)."""
import logging
import mimetypes
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from database import db
from helpers.branch_scope import normalize_branch
from routes import duty_roster as R

router = APIRouter(prefix="/api/duty-roster", tags=["duty-roster"])
logger = logging.getLogger(__name__)

COVER_TYPES = ("medical", "family_emergency", "approved_leave")
MODES = ("volunteers", "first", "pick")
COVERS, SICK = "duty_roster_covers", "duty_sick_notes"
SICK_DUE_HOURS = 48
OPEN = ("open", "asked")


async def by_type(since: str, branches: Optional[List[str]] = None) -> List[dict]:
    q: dict = {"at": {"$gte": since}}
    if branches is not None:
        q["branch"] = {"$in": branches}
    counts: Dict[str, int] = {}
    async for x in db[R.HISTORY].find(q, {"_id": 0, "reason_type": 1, "kind": 1}):
        t = R.history_type(x)
        counts[t] = counts.get(t, 0) + 1
    return [{"type": t, "label": R.REASON_TYPES[t], "changes": n} for t, n in sorted(counts.items(), key=lambda kv: -kv[1])]


# ───────────────────────── sick notes ─────────────────────────
def _note_days(n: dict) -> List[str]:
    a, b = R._d(n["date"]), R._d(n.get("date_to") or n["date"])
    return [(a + timedelta(days=i)).isoformat() for i in range(min((b - a).days + 1, 31))]


async def request_sick_note(eid: str, branch: str, day: str, source: str, date_to: Optional[str] = None, leave_id: Optional[str] = None, file: Optional[dict] = None) -> Optional[dict]:
    """`file` (pt.634) = the medical certificate attached to the leave request: the note is there from the start, nobody is asked."""
    q: dict = {"leave_id": leave_id} if leave_id else {"employee_id": eid, "date": day}
    if await db[SICK].find_one({**q, "status": {"$ne": "cancelled"}}, {"_id": 1}):
        return None
    u = await R._user(eid)
    now = datetime.now(timezone.utc)
    doc = {"note_id": f"SN-{uuid.uuid4().hex[:8].upper()}", "employee_id": eid, "name": u.get("name"), "branch": normalize_branch(branch or u.get("branch_id") or ""),
           "date": day, "date_to": date_to or day, "leave_id": leave_id, "source": source, "status": "awaiting", "requested_at": now.isoformat(),
           "due_at": (now + timedelta(hours=SICK_DUE_HOURS)).isoformat(), "file": None, "unpaid_marked": False, "pay_restored": False}
    if file:
        doc.update({"status": "uploaded", "file": file, "uploaded_at": now.isoformat(), "late": False})
        await db[SICK].insert_one(dict(doc))
        await _set_pay(doc, "SL", "Medical certificate attached to the leave request")
        return doc
    await db[SICK].insert_one(dict(doc))
    days = R._nice(day) + (f" – {R._nice(date_to)}" if date_to and date_to != day else "")
    await R._notify(eid, "Sick note needed", f"Get well soon. Please upload a photo of your sick note for {days} in the app → My Duty within {SICK_DUE_HOURS} hours, otherwise the day is unpaid.", "duty_sick_note")
    return doc


async def cancel_for_leave(leave_id: str) -> int:
    """The sick leave was rejected / withdrawn: no note needed any more, any unpaid mark from the rule is taken back."""
    n_done = 0
    async for n in db[SICK].find({"leave_id": leave_id, "status": {"$ne": "cancelled"}}, {"_id": 0}):
        await _set_pay(n, "", "")
        await db[SICK].update_one({"note_id": n["note_id"]}, {"$set": {"status": "cancelled", "cancelled_at": R._now()}})
        n_done += 1
    return n_done


async def _set_pay(n: dict, code: str, note: str) -> int:
    """Write the sick-note result on the Monthly Attendance Sheet: UL = unpaid, SL = paid sick, '' = back to automatic.
    Days HR changed by hand and locked months are left alone; approved sick leave already counts as paid."""
    from routes import attendance_sheet as AS
    days = _note_days(n)
    leave = (await R._leave_days([n["employee_id"]], days)).get(n["employee_id"], set())
    done = 0
    for d in days:
        if (await AS._lock(d[:7])).get("locked"):
            continue
        key = {"employee_id": n["employee_id"], "date": d}
        cur = await db[AS.EDITS].find_one(key, {"_id": 0, "source": 1, "code": 1})
        if cur and cur.get("source") != "sick_note":
            continue
        want = "" if (code == "SL" and d in leave) else code
        if want:
            hist = {"from": (cur or {}).get("code"), "to": want, "note": note, "by": {"employee_id": "system", "name": "Sick-note rule"}, "at": R._now()}
            await db[AS.EDITS].update_one(key, {"$set": {"code": want, "note": note, "by": "system", "by_name": "Sick-note rule", "at": R._now(), "source": "sick_note", "note_id": n["note_id"]},
                                                "$push": {"history": hist}}, upsert=True)
            done += 1
        elif cur:
            await db[AS.EDITS].delete_one(key)
            done += 1
    return done


def _note_can(n: dict, r: dict) -> dict:
    mine = n["employee_id"] == r["employee_id"]
    staff = R._can_plan(r, n["branch"]) or R._can_approve(r, n["branch"])
    hr = r["is_hr"] or r["is_owner"]
    return {"upload": (mine or staff) and n["status"] in ("awaiting", "overdue"), "view": bool(n.get("file")) and (mine or staff or r["view_all"]),
            "restore_pay": hr and bool(n.get("unpaid_marked")) and not n.get("pay_restored") and n["status"] != "cancelled"}


async def _notes_decorated(q: dict, r: dict, limit: int = 40) -> List[dict]:
    rows = await db[SICK].find(q, {"_id": 0}).sort("requested_at", -1).limit(max(1, min(limit, 200))).to_list(None)
    for n in rows:
        n["can"] = _note_can(n, r)
    return rows


@router.get("/sick-notes")
async def list_sick_notes(employee_id: str = Query(...), scope: str = "mine", status: Optional[str] = None, limit: int = 40):
    r = await R.role_of(employee_id)
    q: dict = {}
    if scope == "manage":
        if not r["view_all"]:
            stores = sorted(set(r["maker_stores"]) | set(r["approver_stores"]))
            if not stores:
                raise HTTPException(403, "Only store managers, Store Directors, HR and the owner")
            q["branch"] = {"$in": stores}
    else:
        q["employee_id"] = employee_id
    if status == "open":
        q["status"] = {"$in": ["awaiting", "overdue"]}
    elif status:
        q["status"] = status
    else:
        q["status"] = {"$ne": "cancelled"}
    return {"notes": await _notes_decorated(q, r, limit), "due_hours": SICK_DUE_HOURS}


@router.post("/sick-notes/{note_id}/upload")
async def upload_sick_note(note_id: str, employee_id: str = Query(...), file: UploadFile = File(...)):
    from fastapi.concurrency import run_in_threadpool
    from helpers import object_storage
    r = await R.role_of(employee_id)
    n = await db[SICK].find_one({"note_id": note_id}, {"_id": 0})
    if not n:
        raise HTTPException(404, "Sick note request not found")
    if not _note_can(n, r)["upload"]:
        raise HTTPException(403 if n["status"] in ("awaiting", "overdue") else 400, "Only the person (or their store manager) can upload this sick note" if n["status"] in ("awaiting", "overdue") else "This sick note is already " + n["status"])
    name = file.filename or "sick-note.jpg"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "jpg"
    if ext not in ("jpg", "jpeg", "png", "webp", "heic", "heif", "pdf"):
        raise HTTPException(400, "Please upload a photo (jpg, png, webp, heic) or a PDF")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file")
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "File is larger than 10 MB")
    ctype = file.content_type or mimetypes.guess_type(name)[0] or "image/jpeg"
    path = f"{object_storage.APP_NAME}/sick-notes/{n['employee_id']}/{note_id}-{uuid.uuid4().hex[:6]}.{ext}"
    stored = await run_in_threadpool(object_storage.put_object, path, data, ctype)
    if not stored:
        raise HTTPException(503, "File storage is unavailable right now — please try again shortly")
    meta = {"path": stored.get("path") or path, "content_type": ctype, "name": name[:120], "size": len(data), "at": R._now(), "by": employee_id}
    late = await _mark_uploaded(n, meta, employee_id)
    try:   # pt.634 — the note of a sick-leave request is that request's medical certificate too
        from routes.leave_documents import add_from_sick_note
        await add_from_sick_note(n, meta, employee_id)
    except Exception as e:  # noqa: BLE001
        logger.warning("[sick-note] leave document link failed: %s", e)
    return {"status": "uploaded", "late": late}


async def _mark_uploaded(n: dict, meta: dict, by: str) -> bool:
    """The note is there: paid sick day again (unless it came after the 48 h), the store manager (late: HR too) is told. → late"""
    late = n["status"] == "overdue"
    await db[SICK].update_one({"note_id": n["note_id"]}, {"$set": {"status": "uploaded", "file": meta, "uploaded_at": R._now(), "late": late}})
    if not late:
        await _set_pay(n, "SL", "Sick note uploaded")
    s = await R.get_settings()
    hr = set(s.get("hr_approvers") or R.DEFAULT_HR)
    tell = (set(await R._store_makers(n["branch"], s)) | hr) if late else set(await R._store_makers(n["branch"], s))
    for m in sorted(tell - {by}):
        await R._notify(m, "Sick note uploaded", f"{n.get('name')} ({n['branch']}) uploaded the sick note for {R._nice(n['date'])}"
                        + (" — after the 48 h deadline. The day is still unpaid: HR can restore it in the app → Duty Roster → Approvals." if late else "."), "duty_sick_note", wa=False)
    return late


async def uploaded_with_leave(leave_id: str, meta: dict, by: str) -> bool:
    """pt.634 — the medical certificate was added to the sick-leave request: its open sick-note request is answered."""
    n = await db[SICK].find_one({"leave_id": leave_id, "status": {"$in": ["awaiting", "overdue"]}}, {"_id": 0})
    if not n:
        return False
    R._TEST_SCOPE.set(bool((await R._user(n["employee_id"])).get("is_test_account")))   # a QA account's note never reaches real managers
    await _mark_uploaded(n, meta, by)
    return True


@router.get("/sick-notes/{note_id}/file")
async def sick_note_file(note_id: str, employee_id: str = Query(...)):
    from fastapi.concurrency import run_in_threadpool
    from fastapi.responses import Response
    from helpers import object_storage
    r = await R.role_of(employee_id)
    n = await db[SICK].find_one({"note_id": note_id}, {"_id": 0})
    if not n or not n.get("file"):
        raise HTTPException(404, "No sick note uploaded")
    if not _note_can(n, r)["view"]:
        raise HTTPException(403, "Not allowed")
    res = await run_in_threadpool(object_storage.get_object, n["file"]["path"])
    if not res:
        raise HTTPException(404, "File is not available in storage")
    content, ctype = res
    return Response(content=content, media_type=n["file"].get("content_type") or ctype, headers={"Cache-Control": "private, max-age=300"})


class RestoreIn(BaseModel):
    employee_id: str
    reason: Optional[str] = ""


@router.post("/sick-notes/{note_id}/restore-pay")
async def restore_pay(note_id: str, body: RestoreIn):
    """HR / owner: the day(s) marked unpaid by the 48 h rule become paid sick leave again (e.g. the note came in late)."""
    r = await R.role_of(body.employee_id)
    n = await db[SICK].find_one({"note_id": note_id}, {"_id": 0})
    if not n:
        raise HTTPException(404, "Sick note request not found")
    if not (r["is_hr"] or r["is_owner"]):
        raise HTTPException(403, "Only HR or the owner can restore pay")
    if not _note_can(n, r)["restore_pay"]:
        raise HTTPException(400, "Nothing to restore — the day was not marked unpaid")
    days = await _set_pay(n, "SL", f"Pay restored by {r['name']}" + (f": {body.reason.strip()}" if (body.reason or "").strip() else ""))
    await db[SICK].update_one({"note_id": note_id}, {"$set": {"pay_restored": True, "restored_by": body.employee_id, "restored_by_name": r["name"], "restored_at": R._now(), "restore_reason": (body.reason or "").strip()}})
    await R._notify(n["employee_id"], "Sick day paid", f"HR restored pay for {R._nice(n['date'])} (sick note).", "duty_sick_note", wa=False)
    return {"restored": True, "days": days}


async def sick_note_housekeeping(now: Optional[datetime] = None, only_ids: Optional[List[str]] = None) -> dict:
    """24 h: one reminder · 48 h: overdue → the day(s) turn unpaid on the attendance sheet, HR + the store manager are told.
    `only_ids` limits the run to those employees (tests on the shared live database)."""
    now = now or datetime.now(timezone.utc)
    s = await R.get_settings()
    out = {"reminded": 0, "overdue": 0}
    who = {"employee_id": {"$in": only_ids}} if only_ids is not None else {}
    async for n in db[SICK].find({"status": "awaiting", **who}, {"_id": 0}):
        try:
            due, asked = datetime.fromisoformat(n["due_at"]), datetime.fromisoformat(n["requested_at"])
        except (KeyError, ValueError):
            continue
        if now >= due:
            res = await db[SICK].update_one({"note_id": n["note_id"], "status": "awaiting"}, {"$set": {"status": "overdue", "overdue_at": now.isoformat(), "unpaid_marked": True}})
            if not res.modified_count:
                continue
            await _set_pay(n, "UL", f"Sick note not uploaded within {SICK_DUE_HOURS} h")
            days = R._nice(n["date"]) + (f" – {R._nice(n['date_to'])}" if n.get("date_to") and n["date_to"] != n["date"] else "")
            for m in sorted(set(s.get("hr_approvers") or R.DEFAULT_HR) | set(await R._store_makers(n["branch"], s))):
                await R._notify(m, "Sick note missing — day unpaid", f"{n.get('name')} ({n['branch']}) did not upload the sick note for {days} within {SICK_DUE_HOURS} h. "
                                "The day is marked unpaid on the attendance sheet — HR can restore it if the note comes in.", "duty_sick_note")
            await R._notify(n["employee_id"], "Sick note missing", f"No sick note for {days} after {SICK_DUE_HOURS} h — the day is unpaid. Upload it in My Duty and ask HR to restore it.", "duty_sick_note")
            out["overdue"] += 1
        elif now - asked >= timedelta(hours=24) and not n.get("reminded_at"):
            await db[SICK].update_one({"note_id": n["note_id"]}, {"$set": {"reminded_at": now.isoformat()}})
            await R._notify(n["employee_id"], "Reminder — sick note", f"Please upload your sick note for {R._nice(n['date'])} (app → My Duty). {max(1, int((due - now).total_seconds() // 3600))} h left.", "duty_sick_note", wa=False)
            out["reminded"] += 1
    today = R._uae_today().isoformat()
    res = await db[COVERS].update_many({"status": {"$in": list(OPEN)}, "date": {"$lt": today}, **({"absent_id": {"$in": only_ids}} if only_ids is not None else {})},
                                       {"$set": {"status": "expired", "expired_at": R._now()}})
    out["covers_expired"] = res.modified_count
    return out


# ───────────────────────── emergency cover ─────────────────────────
class CoverIn(BaseModel):
    employee_id: str
    absent_id: str
    date: str
    reason_type: str
    note: Optional[str] = ""
    mode: str = "volunteers"  # volunteers = free colleagues say "I can", the manager picks · first = first to accept gets it · pick = one named colleague
    cover_id: Optional[str] = None


class CoverActIn(BaseModel):
    employee_id: str
    reason: Optional[str] = ""
    cover_id: Optional[str] = None


async def _published(branch: str, day: str) -> Optional[dict]:
    """The approved week covering the day — QA accounts only ever touch QA-made rosters and real people only real ones."""
    return await db[R.ROSTERS].find_one({"branch": branch, "status": "published", "date_from": {"$lte": day}, "date_to": {"$gte": day}, **await R._scope_q()}, {"_id": 0})


async def _duty_to_cover(roster: dict, eid: str, day: str) -> str:
    """The shift the absent person had: their cell, or — if it already says LEAVE — what it was before."""
    code = ((roster.get("entries") or {}).get(eid) or {}).get(day) or ""
    if code and code not in (R.OFF, R.LEAVE):
        return code
    if code == R.LEAVE:
        h = await db[R.HISTORY].find_one({"roster_id": roster["roster_id"], "employee_id": eid, "date": day, "to_code": R.LEAVE}, {"_id": 0, "from_code": 1}, sort=[("at", -1)])
        frm = (h or {}).get("from_code") or ""
        if frm and frm not in (R.OFF, R.LEAVE):
            return frm
    return ""


async def _candidates(roster: dict, day: str, exclude: set) -> List[dict]:
    """Colleagues free that day: weekly off or nothing planned, and not on approved leave."""
    staff = [x for x in await R._staff(roster["branch"]) if x["employee_id"] not in exclude]
    if R._TEST_SCOPE.get():  # a QA actor's store list holds everyone — only QA colleagues may be offered a shift
        tids = {u["employee_id"] async for u in db.users.find({"is_test_account": True}, {"_id": 0, "employee_id": 1})}
        staff = [x for x in staff if x["employee_id"] in tids]
    leave = await R._leave_days([x["employee_id"] for x in staff], [day]) if staff else {}
    out = []
    for x in staff:
        eid = x["employee_id"]
        code = ((roster.get("entries") or {}).get(eid) or {}).get(day) or ""
        if eid in leave or code not in ("", R.OFF):
            continue
        out.append({"employee_id": eid, "name": x.get("name"), "designation": x.get("designation"), "code": code,
                    "weekly_off_day": bool(x.get("weekly_off")) and R.DOW[R._d(day).weekday()] == x.get("weekly_off")})
    return out


def _manager_of(r: dict, branch: str) -> bool:
    return R._can_plan(r, branch) or R._can_approve(r, branch)


async def _absent_branch(r: dict, absent_id: str) -> tuple:
    u = await R._user(absent_id)
    if not u:
        raise HTTPException(404, "Unknown employee")
    branch = normalize_branch(u.get("branch_id") or "")
    if not _manager_of(r, branch):
        raise HTTPException(403, "Only the store manager, Store Director, HR or the owner can arrange cover")
    return u, branch


@router.get("/covers/candidates")
async def cover_candidates(employee_id: str = Query(...), absent_id: str = Query(...), date: str = Query(...)):
    r = await R.role_of(employee_id)
    _u, branch = await _absent_branch(r, absent_id)
    roster = await _published(branch, date)
    if not roster:
        raise HTTPException(400, f"No approved roster covers {R._nice(date)}")
    shifts = {x["shift_id"]: x for x in await R._shifts()}
    code = await _duty_to_cover(roster, absent_id, date)
    return {"branch": branch, "date": date, "shift_code": code, "shift_label": R._code_label(code, shifts) if code else "",
            "candidates": await _candidates(roster, date, {absent_id}), "reason_types": [{"type": t, "label": R.REASON_TYPES[t]} for t in COVER_TYPES]}


def _cover_can(cv: dict, r: dict) -> dict:
    eid, mgr = r["employee_id"], _manager_of(r, cv["branch"])
    offered = eid in (cv.get("offered_to") or []) and eid not in (cv.get("declined_by") or [])
    volunteered = eid in {v["employee_id"] for v in cv.get("volunteers") or []}
    answer = (cv["status"] == "open" and offered and not volunteered) or (cv["status"] == "asked" and eid == cv.get("cover_id"))
    return {"accept": answer, "decline": answer, "choose": cv["status"] == "open" and cv["mode"] == "volunteers" and mgr and bool(cv.get("volunteers")),
            "cancel": cv["status"] in (*OPEN, "declined") and mgr, "volunteered": volunteered}


async def _decorate(rows: List[dict], r: dict) -> List[dict]:
    shifts = {x["shift_id"]: x for x in await R._shifts()}
    for cv in rows:
        cv["can"] = _cover_can(cv, r)
        cv["shift_label"] = R._code_label(cv.get("shift_code") or "", shifts)
        cv["reason_label"] = R.REASON_TYPES.get(cv.get("reason_type") or "", "")
    return rows


@router.post("/covers")
async def create_cover(body: CoverIn):
    r = await R.role_of(body.employee_id)
    u, branch = await _absent_branch(r, body.absent_id)
    rt = R._reason_type(body.reason_type)
    if rt not in COVER_TYPES:
        raise HTTPException(400, "Pick the reason: Medical, Family emergency or Approved leave")
    try:
        day = R._d(body.date).isoformat()
    except ValueError:
        raise HTTPException(400, "Date must be YYYY-MM-DD")
    if day < R._uae_today().isoformat():
        raise HTTPException(400, "Past days cannot be covered")
    roster = await _published(branch, day)
    if not roster:
        raise HTTPException(400, f"No approved roster covers {R._nice(day)}")
    code = await _duty_to_cover(roster, body.absent_id, day)
    if not code:
        raise HTTPException(400, f"{u.get('name')} has no shift on {R._nice(day)} — nothing to cover")
    if await db[COVERS].find_one({"absent_id": body.absent_id, "date": day, "status": {"$in": list(OPEN)}}, {"_id": 1}):
        raise HTTPException(409, f"Cover for {u.get('name')} on {R._nice(day)} is already being arranged")
    cands = await _candidates(roster, day, {body.absent_id})
    mode = body.mode if body.mode in MODES else "volunteers"
    if mode == "pick":
        if not body.cover_id or body.cover_id not in {c["employee_id"] for c in cands}:
            raise HTTPException(400, "Pick a colleague who is free that day")
        offered = [body.cover_id]
    else:
        if not cands:
            raise HTTPException(400, f"Nobody is free on {R._nice(day)} — ask a colleague on another shift to swap instead")
        offered = [c["employee_id"] for c in cands]
    note = (body.note or "").strip()[:300]
    entries = roster.get("entries") or {}
    row = entries.setdefault(body.absent_id, {})
    if row.get(day) != R.LEAVE:  # the absence applies at once — the person is not coming
        frm = row.get(day) or ""
        row[day] = R.LEAVE
        await db[R.HISTORY].insert_one({"branch": branch, "roster_id": roster["roster_id"], "change_id": "ABSENCE", "employee_id": body.absent_id, "name": u.get("name"), "date": day,
                                        "from_code": frm, "to_code": R.LEAVE, "reason": R.REASON_TYPES[rt] + (f": {note}" if note else ""), "reason_type": rt, "kind": "absence",
                                        "requested_by": body.employee_id, "requested_by_name": r["name"], "approved_by": body.employee_id, "approved_by_name": r["name"], "at": R._now()})
        await db[R.ROSTERS].update_one({"roster_id": roster["roster_id"]}, R._rev_update(roster, [(body.absent_id, day, R.LEAVE)], {"entries": entries, "updated_at": R._now()}, inc=1))
    shifts = {x["shift_id"]: x for x in await R._shifts()}
    label = R._code_label(code, shifts)
    cv = {"cover_ref": f"DRV-{uuid.uuid4().hex[:8].upper()}", "branch": branch, "roster_id": roster["roster_id"], "date": day, "absent_id": body.absent_id, "absent_name": u.get("name"),
          "shift_code": code, "reason_type": rt, "note": note, "mode": mode, "cover_id": body.cover_id if mode == "pick" else None, "offered_to": offered, "declined_by": [],
          "volunteers": [], "accepted_by": None, "status": "asked" if mode == "pick" else "open", "requested_by": body.employee_id, "requested_by_name": r["name"],
          "requested_at": R._now(), "trail": [{"step": "requested", "by": body.employee_id, "name": r["name"], "at": R._now(), "mode": mode}]}
    await db[COVERS].insert_one(dict(cv))
    ask = f"{r['name']} asks: can you cover {u.get('name')}'s {label} on {R._nice(day)} at {branch} ({R.REASON_TYPES[rt].lower()})?"
    tail = {"pick": " Accept or decline in the app → My Duty.", "first": " First to accept gets it — answer in the app → My Duty.",
            "volunteers": " Tap 'I can cover' in the app → My Duty; the manager picks one."}[mode]
    for eid in offered:
        await R._notify(eid, "Please cover a shift" if mode == "pick" else "Can you cover a shift?", ask + tail, "duty_cover")
    if rt == "medical":
        await request_sick_note(body.absent_id, branch, day, cv["cover_ref"])
    s = await R.get_settings()
    for d in await R._approver_ids(branch, s):
        if d != body.employee_id:
            await R._notify(d, "Emergency cover at your store", f"{branch} {R._nice(day)}: {u.get('name')} absent ({R.REASON_TYPES[rt]}) — {r['name']} is arranging cover.", "duty_cover", wa=False)
    return (await _decorate([cv], r))[0]


@router.get("/covers")
async def list_covers(employee_id: str = Query(...), scope: str = "mine", status: Optional[str] = None, roster_id: Optional[str] = None, limit: int = 40):
    r = await R.role_of(employee_id)
    q: dict = {}
    if scope == "manage":
        if not r["view_all"]:
            stores = sorted(set(r["maker_stores"]) | set(r["approver_stores"]))
            if not stores:
                raise HTTPException(403, "Only store managers, Store Directors, HR and the owner")
            q["branch"] = {"$in": stores}
    else:
        q["$or"] = [{"offered_to": employee_id}, {"accepted_by": employee_id}]
    if roster_id:
        q["roster_id"] = roster_id
    if status == "open":
        q["status"] = {"$in": list(OPEN)}
    elif status:
        q["status"] = status
    rows = await db[COVERS].find(q, {"_id": 0}).sort("requested_at", -1).limit(max(1, min(limit, 100))).to_list(None)
    return {"covers": await _decorate(rows, r)}


async def _cover_or_404(ref: str) -> dict:
    cv = await db[COVERS].find_one({"cover_ref": ref}, {"_id": 0})
    if not cv:
        raise HTTPException(404, "Cover request not found")
    return cv


async def _apply_cover(cv: dict, who: str, by: str, by_name: str) -> None:
    roster = await _published(cv["branch"], cv["date"])
    if not roster:
        raise HTTPException(409, "The roster for that day is no longer approved")
    entries = roster.get("entries") or {}
    row = entries.setdefault(who, {})
    frm = row.get(cv["date"]) or ""
    if frm not in ("", R.OFF):
        raise HTTPException(409, "That colleague already has a duty that day")
    row[cv["date"]] = cv["shift_code"]
    u = await R._user(who)
    await db[R.HISTORY].insert_one({"branch": cv["branch"], "roster_id": roster["roster_id"], "change_id": cv["cover_ref"], "employee_id": who, "name": u.get("name"), "date": cv["date"],
                                    "from_code": frm, "to_code": cv["shift_code"], "reason": f"Covering {cv['absent_name']} — {R.REASON_TYPES.get(cv['reason_type'], '')}",
                                    "reason_type": cv["reason_type"], "kind": "cover", "requested_by": cv["requested_by"], "requested_by_name": cv.get("requested_by_name"),
                                    "approved_by": by, "approved_by_name": by_name, "at": R._now()})
    await db[R.ROSTERS].update_one({"roster_id": roster["roster_id"]}, R._rev_update(roster, [(who, cv["date"], cv["shift_code"])], {"entries": entries, "updated_at": R._now()}, inc=1))
    roster["entries"] = entries
    await R._announce(roster, changed_only={who}, headline="Duty roster changed (you are covering a shift)")
    await db[COVERS].update_one({"cover_ref": cv["cover_ref"]}, {"$set": {"status": "covered", "accepted_by": who, "accepted_by_name": u.get("name"), "covered_at": R._now()},
                                                                 "$push": {"trail": {"step": "covered", "by": by, "name": by_name, "at": R._now(), "cover": who}}})
    for eid in cv.get("offered_to") or []:
        if eid != who and eid not in (cv.get("declined_by") or []):
            await R._notify(eid, "Shift covered — thank you", f"{u.get('name')} is covering {cv['absent_name']} on {R._nice(cv['date'])}. Nothing needed from you.", "duty_cover", wa=False)


@router.post("/covers/{ref}/accept")
async def accept_cover(ref: str, body: CoverActIn):
    """pick → applies at once · first → the first to accept gets it · volunteers → 'I can cover', the manager picks."""
    cv = await _cover_or_404(ref)
    r = await R.role_of(body.employee_id)
    if not _cover_can(cv, r)["accept"]:
        if cv["status"] not in OPEN:
            raise HTTPException(400, "This cover is already " + cv["status"])
        raise HTTPException(403, "This cover is not waiting for you")
    if cv["mode"] == "volunteers":
        await db[COVERS].update_one({"cover_ref": ref, "status": "open"}, {"$push": {"volunteers": {"employee_id": body.employee_id, "name": r["name"], "at": R._now()},
                                                                                     "trail": {"step": "volunteered", "by": body.employee_id, "name": r["name"], "at": R._now()}}})
        s = await R.get_settings()
        for m in sorted({cv["requested_by"]} | set(await R._store_makers(cv["branch"], s))):
            if m != body.employee_id:
                await R._notify(m, "Colleague can cover — please pick", f"{r['name']} can cover {cv['absent_name']} on {R._nice(cv['date'])}. Pick who covers in the app → Duty Roster → Approvals.", "duty_cover")
        return {"status": "open", "volunteered": True}
    if cv["mode"] == "first":
        res = await db[COVERS].update_one({"cover_ref": ref, "status": "open"}, {"$set": {"status": "covering", "accepted_by": body.employee_id}})
        if not res.modified_count:
            raise HTTPException(409, "Someone else accepted first — thank you")
        try:
            await _apply_cover(cv, body.employee_id, body.employee_id, r["name"])
        except HTTPException:
            await db[COVERS].update_one({"cover_ref": ref}, {"$set": {"status": "open", "accepted_by": None}})
            raise
    else:
        await _apply_cover(cv, body.employee_id, cv["requested_by"], cv.get("requested_by_name") or "")
    await R._notify(cv["requested_by"], "Shift covered", f"{r['name']} is covering {cv['absent_name']} on {R._nice(cv['date'])} — roster updated.", "duty_cover", wa=False)
    return {"status": "covered"}


@router.post("/covers/{ref}/choose")
async def choose_cover(ref: str, body: CoverActIn):
    cv = await _cover_or_404(ref)
    r = await R.role_of(body.employee_id)
    if not _cover_can(cv, r)["choose"]:
        if cv["status"] != "open" or cv["mode"] != "volunteers":
            raise HTTPException(400, "This cover is already " + cv["status"] if cv["status"] != "open" else "Only covers offered to volunteers are picked by the manager")
        if not _manager_of(r, cv["branch"]):
            raise HTTPException(403, "Only the store manager / Store Director picks who covers")
        raise HTTPException(400, "No colleague has volunteered yet")
    if body.cover_id not in {v["employee_id"] for v in cv.get("volunteers") or []}:
        raise HTTPException(400, "Pick one of the colleagues who said they can cover")
    res = await db[COVERS].update_one({"cover_ref": ref, "status": "open"}, {"$set": {"status": "covering"}})
    if not res.modified_count:
        raise HTTPException(409, "This cover was just decided by someone else")
    try:
        await _apply_cover(cv, body.cover_id, body.employee_id, r["name"])
    except HTTPException:
        await db[COVERS].update_one({"cover_ref": ref}, {"$set": {"status": "open"}})
        raise
    for v in cv.get("volunteers") or []:
        if v["employee_id"] != body.cover_id:
            await R._notify(v["employee_id"], "Cover arranged — thank you", f"{R._nice(cv['date'])}: someone else is covering {cv['absent_name']}. Thanks for offering.", "duty_cover", wa=False)
    return {"status": "covered", "cover_id": body.cover_id}


@router.post("/covers/{ref}/decline")
async def decline_cover(ref: str, body: CoverActIn):
    cv = await _cover_or_404(ref)
    r = await R.role_of(body.employee_id)
    if not _cover_can(cv, r)["decline"]:
        raise HTTPException(403, "This cover is not waiting for you")
    declined = sorted(set(cv.get("declined_by") or []) | {body.employee_id})
    patch: dict = {"declined_by": declined}
    if cv["mode"] == "pick" or (set(cv.get("offered_to") or []) <= set(declined) and not cv.get("volunteers")):
        patch["status"] = "declined"
    await db[COVERS].update_one({"cover_ref": ref}, {"$set": patch, "$push": {"trail": {"step": "declined", "by": body.employee_id, "name": r["name"], "at": R._now(), "reason": (body.reason or "").strip()}}})
    if "status" in patch:
        await R._notify(cv["requested_by"], "Cover declined", f"{'Everyone asked' if cv['mode'] != 'pick' else r['name']} declined covering {cv['absent_name']} on {R._nice(cv['date'])}"
                        + (f" ({body.reason.strip()})" if (body.reason or "").strip() else "") + ". Open the roster → Emergency cover to ask someone else.", "duty_cover")
    return {"status": patch.get("status", cv["status"])}


@router.post("/covers/{ref}/cancel")
async def cancel_cover(ref: str, body: CoverActIn):
    cv = await _cover_or_404(ref)
    r = await R.role_of(body.employee_id)
    if not _cover_can(cv, r)["cancel"]:
        raise HTTPException(403, "Only the store manager / Store Director can cancel")
    await db[COVERS].update_one({"cover_ref": ref}, {"$set": {"status": "cancelled", "cancelled_at": R._now()}, "$push": {"trail": {"step": "cancelled", "by": body.employee_id, "name": r["name"], "at": R._now()}}})
    for eid in cv.get("offered_to") or []:
        if eid not in (cv.get("declined_by") or []):
            await R._notify(eid, "Cover no longer needed", f"{cv['absent_name']}'s shift on {R._nice(cv['date'])} no longer needs cover.", "duty_cover", wa=False)
    return {"status": "cancelled"}


async def inbox_items(r: dict) -> dict:
    """Approvals inbox: covers where colleagues volunteered (manager picks) · sick notes HR has to look at."""
    q: dict = {"status": "open", "mode": "volunteers", "volunteers.0": {"$exists": True}}
    if not r["view_all"]:
        q["branch"] = {"$in": sorted(set(r["maker_stores"]) | set(r["approver_stores"]))}
    covers = await _decorate(await db[COVERS].find(q, {"_id": 0}).sort("date", 1).to_list(50), r)
    notes: List[dict] = []
    if r["is_hr"] or r["is_owner"]:
        notes = await _notes_decorated({"unpaid_marked": True, "pay_restored": {"$ne": True}, "status": {"$in": ["overdue", "uploaded"]}}, r, 50)
    return {"covers": [c for c in covers if c["can"]["choose"]], "sick_notes": notes}
