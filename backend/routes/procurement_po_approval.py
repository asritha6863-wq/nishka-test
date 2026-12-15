"""pt.516 — PO approval chain = the signature boxes after "Prepared by" ("Checked and Verified by" → "Approved by"), in that order.
Each approver, on their turn, gets WhatsApp (one-tap Approve / Reject, approval engine) + the PO e-mail with the PDF attached and
Approve / Reject buttons + the app bell. They approve from the portal PO page, the app (Procurement → Approvals) or the link.
"Issue to supplier" (and so every send to the supplier) stays locked until the last box has approved. 007 / SuperAdmin may decide
on someone's behalf (recorded). A rejection sends the PO back to its preparer, who can send it for approval again."""
import html as _html
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers import proc_fx as fx  # pt.544
from routes import procurement_alerts as alerts

router = APIRouter(prefix="/api/procurement", tags=["Procurement PO approval"])
logger = logging.getLogger(__name__)
KIND = "po"


class NoteIn(BaseModel):
    note: Optional[str] = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _portal(po_id: str) -> str:
    return f"{alerts._base_url()}/api/portal?page=procurement&route=/purchase-orders/{po_id}"


async def _full_names(ids: list) -> dict:
    return {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": [i for i in ids if i]}}, {"_id": 0, "employee_id": 1, "name": 1})}


async def chain_for(po: dict) -> list:
    """The approvers of this PO: every signature box after Prepared by; one person holding two boxes approves once."""
    from routes.procurement import _signers_for
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "approvals": 1, "category_id": 1}) or {}
    boxes = (await _signers_for(po, pr))[1:]
    names = await _full_names([str(b.get("employee_id") or "") for b in boxes])
    steps: list = []
    for b in boxes:
        eid = str(b.get("employee_id") or "")
        same = next((s for s in steps if eid and s["employee_id"] == eid), None)
        if same:
            same["label"] += f" · {b['label']}"
            continue
        steps.append({"label": b["label"], "employee_id": eid, "name": names.get(eid) or b.get("name") or "", "state": "waiting", "at": None, "by": None, "via": None, "note": None})
    return steps


def current_step(po: dict) -> Optional[dict]:
    ap = po.get("approval") or {}
    i = ap.get("current")
    return ap["steps"][i] if ap.get("status") == "pending" and i is not None and i < len(ap.get("steps") or []) else None


def waiting_for(po: dict, sub: str, eid: str) -> bool:
    ap = po.get("approval") or {}
    st = current_step(po)
    return bool(po.get("status") == "draft" and st and st["employee_id"] == str(eid) and f"r{ap.get('round') or 1}" == (sub or "r1"))


async def can_override(eid: str) -> bool:
    from helpers.session_auth import actor_rank
    u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0}) or {}
    return actor_rank(u) >= 1000 or str(eid) == "007"


async def state_for(po: dict, actor: dict, can_manage: bool) -> dict:
    """What the PO page / app shows: the chain, whose turn it is, and what the signed-in user may do."""
    ap = po.get("approval") or {}
    eid = str(actor.get("employee_id") or "")
    cur = current_step(po)
    draft = po.get("status") == "draft"
    status = ap.get("status") or ("not_requested" if draft else "not_needed")
    mine = bool(cur and cur["employee_id"] == eid)
    behalf = bool(cur and not mine and await can_override(eid))
    return {"status": status, "steps": ap.get("steps") or (await chain_for(po) if draft else []), "current": ap.get("current"), "round": ap.get("round") or 0,
            "approved": status in ("approved", "not_needed"), "waiting_on": cur, "blocked": bool(cur and not cur["employee_id"]),
            "can_approve": draft and (mine or behalf), "on_behalf": behalf, "can_request": draft and can_manage and status in ("not_requested", "rejected"),
            "can_remind": draft and can_manage and status == "pending" and bool(cur and cur["employee_id"]), "started_at": ap.get("started_at"), "done_at": ap.get("done_at")}


