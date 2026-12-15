"""pt.341 — "Where is my request?" — one timeline on the ticket: ticket hops (raised → manager approval → with IT → repair or buy),
every Procurement step (who / when), PO → goods received → ready for collection → received / closed.
An IT setup ticket (device / software of a purchase) shows its own steps instead: Setup → Handed over → Received · closed."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from database import db

UAE = timedelta(hours=4)
ACTIVE = ("open", "approved", "assigned", "in_progress", "escalated", "waiting_user")



def APPROVAL_LABEL(t: dict) -> str:
    """pt.587 — HO tickets are approved by the employee's manager / head of department, not a store manager."""
    route = str(t.get("approval_route") or "")
    return "Manager approval" if str(t.get("store_id") or t.get("branch_id") or "").upper() in ("HO", "HEAD OFFICE") or (route and not route.startswith("Extra approval")) else "Store manager approval"

def _dt(v) -> Optional[datetime]:
    if not v:
        return None
    if isinstance(v, datetime):
        d = v
    else:
        try:
            d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _when(v) -> str:
    d = _dt(v)
    return (d + UAE).strftime("%d/%m/%Y %H:%M") if d else ""


def _step(key: str, label: str, state: str, at=None, by: str = "", detail: str = "") -> dict:
    return {"key": key, "label": label, "state": state, "at": _when(at), "by": by or "", "detail": detail or ""}


def _first(name: str) -> str:
    return str(name or "").split(" ")[0].title() if name else ""


