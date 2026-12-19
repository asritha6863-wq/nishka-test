"""HR step 3B (staff side): invitation, interviews in order, offer, joining.

Flow of a candidate
  applied/shortlisted --invite--> invited --(candidate sends the form)--> HR starts the interviews --> interviewing
  rounds in order: hr -> department_head -> [md, manager-level posts only] -> [chairman, if the vacancy asked for it]
  an interviewer sees the candidate ONLY while it is the turn of their round; "proceed" opens the next round,
  "hold" or "reject" stops the line until HR decides (continue / reject)
  last round proceeds --> interview_complete --> HR sends the offer (PDF) --> offered --> candidate uploads the signed offer --> HR marks Joined
  Joined creates the employee record (code by category: NJ-001 permanent, NJ-I001 intern, NJ-C001 consultant, NJ-P001 part-time,
NJ-D001 daily wage, NJ-A001 advisor) and uses up one opening of the job."""
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from database import db
from helpers import object_storage
from helpers.hr_access import clean_text, has_cap, is_admin, is_hr_manager, link_to, load_actor, notify, now_iso, role_of, today_uae, users_with
from helpers.hr_bank import ensure_bank_indexes, public_view
from helpers.hr_cv_score import clean_cv_text
from helpers.org import ACTIVE_FILTER
from helpers.hr_hiring import (CRITERIA, EMPLOYEE_KINDS, LEVEL_LABEL, RATING_LABEL, RECOMMENDATIONS, rating_label, activate_next, build_rounds, interviewers_for, kind_error, may_conduct, new_token,
                               next_employee_code, offer_letter_pdf, queue_mail)
from routes.hr_portal import MIME, read_upload
from helpers.hr_candidate_status import OFFER_TAKEN, DOC_LABEL, current_docs, doc_state, documents_pending, mail_documents, mail_status

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/hr", tags=["HR · Hiring"])
_indexed = False


async def _ensure():
    global _indexed
    if _indexed:
        return
    await ensure_bank_indexes()
    await db.hr_interviews.create_index("interview_id", unique=True)
    await db.hr_interviews.create_index([("candidate_id", 1), ("seq", 1)])
    await db.hr_interviews.create_index([("status", 1), ("level", 1)])
    await db.hr_employees.create_index("employee_code", unique=True)
    await db.hr_employees.create_index("source_candidate_id", unique=True, sparse=True)
    _indexed = True


def _bad(msg: str, code: int = 422):
    raise HTTPException(status_code=code, detail=msg)


