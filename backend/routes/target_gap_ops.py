"""pt.488 — Staff GP targets: WhatsApp the Store Directors on the 3rd when targets are still empty · Opening pack
(a store's Target-sheet GP shared across its sales staff by role, pre-filled for the director to adjust).
pt.622 — from the 4th, every day at the same hour: a note to HR (bell + WhatsApp + e-mail) listing the sales staff who still
have no GP target; it stops by itself once nobody is missing.
pt.623 — each Store Director gets the same note for their own store(s); HR's note also lists the reasons given; the note links
to Target Reminder, where a tap on a name sets the target (`GET /missing-alert/list` is that screen's list)."""
import asyncio
import calendar
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sales-dashboard/targets", tags=["targets-ops"])

SETTINGS = "missing_target_alert_settings"
LOG = "missing_target_alert_log"
ADMIN_ROLES = {"hr", "superadmin"}
ADMIN_IDS = {"007"}
_USER_FIELDS = {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "designation": 1, "is_active": 1, "is_test_account": 1,
                "mobile": 1, "phone": 1, "whatsapp": 1, "mobile_number": 1, "whatsapp_number": 1, "official_mobile": 1, "personal_mobile": 1}


def _uae_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=4)


def _label(y: int, m: int) -> str:
    return f"{calendar.month_name[m]} {y}"


async def _user(eid: str) -> Optional[dict]:
    return await db.users.find_one({"employee_id": str(eid)}, _USER_FIELDS)


async def _admin(employee_id: str) -> dict:
    u = await _user(employee_id) or {}
    if not ((u.get("role") or "").lower() in ADMIN_ROLES or str(employee_id) in ADMIN_IDS):
        raise HTTPException(status_code=403, detail="HR / owner only")
    return u


async def get_alert_settings() -> dict:
    d = await db[SETTINGS].find_one({"_id": "settings"}) or {}
    return {"enabled": d.get("enabled", True), "day": int(d.get("day") or 3),
            "hour_uae": int(d["hour_uae"]) if d.get("hour_uae") is not None else 10, "last_sent": d.get("last_sent"),
            "hr_daily": d.get("hr_daily", True), "hr_from_day": int(d.get("hr_from_day") or 4), "hr_last": d.get("hr_last")}


async def _roster(year: int, month: int, branch: Optional[str] = None):
    """(sp_map, gp targets, best target docs, active users by UPPER name) — the Set-Targets roster for the month."""
    from routes.sales_dashboard.core import EMP_TARGETS_COL, aggregate_salespeople_performance
    from helpers.salesperson_match import build_target_maps
    sp_map, _blocked = await aggregate_salespeople_performance(year, month, branch=branch)
    rows = await db[EMP_TARGETS_COL].find({"year": year, "month": month}, {"_id": 0}).to_list(None)
    _sales_t, gp_t, best = await build_target_maps(db, rows)
    users: Dict[str, dict] = {}
    async for u in db.users.find({"is_active": {"$ne": False}}, _USER_FIELDS):
        nm = " ".join((u.get("name") or "").upper().split())
        if nm:
            users[nm] = u
    return sp_map, gp_t, best, users


