"""pt.408 — dedicated QA admin test login (idempotent).

    cd /app/backend && python3 scripts/seed_qa_admin.py

Reads QA_ADMIN_ID / QA_ADMIN_PASSWORD from backend/.env. The account has NO phone / e-mail (so no WhatsApp,
no login-alert mail, no OTP), is flagged is_test_account so HR alerts, admin lock-links, next-id and the
Module Audit skip it, and sits at HO / IT so it never lands on a sales roster."""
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

QA_FIELDS = {
    "name": "QA-ADMIN (TEST)", "first_name": "QA-ADMIN", "last_name": "(TEST)",
    "role": "superadmin", "is_admin": True, "is_active": True, "status": "active",
    "branch_id": "HO", "branch": "HO", "department": "IT", "designation": "QA TEST ACCOUNT",
    "work_email": None, "email": None, "personal_email": None,
    "mobile_number": None, "official_mobile": None, "personal_mobile": None, "date_of_birth": None,
    "is_test_account": True, "notifications_opt_out": True, "exclude_from_targets": True,
    "must_change_password": False, "is_locked": False, "failed_login_attempts": 0,
}


async def main() -> None:
    eid = (os.environ.get("QA_ADMIN_ID") or "").strip()
    pwd = (os.environ.get("QA_ADMIN_PASSWORD") or "").strip()
    if not eid or not pwd:
        raise SystemExit("QA_ADMIN_ID / QA_ADMIN_PASSWORD missing in backend/.env")
    now = datetime.now(timezone.utc).isoformat()
    existing = await db.users.find_one({"employee_id": eid}, {"_id": 0, "employee_id": 1})
    await db.users.update_one(
        {"employee_id": eid},
        {"$set": {**QA_FIELDS, "employee_id": eid, "password": hash_password(pwd), "password_changed_at": now, "updated_at": now},
         "$setOnInsert": {"created_at": now, "created_by": "seed_qa_admin"}},
        upsert=True,
    )
    await bump_session_epoch(eid)
    print(f"qa admin {eid}: {'updated' if existing else 'created'}")


if __name__ == "__main__":
    asyncio.run(main())
