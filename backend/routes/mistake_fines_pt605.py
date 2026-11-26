"""pt.605 — owner 26/11/2026, once on boot (boot_fixes flag):
• Finance gets a 'Wrong Cash / Card / Tabby entry (payment mode)' ticket (FIN009) — counts as the picked staff member's mistake;
  'Card swiping machine error' (FIN005) counts too (staff member required). The current mistake tickets keep counting.
• Mistakes count from 27/11/2026 — earlier tickets no longer use up any of the allowed mistakes; messages from the same day.
• The weekly store mistakes report goes on Tuesday at 10:00 UAE (mail + WhatsApp)."""
import logging
from datetime import datetime, timezone

from database import db

logger = logging.getLogger(__name__)
START = "2026-11-27"
NEW_TYPE = {"code": "FIN009", "name": "Wrong Cash / Card / Tabby entry (payment mode)", "priority": "high", "sla_hours": 24, "mistake": True, "for_whom_required": True}


async def run_once() -> list:
    from routes.mistake_fines import SETTINGS
    from routes.procurement_pt591 import _claim
    if not await _claim("pt605_cash_card_mistakes"):
        return []
    out = []
    fin = await db.ticket_categories.find_one({"category_id": "finance"}, {"_id": 0, "types": 1})
    if fin:
        types = list(fin.get("types") or [])
        for t in types:
            if t.get("code") == "FIN005":
                t.update(mistake=True, for_whom_required=True)
        if not any(t.get("code") == "FIN009" for t in types):
            at = next((i for i, t in enumerate(types) if t.get("code") == "FIN999"), len(types))
            types.insert(at, dict(NEW_TYPE))
            out.append("Finance ticket FIN009 'Wrong Cash / Card / Tabby entry' added")
        await db.ticket_categories.update_one({"category_id": "finance"}, {"$set": {"types": types, "updated_at": datetime.now(timezone.utc).isoformat()}})
        out.append("FIN005 'Card swiping machine error' now counts as a mistake")
    await db[SETTINGS].update_one({"key": "main"}, {"$set": {"count_from": START, "fines_from": START, "alert_from": START, "weekly_hour_uae": 10,
                                                             "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": "system",
                                                             "updated_by_name": "Nishka One (owner request 26/11/2026)"},
                                                    "$setOnInsert": {"key": "main"}}, upsert=True)
    out.append(f"mistakes count from {START}; weekly store report Tuesday 10:00")
    return out
