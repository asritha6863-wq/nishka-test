"""pt.508 — approval-engine adapters: how each module loads an item, checks it still waits for an approver, summarises it for the
one-tap page / e-mail, and approves or rejects it through the module's own endpoint code (so every rule stays in one place)."""
from types import SimpleNamespace
from typing import Optional

from database import db
from routes.approval_engine import Adapter, register


async def _is_test(eid) -> bool:
    u = await db.users.find_one({"employee_id": str(eid or "")}, {"_id": 0, "is_test_account": 1}) or {}
    return bool(u.get("is_test_account"))


async def _as(eid: str):
    """A stand-in request signed in as the approver, for endpoints that read the session actor."""
    from helpers.session_auth import get_user_cached
    return SimpleNamespace(state=SimpleNamespace(auth_user=await get_user_cached(eid) or {"employee_id": eid}))


def _app(path: str) -> str:
    from routes.procurement_alerts import app_url
    return f"{app_url()}{path}"


# ───────────────────────── helpdesk tickets ─────────────────────────
async def _t_load(ref, sub):
    return await db.tickets.find_one({"ticket_id": ref}, {"_id": 0, "attachments": 0})


async def _t_wait(t, sub, eid):
    return t.get("status") == "pending_approval" and (str(t.get("pending_approval_by") or "") == eid or eid in (t.get("pending_approval_ids") or []))


async def _t_sum(t, sub):
    from routes.ticket_escalation import ticket_link
    from routes.ticket_quick_decide import _rows
    d = (t.get("description") or "").strip()
    return {"title": t["ticket_id"], "rows": _rows(t), "details": d if d != t.get("title") else "", "link": ticket_link(t["ticket_id"]), "test": await _is_test(t.get("created_by"))}


async def _t_ok(t, sub, eid):
    from routes.tickets import approve_ticket
    r = await approve_ticket(t["ticket_id"], approved_by=eid)
    return f"{t['ticket_id']}: {str((r or {}).get('message') or 'approved')}."


async def _t_no(t, sub, eid, reason):
    from routes.tickets import reject_ticket
    await reject_ticket(t["ticket_id"], rejected_by=eid, reason=reason)
    return f"{t['ticket_id']} rejected — {t.get('created_by_name') or 'the requester'} sees your reason."


register(Adapter("ticket", "Helpdesk ticket", _t_load, _t_wait, _t_sum, _t_ok, _t_no, head="Nishka One · Helpdesk"))


# pt.568 — every ticket one requester has waiting for the same approver, approved (or rejected) in one go. ref = "<requester>~<approver>"
async def _tb_load(ref, sub):
    req, _, eid = str(ref).partition("~")
    rows = await db.tickets.find({"status": "pending_approval", "$or": [{"pending_approval_by": eid}, {"pending_approval_ids": eid}], "created_by": req}, {"_id": 0, "attachments": 0}).sort("created_at", 1).to_list(50)
    return {"requester": req, "approver": eid, "tickets": rows, "name": rows[0].get("created_by_name") or req} if rows else None


async def _tb_wait(b, sub, eid):
    return b["approver"] == eid and bool(b["tickets"])


async def _tb_sum(b, sub):
    from routes.ticket_escalation import ticket_link
    return {"title": f"{len(b['tickets'])} tickets from {b['name']}", "details": "",
            "rows": [(t["ticket_id"], f"{t.get('title') or t.get('type_name') or ''} · {str(t.get('priority') or '').upper()}") for t in b["tickets"]],
            "link": ticket_link(b["tickets"][0]["ticket_id"]), "test": await _is_test(b["requester"])}


async def approve_all_tickets(eid: str, requester: str = "", ids: Optional[list] = None) -> dict:
    from fastapi import HTTPException
    from routes.tickets import approve_ticket
    q = {"status": "pending_approval", "$or": [{"pending_approval_by": eid}, {"pending_approval_ids": eid}], **({"created_by": requester} if requester else {}), **({"ticket_id": {"$in": ids}} if ids else {})}
    done, failed = [], []
    for t in await db.tickets.find(q, {"_id": 0, "ticket_id": 1}).sort("created_at", 1).to_list(100):
        try:
            await approve_ticket(t["ticket_id"], approved_by=eid)
            done.append(t["ticket_id"])
        except HTTPException as e:
            failed.append({"ticket_id": t["ticket_id"], "error": e.detail})
    return {"approved": done, "failed": failed}