async def build_timeline(t: dict) -> dict:
    """Steps are done / current / todo / skipped / failed. `now` = the index of the current step (or -1 when finished / failed)."""
    status = t.get("status")
    hw = t.get("category") == "it_hardware"
    fe = t.get("for_employee") or {}
    steps = []
    who_for = f" for {fe.get('name')}" if fe.get("name") and fe.get("employee_id") != t.get("created_by") else ""
    steps.append(_step("raised", "Request raised", "done", t.get("created_at"), t.get("created_by_name"), f"{t.get('type_name') or t.get('title') or ''}{who_for} · {t.get('store_name') or t.get('store_id') or ''}".strip(" ·")))
    # manager approval
    sf = t.get("store_flow")
    if sf is not None:  # pt.506 — store IT / Finance chain: store manager → store director
        if not sf.get("steps"):
            steps.append(_step("approval", "Store approval", "skipped", None, "", "Not needed — raised by the store director"))
        for i, st in enumerate(sf.get("steps") or []):
            state = {"approved": "done", "rejected": "failed"}.get(st.get("state")) or ("current" if status == "pending_approval" and sf.get("current") == i else "skipped" if status in ("rejected", "cancelled") else "todo")
            det = {"done": "Approved", "failed": "Rejected" + (f" — {st.get('note')}" if st.get("note") else ""), "current": f"Waiting for {_first(st.get('name'))} to approve"}.get(state, "")
            steps.append(_step(f"approval_{st.get('role')}", f"{st.get('label')} approval", state, st.get("at"), st.get("by_name") or st.get("name"), det))
    elif status == "pending_approval" and (t.get("extra_approval") or {}).get("state") != "waiting":
        why = f" · {t['approval_route']}" if t.get("approval_route") else ""   # pt.587 — why this approver
        steps.append(_step("approval", APPROVAL_LABEL(t), "current", None, t.get("pending_approval_by_name"), f"Waiting for {t.get('pending_approval_by_name') or 'the store manager'} to approve{why}"))
    elif status == "rejected" and not t.get("assigned_at"):  # reject stamps approved_by/at with the rejecter — never reached IT
        steps.append(_step("approval", "Store manager approval", "failed", t.get("approved_at") or t.get("updated_at"), t.get("approved_by_name") or t.get("pending_approval_by_name"), "Rejected" + (f" — {t.get('resolution_notes')}" if t.get("resolution_notes") else "")))
    elif t.get("approved_by") == "system" or (t.get("approved_at") and not t.get("approved_by")):
        steps.append(_step("approval", "Store manager approval", "skipped", t.get("approved_at"), "", "Not needed — raised by the store manager / HR"))
    elif t.get("approved_at"):
        obo = (t.get("approved_on_behalf_of") or {}).get("name")
        steps.append(_step("approval", APPROVAL_LABEL(t), "done", t.get("approved_at"), t.get("approved_by_name"), f"Approved on behalf of {obo}" if obo else "Approved"))
    else:
        steps.append(_step("approval", "Store manager approval", "skipped", None, "", "Not needed"))
    # with IT
    if t.get("assigned_at") or t.get("assigned_to"):
        lvl = int(t.get("escalation_level") or 1)
        det = f"Level {lvl}" + (" · escalated" if lvl > 1 else "")
        steps.append(_step("assigned", f"With {t.get('routed_to_department') or 'IT'}", "done", t.get("assigned_at"), t.get("assigned_to_name"), det))
    elif status in ("open", "approved"):
        steps.append(_step("assigned", f"With {t.get('routed_to_department') or 'IT'}", "current", None, "", "Waiting to be picked up"))
    else:
        steps.append(_step("assigned", f"With {t.get('routed_to_department') or 'IT'}", "todo"))
    # pt.595 — extra approvals IT asked for (Mansoor → a cluster head / COO / department head)
    for ex in list(t.get("extra_approvals") or []) + ([t["extra_approval"]] if (t.get("extra_approval") or {}).get("state") == "waiting" else []):
        st = {"approved": "done", "rejected": "failed"}.get(ex.get("state"), "current")
        ppl = ex.get("approvers") or []
        left = [p["name"] for p in ppl if p.get("state") == "waiting"]
        got = [p["name"] for p in ppl if p.get("state") == "approved"]
        wait = f"Waiting for {', '.join(_first(n) for n in left) or _first(ex.get('approver_name'))}" + (f" (approved: {', '.join(_first(n) for n in got)})" if got else "")
        det = {"done": "Approved" + (" by everyone" if len(ppl) > 1 else ""), "failed": "Not approved" + (f" — {ex.get('reason')}" if ex.get("reason") else ""),
               "current": f"{wait} — asked by {_first(ex.get('requested_by_name'))}: {ex.get('note') or ''}"}[st]
        steps.append(_step("extra_approval", f"Extra approval · {ex.get('approver_name')}", st, ex.get("decided_at") or ex.get("requested_at"), ex.get("decided_by_name") or ex.get("approver_name"), det))
    # pt.538 — work started (Start Work / "Checking now"): the store sees IT is on it
    lp = t.get("linked_pr") or {}
    device_t = hw and (bool(t.get("hardware_decision")) or bool(lp.get("pr_id")) or t.get("type_code") in ("ITH018", "ITH020") or bool(t.get("device_kind")))
    working = status in ("in_progress", "waiting_user") or (status == "escalated" and t.get("started_at"))
    who = t.get("assigned_to_name") or ""
    if t.get("started_at") or working:
        st = "current" if working and not device_t else "done"
        det = "Waiting for your reply" if status == "waiting_user" else ("Working on it" if st == "current" else "")
        steps.append(_step("started", "Work started", st, t.get("started_at"), who, det))
    elif status in ("open", "approved", "assigned", "escalated") and t.get("assigned_to") and not device_t:
        steps.append(_step("started", "Waiting to start", "current", None, "", f"{_first(who) or 'The team'} has it and will start soon"))
    # Repair or buy (hardware) — spare reserved / handed, repair, buy. Never on a setup ticket: its purchase is already decided.
    pr_open = bool(lp.get("pr_id")) and lp.get("status") not in ("cancelled", "rejected")
    setup = bool(t.get("setup_for_pr"))
    dec_raw = t.get("hardware_decision") or {}
    preset = dec_raw.get("by") == "system" and not pr_open  # device requests arrive with "buy" pre-set — IT has not decided yet
    dec = {} if preset else dec_raw
    reserved = None
    device = bool(dec_raw) or bool(lp.get("pr_id")) or t.get("type_code") in ("ITH018", "ITH020") or bool(t.get("device_kind"))
    if hw and device and not setup:
        if not dec and status in ACTIVE:
            reserved = await db.it_assets.find_one({"reservation.ticket_id": t["ticket_id"], "status": "in_stock"}, {"_id": 0, "tag": 1, "brand": 1, "model": 1, "reservation": 1})
        if dec:
            steps.append(_step("decision", "Repair or buy — decided", "done", dec.get("at"), dec.get("by_name"), (dec.get("label") or "") + (f" — {dec.get('note')}" if dec.get("note") and dec.get("by") != "system" else "")))
        elif reserved:
            steps.append(_step("decision", "Spare from stock — being prepared", "current", (reserved.get("reservation") or {}).get("at"), (reserved.get("reservation") or {}).get("by_name"),
                               f"Spare {reserved.get('tag')} ({reserved.get('brand')} {reserved.get('model')}) set aside for you — being prepared"))
        elif status in ACTIVE and t.get("assigned_to"):
            steps.append(_step("decision", "Repair or buy — IT is checking", "current", None, "", "IT is checking spares in stock, repair or purchase" + (" (new device pre-set)" if preset else "")))
        else:
            steps.append(_step("decision", "Repair or buy", "todo" if status in ("pending_approval", "open", "approved") else "skipped"))
    # pt.650 — Supply Chain purchase: the SCM head's approval, then the person in Procurement who has it
    gate = t.get("purchase_gate") or {}
    if gate.get("approved"):
        ga, go = gate["approved"], gate.get("owner") or {}
        steps.append(_step("purchase_approval", "Purchase approved", "done", ga.get("at"), ga.get("by_name"), ga.get("note") or "Approved — sent to Procurement"))
        if not pr_open and status == "pending_procurement":
            steps.append(_step("procurement_desk", "With Procurement", "current", go.get("at") or ga.get("at"), go.get("name") or "",
                               f"{_first(go.get('name'))} fills in the item and the price and raises the purchase request" if go.get("name") else "Waiting for someone in Procurement to take it over"))
    # procurement
    if lp.get("pr_id"):
        pr = await db.proc_requisitions.find_one({"pr_id": lp["pr_id"]}, {"_id": 0, "status": 1, "stages": 1, "skipped_stages": 1, "approvals": 1, "history": 1, "request_type": 1, "category_owner_ids": 1, "category_id": 1,
                                                                            "category_head_label": 1, "submitted_at": 1, "po_number": 1, "po_id": 1, "number": 1, "requested_by": 1, "invoice": 1, "stage_entered_at": 1})
        if pr:
            steps += await _pr_steps(pr, lp)
    elif hw and status in ACTIVE and (dec.get("decision") == "buy"):
        steps.append(_step("procurement", "Sent to Procurement", "todo", None, "", "IT raises the purchase request"))
    # ready / received
    lap = t.get("linked_asset_pending") or {}
    la = t.get("linked_asset") or {}
    end_label = "Received · closed" if (hw and device) else "Closed"
    if setup and status not in ("rejected", "cancelled"):
        steps += _setup_steps(t)
    elif status == "ready_for_collection":
        steps.append(_step("ready", "Ready for collection", "current", t.get("ready_at"), "", (f"{lap.get('type_label') or 'Device'} {lap.get('tag')} handed to {(lap.get('to') or {}).get('name')} — tap Received under My Assets" if lap.get("tag") else "Collect it from IT and confirm receipt")))
        steps.append(_step("closed", end_label, "todo"))
    elif status in ("closed", "resolved", "pending_confirmation"):
        if lap.get("tag") or la.get("tag") or t.get("ready_at"):
            steps.append(_step("ready", "Ready for collection", "done", t.get("ready_at"), "", f"{(la or lap).get('type_label') or 'Device'} {(la or lap).get('tag') or ''}".strip()))
        from routes.ticket_item_handover import handover as _ho, named_person   # pt.650 — a person is asked, not 'the store'; 'handed over' instead of 'resolved'
        asked = _first(named_person(t)[1])
        lbl = {"closed": end_label, "resolved": "Resolved",
               "pending_confirmation": (f"{'Handed over' if _ho(t) else 'Resolved'} — awaiting {asked}'s confirmation" if asked else "Resolved — awaiting store confirmation")}[status]
        steps.append(_step("closed", lbl, "done" if status == "closed" else "current", t.get("closed_at") or t.get("resolved_at"), t.get("resolved_by_name") or "", (t.get("resolution_notes") or "")[:140]))
    elif status in ("rejected", "cancelled"):
        if not any(s["state"] == "failed" for s in steps):
            steps.append(_step("closed", "Rejected" if status == "rejected" else "Cancelled", "failed", t.get("updated_at")))
    else:
        if hw and device:
            steps.append(_step("ready", "Ready for collection", "todo"))
        steps.append(_step("closed", end_label, "todo"))
    now = next((i for i, s in enumerate(steps) if s["state"] == "current"), -1)
    done = sum(1 for s in steps if s["state"] in ("done", "skipped"))
    head = steps[now]["label"] if now >= 0 else ("Done" if all(s["state"] in ("done", "skipped") for s in steps) else ("Stopped" if any(s["state"] == "failed" for s in steps) else ""))
    cur = steps[now] if now >= 0 else None
    sentence = (f"Now: {cur['label']}" + (f" — {cur['detail']}" if cur and cur.get("detail") else "") + (f" · {cur['by']}" if cur and cur.get("by") and cur["by"] not in cur.get("detail", "") else "")) if cur else head
    return {"steps": steps, "now": now, "done": done, "total": len(steps), "headline": head, "sentence": sentence}


