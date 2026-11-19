"""pt.550 — Monday stock report → management (the one-tap Management list) on WhatsApp, sent once on a Monday as soon as that day's
gold rates are saved on the sales upload (no rates → no report). Runs as the scheduled job 'monday-stock-report' (trial / live / off)."""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from database import db

JOB = "monday-stock-report"
UAE = timedelta(hours=4)


async def build_text(now: Optional[datetime] = None) -> Optional[str]:
    from helpers.ai_stock_value import stock_value_data
    from helpers.uae_date import uae_now
    now = now or uae_now()
    d = await stock_value_data({}, None, now)
    if d.get("error"):
        return None
    notes = [d[k] for k in ("stale_note", "trend_note", "weight_note", "assumed_note") if d.get(k)]
    return "\n".join([f"*📊 Monday stock report · {now.strftime('%d/%m/%Y')}*", *d["lines"], *notes,
                      'Ask me "22K stock value", "diamond stock in Barsha" or "stock value vs last month" for more.'])


async def run_monday_report() -> Dict[str, Any]:
    from routes.scheduled_jobs import _wa_to
    from routes.wa_links import one_tap_ids
    text = await build_text()
    if not text:
        return {"skipped": "no stock files"}
    ids = await one_tap_ids()
    sent, failed = [], []
    for eid in ids:
        r = await _wa_to(eid, text, "monday_stock_report")
        (sent if r.get("success") else failed).append(eid)
    return {"recipients": len(ids), "sent": len(sent), "failed": failed}


async def report_status(day: str) -> Optional[Dict[str, Any]]:
    from routes.scheduled_jobs import RUNS
    r = await db[RUNS].find_one({"key": f"{JOB}:{day}"}, {"_id": 0, "started_at": 1, "finished_at": 1, "mode": 1, "error": 1})
    return {"sent": True, "at": r.get("started_at"), "mode": r.get("mode"), "error": r.get("error")} if r else None


async def after_rates_saved(by: str) -> Dict[str, Any]:
    """Monday: the first rate save of the day starts the report (once). Off mode → nothing; trial → only the trial person."""
    from routes import scheduled_jobs as SJ
    cfg = await SJ.settings()
    if cfg["mode"] == "off":
        return {"status": "off"}
    day = (datetime.now(timezone.utc) + UAE).date().isoformat()
    key = f"{JOB}:{day}"
    if await db[SJ.RUNS].find_one({"key": key}, {"_id": 1}):
        return {"status": "already_sent"}
    SJ._spawn(SJ.run_job(SJ.BY_KEY[JOB], key, trial=cfg["mode"] == "trial", by=by))
    return {"status": "sending", "mode": cfg["mode"], "trial_to": cfg["trial_to"] if cfg["mode"] == "trial" else None}
