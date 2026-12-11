# ruff: noqa: E501
"""pt.636 — travel dates on leave tickets. The ticket uploaded for an annual leave (and the return ticket HR asked for) is read by the
document reader — dates only — and the Leave Documents report warns HR when the travel falls outside the leave: departure more than
one day before the leave starts or after it ends, return more than one day after it ends or before it starts. HR can correct a wrong
reading or have the ticket read again. It is a warning for HR only: nothing is blocked and the employee is not told."""
import asyncio
import io
import json
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from database import db
from helpers import object_storage
from helpers.date_fmt import fmt_ddmmyyyy
from routes import leave_documents as LD

router = APIRouter(prefix="/api/leave", tags=["leave-ticket-check"])
logger = logging.getLogger(__name__)
GRACE_DAYS, MIN_BYTES, MAX_PAGES, STALE_MIN, BACKFILL = 1, 3000, 3, 10, 6
SYSTEM = "You read airline, bus and train tickets, e-tickets, itineraries and boarding passes for an HR team. You answer with one JSON object and nothing else."
PROMPT = ('Read this travel document and return JSON: {"is_travel_document": true or false, "passenger": "<name or null>", "route": "<e.g. DXB → COK → DXB, or null>", '
          '"departure_date": "YYYY-MM-DD or null", "return_date": "YYYY-MM-DD or null", "dates": ["YYYY-MM-DD"]}. '
          "departure_date = the date of the first (outbound) journey. return_date = the date of the last journey back; null on a one-way ticket. "
          "dates = every journey date printed, in order. Use travel dates only — never the booking, issue or payment date. "
          "Dates on tickets are day-first (05 AUG 2031, 05/08/2031). When no travel date can be read, use null and an empty list.")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BG: set = set()
_GATE = asyncio.Semaphore(2)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _day(v) -> Optional[str]:
    s = str(v or "").strip()[:10]
    if not _DAY.match(s):
        return None
    try:
        date.fromisoformat(s)
    except ValueError:
        return None
    return s


def wants(leave_type: Optional[str], f: dict) -> bool:
    """The files that carry travel dates: the ticket of an annual leave and any return ticket HR asked for."""
    return f.get("kind") == LD.RT or (str(leave_type) == "annual" and f.get("source") != "sick_note")


def needs_read(f: dict) -> bool:
    t = f.get("travel")
    if not t:
        return True
    stale = (datetime.now(timezone.utc) - timedelta(minutes=STALE_MIN)).isoformat()
    return t.get("state") == "reading" and str(t.get("at") or "") < stale


def _pages(data: bytes, ctype: str) -> List[bytes]:
    """The pages to show the reader: a PDF's first pages as pictures, a photo scaled down. [] = nothing readable."""
    if ctype == "application/pdf":
        import fitz
        with fitz.open(stream=data, filetype="pdf") as doc:
            return [doc[i].get_pixmap(dpi=130).tobytes("png") for i in range(min(len(doc), MAX_PAGES))]
    if len(data) < MIN_BYTES:
        return []
    from PIL import Image
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((1800, 1800))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return [buf.getvalue()]


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


async def read_file(file_id: str, force: bool = False) -> dict:
    """Read the travel dates of one stored ticket and keep them on the file (once; `force` = read again). Returns the travel block."""
    q: dict = {"file_id": file_id, "removed_at": None}
    if not force:
        stale = (datetime.now(timezone.utc) - timedelta(minutes=STALE_MIN)).isoformat()
        q["$or"] = [{"travel": {"$exists": False}}, {"travel.state": "reading", "travel.at": {"$lt": stale}}]
    f = await db[LD.FILES].find_one_and_update(q, {"$set": {"travel": {"state": "reading", "at": _now()}}}, projection={"_id": 0})
    if not f:
        return (await db[LD.FILES].find_one({"file_id": file_id}, {"_id": 0, "travel": 1}) or {}).get("travel") or {}
    travel = {"state": "unread", "departure": None, "return": None, "read_at": _now(), "by": "ai"}
    try:
        res = await run_in_threadpool(object_storage.get_object, f["path"])
        try:
            pages = await run_in_threadpool(_pages, res[0], f.get("content_type") or "") if res else []
        except Exception as e:  # noqa: BLE001 — not a readable photo / PDF
            pages, travel["note"] = [], f"This file could not be opened as a photo or PDF ({type(e).__name__})"
        if pages:
            from helpers.ai_models import VISION_MODEL
            from helpers.vision_read import read_pages
            async with _GATE:
                d = _json(await read_pages(SYSTEM, PROMPT, pages, VISION_MODEL, "leave-ticket"))
            dates = sorted({x for x in (_day(v) for v in (d.get("dates") or [])) if x})
            dep, ret = _day(d.get("departure_date")) or (dates[0] if dates else None), _day(d.get("return_date"))
            if dep and ret and ret < dep:
                dep, ret = ret, dep
            if ret == dep:
                ret = None
            travel.update({"state": "read" if dep else "unread", "departure": dep, "return": ret, "dates": dates[:12],
                           "route": str(d.get("route") or "")[:80] or None, "passenger": str(d.get("passenger") or "")[:80] or None})
        elif "note" not in travel:
            travel["note"] = "Nothing readable was found in this file (no page, or too small to be a ticket)" if res else "The file is not in storage"
    except Exception as e:  # noqa: BLE001 — the reader failed three times
        logger.warning("[leave-ticket] %s could not be read: %s", file_id, e)
        travel.update({"state": "error", "note": "The ticket could not be read right now — use 'Read again'"})
    await db[LD.FILES].update_one({"file_id": file_id}, {"$set": {"travel": travel}})
    return travel


