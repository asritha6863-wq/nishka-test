"""HR step 3B (candidate side): the private candidate portal.

How a candidate gets in
  1. HR sends an invitation. The e-mail holds a private link  /candidate/<token>  (the token is random; only its hash is stored; valid 30 days).
  2. The page asks for a one-time code. POST send-code e-mails a 6-digit code (10 minutes, 5 tries, 1 per minute, 5 per hour).
  3. POST verify returns a portal session (2 hours). Every other call sends it in the header  X-Portal-Session.

What the candidate can do: fill the application form, upload documents, see the interview steps (never marks or recommendations),
download the offer letter, upload the signed offer, or decline the offer.  Public prefix: /api/public/candidate/ (see helpers/session_auth.py)."""
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument

from database import db
from helpers import object_storage
from helpers.hr_access import clean_text, notify, now_iso, today_uae, users_with
from helpers.hr_cv_score import MAX_CV_BYTES, sniff
from helpers.hr_hiring import code_hash, mask_email, queue_mail, sha, six_digits
from helpers.hr_candidate_status import mail_status, public_status

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/public/candidate", tags=["HR · Candidate portal (public)"])

LINK_DAYS = 30
CODE_MINUTES, CODE_TRIES, CODES_PER_HOUR, CODE_GAP_SECONDS = 10, 5, 5, 60
SESSION_HOURS = 2
MAX_DOCS = 20
DOC_TYPES = ("passport", "visa", "emirates_id", "photo", "certificate", "experience_letter", "other")
from helpers.hr_candidate_status import DOC_LABEL, REQUIRED_DOCS, doc_state, documents_pending  # noqa: E402  (one list for portal, HR and status)
SINGLE = ("passport", "visa", "emirates_id", "photo")             # a new upload replaces the old one (kept, marked superseded)
VISA = ("none", "visit", "employment", "residence", "cancelled", "other")
REQUIRED_FIELDS = ("phone", "nationality", "date_of_birth", "current_location", "notice_period")
_indexed = False


async def _ensure_indexes():
    global _indexed
    if _indexed:
        return
    await db.hr_portal_codes.create_index("expires_at", expireAfterSeconds=0)
    await db.hr_portal_codes.create_index([("candidate_id", 1), ("created_at", -1)])
    await db.hr_portal_sessions.create_index("expires_at", expireAfterSeconds=0)
    await db.hr_portal_sessions.create_index("session_hash", unique=True)
    await db.hr_candidates.create_index("portal.token_hash")
    await db.hr_candidates.create_index("portal.site_token_hash", sparse=True)
    _indexed = True


def _err(code: int, msg: str, **kw):
    raise HTTPException(status_code=code, detail=msg, **kw)


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _by_token(token: str) -> dict:
    """The e-mailed link token, or the careers-site token (portal.site_token_hash, made by POST /api/public/careers/portal-session)."""
    await _ensure_indexes()
    h = sha(token or "")
    c = await db.hr_candidates.find_one({"$or": [{"portal.token_hash": h}, {"portal.site_token_hash": h}]}, {"_id": 0})
    exp = ((c or {}).get("portal") or {}).get("expires_at")
    if not c or not exp or datetime.fromisoformat(exp.replace("Z", "+00:00")) < datetime.now(timezone.utc):
        _err(404, "This link is not valid or has expired. Ask HR to send you a new invitation.")
    return c


async def _auth(request: Request, token: str) -> dict:
    c = await _by_token(token)
    s = request.headers.get("x-portal-session") or ""
    row = await db.hr_portal_sessions.find_one({"session_hash": sha(s), "candidate_id": c["candidate_id"]}, {"_id": 0}) if s else None
    if not row or row["expires_at"] < _utc_now():
        _err(401, "Please enter the code from your email to continue.")
    return c


# --------------------------------------------------------------------------- sign-in with a one-time code
@router.get("/{token}/hello")
async def hello(token: str):
    c = await _by_token(token)
    return {"name": c["full_name"].split()[0], "job_title": c.get("job_title"), "email_hint": mask_email(c["email"])}


