"""pt.624 — "Hand over" a request: it (with its PO and bill invoice) moves into another person's name — they see it under their
own requests, get the requester's reminders, ask Accounts for the payment and confirm the goods. Who may: the person it is under,
or an admin (007 / SuperAdmin). The giver keeps following it (can open it, in-app updates). Nothing is removed: the history keeps
who gave it to whom, and the PO keeps who created it."""
import html
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db

router = APIRouter(prefix="/api/procurement", tags=["procurement"])
DONE = {"closed": "closed", "cancelled": "cancelled", "rejected": "rejected", "issued": "already issued"}


class HandOverIn(BaseModel):
    to_id: str   # not `employee_id`: the session guard reads that as "acting as"
    note: Optional[str] = ""


def _rid(pr: dict) -> str:
    return str((pr.get("requested_by") or {}).get("employee_id") or "")


def can_hand_over(pr: dict, actor: dict, caps: dict) -> bool:
    return pr.get("status") not in DONE and bool(caps["admin"] or _rid(pr) == str(actor.get("employee_id") or ""))


async def _is_test(eid: str) -> bool:
    return bool(eid and await db.users.find_one({"employee_id": eid, "is_test_account": True}, {"_id": 1}))


def refusal(pr: dict, actor: dict, caps: dict, target: Optional[dict], prev_test: bool, actor_test: bool, target_can_open: bool,
            target_approves: bool = False) -> Optional[tuple]:
    """(status code, message) when this hand-over is not allowed — None when it is."""
    if pr.get("status") in DONE:
        return 400, f"{pr.get('number')} is {DONE[pr['status']]} — it can no longer be handed over"
    if not can_hand_over(pr, actor, caps):
        return 403, "Only the person this request is under, or an admin, can hand it over"
    if actor_test and not prev_test:
        return 403, "A test account can only hand over test requests"
    if not target:
        return 400, "Pick an active employee to hand this over to"
    name = target.get("name") or target["employee_id"]
    if str(target["employee_id"]) == _rid(pr):
        return 400, f"It is already under {name}"
    if bool(target.get("is_test_account")) != prev_test:
        return 400, "A test request can only go to a test account" if prev_test else "A real request cannot go to a test account"
    if not target_can_open:
        return 400, f"{name} does not have Procurement — turn it on for them in Permission Center first"
    if target_approves:   # nobody approves a request that is in their own name
        return 400, f"{name} is one of this request's approvers — it cannot go to them while it is waiting for approval"
    return None


async def approver_ids(pr: dict, settings: dict) -> set:
    """Everybody who still has to approve it (the current step and the ones after it) — empty once it is approved / still a draft."""
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    if pr.get("status") not in P.PR_STAGES:
        return set()
    chain = [s for s in pr.get("stages") or [] if s in P.PR_STAGES]
    left = chain[chain.index(pr["status"]):] if pr["status"] in chain else [pr["status"]]
    return {str(p.get("employee_id")) for s in left for p in await alerts.stage_approvers(s, settings, pr)}


def next_step(pr: dict, po: Optional[dict]) -> str:
    """What the new requester has to do from here."""
    from routes import procurement as P
    st, svc = pr.get("status"), pr.get("supply_kind") == "service"
    if st == "draft":
        return "It is still a draft — check it and submit it for approval."
    if st in P.PR_STAGES:
        return f"It is waiting for approval ({P._stage_label(st)}) — you will hear about every step."
    if st == "approved":
        return "It is approved — the purchase order comes next."
    if st == "po_created":
        got = "confirm the service on the request once it is done" if svc else "confirm the goods on the request when they arrive"
        if po and po.get("status") == "draft":
            return f"{po['number']} is a draft — once it is issued you ask Accounts for the payment and {got}."
        if po:
            return f"{po['number']} to {(po.get('supplier') or {}).get('name') or 'the supplier'} is issued. From now on you ask Accounts for the payment (open the PO → Ask for payment) and {got}."
        return f"The PO is made — {got}."
    if st == "goods_received":
        return f"The {'service is' if svc else 'goods are'} received — submit the supplier's invoice on the request."
    if st in ("invoice_submitted", "invoice_created"):
        return "The invoice is with Accounts — you will hear when it is paid."
    return "Open it to see where it stands."


