"""pt.509 — one-off: delete ALL travel requests (owner's request) and restart numbering at TR-2026-0001.
A full copy (request + audit + notify log + bell notifications) goes to `travel_requests_trash` first.
Dry run: python3 scripts/pt509_clear_travel.py · Live: python3 scripts/pt509_clear_travel.py --live"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"), override=False)


async def main(live: bool):
    from database import db
    trips = await db.travel_requests.find({}, {"_id": 0}).to_list(1000)
    ids = [t["trip_id"] for t in trips]
    q = {"trip_id": {"$in": ids}}
    side = {c: await db[c].find(q, {"_id": 0}).to_list(10000) for c in ("travel_audit", "travel_notify_log", "travel_files", "travel_claims", "travel_confirm_tokens")}
    bells = await db.notifications.find({"reference_id": {"$in": ids}}, {"_id": 0}).to_list(10000)
    print("trips", [(t["number"], t["status"]) for t in trips], {k: len(v) for k, v in side.items()}, "bells", len(bells))
    if not live:
        print("dry run — nothing changed")
        return
    await db.travel_requests_trash.insert_one({"trash_id": str(uuid.uuid4()), "deleted_at": datetime.now(timezone.utc), "reason": "owner: delete all travel requests, restart numbering (pt.509)",
                                              "trips": trips, **side, "notifications": bells, "counter_before": await db.travel_counters.find_one({"key": "TR-2026"}, {"_id": 0})})
    print("requests", (await db.travel_requests.delete_many(q)).deleted_count)
    for c in side:
        print(c, (await db[c].delete_many(q)).deleted_count)
    print("bells", (await db.notifications.delete_many({"reference_id": {"$in": ids}})).deleted_count)
    await db.travel_counters.update_one({"key": "TR-2026"}, {"$set": {"seq": 0}})
    print("counter", await db.travel_counters.find_one({"key": "TR-2026"}, {"_id": 0}))


if __name__ == "__main__":
    asyncio.run(main("--live" in sys.argv))