def require_approved(po: dict) -> None:
    """Issue / send to the supplier only after every approval (pt.516 owner rule)."""
    if po.get("status") != "draft":
        return
    ap = po.get("approval") or {}
    if ap.get("status") == "approved":
        return
    cur = current_step(po)
    if cur:
        raise HTTPException(status_code=400, detail=f"Waiting for approval — {cur['name'] or 'the signer'} ({cur['label']}) has not approved {po.get('number')} yet. It can be issued and sent to the supplier once every approver has approved.")
    if ap.get("status") == "rejected":
        raise HTTPException(status_code=400, detail=f"{po.get('number')} was rejected by an approver — fix it and send it for approval again before issuing")
    raise HTTPException(status_code=400, detail=f"Send {po.get('number')} for approval first — it can be issued once 'Checked and Verified by' and 'Approved by' have approved")


async def _is_test(po: dict) -> bool:
    eid = str((po.get("created_by") or {}).get("employee_id") or "")
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "is_test_account": 1}) or {}
    return bool(u.get("is_test_account"))


async def summary(po: dict) -> dict:
    cur = current_step(po) or {}
    lines = po.get("lines") or []
    first = ", ".join(f"{(l.get('description') or '')[:40]} × {float(l.get('qty') or 0):g}" for l in lines[:3]) + (f" … +{len(lines) - 3} more" if len(lines) > 3 else "")
    from routes.procurement import po_preparer
    rows = [("Purchase order", po.get("number")), ("Supplier", (po.get("supplier") or {}).get("name")), ("Store", po.get("branch")), ("Order value", fx.doc_money(po)),
            ("Lines", f"{len(lines)} · {first}" if lines else "—"), ("Prepared by", po_preparer(po).get("name")), ("Your box", cur.get("label"))]
    return {"title": po.get("number"), "rows": rows, "details": po.get("notes") or "", "link": _portal(po["po_id"]), "test": await _is_test(po)}


