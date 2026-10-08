"""pt.332 one-off — requisitions parked at Store Head approval although the Store Head raised them himself (old rule routed
them down to the store manager). Moves each to its next stage, pings the new approvers + the person above the Store Head, and
tells the manager the request no longer needs him.  Usage: python scripts/restage_store_head_self_raised.py [--commit]"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import db  # noqa: E402
from helpers.notifications import create_bulk_notifications  # noqa: E402
from routes import procurement_alerts as alerts  # noqa: E402
from routes.procurement import _now, _stage_label, get_settings  # noqa: E402

SYSTEM = {"employee_id": "system", "name": "Nishka One"}


async def main(commit: bool) -> None:
    heads = await alerts.branch_heads()
    settings = await get_settings()
    async for pr in db.proc_requisitions.find({"status": "pending_store_head"}, {"_id": 0}):
        if not alerts.store_head_self_raised(pr, heads):
            continue
        old_mgr = (heads.get(str(pr.get("branch") or "").upper()) or {}).get("manager_id")
        stages = [s for s in (pr.get("stages") or []) if s != "pending_store_head"]
        nxt = stages[0] if stages else "approved"
        print(f"{pr['number']} · {pr['branch']} · raised by {pr['requested_by'].get('name')} → {nxt} (was waiting on manager {old_mgr})")
        if not commit:
            continue
        ts = _now()
        ddmm = alerts._ddmmyyyy(ts)
        note = "Store Head raised this request — Store Head step skipped (never routed down to the store manager); goes straight to the next approver"
        hist = [{"at": ts, "by": SYSTEM, "action": "stage_skipped", "note": note},
                {"at": ts, "by": SYSTEM, "action": "re_routed", "note": f"Re-routed on {ddmm} after the Store Head rule change: moved from Store Head approval to {_stage_label(nxt)}"}]
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"status": nxt, "stages": stages, "skipped_stages": sorted({*(pr.get("skipped_stages") or []), "pending_store_head"}),
                                                                             "stage_entered_at": ts, "updated_at": ts}, "$push": {"history": {"$each": hist}}})
        await db.proc_audit.insert_one({"audit_id": __import__("uuid").uuid4().hex, "at": ts, "by": SYSTEM, "action": "pr_rerouted", "entity_type": "requisition", "entity_id": pr["pr_id"],
                                        "number": pr["number"], "note": hist[1]["note"], "branch": pr.get("branch") or ""})
        fresh = await db.proc_requisitions.find_one({"pr_id": pr["pr_id"]}, {"_id": 0})
        rows = await alerts.notify_stage(fresh, nxt, None, settings, reason="submitted") if nxt in alerts.STAGE_LABEL else []
        fyi = await alerts.notify_store_head_fyi(fresh, None, settings)
        if old_mgr:
            await create_bulk_notifications([old_mgr], f"No action needed · {pr['number']}", f"{pr['requested_by'].get('name')} (Store Head) raised {pr['number']} himself — it no longer needs your approval and has moved to {_stage_label(nxt)}.",
                                            "proc_no_action_needed", reference_type="requisition", reference_id=pr["pr_id"])
        print("  notified:", [(r["employee_id"], r["whatsapp"], r["email"]) for r in rows], "fyi:", [(r["employee_id"], r["whatsapp"]) for r in fyi], "manager told:", old_mgr)


if __name__ == "__main__":
    asyncio.run(main("--commit" in sys.argv))