def _hist(u: dict, action: str, note: str = "") -> dict:
    return {"action": action, "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "note": clean_text(note, 1000)}


async def _hr(request: Request) -> dict:
    u = await load_actor(request)
    if not (is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")):
        _bad("Only HR can do this.", 403)
    await _ensure()
    return u


async def _cand(cid: str) -> dict:
    c = await db.hr_candidates.find_one({"candidate_id": cid}, {"_id": 0})
    if not c:
        _bad("Candidate not found.", 404)
    return c


async def _job(job_id: Optional[str]) -> dict:
    j = await db.hr_jobs.find_one({"job_id": job_id}, {"_id": 0}) if job_id else None
    if not j:
        _bad("This candidate is not linked to a job.", 409)
    return j


def _not_on_hold(c: dict):
    if c.get("stage") == "on_hold":
        _bad("This candidate is on hold. HR must resume the application first.", 409)
    if c.get("stage") in ("rejected", "withdrawn"):
        _bad("This candidate is no longer in the process.", 409)


async def _staff_ids() -> List[str]:
    return [x["employee_id"] for x in await users_with(role="hr") + await users_with(cap="recruiter")]


# --------------------------------------------------------------------------- invitation
class InviteIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: Optional[str] = None


@router.post("/candidates/{cid}/invite")
async def invite(cid: str, body: InviteIn, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    j = await _job(c.get("job_id"))
    if c["stage"] not in ("applied", "shortlisted", "invited"):
        _bad("Only a candidate who is still applied, shortlisted or invited can be invited.", 409)
    if j["status"] != "open":
        _bad("This job is closed.", 409)
    token, h = new_token()
    exp = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    again = c["stage"] == "invited"
    row = await db.hr_candidates.find_one_and_update(
        {"candidate_id": cid, "stage": {"$in": ["applied", "shortlisted", "invited"]}},
        {"$set": {"stage": "invited", "portal": {**(c.get("portal") or {}), "token_hash": h, "expires_at": exp, "invited_at": now_iso(), "invited_by": u["employee_id"]}, "updated_at": now_iso()},
         "$push": {"history": _hist(u, "invitation_resent" if again else "invited", body.note or "")}},
        return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    from routes.hr_vacancy import careers_site
    site = careers_site()
    on_site = bool(site) and c.get("source") == "careers_site" and bool(j.get("apply_slug"))
    # candidates who applied on the company careers site fill everything in there (they are signed in); others get the private link + code
    link = f"{site}/candidate.html?job={j['apply_slug']}" if on_site else link_to(f"/candidate/{token}")
    how = ("<p style='font-size:12px;color:#666'>Log in to the careers site with the e-mail address you applied with. The page works for 30 days.</p>" if on_site else
           "<p style='font-size:12px;color:#666'>The link is private and works for 30 days. We send a one-time code to this email address when you open it.</p>")
    queue_mail(c["email"], f"Invitation: {j['title']} at Nishka Jewellery",
               f"<p>Hi {c['full_name'].split()[0]},</p><p>Thank you for your interest in <b>{j['title']}</b>. We would like to take your application further.</p>"
               f"<p>Please open your candidate page to fill in your details, upload your documents and follow the interview steps:</p>"
               f"<p><a href='{link}' style='background:#C04365;color:#fff;padding:10px 18px;border-radius:6px;text-decoration:none'>Open my candidate page</a></p>" + how)
    return {"invited": True, "expires_at": exp, "link": link, "candidate": public_view(row)}


@router.get("/candidates/{cid}/portal")
async def portal_status(cid: str, request: Request):
    await _hr(request)
    c = await _cand(cid)
    p = c.get("portal") or {}
    docs = [{**{k: d[k] for k in ("doc_id", "type", "filename", "kind", "size", "uploaded_at")}, "label": DOC_LABEL.get(d["type"], d["type"]), "state": doc_state(d),
             "review": {k: v for k, v in (d.get("review") or {}).items() if k != "state"}, "replaces": d.get("replaces")}
            for d in c.get("documents", []) if d.get("status") == "current"]
    return {"invited": bool(p.get("token_hash")), "invited_at": p.get("invited_at"), "expires_at": p.get("expires_at"), "last_login_at": p.get("last_login_at"),
            "application": c.get("application") or {}, "application_submitted_at": c.get("application_submitted_at"), "documents": docs,
            "documents_pending": documents_pending(c), "interview_complete": bool(c.get("interview_complete")),
            "messages_unread": await _msgs().unread(cid, for_candidate=False)}


# --------------------------------------------------------------------------- messages with the candidate
def _msgs():
    from helpers import hr_messages
    return hr_messages


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str


@router.get("/candidates/{cid}/messages")
async def candidate_messages(cid: str, request: Request):
    """HR reads the thread; the candidate's messages count as read from now on."""
    await _hr(request)
    await _cand(cid)
    await _msgs().mark_read(cid, by_candidate=False)
    return {"messages": await _msgs().thread(cid, for_candidate=False)}


@router.post("/candidates/{cid}/messages")
async def send_candidate_message(cid: str, body: MessageIn, request: Request):
    """HR writes to the candidate. It shows on the candidate page (careers site or private link); nothing is e-mailed."""
    u = await _hr(request)
    c = await _cand(cid)
    if c.get("stage") in _msgs().CLOSED:
        _bad("This application is closed.", 409)
    text = _msgs().clean(body.text)
    if len(text) < 2:
        _bad("Write your message first.")
    await _msgs().add(cid, "hr", u["employee_id"], u.get("name") or u["employee_id"], text)
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$push": {"history": _hist(u, "message_sent", text[:200])}, "$set": {"updated_at": now_iso()}})
    return {"messages": await _msgs().thread(cid, for_candidate=False)}


class DocReviewIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    decision: str                             # approve | reupload
    remark: Optional[str] = None              # required for reupload; the candidate sees it


@router.post("/candidates/{cid}/documents/{doc_id}/review")
async def review_document(cid: str, doc_id: str, body: DocReviewIn, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    if c["stage"] in ("joined", "rejected", "withdrawn"):
        _bad("This application is closed.", 409)
    d = next((x for x in c.get("documents", []) if x["doc_id"] == doc_id and x.get("status") == "current"), None)
    if not d:
        _bad("Document not found. It may have been replaced: refresh the page.", 404)
    if body.decision not in ("approve", "reupload"):
        _bad("Choose approve or ask for a new upload.")
    remark = clean_text(body.remark, 500)
    if body.decision == "reupload" and len(remark) < 5:
        _bad("Write a short message for the candidate saying what is wrong (they will see it).")
    state = "approved" if body.decision == "approve" else "reupload"
    review = {"state": state, "remark": remark if state == "reupload" else "", "by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso()}
    label = DOC_LABEL.get(d["type"], d["type"])
    res = await db.hr_candidates.update_one({"candidate_id": cid, "documents": {"$elemMatch": {"doc_id": doc_id, "status": "current"}}},
                                            {"$set": {"documents.$.review": review, "updated_at": now_iso()},
                                             "$push": {"history": _hist(u, f"document_{state}", f"{label}{': ' + remark if remark else ''}")}})
    if not res.matched_count:
        _bad("The document changed in the meantime. Refresh the page.", 409)
    row = await _cand(cid)
    if state == "reupload":
        mail_documents(row, "reupload", d, remark)
    elif not documents_pending(row) and all(doc_state(x) == "approved" for x in current_docs(row)):
        mail_documents(row, "all_approved")
    return {"doc_id": doc_id, "state": state, "documents_pending": documents_pending(row)}


@router.get("/candidates/{cid}/documents/{doc_id}")
async def hr_document(cid: str, doc_id: str, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    d = next((x for x in c.get("documents", []) if x["doc_id"] == doc_id), None)
    got = object_storage.get_object(d["path"]) if d else None
    if not d or not got:
        _bad("Document not found.", 404)
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$push": {"history": _hist(u, "document_opened", d["type"])}})
    return Response(content=got[0], media_type=MIME[d["kind"]], headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(d['filename'])}", "Cache-Control": "private, no-store"})


# --------------------------------------------------------------------------- interviews: HR side
@router.post("/candidates/{cid}/interviews/start")
async def start_interviews(cid: str, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    j = await _job(c.get("job_id"))
    if c["stage"] != "invited":
        _bad("Invite the candidate first." if c["stage"] in ("applied", "shortlisted") else "The interviews already started or the candidate is no longer in the process.", 409)
    if not c.get("application_submitted_at"):
        _bad("The candidate has not sent the application form yet.", 409)
    if await db.hr_interviews.count_documents({"candidate_id": cid}):
        _bad("The interviews already started.", 409)
    rounds = build_rounds(c, j)
    if not rounds:
        _bad("This job has no interview levels.", 409)
    for r in rounds:
        await db.hr_interviews.insert_one(r)
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": "invited"}, {"$set": {"stage": "interviewing", "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, "interviews_started")}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    first = await activate_next(cid)
    await _tell_interviewers(first, c, j)
    mail_status(row, "interviews_started", j["title"])
    return {"rounds": await _rounds(cid), "candidate": public_view(row)}


async def _tell_interviewers(rnd: Optional[dict], c: dict, j: dict, when: Optional[str] = None):
    if not rnd:
        return
    people = await interviewers_for(rnd["level"], j, rnd)
    await notify([p["employee_id"] for p in people], "Interview: it is your turn",
                 f"{c['full_name']} · {j['job_code']} {j['title']}: {rnd['label']}" + (f" on {when}." if when else "."), ref_type="hr_interview",
                 ref_id=rnd["interview_id"], path=f"/hr/interviews/{rnd['interview_id']}", email=True)


async def _rounds(cid: str) -> List[dict]:
    return await db.hr_interviews.find({"candidate_id": cid}, {"_id": 0}).sort("seq", 1).to_list(10)


@router.get("/candidates/{cid}/interviews")
async def candidate_interviews(cid: str, request: Request):
    await _hr(request)
    await _cand(cid)
    return {"rounds": await _rounds(cid)}


class ScheduleIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    at: str                                   # ISO date-time, Dubai time if no offset
    mode: str = "in_person"                  # in_person | video | phone
    place: str = ""                          # address, or the video link / phone number
    note: Optional[str] = None               # for the interviewers (the candidate does not see it)
    map_url: Optional[str] = None            # Google Maps link of the place (candidate sees it)
    contact_name: Optional[str] = None       # whom the candidate asks for on arrival
    contact_phone: Optional[str] = None
    directions: Optional[str] = None         # for the candidate: floor, parking, what to bring


@router.put("/interviews/{iid}/schedule")
async def schedule(iid: str, body: ScheduleIn, request: Request):
    u = await _hr(request)
    r = await db.hr_interviews.find_one({"interview_id": iid}, {"_id": 0})
    if not r:
        _bad("Interview not found.", 404)
    if r["status"] not in ("pending", "active"):
        _bad("This interview is already finished.", 409)
    _not_on_hold(await _cand(r["candidate_id"]))
    sch, at = _check_schedule(body, u)
    await db.hr_interviews.update_one({"interview_id": iid}, {"$set": {"schedule": sch}})
    c = await _cand(r["candidate_id"])
    j = await _job(r["job_id"])
    await _tell_schedule(r, c, j, sch, at)
    return {"interview_id": iid, "schedule": sch}


def _check_schedule(body: "ScheduleIn", u: dict) -> tuple:
    """(schedule document, time) from HR's answer; raises a readable error. Used by Set the time and by the HR round's Proceed step."""
    if body.mode not in ("in_person", "video", "phone"):
        _bad("Choose in person, video or phone.")
    try:
        at = datetime.fromisoformat((body.at or "").strip())
    except ValueError:
        _bad("Enter the date and time as YYYY-MM-DD HH:MM.")
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone(timedelta(hours=4)))
    if at < datetime.now(timezone.utc):
        _bad("The interview time cannot be in the past.")
    map_url = (body.map_url or "").strip()[:500]
    if map_url and not re.match(r"^https?://", map_url, re.I):
        _bad("The map link must start with http:// or https://")
    sch = {"at": at.isoformat(), "mode": body.mode, "place": clean_text(body.place, 200), "note": clean_text(body.note, 300), "by": u["employee_id"], "set_at": now_iso(),
           # shown to the candidate when they open the interview on their candidate page
           "map_url": map_url, "contact_name": clean_text(body.contact_name, 80), "contact_phone": re.sub(r"[^\d+ ]", "", body.contact_phone or "")[:20],
           "directions": clean_text(body.directions, 500)}
    return sch, at


async def _tell_schedule(r: dict, c: dict, j: dict, sch: dict, at: datetime, *, interviewers: bool = True):
    when = at.astimezone(timezone(timedelta(hours=4))).strftime("%A %d %B %Y at %H:%M (Dubai time)")
    queue_mail(c["email"], f"Interview: {j['title']}", f"<p>Hi {c['full_name'].split()[0]},</p><p>Your <b>{r['label']}</b> for <b>{j['title']}</b> is on <b>{when}</b>.</p>"
                                                      f"<p>{'Place' if sch['mode'] == 'in_person' else 'Link / number'}: {sch['place'] or 'we will confirm'}</p><p>You can also see this on your candidate page.</p>")
    if interviewers:
        people = await interviewers_for(r["level"], j, r)
        await notify([p["employee_id"] for p in people], "Interview time set", f"{c['full_name']} · {r['label']} · {when}", ref_type="hr_interview", ref_id=r["interview_id"],
                     path=f"/hr/interviews/{r['interview_id']}", email=False)
    return when


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    action: str                               # continue | reject
    note: Optional[str] = None


@router.post("/interviews/{iid}/decide")
async def decide(iid: str, body: DecideIn, request: Request):
    """After an interviewer says 'hold' or 'reject', HR decides: carry on to the next round, or reject the candidate."""
    u = await _hr(request)
    r = await db.hr_interviews.find_one({"interview_id": iid}, {"_id": 0})
    if not r:
        _bad("Interview not found.", 404)
    if not r.get("decision_needed"):
        _bad("This interview does not wait for a decision.", 409)
    if body.action not in ("continue", "reject"):
        _bad("Choose continue or reject.")
    note = clean_text(body.note, 1000)
    if len(note) < 3:
        _bad("Write a note saying why.")
    c = await _cand(r["candidate_id"])
    _not_on_hold(c)
    j = await _job(r["job_id"])
    claimed = await db.hr_interviews.find_one_and_update({"interview_id": iid, "decision_needed": True}, {"$set": {"decision_needed": False, "decision": {"action": body.action, "note": note, "by": u["employee_id"], "at": now_iso()}}},
                                                         return_document=ReturnDocument.AFTER)
    if not claimed:
        _bad("A decision was already taken. Refresh the page.", 409)
    if body.action == "reject":
        from routes.hr_recruitment import _reject          # one place for rejecting: reason kept for the reports, candidate e-mailed
        await _reject(u, c, "interview", note)
        return {"candidate_stage": "rejected"}
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, "interview_continue", note)}})
    nxt = await activate_next(c["candidate_id"])
    if nxt:
        await _tell_interviewers(nxt, c, j)
    else:
        await _finish_if_done(c, j)
    return {"candidate_stage": "interviewing", "next": nxt["interview_id"] if nxt else None}


async def _set_chairman_round(c: dict, want: bool, u: dict, why: str) -> str:
    """Add (want=True) or skip (want=False) the Chairman interview of one candidate. Returns what changed, '' when nothing did.
    Adding puts the round last; a skipped one comes back. It does not open the round: the caller runs activate_next."""
    rnd = await db.hr_interviews.find_one({"candidate_id": c["candidate_id"], "level": "chairman"}, {"_id": 0})
    if want:
        if rnd and rnd["status"] in ("pending", "active", "done"):
            return ""
        if rnd:   # skipped before: bring it back
            await db.hr_interviews.update_one({"interview_id": rnd["interview_id"]}, {"$set": {"status": "pending", "decision_needed": False}, "$unset": {"skipped_note": ""}})
        else:
            last = await db.hr_interviews.find_one({"candidate_id": c["candidate_id"]}, {"_id": 0, "seq": 1, "job_id": 1}, sort=[("seq", -1)])
            seq = (last or {}).get("seq", 0) + 1
            await db.hr_interviews.insert_one({"interview_id": f"{c['candidate_id']}-{seq}", "candidate_id": c["candidate_id"], "job_id": c["job_id"], "level": "chairman",
                                               "label": LEVEL_LABEL["chairman"], "seq": seq, "status": "pending", "decision_needed": False, "schedule": None, "evaluation": None,
                                               "created_at": now_iso(), "added_by": u["employee_id"]})
        await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"interview_complete": False, "updated_at": now_iso()},
                                                                                "$push": {"history": _hist(u, "chairman_round_added", why)}})
        return "added"
    if not rnd or rnd["status"] not in ("pending", "active"):
        return ""
    await db.hr_interviews.update_one({"interview_id": rnd["interview_id"]}, {"$set": {"status": "skipped", "decision_needed": False, "skipped_note": why}})
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, "chairman_round_skipped", why)}})
    return "skipped"


