"""HR step 3A: candidates and the CV bank, bulk CV upload, ranking per job, talent pool, matches for new jobs, position templates.

Everything here is for HR: the HR Manager, recruiters and the Admin. (Interviewers see a candidate only when it is their turn: step 3B.)
Collections: hr_candidates, hr_job_matches, hr_position_templates (and hr_jobs from step 1)."""
import logging
import json
import re
import uuid
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from database import db
from helpers import object_storage
from helpers.hr_access import clean_text, has_cap, is_admin, is_hr_manager, load_actor, norm_dept, now_iso
from helpers.hr_bank import CONTENT_TYPES, STAGES, ensure_bank_indexes, find_emails, guess_identity, public_view, read_cv, store_cv
from helpers.hr_candidate_status import ACTIVE_STAGES, OFFER_TAKEN, REJECT_REASONS, mail_status
from helpers.hr_cv_score import DEFAULT_WEIGHTS, MAX_CV_BYTES, score_cv
from routes.hr_careers import EMAIL_RX

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Recruitment"])

MAX_FILES = 30
MAX_BATCH_BYTES = 60 * 1024 * 1024
# stages HR can set by hand; later stages (invited, interviewing, offered, joined) are set by the invitation / interview / offer steps
MANUAL = {"applied": {"shortlisted", "rejected"}, "shortlisted": {"applied", "rejected"}, "rejected": {"applied"}}


def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)


async def _hr(request: Request, *, manager_only: bool = False) -> dict:
    u = await load_actor(request)
    ok = is_admin(u) or is_hr_manager(u) or (not manager_only and has_cap(u, "recruiter"))
    if not ok:
        _bad("Only HR can do this.", 403)
    return u


def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}


async def _cand(cid: str) -> dict:
    c = await db.hr_candidates.find_one({"candidate_id": cid}, {"_id": 0})
    if not c:
        _bad("Candidate not found.", 404)
    return c


async def _job(job_id: str) -> dict:
    j = await db.hr_jobs.find_one({"job_id": job_id}, {"_id": 0})
    if not j:
        _bad("Job not found.", 404)
    return j


# --------------------------------------------------------------------------- candidates
@router.get("/candidates")
async def list_candidates(request: Request, job_id: Optional[str] = None, stage: Optional[str] = None, q: Optional[str] = None, min_score: Optional[float] = None,
                          pool: Optional[bool] = None, bank_only: Optional[bool] = None, sort: str = "score", page: int = 1, page_size: int = 20):
    await _hr(request)
    ands: List[dict] = []
    if job_id:
        ands.append({"job_id": job_id})
    if bank_only:
        ands.append({"job_id": None})
    if stage:
        if stage not in STAGES:
            _bad("Unknown stage.")
        ands.append({"stage": stage})
    if pool is not None:
        ands.append({"in_talent_pool": bool(pool)})
    if min_score is not None:
        ands.append({"score.total": {"$gte": min_score}})
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()[:80]), "$options": "i"}
        ands.append({"$or": [{"full_name": rx}, {"email": rx}, {"job_title": rx}, {"job_code": rx}, {"cv.filename": rx}]})
    flt = {"$and": ands} if ands else {}
    page, page_size = max(1, page), max(1, min(page_size, 100))
    order = [("score.total", -1), ("created_at", 1)] if sort == "score" else [("created_at", -1)]
    total = await db.hr_candidates.count_documents(flt)
    rows = await db.hr_candidates.find(flt, {"_id": 0, "cv_text": 0, "history": 0}).sort(order).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    counts = {r["_id"]: r["n"] for r in await db.hr_candidates.aggregate([{"$match": {"job_id": job_id} if job_id else {}}, {"$group": {"_id": "$stage", "n": {"$sum": 1}}}]).to_list(20)}
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "counts": counts}


@router.get("/candidates/{cid}")
async def get_candidate(cid: str, request: Request):
    await _hr(request)
    c = await _cand(cid)
    return public_view(c, with_text=True)