async def target_gaps(year: int, month: int) -> tuple:
    """(missing, reasoned) — {STORE: [people]} of the real, active roster staff with NO GP target: `missing` = nobody gave a
    reason · `reasoned` = a reason was given in Target Reminder (annual leave, new joiner …) — they are not 'missing'."""
    from routes.sales_dashboard.targets import REMINDER_REASON_LABELS
    sp_map, gp_t, _best, users = await _roster(year, month)
    by_id, by_name = {}, {}
    async for r in db.staff_target_reasons.find({"year": year, "month": month}, {"_id": 0}):
        if (r.get("reason") or "needs_target") == "needs_target":
            continue
        if r.get("employee_id"):
            by_id[str(r["employee_id"])] = r
        if r.get("sales_person_name"):
            by_name[" ".join(r["sales_person_name"].upper().split())] = r
    missing: Dict[str, List[dict]] = {}
    reasoned: Dict[str, List[dict]] = {}
    for key, s in sp_map.items():
        nk = " ".join(key.split())
        u = users.get(nk)
        if not u or u.get("is_test_account") or float(gp_t.get(key, 0) or 0) > 0:
            continue
        br = normalize_branch(s.get("branch") or "")
        if not br or br == "HO":
            continue
        p = {"employee_id": u.get("employee_id"), "name": u.get("name"), "designation": u.get("designation") or "",
             "sales_person": s.get("sales_person") or key, "branch": s.get("branch") or br}
        r = by_id.get(str(u.get("employee_id"))) or by_name.get(nk)
        if r:
            reasoned.setdefault(br, []).append({**p, "reason": r["reason"], "reason_label": REMINDER_REASON_LABELS.get(r["reason"], r["reason"]),
                                                "note": r.get("note") or "", "by": r.get("tagged_by_name") or ""})
        else:
            missing.setdefault(br, []).append(p)
    for d in (missing, reasoned):
        for v in d.values():
            v.sort(key=lambda x: x["name"] or "")
    return dict(sorted(missing.items())), dict(sorted(reasoned.items()))


async def missing_targets(year: int, month: int) -> Dict[str, List[dict]]:
    """{STORE: [staff with NO GP target and no reason given]}."""
    return (await target_gaps(year, month))[0]


def _store_line(branch: str, people: List[dict], cap: int = 8) -> str:
    names = [(p["name"] or "").strip(" .").title() for p in people]
    more = f" +{len(names) - cap} more" if len(names) > cap else ""
    return f"{branch} {len(names)} ({', '.join(names[:cap])}{more})"


def alert_text(first: str, year: int, month: int, stores: Dict[str, List[dict]]) -> tuple:
    n = sum(len(v) for v in stores.values())
    title = f"{_label(year, month)} staff GP targets missing"
    body = (f"Hi {first}. {_label(year, month)} staff GP targets are still empty for {n} staff: "
            + " · ".join(_store_line(b, p) for b, p in stores.items())
            + ". Please set them today in Nishka One → Set Targets. Tag anyone on leave or newly joined in Target Reminder so they drop off this list.")
    return title, body


def _fold(store: str) -> str:
    return (normalize_branch(store) or (store or "").upper()).replace(" ", "")


async def _directors_by_store() -> Dict[str, List[str]]:
    """{store, spelling folded: [Store Director ids]} — the Duty Roster names its stores 'AL QUOZ' / 'MEENABAZAR', the sales
    roster 'QUOZ' / 'MEENA BAZAR': one store each."""
    from routes.sales_dashboard.targets import directors_by_branch
    out: Dict[str, set] = {}
    for k, v in (await directors_by_branch()).items():
        out.setdefault(_fold(k), set()).update(v)
    return {k: sorted(v) for k, v in out.items()}


async def _director_stores(missing: Dict[str, List[dict]], actor_is_test: bool) -> Dict[str, Dict[str, List[dict]]]:
    by_store = await _directors_by_store()
    per: Dict[str, Dict[str, List[dict]]] = {}
    for branch, people in missing.items():
        for d in by_store.get(_fold(branch), []):
            if actor_is_test and not ((await _user(d)) or {}).get("is_test_account"):
                continue   # QA actors only ever reach QA directors
            per.setdefault(d, {})[branch] = people
    return per