async def _tb_ok(b, sub, eid):
    r = await approve_all_tickets(eid, b["requester"])
    return f"Approved {len(r['approved'])} ticket(s): {', '.join(r['approved'])}." + (f" Not approved: {', '.join(x['ticket_id'] for x in r['failed'])}." if r["failed"] else "")


async def _tb_no(b, sub, eid, reason):
    from routes.tickets import reject_ticket
    for t in b["tickets"]:
        await reject_ticket(t["ticket_id"], rejected_by=eid, reason=reason)
    return f"{len(b['tickets'])} tickets rejected — {b['name']} sees your reason."


register(Adapter("tickets", "Helpdesk tickets (all from one person)", _tb_load, _tb_wait, _tb_sum, _tb_ok, _tb_no, head="Nishka One · Helpdesk", remind=False))


# ───────────────────────── leave ─────────────────────────
async def _l_load(ref, sub):
    return await db.leave_requests.find_one({"leave_id": ref}, {"_id": 0})


async def _l_wait(lv, sub, eid):
    return lv.get("status") == "pending" and str(lv.get("approver_id") or "") == eid


async def _l_sum(lv, sub):
    rows = [("Employee", f"{lv.get('employee_name')} (#{lv.get('employee_id')})"), ("Store / dept", lv.get("branch_id") or lv.get("department")),
            ("Leave", str(lv.get("leave_type") or "").replace("_", " ").title()), ("From", lv.get("start_date")), ("To", lv.get("end_date")),
            ("Days", lv.get("days_count")), ("Contact", lv.get("contact_number"))]
    from routes import leave_documents as LD   # pt.634 — the approver sees whether the certificate / ticket is there
    fs = (await LD.files_of([lv["leave_id"]])).get(lv["leave_id"]) or []
    n = len(LD.doc_files(fs))
    rt = LD.return_ticket_state(lv, fs)
    if rt["asked"]:   # pt.635 — asked by HR, never mandatory
        rows.append(("Return ticket", "uploaded — open the app to view" if rt["uploaded"] else "asked by HR, not uploaded yet (not mandatory)"))
    st = LD.state(lv.get("leave_type"), n, await LD.rules())
    if n or st["need"] != "none":
        rows.append((st["label"], f"{n} file{'s' if n != 1 else ''} attached — open the app to view" if n else "NOT uploaded yet — cannot be approved"))
    from routes import leave_ticket_check as TC   # pt.637 — the approver sees when the ticket's travel dates fall outside the leave
    tc = TC.check(lv, fs)
    if tc["state"] in ("ok", "mismatch"):
        rows.append(("Ticket dates", tc["text"].replace("Ticket: ", "") + " — within the leave" if tc["state"] == "ok"
                     else "DIFFER from the leave — " + "; ".join(tc["reasons"]) + ". Please check before you approve."))
    return {"title": f"{lv.get('employee_name')}'s leave", "rows": rows, "details": lv.get("reason") or "", "link": _app("/attendance"), "test": await _is_test(lv.get("employee_id"))}


async def _l_act(lv, eid, action, reason=None):
    from routes.attendance import LeaveActionRequest, process_leave_action
    await process_leave_action(lv["leave_id"], action_by=eid, request=LeaveActionRequest(action=action, reason=reason))


async def _l_ok(lv, sub, eid):
    await _l_act(lv, eid, "approve")
    return f"{lv.get('employee_name')}'s leave {lv.get('start_date')} → {lv.get('end_date')} is approved — they have been told."


async def _l_no(lv, sub, eid, reason):
    await _l_act(lv, eid, "reject", reason)
    return f"{lv.get('employee_name')}'s leave is rejected — they see your reason."