def _setup_steps(t: dict) -> list:
    """An IT setup ticket: the tick-list → the hand-over → the person it is for confirms receipt → closed (nobody else closes it)."""
    status, items, meta = t.get("status"), t.get("setup_checklist") or [], t.get("handover_meta") or {}
    rc = t.get("receipt_confirmed") or {}
    n = sum(1 for i in items if i.get("done"))
    ticked = n == len(items)
    who = _first(t.get("created_by_name")) or "the person it is for"
    closed, sent, working = status == "closed", bool(meta.get("sent_at")), status in ACTIVE and bool(t.get("assigned_to"))
    last = max((str(i.get("done_at") or "") for i in items), default="")
    left = f"{n} of {len(items)} setup steps done" if items else ""
    out = [_step("setup", "Setup", "done" if closed or sent or (ticked and items) else "current" if working else "todo", last if ticked else None, "",
                 left + (f" · {who} already confirmed receipt — the ticket closes with the last tick" if rc and not ticked and not closed else ""))]
    out.append(_step("handover", "Handed over", "done" if closed or sent else "current" if working and ticked else "todo", meta.get("sent_at"), meta.get("by_name"),
                     "" if closed or sent else f"Every setup step is done — IT hands it over to {who}" if working and ticked else ""))
    waiting = status in ("pending_confirmation", "resolved")
    out.append(_step("closed", "Received · closed", "done" if closed else "current" if waiting else "todo", (t.get("closed_at") or rc.get("at") or meta.get("received_at")) if closed else None,
                     t.get("store_confirmed_by_name") or rc.get("by_name") or "" if closed else "",
                     "Receipt confirmed" if closed else f"Waiting for {who} to confirm receipt — the ticket closes when they do" if waiting else ""))
    return out


