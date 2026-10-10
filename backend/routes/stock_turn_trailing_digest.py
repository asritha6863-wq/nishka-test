"""pt.348 — Monday trailing digest for Stock Turn.

Every store Director (role director / zonal_director) gets the lines of THEIR stores whose turn trails its
target by more than `pct` % (category, product-type and karat level, worst first, top_n per store);
`extra_ids` (Turn Goals) get the chain-wide version. Monday HH:MM UAE, once per ISO week.
"""
import logging
import uuid
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from database import db
from routes.procurement_alerts import UAE, _now, _iso, _ddmmyyyy, _base_url, _contacts, _dispatch

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sales-dashboard/stock-turn/trailing-digest", tags=["Stock Turn"])
LOG = "stock_turn_trailing_digest_log"
_DIRECTOR_ROLES = ["director", "zonal_director"]


def _lines_for_branch(b: dict, pct: float) -> list:
    out = []
    for c in b.get("categories") or []:
        base = {"branch": b["branch"], "code": c["code"], "category": c["category"], "basis": c.get("basis")}
        if c.get("has_stock") and c.get("gap_pct") is not None and c["gap_pct"] <= -pct:
            out.append({**base, "level": "category", "label": c["category"], "turn": c.get("turn"), "target": c.get("target"), "gap_pct": c["gap_pct"]})
        for t in c.get("types") or []:
            if t.get("has_stock") and t.get("gap_pct") is not None and t["gap_pct"] <= -pct:
                out.append({**base, "level": "type", "type": t["type"], "label": f"{c['category']} › {t['label']}", "turn": t.get("turn"), "target": t.get("target"), "gap_pct": t["gap_pct"]})
            for k in t.get("karats") or []:
                if k.get("has_stock") and k.get("gap_pct") is not None and k["gap_pct"] <= -pct:
                    out.append({**base, "level": "karat", "type": t["type"], "karat": k["karat"], "label": f"{c['category']} › {t['label']} · {k['karat']}", "turn": k.get("turn"), "target": k.get("target"), "gap_pct": k["gap_pct"]})
    out.sort(key=lambda r: r["gap_pct"])
    return out


async def trailing_rows(cfg: dict) -> dict:
    """Chain-wide Value Turn for the last `days` days → trailing lines per store (worst first, top_n each)."""
    from routes.sales_dashboard.stock_turn import stock_turn_value_report
    to_d = (_now() + UAE).date()
    from_d = to_d - timedelta(days=int(cfg.get("days") or 30) - 1)
    rep = await stock_turn_value_report(employee_id="superadmin", from_date=from_d.isoformat(), to_date=to_d.isoformat(), branch=None, refresh=False)
    pct, top_n = float(cfg.get("pct") or 25), int(cfg.get("top_n") or 10)
    stores = {}
    for b in rep.get("branches") or []:
        lines = _lines_for_branch(b, pct)
        if lines:
            stores[b["branch"]] = {"total": len(lines), "lines": lines[:top_n]}
    return {"from": from_d.isoformat(), "to": to_d.isoformat(), "pct": pct, "top_n": top_n, "stores": stores,
            "total_lines": sum(v["total"] for v in stores.values())}


def _fmt_turn(v) -> str:
    return "—" if v is None else f"{v:.2f}×"