def schedule(leave_type: Optional[str], files: List[dict]) -> int:
    """Read the new ticket(s) in the background — the upload does not wait for it."""
    ids = [f["file_id"] for f in files if wants(leave_type, f) and needs_read(f)]
    for fid in ids:
        try:
            t = asyncio.get_event_loop().create_task(read_file(fid))
            _BG.add(t)
            t.add_done_callback(_BG.discard)
        except RuntimeError as e:
            logger.info("[leave-ticket] not scheduled: %s", e)
    return len(ids)


def public(f: dict) -> Optional[dict]:
    t = f.get("travel")
    return {k: t.get(k) for k in ("state", "departure", "return", "route", "passenger", "note", "by", "corrected_by_name", "corrected_at")} if t else None


def check(leave: dict, fs: List[dict]) -> dict:
    """What the report shows for one leave: none · reading · unread · ok · mismatch (+ the dates and why)."""
    out = {"state": "none", "departure": None, "return": None, "text": "", "reasons": []}
    items = [f for f in fs if wants(leave.get("leave_type"), f)]
    if not items:
        return out
    read = [f for f in items if (f.get("travel") or {}).get("state") == "read"]
    if not read:
        busy = any(not f.get("travel") or f["travel"].get("state") == "reading" for f in items)
        return {**out, "state": "reading" if busy else "unread",
                "text": "Reading the travel dates…" if busy else "The travel dates could not be read from the ticket — please check it by eye"}
    deps = [f["travel"]["departure"] for f in read if f.get("kind") != LD.RT and f["travel"].get("departure")]
    rets = [f["travel"].get("return") for f in read if f.get("kind") != LD.RT] + [f["travel"].get("return") or f["travel"].get("departure") for f in read if f.get("kind") == LD.RT]
    dep, ret = (min(deps) if deps else None), max([r for r in rets if r], default=None)
    try:
        start, end = date.fromisoformat(str(leave.get("start_date"))[:10]), date.fromisoformat(str(leave.get("end_date"))[:10])
    except ValueError:
        return {**out, "state": "unread", "text": "The leave dates could not be compared"}
    reasons = []
    if dep:
        d = date.fromisoformat(dep)
        if d < start - timedelta(days=GRACE_DAYS):
            reasons.append(f"departure {fmt_ddmmyyyy(dep)} is {(start - d).days} days before the leave starts")
        elif d > end:
            reasons.append(f"departure {fmt_ddmmyyyy(dep)} is after the leave ends")
    if ret:
        r = date.fromisoformat(ret)
        if r > end + timedelta(days=GRACE_DAYS):
            reasons.append(f"return {fmt_ddmmyyyy(ret)} is {(r - end).days} days after the leave ends")
        elif r < start:
            reasons.append(f"return {fmt_ddmmyyyy(ret)} is before the leave starts")
    text = "Ticket: " + ", ".join(x for x in (f"departs {fmt_ddmmyyyy(dep)}" if dep else "", f"returns {fmt_ddmmyyyy(ret)}" if ret else "") if x)
    return {"state": "mismatch" if reasons else "ok", "departure": dep, "return": ret, "text": text, "reasons": reasons}


