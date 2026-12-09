"""pt.614 — after a training.
FEEDBACK: the staff who attended give 1–5 stars and a comment (asked when the attendance is saved); the planner, HR and admins see who said what.
REPORT: the month's trainings for HR — who attended, who missed, the ratings — on screen, as Excel and as PDF.
REBOOK: the planner puts the staff who missed into one of his trainings still to come, or opens a follow-up training for them."""
import io
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from database import db
from routes import ticket_training as TT
from routes.ticket_escalation import _ping

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])
FEEDBACK = "training_feedback"   # {ticket_id, employee_id, name, stars, comment, date, at} — one answer per person and training
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_indexed = False


class FeedbackIn(BaseModel):
    stars: int = Field(ge=1, le=5)
    comment: Optional[str] = ""


class RebookIn(BaseModel):
    target: str   # "new" — a follow-up training is opened · or the ticket ID of one of the planner's trainings still to come
    staff: List[str] = Field(default_factory=list, max_length=TT.MAX_STAFF)   # empty = everyone who missed and is not rebooked yet


# ── feedback ──────────────────────────────────────────────────────────
def _asked(tr: dict) -> list:
    """The staff who attended — the planner and the trainer do not rate their own session."""
    skip = {tr["planner_id"], TT.trainer_of(tr)["employee_id"]}
    return [x for x in (tr.get("attendance") or {}).get("attended") or [] if x["employee_id"] not in skip]


def asked_ids(tr: dict) -> list:
    return [x["employee_id"] for x in _asked(tr)]


async def ask_feedback(t: dict, tr: dict) -> list:
    """Right after the attendance is saved: everyone who attended and has not answered yet is asked once."""
    tid, ids = t["ticket_id"], asked_ids(tr)
    have = set(await db[FEEDBACK].distinct("employee_id", {"ticket_id": tid}))
    return await TT._bell(t, [i for i in ids if i not in have], f"⭐ How was the training? · {tid}",
                          f"You attended the training on {TT._when(tr['plan'])} ({t.get('title')}). Give it 1 to 5 stars and a short comment — it takes a few seconds.", "ticket_training_feedback")