async def _tell(pr: dict, po: Optional[dict], prev: dict, new: dict, actor: dict, settings: dict, note: str) -> None:
    """New requester: WhatsApp + e-mail + bell. The giver (when somebody else moved it): bell only."""
    from helpers.notifications import create_bulk_notifications
    from routes import procurement_alerts as alerts
    me, by = str(actor.get("employee_id") or ""), actor.get("name") or "An admin"
    people = await alerts._contacts({"employee_id": new["employee_id"]})
    if people and new["employee_id"] != me:
        was = "" if str(prev.get("employee_id")) == me else f" (it was under {prev.get('name')})"
        head = f"🤝 {pr['number']} is now yours — handed over by {alerts._first(by)}"
        lead = (f"Hi {alerts._first(new['name'])}, {by} handed purchase request {pr['number']} over to you{was}. {next_step(pr, po)}"
                + (f" Note: {note}" if note else ""))
        link = alerts.pr_link(pr["pr_id"])
        rows = alerts._pr_rows(pr) + [("Handed over by", by), ("Was under", prev.get("name") or "—")]
        await alerts._dispatch(kind="requester_handed_over", pr=pr, people=people, wa_text=f"{head} | {lead} | Open: {link}", subject=f"[Nishka One] {head}",
                               html=alerts._html(head.replace("🤝 ", ""), html.escape(lead), rows, "Open the request", link, "#0F766E"), settings=settings,
                               notif_title=head[:80], notif_type="proc_handed_over", notif_message=lead)
    if str(prev.get("employee_id") or "") not in ("", me, new["employee_id"]):
        await create_bulk_notifications([str(prev["employee_id"])], f"{pr['number']} is now under {alerts._first(new['name'])}",
                                        f"{by} handed {pr['number']} over to {new['name']}. You can still open it and follow it." + (f" Note: {note}" if note else ""),
                                        "proc_handed_over", reference_type="requisition", reference_id=pr["pr_id"])


@router.get("/requisitions/{pr_id}/hand-over/people")
async def hand_over_people(pr_id: str, request: Request):
    """Who it can go to: active staff (test requests: test accounts only), without the person it is under."""
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    actor, settings, caps = await P._ctx(request)
    pr = await P._get_pr(pr_id, actor, caps)
    if not can_hand_over(pr, actor, caps):
        raise HTTPException(status_code=403, detail="Only the person this request is under, or an admin, can hand it over")
    q = {**alerts._ACTIVE, "employee_id": {"$ne": _rid(pr)}, "is_test_account": True if await _is_test(_rid(pr)) else {"$ne": True}}
    people = await db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1}).sort("name", 1).to_list(2000)
    return {"people": people, "current": pr.get("requested_by")}


@router.post("/requisitions/{pr_id}/hand-over")
async def hand_over(pr_id: str, body: HandOverIn, request: Request):
    from helpers.permissions import verify_permission
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    actor, settings, caps = await P._ctx(request)
    pr = await P._get_pr(pr_id, actor, caps)
    prev, prev_id, to_id = pr.get("requested_by") or {}, _rid(pr), str(body.to_id or "").strip()
    target = await db.users.find_one({**alerts._ACTIVE, "employee_id": to_id}, {"_id": 0, "employee_id": 1, "name": 1, "is_test_account": 1}) if to_id else None
    no = refusal(pr, actor, caps, target, await _is_test(prev_id), await _is_test(str(actor.get("employee_id") or "")),
                 bool(target) and await verify_permission(to_id, "procurement", "view"), to_id in await approver_ids(pr, settings))
    if no:
        raise HTTPException(status_code=no[0], detail=no[1])
    ts, note = P._now(), (body.note or "").strip()[:500]
    new = {"employee_id": str(target["employee_id"]), "name": target.get("name") or str(target["employee_id"])}
    rec = {"from": prev, "to": new, "by": P._who(actor), "at": ts, "note": note}
    line = f"{prev.get('name') or prev_id} → {new['name']}" + (f" — {note}" if note else "")
    moved = await db.proc_requisitions.update_one(
        {"pr_id": pr_id, "requested_by.employee_id": prev_id, "status": {"$nin": list(DONE)}},
        {"$set": {"requested_by": new, "handover": rec, "updated_at": ts}, "$push": {"handovers": rec, "history": P._hist(actor, "handed_over", line)},
         "$addToSet": {"watchers": prev_id}})
    if not moved.modified_count:
        raise HTTPException(status_code=409, detail="This request just changed — reload it and try again")
    mine = {"pr_id": pr_id, "requested_by.employee_id": prev_id}
    await db.proc_purchase_orders.update_many(mine, {"$set": {"requested_by": new, "updated_at": ts}, "$push": {"history": P._hist(actor, "handed_over", line)}})
    await db.proc_invoices.update_many(mine, {"$set": {"requested_by": new}, "$push": {"history": P._hist(actor, "handed_over", line)}})
    await P._audit(actor, "pr_handed_over", "requisition", pr_id, pr["number"], line, pr["branch"])
    fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    po = await db.proc_purchase_orders.find_one({"po_id": fresh["po_id"]}, {"_id": 0, "history": 0}) if fresh.get("po_id") else None
    try:
        await _tell(fresh, po, prev, new, actor, settings, note)
    except Exception as e:  # noqa: BLE001 — the hand-over is saved; a failed message must not undo it
        P.logger.warning("[proc] hand-over notice failed for %s: %s", pr.get("number"), e)
    return await P.get_requisition(pr_id, request)
