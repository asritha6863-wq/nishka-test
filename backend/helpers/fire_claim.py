"""Race-safe daily/weekly fire-claim for the report schedulers.

Each scheduler polls once per minute over a multi-minute window AND runs in BOTH
the preview and production pods against the SAME database. A plain
check-then-insert idempotency therefore double-sends (two polls — or two pods —
both pass the read before either writes). `claim_fire()` performs an atomic
insert guarded by a UNIQUE INDEX on the key field: exactly one caller wins per
(collection, key_value); everyone else must skip.
"""
import logging
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from database import db

logger = logging.getLogger(__name__)
_indexed: set = set()


async def _ensure_index(collection: str, key_field: str) -> None:
    sig = f"{collection}:{key_field}"
    if sig in _indexed:
        return
    # Remove any pre-existing duplicates (written by the old non-atomic logic)
    # so the unique index can be built.
    seen: dict = {}
    async for d in db[collection].find({}, {key_field: 1}):
        kv = d.get(key_field)
        if kv in seen:
            await db[collection].delete_one({"_id": d["_id"]})
        else:
            seen[kv] = d["_id"]
    try:
        await db[collection].create_index(key_field, unique=True)
    except Exception as e:
        logger.warning(f"[fire-claim] index {collection}.{key_field}: {e}")
    _indexed.add(sig)


async def claim_fire(collection: str, key_field: str, key_value: str) -> bool:
    """Atomically claim a fire. Returns True if THIS caller won (must send),
    False if it was already claimed (must skip)."""
    await _ensure_index(collection, key_field)
    try:
        await db[collection].insert_one({
            key_field: key_value,
            "claimed_at": datetime.now(timezone.utc),
            "success": None,
            "recipients": [],
            "error": "",
        })
        return True
    except DuplicateKeyError:
        return False


async def already_fired(collection: str, key_field: str, key_value: str) -> bool:
    return await db[collection].find_one({key_field: key_value}) is not None


async def record_fire_result(collection: str, key_field: str, key_value: str,
                             recipients: list, success: bool, error: str = "") -> None:
    """Update the claimed row with the send result (upsert covers the force= path
    where no claim was taken)."""
    await db[collection].update_one(
        {key_field: key_value},
        {"$set": {"recipients": recipients, "success": success,
                  "error": (error or "")[:300], "ran_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