def _mail_html(po: dict, settings: dict, step: dict, link: str) -> str:
    from routes.approval_engine import _buttons
    from routes.procurement import po_preparer
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    sup = (po.get("supplier") or {}).get("name") or "the supplier"
    prep = po_preparer(po).get("name") or "Procurement"
    td = "padding:5px 10px;border-bottom:1px solid #eee"
    lines = "".join(f"<tr><td style='{td}'>{i}</td><td style='{td}'>{_html.escape(l.get('description') or '')}{(' · ' + _html.escape(l['brand'])) if l.get('brand') else ''}</td>"
                    f"<td style='{td};text-align:right'>{float(l.get('qty') or 0):g} {_html.escape(l.get('unit') or '')}</td><td style='{td};text-align:right'>{alerts._money(l.get('total'), po.get('currency'))}</td></tr>"
                    for i, l in enumerate(po.get("lines") or [], 1))
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:620px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#D83A5D;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">{_html.escape(co)} · Purchase order approval</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">Purchase Order {_html.escape(po.get('number') or '')}</h2>
      <p style="margin:0 0 6px;font-size:14px;color:#374151">Dear {_html.escape(alerts._first(step.get('name')))},<br/>
      {_html.escape(prep)} prepared purchase order <b>{_html.escape(po.get('number') or '')}</b> for <b>{_html.escape(sup)}</b> ({fx.doc_money(po)}). The PDF is attached.
      Your box: <b>{_html.escape(step.get('label') or '')}</b>. It goes to the supplier only after every approver has approved.</p>
      {_buttons(link)}
      <table style="border-collapse:collapse;width:100%;font-size:13px;margin-top:14px"><tr style="background:#F3F4F6"><th style="padding:6px 10px;text-align:left">#</th><th style="padding:6px 10px;text-align:left">Item</th><th style="padding:6px 10px;text-align:right">Qty</th><th style="padding:6px 10px;text-align:right">Amount</th></tr>{lines}
      <tr><td colspan="3" style="padding:8px 10px;text-align:right;font-weight:700">Total{' incl. VAT' if float(po.get('vat_pct') or 0) else ''}</td><td style="padding:8px 10px;text-align:right;font-weight:700">{fx.doc_money(po)}</td></tr></table>
      <p style="margin:16px 0 0;font-size:13px;color:#374151">Deliver to: <b>{_html.escape(po.get('branch') or '')}</b> · Payment terms: {_html.escape(po.get('payment_terms') or '—')}</p>
      <p style="margin:14px 0 0;font-size:13px"><a href="{_portal(po['po_id'])}" style="color:#C04365;font-weight:700">Open the PO in Nishka One</a> — or Procurement → Approvals in the app.</p>
    </div></div></body></html>"""


async def _ask(po: dict, settings: dict, resend: bool = False) -> dict:
    """Tell the approver whose turn it is: WhatsApp one-tap (once per round) + PO e-mail with the PDF + bell."""
    from routes import approval_engine
    step = current_step(po)
    if not step or not step["employee_id"]:
        return {"skipped": "no approver mapped — set the signer in Settings → Categories"}
    ap = po["approval"]
    sub = f"r{ap.get('round') or 1}"
    sup = (po.get("supplier") or {}).get("name") or "supplier"
    head = f"🧾 PO awaiting your approval · {po.get('number')} · {sup}"
    lead = f"{po.get('number')} for {sup} ({fx.doc_money(po)}, {po.get('branch')}) waits for your approval as '{step['label']}'. It goes to the supplier only after every approver has approved."
    row = await approval_engine.request(KIND, po["po_id"], step["employee_id"], head=head, lead=lead, notif_type="proc_po_approval", reference_type="purchase_order",
                                        reference_id=po["po_id"], sub=sub, whatsapp=True, email=False, resend=resend)
    row["email"] = "skipped"
    p = await approval_engine._person(step["employee_id"])
    test = await _is_test(po)
    if p and p.get("email") and not (test and not p.get("test")):
        try:
            from helpers.po_pdf import build_po_pdf
            from routes.email_service import send_email_with_attachments
            from routes.procurement import po_pdf_context
            link = await approval_engine._link(KIND, po["po_id"], sub, step["employee_id"], "email")
            pdf = build_po_pdf(await po_pdf_context(po, settings))
            r = await send_email_with_attachments([p["email"]], f"[Nishka One] Approve Purchase Order {po.get('number')} — {sup}", _mail_html(po, settings, step, link),
                                                  [(f"{po['number']}.pdf", pdf, "application/pdf")])
            row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            row["email"] = f"failed: {e}"
    i = ap["current"]
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {f"approval.steps.{i}.asked_at": _now(), f"approval.steps.{i}.ask": {"whatsapp": row.get("whatsapp"), "email": row.get("email")}}})
    return row


async def _carry_over(po: dict, steps: list) -> str:
    """pt.590 — owner: whoever already approved the request is not asked again on the PO when it has the request's supplier and its
    total (AED, incl. VAT) is not higher than what was approved. Marks those steps approved in place; returns the history note."""
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "approvals": 1, "number": 1, "selected_supplier_id": 1, "approved_est_total": 1, "est_total": 1}) or {}
    approved: dict = {}
    for a in pr.get("approvals") or []:
        if (a.get("action") or "approved") not in ("approved", "approve"):
            continue
        for p in [a.get("by") or {}] + list(a.get("on_behalf_of") or []):
            eid = str((p or {}).get("employee_id") or "")
            if eid:
                approved.setdefault(eid, a.get("at"))
    if not any(s["employee_id"] in approved for s in steps):
        return ""
    sup_ok = bool(pr.get("selected_supplier_id")) and str(pr["selected_supplier_id"]) == str(po.get("supplier_id") or "")
    limit = pr.get("approved_est_total") if pr.get("approved_est_total") is not None else pr.get("est_total")
    po_aed = po.get("total_aed") if po.get("total_aed") is not None else fx.to_aed(po.get("total"), po.get("currency"), po.get("fx_per_aed"))
    if not sup_ok:
        return f"Asked again — the supplier is not the one on the approved request {pr.get('number') or ''}".strip()
    if limit is None or float(po_aed or 0) > float(limit) + 1.0:
        return f"Asked again — the PO total {alerts._money(po_aed)} is higher than the {alerts._money(limit)} approved on {pr.get('number')}"
    names = []
    for s in steps:
        if s["employee_id"] in approved:
            at = approved[s["employee_id"]]
            s.update(state="approved", at=at.isoformat() if hasattr(at, "isoformat") else (at or _now()), via="request", by={"employee_id": s["employee_id"], "name": s["name"]},
                     note=f"Approved on {pr.get('number')} — same supplier, PO total not higher")
            names.append(f"{s['name']} ({s['label']})")
    return f"Carried over from {pr.get('number')} (same supplier, total not higher): " + ", ".join(names)


async def start(po: dict, actor: dict, settings: dict) -> dict:
    """Send a draft PO for approval (new round) — called right after the PO is created and by "Send for approval"."""
    from routes.procurement import _audit, _hist
    if po.get("status") != "draft":
        raise HTTPException(status_code=400, detail="Only a draft purchase order goes for approval")
    steps = await chain_for(po)
    rnd = int((po.get("approval") or {}).get("round") or 0) + 1
    carried = "" if po.get("approval_ever_rejected") else await _carry_over(po, steps)   # pt.590 — never after someone rejected this PO
    first = next((i for i, s in enumerate(steps) if s["state"] != "approved"), None) if steps else 0
    done = first is None
    ap = {"status": "approved" if done else "pending", "steps": steps, "current": first, "round": rnd, "started_at": _now(),
          "started_by": {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or ""}, "done_at": _now() if done else None}
    chain = " → ".join(f"{s['name'] or 'not mapped'} ({s['label']})" for s in steps)
    hist = [_hist(actor, "approval_requested", f"Sent for approval{f' (round {rnd})' if rnd > 1 else ''}: {chain}")] + ([_hist(actor, "approval_carried", carried)] if carried else [])
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"approval": ap, "updated_at": _now()}, "$push": {"history": {"$each": hist}}})
    await _audit(actor, "po_approval_requested", "purchase_order", po["po_id"], po.get("number", ""), chain + (f" · {carried}" if carried else ""), po.get("branch", ""))
    if done:   # every box already approved the request → straight to the supplier
        from routes import procurement_po_docs as po_docs
        sup = (po.get("supplier") or {}).get("name") or "the supplier"
        alerts.kick(_tell_buyer({**po, "approval": ap}, settings, f"✅ PO approved · {po.get('number')} · {sup}", f"{carried}. {po.get('number')} goes to {sup} by itself (e-mail + WhatsApp) once the signatures and the supplier's e-mail are in.", "#0F766E", "po_approval_done"))
        alerts.kick(po_docs.auto_issue_and_send(po["po_id"]))
    else:
        alerts.kick(_ask({**po, "approval": ap}, settings))  # WhatsApp + e-mail with the PDF in the background — the tap answers at once
    return {"approval": ap, "asked": {"queued": not done, "employee_id": (steps[first] if steps and first is not None and first < len(steps) else {}).get("employee_id")}}


async def _tell_buyer(po: dict, settings: dict, head: str, lead: str, tone: str, kind: str) -> None:
    ids = [str((po.get(k) or {}).get("employee_id") or "") for k in ("created_by", "requested_by")]
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1, "number": 1, "branch": 1}) or {}
    people = (await alerts._contacts({"employee_id": {"$in": [i for i in ids if i and i != "system"]}})) + await alerts.po_team(pr, settings)
    if await _is_test(po):
        people = [p for p in people if p.get("employee_id") in ids]
    pseudo = {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status")}
    rows = [("Purchase order", po.get("number", "")), ("Supplier", (po.get("supplier") or {}).get("name") or ""), ("Store", po.get("branch", "")), ("Order value", fx.doc_money(po))]
    await alerts._dispatch(kind=kind, pr=pseudo, people=people, wa_text=f"{head} | {lead} | Open: {_portal(po['po_id'])}", subject=f"[Nishka One] {head}",
                           html=alerts._html(head, lead, rows, "Open the PO", _portal(po["po_id"]), tone), settings=settings, notif_title=head[:80], notif_type=f"proc_{kind}",
                           stage=po.get("status"), po=po, notif_message=lead)


async def decide(po: dict, actor_id: str, action: str, note: str = "", via: str = "app") -> str:
    """Approve / reject the current step (the named approver, or 007 / SuperAdmin on their behalf). Returns a one-line message."""
    from routes.procurement import _audit, get_settings
    note = (note or "").strip()[:500]
    ap = po.get("approval") or {}
    step = current_step(po)
    if po.get("status") != "draft" or not step:
        raise HTTPException(status_code=400, detail=f"{po.get('number')} is not waiting for an approval")
    eid = str(actor_id)
    behalf = eid != step["employee_id"]
    if behalf and not await can_override(eid):
        raise HTTPException(status_code=403, detail=f"Waiting for {step['name'] or 'the signer'} ({step['label']}) to approve {po.get('number')}")
    if action == "reject" and len(note) < 3:
        raise HTTPException(status_code=400, detail="A short reason is required to reject")
    me = (await _full_names([eid])).get(eid) or eid
    i = ap["current"]
    nxt_i = next((j for j in range(i + 1, len(ap["steps"])) if ap["steps"][j].get("state") != "approved"), None)   # pt.590 — carried-over boxes are skipped
    last = nxt_i is None
    now = _now()
    sets = {f"approval.steps.{i}.state": "approved" if action == "approve" else "rejected", f"approval.steps.{i}.at": now, f"approval.steps.{i}.via": via, f"approval.steps.{i}.note": note or None,
            f"approval.steps.{i}.by": {"employee_id": eid, "name": me + (" (on behalf)" if behalf else "")}, "updated_at": now}
    if action == "reject":
        sets.update({"approval.status": "rejected", "approval.current": None, "approval.done_at": now, "approval_ever_rejected": True})
    elif last:
        sets.update({"approval.status": "approved", "approval.current": None, "approval.done_at": now})
    else:
        sets["approval.current"] = nxt_i
    who = f"{me}{' on behalf of ' + step['name'] if behalf else ''}"
    text = (f"{step['label']}: approved by {who}" if action == "approve" else f"{step['label']}: rejected by {who} — {note}") + f" (via {via})"
    hist = {"at": now, "by": {"employee_id": eid, "name": me}, "action": "approval_approved" if action == "approve" else "approval_rejected", "note": text}
    res = await db.proc_purchase_orders.update_one({"po_id": po["po_id"], "status": "draft", "approval.status": "pending", "approval.current": i}, {"$set": sets, "$push": {"history": hist}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="Someone already decided this step — refresh the PO")
    await _audit({"employee_id": eid, "name": me}, "po_approval_" + ("approved" if action == "approve" else "rejected"), "purchase_order", po["po_id"], po.get("number", ""), text, po.get("branch", ""))
    fresh = await db.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0, "history": 0})
    settings = await get_settings()
    sup = (po.get("supplier") or {}).get("name") or "the supplier"
    if action == "reject":  # notifications go out in the background — the tap answers at once
        alerts.kick(_tell_buyer(fresh, settings, f"✕ PO rejected · {po.get('number')} · {sup}", f"{who} rejected {po.get('number')} ({step['label']}): {note}. Fix it and send it for approval again.", "#B91C1C", "po_approval_rejected"))
        return f"{po.get('number')} rejected — the preparer sees your reason."
    if last:
        from routes import procurement_po_docs as po_docs
        alerts.kick(_tell_buyer(fresh, settings, f"✅ PO approved · {po.get('number')} · {sup}", f"Every approver has approved {po.get('number')} (last: {who}). It goes to {sup} by itself (e-mail + WhatsApp) once the signatures and the supplier's e-mail are in — or send it from the PO page.", "#0F766E", "po_approval_done"))
        alerts.kick(po_docs.auto_issue_and_send(po["po_id"]))   # pt.590 — owner: sent automatically once every sign-off is in
        return f"{po.get('number')} approved — fully approved; it goes to {sup} automatically."
    alerts.kick(_ask(fresh, settings))
    nxt = current_step(fresh) or {}
    return f"{po.get('number')} approved — now with {nxt.get('name') or 'the next approver'} ({nxt.get('label') or ''})."


async def mine(eid: str) -> list:
    """Draft POs whose current approval step is this person — for the Approvals inbox (portal + app)."""
    from routes.procurement import po_preparer
    out = []
    async for po in db.proc_purchase_orders.find({"status": "draft", "approval.status": "pending"}, {"_id": 0, "history": 0}).sort("created_at", 1):
        st = current_step(po)
        if st and st["employee_id"] == str(eid):
            out.append({"po_id": po["po_id"], "number": po.get("number"), "pr_number": po.get("pr_number"), "branch": po.get("branch"), "supplier": {"name": (po.get("supplier") or {}).get("name")},
                        "total": po.get("total"), "lines": [{"description": l.get("description"), "qty": l.get("qty"), "unit": l.get("unit"), "total": l.get("total")} for l in (po.get("lines") or [])[:6]],
                        "line_count": len(po.get("lines") or []), "my_label": st["label"], "asked_at": st.get("asked_at") or (po.get("approval") or {}).get("started_at"),
                        "prepared_by": po_preparer(po).get("name")})
    return out


async def _load(po_id: str, request: Request):
    from routes.procurement import _ctx, _get_po, can_manage_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    return actor, settings, caps, po, await can_manage_po(po, actor, caps)


@router.post("/purchase-orders/{po_id}/approval/request")
async def request_approval(po_id: str, request: Request):
    from routes.procurement import get_po
    actor, settings, caps, po, manage = await _load(po_id, request)
    if not manage:
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can send it for approval")
    if (po.get("approval") or {}).get("status") == "pending":
        raise HTTPException(status_code=400, detail="This PO is already waiting for approval — use Remind")
    if (po.get("approval") or {}).get("status") == "approved":
        raise HTTPException(status_code=400, detail="This PO is already approved")
    r = await start(po, actor, settings)
    first = (r["approval"]["steps"] or [{}])[0]
    return {"ok": True, "message": f"Sent for approval — {first.get('name') or 'the first approver'} ({first.get('label', '')}) has been asked", "asked": r["asked"], "po": await get_po(po_id, request)}


@router.post("/purchase-orders/{po_id}/approval/remind")
async def remind_approver(po_id: str, request: Request):
    from routes.procurement import get_po
    actor, settings, caps, po, manage = await _load(po_id, request)
    if not manage:
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can remind the approver")
    cur = current_step(po)
    if not cur or not cur["employee_id"]:
        raise HTTPException(status_code=400, detail="Nobody to remind — the PO is not waiting on a mapped approver")
    # pt.572 — "Resend approval link": a fresh WhatsApp one-tap + e-mail with the PDF, at most once every 10 minutes per PO step
    from routes.procurement_resend import channels, claim, release
    rec = {"at": _now(), "by": str(actor.get("employee_id") or ""), "by_name": actor.get("name") or "", "to": cur["name"], "step": po["approval"].get("current"), "round": po["approval"].get("round")}
    prev = await claim(db.proc_purchase_orders, {"po_id": po_id}, {"step": rec["step"], "round": rec["round"]}, rec, cur["name"] or "the approver")
    row = await _ask(po, settings, resend=True)
    if row.get("skipped"):
        await release(db.proc_purchase_orders, {"po_id": po_id}, prev)
        raise HTTPException(status_code=400, detail=f"Could not send: {row['skipped']}")
    from routes.procurement import _hist
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"history": _hist(actor, "approval_link_resent", f"Fresh approval link sent to {cur['name']} ({cur['label']})")}})
    return {"ok": True, "message": f"Fresh approval link sent to {cur['name']} — {channels([row])}", "asked": row, "approval_resent": rec, "po": await get_po(po_id, request)}


@router.post("/purchase-orders/{po_id}/approval/approve")
async def approve_po(po_id: str, body: NoteIn, request: Request):
    from routes.procurement import get_po
    actor, settings, caps, po, _ = await _load(po_id, request)
    msg = await decide(po, str(actor.get("employee_id") or ""), "approve", body.note or "", "app")
    return {"ok": True, "message": msg, "po": await get_po(po_id, request)}


@router.post("/purchase-orders/{po_id}/approval/reject")
async def reject_po(po_id: str, body: NoteIn, request: Request):
    from routes.procurement import get_po
    actor, settings, caps, po, _ = await _load(po_id, request)
    msg = await decide(po, str(actor.get("employee_id") or ""), "reject", body.note or "", "app")
    return {"ok": True, "message": msg, "po": await get_po(po_id, request)}