async def run_missing_target_alert(force: bool = False, dry_run: bool = False, requested_by: str = "", only_me: bool = False,
                                   year: Optional[int] = None, month: Optional[int] = None) -> dict:
    from helpers.notifications import create_notification
    from routes.otp_auth import _choose_otp_mobile
    from routes.whatsapp_service import send_whatsapp_text
    cfg = await get_alert_settings()
    now = _uae_now()
    y, m = year or now.year, month or now.month
    key = f"{y}-{m:02d}"
    if not force:
        if not cfg["enabled"]:
            return {"skipped": True, "reason": "disabled"}
        if now.day != cfg["day"] or now.hour < cfg["hour_uae"]:
            return {"skipped": True, "reason": "not alert time"}
        if (cfg.get("last_sent") or {}).get("month") == key:
            return {"skipped": True, "reason": "already sent this month"}
    actor = (await _user(requested_by)) if requested_by else {}
    missing = await missing_targets(y, m)
    per = await _director_stores(missing, bool((actor or {}).get("is_test_account")) and not dry_run)
    if only_me:
        per = {str(requested_by): missing} if missing else {}
    msgs = []
    for d, stores in per.items():
        u = await _user(d)
        if not u or u.get("is_active") is False:
            continue
        first = (u.get("name") or "").split()[0].title() if u.get("name") else "there"
        title, body = alert_text(first, y, m, stores)
        msgs.append({"employee_id": d, "name": u.get("name"), "stores": {b: len(p) for b, p in stores.items()}, "title": title, "text": body,
                     "has_mobile": bool(_choose_otp_mobile(u)[0]) and not u.get("is_test_account"), "_u": u})
    summary = {"month": key, "label": _label(y, m), "stores": {b: len(p) for b, p in missing.items()},
               "staff_missing": sum(len(p) for p in missing.values()),
               "no_director": [b for b in missing if not any(b in mm["stores"] for mm in msgs)] if not only_me else []}
    if dry_run:
        return {"dry_run": True, **summary, "missing": missing, "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs]}
    sent, belled = [], []
    for mm in msgs:
        u = mm.pop("_u")
        try:
            await create_notification(mm["title"], mm["text"].split(". ", 1)[1] if ". " in mm["text"] else mm["text"], "targets_missing",
                                      recipient_employee_id=mm["employee_id"], reference_type="targets", reference_id=key)
            belled.append(mm["employee_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[missing-targets] bell to %s failed: %s", mm["employee_id"], e)
        mob, _ch = _choose_otp_mobile(u)
        if mob and not u.get("is_test_account"):
            try:
                await send_whatsapp_text(mob, mm["text"], context={"module": "targets", "kind": "missing_gp_targets", "employee_id": mm["employee_id"]})
                sent.append(mm["employee_id"])
            except Exception as e:  # noqa: BLE001
                logger.warning("[missing-targets] WhatsApp to %s failed: %s", mm["employee_id"], e)
    at = datetime.now(timezone.utc).isoformat()
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "at": at, "by": requested_by or "scheduler", "forced": force, "only_me": only_me, **summary,
                              "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs], "whatsapp_sent": sent, "belled": belled})
    if not only_me and not (actor or {}).get("is_test_account"):
        await db[SETTINGS].update_one({"_id": "settings"}, {"$set": {"last_sent": {"month": key, "at": at, "by": requested_by or "scheduler",
                                                                                   "directors": len(msgs), "whatsapp": len(sent)}}}, upsert=True)
    return {**summary, "directors": len(msgs), "whatsapp_sent": sent, "belled": belled,
            "messages": [{k: v for k, v in mm.items() if k != "_u"} for mm in msgs]}


# ───────────────────────── pt.622 — daily note to HR ─────────────────────────
async def hr_people(qa: bool) -> list:
    """Everyone with the HR role (for a QA actor: the QA admin only)."""
    from helpers.admin_alerts import qa_admin_id
    from routes.procurement_alerts import _contacts
    return await _contacts({"employee_id": qa_admin_id()} if qa else {"role": "hr", "is_test_account": {"$ne": True}})


def _reason_line(branch: str, people: List[dict]) -> str:
    return f"{branch}: " + ", ".join(f"{(p['name'] or '').strip(' .').title()} — {p['reason_label']}" + (f" ({p['note']})" if p.get("note") else "") for p in people)


def note_texts(year: int, month: int, stores: Dict[str, List[dict]], reasoned: Optional[Dict[str, List[dict]]] = None,
               first: str = "", no_director: Optional[List[str]] = None) -> dict:
    """The daily note. `first` = a Store Director's first name → the copy for their own store(s); empty → HR's note (every store)."""
    import html as _h
    from routes.procurement_alerts import app_url
    reasoned = {b: p for b, p in (reasoned or {}).items() if p}
    n, nr = sum(len(v) for v in stores.values()), sum(len(v) for v in reasoned.values())
    title = f"{_label(year, month)}: {n} {'of your staff' if first else 'sales staff'} still have no GP target"
    todo = "Tap a name in Nishka One → Target Reminder to set the target, or give the reason there (annual leave, new joiner …) and the person leaves this list."
    link = f"{app_url()}/director/target-reminder"
    r_head = f"Reason given — no target expected ({nr})"
    extra = f"No Store Director is named for {', '.join(no_director)} — nobody at the store was told." if no_director else ""
    td = "padding:4px 10px;font-size:12px;color:#6B7280"
    head = "<tr><td colspan='3' style='padding:10px 10px 4px;font-size:12px;font-weight:700;color:#9F1239;letter-spacing:.06em'>{}</td></tr>"
    rows = "".join(
        head.format(f"{_h.escape(b)} · {len(p)}")
        + "".join(f"<tr><td style='padding:4px 10px;font-size:13px'><a href='{link}?set={_h.escape(str(x['employee_id'] or ''))}' style='color:#9F1239;font-weight:600'>{_h.escape(x['name'] or '')}</a></td>"
                  f"<td style='{td}'>{_h.escape(str(x['employee_id'] or ''))}</td><td style='{td}'>{_h.escape(x['designation'] or '')}</td></tr>" for x in p)
        for b, p in stores.items())
    r_rows = "".join(
        head.format(_h.escape(b))
        + "".join(f"<tr><td style='padding:4px 10px;font-size:13px;color:#111827'>{_h.escape(x['name'] or '')}</td>"
                  f"<td style='{td}'>{_h.escape(x['reason_label'])}{(' — ' + _h.escape(x['note'])) if x.get('note') else ''}</td><td style='{td}'>{_h.escape(x.get('by') or '')}</td></tr>" for x in p)
        for b, p in reasoned.items())
    html = f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:600px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#9F1239;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka One · Staff GP targets</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">{_h.escape(title)}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151">{(_h.escape('Hi ' + first + '. ') if first else '')}{_h.escape(todo)}</p>
      <table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">{rows}</table>
      {f'<h3 style="margin:18px 0 6px;font-size:14px">{_h.escape(r_head)}</h3><table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">{r_rows}</table>' if nr else ''}
      {f'<p style="margin:14px 0 0;font-size:13px;color:#B45309">{_h.escape(extra)}</p>' if extra else ''}
      <p style="margin:18px 0 0"><a href="{link}" style="display:inline-block;background:#9F1239;color:#fff;text-decoration:none;font-weight:700;padding:11px 18px;border-radius:999px;font-size:14px">Open the list</a></p>
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">Sent every day from the 4th while somebody has no GP target. HR can switch it off in Nishka One → Set Targets → Reminder. Automated — please do not reply.</p>
    </div></div></body></html>"""
    wa = ((f"Hi {first}. " if first else "") + f"{title}\n" + "\n".join("• " + _store_line(b, p, cap=30) for b, p in stores.items())
          + (f"\n{r_head}:\n" + "\n".join("• " + _reason_line(b, p) for b, p in reasoned.items()) if nr else "")
          + (f"\n{extra}" if extra else "") + f"\n{todo}\n{link}")
    return {"title": title, "message": " · ".join(_store_line(b, p) for b, p in stores.items()) + (f" · Reason given: {nr}" if nr else "") + ". " + todo,
            "wa": wa, "subject": f"[Nishka One] {title}", "html": html}


async def run_hr_daily_note(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Once a day from `hr_from_day` at `hour_uae` (UAE), while somebody has no GP target this month: HR gets every store (with the
    reasons given), each Store Director their own store(s) — bell + WhatsApp + e-mail. A QA actor only ever reaches QA accounts'
    bells. `force` = now, whatever the day / hour (the page's test buttons)."""
    from helpers import store_head_hold
    from helpers.head_left import _state
    from helpers.notifications import create_notification
    from routes.email_service import send_email
    from routes.procurement_alerts import _contacts
    from routes.whatsapp_service import send_whatsapp_text
    cfg, now = await get_alert_settings(), _uae_now()
    today = now.date().isoformat()
    if not force:
        if not cfg["hr_daily"]:
            return {"skipped": True, "reason": "disabled"}
        if now.day < cfg["hr_from_day"] or now.hour < cfg["hour_uae"]:
            return {"skipped": True, "reason": "not note time"}
        if (cfg.get("hr_last") or {}).get("date") == today:
            return {"skipped": True, "reason": "already done today"}
    actor = (await _user(requested_by)) if requested_by else {}
    qa = bool((actor or {}).get("is_test_account"))
    y, m = now.year, now.month
    missing, reasoned = await target_gaps(y, m)
    n = sum(len(p) for p in missing.values())
    per = await _director_stores(missing, qa and not dry_run) if n else {}
    people = await hr_people(qa and not dry_run) if n else []
    hr_ids = {p["employee_id"] for p in people}
    heads = await _contacts({"employee_id": {"$in": list(per)}, "is_test_account": True if qa and not dry_run else {"$ne": True}}) if per else []
    no_dir = [b for b in missing if not any(b in per[c["employee_id"]] for c in heads)] if n else []
    heads = [c for c in heads if c["employee_id"] not in hr_ids]   # HR already has every store
    summary = {"kind": "hr_daily", "date": today, "month": f"{y}-{m:02d}", "label": _label(y, m), "stores": {b: len(p) for b, p in missing.items()}, "staff_missing": n,
               "staff_reasoned": sum(len(p) for p in reasoned.values()), "no_director": no_dir}
    t = note_texts(y, m, missing, reasoned, no_director=no_dir) if n else {}
    for c in heads:
        mine = per[c["employee_id"]]
        c["stores"] = {b: len(p) for b, p in mine.items()}
        c["t"] = note_texts(y, m, mine, {b: reasoned[b] for b in mine if b in reasoned}, first=(c["name"] or "").split()[0].title() if c["name"] else "there")
    if dry_run:
        return {"dry_run": True, **summary, "missing": missing, "reasoned": reasoned, "title": t.get("title", ""), "text": t.get("wa", ""),
                "to": [{"employee_id": p["employee_id"], "name": p["name"], "whatsapp": bool(p.get("mobile")), "email": bool(p.get("email"))} for p in people],
                "directors": [{"employee_id": c["employee_id"], "name": c["name"], "stores": c["stores"], "whatsapp": bool(c.get("mobile")), "email": bool(c.get("email")),
                               "text": c["t"]["wa"]} for c in heads]}
    if not force:   # the day is taken in one step, so two server processes never both send it
        from pymongo.errors import DuplicateKeyError
        try:
            await db[SETTINGS].update_one({"_id": "settings", "hr_last.date": {"$ne": today}}, {"$set": {"hr_last": {"date": today, "staff_missing": n, "told": 0}}}, upsert=True)
        except DuplicateKeyError:
            return {"skipped": True, "reason": "already done today"}
    monday = now.weekday() == 0 and await store_head_hold.enabled()   # store heads get nothing on a Monday → bell only, the next note is Tuesday's

    async def tell(p: dict, tx: dict, kind: str, wa_kind: str, bell_only: bool) -> dict:
        row = {"employee_id": p["employee_id"], "name": p["name"], "inapp": "sent", "whatsapp": None, "email": None}
        try:
            await create_notification(title=tx["title"], message=tx["message"], notification_type=kind, recipient_employee_id=p["employee_id"],
                                      reference_type="targets", reference_id=f"{summary['month']}:{today}")
        except Exception as e:  # noqa: BLE001
            row["inapp"] = f"failed: {e}"
        if bell_only:
            return row
        if p.get("mobile"):
            try:
                row["whatsapp"] = _state(await send_whatsapp_text(p["mobile"], tx["wa"], context={"module": "targets", "kind": wa_kind, "employee_id": p["employee_id"]}))
            except Exception as e:  # noqa: BLE001
                row["whatsapp"] = f"failed: {e}"
        if p.get("email"):
            try:
                row["email"] = _state(await send_email([p["email"]], tx["subject"], tx["html"]))
            except Exception as e:  # noqa: BLE001
                row["email"] = f"failed: {e}"
        return row
    rows = [await tell(p, t, "targets_missing_hr", "missing_gp_targets_hr", qa) for p in people]
    drows = [{**await tell(c, c["t"], "targets_missing_dir", "missing_gp_targets_dir", qa or monday), "stores": c["stores"]} for c in heads]
    at = datetime.now(timezone.utc).isoformat()
    if n:
        await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "at": at, "by": requested_by or "scheduler", "forced": force, "qa": qa, **summary,
                                  "title": t["title"], "text": t["wa"], "rows": rows, "director_rows": drows})
    if not qa:   # also when nobody is missing: the day is done, the roster is not worked out again until tomorrow
        await db[SETTINGS].update_one({"_id": "settings"}, {"$set": {"hr_last": {"date": today, "at": at, "staff_missing": n, "told": len(rows), "directors": len(drows)}}}, upsert=True)
    return {**summary, "told": rows, "directors_told": drows}