NEXT_STEP = {"chairman": "Chairman interview", "md": "Managing Director interview", "department_head": "another Department Head interview",
             "offer": "no more interviews, go to the offer"}


async def _role_people(role: str) -> List[dict]:
    return [{"employee_id": p["employee_id"], "name": p.get("name") or p["employee_id"], "department": role.upper() if role == "md" else role.title()}
            for p in await users_with(role=role)]


async def _step_person(step: str, eid: Optional[str], request: Request) -> Optional[dict]:
    """The person suggested (or chosen) for a next step, checked: a department head for another Department Head interview (required),
    someone with the Chairman / MD role for those (optional: anyone with the role may take it)."""
    eid = (eid or "").strip()
    if step == "offer":
        return None
    if step == "department_head":
        if not eid:
            _bad("Choose which department head takes the next interview.")
        p = {x["employee_id"]: x for x in await _department_head_items()}.get(eid)
        if not p:
            _bad("Choose a department head from the list.")
        return p
    if not eid:
        return None
    p = {x["employee_id"]: x for x in await _role_people(step)}.get(eid)
    if not p:
        _bad(f"Choose a person with the {'Chairman' if step == 'chairman' else 'MD'} role.")
    return p


@router.get("/interviews/{iid}/next-step-options")
async def next_step_options(iid: str, request: Request):
    """What the interviewer may suggest as the next step, and the people for each (for the interviewer, who is not always HR)."""
    u = await load_actor(request)
    await _my_round(u, iid, need_turn=False)
    return {"steps": [{"key": k, "label": v} for k, v in NEXT_STEP.items()], "department_head": await _department_head_items(),
            "chairman": await _role_people("chairman"), "md": await _role_people("md")}


class NextStepIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    step: str                     # chairman | md | department_head | offer
    person: Optional[str] = None
    note: Optional[str] = None