async def feedback_view(t: dict, actor: dict) -> Optional[dict]:
    """For someone who attended: may I rate, and my own answer. For the planner, HR and admins also every answer with the name, the
    average and who has not answered yet. Nobody else sees the feedback."""
    tr = t.get("training") or {}
    if not tr.get("attendance"):
        return None
    me, asked = str(actor.get("employee_id") or ""), _asked(tr)
    ids = [x["employee_id"] for x in asked]
    sees = bool(me) and (me == tr["planner_id"] or await TT.can_calendar(actor))
    if me not in ids and not sees:
        return None
    rows = await db[FEEDBACK].find({"ticket_id": t["ticket_id"], "employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "stars": 1, "comment": 1, "at": 1}).sort("at", 1).to_list(300)
    out = {"can_give": me in ids, "mine": next((r for r in rows if r["employee_id"] == me), None)}
    if sees:
        got = {r["employee_id"] for r in rows}
        out.update({"rows": rows, "answered": len(rows), "asked": len(ids), "average": round(sum(r["stars"] for r in rows) / len(rows), 1) if rows else None,
                    "waiting": [x for x in asked if x["employee_id"] not in got]})
    return out


@router.post("/{ticket_id}/training/feedback")
async def give_feedback(ticket_id: str, body: FeedbackIn, request: Request):
    """Someone who attended rates the training (and can change the answer later). The planner hears once, when the last answer is in."""
    global _indexed
    actor = TT._actor(request)
    me = actor["employee_id"]
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(404, "Ticket not found")
    tr = t.get("training") or {}
    if not tr.get("attendance"):
        raise HTTPException(400, "The attendance of this training is not saved yet")
    asked = _asked(tr)
    person = next((x for x in asked if x["employee_id"] == me), None)
    if not person:
        raise HTTPException(403, "Only the staff who attended this training can rate it")
    if len((body.comment or "").strip()) > 500:
        raise HTTPException(400, "Please keep the comment under 500 characters")
    if not _indexed:
        await db[FEEDBACK].create_index([("ticket_id", 1), ("employee_id", 1)], unique=True)
        _indexed = True
    got = await db[FEEDBACK].update_one({"ticket_id": ticket_id, "employee_id": me}, {"$set": {"name": person["name"], "stars": body.stars, "comment": (body.comment or "").strip()[:500],
                                                                                                  "date": tr["plan"]["date"], "at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    if got.upserted_id:
        ids = [x["employee_id"] for x in asked]
        stars = [r["stars"] async for r in db[FEEDBACK].find({"ticket_id": ticket_id, "employee_id": {"$in": ids}}, {"_id": 0, "stars": 1})]
        if len(stars) == len(ids):
            await TT._bell(t, [tr["planner_id"]], f"⭐ Training feedback is in · {ticket_id}",
                           f"All {len(ids)} staff who attended {t.get('title')} gave their feedback — {round(sum(stars) / len(stars), 1)} of 5 stars on average. Open the ticket to read the comments.", "ticket_training_feedback")
    return {"success": True, "feedback": await feedback_view(t, actor)}


# ── the monthly attendance report (planner, HR, admins) ───────────────
async def report_data(actor: dict, month: Optional[str]) -> dict:
    """Every training of the month whose attendance is saved: who attended (with their stars), who missed (and where they were rebooked),
    plus a count per employee. QA test trainings only for QA accounts."""
    if not await TT.can_calendar(actor):
        raise HTTPException(403, "The attendance report is for the training planner, HR and admins")
    m = (month or "").strip() or TT._today().strftime("%Y-%m")
    if not MONTH.match(m):
        raise HTTPException(400, "Give the month as YYYY-MM")
    qa_ids = await db.users.distinct("employee_id", {"is_test_account": True})
    q = {"training.attendance.at": {"$exists": True}, "training.plan.date": {"$regex": f"^{m}-"}, "status": {"$nin": ["rejected", "cancelled"]},
         "created_by": {"$in" if actor["employee_id"] in qa_ids else "$nin": qa_ids}}
    tickets = await db.tickets.find(q, {"_id": 0, "ticket_id": 1, "title": 1, "created_by_name": 1, "store_name": 1, "store_id": 1, "training": 1}).to_list(1000)
    marks = {}
    async for r in db[FEEDBACK].find({"ticket_id": {"$in": [t["ticket_id"] for t in tickets]}}, {"_id": 0}):
        marks.setdefault(r["ticket_id"], {})[r["employee_id"]] = r
    trainings, people = [], {}

    def count(x: dict, key: str) -> None:
        people.setdefault(x["employee_id"], {"employee_id": x["employee_id"], "name": x["name"], "attended": 0, "missed": 0})[key] += 1

    for t in sorted(tickets, key=lambda t: (t["training"]["plan"]["date"], t["training"]["plan"].get("start") or "", t["ticket_id"])):
        tr = t["training"]
        pl, att, asked = tr["plan"], tr["attendance"], set(asked_ids(tr))
        got = {e: r for e, r in marks.get(t["ticket_id"], {}).items() if e in asked}
        moved = {x["employee_id"]: x for x in tr.get("rebooked") or []}
        came = [{**x, "stars": (got.get(x["employee_id"]) or {}).get("stars"), "comment": (got.get(x["employee_id"]) or {}).get("comment") or ""} for x in att["attended"]]
        gone = [{**x, "rebooked_to": (moved.get(x["employee_id"]) or {}).get("to")} for x in att["absent"]]
        for x in came:
            count(x, "attended")
        for x in gone:
            count(x, "missed")
        stars = [r["stars"] for r in got.values()]
        trainings.append({"ticket_id": t["ticket_id"], "title": t.get("title"), "date": pl["date"], "day": TT._day(pl["date"]), "time": TT._time(pl), "place": pl.get("place") or "",
                          "trainer": TT.trainer_of(tr)["name"], "trainer_id": TT.trainer_of(tr)["employee_id"], "planner": tr["planner_name"], "requester": t.get("created_by_name"), "store": t.get("store_name") or t.get("store_id") or "",
                          "invited": att.get("invited") or 0, "attended": came, "absent": gone, "rating": round(sum(stars) / len(stars), 1) if stars else None, "answers": len(stars)})
    a, b = sum(len(x["attended"]) for x in trainings), sum(len(x["absent"]) for x in trainings)
    return {"month": m, "label": date(int(m[:4]), int(m[5:]), 1).strftime("%B %Y"), "trainings": trainings,
            "totals": {"trainings": len(trainings), "attended": a, "missed": b, "rate": round(100 * a / (a + b)) if a + b else None},
            "people": sorted(people.values(), key=lambda p: (-p["missed"], p["name"]))}


def _xlsx(data: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()

    def sheet(ws, title: str, head: list, rows: list, widths: list) -> None:
        ws.title = title
        ws.append(head)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="B45309")
        for r in rows:
            ws.append(r)
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
        ws.freeze_panes = "A2"

    people = []
    for t in data["trainings"]:
        base = [t["day"], t["time"], t["place"], t["title"], t["ticket_id"], t["trainer"]]
        people += [base + [x["employee_id"], x["name"], "Yes", "", x["stars"] or "", x["comment"]] for x in t["attended"]]
        people += [base + [x["employee_id"], x["name"], "No", x["rebooked_to"] or "", "", ""] for x in t["absent"]]
    sheet(wb.active, "Attendance", ["Date", "Time", "Place", "Training", "Ticket", "Trainer", "Employee ID", "Name", "Attended", "Rebooked to", "Stars", "Comment"], people, [16, 20, 18, 34, 16, 24, 12, 30, 10, 16, 7, 50])
    sheet(wb.create_sheet(), "Trainings", ["Date", "Time", "Place", "Training", "Ticket", "Trainer", "Planned by", "Requested by", "Store", "Invited", "Attended", "Missed", "Rating", "Answers"],
          [[t["day"], t["time"], t["place"], t["title"], t["ticket_id"], t["trainer"], t["planner"], t["requester"], t["store"], t["invited"], len(t["attended"]), len(t["absent"]), t["rating"] or "", t["answers"]]
           for t in data["trainings"]] + [["Total", "", "", "", "", "", "", "", "", "", data["totals"]["attended"], data["totals"]["missed"], "", ""]], [16, 20, 18, 34, 16, 24, 24, 24, 16, 9, 9, 9, 8, 9])
    sheet(wb.create_sheet(), "By employee", ["Employee ID", "Name", "Attended", "Missed"], [[p["employee_id"], p["name"], p["attended"], p["missed"]] for p in data["people"]], [12, 34, 10, 10])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf(data: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    base = getSampleStyleSheet()
    h1, h2 = ParagraphStyle("h1", parent=base["Title"], fontSize=16, spaceAfter=4), ParagraphStyle("h2", parent=base["Heading3"], fontSize=11, spaceBefore=10, spaceAfter=2)
    small, cell = ParagraphStyle("small", parent=base["Normal"], fontSize=9, textColor=colors.HexColor("#475569")), ParagraphStyle("cell", parent=base["Normal"], fontSize=8.5, leading=11)
    grid = TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B45309")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                       ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    tot = data["totals"]
    flow = [Paragraph(f"Training attendance — {escape(data['label'])}", h1),
            Paragraph(f"{tot['trainings']} training{'s' if tot['trainings'] != 1 else ''} · {tot['attended']} attended · {tot['missed']} missed" + (f" · {tot['rate']}% attendance" if tot["rate"] is not None else ""), small)]
    if not data["trainings"]:
        flow.append(Paragraph("No training with saved attendance in this month.", small))
    for t in data["trainings"]:
        where = " · ".join(x for x in (t["day"], t["time"], t["place"]) if x)
        flow.append(Paragraph(f"{escape(where)} — {escape(t['title'] or '')} ({t['ticket_id']})", h2))
        flow.append(Paragraph(f"Trainer: {escape(t['trainer'])} · {len(t['attended'])} attended" + (f" of {t['invited']} invited" if t["invited"] else "")
                              + (f" · Rating {t['rating']} of 5 ({t['answers']} answer{'s' if t['answers'] != 1 else ''})" if t["rating"] else ""), small))
        rows = [["Employee ID", "Name", "Attended", "Note"]]
        rows += [[x["employee_id"], Paragraph(escape(x["name"]), cell), "Yes", Paragraph(escape((f"{x['stars']} of 5 stars" if x["stars"] else "") + (f" — {x['comment']}" if x["comment"] else "")), cell)] for x in t["attended"]]
        rows += [[x["employee_id"], Paragraph(escape(x["name"]), cell), "No", Paragraph(escape(f"Rebooked to {x['rebooked_to']}" if x["rebooked_to"] else "Not rebooked yet"), cell)] for x in t["absent"]]
        flow += [Spacer(1, 3), Table(rows, colWidths=[24 * mm, 62 * mm, 18 * mm, 76 * mm], style=grid, repeatRows=1)]
    if data["people"]:
        flow += [Paragraph("By employee", h2), Spacer(1, 3),
                 Table([["Employee ID", "Name", "Attended", "Missed"]] + [[p["employee_id"], Paragraph(escape(p["name"]), cell), p["attended"], p["missed"]] for p in data["people"]],
                       colWidths=[24 * mm, 100 * mm, 28 * mm, 28 * mm], style=grid, repeatRows=1)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm, title=f"Training attendance {data['month']}").build(flow)
    return buf.getvalue()


@router.get("/training/report")
async def report(request: Request, month: Optional[str] = None):
    return await report_data(TT._actor(request), month)


@router.get("/training/report.xlsx")
async def report_xlsx(request: Request, month: Optional[str] = None):
    data = await report_data(TT._actor(request), month)
    return Response(_xlsx(data), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="Training_Attendance_{data["month"]}.xlsx"'})


@router.get("/training/report.pdf")
async def report_pdf(request: Request, month: Optional[str] = None):
    data = await report_data(TT._actor(request), month)
    return Response(_pdf(data), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="Training_Attendance_{data["month"]}.pdf"'})


# ── rebook the staff who missed ───────────────────────────────────────
def pending(tr: dict) -> list:
    """The staff who missed the training and are not rebooked yet."""
    done = {x["employee_id"] for x in tr.get("rebooked") or []}
    return [x for x in (tr.get("attendance") or {}).get("absent") or [] if x["employee_id"] not in done]


async def _may(t: dict, me: str) -> bool:
    """The planner of the ticket, or whoever plans the trainings now."""
    return bool(me) and me in (t["training"]["planner_id"], ((await TT.planner_for(t)) or {}).get("employee_id"))


async def can_rebook(t: dict, me: str) -> bool:
    return bool(pending(t.get("training") or {})) and await _may(t, me)


async def _missed(ticket_id: str, request: Request) -> tuple:
    actor = TT._actor(request)
    t = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0, "attachments": 0})
    if not t:
        raise HTTPException(404, "Ticket not found")
    tr = t.get("training") or {}
    if not tr.get("attendance"):
        raise HTTPException(400, "The attendance of this training is not saved yet")
    if not await _may(t, actor["employee_id"]):
        raise HTTPException(403, f"Only {tr['planner_name']} rebooks the staff who missed this training")
    left = pending(tr)
    if not left:
        raise HTTPException(400, "Everyone who missed this training is already rebooked")
    return t, tr, actor, left


def _session(t: dict) -> dict:
    pl = t["training"]["plan"]
    return {"ticket_id": t["ticket_id"], "title": t.get("title"), "date": pl["date"], "day": TT._day(pl["date"]), "time": TT._time(pl), "place": pl.get("place") or "", "staff": len(pl.get("staff") or [])}


def _sessions_query(me: str, skip: str) -> dict:
    """The planner's own trainings still to come (attendance not saved yet)."""
    return {"training.planner_id": me, "training.plan.date": {"$gte": TT._today().isoformat()}, "training.attendance": {"$exists": False}, "status": {"$in": list(TT.OPEN)}, "ticket_id": {"$ne": skip}}


@router.get("/{ticket_id}/training/rebook")
async def rebook_options(ticket_id: str, request: Request):
    """Who is left to rebook and where they can go: one of the planner's trainings still to come, or a new follow-up training."""
    _, _, actor, left = await _missed(ticket_id, request)
    rows = await db.tickets.find(_sessions_query(actor["employee_id"], ticket_id), {"_id": 0, "ticket_id": 1, "title": 1, "training.plan": 1}).sort([("training.plan.date", 1), ("training.plan.start", 1)]).to_list(60)
    return {"missed": left, "sessions": [_session(t) for t in rows]}


async def _join(t: dict, target: dict, staff: list, by: dict, now: datetime) -> list:
    """The staff go onto the list of an upcoming training and are told its day, time and place."""
    tid, pl = target["ticket_id"], target["training"]["plan"]
    have = {x["employee_id"] for x in pl.get("staff") or []}
    add = [x for x in staff if x["employee_id"] not in have]
    if add:
        await db.tickets.update_one({"ticket_id": tid}, {"$push": {"training.plan.staff": {"$each": add}}, "$addToSet": {"training.staff_ids": {"$each": [x["employee_id"] for x in add]}}, "$set": {"updated_at": now}})
        await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": tid, "action": "training_rebooked_in", "new_value": len(add), "performed_by": by["employee_id"], "performed_by_name": by["name"],
                                             "details": f"{len(add)} staff added from {t['ticket_id']} (missed the training on {TT._day(t['training']['plan']['date'])}): {TT._names(add)}"[:1500], "created_at": now})
    first = by["name"].split(" ")[0].title()
    return await TT._bell(target, [x["employee_id"] for x in staff], f"🎓 You are on a training · {tid}",
                          f"You missed the training on {TT._day(t['training']['plan']['date'])}. You are now expected at the training on {TT._when(pl)}. {first}: {pl['note'][:300]}", "ticket_training_invite", wa=True)


async def _follow_up(t: dict, tr: dict, staff: list, by: dict, now: datetime) -> tuple:
    """A new training ticket for the staff who missed: same requester and loop, handled by the planner, waiting for a date and plan."""
    from routes.tickets import TICKET_PRIORITIES, generate_ticket_number
    src, me, qa = t["ticket_id"], by["employee_id"], await TT._qa(str(t.get("created_by") or ""))
    p = await TT.planner_for(t) or {"employee_id": tr["planner_id"], "name": tr["planner_name"], "department": tr.get("planner_department")}
    number = f"TKT-QA-FU-{uuid.uuid4().hex[:8].upper()}" if qa else await generate_ticket_number()   # a QA test training never takes a real ticket number
    day, names = TT._day(tr["plan"]["date"]), TT._names(staff)
    title = f"Follow-up: {re.sub(r'^Follow-up: ', '', str(t.get('title') or 'Training'))}"[:160]
    priority = t.get("priority") if t.get("priority") in TICKET_PRIORITIES else "low"
    span = t["sla_resolution_due"] - t["created_at"] if isinstance(t.get("sla_resolution_due"), datetime) and isinstance(t.get("created_at"), datetime) else timedelta(hours=72)
    loop = [x for x in tr.get("loop") or [] if x["employee_id"] != p["employee_id"] and x.get("role") != "Planned it before"]
    note = f"Follow-up for the staff who missed the training on {day} ({src})"
    doc = {"ticket_id": number, "ticket_number": number, "title": title, "description": f"Follow-up to {src}: the training on {day} was missed by {names}. A new session is needed for them.",
           "category": t.get("category"), "type_code": t.get("type_code"), "type_name": t.get("type_name"), "priority": priority, "status": "assigned",
           "routed_to_department": t.get("routed_to_department"), "department": t.get("department"), "store_id": t.get("store_id"), "store_name": t.get("store_name"), "device_id": None, "device_name": None,
           "created_by": t.get("created_by"), "created_by_name": t.get("created_by_name"), "pending_approval_by": None, "pending_approval_by_name": None, "approved_by": None, "approved_by_name": None, "approved_at": None,
           "assigned_to": p["employee_id"], "assigned_to_name": p["name"], "assigned_by": me, "assigned_at": now, "escalation_level": 1,
           "escalation_history": [{"level": 1, "employee_id": p["employee_id"], "employee_name": p["name"], "assigned_at": now.isoformat()}],
           "sla_response_due": now + timedelta(hours=TICKET_PRIORITIES[priority]["response_hours"]), "sla_resolution_due": now + span, "sla_breached": False,
           "created_at": now, "updated_at": now, "first_response_at": None, "resolved_at": None, "closed_at": None, "resolution_notes": None, "root_cause": None,
           "store_confirmed": False, "store_confirmed_at": None, "store_feedback": None, "store_rating": None, "attachments": [], "tags": [], "emergency": False, "emergency_due": None,
           "parent_ticket_id": src,
           "training": {"planner_id": p["employee_id"], "planner_name": p["name"], "planner_department": p.get("department"), "mode": "hand_over", "note": note, "escalated_by": me,
                        "escalated_by_name": by["name"], "escalated_at": now.isoformat(), "loop": loop, "loop_ids": [x["employee_id"] for x in loop] + [p["employee_id"]], "plan": None, "history": [],
                        "follow_up_of": src, "rebook_staff": staff, **({"own": True} if tr.get("own") else {})}}   # pt.628 — a follow-up of the planner's own training is his own too
    await db.tickets.insert_one(doc)
    doc.pop("_id", None)
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": number, "action": "created", "performed_by": me, "performed_by_name": by["name"],
                                         "details": f"Follow-up training opened from {src} for {len(staff)} staff who missed the training on {day}: {names}"[:1500], "created_at": now})
    first, n = by["name"].split(" ")[0].title(), len(staff)
    rows = []
    if p["employee_id"] != me:
        lead = f"{by['name']} opened a follow-up training for {n} staff who missed the training on {day} ({t.get('title')}). It is yours — add the training date and plan."
        rows.append(await _ping(p["employee_id"], f"🎓 Training ticket for you · {number}", lead, "", "ticket_training", number, whatsapp=False))
    rows += await TT._tell(doc, doc["training"], {me, p["employee_id"]}, f"🎓 Follow-up training · {number}",
                           f"{n} staff missed the training on {day}. {first} opened a follow-up training for them — you will be told the date here.",
                           f"{n} staff missed the training for {t.get('created_by_name') or 'the requester'} ({t.get('title')}) on {day}. {first} opened a follow-up training for them ({number}) — you are kept in the loop.",
                           "ticket_training")
    told = set(doc["training"]["loop_ids"])
    rows += await TT._bell(doc, [x["employee_id"] for x in staff if x["employee_id"] not in told], f"🎓 Follow-up training · {number}",
                           f"You missed the training on {day}. A follow-up training is being planned for you — you will be told the date.", "ticket_training_invite")
    return number, rows


@router.post("/{ticket_id}/training/rebook")
async def rebook(ticket_id: str, body: RebookIn, request: Request):
    """One tap: the staff who missed go onto one of the planner's trainings still to come, or a follow-up training is opened for them.
    Each person is rebooked once; the record stays on the ticket."""
    t, tr, actor, left = await _missed(ticket_id, request)
    me, want = actor["employee_id"], {str(i).strip() for i in body.staff}
    staff = [x for x in left if not want or x["employee_id"] in want]
    if not staff:
        raise HTTPException(400, "Pick someone who missed this training and is not rebooked yet")
    target, where = None, (body.target or "").strip()
    if where != "new":
        target = await db.tickets.find_one({**_sessions_query(me, ticket_id), "ticket_id": where}, {"_id": 0, "attachments": 0})
        if not target:
            raise HTTPException(400, "Pick one of your trainings still to come, or open a follow-up training")
        if len({x["employee_id"] for x in (target["training"]["plan"].get("staff") or []) + staff}) > TT.MAX_STAFF:
            raise HTTPException(400, f"That training would have more than {TT.MAX_STAFF} staff — open a follow-up training instead")
    now, claim, ids = datetime.now(timezone.utc), str(uuid.uuid4()), [x["employee_id"] for x in staff]
    by = {"employee_id": me, "name": actor.get("name") or (await TT._person(me) or {}).get("name") or me}
    kind, to_date = ("session", target["training"]["plan"]["date"]) if target else ("new", None)
    got = await db.tickets.update_one({"ticket_id": ticket_id, "training.rebooked.employee_id": {"$nin": ids}},   # claimed first: a double tap never rebooks twice
                                      {"$push": {"training.rebooked": {"$each": [{**x, "to": None, "to_date": to_date, "kind": kind, "by": me, "by_name": by["name"], "at": now.isoformat(), "claim": claim} for x in staff]}},
                                       "$set": {"updated_at": now}})
    if not got.modified_count:
        raise HTTPException(409, "These staff were rebooked a moment ago — open the ticket again")
    if target:
        to, rows = target["ticket_id"], await _join(t, target, staff, by, now)
    else:
        to, rows = await _follow_up(t, tr, staff, by, now)
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"training.rebooked.$[x].to": to}}, array_filters=[{"x.claim": claim}])
    what = f"the training on {TT._when(target['training']['plan'])} ({to})" if target else f"a new follow-up training ({to})"
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "training_rebooked", "new_value": to, "performed_by": me, "performed_by_name": by["name"],
                                         "details": f"{len(staff)} staff who missed the training rebooked into {what}: {TT._names(staff)}"[:1500], "created_at": now})
    return {"success": True, "to": to, "kind": kind, "to_date": to_date, "rebooked": staff, "left": [x for x in left if x["employee_id"] not in ids], "notified": rows}
