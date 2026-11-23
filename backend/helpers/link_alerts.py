"""pt.560 — a one-tap approval link (e-mail / WhatsApp) that fails is reported once per link and reason to Javeed + the admins
(helpers/admin_alerts) with who opened it, which request and why. 'moved' (someone else already decided) is not a failure."""
import asyncio
import html as _html
import logging
import os
from datetime import datetime, timezone
from typing import Optional

from pymongo.errors import DuplicateKeyError

from database import db

logger = logging.getLogger(__name__)
COLL = "approval_link_failures"
REASONS = {"gone": "the link is not valid (unknown or deleted)", "expired": "the link had expired", "used": "the link was already used",
           "superseded": "a newer message replaced the link", "inactive": "the approver's account is not active", "error": "the decision could not be recorded"}
SKIP = {"ok", "moved"}
_BG: set = set()
_indexed = False


def _preview() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")


async def _ensure_index() -> None:
    global _indexed
    if not _indexed:
        await db[COLL].create_index("key", unique=True)
        _indexed = True


async def _report(key: str, area: str, title: str, state: str, detail: str, employee_id: str, channel: str, link: str) -> Optional[dict]:
    await _ensure_index()
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "is_test_account": 1}) if employee_id else None
    qa = bool((u or {}).get("is_test_account")) or (not u and _preview())
    reason = REASONS.get(state, state) + (f" — {detail}" if detail else "")
    rec = {"key": key, "area": area, "title": title, "state": state, "reason": reason, "employee_id": employee_id or "", "name": (u or {}).get("name") or "",
           "channel": channel or "", "qa": qa, "at": datetime.now(timezone.utc).isoformat()}
    try:
        await db[COLL].insert_one(dict(rec))
    except DuplicateKeyError:
        return None   # already reported this link + reason
    from helpers import admin_alerts
    from routes.procurement_alerts import _html as mail_html
    from helpers.date_fmt import fmt_ddmmyyyy_hhmm
    who = f"{rec['name']} ({employee_id})" if rec["name"] else employee_id or "someone (link not recognised)"
    via = f" from the {channel} link" if channel else ""
    head = f"⚠ Approval link failed · {title}"
    msg = f"{who} opened the one-tap {area} link{via} for {title} — {reason}. Check they can decide in the app (access, current link)."
    html = mail_html("Approval link failed", _html.escape(msg), [("Who", _html.escape(who)), ("Request", _html.escape(title)), ("Area", _html.escape(area)), ("Reason", _html.escape(reason)),
                                                                ("When", fmt_ddmmyyyy_hhmm(datetime.now(timezone.utc)) + " UAE")], "Open the request", link or "", "#B91C1C")
    rec["sent"] = await admin_alerts.send(kind="approval_link_failed", title=head, message=msg, wa_text=f"{head}\n{msg}", subject=f"[Nishka One] Approval link failed — {title}",
                                          html=html, qa=qa)
    await db[COLL].update_one({"key": key}, {"$set": {"sent": rec["sent"]}})
    return rec


def report(*, token_hash: str, area: str, title: str, state: str, detail: str = "", employee_id: str = "", channel: str = "", link: str = "") -> None:
    """Fire-and-forget from the link pages (the page answers at once)."""
    if state in SKIP:
        return
    key = f"{token_hash or 'none'}:{state}:{(detail or '')[:60]}"

    async def run():
        try:
            await _report(key, area, title or "a request", state, detail, employee_id, channel, link)
        except Exception as e:  # noqa: BLE001
            logger.warning("[link-alerts] %s failed: %s", key, e)
    t = asyncio.get_event_loop().create_task(run())
    _BG.add(t)
    t.add_done_callback(_BG.discard)