@router.get("/candidates/{cid}/cv")
async def download_cv(cid: str, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    got = object_storage.get_object(c["cv"]["path"])
    if not got:
        _bad("The CV file could not be found.", 404)
    name = f"{re.sub(r'[^A-Za-z0-9 _-]', '', c['full_name']).strip() or 'cv'}.{c['cv']['kind']}"
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$push": {"history": _hist(u, "cv_downloaded")}})
    return Response(content=got[0], media_type=CONTENT_TYPES.get(c["cv"]["kind"], "application/octet-stream"),
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}", "Cache-Control": "private, no-store"})


class CandidateEdit(BaseModel):
    model_config = ConfigDict(extra="ignore")
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


@router.put("/candidates/{cid}")
async def edit_candidate(cid: str, body: CandidateEdit, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    upd: dict = {}
    if body.full_name is not None:
        n = clean_text(body.full_name, 120)
        if len(n) < 2:
            _bad("Enter the full name.")
        upd["full_name"] = n
    if body.email is not None:
        e = body.email.strip().lower()
        if not EMAIL_RX.match(e):
            _bad("Enter a valid email address.")
        upd["email"] = e
    if body.phone is not None:
        upd["phone"] = re.sub(r"[^\d+ ]", "", body.phone)[:20]
    if not upd:
        return public_view(c)
    try:
        row = await db.hr_candidates.find_one_and_update({"candidate_id": cid}, {"$set": {**upd, "updated_at": now_iso()}, "$push": {"history": _hist(u, "edited")}},
                                                         return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    except DuplicateKeyError:
        _bad("Another candidate for this job already has that email address.", 409)
    return row


@router.post("/candidates/upload")
async def upload_cvs(request: Request, files: List[UploadFile] = File(...), job_id: Optional[str] = Form(None), full_name: Optional[str] = Form(None),
                     email: Optional[str] = Form(None), talent_pool: Optional[str] = Form(None), entries: Optional[str] = Form(None)):
    """Bulk upload (up to 30 files). The name and email are read from each CV.
    HR may type them: `full_name` / `email` for a single file, or `entries` (JSON {"file name": {"full_name": "", "email": ""}}) for any file.
    A CV with no readable name or email is NOT saved; the answer says what is missing (`needs`) and what was found, so HR can type it and send that file again."""
    u = await _hr(request)
    await ensure_bank_indexes()
    if not files:
        _bad("Choose at least one CV file.")
    if len(files) > MAX_FILES:
        _bad(f"Upload at most {MAX_FILES} CVs at a time.")
    job = await _job(job_id) if job_id else None
    pool = str(talent_pool or "").lower() in ("1", "true", "on", "yes")
    typed: dict = {}
    if entries:
        try:
            typed = json.loads(entries)
            if not isinstance(typed, dict):
                raise ValueError
        except ValueError:
            _bad("The typed names and emails could not be read. Please try again.")
    results, total = [], 0
    for f in files:
        name = f.filename or "cv"
        data = await f.read(MAX_CV_BYTES + 1)
        total += len(data)
        if total > MAX_BATCH_BYTES:
            results.append({"file": name, "status": "failed", "reason": "The upload is too big. Send fewer files at a time."})
            continue
        if not data:
            results.append({"file": name, "status": "failed", "reason": "The file is empty."})
            continue
        if len(data) > MAX_CV_BYTES:
            results.append({"file": name, "status": "failed", "reason": "More than 5 MB."})
            continue
        try:
            pre = await read_cv(data)                      # read first: a CV that cannot be used is never saved
        except ValueError as e:
            results.append({"file": name, "status": "failed", "reason": str(e)})
            continue
        g_name, g_mail = guess_identity(pre[1], name)
        mine = typed.get(name) if isinstance(typed.get(name), dict) else {}
        t_name = clean_text(mine.get("full_name") or (full_name if len(files) == 1 else "") or "", 120)
        t_mail = str(mine.get("email") or (email if len(files) == 1 else "") or "").strip().lower()
        n = t_name or g_name
        m = t_mail or g_mail
        if t_mail and not EMAIL_RX.match(t_mail):
            results.append({"file": name, "status": "failed", "needs": ["email"], "reason": "The email you typed is not valid.", "full_name": n, "emails_found": find_emails(pre[1])})
            continue
        missing = [k for k, ok in (("name", len(n) >= 2), ("email", bool(EMAIL_RX.match(m or "")))) if not ok]
        if missing:
            results.append({"file": name, "status": "failed", "needs": missing, "full_name": n, "emails_found": find_emails(pre[1]),
                            "reason": "No " + " or ".join(missing) + " found in the CV. Type it below."})
            continue
        try:
            st = await store_cv(data, name, pre)
        except ValueError as e:
            results.append({"file": name, "status": "failed", "reason": str(e)})
            continue
        doc = {"candidate_id": st["candidate_id"], "job_id": job["job_id"] if job else None, "job_code": job["job_code"] if job else None,
               "job_title": job["title"] if job else None, "department": job["department"] if job else None, "full_name": n, "email": m,
               "source": "hr_upload", "stage": "applied", "in_talent_pool": pool or not job, "cv": st["cv"], "cv_text": st["text"],
               "score": score_cv(st["text"], job) if job else None, "consent": {"privacy": False, "note": "added by HR", "at": now_iso()},
               "history": [_hist(u, "uploaded")], "created_at": now_iso(), "updated_at": now_iso()}
        try:
            await db.hr_candidates.insert_one(doc)
            results.append({"file": name, "status": "created", "candidate_id": doc["candidate_id"], "full_name": n, "email": m, "score": (doc["score"] or {}).get("total")})
        except DuplicateKeyError:
            old = await db.hr_candidates.find_one({"job_id": doc["job_id"], "email": m}, {"_id": 0, "candidate_id": 1})
            results.append({"file": name, "status": "duplicate", "candidate_id": (old or {}).get("candidate_id"), "email": m,
                            "reason": "This person is already in the list for this job." if job else "This person is already in the CV bank."})
    return {"results": results, "created": sum(r["status"] == "created" for r in results), "failed": sum(r["status"] == "failed" for r in results),
            "duplicates": sum(r["status"] == "duplicate" for r in results)}


class StageIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    stage: str
    note: Optional[str] = None
    reason_code: Optional[str] = None        # when rejecting: a key of REJECT_REASONS


@router.post("/candidates/{cid}/stage")
async def set_stage(cid: str, body: StageIn, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    if body.stage not in MANUAL.get(c["stage"], set()):
        if c["stage"] in MANUAL:
            _bad(f"A {c['stage']} candidate can be moved to: {', '.join(sorted(MANUAL[c['stage']]))}.", 409 if body.stage in STAGES else 422)
        _bad("This candidate is already in the interview process. Use the interview and offer steps.", 409)
    note = clean_text(body.note, 1000)
    if body.stage == "rejected":
        return await _reject(u, c, body.reason_code or "other", note)
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": c["stage"]}, {"$set": {"stage": body.stage, "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, f"stage:{body.stage}", note)}}, return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    if c.get("job_id"):                      # CV-bank entries without a job never applied, so they are not e-mailed
        mail_status(row, "shortlisted" if body.stage == "shortlisted" else "under_review")
    return row


# --------------------------------------------------------------------------- hold, resume and reject at any stage
class HoldIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: Optional[str] = None


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reason_code: str = "other"
    note: Optional[str] = None


@router.get("/recruitment/reject-reasons")
async def reject_reasons(request: Request):
    await _hr(request)
    return {"reasons": [{"code": k, "label": v} for k, v in REJECT_REASONS.items()]}


async def _reject(u: dict, c: dict, reason_code: str, note: str) -> dict:
    """Reject from any active stage (or from hold). Open interview rounds are closed and an unsigned offer is withdrawn."""
    if reason_code not in REJECT_REASONS:
        _bad("Choose a reason.")
    if len(note) < 3:
        _bad("Write a note saying why.")
    frm = c["stage"]
    if frm not in ACTIVE_STAGES + ("on_hold",):
        _bad("This candidate is no longer in the process.", 409)
    if frm == "offered" and (c.get("offer") or {}).get("status") in OFFER_TAKEN:
        _bad("The candidate has already accepted the offer. Talk to them before rejecting.", 409)
    rej = {"reason_code": reason_code, "reason": REJECT_REASONS[reason_code], "note": note, "from_stage": (c.get("hold") or {}).get("prev_stage") if frm == "on_hold" else frm,
           "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso()}
    upd = {"$set": {"stage": "rejected", "rejection": rej, "updated_at": now_iso()}, "$unset": {"hold": "", "offer_draft": ""},
           "$push": {"history": _hist(u, "stage:rejected", f"{REJECT_REASONS[reason_code]}: {note}")}}
    if (c.get("offer") or {}).get("status") == "sent":
        upd["$set"]["offer.status"] = "withdrawn"
    row = await db.hr_candidates.find_one_and_update({"candidate_id": c["candidate_id"], "stage": frm}, upd, return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    await db.hr_interviews.update_many({"candidate_id": c["candidate_id"], "status": {"$in": ["pending", "active"]}}, {"$set": {"status": "skipped", "decision_needed": False}})
    if c.get("job_id"):
        mail_status(row, "rejected")
    return row


@router.post("/candidates/{cid}/reject")
async def reject_candidate(cid: str, body: RejectIn, request: Request):
    u = await _hr(request)
    return await _reject(u, await _cand(cid), body.reason_code, clean_text(body.note, 1000))


@router.post("/candidates/{cid}/hold")
async def hold_candidate(cid: str, body: HoldIn, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    if c["stage"] not in ACTIVE_STAGES:
        _bad("Only a candidate who is still in the process can be put on hold.", 409)
    if c["stage"] == "offered" and (c.get("offer") or {}).get("status") in OFFER_TAKEN:
        _bad("The candidate has already accepted the offer.", 409)
    note = clean_text(body.note, 1000)
    if len(note) < 3:
        _bad("Write a note saying why.")
    hold = {"prev_stage": c["stage"], "note": note, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso()}
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": c["stage"]}, {"$set": {"stage": "on_hold", "hold": hold, "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, "stage:on_hold", note)}}, return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    if c.get("job_id"):
        mail_status(row, "on_hold")
    return row


@router.post("/candidates/{cid}/resume")
async def resume_candidate(cid: str, body: HoldIn, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    prev = (c.get("hold") or {}).get("prev_stage")
    if c["stage"] != "on_hold" or prev not in ACTIVE_STAGES:
        _bad("This candidate is not on hold.", 409)
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": "on_hold"}, {"$set": {"stage": prev, "updated_at": now_iso()}, "$unset": {"hold": ""},
                                                     "$push": {"history": _hist(u, f"stage:{prev}", "resumed from hold. " + clean_text(body.note, 500))}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    if c.get("job_id"):
        mail_status(row, "resumed")
    return row


class PoolIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    in_pool: bool
    note: Optional[str] = None


@router.post("/candidates/{cid}/talent-pool")
async def set_pool(cid: str, body: PoolIn, request: Request):
    u = await _hr(request)
    await _cand(cid)
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid}, {"$set": {"in_talent_pool": body.in_pool, "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, "talent_pool_on" if body.in_pool else "talent_pool_off", body.note or "")}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0, "cv_text": 0})
    return row


@router.post("/candidates/{cid}/rescore")
async def rescore(cid: str, request: Request):
    await _hr(request)
    c = await _cand(cid)
    if not c.get("job_id"):
        _bad("This CV is not linked to a job yet.")
    j = await _job(c["job_id"])
    sc = score_cv(c.get("cv_text") or "", j)
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$set": {"score": sc, "updated_at": now_iso()}})
    return {"score": sc}


@router.get("/talent-pool")
async def talent_pool(request: Request, q: Optional[str] = None, page: int = 1, page_size: int = 20):
    """People kept for future jobs. One row per person (the newest record)."""
    await _hr(request)
    ands: List[dict] = [{"in_talent_pool": True}]
    if q and q.strip():
        rx = {"$regex": re.escape(q.strip()[:80]), "$options": "i"}
        ands.append({"$or": [{"full_name": rx}, {"email": rx}, {"cv_text": rx}]})
    rows = await db.hr_candidates.find({"$and": ands}, {"_id": 0, "cv_text": 0, "history": 0}).sort("created_at", -1).to_list(2000)
    seen, uniq = set(), []
    for r in rows:
        if r["email"] not in seen:
            seen.add(r["email"])
            uniq.append(r)
    page, page_size = max(1, page), max(1, min(page_size, 100))
    return {"items": uniq[(page - 1) * page_size: page * page_size], "total": len(uniq), "page": page, "page_size": page_size}


# --------------------------------------------------------------------------- jobs: ranking, weights, status, matches
@router.get("/jobs/{job_id}/ranking")
async def ranking(job_id: str, request: Request, include_rejected: bool = False):
    await _hr(request)
    j = await _job(job_id)
    flt: dict = {"job_id": job_id}
    if not include_rejected:
        flt["stage"] = {"$ne": "rejected"}
    rows = await db.hr_candidates.find(flt, {"_id": 0, "cv_text": 0, "history": 0}).sort([("score.total", -1), ("created_at", 1)]).to_list(1000)
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return {"job": {k: j.get(k) for k in ("job_id", "job_code", "title", "department", "status", "scoring_weights")}, "items": rows, "total": len(rows)}


class WeightsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skills: float = Field(ge=0, le=100)
    experience: float = Field(ge=0, le=100)
    projects: float = Field(ge=0, le=100)
    education: float = Field(ge=0, le=100)


@router.put("/jobs/{job_id}/weights")
async def set_weights(job_id: str, body: WeightsIn, request: Request):
    u = await _hr(request)
    j = await _job(job_id)
    w = body.model_dump()
    if abs(sum(w.values()) - 100) > 0.001:
        _bad("The four weights must add up to 100.")
    await db.hr_jobs.update_one({"job_id": job_id}, {"$set": {"scoring_weights": w}})
    j["scoring_weights"] = w
    n = 0
    async for c in db.hr_candidates.find({"job_id": job_id}, {"_id": 0, "candidate_id": 1, "cv_text": 1}):
        await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"score": score_cv(c.get("cv_text") or "", j)}})
        n += 1
    return {"scoring_weights": w, "rescored": n}


class JobStatusIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    status: str


@router.post("/jobs/{job_id}/status")
async def job_status(job_id: str, body: JobStatusIn, request: Request):
    await _hr(request, manager_only=True)
    if body.status not in ("open", "closed"):
        _bad("Status must be open or closed.")
    j = await _job(job_id)
    if body.status == "open" and not j.get("posted_at"):   # a job HR has not published yet goes live only through "Publish to careers"
        _bad("Publish this job first: open it and tap Publish to careers.", 409)
    await db.hr_jobs.update_one({"job_id": job_id}, {"$set": {"status": body.status}})
    return {**{k: j[k] for k in ("job_id", "job_code", "title")}, "status": body.status}


@router.get("/jobs/{job_id}/matches")
async def job_matches(job_id: str, request: Request):
    await _hr(request)
    j = await _job(job_id)
    rows = await db.hr_job_matches.find({"job_id": job_id}, {"_id": 0}).sort("score.total", -1).to_list(500)
    return {"job": {k: j.get(k) for k in ("job_id", "job_code", "title")}, "items": rows, "total": len(rows)}


@router.post("/jobs/{job_id}/matches/{candidate_id}/add")
async def add_match(job_id: str, candidate_id: str, request: Request):
    """'Consider for this job': the stored CV becomes an application for the job (a new record, so the old one stays as it was)."""
    u = await _hr(request)
    j = await _job(job_id)
    if j["status"] != "open":
        _bad("This job is closed.", 409)
    m = await db.hr_job_matches.find_one({"job_id": job_id, "candidate_id": candidate_id}, {"_id": 0})
    if not m:
        _bad("This CV was not suggested for the job.", 404)
    if m["status"] == "added":
        _bad("This person was already added to the job.", 409)
    src = await _cand(candidate_id)
    new_id = uuid.uuid4().hex[:12]
    doc = {**{k: v for k, v in src.items() if k in ("full_name", "email", "phone", "cv", "cv_text", "consent")}, "candidate_id": new_id, "job_id": job_id,
           "job_code": j["job_code"], "job_title": j["title"], "department": j["department"], "source": "talent_pool", "origin_candidate_id": candidate_id,
           "stage": "applied", "in_talent_pool": False, "score": score_cv(src.get("cv_text") or "", j), "history": [_hist(u, "added_from_talent_pool")],
           "created_at": now_iso(), "updated_at": now_iso()}
    try:
        await db.hr_candidates.insert_one(doc)
    except DuplicateKeyError:
        _bad("This person already applied for the job.", 409)
    await db.hr_job_matches.update_one({"job_id": job_id, "candidate_id": candidate_id}, {"$set": {"status": "added", "added_candidate_id": new_id, "added_by": u["employee_id"]}})
    return public_view(doc)


