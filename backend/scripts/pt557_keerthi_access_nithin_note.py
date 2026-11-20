"""pt.557 — live data (idempotent): (1) Keerthi Mohan 064 (Fathima's line manager) gets Procurement 'view' in her Permission Center override so
her e-mail Approve link for PR-2026-0164 works right away (the new rule — line managers / named approvers get Procurement — needs the redeploy);
(2) Nithin Das 005 (Marketing head) gets ONE in-app note: PR-2026-0164 is over the Marketing budget → 'Request budget top-up'.
Run: cd /app/backend && python3 scripts/pt557_keerthi_access_nithin_note.py"""
import asyncio
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402
from helpers.notifications import create_notification  # noqa: E402
from helpers.permissions import verify_permission  # noqa: E402

PR_ID = "a1ab9295-65c8-4bc0-9b25-7271e795c779"   # PR-2026-0164 Fathima · Red Pencil bill
NOTE_TYPE = "proc_budget_topup_hint"


async def main():
    if not await db.user_rbac_overrides.find_one({"employee_id": "064", "permissions.procurement": "view"}):   # the live build still needs the grant
        await db.user_rbac_overrides.update_one({"employee_id": "064"}, {"$set": {"permissions.procurement": ["view"], "updated_at": datetime.now(timezone.utc).isoformat(),
                                                                                  "updated_by": "superadmin", "note": "pt.557 — line manager approves her team's procurement requests"}}, upsert=True)
        await db.proc_audit.insert_one({"at": datetime.now(timezone.utc).isoformat(), "by": {"employee_id": "system", "name": "Nishka One (owner request pt.557)"},
                                        "action": "procurement_access_granted", "entity": "user", "entity_id": "064", "number": "",
                                        "note": "Keerthi Mohan — Procurement view (Fathima's line manager; her Approve link for PR-2026-0164 was refused)"})
    print("064 procurement:", await verify_permission("064", "procurement", "view"))
    pr = await db.proc_requisitions.find_one({"pr_id": PR_ID}, {"_id": 0, "number": 1, "status": 1, "budget": 1, "est_total": 1})
    if await db.notifications.find_one({"recipient_employee_id": "005", "notification_type": NOTE_TYPE, "reference_id": PR_ID}):
        print("note to 005 already sent")
        return
    over = max((ln["over_by"] for ln in (pr.get("budget") or {}).get("lines") or [] if ln.get("over")), default=0)
    if not over:
        print("PR-2026-0164 is no longer over budget — no note sent")
        return
    await create_notification(f"Budget top-up needed · {pr['number']}",
                              f"Fathima's Red Pencil bill {pr['number']} (AED {pr['est_total']:,.2f}) is AED {over:,.2f} over the AED 20,000 Marketing budget for "
                              f"{pr['budget']['month']}. As Marketing head you can ask Finance for a top-up: open the request → 'Request budget top-up'.",
                              NOTE_TYPE, recipient_employee_id="005", reference_type="requisition", reference_id=PR_ID)
    print("note sent to 005 (Nithin Das)")


asyncio.run(main())