@router.post("/interviews/{iid}/next-step")
async def confirm_next_step(iid: str, body: NextStepIn, request: Request):
    """HR confirms (or changes) the next step after an interviewer passed the candidate on with a suggestion.
    offer: every remaining round is skipped and the interviews are complete. Otherwise that round comes next (added if the job has none),
    given to the chosen person; HR then sets its time as usual."""
    u = await _hr(request)
    r = await db.hr_interviews.find_one({"interview_id": iid}, {"_id": 0})
    if not r:
        _bad("Interview not found.", 404)
    if r["status"] != "done" or not r.get("decision_needed"):
        _bad("This interview does not wait for HR.", 409)
    if (r.get("evaluation") or {}).get("recommendation") != "proceed":
        _bad("The interviewer did not pass the candidate on. Use Continue or Reject.", 409)
    if body.step not in NEXT_STEP:
        _bad("Choose the next step.")
    c = await _cand(r["candidate_id"])
    _not_on_hold(c)
    if c["stage"] != "interviewing":
        _bad("The candidate is no longer in the interviews.", 409)
    j = await _job(r["job_id"])
    person = await _step_person(body.step, body.person, request)
    claimed = await db.hr_interviews.find_one_and_update({"interview_id": iid, "decision_needed": True},
                                                         {"$set": {"decision_needed": False, "decision": {"action": "next_step", "step": body.step, "person": (person or {}).get("employee_id"),
                                                                                                          "note": clean_text(body.note, 500), "by": u["employee_id"], "by_name": u.get("name"), "at": now_iso()}}})
    if not claimed:
        _bad("HR already decided. Refresh the page.", 409)
    pending = await db.hr_interviews.find({"candidate_id": c["candidate_id"], "status": "pending"}, {"_id": 0}).sort("seq", 1).to_list(20)
    label = NEXT_STEP[body.step]
    if body.step == "offer":
        for p in pending:
            await db.hr_interviews.update_one({"interview_id": p["interview_id"], "status": "pending"}, {"$set": {"status": "skipped", "skipped_note": "HR: no more interviews"}})
        await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, "next_step:offer", clean_text(body.note, 300))}})
        await _finish_if_done(c, j)
        return {"step": "offer", "rounds": await _rounds(c["candidate_id"])}
    # the chosen round comes straight after this one: an existing pending round of that level moves up, or a new one is added
    same = next((p for p in pending if p["level"] == body.step), None)
    first_seq = pending[0]["seq"] if pending else None
    seq = r["seq"] + 1 if first_seq is None else (r["seq"] + first_seq) / 2
    fields = {"status": "pending", "decision_needed": False}
    if person:
        fields.update({"assigned_to": person["employee_id"], "assigned_name": person["name"], "assigned_department": person.get("department"),
                       "assigned_by": u["employee_id"], "assigned_at": now_iso()})
    if same:
        await db.hr_interviews.update_one({"interview_id": same["interview_id"]}, {"$set": {**fields, "seq": seq if same["seq"] != first_seq else same["seq"]}})
        target = same["interview_id"]
    else:
        n = await db.hr_interviews.count_documents({"candidate_id": c["candidate_id"]}) + 1
        target = f"{c['candidate_id']}-x{n}"
        lbl = LEVEL_LABEL.get(body.step, "Interview")
        if body.step == "department_head" and await db.hr_interviews.count_documents({"candidate_id": c["candidate_id"], "level": "department_head"}):
            lbl = f"Department Head interview ({person['department']})" if person else "Second Department Head interview"
        await db.hr_interviews.insert_one({"interview_id": target, "candidate_id": c["candidate_id"], "job_id": c["job_id"], "level": body.step, "label": lbl, "seq": seq,
                                           "schedule": None, "evaluation": None, "created_at": now_iso(), "added_by": u["employee_id"], **fields})
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"interview_complete": False, "updated_at": now_iso()},
                                                                            "$push": {"history": _hist(u, f"next_step:{body.step}", (person or {}).get("name") or "")}})
    nxt = await activate_next(c["candidate_id"])
    if nxt:
        await _tell_interviewers(nxt, c, j)
    return {"step": body.step, "interview_id": target, "next": (nxt or {}).get("interview_id"), "rounds": await _rounds(c["candidate_id"]), "label": label}


class ChairmanIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    action: str                 # add | skip
    note: Optional[str] = None


@router.post("/candidates/{cid}/chairman-round")
async def chairman_round(cid: str, body: ChairmanIn, request: Request):
    """HR adds or skips the Chairman interview (for example after the Department Head's suggestion)."""
    u = await _hr(request)
    c = await _cand(cid)
    j = await _job(c.get("job_id"))
    if body.action not in ("add", "skip"):
        _bad("Choose add or skip.")
    if c["stage"] != "interviewing":
        _bad("The Chairman interview can be changed only while the candidate is in the interviews.", 409)
    done = await _set_chairman_round(c, body.action == "add", u, clean_text(body.note, 300) or "by HR")
    if not done:
        _bad("The Chairman interview is already " + ("there." if body.action == "add" else "done or not there."), 409)
    nxt = await activate_next(cid)
    if nxt:
        await _tell_interviewers(nxt, c, j)
    else:
        await _finish_if_done(c, j)
    return {"changed": done, "rounds": await _rounds(cid)}


async def _finish_if_done(c: dict, j: dict):
    left = await db.hr_interviews.count_documents({"candidate_id": c["candidate_id"], "status": {"$in": ["pending", "active"]}})
    if left == 0:
        await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$set": {"interview_complete": True, "updated_at": now_iso()},
                                                                                "$push": {"history": {"action": "interviews_complete", "by": "system", "by_name": "System", "at": now_iso(), "note": ""}}})
        mail_status(c, "interviews_done", j["title"])
        await notify(await _staff_ids(), "Interviews finished", f"{c['full_name']} · {j['job_code']} {j['title']}: every round is done. You can send the offer.", ref_type="hr_candidate",
                     ref_id=c["candidate_id"], path=f"/hr/candidates/{c['candidate_id']}", email=False)


# --------------------------------------------------------------------------- interviews: the interviewer's side
async def _my_round(u: dict, iid: str, *, need_turn: bool):
    r = await db.hr_interviews.find_one({"interview_id": iid}, {"_id": 0})
    if not r:
        _bad("Interview not found.", 404)
    j = await db.hr_jobs.find_one({"job_id": r["job_id"]}, {"_id": 0})
    hr_side = is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")
    mine = bool(j) and await may_conduct(u, r["level"], j, r)
    done_by_me = r["status"] == "done" and (r.get("evaluation") or {}).get("by") == u["employee_id"]
    if not (hr_side or (mine and (r["status"] == "active" or done_by_me))):
        _bad("Interview not found.", 404)                      # not their turn: they are not told the candidate exists
    if need_turn and not (mine and r["status"] == "active"):
        _bad("It is not your turn for this interview." if hr_side else "Interview not found.", 409 if hr_side else 404)
    return r, j


# --------------------------------------------------------------------------- HR chooses the Department Head of a round
@router.get("/interviewers/department-heads")
async def department_heads(request: Request):
    """The head of every department, for HR to pick who interviews (see _department_head_items)."""
    await _hr(request)
    return {"items": await _department_head_items()}


async def _department_head_items() -> List[dict]:
    """Same rule as the rest of the app (helpers/org.py): the HOD set on the Departments master, else the senior-most active member."""
    from helpers.org import build_department_head_map
    explicit = {}
    async for m in db.masters.find({"master_type": "department"}, {"_id": 0, "value": 1, "metadata": 1}):
        if m.get("value") and (m.get("metadata") or {}).get("hod_id"):
            explicit[m["value"]] = m["metadata"]["hod_id"]
    by_person: dict = {}
    for dept, hid in (await build_department_head_map(auto_infer=True)).items():
        if not hid:
            continue
        x = by_person.setdefault(hid, {"employee_id": hid, "departments": [], "set": False})
        x["departments"].append(dept)
        x["set"] = x["set"] or explicit.get(dept) == hid
    out = []
    for hid, x in by_person.items():
        p = await db.users.find_one({"employee_id": hid, **ACTIVE_FILTER}, {"_id": 0, "employee_id": 1, "name": 1})
        if p:
            out.append({"employee_id": hid, "name": p.get("name") or hid, "department": ", ".join(sorted(x["departments"])),
                        "set_in_master": x["set"]})
    out.sort(key=lambda x: (not x["set_in_master"], x["department"], x["name"]))
    return out