# --------------------------------------------------------------------------- position master (job templates)
class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    department: Optional[str] = None
    headcount: int = Field(default=1, ge=1, le=500)
    job_description: str = ""
    education: str = ""
    experience: str = ""
    technical_skills: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=list)
    min_years: float = Field(default=0, ge=0, le=60)


def _tpl_doc(b: TemplateIn) -> dict:
    title = clean_text(b.title, 120)
    if len(title) < 2:
        _bad("Enter the position title.")
    lst = lambda xs: [clean_text(x, 80) for x in xs if clean_text(x, 80)][:40]
    return {"title": title, "department": norm_dept(b.department) or None, "headcount": b.headcount, "job_description": clean_text(b.job_description, 8000),
            "requirements": {"education": clean_text(b.education, 300), "experience": clean_text(b.experience, 300), "technical_skills": lst(b.technical_skills),
                             "soft_skills": lst(b.soft_skills), "languages": lst(b.languages), "min_years": b.min_years}}


@router.get("/position-templates")
async def list_templates(request: Request, department: Optional[str] = None, include_inactive: bool = False):
    """Readable by anyone who can raise a vacancy request (department heads) and by HR; only HR changes them."""
    u = await load_actor(request)
    from helpers.hr_access import departments_headed
    heads = await departments_headed(u)
    hr_side = is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")
    if not (hr_side or heads):
        _bad("Only HR and department heads can see position templates.", 403)
    flt: dict = {} if (include_inactive and hr_side) else {"active": True}
    if department:
        flt["$or"] = [{"department": norm_dept(department)}, {"department": None}]
    elif not hr_side:
        flt["$or"] = [{"department": {"$in": heads}}, {"department": None}]
    rows = await db.hr_position_templates.find(flt, {"_id": 0}).sort("title", 1).to_list(500)
    return {"items": rows, "total": len(rows)}


