"""HR step 2: the public Careers page and Apply form (no login).

Public endpoints (see _PUBLIC_PREFIXES in helpers/session_auth.py), all under /api/public/careers:
  GET  /jobs            open jobs that have an apply link   (search q, department, location)
  GET  /filters         departments and locations for the filter boxes
  GET  /jobs/{slug}     one open job for the Apply page
  POST /apply/{slug}    multipart: full_name, email, consent, cv (PDF or DOCX, 5 MB at most)

What is NEVER returned here: salary, internal notes, the vacancy request, candidate data of other people.
Collections: hr_candidates (the CV bank), hr_apply_log (rate limit, expires after a day)."""
import asyncio
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pymongo.errors import DuplicateKeyError

from database import db
from helpers import object_storage
from helpers.hr_access import clean_text, notify, now_iso, today_uae, users_with
from helpers.hr_cv_score import MAX_CV_BYTES, CvError, extract_text, score_cv, sniff

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/public/careers", tags=["HR · Careers (public)"])

APPLY_PER_HOUR = int(os.environ.get("HR_APPLY_PER_HOUR", "5"))      # applications one IP address may send per hour
APPLY_PER_DAY = int(os.environ.get("HR_APPLY_PER_DAY", "20"))
EMAIL_RX = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_indexed = False
_BG: set = set()


async def _ensure_indexes():
    global _indexed
    if _indexed:
        return
    await db.hr_candidates.create_index("candidate_id", unique=True)
    await db.hr_candidates.create_index([("job_id", 1), ("email", 1)], unique=True)       # one application per person per job
    await db.hr_candidates.create_index([("job_id", 1), ("score.total", -1)])
    await db.hr_apply_log.create_index("expires_at", expireAfterSeconds=0)
    await db.hr_apply_log.create_index([("ip", 1), ("at", -1)])
    _indexed = True


def _err(code: int, msg: str):
    raise HTTPException(status_code=code, detail=msg)


def client_ip(request: Request) -> str:
    xf = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return xf or (request.client.host if request.client else "unknown")


def _short(text: str, n: int = 260) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _days_ago(iso: Optional[str]) -> int:
    try:
        d = datetime.fromisoformat((iso or "").replace("Z", "+00:00")).astimezone(timezone.utc).date()
        return max(0, (today_uae() - d).days)
    except Exception:  # noqa: BLE001
        return 0


def _card(j: dict) -> dict:
    """The public face of a job. Whitelist only: anything not listed here can never leak."""
    return {"slug": j["apply_slug"], "title": j["title"], "department": j["department"], "location": j.get("location") or "",
            "openings": j.get("openings") or j.get("headcount") or 1, "min_years": j.get("min_years") or 0, "languages": j.get("languages") or [],
            "summary": _short(j.get("description") or ""), "posted_days_ago": _days_ago(j.get("posted_at")), "posted_at": j.get("posted_at")}


OPEN = {"status": "open", "apply_slug": {"$nin": [None, ""]}}


@router.get("/jobs")
async def public_jobs(q: Optional[str] = None, department: Optional[str] = None, location: Optional[str] = None):
    flt: dict = {**OPEN}
    if department and department.strip():
        flt["department"] = department.strip().upper()
    if location and location.strip():
        flt["location"] = {"$regex": "^" + re.escape(location.strip()) + "$", "$options": "i"}
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()[:80]), "$options": "i"}
        flt["$or"] = [{"title": rx}, {"department": rx}, {"location": rx}, {"description": rx}]
    rows = await db.hr_jobs.find(flt, {"_id": 0}).sort("posted_at", -1).to_list(500)
    return {"items": [_card(j) for j in rows], "total": len(rows)}


@router.get("/filters")
async def public_filters():
    rows = await db.hr_jobs.find(OPEN, {"_id": 0, "department": 1, "location": 1}).to_list(500)
    return {"departments": sorted({r["department"] for r in rows if r.get("department")}), "locations": sorted({r["location"] for r in rows if r.get("location")})}


@router.get("/jobs/{slug}")
async def public_job(slug: str):
    j = await db.hr_jobs.find_one({"apply_slug": slug, "status": "open"}, {"_id": 0})
    if not j:
        _err(404, "This position is no longer open.")
    req = j.get("requirements") or {}
    return {**_card(j), "description": j.get("description") or "",
            "requirements": {"education": req.get("education") or "", "experience": req.get("experience") or "", "technical_skills": req.get("technical_skills") or [],
                             "soft_skills": req.get("soft_skills") or [], "languages": req.get("languages") or [], "min_years": req.get("min_years") or 0}}


