"""pt.572 — "Resend approval link" on a waiting purchase request: the requester, the Procurement team or an admin sends the people
the current step waits on a fresh WhatsApp + e-mail one-tap link (and the app bell). At most one resend per request every 10 minutes."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from database import db

router = APIRouter(prefix="/api/procurement", tags=["procurement"])
RESEND_GAP_MIN = 10


def too_soon(last: Optional[dict], name: str) -> None:
    at = (last or {}).get("at")
    if not at:
        return
    gap = datetime.now(timezone.utc) - datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    if gap < timedelta(minutes=RESEND_GAP_MIN):
        mins = int(gap.total_seconds() // 60)
        raise HTTPException(status_code=429, detail=f"A fresh link went to {name} {f'{mins} min ago' if mins else 'just now'} — try again in a few minutes")


async def claim(coll, flt: dict, same: dict, rec: dict, name: str) -> Optional[dict]:
    """Take the resend slot in one step (no resend for this same step in the last 10 minutes) → the previous record; 429 when taken."""
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=RESEND_GAP_MIN)).isoformat()
    free = {"$or": [{"approval_resent.at": {"$not": {"$gt": cutoff}}}, *({f"approval_resent.{k}": {"$ne": v}} for k, v in same.items())]}
    prev = await coll.find_one_and_update({**flt, **free}, {"$set": {"approval_resent": rec}}, projection={"_id": 0, "approval_resent": 1})
    if prev is None:
        too_soon((await coll.find_one(flt, {"_id": 0, "approval_resent": 1}) or {}).get("approval_resent"), name)
        raise HTTPException(status_code=429, detail=f"A fresh link went to {name} just now — try again in a few minutes")
    return prev.get("approval_resent")


async def release(coll, flt: dict, prev: Optional[dict]) -> None:
    """Nothing was sent → put the previous resend record back."""
    await coll.update_one(flt, {"$set": {"approval_resent": prev}} if prev else {"$unset": {"approval_resent": ""}})


def channels(rows: list) -> str:
    used = [lbl for k, lbl in (("whatsapp", "WhatsApp"), ("email", "e-mail")) if any(str(r.get(k) or "").startswith(("sent", "suppressed")) for r in rows)]
    return ", ".join(used + ["app bell"])


@router.post("/requisitions/{pr_id}/resend-approval")
async def resend_pr_approval(pr_id: str, request: Request):
    from routes import procurement as P
    from routes import procurement_alerts as alerts
    actor, settings, caps = await P._ctx(request)
    pr = await P._get_pr(pr_id, actor, caps)
    if pr["status"] not in P.PR_STAGES:
        raise HTTPException(status_code=400, detail="This request is not waiting for an approval")
    me = str(actor.get("employee_id") or "")
    if not (caps["admin"] or caps["procurement"] or str((pr.get("requested_by") or {}).get("employee_id") or "") == me):
        raise HTTPException(status_code=403, detail="Only the requester, the Procurement team or an admin can resend the approval link")
    people = [p for p in await alerts.stage_approvers(pr["status"], settings, pr) if p.get("employee_id")]
    if not people:
        raise HTTPException(status_code=400, detail=f"Nobody is set for the {P._stage_label(pr['status'])} step — set the approver in Settings")
    names = ", ".join(p.get("name") or p["employee_id"] for p in people[:3]) + (f" +{len(people) - 3}" if len(people) > 3 else "")
    rec = {"at": P._now(), "by": me, "by_name": actor.get("name") or me, "stage": pr["status"], "to": names}
    prev = await claim(db.proc_requisitions, {"pr_id": pr_id}, {"stage": pr["status"]}, rec, names)
    rows = await alerts.notify_stage(pr, pr["status"], actor, settings, reason="reminder")
    if not rows:
        await release(db.proc_requisitions, {"pr_id": pr_id}, prev)
        only_me = all(str(p["employee_id"]) == me for p in people)
        raise HTTPException(status_code=400, detail="You are the approver on this step — approve it from your inbox" if only_me
                            else "Nothing sent — on the test app only QA accounts receive messages")
    sent_to = ", ".join(r.get("name") or r["employee_id"] for r in rows[:3]) + (f" +{len(rows) - 3}" if len(rows) > 3 else "")
    rec["to"] = sent_to
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"approval_resent": rec},
                                                             "$push": {"history": P._hist(actor, "approval_link_resent", f"Fresh approval link sent to {sent_to}")}})
    await P._audit(actor, "pr_approval_resent", "requisition", pr_id, pr.get("number", ""), sent_to, pr.get("branch", ""))
    return {"ok": True, "message": f"Fresh approval link sent to {sent_to} — {channels(rows)}", "rows": rows, "approval_resent": rec}
