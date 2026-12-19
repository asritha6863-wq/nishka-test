"""HR step 3B helpers: portal tokens, interview rounds and who may act on them, the offer letter, employee numbers."""
import asyncio
import hashlib
import hmac
import io
import logging
import os
import secrets
from datetime import datetime, timezone
from typing import List, Optional

from pymongo import ReturnDocument

from database import db
from helpers.hr_access import has_cap, is_admin, is_hr_manager, norm_dept, now_iso, role_of, users_with
from helpers.org import ACTIVE_FILTER, get_department_head

logger = logging.getLogger(__name__)

LEVEL_ORDER = ["hr", "department_head", "md", "chairman"]
LEVEL_LABEL = {"hr": "HR preliminary interview", "department_head": "Department Head interview", "md": "Managing Director interview", "chairman": "Chairman interview"}
CRITERIA = ("communication", "knowledge", "experience", "attitude")          # each rated 1 to 5 (older evaluations: marked 0 to 10)
RATING_LABEL = {1: "Poor", 2: "Fair", 3: "Good", 4: "Very good", 5: "Excellent"}


def rating_label(avg: float) -> str:
    """The word for an average rating (1 to 5), e.g. 3.6 -> 'Very good'."""
    return RATING_LABEL[min(5, max(1, int(avg + 0.5)))]
RECOMMENDATIONS = ("proceed", "hold", "reject")
_SECRET = (os.environ.get("JWT_SECRET") or "dev").encode()
_BG: set = set()


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def code_hash(code: str, candidate_id: str) -> str:
    return hmac.new(_SECRET, f"{candidate_id}:{code}".encode(), hashlib.sha256).hexdigest()


def new_token() -> tuple:
    t = secrets.token_urlsafe(24)
    return t, sha(t)


def six_digits() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def mask_email(e: str) -> str:
    name, _, dom = e.partition("@")
    return (name[:1] + "***@" + dom) if name else e


def queue_mail(to: str, subject: str, body_html: str):
    """Fire-and-forget e-mail to a candidate. A mail problem never blocks a hiring step."""
    async def _go():
        try:
            from routes.email_service import send_email
            res = await send_email([to], subject, f"<div style='font-family:Arial,Helvetica,sans-serif;max-width:560px'>{body_html}<p style='color:#888;font-size:12px'>Nishka Jewellery HR</p></div>")
            if not (res or {}).get("success"):          # not configured / blocked / refused: say so in the server log
                logger.warning("[hr] candidate e-mail to %s not sent (%s): %s", to, subject, (res or {}).get("error") or (res or {}).get("reason"))
        except Exception as e:  # noqa: BLE001
            logger.warning("[hr] candidate e-mail to %s failed: %s", to, e)
    t = asyncio.get_event_loop().create_task(_go())
    _BG.add(t)
    t.add_done_callback(_BG.discard)


# --------------------------------------------------------------------------- interview rounds
async def interviewers_for(level: str, job: dict, rnd: Optional[dict] = None) -> List[dict]:
    """The people who may conduct a round at this level. A round HR assigned to one person (assigned_to) is theirs only."""
    if rnd and rnd.get("assigned_to"):
        return await db.users.find({"employee_id": rnd["assigned_to"], **ACTIVE_FILTER}, {"_id": 0, "password": 0}).to_list(1)
    if level == "hr":
        return (await users_with(role="hr")) + (await users_with(cap="recruiter"))
    if level == "department_head":
        hid = await get_department_head(job["department"])
        return await db.users.find({"employee_id": hid, **ACTIVE_FILTER}, {"_id": 0, "password": 0}).to_list(1) if hid else []
    if level == "md":
        return await users_with(role="md")
    if level == "chairman":
        return await users_with(role="chairman")
    return []


async def may_conduct(u: dict, level: str, job: dict, rnd: Optional[dict] = None) -> bool:
    if rnd and rnd.get("assigned_to"):                 # HR chose the interviewer for this round
        return u["employee_id"] == rnd["assigned_to"]
    if level == "hr":
        return is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")
    if level == "department_head":
        hid = await get_department_head(job["department"])
        return bool(hid) and u["employee_id"] == hid
    if level == "md":
        return role_of(u) == "md"
    if level == "chairman":
        return role_of(u) == "chairman"
    return False


def build_rounds(cand: dict, job: dict) -> List[dict]:
    levels = [l for l in LEVEL_ORDER if l in (job.get("interview_levels") or [])]
    out = []
    for i, lv in enumerate(levels, 1):
        out.append({"interview_id": f"{cand['candidate_id']}-{i}", "candidate_id": cand["candidate_id"], "job_id": job["job_id"], "level": lv, "label": LEVEL_LABEL[lv], "seq": i,
                    "status": "pending", "decision_needed": False, "schedule": None, "evaluation": None, "created_at": now_iso()})
    return out