@router.get("/interviewers/hr-staff")
async def hr_staff(request: Request):
    """HR Managers and recruiters, for HR to pick who takes the HR interview."""
    await _hr(request)
    seen, out = set(), []
    for p in await users_with(role="hr") + await users_with(cap="recruiter"):
        if p["employee_id"] in seen:
            continue
        seen.add(p["employee_id"])
        out.append({"employee_id": p["employee_id"], "name": p.get("name") or p["employee_id"], "department": "HR Manager" if role_of(p) == "hr" else "Recruiter"})
    out.sort(key=lambda x: x["name"])
    return {"items": out}


@router.get("/jobs/{job_id}/interview-ranking")
async def interview_ranking(job_id: str, request: Request):
    """Candidates of one job in order of their interview results so far (average of the finished rounds)."""
    await _hr(request)
    await _job(job_id)
    by: dict = {}
    async for r in db.hr_interviews.find({"job_id": job_id, "status": "done", "evaluation": {"$ne": None}}, {"_id": 0, "candidate_id": 1, "label": 1, "evaluation": 1}):
        by.setdefault(r["candidate_id"], []).append(r)
    rows = []
    for cid, rs in by.items():
        c = await db.hr_candidates.find_one({"candidate_id": cid}, {"_id": 0, "full_name": 1, "stage": 1})
        if not c or c.get("stage") == "withdrawn":
            continue
        pct = round(sum(x["evaluation"]["total_percent"] for x in rs) / len(rs), 1)
        rows.append({"candidate_id": cid, "full_name": c["full_name"], "stage": c.get("stage"), "rounds_done": len(rs), "average_percent": pct,
                     "rating": rating_label(pct / 20), "rounds": [{"label": x["label"], "rating": x["evaluation"].get("rating") or rating_label(x["evaluation"]["total_percent"] / 20),
                                                                  "recommendation": x["evaluation"]["recommendation"]} for x in rs]})
    rows.sort(key=lambda x: (-x["average_percent"], -x["rounds_done"], x["full_name"]))
    for i, x in enumerate(rows, 1):
        x["rank"] = i
    return {"items": rows, "total": len(rows)}


class InterviewerIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    employee_id: Optional[str] = None        # empty = back to the normal rule (HR staff / the head of the job's own department)


@router.put("/interviews/{iid}/interviewer")
async def set_interviewer(iid: str, body: InterviewerIn, request: Request):
    """HR gives a round to one person: the HR round to an HR Manager / recruiter, the Department Head round to a department head
    (or clears it, back to the normal rule). Only for a round that has not been done."""
    u = await _hr(request)
    r = await db.hr_interviews.find_one({"interview_id": iid}, {"_id": 0})
    if not r:
        _bad("Interview not found.", 404)
    if r["level"] not in ("hr", "department_head"):
        _bad("Only the HR and Department Head rounds can be given to a chosen person.", 409)
    if r["status"] not in ("pending", "active"):
        _bad("This interview is already finished.", 409)
    eid = (body.employee_id or "").strip()
    if eid:
        heads = {x["employee_id"]: x for x in ((await hr_staff(request))["items"] if r["level"] == "hr" else await _department_head_items())}
        if eid not in heads:
            _bad("Choose a person from the list.")
        upd = {"$set": {"assigned_to": eid, "assigned_name": heads[eid]["name"], "assigned_department": heads[eid]["department"], "assigned_by": u["employee_id"], "assigned_at": now_iso()}}
    else:
        upd = {"$unset": {"assigned_to": "", "assigned_name": "", "assigned_department": ""}, "$set": {"assigned_by": u["employee_id"], "assigned_at": now_iso()}}
    row = await db.hr_interviews.find_one_and_update({"interview_id": iid, "status": {"$in": ["pending", "active"]}}, upd, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This interview has just changed. Refresh the page.", 409)
    c = await _cand(r["candidate_id"])
    j = await _job(r["job_id"])
    who = row.get("assigned_name") or ("HR staff" if row["level"] == "hr" else "the head of " + (j.get("department") or "the department"))
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, "interviewer_assigned", f"{r['label']}: {who}")}})
    if row["status"] == "active":   # it is their turn now: tell the person who will interview
        people = await interviewers_for(row["level"], j, row)
        await notify([p["employee_id"] for p in people], "Interview: it is your turn", f"{c['full_name']} · {j['job_code']} {j['title']}: {row['label']}.", ref_type="hr_interview",
                     ref_id=iid, path=f"/hr/interviews/{iid}", email=False)
    return {"interview": row}


@router.get("/my-interviews")
async def my_interviews(request: Request):
    u = await load_actor(request)
    out = []
    async for r in db.hr_interviews.find({"status": {"$in": ["active", "done"]}}, {"_id": 0}).sort("activated_at", -1):
        if r["status"] == "done" and (r.get("evaluation") or {}).get("by") != u["employee_id"]:
            continue
        j = await db.hr_jobs.find_one({"job_id": r["job_id"]}, {"_id": 0, "department": 1, "title": 1, "job_code": 1})
        if not j or not await may_conduct(u, r["level"], j, r):
            continue
        c = await db.hr_candidates.find_one({"candidate_id": r["candidate_id"]}, {"_id": 0, "full_name": 1})
        out.append({"interview_id": r["interview_id"], "candidate_id": r["candidate_id"], "label": r["label"], "level": r["level"], "status": r["status"], "schedule": r.get("schedule"), "candidate_name": (c or {}).get("full_name"),
                    "job_title": j["title"], "job_code": j["job_code"], "recommendation": (r.get("evaluation") or {}).get("recommendation")})
    out.sort(key=lambda x: (x["status"] != "active", x["job_code"]))
    return {"items": out, "waiting": sum(1 for x in out if x["status"] == "active")}


@router.get("/interviews/{iid}")
async def interview_detail(iid: str, request: Request):
    u = await load_actor(request)
    r, j = await _my_round(u, iid, need_turn=False)
    c = await _cand(r["candidate_id"])
    hr_side = is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")
    app = c.get("application") or {}
    view = {"interview": {k: r.get(k) for k in ("interview_id", "label", "level", "seq", "status", "schedule", "evaluation", "decision_needed")},
            "job": {k: j.get(k) for k in ("job_code", "title", "department")},
            "candidate": {"full_name": c["full_name"], "email": c["email"], "phone": app.get("phone"), "nationality": app.get("nationality"), "current_location": app.get("current_location"),
                          "current_employer": app.get("current_employer"), "notice_period": app.get("notice_period"), "expected_salary": app.get("expected_salary"),
                          "languages": app.get("languages") or [], "cv_score": (c.get("score") or {}).get("total"), "cv_excerpt": clean_cv_text(c.get("cv_text") or "")[:2500]},
            "criteria": list(CRITERIA), "rating_labels": RATING_LABEL, "can_submit": r["status"] == "active" and await may_conduct(u, r["level"], j, r)}
    if hr_side:
        view["all_rounds"] = await _rounds(c["candidate_id"])
    # the reviews of the rounds before this one (e.g. HR's review for the Department Head), so the next interviewer builds on them.
    # Later rounds stay hidden; only finished rounds with an evaluation are shown.
    earlier = await db.hr_interviews.find({"candidate_id": c["candidate_id"], "seq": {"$lt": r["seq"]}, "status": "done", "evaluation": {"$ne": None}},
                                          {"_id": 0, "seq": 1, "label": 1, "level": 1, "schedule": 1, "evaluation": 1}).sort("seq", 1).to_list(10)
    view["earlier_reviews"] = [{"seq": x["seq"], "label": x["label"], "level": x["level"], "at": (x.get("schedule") or {}).get("at"),
                                **{k: x["evaluation"].get(k) for k in ("ratings", "marks", "rating", "total_percent", "recommendation", "comments", "by_name", "chairman", "next_step", "next_person_name")},
                                "submitted_at": x["evaluation"].get("at")} for x in earlier]
    return view