async def _rate_limit(request: Request) -> str:
    ip = client_ip(request)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    from datetime import timedelta
    hour = await db.hr_apply_log.count_documents({"ip": ip, "at": {"$gte": now - timedelta(hours=1)}})
    day = await db.hr_apply_log.count_documents({"ip": ip, "at": {"$gte": now - timedelta(days=1)}})
    if hour >= APPLY_PER_HOUR or day >= APPLY_PER_DAY:
        raise HTTPException(status_code=429, detail="Too many applications from this connection. Please try again later.", headers={"Retry-After": "3600"})
    await db.hr_apply_log.insert_one({"ip": ip, "at": now, "expires_at": now + timedelta(days=1)})
    return ip


async def _thank_you(email: str, name: str, title: str):
    try:
        from routes.email_service import send_email
        first = re.sub(r"[<>&]", "", name.split()[0] if name.split() else "there")
        await send_email([email], f"We received your application: {title}",
                         f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:520px'><p>Hi {first},</p><p>Thank you for applying for <b>{re.sub(r'[<>&]', '', title)}</b> "
                         f"at Nishka Jewellery. We have your CV. If your profile matches, our HR team will contact you.</p><p>Nishka Jewellery HR</p></div>")
    except Exception as e:  # noqa: BLE001
        logger.warning("[careers] thank-you e-mail failed: %s", e)


@router.post("/apply/{slug}")
async def apply(slug: str, request: Request, full_name: str = Form(...), email: str = Form(...), consent: str = Form(""), cv: UploadFile = File(...),
                phone: str = Form(""), city: str = Form(""), experience: str = Form(""), expected_salary: str = Form(""), notice_period: str = Form(""),
                source: str = Form("")):
    await _ensure_indexes()
    j = await db.hr_jobs.find_one({"apply_slug": slug, "status": "open"}, {"_id": 0})
    if not j:
        _err(404, "This position is no longer open.")
    name = clean_text(full_name, 120)
    mail = (email or "").strip().lower()
    if len(name) < 2:
        _err(422, "Enter your full name.")
    if not EMAIL_RX.match(mail) or len(mail) > 160:
        _err(422, "Enter a valid email address.")
    if str(consent).strip().lower() not in ("true", "1", "on", "yes"):
        _err(422, "Tick the box to accept the privacy notice.")
    ip = await _rate_limit(request)                                   # counted before the file is read, so uploads cannot be spammed

    data = await cv.read(MAX_CV_BYTES + 1)
    if not data:
        _err(422, "Choose your CV file.")
    if len(data) > MAX_CV_BYTES:
        _err(422, "The CV is too big. Upload a PDF or DOCX of 5 MB or less.")
    kind = sniff(data)
    if not kind:
        _err(422, "Upload your CV as a PDF or DOCX file.")
    try:
        text = await asyncio.to_thread(extract_text, data, kind)
    except CvError as e:
        _err(422, str(e))
    score = score_cv(text, j)

    cid = uuid.uuid4().hex[:12]
    path = f"{object_storage.APP_NAME}/hr/cv/{cid}.{kind}"
    ctype = "application/pdf" if kind == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    stored = await asyncio.to_thread(object_storage.put_object, path, data, ctype)
    if not stored:
        _err(503, "We could not save your CV just now. Please try again in a few minutes.")
    doc = {"candidate_id": cid, "job_id": j["job_id"], "job_code": j["job_code"], "job_title": j["title"], "department": j["department"],
           "full_name": name, "email": mail, "source": "careers_page", "stage": "applied", "in_talent_pool": False,
           "cv": {"path": path, "kind": kind, "size": len(data), "filename": re.sub(r"[^\w.\- ]", "_", (cv.filename or f"cv.{kind}"))[:120]},
           "cv_text": text, "score": score, "consent": {"privacy": True, "at": now_iso(), "ip": ip},
           "history": [{"action": "applied", "by": "candidate", "by_name": name, "at": now_iso(), "note": ""}], "created_at": now_iso(), "updated_at": now_iso()}
    # optional details the careers site already asked for (shown to HR; the candidate portal asks again for anything missing)
    ph = re.sub(r"[^0-9+\- ]", "", phone or "")[:20].strip()
    extra = {k: clean_text(v, 80) for k, v in (("city", city), ("experience", experience), ("expected_salary", expected_salary), ("notice_period", notice_period)) if (v or "").strip()}
    if ph:
        doc["phone"] = ph
    if extra:
        doc["careers_profile"] = extra
    if (source or "").strip().lower() == "careers_site":
        doc["source"] = "careers_site"
    try:
        await db.hr_candidates.insert_one(doc)
    except DuplicateKeyError:
        _err(409, "You have already applied for this position with this email address.")

    hr = await users_with(role="hr")
    rec = await users_with(cap="recruiter")
    await notify([u["employee_id"] for u in hr + rec], "New application", f"{name} applied for {j['job_code']} · {j['title']} (score {score['total']}/100).",
                 ref_type="hr_candidate", ref_id=cid, path="/hr/jobs", email=False)
    t = asyncio.get_event_loop().create_task(_thank_you(mail, name, j["title"]))
    _BG.add(t)
    t.add_done_callback(_BG.discard)
    return {"ok": True, "message": "Thank you. We have received your application.", "reference": cid.upper()}


