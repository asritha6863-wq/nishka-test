"""QA helper — create / delete a throw-away staff account for password-reset tests (shared DB: never test on real staff).
Usage: python scripts/qa_reset_user.py create|delete   (employee_id 9901, password = DOB default 01011990, mobile +971500009901)"""
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
from helpers.auth import hash_password  # noqa: E402

QA_ID = "9901"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

if __name__ == "__main__":
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "create").lower()
    if cmd == "delete":
        r = db.users.delete_one({"employee_id": QA_ID, "qa_throwaway": True})
        db.login_otps.delete_many({"employee_id": QA_ID})
        db.password_reset_tickets.delete_many({"employee_id": QA_ID})
        db.notifications.delete_many({"recipient_employee_id": QA_ID})
        db.audit_log.delete_many({"employee_id": QA_ID})
        print("deleted", r.deleted_count)
    else:
        db.users.delete_one({"employee_id": QA_ID})
        db.users.insert_one({"user_id": f"qa-{QA_ID}", "employee_id": QA_ID, "name": "QA RESET TESTER", "first_name": "QA", "last_name": "TESTER", "designation": "QA", "role": "employee",
                             "grade": "D3", "department": "IT", "branch": "HO", "mobile_number": "+971500009901", "official_mobile": "+971500009901", "date_of_birth": "1990-01-01",
                             "password": hash_password("01011990"), "must_change_password": False, "is_active": True, "qa_throwaway": True, "created_at": datetime.now(timezone.utc)})
        print("created", QA_ID, "password 01011990")