register(Adapter("leave", "Leave request", _l_load, _l_wait, _l_sum, _l_ok, _l_no, head="Nishka One · Leave"))


# ───────────────────────── duty roster: weekly roster (sub '' = new week, 'rev' = edit of a published week) ─────────────────────────
async def _r_load(ref, sub):
    from routes.duty_roster import ROSTERS
    return await db[ROSTERS].find_one({"roster_id": ref}, {"_id": 0})


async def _r_wait(doc, sub, eid):
    from routes.duty_roster import _can_approve, role_of
    pending = ((doc.get("revision") or {}).get("status") == "pending_director" and doc.get("status") == "published") if sub == "rev" else doc.get("status") == "pending_director"
    return pending and _can_approve(await role_of(eid), doc["branch"])


async def _r_sum(doc, sub):
    from routes.duty_roster import REASON_TYPES, _nice
    rev = doc.get("revision") or {}
    rows = [("Store", doc["branch"]), ("Week", f"{_nice(doc['date_from'])} – {_nice(doc['date_to'])}"),
            ("Planned by", (rev.get("submitted_by_name") if sub == "rev" else None) or doc.get("created_by_name") or doc.get("created_by")),
            ("What", f"{rev.get('changed_cells') or '?'} duty change(s) to the published week" if sub == "rev" else f"New roster · {len(doc.get('entries') or {})} staff")]
    if sub == "rev" and rev.get("reason_type"):
        rows.append(("Reason type", REASON_TYPES.get(rev["reason_type"], rev["reason_type"])))
    return {"title": f"{doc['branch']} duty roster", "rows": rows, "details": rev.get("note") or "", "link": _app("/duty-roster/inbox"), "test": await _is_test(doc.get("created_by"))}


async def _r_ok(doc, sub, eid):
    from routes.duty_roster import ActIn, approve_roster
    await approve_roster(doc["roster_id"], ActIn(employee_id=eid))
    return f"{doc['branch']} roster approved — staff have been informed."


async def _r_no(doc, sub, eid, reason):
    from routes.duty_roster import ActIn, reject_roster
    await reject_roster(doc["roster_id"], ActIn(employee_id=eid, reason=reason))
    return f"{doc['branch']} roster sent back to the store manager with your reason."


register(Adapter("roster", "Duty roster", _r_load, _r_wait, _r_sum, _r_ok, _r_no, head="Nishka One · Duty Roster"))


# ───────────────────────── duty roster: change to a published roster ─────────────────────────
async def _c_load(ref, sub):
    from routes.duty_roster import CHANGES
    return await db[CHANGES].find_one({"change_id": ref}, {"_id": 0})


async def _c_wait(ch, sub, eid):
    from routes.duty_roster import _can_approve, role_of
    r = await role_of(eid)
    return (ch.get("status") == "pending_director" and _can_approve(r, ch["branch"])) or (ch.get("status") == "pending_hr" and r["can_hr_approve"])


async def _c_sum(ch, sub):
    from routes.duty_roster import _nice
    items = ch.get("items") or []
    lines = "; ".join(f"{it.get('name')} {_nice(it['date'])}: {it.get('from_code') or '—'} → {it.get('to_code') or '—'} ({it.get('reason')})" for it in items[:4]) + (" …" if len(items) > 4 else "")
    return {"title": f"{ch['branch']} roster change", "rows": [("Store", ch["branch"]), ("Requested by", ch.get("requested_by_name")), ("Changes", len(items))],
            "details": lines, "link": _app("/duty-roster/inbox"), "test": await _is_test(ch.get("requested_by"))}


async def _c_ok(ch, sub, eid):
    from routes.duty_roster import ActIn, approve_change
    await approve_change(ch["change_id"], ActIn(employee_id=eid))
    return f"{len(ch.get('items') or [])} roster change(s) applied at {ch['branch']} — staff informed."


async def _c_no(ch, sub, eid, reason):
    from routes.duty_roster import ActIn, reject_change
    await reject_change(ch["change_id"], ActIn(employee_id=eid, reason=reason))
    return "Roster change rejected — the requester sees your reason."