_task = None


async def _loop():
    logger.info("[missing-targets] scheduler started (3rd: Store Directors · from the 4th: daily note to HR + Store Directors)")
    await asyncio.sleep(240)
    while True:
        try:
            res = await run_missing_target_alert()
            if not res.get("skipped"):
                logger.info("[missing-targets] sent: %s directors, %s WhatsApp", res.get("directors"), len(res.get("whatsapp_sent") or []))
        except Exception as e:  # noqa: BLE001
            logger.error("[missing-targets] loop error: %s", e)
        try:
            res = await run_hr_daily_note()
            if not res.get("skipped"):
                logger.info("[missing-targets] daily note: %s staff missing, HR %s, directors %s", res.get("staff_missing"),
                            [r["employee_id"] for r in res.get("told") or []], [r["employee_id"] for r in res.get("directors_told") or []])
        except Exception as e:  # noqa: BLE001
            logger.error("[missing-targets] HR daily note error: %s", e)
        await asyncio.sleep(600)


def start_missing_target_scheduler():
    global _task
    _task = asyncio.ensure_future(_loop())


class AlertSettingsBody(BaseModel):
    enabled: Optional[bool] = None
    day: Optional[int] = None
    hour_uae: Optional[int] = None
    hr_daily: Optional[bool] = None      # pt.622 — the daily note to HR
    hr_from_day: Optional[int] = None