@router.get("/interviews/{iid}/cv")
async def interview_cv(iid: str, request: Request):
    u = await load_actor(request)
    r, _ = await _my_round(u, iid, need_turn=False)
    c = await _cand(r["candidate_id"])
    got = object_storage.get_object(c["cv"]["path"])
    if not got:
        _bad("The CV file could not be found.", 404)
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, "cv_opened_in_interview", r["label"])}})
    name = f"{re.sub(r'[^A-Za-z0-9 _-]', '', c['full_name']).strip() or 'cv'}.{c['cv']['kind']}"
    return Response(content=got[0], media_type="application/pdf" if c["cv"]["kind"] == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}", "Cache-Control": "private, no-store"})


class EvalIn(BaseModel):
    """ratings = {criterion: 1..5} (Poor .. Excellent), the way HR and department heads rate now.
    The four 0-10 mark fields are still accepted from older screens."""
    model_config = ConfigDict(extra="forbid")
    ratings: Optional[dict] = None
    next_interviewer: Optional[str] = None   # HR round + proceed: the department head who takes the next (Department Head) round
    next_schedule: Optional[dict] = None     # HR round + proceed: date, time and place of that next round (same fields as Set the time)
    chairman: Optional[str] = None           # older screens: "needed" (= next_step chairman) | "not_needed" (= next_step offer)
    next_step: Optional[str] = None          # Department Head (or later) round + proceed: chairman | md | department_head | offer (HR confirms)
    next_person: Optional[str] = None        # who they suggest for that step (required for another department head)
    communication: Optional[float] = Field(default=None, ge=0, le=10)
    knowledge: Optional[float] = Field(default=None, ge=0, le=10)
    experience: Optional[float] = Field(default=None, ge=0, le=10)
    attitude: Optional[float] = Field(default=None, ge=0, le=10)
    recommendation: str
    comments: str


@router.post("/interviews/{iid}/submit")
async def submit_evaluation(iid: str, body: EvalIn, request: Request):
    u = await load_actor(request)
    r, j = await _my_round(u, iid, need_turn=True)
    _not_on_hold(await _cand(r["candidate_id"]))
    if body.recommendation not in RECOMMENDATIONS:
        _bad("Choose proceed, hold or reject.")
    comments = clean_text(body.comments, 3000)
    if len(comments) < 5:
        _bad("Write your comments (at least 5 characters).")
    # the Department Head (or a later interviewer) suggests the next step; HR confirms it. ("chairman" is the older field: needed / not needed)
    step = (body.next_step or "").strip() or {"needed": "chairman", "not_needed": "offer"}.get((body.chairman or "").strip())
    step_person = None
    if step:
        if r["level"] == "hr":
            _bad("In the HR round choose the next interviewer below, not a next step.")
        if step not in NEXT_STEP:
            _bad("Choose the next step.")
        if body.recommendation != "proceed":
            _bad("Suggest a next step only when the candidate proceeds.")
        step_person = await _step_person(step, body.next_person, request)
    # HR round passed on: the HR interviewer may choose the department head for the next round in the same step (checked before anything is saved)
    pick, nxt_round, nxt_sch = None, None, None
    if (body.next_interviewer or "").strip() or body.next_schedule:
        if body.recommendation != "proceed":
            _bad("Choose the next interviewer and time only when the candidate proceeds.")
        nxt_round = await db.hr_interviews.find_one({"candidate_id": r["candidate_id"], "seq": {"$gt": r["seq"]}, "status": "pending"}, {"_id": 0}, sort=[("seq", 1)])
        if not nxt_round:
            _bad("There is no next interview round.", 409)
    if (body.next_interviewer or "").strip():
        if nxt_round["level"] != "department_head":
            _bad("The next round is not a Department Head interview.", 409)
        heads = {x["employee_id"]: x for x in await _department_head_items()}
        pick = heads.get(body.next_interviewer.strip())
        if not pick:
            _bad("Choose a department head from the list.")
    if body.next_schedule:
        if not (is_admin(u) or is_hr_manager(u) or has_cap(u, "recruiter")):
            _bad("Only HR sets the time of the next interview.", 403)
        try:
            nxt_sch = _check_schedule(ScheduleIn(**body.next_schedule), u)
        except ValueError:
            _bad("Enter the date and time of the next interview.")
    if body.ratings is not None:
        ratings = {}
        for k in CRITERIA:
            v = body.ratings.get(k)
            if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 5:
                _bad(f"Rate {k.replace('_', ' ')} from Poor (1) to Excellent (5).")
            ratings[k] = v
        avg = round(sum(ratings.values()) / len(CRITERIA), 2)
        total = round(sum(ratings.values()) / (5 * len(CRITERIA)) * 100, 1)
        marks = {k: v * 2 for k, v in ratings.items()}                 # the same numbers on the old 0-10 scale (reports read marks)
        extra = {"ratings": ratings, "scale": 5, "rating_avg": avg, "rating": rating_label(avg)}
    else:
        if any(getattr(body, k) is None for k in CRITERIA):
            _bad("Rate every point before you send.")
        marks = {k: getattr(body, k) for k in CRITERIA}
        total = round(sum(marks.values()) / (10 * len(CRITERIA)) * 100, 1)
        extra = {"rating": rating_label(total / 20)}
    ev = {"marks": marks, "total_percent": total, **extra, "recommendation": body.recommendation, "comments": comments, "by": u["employee_id"], "by_name": u.get("name"), "at": now_iso(),
          **({"next_step": step, "next_person": (step_person or {}).get("employee_id"), "next_person_name": (step_person or {}).get("name")} if step else {})}
    stop = body.recommendation != "proceed" or bool(step)        # a suggested next step waits for HR
    row = await db.hr_interviews.find_one_and_update({"interview_id": iid, "status": "active"}, {"$set": {"status": "done", "evaluation": ev, "decision_needed": stop}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This interview was already submitted. Refresh the page.", 409)
    c = await _cand(r["candidate_id"])
    await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, f"interview:{r['level']}:{body.recommendation}", f"{total}%")}})
    if stop:
        if step:
            who = f" by {step_person['name']}" if step_person else ""
            await notify(list(dict.fromkeys(await _staff_ids() + [x for x in [r.get("assigned_by")] if x and x != u["employee_id"]])), "Next step to confirm",
                         f"{c['full_name']} · {r['label']} by {u.get('name') or u['employee_id']}: PROCEED, rated {ev['rating']}. Suggested next step: {NEXT_STEP[step]}{who}. "
                         "Confirm it on the candidate's page.", ref_type="hr_interview", ref_id=iid, path=f"/hr/candidates/{c['candidate_id']}", email=False)
            return {"interview": row, "next": None, "needs_hr_decision": True, "suggestion": {"step": step, "person": step_person}}
        await notify(await _staff_ids(), "Interview needs your decision", f"{c['full_name']} · {r['label']}: the interviewer says {body.recommendation.upper()}, rated {ev['rating']}. Decide whether to continue.",
                     ref_type="hr_interview", ref_id=iid, path=f"/hr/candidates/{c['candidate_id']}", email=True)
        return {"interview": row, "next": None, "needs_hr_decision": True}
    if pick and nxt_round:   # give the next round to the chosen department head before it opens, so only they are told
        await db.hr_interviews.update_one({"interview_id": nxt_round["interview_id"], "status": "pending"},
                                          {"$set": {"assigned_to": pick["employee_id"], "assigned_name": pick["name"], "assigned_department": pick["department"],
                                                    "assigned_by": u["employee_id"], "assigned_at": now_iso()}})
        await db.hr_candidates.update_one({"candidate_id": c["candidate_id"]}, {"$push": {"history": _hist(u, "interviewer_assigned", f"{nxt_round['label']}: {pick['name']}")}})
    when_next = None
    if nxt_sch and nxt_round:   # HR set the next round's date and time in the same step
        await db.hr_interviews.update_one({"interview_id": nxt_round["interview_id"]}, {"$set": {"schedule": nxt_sch[0]}})
        fresh = await db.hr_interviews.find_one({"interview_id": nxt_round["interview_id"]}, {"_id": 0})
        when_next = await _tell_schedule(fresh, c, j, nxt_sch[0], nxt_sch[1], interviewers=False)   # the interviewer hears it in "your turn" below
    nxt = await activate_next(c["candidate_id"])
    if nxt:
        await _tell_interviewers(nxt, c, j, when_next)
    else:
        await _finish_if_done(c, j)
    # the round's result goes back to HR (and to the HR person who assigned it), so HR can plan the next step / the next candidate
    nxt_txt = (f" Next: {nxt['label']}" + (f" on {when_next}" if when_next else "") + ".") if nxt else " Every interview round is done."
    await notify(list(dict.fromkeys(await _staff_ids() + [x for x in [r.get("assigned_by")] if x and x != u["employee_id"]])),
                 "Interview finished", f"{c['full_name']} · {r['label']} by {u.get('name') or u['employee_id']}: PROCEED, rated {ev['rating']}.{nxt_txt}",
                 ref_type="hr_interview", ref_id=iid, path=f"/hr/candidates/{c['candidate_id']}", email=False)
    return {"interview": row, "next": nxt["interview_id"] if nxt else None, "needs_hr_decision": False}