register(Adapter("roster_change", "Duty roster change", _c_load, _c_wait, _c_sum, _c_ok, _c_no, head="Nishka One · Duty Roster"))


# ───────────────────────── duty roster: shift swap ─────────────────────────
async def _s_load(ref, sub):
    from routes.duty_roster import SWAPS
    return await db[SWAPS].find_one({"swap_id": ref}, {"_id": 0})


async def _s_wait(sw, sub, eid):
    from routes.duty_roster import _swap_decider, role_of
    return sw.get("status") == "pending_manager" and _swap_decider(await role_of(eid), sw)


async def _s_sum(sw, sub):
    from routes.duty_roster import _nice
    when = _nice(sw["my_date"]) + (f" / {_nice(sw['their_date'])}" if sw.get("their_date") != sw["my_date"] else "")
    return {"title": "shift swap", "rows": [("Store", sw["branch"]), ("Swap", f"{sw.get('requester_name')} ↔ {sw.get('colleague_name')}"), ("Date(s)", when)],
            "details": sw.get("reason") or "", "link": _app("/duty-roster/inbox"), "test": await _is_test(sw.get("requester"))}


async def _s_ok(sw, sub, eid):
    from routes.duty_roster import ActIn, approve_swap
    await approve_swap(sw["swap_id"], ActIn(employee_id=eid))
    return f"Swap {sw.get('requester_name')} ↔ {sw.get('colleague_name')} approved — the roster is updated and both are told."


async def _s_no(sw, sub, eid, reason):
    from routes.duty_roster import ActIn, reject_swap
    await reject_swap(sw["swap_id"], ActIn(employee_id=eid, reason=reason))
    return "Swap not approved — both colleagues see your reason."


register(Adapter("roster_swap", "Shift swap", _s_load, _s_wait, _s_sum, _s_ok, _s_no, head="Nishka One · Duty Roster"))


# ───────────────────────── travel: line-manager / store director / HOD step (all of this approver's travelers) ─────────────────────────
async def _trip(ref):
    from routes.travel import REQ
    return await db[REQ].find_one({"trip_id": ref}, {"_id": 0})


def _my_lines(doc, eid):
    from routes.travel import _active_lines
    return [t for t in _active_lines(doc) if t.get("status") == "pending" and eid in (t.get("approver_ids") or [])]


async def _tl_wait(doc, sub, eid):
    return doc.get("status") == "pending_line_manager" and bool(_my_lines(doc, eid))


async def _trip_sum(doc, names: str = ""):
    from routes.travel import ddmmyyyy
    from routes.travel_notify import _route, app_link
    rows = [("Request", doc.get("number")), ("Route", _route(doc)), ("Depart", ddmmyyyy(doc.get("depart_date"))), ("Return", ddmmyyyy(doc.get("return_date")) if doc.get("return_date") else None),
            ("Raised by", (doc.get("requested_by") or {}).get("name")), ("Travelers", names or None)]
    return {"title": f"travel request {doc.get('number')}", "rows": rows, "details": doc.get("purpose") or "", "link": app_link(doc["trip_id"]),
            "test": await _is_test((doc.get("requested_by") or {}).get("employee_id"))}


async def _tl_sum(doc, sub):
    return await _trip_sum(doc, ", ".join(t["name"] for t in _active_lines_all(doc)))


def _active_lines_all(doc):
    from routes.travel import _active_lines
    return _active_lines(doc)


async def _tl_each(doc, eid, action, comment=""):
    from routes.travel import DecideIn, decide_line
    names = []
    for t in _my_lines(doc, eid):
        fresh = await _trip(doc["trip_id"])
        if fresh.get("status") != "pending_line_manager":
            break
        await decide_line(doc["trip_id"], t["employee_id"], DecideIn(action=action, comment=comment), await _as(eid))
        names.append(t["name"])
    return ", ".join(names) or "nobody"


async def _tl_ok(doc, sub, eid):
    return f"Approved travel for {await _tl_each(doc, eid, 'approve')} on {doc.get('number')}."


