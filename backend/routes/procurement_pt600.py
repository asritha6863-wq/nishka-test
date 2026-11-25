"""pt.600 — owner 25/11/2026: Ishan (140, Finance trainee) gets the same Procurement rights as Bimal (081) and sees every request.
One-time on boot (boot_fixes flag): 140 is added to every Procurement Settings list that holds 081 (Procurement team, payment maker,
quote scanners, supplier editors, digests…, plus category request viewers) and gets his own page list = every page except
Back-dated POs, JewelStep API Guide and Settings. Applied only when 140 is ISHAN and 081 is BIMAL; later changes in Settings stay."""
import logging
from datetime import datetime, timezone

from database import db

logger = logging.getLogger(__name__)
SYSTEM = {"employee_id": "system", "name": "Nishka One (owner request 25/11/2026)"}
FROM, TO = "081", "140"
HIDDEN_PAGES = ("/back-dated", "/erp-guide", "/settings")


async def ishan_like_bimal() -> list:
    from routes.procurement import SETTINGS_KEY, _audit, get_settings
    from routes.procurement_pages import COLL, ROUTES
    from routes.procurement_pt591 import _claim
    ishan = await db.users.find_one({"employee_id": TO}, {"_id": 0, "name": 1})
    bimal = await db.users.find_one({"employee_id": FROM}, {"_id": 0, "name": 1})
    if not (ishan and "ISHAN" in (ishan.get("name") or "").upper() and bimal and "BIMAL" in (bimal.get("name") or "").upper()):
        return ["skipped — 140 is not Ishan or 081 is not Bimal"]
    if not await _claim("pt600_ishan_like_bimal"):
        return []
    s = await get_settings()
    upd, added = {}, []
    for k, v in s.items():
        if isinstance(v, list) and all(isinstance(x, str) for x in v) and FROM in v and TO not in v:
            upd[k] = v + [TO]
            added.append(k)
    viewers = dict(s.get("request_viewers") or {})
    cats = [c for c, ids in viewers.items() if FROM in [str(x) for x in ids or []] and TO not in [str(x) for x in ids or []]]
    for c in cats:
        viewers[c] = list(viewers[c]) + [TO]
    if cats:
        upd["request_viewers"] = viewers
    now = datetime.now(timezone.utc)
    if upd:
        await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {**upd, "updated_at": now, "updated_by": SYSTEM}}, upsert=True)
    pages = [r for r in ROUTES if r not in HIDDEN_PAGES]
    await db[COLL].update_one({"employee_id": TO}, {"$set": {"employee_id": TO, "pages": pages, "by": SYSTEM, "at": now.isoformat()}}, upsert=True)
    note = f"Ishan (140) given Bimal's (081) Procurement rights: {', '.join(added) or 'no lists'}" + (f"; request viewer of {', '.join(cats)}" if cats else "") \
        + "; pages: everything except Back-dated POs, JewelStep API Guide, Settings"
    await _audit(SYSTEM, "settings_updated", "user", TO, ishan.get("name") or TO, note, "HO")
    return [note]
