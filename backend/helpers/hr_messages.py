"""Messages between HR and one candidate, shown in HR's candidate screen and on the candidate page (careers site / portal).

Collection hr_candidate_messages, one document per message:
  {message_id, candidate_id, sender: "hr" | "candidate", by, by_name, text, at, read_by_hr, read_by_candidate}
The candidate never sees which HR person wrote (by_name is shown to HR only; the candidate sees "Nishka HR")."""
import uuid
from typing import List

from database import db
from helpers.hr_access import clean_text, now_iso

MAX_LEN = 2000
CLOSED = ("withdrawn",)            # after a withdrawal nobody writes on that application any more
_indexed = False


async def _ensure_indexes():
    global _indexed
    if _indexed:
        return
    await db.hr_candidate_messages.create_index([("candidate_id", 1), ("at", 1)])
    await db.hr_candidate_messages.create_index("message_id", unique=True)
    _indexed = True


def clean(text: str) -> str:
    return clean_text(text, MAX_LEN)


async def add(candidate_id: str, sender: str, by: str, by_name: str, text: str) -> dict:
    await _ensure_indexes()
    m = {"message_id": uuid.uuid4().hex[:12], "candidate_id": candidate_id, "sender": sender, "by": by, "by_name": by_name,
         "text": text, "at": now_iso(), "read_by_hr": sender == "hr", "read_by_candidate": sender == "candidate"}
    await db.hr_candidate_messages.insert_one(dict(m))
    return m


async def thread(candidate_id: str, *, for_candidate: bool) -> List[dict]:
    await _ensure_indexes()
    rows = await db.hr_candidate_messages.find({"candidate_id": candidate_id}, {"_id": 0}).sort("at", 1).to_list(500)
    if for_candidate:   # the candidate sees the company, not the HR person, and no read flags of HR
        return [{"message_id": r["message_id"], "from": r["sender"], "name": "Nishka HR" if r["sender"] == "hr" else "You", "text": r["text"], "at": r["at"]} for r in rows]
    return [{"message_id": r["message_id"], "from": r["sender"], "name": r.get("by_name") or r.get("by"), "text": r["text"], "at": r["at"],
             "read_by_candidate": bool(r.get("read_by_candidate"))} for r in rows]


async def unread(candidate_id: str, *, for_candidate: bool) -> int:
    await _ensure_indexes()
    flt = {"candidate_id": candidate_id, "sender": "hr", "read_by_candidate": False} if for_candidate else \
          {"candidate_id": candidate_id, "sender": "candidate", "read_by_hr": False}
    return await db.hr_candidate_messages.count_documents(flt)


async def mark_read(candidate_id: str, *, by_candidate: bool) -> None:
    await _ensure_indexes()
    if by_candidate:
        await db.hr_candidate_messages.update_many({"candidate_id": candidate_id, "sender": "hr", "read_by_candidate": False}, {"$set": {"read_by_candidate": True}})
    else:
        await db.hr_candidate_messages.update_many({"candidate_id": candidate_id, "sender": "candidate", "read_by_hr": False}, {"$set": {"read_by_hr": True}})