@router.post("/{token}/send-code")
async def send_code(token: str, request: Request):
    c = await _by_token(token)
    now = _utc_now()
    recent = await db.hr_portal_codes.find({"candidate_id": c["candidate_id"], "created_at": {"$gte": now - timedelta(hours=1)}}, {"_id": 0, "created_at": 1}).sort("created_at", -1).to_list(20)
    if recent and (now - recent[0]["created_at"]).total_seconds() < CODE_GAP_SECONDS:
        _err(429, "A code was just sent. Wait a minute before asking for another.", headers={"Retry-After": str(CODE_GAP_SECONDS)})
    if len(recent) >= CODES_PER_HOUR:
        _err(429, "Too many codes were requested. Please try again later.", headers={"Retry-After": "3600"})
    code = six_digits()
    await db.hr_portal_codes.insert_one({"candidate_id": c["candidate_id"], "code_hash": code_hash(code, c["candidate_id"]), "attempts": 0, "created_at": now,
                                         "expires_at": now + timedelta(minutes=CODE_MINUTES)})
    queue_mail(c["email"], "Your Nishka candidate portal code", f"<p>Hi {c['full_name'].split()[0]},</p><p>Your one-time code is <b style='font-size:22px;letter-spacing:3px'>{code}</b></p>"
                                                             f"<p>It works for {CODE_MINUTES} minutes. If you did not ask for it, ignore this email.</p>")
    out = {"sent": True, "email_hint": mask_email(c["email"]), "valid_minutes": CODE_MINUTES}
    if os.environ.get("HR_DEV_SHOW_CODE") == "1":          # local testing only: the code is shown instead of being read from the e-mail
        out["dev_code"] = code
    return out


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: str


@router.post("/{token}/verify")
async def verify(token: str, body: VerifyIn):
    c = await _by_token(token)
    now = _utc_now()
    row = await db.hr_portal_codes.find_one({"candidate_id": c["candidate_id"], "expires_at": {"$gt": now}}, {"_id": 0}, sort=[("created_at", -1)])
    if not row:
        _err(401, "The code has expired. Ask for a new one.")
    if row["attempts"] >= CODE_TRIES:
        _err(429, "Too many wrong codes. Ask for a new one.")
    claimed = await db.hr_portal_codes.find_one_and_update({"candidate_id": c["candidate_id"], "created_at": row["created_at"]}, {"$inc": {"attempts": 1}}, return_document=ReturnDocument.AFTER)
    import hmac
    if not hmac.compare_digest(code_hash((body.code or "").strip(), c["candidate_id"]), row["code_hash"]):
        left = max(0, CODE_TRIES - claimed["attempts"])
        _err(401, f"That code is not right. {left} {'try' if left == 1 else 'tries'} left.")
    await db.hr_portal_codes.delete_many({"candidate_id": c["candidate_id"]})
    import secrets
    sess = secrets.token_urlsafe(32)
    await db.hr_portal_sessions.insert_one({"session_hash": sha(sess), "candidate_id": c["candidate_id"], "created_at": now, "expires_at": now + timedelta(hours=SESSION_HOURS)})
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"portal.last_login_at": now_iso()}})
    return {"session": sess, "expires_in": SESSION_HOURS * 3600}


async def site_session(c: dict) -> dict:
    """For the company careers site (the candidate is already signed in there): a private token + a portal session, no e-mailed code.
    Only for candidates HR has invited; the token is new each time and only its hash is kept."""
    await _ensure_indexes()
    from helpers.hr_hiring import new_token
    import secrets
    token, h = new_token()
    now = _utc_now()
    sess = secrets.token_urlsafe(32)
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"portal.site_token_hash": h, "portal.last_login_at": now_iso()}})
    await db.hr_portal_sessions.insert_one({"session_hash": sha(sess), "candidate_id": c["candidate_id"], "created_at": now, "expires_at": now + timedelta(hours=SESSION_HOURS), "via": "careers_site"})
    return {"token": token, "session": sess, "expires_in": SESSION_HOURS * 3600}