# ───────────────────────── pt.637 — the approver sees the same warning before approving ─────────────────────────
async def for_approver(rows: List[dict]) -> None:
    """Each waiting request on an approver's list gets the ticket check HR sees (in place) and whether 'Approve anyway' is to be confirmed."""
    from routes import leave_doc_reminder as REM
    by = await LD.files_of([r["leave_id"] for r in rows if r.get("leave_id")])
    confirm, todo = bool((await REM.settings())["approve_confirm"]), BACKFILL
    for r in rows:
        fs = by.get(r.get("leave_id"), [])
        tc = check(r, fs)
        r["ticket_check"] = {**tc, "confirm": confirm and tc["state"] == "mismatch"}
        if todo > 0:   # a ticket from before the date check is read when its approver opens the list
            todo -= schedule(r.get("leave_type"), fs)


async def at_approval(leave: dict, by: str, confirmed: bool, via: str) -> Optional[dict]:
    """Kept on the request for HR when a leave is approved although the ticket dates differ: who approved, how, and what the warning said."""
    tc = check(leave, (await LD.files_of([leave["leave_id"]])).get(leave["leave_id"], []))
    if tc["state"] != "mismatch":
        return None
    u = await db.users.find_one({"employee_id": str(by)}, {"_id": 0, "name": 1}) or {}
    return {"reasons": tc["reasons"], "departure": tc["departure"], "return": tc["return"], "by": str(by), "by_name": u.get("name") or str(by), "at": _now(),
            "day": (datetime.now(timezone.utc) + timedelta(hours=4)).date().isoformat(), "confirmed": bool(confirmed), "via": via}


# ───────────────────────── HR: correct a reading / read again ─────────────────────────
class DatesIn(BaseModel):
    departure: Optional[str] = None
    return_date: Optional[str] = None


async def _hr_file(file_id: str, request: Request) -> tuple:
    actor = LD._actor(request)
    if not LD.is_hr(actor):
        raise HTTPException(status_code=403, detail="Only HR can correct the dates read from a ticket")
    f = await db[LD.FILES].find_one({"file_id": file_id, "removed_at": None, "leave_id": {"$ne": None}}, {"_id": 0})
    if not f or (await LD._is_test(actor["employee_id"]) and not await LD._is_test(f["employee_id"])):
        raise HTTPException(status_code=404, detail="File not found")
    leave = await db.leave_requests.find_one({"leave_id": f["leave_id"]}, {"_id": 0}) or {}
    if not wants(leave.get("leave_type"), f):
        raise HTTPException(status_code=400, detail="Travel dates are kept for tickets only (annual leave and return tickets)")
    return actor, f, leave


async def _answer(file_id: str, leave: dict) -> dict:
    fs = (await LD.files_of([leave["leave_id"]])).get(leave["leave_id"], [])
    return {"file_id": file_id, "travel": public(next((f for f in fs if f["file_id"] == file_id), {})), "ticket_check": check(leave, fs)}


@router.put("/files/{file_id}/travel-dates")
async def correct(file_id: str, body: DatesIn, request: Request):
    """HR types the dates printed on the ticket when the reader got them wrong (both empty = 'no date on it')."""
    actor, f, leave = await _hr_file(file_id, request)
    dep, ret = (body.departure or "").strip(), (body.return_date or "").strip()
    if any(v and not _day(v) for v in (dep, ret)):
        raise HTTPException(status_code=400, detail="Dates must be YYYY-MM-DD")
    if dep and ret and ret < dep:
        raise HTTPException(status_code=400, detail="The return date is before the departure date")
    old = f.get("travel") or {}
    travel = {"state": "read" if (dep or ret) else "unread", "departure": dep or None, "return": ret or None, "route": old.get("route"), "passenger": old.get("passenger"),
              "read_at": old.get("read_at"), "by": "hr", "corrected_by": str(actor["employee_id"]), "corrected_by_name": actor.get("name"), "corrected_at": _now(),
              "ai": {k: old.get(k) for k in ("state", "departure", "return")} if old.get("by") == "ai" else old.get("ai")}
    await db[LD.FILES].update_one({"file_id": file_id}, {"$set": {"travel": travel}})
    return await _answer(file_id, leave)


@router.post("/files/{file_id}/travel-dates/read")
async def read_again(file_id: str, request: Request):
    _, _, leave = await _hr_file(file_id, request)
    await read_file(file_id, force=True)
    return await _answer(file_id, leave)