# --------------------------------------------------------------------------- offer
class OfferIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    position_title: Optional[str] = None
    salary_monthly: float = Field(gt=0, le=1_000_000)
    allowances: Optional[str] = None
    start_date: str
    probation_months: int = Field(default=6, ge=0, le=12)
    valid_until: str


def _date(s: str, label: str) -> date:
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        _bad(f"Enter {label} as YYYY-MM-DD.")


def _ready_for_offer(c: dict):
    if not c.get("interview_complete"):
        _bad("Every interview round must be finished before an offer can be sent.", 409)
    if c["stage"] not in ("interviewing", "offered"):
        _bad("This candidate is not ready for an offer.", 409)
    if (c.get("offer") or {}).get("status") in OFFER_TAKEN:
        _bad("The candidate already accepted the offer.", 409)


def _offer_terms(body: OfferIn, j: dict) -> dict:
    start, valid = _date(body.start_date, "the start date"), _date(body.valid_until, "the valid-until date")
    if start < today_uae():
        _bad("The start date cannot be in the past.")
    if valid < today_uae():
        _bad("The valid-until date cannot be in the past.")
    return {"position_title": clean_text(body.position_title, 120) or j["title"], "salary_monthly": body.salary_monthly, "allowances": clean_text(body.allowances, 300),
            "start_date": start.isoformat(), "probation_months": body.probation_months, "valid_until": valid.isoformat()}


def _is_manager(u: dict) -> bool:
    return is_admin(u) or is_hr_manager(u)


@router.post("/candidates/{cid}/offer")
async def make_offer(cid: str, body: OfferIn, request: Request):
    """The HR Manager's offer goes out at once (their own approval). A recruiter's offer waits for the HR Manager (offer_draft)."""
    u = await _hr(request)
    c = await _cand(cid)
    j = await _job(c.get("job_id"))
    _ready_for_offer(c)
    terms = _offer_terms(body, j)
    if _is_manager(u):
        approval = {"by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "own": True}
        return await _send_offer(c, j, terms, u, u, approval)
    draft = {**terms, "drafted_by": u["employee_id"], "drafted_by_name": u.get("name") or u["employee_id"], "drafted_at": now_iso()}
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": c["stage"]}, {"$set": {"offer_draft": draft, "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, "offer_drafted", f"AED {body.salary_monthly:,.0f} · waiting for the HR Manager")}},
                                                     return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    await notify([x["employee_id"] for x in await users_with(role="hr")], "Offer waiting for your approval",
                 f"{c['full_name']} · {j['title']}: AED {body.salary_monthly:,.0f} a month, prepared by {draft['drafted_by_name']}.", ref_type="hr_candidate", ref_id=cid,
                 path=f"/hr/candidates/{cid}", email=True)
    return {"draft": draft, "candidate": public_view(row)}


class ReturnIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    note: Optional[str] = None


@router.post("/candidates/{cid}/offer/approve")
async def approve_offer(cid: str, request: Request):
    u = await _hr(request)
    if not _is_manager(u):
        _bad("Only the HR Manager approves offers.", 403)
    c = await _cand(cid)
    j = await _job(c.get("job_id"))
    d = c.get("offer_draft")
    if not d:
        _bad("There is no offer waiting for approval.", 409)
    _ready_for_offer(c)
    if date.fromisoformat(d["start_date"]) < today_uae() or date.fromisoformat(d["valid_until"]) < today_uae():
        _bad("A date in this offer is now in the past. Send it back so the dates can be corrected.", 409)
    terms = {k: d[k] for k in ("position_title", "salary_monthly", "allowances", "start_date", "probation_months", "valid_until")}
    sender = {"employee_id": d["drafted_by"], "name": d.get("drafted_by_name")}
    approval = {"by": u["employee_id"], "by_name": u.get("name") or u["employee_id"], "at": now_iso(), "own": False}
    out = await _send_offer(c, j, terms, sender, u, approval)
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$unset": {"offer_draft": ""}})
    await notify([d["drafted_by"]], "Offer approved and sent", f"{c['full_name']} · {j['title']}: the HR Manager approved your offer.", ref_type="hr_candidate", ref_id=cid,
                 path=f"/hr/candidates/{cid}", email=False)
    return out


@router.post("/candidates/{cid}/offer/return")
async def return_offer(cid: str, body: ReturnIn, request: Request):
    u = await _hr(request)
    if not _is_manager(u):
        _bad("Only the HR Manager approves offers.", 403)
    c = await _cand(cid)
    d = c.get("offer_draft")
    if not d:
        _bad("There is no offer waiting for approval.", 409)
    note = clean_text(body.note, 500)
    if len(note) < 3:
        _bad("Write what should change.")
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$unset": {"offer_draft": ""}, "$set": {"updated_at": now_iso()},
                                                              "$push": {"history": _hist(u, "offer_returned", note)}})
    await notify([d["drafted_by"]], "Offer sent back", f"{c['full_name']}: {note}", ref_type="hr_candidate", ref_id=cid, path=f"/hr/candidates/{cid}", email=True)
    return {"returned": True}