# --------------------------------------------------------------------------- what the candidate sees
def _view(c: dict, rounds: List[dict]) -> dict:
    app = c.get("application") or {}
    # the candidate sees each document's state and, when HR asks for a new upload, HR's message for them (never internal notes)
    docs = [{**{k: d[k] for k in ("doc_id", "type", "filename", "uploaded_at")}, "label": DOC_LABEL.get(d["type"], d["type"]), "state": doc_state(d),
             "remark": (d.get("review") or {}).get("remark") if doc_state(d) == "reupload" else None}
            for d in c.get("documents", []) if d.get("status") == "current"]
    have = {d["type"] for d in docs}
    steps = []
    for r in rounds:
        sch = r.get("schedule") or {}
        st = "done" if r["status"] == "done" else "skipped" if r["status"] == "skipped" else ("scheduled" if sch.get("at") else "to_schedule") if r["status"] == "active" else "later"
        on = st == "scheduled"
        steps.append({"seq": r["seq"], "label": r["label"], "status": st, "at": sch.get("at") if on else None, "mode": sch.get("mode") if on else None,
                      "place": sch.get("place") if on else None,
                      # what the candidate sees when they open the interview: where, the map, whom to ask for, what to bring (never HR's internal note)
                      "map_url": (sch.get("map_url") or None) if on else None, "contact_name": (sch.get("contact_name") or None) if on else None,
                      "contact_phone": (sch.get("contact_phone") or None) if on else None, "directions": (sch.get("directions") or None) if on else None})
    off = c.get("offer") or {}
    offer = None
    if off and off.get("status") != "superseded":
        offer = {"status": off["status"], "position_title": off["position_title"], "salary_monthly": off["salary_monthly"], "allowances": off.get("allowances"),
                 "start_date": off["start_date"], "valid_until": off["valid_until"], "probation_months": off["probation_months"], "sent_at": off.get("sent_at"),
                 "signed_at": off.get("signed_at"), "accepted_at": off.get("accepted_at"), "declined_reason": off.get("declined_reason")}
    return {"full_name": c["full_name"], "email": c["email"], "job_title": c.get("job_title"), "department": c.get("department"), "stage": c["stage"],
            "status": public_status(c),
            "application": app, "application_submitted_at": c.get("application_submitted_at"), "required_fields": list(REQUIRED_FIELDS),
            "documents": docs, "required_documents": [t for t in REQUIRED_DOCS if t not in have], "document_types": list(DOC_TYPES),
            "documents_pending": documents_pending(c),
            "interviews": steps, "offer": offer}


def company_details() -> dict:
    """Shown to the candidate with every interview. Server settings (optional): COMPANY_NAME, COMPANY_ADDRESS, COMPANY_PHONE,
    COMPANY_WEBSITE, COMPANY_MAP_URL (the map used when HR leaves the interview's map link empty)."""
    env = lambda k, d="": (os.environ.get(k) or d).strip()   # noqa: E731
    return {"name": env("COMPANY_NAME", "Nishka Jewellery"), "address": env("COMPANY_ADDRESS"), "phone": env("COMPANY_PHONE"),
            "website": env("COMPANY_WEBSITE", "https://www.nishkajewellery.com"), "map_url": env("COMPANY_MAP_URL")}


@router.get("/{token}/me")
async def me(token: str, request: Request):
    c = await _auth(request, token)
    rounds = await db.hr_interviews.find({"candidate_id": c["candidate_id"]}, {"_id": 0}).sort("seq", 1).to_list(10)
    from helpers import hr_messages
    return {**_view(c, rounds), "company": company_details(), "messages": await hr_messages.thread(c["candidate_id"], for_candidate=True),
            "messages_unread": await hr_messages.unread(c["candidate_id"], for_candidate=True), "can_message": c.get("stage") not in hr_messages.CLOSED}


# --------------------------------------------------------------------------- messages with HR
class MessageIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str


@router.post("/{token}/messages")
async def send_message(token: str, body: MessageIn, request: Request):
    """The candidate writes to HR. HR staff get a bell notification (no e-mail)."""
    from helpers import hr_messages
    c = await _auth(request, token)
    if c.get("stage") in hr_messages.CLOSED:
        _err(409, "This application is closed.")
    text = hr_messages.clean(body.text)
    if len(text) < 2:
        _err(422, "Write your message first.")
    m = await hr_messages.add(c["candidate_id"], "candidate", c["candidate_id"], c["full_name"], text)
    staff = await users_with(role="hr") + await users_with(cap="recruiter")
    ids = list(dict.fromkeys([u["employee_id"] for u in staff] + [x for x in [(c.get("portal") or {}).get("invited_by")] if x]))
    await notify(ids, "Message from a candidate", f"{c['full_name']} ({c.get('job_title') or 'application'}): {text[:140]}",
                 ref_type="hr_candidate", ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=False)
    return {"message": {"message_id": m["message_id"], "from": "candidate", "name": "You", "text": m["text"], "at": m["at"]},
            "messages": await hr_messages.thread(c["candidate_id"], for_candidate=True)}


