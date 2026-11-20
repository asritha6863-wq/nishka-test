"""pt.560 — store-wise duty shifts (owner's list, 20/11/2026). Idempotent by name 'STORE — NAME'; stores not listed keep the general shifts.
Barsha: shift 2 = shift 3 → one 13:30–23:00. Edit later in the admin portal → Shift Master (store tick-boxes).
Run: cd /app/backend && python3 scripts/pt560_store_shifts.py [--apply]"""
import asyncio
import sys
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

S, C, D = "split", "continuous", "direct"
PLAN = {
    "KARAMA": [("DAY SHIFT", C, [("11:30", "21:30")]), ("SPLIT SHIFT", S, [("10:00", "13:30"), ("17:30", "22:30")]),
               ("AFTERNOON SHIFT", C, [("13:30", "22:30")]), ("FULL DAY SHIFT", D, [("10:00", "22:30")])],
    "HAMDAN": [("SPLIT SHIFT", S, [("10:00", "14:00"), ("18:00", "23:00")]), ("AFTERNOON SHIFT", C, [("14:00", "23:00")]),
               ("FULL DAY SHIFT", D, [("10:00", "23:00")]), ("GRE SHIFT", C, [("12:00", "22:00")])],
    "SAFARI MALL": [("SPLIT SHIFT", S, [("10:00", "14:00"), ("18:00", "23:30")]), ("AFTERNOON SHIFT", C, [("14:00", "23:30")]), ("DAY SHIFT", C, [("12:00", "23:30")])],
    "MUSAFFAH": [("SPLIT SHIFT", S, [("10:00", "14:00"), ("18:00", "23:30")]), ("AFTERNOON SHIFT", C, [("14:00", "23:30")]), ("DAY SHIFT", C, [("12:00", "22:00")])],
    "BARSHA": [("SPLIT SHIFT", S, [("10:00", "13:30"), ("17:30", "23:00")]), ("AFTERNOON SHIFT", C, [("13:30", "23:00")])],
}


async def main(apply: bool):
    from routes.duty_roster import _all_stores, get_settings
    stores = await _all_stores(await get_settings())
    missing = [s for s in PLAN if s not in stores]
    if missing:
        raise SystemExit(f"Not duty-roster stores: {missing} (stores: {stores})")
    now = datetime.now(timezone.utc).isoformat()
    for store, rows in PLAN.items():
        for order, (name, kind, slots) in enumerate(rows, 1):
            full = f"{store} — {name}"
            doc = {"shift_type": kind, "slots": [{"start": a, "end": b} for a, b in slots], "stores": [store], "order": order, "is_active": True, "break_minutes": 0,
                   "description": f"{store} shift {order} (owner's store-wise list, pt.560)", "updated_at": now}
            have = await db.shifts.find_one({"name": full}, {"_id": 0, "shift_id": 1})
            print(("update " if have else "create ") + full, " & ".join(f"{a}-{b}" for a, b in slots))
            if apply:
                if have:
                    await db.shifts.update_one({"name": full}, {"$set": doc})
                else:
                    await db.shifts.insert_one({"shift_id": f"SH-{uuid.uuid4().hex[:8].upper()}", "name": full, "created_at": now, **doc})
    print("applied" if apply else "dry run — add --apply")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
