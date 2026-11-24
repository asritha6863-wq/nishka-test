"""pt.591 — owner 24/11/2026, one-time fixes on boot (idempotent, each guarded by a boot_fixes flag):
1. Uday + Vaishnavi import POs and the VBS PO: Prepared by Sinan (016) · Checked and Verified by Vibin (006) · Approved by Javeed (007).
2. Helpdesk-born requests waiting on technical validation by the very IT person who sent them to Procurement → his check counts.
3. MD / Chairman approval paused: requests waiting on the MD step move on; draft POs waiting on a senior's box are re-sent (final = Javeed)."""
import logging
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from database import db

logger = logging.getLogger(__name__)
SYSTEM = {"employee_id": "system", "name": "Nishka One"}
SIGNERS_591 = [{"label": "Prepared by", "employee_id": "016"}, {"label": "Checked and Verified by", "employee_id": "006"}, {"label": "Approved by", "employee_id": "007"}]


async def _claim(key: str) -> bool:
    try:
        await db.boot_fixes.insert_one({"_id": key, "at": datetime.now(timezone.utc).isoformat()})
        return True
    except DuplicateKeyError:
        return False


async def _po_signers() -> list:
    from routes.procurement import _hist
    q = {"status": {"$ne": "cancelled"}, "created_at": {"$lt": "2026-11-25"}, "is_bill": {"$ne": True},
         "supplier.name": {"$regex": r"UDAY JEWELLERY|VAISHNAVI|^\s*V\s*B\s*S\b", "$options": "i"}}
    done = []
    async for po in db.proc_purchase_orders.find(q, {"_id": 0, "po_id": 1, "number": 1}):
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"signers_set": SIGNERS_591},
            "$push": {"history": _hist(SYSTEM, "signers_set", "Signature boxes set by the owner: Prepared by Sinan · Checked and Verified by Vibin · Approved by Javeed")}})
        done.append(po["number"])
    return done


async def _tech_checked() -> list:
    from routes.procurement import _finish_stage, get_settings
    settings = await get_settings()
    done = []
    async for pr in db.proc_requisitions.find({"status": "pending_tech_validation", "source": "helpdesk"}, {"_id": 0}):
        by = ((pr.get("history") or [{}])[0].get("by") or {})
        eid = str(by.get("employee_id") or "")
        if not eid or eid not in [str(x) for x in pr.get("tech_validator_ids") or []]:
            continue
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1}) or {"employee_id": eid, "name": by.get("name") or eid}
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": {"tech_checked_by": {"employee_id": eid, "name": u.get("name"), "ticket": pr.get("ticket_number")}}})
        await _finish_stage(pr["pr_id"], pr, "pending_tech_validation", u, settings,
                            f"Checked on Helpdesk {pr.get('ticket_number') or ''} — {u.get('name')} sent it to Procurement himself, so his technical check counts".replace("  ", " "))
        done.append(pr["number"])
    return done


async def _senior_paused() -> list:
    from routes.procurement import _finish_stage, get_settings
    from routes import procurement_po_approval as po_approval
    settings = await get_settings()
    if not settings.get("senior_approval_paused"):
        return []
    done = []
    async for pr in db.proc_requisitions.find({"status": "pending_md"}, {"_id": 0}):
        await _finish_stage(pr["pr_id"], pr, "pending_md", SYSTEM, settings, "MD approval paused by the owner (24/11/2026) — the final approval is Javeed's; the request moves on")
        done.append(pr["number"])
    seniors = {str(x) for x in (settings.get("senior_signer_ids") or []) + (settings.get("md_ids") or [])}
    async for po in db.proc_purchase_orders.find({"status": "draft", "approval.status": "pending"}, {"_id": 0}):
        ap = po.get("approval") or {}
        cur = ap.get("current")
        step = (ap.get("steps") or [])[cur] if isinstance(cur, int) and cur < len(ap.get("steps") or []) else {}
        if str(step.get("employee_id") or "") in seniors:
            await po_approval.start(po, SYSTEM, settings)
            done.append(po["number"])
    return done


async def run_once() -> list:
    out = []
    for key, fn in (("pt591_po_signers", _po_signers), ("pt591_tech_checked", _tech_checked), ("pt591_senior_paused", _senior_paused)):
        if await _claim(key):
            try:
                res = await fn()
                if res:
                    out.append(f"{key}: {', '.join(res)}")
            except Exception as e:  # noqa: BLE001
                logger.warning("[pt591] %s failed: %s", key, e)
    return out