@router.post("/{token}/messages/read")
async def read_messages(token: str, request: Request):
    from helpers import hr_messages
    c = await _auth(request, token)
    await hr_messages.mark_read(c["candidate_id"], by_candidate=True)
    return {"ok": True}


class ApplicationIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    phone: Optional[str] = None
    nationality: Optional[str] = None
    date_of_birth: Optional[str] = None
    current_location: Optional[str] = None
    current_employer: Optional[str] = None
    notice_period: Optional[str] = None
    expected_salary: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    passport_number: Optional[str] = None
    passport_expiry: Optional[str] = None
    visa_status: Optional[str] = None
    address: Optional[str] = None
    education: Optional[str] = None             # degrees, schools, years
    work_experience: Optional[str] = None       # previous employers, roles, years
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    languages: Optional[List[str]] = None


def _d(s: str, label: str, past: bool = False, future: bool = False) -> str:
    try:
        d = date.fromisoformat(s[:10])
    except ValueError:
        _err(422, f"Enter {label} as YYYY-MM-DD.")
    if past and not (date(1940, 1, 1) <= d <= today_uae() - timedelta(days=16 * 365)):
        _err(422, "Check the date of birth.")
    if future and d < today_uae():
        _err(422, f"{label[0].upper() + label[1:]} cannot be in the past.")
    return d.isoformat()


@router.put("/{token}/application")
async def save_application(token: str, body: ApplicationIn, request: Request):
    c = await _auth(request, token)
    if c["stage"] in ("offered", "joined", "rejected", "withdrawn"):
        _err(409, "The application form can no longer be changed.")
    cur = dict(c.get("application") or {})
    for k, v in body.model_dump(exclude_none=True).items():
        if k == "date_of_birth":
            v = _d(v, "the date of birth", past=True)
        elif k == "passport_expiry":
            v = _d(v, "the passport expiry date", future=True)
        elif k == "visa_status":
            if v not in VISA:
                _err(422, "Choose a visa status from the list.")
        elif k == "phone":
            v = re.sub(r"[^\d+ ]", "", v)[:20]
            if len(re.sub(r"\D", "", v)) < 7:
                _err(422, "Enter a valid phone number.")
        elif k == "languages":
            v = [clean_text(x, 40) for x in v if clean_text(x, 40)][:15]
        elif k in ("education", "work_experience", "address"):
            v = clean_text(v, 2000)
        elif isinstance(v, str):
            v = clean_text(v, 300)
        cur[k] = v
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"application": cur, "updated_at": now_iso()}})
    return {"saved": True, "application": cur}


@router.post("/{token}/application/submit")
async def submit_application(token: str, request: Request):
    c = await _auth(request, token)
    if c["stage"] in ("offered", "joined", "rejected", "withdrawn"):
        _err(409, "The application form can no longer be changed.")
    app = c.get("application") or {}
    for f in REQUIRED_FIELDS:
        if not app.get(f):
            _err(422, f"Fill in: {f.replace('_', ' ')}.")
    have = {d["type"] for d in c.get("documents", []) if d.get("status") == "current"}
    miss = [t for t in REQUIRED_DOCS if t not in have]
    if miss:
        _err(422, f"Upload your {' and '.join(m.replace('_', ' ') for m in miss)} first.")
    first = not c.get("application_submitted_at")
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"application_submitted_at": now_iso(), "updated_at": now_iso()},
                                                                            "$push": {"history": {"action": "application_submitted", "by": "candidate", "by_name": c["full_name"], "at": now_iso(), "note": ""}}})
    if first:
        staff = await users_with(role="hr") + await users_with(cap="recruiter")
        await notify([u["employee_id"] for u in staff], "Candidate sent the application form", f"{c['full_name']} ({c.get('job_code')}) completed the form and documents.",
                     ref_type="hr_candidate", ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=False)
    return {"submitted": True}


# --------------------------------------------------------------------------- documents
def _doc_kind(data: bytes) -> Optional[str]:
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return None


MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}


async def read_upload(f: UploadFile):
    data = await f.read(MAX_CV_BYTES + 1)
    if not data:
        _err(422, "Choose a file.")
    if len(data) > MAX_CV_BYTES:
        _err(422, "The file is too big. Use a PDF, JPG or PNG of 5 MB or less.")
    kind = _doc_kind(data)
    if not kind:
        _err(422, "Upload a PDF, JPG or PNG file.")
    return data, kind


