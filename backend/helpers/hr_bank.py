"""The CV bank: reading who a CV belongs to, storing CVs, and matching the bank against a newly opened job.

`hr_candidates` holds every CV: applications from the Careers page, CVs uploaded by HR, and CVs copied in from the talent pool.
A candidate with `job_id = None` is a bank-only CV (uploaded without a job). `in_talent_pool = True` keeps a CV for future jobs."""
import asyncio
import logging
import os
import re
import uuid
from typing import List, Optional, Tuple

from database import db
from helpers import object_storage
from helpers.hr_access import now_iso, users_with, notify
from helpers.hr_cv_score import extract_text, score_cv, sniff, clean_cv_text

logger = logging.getLogger(__name__)

MATCH_MIN_SCORE = float(os.environ.get("HR_MATCH_MIN_SCORE", "50"))     # talent-pool CVs scoring at least this are offered for a new job
MATCH_MAX_SCAN = 2000
EMAIL_IN_TEXT = re.compile(r"[A-Za-z0-9._%+\-']+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
STAGES = ("applied", "shortlisted", "invited", "interviewing", "offered", "joined", "rejected", "withdrawn", "on_hold")
CONTENT_TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


# "name @ gmail . com", "name [at] gmail [dot] com": how a PDF sometimes splits or hides an address
_SPACED_EMAIL = re.compile(r"([A-Za-z0-9._%+\-']+)\s*@\s*([A-Za-z0-9\-]+(?:\s*\.\s*[A-Za-z0-9\-]+)+)")
_IGNORED_MAIL = ("noreply", "no-reply", "info@", "example@", "email@", "name@", "yourname@", "your.email@")


def find_emails(text: str) -> List[str]:
    """Every address in the CV text, best first: the order they appear, without repeats or placeholders."""
    t = re.sub(r"\s*[\[(]\s*at\s*[\])]\s*", "@", text or "", flags=re.I)
    t = re.sub(r"\s*[\[(]\s*dot\s*[\])]\s*", ".", t, flags=re.I)
    found: List[str] = []
    for m in _SPACED_EMAIL.finditer(t):
        if re.search(r"[A-Za-z0-9]\s+[.\-_]\s+$", t[max(0, m.start() - 8):m.start()]):
            continue                                      # the local part is split by spaces ("asha . nair @ ..."): the part we see is not the whole address
        domain = re.sub(r"\s+", "", m.group(2))
        e = (m.group(1) + "@" + domain).lower().strip(".")
        if EMAIL_IN_TEXT.fullmatch(e) and not e.startswith(_IGNORED_MAIL) and e not in found:
            found.append(e)
    return found


def guess_identity(text: str, filename: str = "") -> Tuple[str, str]:
    """(full_name, email) read from the CV text; either may be '' when the CV does not say."""
    emails = find_emails(text)
    email = emails[0] if emails else ""
    name = ""
    for line in (text or "").splitlines()[:12]:
        t = re.sub(r"\s+", " ", line).strip()
        if 2 <= len(t) <= 60 and re.fullmatch(r"[A-Za-z][A-Za-z.'\- ]+", t) and 2 <= len(t.split()) <= 4 \
                and all(w[0].isupper() for w in t.split()) \
                and t.lower() not in {"curriculum vitae", "resume", "cv", "personal details", "contact"} and not re.search(r"engineer|manager|developer|objective|summary|profile", t, re.I):
            name = t.title() if t.isupper() else t
            break
    if not name and filename:
        stem = re.sub(r"[_\-.]+", " ", os.path.splitext(os.path.basename(filename))[0])
        stem = re.sub(r"\b(cv|resume|curriculum|vitae|final|new|updated|copy)\b", "", stem, flags=re.I)
        stem = re.sub(r"\d+", "", stem)
        stem = re.sub(r"\s+", " ", stem).strip()
        if stem:
            name = stem.title()
    return name, email


async def read_cv(data: bytes) -> Tuple[str, str]:
    """(kind, text) of an uploaded CV without saving it. Raises ValueError with a message HR can read."""
    kind = sniff(data)
    if not kind:
        raise ValueError("Not a PDF or DOCX file.")
    return kind, await asyncio.to_thread(extract_text, data, kind)


async def store_cv(data: bytes, filename: str, pre: Optional[Tuple[str, str]] = None) -> dict:
    """Checks the content, reads the text, saves the file. Raises ValueError with a message HR can read.
    `pre` is the (kind, text) from read_cv, so a CV that is read first is not read twice."""
    kind, text = pre if pre else await read_cv(data)
    cid = uuid.uuid4().hex[:12]
    path = f"{object_storage.APP_NAME}/hr/cv/{cid}.{kind}"
    stored = await asyncio.to_thread(object_storage.put_object, path, data, CONTENT_TYPES[kind])
    if not stored:
        raise ValueError("The file could not be saved. Try again.")
    safe = re.sub(r"[^\w.\- ]", "_", filename or f"cv.{kind}")[:120]
    return {"candidate_id": cid, "text": text, "cv": {"path": path, "kind": kind, "size": len(data), "filename": safe}}


def public_view(c: dict, with_text: bool = False) -> dict:
    """A candidate as HR screens may see it: never the portal token hash, never storage paths."""
    out = {k: v for k, v in c.items() if k not in ("_id", "cv_text", "offer_history")}
    if "portal" in out:
        out["portal"] = {k: v for k, v in out["portal"].items() if k in ("invited_at", "expires_at", "last_login_at", "invited_by")}
    if "documents" in out:
        out["documents"] = [{k: v for k, v in d.items() if k != "path"} for d in out["documents"]]
    if out.get("offer"):
        out["offer"] = {k: v for k, v in out["offer"].items() if k not in ("letter_path", "signed_path")}
    if isinstance(out.get("cv"), dict):
        out["cv"] = {k: v for k, v in out["cv"].items() if k != "path"}
    if with_text:
        out["cv_excerpt"] = clean_cv_text(c.get("cv_text") or "")[:1500]
    return out

# --------------------------------------------------------------------------- matching a new job against the bank
_indexed = False


async def ensure_bank_indexes():
    global _indexed
    if _indexed:
        return
    await db.hr_candidates.create_index("candidate_id", unique=True)
    await db.hr_candidates.create_index([("job_id", 1), ("email", 1)], unique=True)
    await db.hr_candidates.create_index([("job_id", 1), ("score.total", -1)])
    await db.hr_job_matches.create_index([("job_id", 1), ("candidate_id", 1)], unique=True)
    await db.hr_position_templates.create_index("template_id", unique=True)
    _indexed = True


async def match_bank_for_job(job: dict) -> int:
    """Scores the CV bank (talent pool + bank-only CVs) against a job. Stores the good ones in hr_job_matches and tells HR.
    Returns how many CVs matched. One entry per person (same email), the best-scoring record."""
    flt = {"$and": [{"$or": [{"in_talent_pool": True}, {"job_id": None}]}, {"job_id": {"$ne": job["job_id"]}}, {"stage": {"$nin": ["joined"]}}]}
    await ensure_bank_indexes()
    applied = {c["email"] for c in await db.hr_candidates.find({"job_id": job["job_id"]}, {"_id": 0, "email": 1}).to_list(5000)}
    best: dict = {}
    n = 0
    async for c in db.hr_candidates.find(flt, {"_id": 0}).limit(MATCH_MAX_SCAN):
        n += 1
        if c["email"] in applied:
            continue
        sc = score_cv(c.get("cv_text") or "", job)
        cur = best.get(c["email"])
        if sc["total"] >= MATCH_MIN_SCORE and (not cur or sc["total"] > cur[0]["total"]):
            best[c["email"]] = (sc, c)
    rows = [{"job_id": job["job_id"], "candidate_id": c["candidate_id"], "email": c["email"], "full_name": c["full_name"], "score": sc, "status": "suggested",
             "created_at": now_iso()} for sc, c in best.values()]
    for r in rows:
        try:
            await db.hr_job_matches.insert_one(r)
        except Exception:  # noqa: BLE001  (already suggested)
            pass
    if rows:
        hr = await users_with(role="hr")
        rec = await users_with(cap="recruiter")
        await notify([u["employee_id"] for u in hr + rec], "CVs in the talent pool match a new job",
                     f"{len(rows)} saved CV(s) match {job['job_code']} · {job['title']}. Open the job to review them.", ref_type="hr_job", ref_id=job["job_id"],
                     path=f"/hr/jobs/{job['job_id']}", email=False)
    logger.info("[hr] job %s matched against %s bank CVs: %s suggested", job.get("job_code"), n, len(rows))
    return len(rows)