def _messages(data: dict, first_name: str, branches: Optional[set]) -> tuple:
    """→ (whatsapp text, subject, html, preview lines). branches=None → chain-wide."""
    head = f"📉 Monday trailing digest · {_ddmmyyyy(data['from'])}–{_ddmmyyyy(data['to'])}"
    link = f"{_base_url()}/api/portal?page=stock-turn"
    stores = {k: v for k, v in data["stores"].items() if branches is None or k in branches}
    scope = "your stores" if branches is not None else "all stores"
    if not stores:
        lead = f"Good morning {first_name} — no line in {scope} is trailing its turn target by more than {data['pct']:g}% over the last {int((_d(data['to']) - _d(data['from'])).days) + 1} days. Keep it up."
        return f"{head} | {lead}", f"[Nishka One] {head}", _html(head, lead, [], link, "#15803D"), []
    lines, rows = [], []
    for br in sorted(stores):
        s = stores[br]
        parts = [f"{r['label']}: {_fmt_turn(r['turn'])} vs {_fmt_turn(r['target'])} ({r['gap_pct']:g}%)" for r in s["lines"]]
        more = f" … +{s['total'] - len(s['lines'])} more" if s["total"] > len(s["lines"]) else ""
        lines.append(f"*{br}* ({s['total']} line{'s' if s['total'] != 1 else ''}): " + "; ".join(parts) + more)
        rows.append((br, "<br>".join(f"<span style='color:#B91C1C;font-weight:700'>{r['gap_pct']:g}%</span> {r['label']} — {_fmt_turn(r['turn'])} vs target {_fmt_turn(r['target'])}" for r in s["lines"]) + (f"<br><i>+{s['total'] - len(s['lines'])} more</i>" if more else "")))
    n = sum(s["total"] for s in stores.values())
    lead = (f"Good morning {first_name} — {n} line{'s' if n != 1 else ''} in {scope} {'are' if n != 1 else 'is'} turning more than {data['pct']:g}% below target "
            f"(last {int((_d(data['to']) - _d(data['from'])).days) + 1} days; worst {data['top_n']} per store). Open Stock Turn → Value Turn for the full drill-down.")
    wa = f"{head} | {lead} | " + " | ".join(lines) + f" | Stock Turn: {link}"
    return wa, f"[Nishka One] {head}", _html(head, lead, rows, link, "#B91C1C"), lines


def _d(s: str):
    from datetime import date
    return date.fromisoformat(s)


def _html(title: str, lead: str, rows: list, cta_url: str, tone: str) -> str:
    trs = "".join(f"<tr><td style='padding:8px 10px;color:#6B7280;font-size:13px;white-space:nowrap;vertical-align:top'>{k}</td><td style='padding:8px 10px;font-size:13px;color:#111827'>{v}</td></tr>" for k, v in rows)
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:620px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:{tone};color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka One · Stock Turn</div>
    <div style="padding:20px"><h2 style="margin:0 0 6px;font-size:18px">{title}</h2><p style="margin:0 0 14px;font-size:14px;line-height:1.5;color:#374151">{lead}</p>
      {('<table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">' + trs + '</table>') if trs else ''}
      <p style="margin:18px 0 0"><a href="{cta_url}" style="background:{tone};color:#fff;text-decoration:none;padding:10px 16px;border-radius:8px;font-weight:700;font-size:13px">Open Stock Turn</a></p>
    </div></div></body></html>"""


async def _recipients(cfg: dict) -> list:
    """[{employee_id, name, mobile, email, branches:set|None}] — Directors scoped to their stores, extra_ids chain-wide."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    out, seen = [], set()
    extra = [str(x) for x in (cfg.get("extra_ids") or []) if str(x)]
    for p in await _contacts({"employee_id": {"$in": extra}}) if extra else []:
        seen.add(p["employee_id"])
        out.append({**p, "branches": None})
    for p in await _contacts({"role": {"$in": _DIRECTOR_ROLES}}):
        if p["employee_id"] in seen:
            continue
        allowed = await get_user_allowed_branches(db, p["employee_id"])
        if allowed is not None and not allowed:
            continue   # director with no store scope yet — nothing to report
        out.append({**p, "branches": None if allowed is None else {normalize_branch(b) or b for b in allowed}})
    return out