@router.post("/{token}/documents")
async def upload_document(token: str, request: Request, doc_type: str = Form(...), file: UploadFile = File(...), replaces: str = Form("")):
    """replaces = the doc_id HR asked to upload again; that file is kept but marked superseded, and the new one waits for HR's check."""
    c = await _auth(request, token)
    if doc_type not in DOC_TYPES:
        _err(422, "Choose what kind of document this is.")
    old = None
    if replaces:
        old = next((d for d in c.get("documents", []) if d["doc_id"] == replaces and d.get("status") == "current"), None)
        if not old:
            _err(404, "That document was already replaced. Refresh the page.")
        doc_type = old["type"]
    if c["stage"] in ("joined", "rejected", "withdrawn"):
        _err(409, "Documents can no longer be added.")
    if len(c.get("documents", [])) >= MAX_DOCS:
        _err(422, f"You can upload at most {MAX_DOCS} documents.")
    data, kind = await read_upload(file)
    did = uuid.uuid4().hex[:10]
    path = f"{object_storage.APP_NAME}/hr/candidate-docs/{c['candidate_id']}/{did}.{kind}"
    import asyncio
    if not await asyncio.to_thread(object_storage.put_object, path, data, MIME[kind]):
        _err(503, "We could not save the file just now. Please try again.")
    docs = c.get("documents", [])
    redo = bool(old) and doc_state(old) == "reupload"
    for d in docs:
        if d.get("status") == "current" and ((doc_type in SINGLE and d["type"] == doc_type) or (old and d["doc_id"] == old["doc_id"])):
            redo = redo or doc_state(d) == "reupload"
            d["status"] = "superseded"
    fname = re.sub(r"[^\w.\- ]", "_", file.filename or f"{doc_type}.{kind}")[:120]
    docs.append({"doc_id": did, "type": doc_type, "filename": fname, "kind": kind, "size": len(data), "path": path,
                 "status": "current", "uploaded_at": now_iso(), "review": {"state": "pending"}, **({"replaces": old["doc_id"]} if old else {})})
    hist = {"action": "document_reuploaded" if redo else "document_uploaded", "by": "candidate", "by_name": c["full_name"], "at": now_iso(), "note": f"{DOC_LABEL.get(doc_type, doc_type)}: {fname}"}
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"documents": docs, "updated_at": now_iso()}, "$push": {"history": hist}})
    if redo:   # HR asked for this one: tell them it is back
        staff = await users_with(role="hr") + await users_with(cap="recruiter")
        await notify([u["employee_id"] for u in staff], "Document uploaded again", f"{c['full_name']} uploaded the {DOC_LABEL.get(doc_type, doc_type).lower()} again for {c.get('job_title')}.",
                     ref_type="hr_candidate", ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=False)
    return {"doc_id": did, "type": doc_type}


@router.get("/{token}/documents/{doc_id}")
async def get_document(token: str, doc_id: str, request: Request):
    c = await _auth(request, token)
    d = next((x for x in c.get("documents", []) if x["doc_id"] == doc_id and x.get("status") == "current"), None)
    got = object_storage.get_object(d["path"]) if d else None
    if not d or not got:
        _err(404, "Document not found.")
    return Response(content=got[0], media_type=MIME[d["kind"]], headers={"Content-Disposition": f'attachment; filename="{d["filename"]}"', "Cache-Control": "private, no-store"})


# --------------------------------------------------------------------------- the offer
def _not_paused(c: dict):
    if c.get("stage") == "on_hold":
        _err(409, "Your application is on hold for the moment. HR will contact you.")


def _offer(c: dict) -> dict:
    o = c.get("offer")
    if not o or o.get("status") == "superseded":
        _err(404, "There is no offer for you yet.")
    return o