async def activate_next(cand_id: str) -> Optional[dict]:
    """Makes the next round active (their turn) when every earlier round is done and nothing waits for an HR decision."""
    rounds = await db.hr_interviews.find({"candidate_id": cand_id}, {"_id": 0}).sort("seq", 1).to_list(20)
    for r in rounds:
        if r["status"] == "active":
            return None
        if r["status"] == "pending":
            if any(p["status"] not in ("done", "skipped") or p.get("decision_needed") for p in rounds if p["seq"] < r["seq"]):
                return None
            row = await db.hr_interviews.find_one_and_update({"interview_id": r["interview_id"], "status": "pending"}, {"$set": {"status": "active", "activated_at": now_iso()}},
                                                             return_document=ReturnDocument.AFTER, projection={"_id": 0})
            return row
    return None


async def waiting_interviews_for(u: dict) -> int:
    n = 0
    async for r in db.hr_interviews.find({"status": "active"}, {"_id": 0, "level": 1, "job_id": 1, "assigned_to": 1}):
        job = await db.hr_jobs.find_one({"job_id": r["job_id"]}, {"_id": 0, "department": 1})
        if job and await may_conduct(u, r["level"], job, r):
            n += 1
    return n


# --------------------------------------------------------------------------- offer letter
def offer_letter_pdf(cand: dict, job: dict, offer: dict, issuer: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    y = h - 25 * mm
    c.setFont("Helvetica-Bold", 20)
    c.drawString(25 * mm, y, "NISHKA JEWELLERY")
    c.setFont("Helvetica", 9)
    c.drawString(25 * mm, y - 6 * mm, "Momentous Jewellery  ·  Human Resources")
    c.line(25 * mm, y - 10 * mm, w - 25 * mm, y - 10 * mm)
    y -= 24 * mm
    c.setFont("Helvetica-Bold", 14)
    c.drawString(25 * mm, y, "OFFER OF EMPLOYMENT")
    y -= 9 * mm
    c.setFont("Helvetica", 10)
    c.drawString(25 * mm, y, f"Date: {datetime.now(timezone.utc).strftime('%d %B %Y')}        Reference: {offer['reference']}")
    y -= 10 * mm
    c.drawString(25 * mm, y, f"Dear {cand['full_name']},")
    y -= 8 * mm
    lines = [f"We are pleased to offer you the position of {offer['position_title']} in the {job['department'].title()} department of Nishka Jewellery.", "",
             "The main terms of this offer are:", ""]
    for ln in lines:
        c.drawString(25 * mm, y, ln)
        y -= 6 * mm
    rows = [("Position", offer["position_title"]), ("Department", job["department"].title()), ("Monthly salary", f"AED {offer['salary_monthly']:,.2f}"),
            ("Allowances / benefits", offer.get("allowances") or "As per company policy"), ("Start date", offer["start_date"]), ("Probation", f"{offer['probation_months']} month(s)"),
            ("This offer is valid until", offer["valid_until"])]
    for k, v in rows:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(30 * mm, y, k)
        c.setFont("Helvetica", 10)
        c.drawString(78 * mm, y, str(v)[:80])
        y -= 7 * mm
    y -= 4 * mm
    c.setFont("Helvetica", 10)
    for ln in ["Please sign and return a copy of this letter through the candidate portal to accept the offer.", "This offer depends on valid documents and the completion of the visa and joining formalities."]:
        c.drawString(25 * mm, y, ln)
        y -= 6 * mm
    y -= 14 * mm
    c.drawString(25 * mm, y, "For Nishka Jewellery")
    c.drawString(25 * mm, y - 18 * mm, issuer)
    c.setFont("Helvetica", 8)
    c.drawString(25 * mm, y - 22 * mm, "Authorised signatory")
    c.setFont("Helvetica", 10)
    c.drawString(115 * mm, y, "Accepted by the candidate")
    c.line(115 * mm, y - 16 * mm, w - 25 * mm, y - 16 * mm)
    c.setFont("Helvetica", 8)
    c.drawString(115 * mm, y - 21 * mm, f"{cand['full_name']}  ·  Signature and date")
    c.save()
    return buf.getvalue()


# --------------------------------------------------------------------------- employee numbers
# Employee categories: stored value -> (label, code prefix). "employee" is the permanent employee (the stored value is kept so older
# records stay valid). Each category has its own counter: NJ-001, NJ-I001, NJ-C001 ... Codes given before this change (EMP-0001 /
# INT-0001) are kept as they are.
EMPLOYEE_KINDS = {
    "employee": ("Permanent employee", "NJ-"),
    "intern": ("Intern", "NJ-I"),
    "consultant": ("Consultant", "NJ-C"),
    "part_time": ("Part-time", "NJ-P"),
    "daily_wage": ("Daily wage", "NJ-D"),
    "advisor": ("Advisor", "NJ-A"),
}
PROBATION_KINDS = ("employee", "part_time")          # the categories that serve a probation period


def kind_error() -> str:
    return "Choose a category: " + ", ".join(label.lower() for label, _ in EMPLOYEE_KINDS.values()) + "."


async def next_employee_code(kind: str) -> str:
    if kind not in EMPLOYEE_KINDS:
        raise ValueError(f"unknown employee category: {kind}")
    prefix = EMPLOYEE_KINDS[kind][1]
    row = await db.hr_counters.find_one_and_update({"_id": f"employee:{prefix}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"{prefix}{int(row['seq']):03d}"