@router.get("/missing-alert/status")
async def missing_alert_status(employee_id: str = Query(...), year: Optional[int] = Query(None), month: Optional[int] = Query(None)):
    await _admin(employee_id)
    now = _uae_now()
    y, m = year or now.year, month or now.month
    missing = await missing_targets(y, m)
    last = await db[LOG].find_one({"only_me": {"$ne": True}, "kind": {"$ne": "hr_daily"}}, {"_id": 0, "messages": 0}, sort=[("at", -1)])
    return {"config": await get_alert_settings(), "month": f"{y}-{m:02d}", "label": _label(y, m),
            "stores": {b: len(p) for b, p in missing.items()}, "staff_missing": sum(len(p) for p in missing.values()), "last_log": last}


@router.post("/missing-alert/run")
async def missing_alert_run(employee_id: str = Query(...), dry_run: bool = Query(True), only_me: bool = Query(False),
                            year: Optional[int] = Query(None), month: Optional[int] = Query(None)):
    """dry_run → every director's message without sending · only_me → the company-wide message to the caller now (test)."""
    await _admin(employee_id)
    return await run_missing_target_alert(force=True, dry_run=dry_run, requested_by=employee_id, only_me=only_me, year=year, month=month)


@router.get("/missing-alert/list")
async def missing_alert_list(employee_id: str = Query(...), year: Optional[int] = Query(None), month: Optional[int] = Query(None)):
    """pt.623 — the people of the daily note, for the screen it links to: HR / owner → every store · a Store Director → own store(s)."""
    from routes.sales_dashboard.targets import REMINDER_REASON_LABELS
    u = await _user(employee_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    now = _uae_now()
    y, m = year or now.year, month or now.month
    admin = (u.get("role") or "").lower() in ADMIN_ROLES or str(employee_id) in ADMIN_IDS
    missing, reasoned = await target_gaps(y, m)
    branches = sorted(set(missing) | set(reasoned))
    if not admin:
        mine = await _directors_by_store()
        branches = [b for b in branches if str(employee_id) in mine.get(_fold(b), [])]
    stores = [{"branch": b, "missing": missing.get(b, []), "reasoned": reasoned.get(b, [])} for b in branches]
    return {"scope": "all" if admin else "stores" if stores else "none", "year": y, "month": m, "label": _label(y, m), "stores": stores,
            "staff_missing": sum(len(x["missing"]) for x in stores), "staff_reasoned": sum(len(x["reasoned"]) for x in stores),
            "reasons": [{"key": k, "label": v} for k, v in REMINDER_REASON_LABELS.items()]}


@router.post("/missing-alert/hr-run")
async def missing_alert_hr_run(employee_id: str = Query(...), dry_run: bool = Query(True)):
    """pt.622 — dry_run → today's note to HR without sending (who would get it + the text) · else send it now."""
    await _admin(employee_id)
    return await run_hr_daily_note(force=True, dry_run=dry_run, requested_by=employee_id)


@router.put("/missing-alert/settings")
async def missing_alert_settings(body: AlertSettingsBody, employee_id: str = Query(...)):
    await _admin(employee_id)
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "day" in upd and not 1 <= upd["day"] <= 28:
        raise HTTPException(status_code=400, detail="day must be 1–28")
    if "hour_uae" in upd and not 0 <= upd["hour_uae"] <= 23:
        raise HTTPException(status_code=400, detail="hour_uae must be 0–23")
    if "hr_from_day" in upd and not 1 <= upd["hr_from_day"] <= 28:
        raise HTTPException(status_code=400, detail="hr_from_day must be 1–28")
    if upd:
        upd["updated_by"] = employee_id
        upd["updated_at"] = datetime.now(timezone.utc).isoformat()
        await db[SETTINGS].update_one({"_id": "settings"}, {"$set": upd}, upsert=True)
    return await get_alert_settings()


# ───────────────────────── Opening pack ─────────────────────────
ROLE_TIERS = [("Senior / Manager", 1.5), ("Executive", 1.25), ("Junior Executive", 1.1), ("Trainee / other", 1.0)]


def role_tier(designation: str, role: str) -> tuple:
    d = (designation or "").upper()
    if (role or "").lower() == "manager" or "MANAGER" in d or "SENIOR" in d:
        return ROLE_TIERS[0]
    if "JUNIOR" in d:
        return ROLE_TIERS[2]
    if "EXECUTIVE" in d:
        return ROLE_TIERS[1]
    return ROLE_TIERS[3]


def split_by_weight(total: float, weights: List[float], step: int = 100) -> List[int]:
    """Shares rounded to `step` (largest-remainder), so equal weights get equal shares wherever possible and they add up to the total."""
    if not weights or total <= 0:
        return [0] * len(weights)
    wsum = sum(weights)
    units = int(round(total / step))
    raw = [units * w / wsum for w in weights]
    vals = [int(r) for r in raw]
    order = sorted(range(len(weights)), key=lambda i: (-(raw[i] - vals[i]), -weights[i], i))
    for i in order[:units - sum(vals)]:
        vals[i] += 1
    return [v * step for v in vals]


async def store_sheet_gp(year: int, month: int) -> Dict[str, float]:
    out: Dict[str, float] = {}
    async for t in db.branch_monthly_targets.find({"year": year, "month": month, "metric": "gp", "category": {"$ne": "__rollup__"}},
                                                  {"_id": 0, "branch": 1, "amount": 1}):
        k = normalize_branch(t.get("branch") or "")
        out[k] = out.get(k, 0.0) + float(t.get("amount") or 0)
    return out


@router.get("/opening-pack")
async def opening_pack(employee_id: str = Query(...), year: int = Query(...), month: int = Query(..., ge=1, le=12), branch: Optional[str] = Query(None)):
    """Stores in the caller's scope whose staff have NO GP target yet but whose Target sheet has a GP figure → that GP shared
    by role (Senior / Manager 1.5 · Executive 1.25 · Junior Executive 1.1 · Trainee 1.0). Nothing is saved here — the
    Set-Targets screen pre-fills the figures and the director adjusts them, adds scheme targets and presses Save."""
    allowed = await get_user_allowed_branches(db, employee_id)
    scope = None if allowed is None else {normalize_branch(b) for b in allowed}
    sheet = await store_sheet_gp(year, month)
    want = normalize_branch(branch) if branch else None
    sp_map, gp_t, best, users = await _roster(year, month)
    by_store: Dict[str, list] = {}
    for key, s in sp_map.items():
        br = normalize_branch(s.get("branch") or "")
        u = users.get(" ".join(key.split()))
        if not br or not u or (scope is not None and br not in scope) or (want and br != want):
            continue
        by_store.setdefault(br, []).append((key, s, u))
    packs = []
    for br, people in sorted(by_store.items()):
        store_gp = round(sheet.get(br, 0.0), 2)
        current_total = sum(float(gp_t.get(k, 0) or 0) for k, _s, _u in people)
        if not want and (store_gp <= 0 or current_total > 0):
            continue
        people.sort(key=lambda p: (-role_tier(p[2].get("designation"), p[2].get("role"))[1], p[2].get("name") or ""))
        tiers = [role_tier(u.get("designation"), u.get("role")) for _k, _s, u in people]
        shares = split_by_weight(store_gp, [t[1] for t in tiers])
        staff = [{"sales_person": s.get("sales_person") or k, "employee_id": u.get("employee_id"), "name": u.get("name"),
                  "designation": u.get("designation") or "", "tier": t[0], "weight": t[1], "proposed_gp": sh,
                  "current_gp": round(float(gp_t.get(k, 0) or 0), 2), "current_scheme": round(float((best.get(k) or {}).get("scheme_target_amount") or 0), 2)}
                 for (k, s, u), t, sh in zip(people, tiers, shares)]
        packs.append({"branch": br, "year": year, "month": month, "label": _label(year, month), "store_gp": store_gp,
                      "store_gp_source": "Target sheet", "staff_gp_total": round(current_total, 2), "staff": staff,
                      "ready": store_gp > 0 and current_total <= 0})
    return {"packs": packs, "tiers": [{"tier": t, "weight": w} for t, w in ROLE_TIERS]}