async def run_trailing_digest(force: bool = False, dry_run: bool = False, requested_by: str = "", only_employee_id: str = "") -> dict:
    from routes.sales_dashboard.stock_turn import _get_turn_settings, _ST_SETTINGS_KEY
    from routes.procurement import get_settings
    cfg = (await _get_turn_settings()).get("trailing_digest") or {}
    now_uae = _now() + UAE
    week = f"{now_uae.isocalendar()[0]}-W{now_uae.isocalendar()[1]:02d}"
    if not force:
        if not cfg.get("enabled", True):
            return {"skipped": True, "reason": "disabled"}
        if now_uae.weekday() != 0 or (now_uae.hour, now_uae.minute) < (int(cfg.get("hour_uae") or 10), int(cfg.get("minute_uae") or 0)):
            return {"skipped": True, "reason": "not Monday digest time"}
        if (cfg.get("last_sent") or {}).get("week") == week:
            return {"skipped": True, "reason": "already sent this week"}
    people = await _recipients(cfg)
    if only_employee_id:
        people = [p for p in people if p["employee_id"] == only_employee_id] or [{**p, "branches": None} for p in await _contacts({"employee_id": only_employee_id})]
    data = await trailing_rows(cfg)
    if dry_run:
        previews = []
        for p in people:
            wa, _s, _h, lines = _messages(data, (p.get("name") or "").split()[0].title() or "there", p["branches"])
            previews.append({"employee_id": p["employee_id"], "name": p["name"], "has_mobile": bool(p.get("mobile")), "branches": sorted(p["branches"]) if p["branches"] is not None else "all", "lines": lines or [wa]})
        return {"dry_run": True, "week": week, **data, "would_notify": previews}
    settings = await get_settings()
    rows = []
    for p in people:
        wa, subject, html, _lines = _messages(data, (p.get("name") or "").split()[0].title() or "there", p["branches"])
        n = sum(v["total"] for k, v in data["stores"].items() if p["branches"] is None or k in p["branches"])
        rows += await _dispatch(kind="trailing_digest", pr={"pr_id": None, "number": week, "branch": ""}, people=[p], wa_text=wa, subject=subject, html=html, settings=settings,
                                notif_title=f"Monday trailing digest · {n} line{'s' if n != 1 else ''} below target", notif_type="stock_turn_trailing_digest", ref=("stock_turn", week))
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "week": week, "at": _iso(_now()), "by": requested_by or "scheduler", "forced": force, "stores": data["stores"], "recipients": rows})
    if not only_employee_id:
        await db.app_settings.update_one({"_id": _ST_SETTINGS_KEY}, {"$set": {"trailing_digest.last_sent": {"week": week, "at": _iso(_now()), "by": requested_by or "scheduler", "count": len(rows), "lines": data["total_lines"]}}}, upsert=True)
    return {"sent": len(rows), "week": week, **data, "recipients": rows}


_task = None


async def _loop():
    """Ticks every 5 minutes so the Monday digest leaves within minutes of HH:MM UAE (the hourly procurement loop is too coarse)."""
    import asyncio
    logger.info("[trailing-digest] Monday trailing digest scheduler started")
    await asyncio.sleep(150)
    while True:
        try:
            res = await run_trailing_digest()
            if res.get("sent"):
                logger.info("[trailing-digest] Monday trailing digest sent to %s", res["sent"])
        except Exception as e:  # noqa: BLE001
            logger.error("[trailing-digest] loop error: %s", e)
        await asyncio.sleep(300)


def start_trailing_digest_scheduler():
    import asyncio
    global _task
    _task = asyncio.ensure_future(_loop())


async def _admin(request: Request, employee_id: str) -> dict:
    from routes.sales_dashboard.stock_turn import _ST_SETTINGS_ADMIN_ROLES
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1})
    if not u or (u.get("role") or "").lower() not in _ST_SETTINGS_ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Only admins can run the trailing digest.")
    return u


@router.get("/status")
async def trailing_digest_status(request: Request, employee_id: str = Query(...)):
    await _admin(request, employee_id)
    from routes.sales_dashboard.stock_turn import _get_turn_settings
    cfg = (await _get_turn_settings()).get("trailing_digest") or {}
    people = await _recipients(cfg)
    last = await db[LOG].find_one({}, {"_id": 0, "week": 1, "at": 1, "by": 1, "forced": 1}, sort=[("at", -1)])
    return {"config": cfg, "recipients": [{"employee_id": p["employee_id"], "name": p["name"], "role": p.get("role"), "has_mobile": bool(p.get("mobile")),
                                           "branches": sorted(p["branches"]) if p["branches"] is not None else "all"} for p in people], "last_log": last}


@router.post("/run")
async def trailing_digest_run(request: Request, employee_id: str = Query(...), dry_run: bool = Query(True), only_me: bool = Query(False)):
    """dry_run=true → preview per recipient; only_me=true → send the chain-wide digest to the caller only (test)."""
    u = await _admin(request, employee_id)
    return await run_trailing_digest(force=True, dry_run=dry_run, requested_by=u["employee_id"], only_employee_id=u["employee_id"] if only_me else "")