async def _send_offer(c: dict, j: dict, terms: dict, sender: dict, actor: dict, approval: dict) -> dict:
    """Creates the letter, sends it and moves the candidate to offered. `sender` prepared it, `actor` is the one acting now."""
    cid = c["candidate_id"]
    u = actor
    old = c.get("offer") or {}
    version = int(old.get("version") or 0) + 1
    offer = {"version": version, "reference": f"OFR-{date.today().year}-{c['candidate_id'][:6].upper()}-{version}", **terms, "department": j["department"],
             "status": "sent", "sent_at": now_iso(), "sent_by": sender["employee_id"], "approval": approval}
    import asyncio
    pdf = await asyncio.to_thread(offer_letter_pdf, c, j, offer, u.get("name") or "HR Manager")
    path = f"{object_storage.APP_NAME}/hr/offers/{c['candidate_id']}-v{version}.pdf"
    if not await asyncio.to_thread(object_storage.put_object, path, pdf, "application/pdf"):
        _bad("The offer letter could not be saved. Try again.", 503)
    offer["letter_path"] = path
    who = "approved and sent by the HR Manager" if approval.get("own") else f"prepared by {sender.get('name') or sender['employee_id']}, approved by {approval['by_name']}"
    upd = {"$set": {"offer": offer, "stage": "offered", "updated_at": now_iso()}, "$push": {"history": _hist(u, "offer_sent", f"v{version} AED {terms['salary_monthly']:,.0f} · {who}")}}
    if old:
        old["status"] = "superseded"
        upd["$push"]["offer_history"] = old
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": {"$in": ["interviewing", "offered"]}, "offer.version": old.get("version")} if old else
                                                     {"candidate_id": cid, "stage": "interviewing", "offer": {"$exists": False}}, upd, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("The offer changed in the meantime. Refresh the page.", 409)
    queue_mail(c["email"], f"Your offer from Nishka Jewellery: {offer['position_title']}",
               f"<p>Hi {c['full_name'].split()[0]},</p><p>Congratulations! We are pleased to offer you the position of <b>{offer['position_title']}</b>.</p>"
               f"<p>Please open your candidate page to read the offer letter, then choose <b>Accept the offer</b> (you can also upload a signed copy) before <b>{offer['valid_until']}</b>.</p>"
               f"<p>If you need a new link, reply to this email or ask HR.</p>")
    return {"offer": {k: v for k, v in offer.items() if k != "letter_path"}, "candidate": public_view(row)}


@router.get("/candidates/{cid}/offer/letter")
async def offer_letter_hr(cid: str, request: Request):
    await _hr(request)
    c = await _cand(cid)
    o = c.get("offer")
    got = object_storage.get_object(o["letter_path"]) if o else None
    if not got:
        _bad("There is no offer letter.", 404)
    return Response(content=got[0], media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{o["reference"]}.pdf"', "Cache-Control": "private, no-store"})


@router.get("/candidates/{cid}/offer/signed")
async def offer_signed_hr(cid: str, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    o = c.get("offer") or {}
    got = object_storage.get_object(o["signed_path"]) if o.get("signed_path") else None
    if not got:
        _bad("The candidate has not uploaded a signed offer.", 404)
    await db.hr_candidates.update_one({"candidate_id": cid}, {"$push": {"history": _hist(u, "signed_offer_opened")}})
    return Response(content=got[0], media_type=MIME.get(o.get("signed_kind", "pdf"), "application/pdf"),
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(o.get('signed_filename') or 'signed-offer.pdf')}", "Cache-Control": "private, no-store"})


@router.post("/candidates/{cid}/offer/verify-signed")
async def verify_signed(cid: str, request: Request):
    u = await _hr(request)
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "offer.status": "signed_uploaded"}, {"$set": {"offer.status": "signed", "offer.verified_by": u["employee_id"], "offer.verified_at": now_iso()},
                                                     "$push": {"history": _hist(u, "signed_offer_verified")}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("There is no uploaded signed offer waiting to be checked.", 409)
    return {"offer_status": "signed"}


# --------------------------------------------------------------------------- joined
class JoinIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    joining_date: str
    kind: str = "employee"                  # a key of EMPLOYEE_KINDS (employee = permanent, intern, consultant, part_time, daily_wage, advisor)
    designation: Optional[str] = None


@router.post("/candidates/{cid}/join")
async def join(cid: str, body: JoinIn, request: Request):
    u = await _hr(request)
    c = await _cand(cid)
    j = await _job(c.get("job_id"))
    if c["stage"] == "joined":
        _bad("This person has already joined.", 409)
    if c["stage"] != "offered" or (c.get("offer") or {}).get("status") not in OFFER_TAKEN:
        _bad("The candidate must accept the offer first.", 409)
    if body.kind not in EMPLOYEE_KINDS:
        _bad(kind_error())
    jd = _date(body.joining_date, "the joining date")
    if jd > today_uae() + timedelta(days=90):
        _bad("The joining date is too far in the future.")
    row = await db.hr_candidates.find_one_and_update({"candidate_id": cid, "stage": "offered"}, {"$set": {"stage": "joined", "joined_at": now_iso(), "updated_at": now_iso()},
                                                     "$push": {"history": _hist(u, "joined", jd.isoformat())}}, return_document=ReturnDocument.AFTER, projection={"_id": 0})
    if not row:
        _bad("This candidate has already moved on. Refresh the page.", 409)
    app = c.get("application") or {}
    code = await next_employee_code(body.kind)
    emp = {"employee_code": code, "kind": body.kind, "full_name": c["full_name"], "email": c["email"], "phone": app.get("phone") or c.get("phone"), "nationality": app.get("nationality"),
           "date_of_birth": app.get("date_of_birth"), "passport_number": app.get("passport_number"), "passport_expiry": app.get("passport_expiry"), "visa_status": app.get("visa_status"),
           "department": j["department"], "designation": clean_text(body.designation, 120) or (c.get("offer") or {}).get("position_title") or j["title"], "joining_date": jd.isoformat(),
           "salary_monthly": (c.get("offer") or {}).get("salary_monthly"), "status": "active", "source_candidate_id": cid, "created_by": u["employee_id"], "created_at": now_iso(), "history": [_hist(u, "created_from_candidate")]}
    try:
        await db.hr_employees.insert_one(emp)
    except DuplicateKeyError:
        _bad("An employee record already exists for this candidate.", 409)
    left = max(0, int(j.get("openings") or 1) - 1)
    await db.hr_jobs.update_one({"job_id": j["job_id"]}, {"$set": {"openings": left, **({"status": "filled"} if left == 0 else {})}})
    emp.pop("_id", None)
    await notify(await _staff_ids(), "New joiner", f"{c['full_name']} joined as {emp['designation']} ({code}).", ref_type="hr_employee", ref_id=code, path="/hr/module", email=False)
    mail_status(row, "joined", j["title"])
    onboarding = False
    try:   # the onboarding file (checklist, probation, induction, training) starts at once; HR can still start it by hand if this did not work
        from routes.hr_onboarding import start as start_onboarding
        await start_onboarding(code, request)
        onboarding = True
    except Exception as e:  # noqa: BLE001
        logger.info("[hr] onboarding not started automatically for %s: %s", code, getattr(e, "detail", e))
    return {"employee": emp, "job_openings_left": left, "onboarding_started": onboarding}