@router.post("/position-templates")
async def create_template(body: TemplateIn, request: Request):
    u = await _hr(request, manager_only=True)
    await ensure_bank_indexes()
    d = {"template_id": uuid.uuid4().hex[:10], **_tpl_doc(body), "active": True, "created_by": u["employee_id"], "created_at": now_iso(), "updated_at": now_iso()}
    await db.hr_position_templates.insert_one(d)
    d.pop("_id", None)
    return d


@router.put("/position-templates/{tid}")
async def update_template(tid: str, body: TemplateIn, request: Request):
    await _hr(request, manager_only=True)
    row = await db.hr_position_templates.find_one_and_update({"template_id": tid}, {"$set": {**_tpl_doc(body), "updated_at": now_iso()}}, return_document=ReturnDocument.AFTER,
                                                             projection={"_id": 0})
    if not row:
        _bad("Template not found.", 404)
    return row


class ActiveIn(BaseModel):
    active: bool


@router.post("/position-templates/{tid}/active")
async def template_active(tid: str, body: ActiveIn, request: Request):
    await _hr(request, manager_only=True)
    row = await db.hr_position_templates.find_one_and_update({"template_id": tid}, {"$set": {"active": body.active, "updated_at": now_iso()}},
                                                             return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("Template not found.", 404)
    return row