# --------------------------------------------------------------------------- the company careers site: status and withdraw
# The careers site (a separate server) asks for the status of the applications it forwarded, and can withdraw one when the
# candidate withdraws there. Protected by a shared key (env CAREERS_SYNC_KEY, sent as the header X-Careers-Key); without the
# key set these two endpoints do not exist. Only the candidate-facing status is returned, never notes, scores or reasons.
from pydantic import BaseModel, ConfigDict, Field  # noqa: E402
from typing import List  # noqa: E402


class SyncItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    email: str
    slug: str


class SyncIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: List[SyncItem] = Field(default_factory=list, max_length=300)


class WithdrawIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    email: str
    slug: str
    reason: Optional[str] = None


def _sync_key(request: Request):
    import hmac
    want = (os.environ.get("CAREERS_SYNC_KEY") or "").strip()
    got = (request.headers.get("x-careers-key") or "").strip()
    if not want:
        _err(404, "Not found.")
    if not got or not hmac.compare_digest(want.encode(), got.encode()):
        _err(403, "Forbidden.")


async def _find(email: str, slug: str) -> Optional[dict]:
    j = await db.hr_jobs.find_one({"apply_slug": slug}, {"_id": 0, "job_id": 1, "title": 1})
    if not j:
        return None
    c = await db.hr_candidates.find_one({"job_id": j["job_id"], "email": (email or "").strip().lower()}, {"_id": 0, "cv_text": 0})
    if c and not c.get("job_title"):
        c["job_title"] = j["title"]
    return c


@router.post("/status")
async def careers_status(body: SyncIn, request: Request):
    from helpers.hr_candidate_status import public_status
    _sync_key(request)
    out = []
    for it in body.items:
        c = await _find(it.email, it.slug)
        out.append({"email": it.email, "slug": it.slug, "found": bool(c), **(public_status(c) if c else {"code": "unknown", "label": "", "message": ""})})
    return {"items": out}


@router.post("/portal-session")
async def careers_portal_session(body: SyncItem, request: Request):
    """The careers site opens the candidate's page for a signed-in candidate: returns a private token and session for
    /api/public/candidate/{token}/... Only after HR has invited the candidate."""
    from routes.hr_portal import site_session
    _sync_key(request)
    c = await _find(body.email, body.slug)
    if not c:
        _err(404, "Application not found.")
    p = c.get("portal") or {}
    if not p.get("token_hash"):
        _err(409, "HR has not invited you to this step yet.")
    try:
        if datetime.fromisoformat((p.get("expires_at") or "").replace("Z", "+00:00")) < datetime.now(timezone.utc):
            _err(409, "Your invitation has expired. Please ask HR to send a new one.")
    except ValueError:
        _err(409, "Your invitation has expired. Please ask HR to send a new one.")
    return await site_session(c)


@router.post("/withdraw")
async def careers_withdraw(body: WithdrawIn, request: Request):
    from helpers.hr_candidate_status import mail_status, public_status
    _sync_key(request)
    c = await _find(body.email, body.slug)
    if not c:
        _err(404, "Application not found.")
    if c["stage"] in ("joined", "rejected", "withdrawn"):
        return {"ok": True, **public_status(c)}
    if (c.get("offer") or {}).get("status") in ("accepted", "signed_uploaded", "signed"):
        _err(409, "You have already accepted the offer. Please contact HR.")
    reason = clean_text(body.reason, 500)
    upd = {"$set": {"stage": "withdrawn", "withdrawal": {"reason": reason, "from_stage": c["stage"], "at": now_iso(), "via": "careers_site"}, "updated_at": now_iso()},
           "$unset": {"hold": ""},
           "$push": {"history": {"action": "withdrawn_by_candidate", "by": "candidate", "by_name": c["full_name"], "at": now_iso(), "note": reason}}}
    if (c.get("offer") or {}).get("status") == "sent":
        upd["$set"]["offer.status"] = "declined"
    from pymongo import ReturnDocument
    row = await db.hr_candidates.find_one_and_update({"candidate_id": c["candidate_id"], "stage": c["stage"]}, upd, return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    if not row:
        _err(409, "The application changed in the meantime. Please try again.")
    await db.hr_interviews.update_many({"candidate_id": c["candidate_id"], "status": {"$in": ["pending", "active"]}}, {"$set": {"status": "skipped", "decision_needed": False}})
    staff = await users_with(role="hr") + await users_with(cap="recruiter")
    await notify([u["employee_id"] for u in staff], "Application withdrawn", f"{c['full_name']} withdrew the application for {c.get('job_title')}. {reason}",
                 ref_type="hr_candidate", ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=False)
    mail_status(row, "withdrawn")
    return {"ok": True, **public_status(row)}
