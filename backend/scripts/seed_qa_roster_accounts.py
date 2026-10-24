"""pt.419 — three QA Duty-Roster accounts for HAMDAN (idempotent, flagged is_test_account, no phone / e-mail → no WhatsApp / OTP).
    cd /app/backend && python3 scripts/seed_qa_roster_accounts.py          # create / refresh
    cd /app/backend && python3 scripts/seed_qa_roster_accounts.py --remove # delete them again
Password = QA_ADMIN_PASSWORD from backend/.env (same as the QA admin).
  9011 QA-MANAGER  — Deputy Manager-Sales, HAMDAN, Portal Access → Duty Roster (plans HAMDAN rosters)
  9012 QA-DIRECTOR — Store Director, HAMDAN, listed as approver in Duty Roster settings
  9013 QA-STAFF    — Sales Executive, HAMDAN, no roster authority (must be denied the module; sees only My Duty)"""
import asyncio
import os
import sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
from database import db  # noqa: E402
from helpers.auth import hash_password  # noqa: E402
from helpers.session_auth import bump_session_epoch  # noqa: E402

STORE = "HAMDAN"
COMMON = {"branch_id": STORE, "branch": STORE, "department": "SALES", "is_active": True, "status": "active",
          "work_email": None, "email": None, "personal_email": None, "mobile_number": None, "official_mobile": None, "personal_mobile": None, "date_of_birth": None,
          "is_test_account": True, "notifications_opt_out": True, "exclude_from_targets": True, "must_change_password": False, "is_locked": False, "failed_login_attempts": 0}
ACCOUNTS = {
    "9011": {"name": "QA-MANAGER (TEST)", "first_name": "QA-MANAGER", "last_name": "(TEST)", "role": "manager", "designation": "DEPUTY MANAGER-SALES", "portal_access": ["duty-roster"], "portal_branches": [STORE]},
    "9012": {"name": "QA-DIRECTOR (TEST)", "first_name": "QA-DIRECTOR", "last_name": "(TEST)", "role": "director", "designation": "STORE DIRECTOR", "portal_access": [], "portal_branches": []},
    "9013": {"name": "QA-STAFF (TEST)", "first_name": "QA-STAFF", "last_name": "(TEST)", "role": "employee", "designation": "SALES EXECUTIVE", "portal_access": [], "portal_branches": []},
}


async def main(remove: bool) -> None:
    ids = list(ACCOUNTS)
    if remove:
        n = (await db.users.delete_many({"employee_id": {"$in": ids}, "is_test_account": True})).deleted_count
        await db.duty_roster_settings.update_one({"_id": "settings"}, {"$pull": {f"store_roles.{STORE}.approvers": "9012"}})
        for col in ("duty_rosters", "duty_roster_changes", "duty_roster_history", "duty_roster_swaps"):
            await db[col].delete_many({"$or": [{"created_by": {"$in": ids}}, {"requested_by": {"$in": ids}}, {"requester": {"$in": ids}}, {"employee_id": {"$in": ids}}]})
        await db.notifications.delete_many({"employee_id": {"$in": ids}})
        print(f"removed {n} QA roster account(s)")
        return
    pwd = (os.environ.get("QA_ADMIN_PASSWORD") or "").strip()
    if not pwd:
        raise SystemExit("QA_ADMIN_PASSWORD missing in backend/.env")
    now = datetime.now(timezone.utc).isoformat()
    for eid, f in ACCOUNTS.items():
        await db.users.update_one({"employee_id": eid}, {"$set": {**COMMON, **f, "employee_id": eid, "password": hash_password(pwd), "password_changed_at": now, "updated_at": now},
                                                          "$setOnInsert": {"created_at": now, "created_by": "seed_qa_roster_accounts"}}, upsert=True)
        await bump_session_epoch(eid)
    await db.duty_roster_settings.update_one({"_id": "settings"}, {"$addToSet": {f"store_roles.{STORE}.approvers": "9012"}})
    print("qa roster accounts ready:", ", ".join(f"{k} {v['name']}" for k, v in ACCOUNTS.items()))


if __name__ == "__main__":
    asyncio.run(main("--remove" in sys.argv))