@router.get("/{token}/offer/letter")
async def offer_letter(token: str, request: Request):
    c = await _auth(request, token)
    o = _offer(c)
    got = object_storage.get_object(o["letter_path"])
    if not got:
        _err(404, "The offer letter could not be found.")
    return Response(content=got[0], media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="Nishka offer {o["reference"]}.pdf"', "Cache-Control": "private, no-store"})


@router.post("/{token}/offer/signed")
async def offer_signed(token: str, request: Request, file: UploadFile = File(...)):
    c = await _auth(request, token)
    o = _offer(c)
    _not_paused(c)
    if o["status"] not in ("sent", "accepted"):
        _err(409, "The signed offer was already sent." if o["status"] in ("signed_uploaded", "signed") else "This offer is closed.")
    if date.fromisoformat(o["valid_until"]) < today_uae():
        _err(409, "This offer has expired. Please contact HR.")
    data, kind = await read_upload(file)
    path = f"{object_storage.APP_NAME}/hr/offers/{c['candidate_id']}-signed-{o['version']}.{kind}"
    import asyncio
    if not await asyncio.to_thread(object_storage.put_object, path, data, MIME[kind]):
        _err(503, "We could not save the file just now. Please try again.")
    row = await db.hr_candidates.find_one_and_update({"candidate_id": c["candidate_id"], "offer.status": o["status"], "offer.version": o["version"]},
                                                     {"$set": {"offer.status": "signed_uploaded", "offer.signed_path": path, "offer.signed_kind": kind, "offer.signed_at": now_iso(),
                                                               "offer.signed_filename": re.sub(r"[^\w.\- ]", "_", file.filename or f"signed.{kind}")[:120], "updated_at": now_iso()},
                                                      "$push": {"history": {"action": "offer_signed_uploaded", "by": "candidate", "by_name": c["full_name"], "at": now_iso(), "note": ""}}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _err(409, "This offer has already moved on. Refresh the page.")
    staff = await users_with(role="hr") + await users_with(cap="recruiter")
    await notify([u["employee_id"] for u in staff], "Signed offer received", f"{c['full_name']} uploaded the signed offer for {c.get('job_title')}.", ref_type="hr_candidate",
                 ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=True)
    if o["status"] == "sent":                 # not again when they had already accepted with the button
        mail_status(row, "offer_accepted")
    return {"ok": True}


@router.post("/{token}/offer/accept")
async def offer_accept(token: str, request: Request):
    """The candidate accepts the offer with one click. HR then confirms the joining (the employee record is made at Joined)."""
    c = await _auth(request, token)
    o = _offer(c)
    _not_paused(c)
    if o["status"] in ("accepted", "signed_uploaded", "signed"):
        return {"ok": True, "already": True}
    if o["status"] != "sent":
        _err(409, "This offer is closed. Please contact HR.")
    if date.fromisoformat(o["valid_until"]) < today_uae():
        _err(409, "This offer has expired. Please contact HR.")
    row = await db.hr_candidates.find_one_and_update({"candidate_id": c["candidate_id"], "stage": "offered", "offer.status": "sent", "offer.version": o["version"]},
                                                     {"$set": {"offer.status": "accepted", "offer.accepted_at": now_iso(), "updated_at": now_iso()},
                                                      "$push": {"history": {"action": "offer_accepted", "by": "candidate", "by_name": c["full_name"], "at": now_iso(), "note": f"v{o['version']}"}}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _err(409, "This offer has already moved on. Refresh the page.")
    staff = await users_with(role="hr") + await users_with(cap="recruiter")
    await notify([u["employee_id"] for u in staff], "Offer accepted", f"{c['full_name']} accepted the offer for {c.get('job_title')}. You can now confirm the joining.",
                 ref_type="hr_candidate", ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=True)
    mail_status(row, "offer_accepted")
    return {"ok": True}


class DeclineIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reason: str


@router.post("/{token}/offer/decline")
async def offer_decline(token: str, body: DeclineIn, request: Request):
    c = await _auth(request, token)
    o = _offer(c)
    _not_paused(c)
    reason = clean_text(body.reason, 500)
    if len(reason) < 3:
        _err(422, "Tell us briefly why.")
    if o["status"] != "sent":
        _err(409, "This offer can no longer be declined here. Please contact HR.")
    row = await db.hr_candidates.find_one_and_update({"candidate_id": c["candidate_id"], "offer.status": "sent", "offer.version": o["version"]},
                                                     {"$set": {"offer.status": "declined", "offer.declined_reason": reason, "stage": "withdrawn", "updated_at": now_iso()},
                                                      "$push": {"history": {"action": "offer_declined", "by": "candidate", "by_name": c["full_name"], "at": now_iso(), "note": reason}}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _err(409, "This offer has already moved on. Refresh the page.")
    staff = await users_with(role="hr") + await users_with(cap="recruiter")
    await notify([u["employee_id"] for u in staff], "Offer declined", f"{c['full_name']} declined the offer for {c.get('job_title')}: {reason}", ref_type="hr_candidate",
                 ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=True)
    mail_status(row, "offer_declined")
    return {"ok": True}