async def _tl_no(doc, sub, eid, reason):
    return f"Rejected travel for {await _tl_each(doc, eid, 'reject', reason)} on {doc.get('number')} — the requester sees your reason."


async def _tl_reminded(doc, sub, eid):
    from datetime import datetime, timezone
    upd = {}
    for i, t in enumerate(doc.get("travelers") or []):
        if t.get("status") == "pending" and eid in (t.get("approver_ids") or []):
            chain = t.get("chain") or []
            j = next((k for k, c in enumerate(chain) if c.get("status") == "pending"), None)
            if j is not None:
                upd[f"travelers.{i}.chain.{j}.reminder_count"] = int(chain[j].get("reminder_count") or 0) + 1
                upd[f"travelers.{i}.chain.{j}.reminded_at"] = datetime.now(timezone.utc).isoformat()
    if upd:
        from routes.travel import REQ
        await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": upd})


async def _trip_load(ref, sub):
    return await _trip(ref)


register(Adapter("travel_lines", "Travel approval", _trip_load, _tl_wait, _tl_sum, _tl_ok, _tl_no, head="Nishka One · Travel", on_reminded=_tl_reminded))


# ───────────────────────── travel: Operations Head (first approval or re-approval of the selection; sub = the stage) ─────────────────────────
async def _to_wait(doc, sub, eid):
    from routes.travel import get_settings
    return doc.get("status") == sub and eid in [str(x) for x in (await get_settings())["operations_head_ids"]]


async def _to_sum(doc, sub):
    s = await _trip_sum(doc, ", ".join(t["name"] for t in _active_lines_all(doc)))
    sel = doc.get("selection") or {}
    if sub == "pending_reapproval" and sel.get("total"):
        s["rows"].append(("Selected option", f"{doc.get('currency') or 'AED'} {sel.get('total')}"))
    s["title"] = ("re-approval of " if sub == "pending_reapproval" else "") + s["title"]
    return s


async def _to_act(doc, eid, action, comment=""):
    from routes.travel import DecideIn, decide_request
    await decide_request(doc["trip_id"], DecideIn(action=action, comment=comment), await _as(eid))


async def _to_ok(doc, sub, eid):
    await _to_act(doc, eid, "approve")
    return f"{doc.get('number')} approved — " + ("the travel desk can book the selected option." if sub == "pending_reapproval" else "it goes to the travel desk.")


async def _to_no(doc, sub, eid, reason):
    await _to_act(doc, eid, "reject", reason)
    return f"{doc.get('number')} rejected — the requester sees your reason."


async def _to_reminded(doc, sub, eid):
    from routes.travel import REQ
    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$inc": {"reminders.approver_count": 1}})


register(Adapter("travel_ops", "Travel approval (Operations Head)", _trip_load, _to_wait, _to_sum, _to_ok, _to_no, head="Nishka One · Travel", on_reminded=_to_reminded))


# ───────────────────────── travel: expense claim ─────────────────────────
async def _cl_load(ref, sub):
    from routes.travel_claims import CLAIMS
    return await db[CLAIMS].find_one({"claim_id": ref}, {"_id": 0})


async def _cl_wait(c, sub, eid):
    return c.get("status") == "submitted" and eid in [str(x) for x in (c.get("approver_ids") or [])]


async def _cl_sum(c, sub):
    from routes.travel_notify import _money, app_link
    doc = await _trip(c.get("trip_id")) or {}
    rows = [("Claim", c.get("number")), ("Traveler", c.get("name")), ("Trip", f"{doc.get('number')} · {doc.get('to_city') or ''}"),
            ("Claimed", _money(c.get("total"), c.get("currency"))), ("Net payable", _money(c.get("net_payable"), c.get("currency")))]
    return {"title": f"expense claim {c.get('number')}", "rows": rows, "details": "", "link": app_link(c.get("trip_id")), "test": await _is_test(c.get("employee_id"))}


async def _cl_act(c, eid, action, comment=""):
    from routes.travel import DecideIn
    from routes.travel_claims import decide_claim
    await decide_claim(c["claim_id"], DecideIn(action=action, comment=comment), await _as(eid))


