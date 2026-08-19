"""pt.190 — one-time: back up + downscale oversized inline avatars.

Any user whose base64 `profile_picture` is larger than THRESHOLD is downscaled
to a compact JPEG. The ORIGINAL is preserved in `user_avatars_backup` first, so
this is fully reversible. Safe to re-run (skips already-small avatars)."""
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pymongo import MongoClient
from helpers.avatar import downscale_data_uri

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
THRESHOLD = 150 * 1024  # chars of base64

client = MongoClient(MONGO_URL)
db = client[DB_NAME]

processed = 0
for u in db.users.find({}, {"employee_id": 1, "profile_picture": 1, "name": 1}):
    pp = u.get("profile_picture") or ""
    if len(pp) <= THRESHOLD:
        continue
    eid = u.get("employee_id")
    before_kb = len(pp) / 1024
    # Backup original (only once)
    if not db.user_avatars_backup.find_one({"employee_id": eid}):
        db.user_avatars_backup.insert_one({
            "employee_id": eid,
            "original": pp,
            "size_bytes": len(pp),
            "backed_up_at": datetime.now(timezone.utc).isoformat(),
        })
    try:
        small = downscale_data_uri(pp)
    except Exception as e:
        print(f"  SKIP {eid} ({u.get('name')}): {e}")
        continue
    db.users.update_one({"employee_id": eid}, {"$set": {"profile_picture": small}})
    after_kb = len(small) / 1024
    processed += 1
    print(f"  {eid} ({u.get('name')}): {before_kb:.0f}KB -> {after_kb:.1f}KB (backed up)")

print(f"Done. Downscaled {processed} avatar(s). Backups in user_avatars_backup.")