async def _pr_steps(pr: dict, lp: dict) -> list:
    from routes.procurement import _pr_steps as chain_steps, get_settings, _STEP_LABELS
    from routes import procurement_alerts as alerts
    settings = await get_settings()
    chain = chain_steps(pr, settings)
    by_stage = {}
    for a in pr.get("approvals") or []:
        by_stage[a.get("stage")] = a
    hist = pr.get("history") or []
    submitted = next((h for h in hist if h.get("action") == "submitted"), None) or {"at": pr.get("submitted_at"), "by": {}}
    po_h = next((h for h in reversed(hist) if str(h.get("action") or "").startswith("po_created") or h.get("action") == "po_created"), None)
    gr_h = next((h for h in reversed(hist) if str(h.get("action") or "").startswith("goods_received")), None)
    out = []
    pr_no = pr.get("number") or lp.get("number") or ""
    for s in chain:
        k, st = s["key"], s["state"]
        if k in ("invoice_submitted", "bill_cleared", "closed", "invoice_created", "issued"):
            continue  # accounts' side — not the requester's concern
        if k == "draft":
            out.append(_step("pr_submitted", f"Sent to Procurement · {pr_no}", "done" if st != "todo" else "todo", submitted.get("at"), (submitted.get("by") or {}).get("name"), "Purchase request raised by IT"))
            continue
        label = s["label"] if k in _STEP_LABELS and k.startswith("pending_") else s["label"]
        if k.startswith("pending_"):
            a = by_stage.get(k) or {}
            if st == "done":
                out.append(_step(k, f"{label} approval", "done", a.get("at"), (a.get("by") or {}).get("name"), "Approved" + (" on behalf" if a.get("on_behalf") else "") + (f" — {a.get('note')}" if a.get("note") and a.get("note") not in ("approved",) else "")))
            elif st == "current":
                ent = (pr.get("stage_entered_at") or {}).get(k) if isinstance(pr.get("stage_entered_at"), dict) else pr.get("stage_entered_at")
                out.append(_step(k, f"{label} approval", "current", ent, "", f"Waiting for the {label.lower()} approver"))
            elif st == "failed":
                out.append(_step(k, f"{label} approval", "failed", a.get("at"), (a.get("by") or {}).get("name"), "Rejected" + (f" — {a.get('note')}" if a.get("note") else "")))
            else:
                out.append(_step(k, f"{label} approval", "todo"))
        elif k == "approved":
            raisers = " / ".join(_first(p.get("name")) for p in (await alerts.po_team(pr, settings))[:3] if p.get("name")) if st == "current" else ""
            out.append(_step("pr_approved", "Fully approved", st if st != "current" else "current", (by_stage.get(chain[chain.index(s) - 1]["key"]) or {}).get("at") if st != "todo" else None, "",
                             f"Waiting for {raisers or 'Procurement'} to raise the purchase order" if st == "current" else ""))
        elif k == "po_created":
            out.append(_step("po", f"Purchase order{(' ' + pr['po_number']) if pr.get('po_number') else ''} created", st, (po_h or {}).get("at") if st != "todo" else None, ((po_h or {}).get("by") or {}).get("name"), "Waiting for the supplier to deliver" if st == "current" else ""))
        elif k == "goods_received":
            out.append(_step("goods", "Goods received", st, (gr_h or {}).get("at") if st != "todo" else None, ((gr_h or {}).get("by") or {}).get("name"), "Checked in by IT / stores" if st != "todo" else ""))
    if pr.get("status") in ("cancelled", "rejected") and not any(x["state"] == "failed" for x in out):
        out.append(_step("pr_stop", "Purchase request " + pr["status"], "failed", pr.get("updated_at"), "", lp.get("note") or "Back with IT"))
    return out