async def _cl_ok(c, sub, eid):
    await _cl_act(c, eid, "approve")
    return f"Claim {c.get('number')} approved — Accounts will settle it."


async def _cl_no(c, sub, eid, reason):
    await _cl_act(c, eid, "reject", reason)
    return f"Claim {c.get('number')} rejected — {c.get('name')} sees your reason."


register(Adapter("travel_claim", "Expense claim", _cl_load, _cl_wait, _cl_sum, _cl_ok, _cl_no, head="Nishka One · Travel"))


# ───────────────────────── punch-in at another store ─────────────────────────
async def _p_load(ref, sub):
    return await db.attendance.find_one({"attendance_id": ref}, {"_id": 0, "selfie_image": 0})


async def _p_wait(att, sub, eid):
    pa = att.get("punch_approval") or {}
    return pa.get("status") == "pending" and str(pa.get("approver_id") or "") == eid


async def _p_sum(att, sub):
    from routes.punch_approval import _when
    u = await db.users.find_one({"employee_id": att.get("employee_id")}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1, "is_test_account": 1}) or {}
    pa = att.get("punch_approval") or {}
    rows = [("Employee", f"{u.get('name') or att.get('employee_id')} (#{att.get('employee_id')})"), ("Role", u.get("designation")), ("Home store", u.get("branch_id")),
            ("Punched in at", pa.get("store")), ("Time", f"{_when(att)} GST")]
    return {"title": f"{u.get('name') or 'this'} punch-in", "rows": rows, "details": f"{pa.get('store')} is not one of their punch-in places.", "link": _app("/attendance"), "test": bool(u.get("is_test_account"))}


async def _p_ok(att, sub, eid):
    from routes.punch_approval import decide
    return await decide(att, eid, "approve", "")


async def _p_no(att, sub, eid, reason):
    from routes.punch_approval import decide
    return await decide(att, eid, "reject", reason)


register(Adapter("punch", "Punch-in approval", _p_load, _p_wait, _p_sum, _p_ok, _p_no, head="Nishka One · Attendance"))



# ───────────────────────── pt.516 — purchase-order approval boxes (sub = 'r<round>') ─────────────────────────
async def _po_load(ref, sub):
    return await db.proc_purchase_orders.find_one({"po_id": ref}, {"_id": 0, "history": 0})


async def _po_wait(po, sub, eid):
    from routes.procurement_po_approval import waiting_for
    return waiting_for(po, sub, eid)


async def _po_sum(po, sub):
    from routes.procurement_po_approval import summary
    return await summary(po)


async def _po_ok(po, sub, eid):
    from routes.procurement_po_approval import decide
    return await decide(po, eid, "approve", "", "link")


async def _po_no(po, sub, eid, reason):
    from routes.procurement_po_approval import decide
    return await decide(po, eid, "reject", reason, "link")


register(Adapter("po", "Purchase order approval", _po_load, _po_wait, _po_sum, _po_ok, _po_no, head="Nishka One · Procurement"))



# ───────────────────────── pt.517 — supplier payment requests: Finance head approval (ref = req_id) ─────────────────────────
async def _pay_load(ref, sub):
    return await db.proc_payment_requests.find_one({"req_id": ref}, {"_id": 0})


async def _pay_wait(rec, sub, eid):
    from routes.procurement import get_settings
    from routes.procurement_payreq import waiting_for
    return waiting_for(rec, eid, await get_settings())


async def _pay_sum(rec, sub):
    from routes.procurement_payreq import summary
    return await summary(rec)


async def _pay_ok(rec, sub, eid):
    from routes.procurement_payreq import decide
    return await decide(rec, eid, "approve", "", "link")


async def _pay_no(rec, sub, eid, reason):
    from routes.procurement_payreq import decide
    return await decide(rec, eid, "reject", reason, "link")


register(Adapter("payreq", "Supplier payment approval", _pay_load, _pay_wait, _pay_sum, _pay_ok, _pay_no, head="Nishka One · Procurement", remind=False))
