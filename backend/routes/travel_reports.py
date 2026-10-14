"""pt.354 — Travel spend reports (month · department · cost center · project, Excel), the trip calendar,
and the platform-cron endpoint for the passport / visa expiry nudges."""
import hmac
import io
import os
import logging
from calendar import monthrange
from datetime import datetime, timezone, date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, BackgroundTasks
from fastapi.responses import StreamingResponse, JSONResponse

from database import db
from routes.travel import REQ, STATUSES, _ctx, _active_lines, _r2, _d, ddmmyyyy

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel reports"])

METRICS = ("booked_aed", "billed_aed", "paid_aed", "spend_aed", "claims_aed")  # pt.355 — claims = approved + settled expense claims
CAL_HIDDEN = ("draft", "rejected", "cancelled", "sent_back")


def _month(iso: Optional[str]) -> str:
    return str(iso or "")[:7]


def _month_range(frm: Optional[str], to: Optional[str]) -> tuple:
    today = date.today()
    end = to if to and len(to) == 7 else today.strftime("%Y-%m")
    if frm and len(frm) == 7:
        start = frm
    else:
        y, m = int(end[:4]), int(end[5:7])
        m -= 11
        while m <= 0:
            m += 12
            y -= 1
        start = f"{y:04d}-{m:02d}"
    return start, end


def _trip_amounts(doc: dict, s: dict, claims_aed: float = 0.0) -> dict:
    bk, bill = doc.get("booking") or {}, doc.get("bill") or {}
    booked = _r2(bk.get("actual_total_aed")) if bk else 0.0
    bill_ok = bool(bill) and bill.get("status") in ("submitted", "paid")
    billed = _r2(bill.get("total_aed")) if bill_ok else 0.0
    paid = billed if bill_ok and bill.get("status") == "paid" else 0.0
    return {"booked_aed": booked, "billed_aed": billed, "paid_aed": paid, "spend_aed": billed if bill_ok else booked, "claims_aed": _r2(claims_aed),
            "currency": (bill.get("currency") if bill_ok else doc.get("currency")) or "AED",
            "amount_native": _r2(bill.get("total")) if bill_ok else _r2(bk.get("actual_total")) if bk else 0.0,
            "bill_status": bill.get("status") if bill else None, "bill_no": bill.get("bill_no") if bill else None}


def _shares(doc: dict, amounts: dict) -> list:
    """[(traveler, share 0..1)] — bill split when the bill drives the figure, else equal shares."""
    lines = _active_lines(doc)
    bill = doc.get("bill") or {}
    if amounts["billed_aed"] > 0 and bill.get("split") and _r2(bill.get("total")) > 0:
        tot = _r2(bill["total"])
        by = {x["employee_id"]: _r2(x.get("amount")) / tot for x in bill["split"]}
        return [(t, by.get(t["employee_id"], 0.0)) for t in lines]
    n = max(1, len(lines))
    return [(t, 1.0 / n) for t in lines]


def _add(groups: dict, key: str, amounts: dict, share: float, trip_id: str, travelers: int = 0):
    g = groups.setdefault(key, {"key": key, **{m: 0.0 for m in METRICS}, "trip_ids": set(), "travelers": 0})
    for m in METRICS:
        g[m] = _r2(g[m] + amounts[m] * share)
    g["trip_ids"].add(trip_id)
    g["travelers"] += travelers


def _finish(groups: dict, label: str) -> list:
    rows = []
    for g in groups.values():
        rows.append({label: g["key"], **{m: _r2(g[m]) for m in METRICS}, "trips": len(g["trip_ids"]), "travelers": g["travelers"]})
    rows.sort(key=lambda r: (-r["spend_aed"], str(r[label])))
    return rows


async def _spend(frm: str, to: str, attribution: str, s: dict) -> dict:
    filt = {"depart_date": {"$gte": f"{frm}-01", "$lte": f"{to}-31"}, "status": {"$nin": ["draft", "rejected", "sent_back"]},
            "$or": [{"booking": {"$ne": None}}, {"bill": {"$ne": None}}]}
    trips, by_month, by_dept, by_cc, by_proj, by_dest = [], {}, {}, {}, {}, {}
    totals = {m: 0.0 for m in METRICS}
    req_ids = set()
    docs = [d async for d in db[REQ].find(filt, {"_id": 0, "history": 0})]
    for d in docs:
        req_ids.add(str((d.get("requested_by") or {}).get("employee_id") or ""))
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": list(req_ids)}}, {"_id": 0, "employee_id": 1, "department": 1})} if req_ids else {}
    from routes.travel_claims import claims_aed_by_trip
    claims = await claims_aed_by_trip([d["trip_id"] for d in docs]) if docs else {}
    for d in docs:
        a = _trip_amounts(d, s, claims.get(d["trip_id"], 0.0))
        if not any(a[m] for m in METRICS):
            continue
        lines = _active_lines(d)
        month = _month(d.get("depart_date"))
        req_dept = (users.get(str((d.get("requested_by") or {}).get("employee_id") or "")) or {}).get("department") or "Unassigned"
        for m in METRICS:
            totals[m] = _r2(totals[m] + a[m])
        _add(by_month, month, a, 1.0, d["trip_id"], len(lines))
        _add(by_cc, d.get("cost_center") or "Unassigned", a, 1.0, d["trip_id"], len(lines))
        _add(by_proj, d.get("project") or "Unassigned", a, 1.0, d["trip_id"], len(lines))
        _add(by_dest, d.get("to_city") or "—", a, 1.0, d["trip_id"], len(lines))
        if attribution == "requester":
            _add(by_dept, req_dept, a, 1.0, d["trip_id"], len(lines))
        else:
            for t, share in _shares(d, a):
                _add(by_dept, t.get("department") or "Unassigned", a, share, d["trip_id"], 1)
        trips.append({"trip_id": d["trip_id"], "number": d["number"], "month": month, "status": d["status"], "status_label": STATUSES.get(d["status"], d["status"]),
                      "depart_date": d.get("depart_date"), "return_date": d.get("return_date"), "from_city": d.get("from_city"), "to_city": d.get("to_city"), "route": d.get("route"), "travel_mode": d.get("travel_mode"), "ground_mode": d.get("ground_mode"),
                      "reason_label": d.get("reason_label"), "cost_center": d.get("cost_center") or "", "project": d.get("project") or "",
                      "requested_by": (d.get("requested_by") or {}).get("name"), "requester_department": req_dept,
                      "travelers": [{"employee_id": t["employee_id"], "name": t["name"], "department": t.get("department") or "Unassigned"} for t in lines],
                      "departments": sorted({t.get("department") or "Unassigned" for t in lines}), **a})
    trips.sort(key=lambda r: (r["depart_date"] or "", r["number"]))
    months = _finish(by_month, "month")
    months.sort(key=lambda r: r["month"])
    return {"from": frm, "to": to, "attribution": attribution, "totals": {**totals, "trips": len(trips), "travelers": sum(len(t["travelers"]) for t in trips)},
            "by_month": months, "by_department": _finish(by_dept, "department"), "by_cost_center": _finish(by_cc, "cost_center"),
            "by_project": _finish(by_proj, "project"), "by_destination": _finish(by_dest, "destination"), "trips": trips,
            "fx": {"INR": float((s.get("fx_per_aed") or {}).get("INR") or 0), "USD": float((s.get("fx_per_aed") or {}).get("USD") or 0)}}


def _reports_only(caps: dict):
    if not (caps["accounts"] or caps["admin"] or caps["ops_head"] or caps["desk"]):
        raise HTTPException(status_code=403, detail="Only Finance / Accounts, the Operations Head, the travel desk or admins can see travel spend")


@router.get("/reports/spend")
async def spend_report(request: Request, frm: Optional[str] = None, to: Optional[str] = None, attribution: str = "traveler"):
    actor, s, caps = await _ctx(request)
    _reports_only(caps)
    a, b = _month_range(frm, to)
    return await _spend(a, b, "requester" if attribution == "requester" else "traveler", s)


async def spend_workbook(a: str, b: str, attribution: str, s: dict) -> bytes:
    """The spend report as an Excel workbook (also attached to the monthly Finance digest)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    data = await _spend(a, b, "requester" if attribution == "requester" else "traveler", s)
    wb = Workbook()
    money = ["Booked (AED)", "Billed (AED)", "Paid (AED)", "Spend (AED)", "Claims (AED)"]

    def sheet(title: str, first: str, rows: list, key: str, widths: list):
        ws = wb.create_sheet(title)
        ws.append([first, *money, "Trips", "Travelers"])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1D4ED8")
            c.alignment = Alignment(vertical="center")
        for r in rows:
            ws.append([r[key], r["booked_aed"], r["billed_aed"], r["paid_aed"], r["spend_aed"], r["claims_aed"], r["trips"], r["travelers"]])
        ws.append(["Total", data["totals"]["booked_aed"], data["totals"]["billed_aed"], data["totals"]["paid_aed"], data["totals"]["spend_aed"], data["totals"]["claims_aed"], data["totals"]["trips"], data["totals"]["travelers"]])
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
        for row in ws.iter_rows(min_row=2):
            for idx in (2, 3, 4, 5, 6):
                row[idx - 1].number_format = "#,##0.00"
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
        ws.freeze_panes = "A2"

    wb.remove(wb.active)
    sheet("By month", "Month", data["by_month"], "month", [12, 16, 16, 16, 16, 16, 8, 10])
    sheet(f"By department ({data['attribution']})", "Department", data["by_department"], "department", [28, 16, 16, 16, 16, 16, 8, 10])
    sheet("By cost center", "Cost center", data["by_cost_center"], "cost_center", [24, 16, 16, 16, 16, 16, 8, 10])
    sheet("By project", "Project", data["by_project"], "project", [24, 16, 16, 16, 16, 16, 8, 10])
    sheet("By destination", "Destination", data["by_destination"], "destination", [22, 16, 16, 16, 16, 16, 8, 10])
    ws = wb.create_sheet("Trips")
    cols = ["Trip", "Month", "Status", "Depart", "Return", "Route", "Reason", "Requested by", "Requester department", "Travelers", "Traveler departments", "Cost center", "Project",
            "Currency", "Amount (native)", "Booked (AED)", "Billed (AED)", "Paid (AED)", "Spend (AED)", "Claims (AED)", "Bill no", "Bill status"]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1D4ED8")
    for t in data["trips"]:
        ws.append([t["number"], t["month"], t["status_label"], ddmmyyyy(t["depart_date"]), ddmmyyyy(t["return_date"]), t.get("route") or f"{t['from_city']} → {t['to_city']}", t["reason_label"], t["requested_by"], t["requester_department"],
                   ", ".join(x["name"] for x in t["travelers"]), ", ".join(t["departments"]), t["cost_center"], t["project"], t["currency"], t["amount_native"],
                   t["booked_aed"], t["billed_aed"], t["paid_aed"], t["spend_aed"], t["claims_aed"], t["bill_no"] or "", t["bill_status"] or ""])
    for row in ws.iter_rows(min_row=2):
        for idx in (15, 16, 17, 18, 19, 20):
            row[idx - 1].number_format = "#,##0.00"
    for i, w in enumerate([14, 10, 20, 12, 12, 26, 18, 22, 22, 32, 26, 14, 16, 9, 14, 14, 14, 14, 14, 14, 12, 12], start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = w
    ws.freeze_panes = "B2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.get("/reports/spend.xlsx")
async def spend_export(request: Request, frm: Optional[str] = None, to: Optional[str] = None, attribution: str = "traveler"):
    actor, s, caps = await _ctx(request)
    _reports_only(caps)
    a, b = _month_range(frm, to)
    attribution = "requester" if attribution == "requester" else "traveler"
    data = await spend_workbook(a, b, attribution, s)
    fname = f"Travel_Spend_{a}_to_{b}_{attribution}.xlsx"
    return StreamingResponse(io.BytesIO(data), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ─────────────────────────────── pt.355 — monthly Finance digest (preview / send now / status) ───────────────────────────────
def _digest_only(caps: dict):
    if not (caps["admin"] or caps["ops_head"] or caps["finance_head"]):
        raise HTTPException(status_code=403, detail="Only admins, the Operations Head or the Finance head can run the travel digest")


@router.get("/digest/status")
async def digest_status(request: Request):
    actor, s, caps = await _ctx(request)
    _digest_only(caps)
    from routes.travel import _people
    return {"enabled": bool(s.get("digest_enabled", True)), "day": int(s.get("digest_day") or 1), "hour_uae": int(s.get("digest_hour_uae") or 9),
            "recipients": await _people(s.get("digest_recipient_ids") or []), "last_month": s.get("digest_last_month"), "last_run": s.get("digest_last_run"), "last_result": s.get("digest_last_result"),
            "rule": f"Day {int(s.get('digest_day') or 1)} of every month at {int(s.get('digest_hour_uae') or 9):02d}:00 UAE — last month's spend by department / cost center / project + Excel, WhatsApp + e-mail + in-app"}


@router.post("/digest/run-now")
async def digest_run_now(request: Request):
    """{dry_run: true} → preview text + data (nothing sent); {dry_run: false, month?: 'YYYY-MM'} → send now to the configured recipients."""
    from routes.travel_notify import run_finance_digest
    actor, s, caps = await _ctx(request)
    _digest_only(caps)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    body = body if isinstance(body, dict) else {}
    month = str(body.get("month") or "")[:7] or None
    if month:
        try:
            datetime.strptime(month, "%Y-%m")
        except ValueError:
            raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    return await run_finance_digest(force=True, dry_run=bool(body.get("dry_run", True)), month=month)


# ─────────────────────────────── calendar ───────────────────────────────
@router.get("/calendar")
async def calendar_month(request: Request, month: Optional[str] = None):
    actor, s, caps = await _ctx(request)
    if not caps["view_all"]:
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head, Accounts or admins can see the trip calendar")
    m = month if month and len(month) == 7 else date.today().strftime("%Y-%m")
    y, mo = int(m[:4]), int(m[5:7])
    first, last = date(y, mo, 1), date(y, mo, monthrange(y, mo)[1])
    filt = {"status": {"$nin": list(CAL_HIDDEN)}, "depart_date": {"$lte": last.isoformat()},
            "$or": [{"return_date": {"$gte": first.isoformat()}}, {"return_date": None, "depart_date": {"$gte": first.isoformat()}}, {"return_date": "", "depart_date": {"$gte": first.isoformat()}}]}
    trips, days = [], {}
    async for d in db[REQ].find(filt, {"_id": 0, "history": 0}).sort("depart_date", 1):
        dep, ret = _d(d.get("depart_date")), _d(d.get("return_date")) or _d(d.get("depart_date"))
        if not dep:
            continue
        lines = _active_lines(d)
        trips.append({"trip_id": d["trip_id"], "number": d["number"], "status": d["status"], "status_label": STATUSES.get(d["status"], d["status"]), "request_type": d.get("request_type"),
                      "from_city": d.get("from_city"), "to_city": d.get("to_city"), "route": d.get("route"), "travel_mode": d.get("travel_mode"), "ground_mode": d.get("ground_mode"), "depart_date": d.get("depart_date"), "return_date": d.get("return_date"), "urgent": bool(d.get("urgent")),
                      "reason_label": d.get("reason_label"), "requested_by": (d.get("requested_by") or {}).get("name"), "currency": d.get("currency"),
                      "travelers": [{"employee_id": t["employee_id"], "name": t["name"], "department": t.get("department")} for t in lines],
                      "booked": bool(d.get("booking")), "days": (ret - dep).days + 1})
        cur = max(dep, first)
        while cur <= min(ret, last):
            days.setdefault(cur.isoformat(), []).append(d["trip_id"])
            cur += timedelta(days=1)
    today = date.today().isoformat()
    away_today = sum(len(t["travelers"]) for t in trips if t["trip_id"] in days.get(today, []))
    return {"month": m, "first": first.isoformat(), "last": last.isoformat(), "today": today, "trips": trips, "days": days,
            "summary": {"trips": len(trips), "travelers": sum(len(t["travelers"]) for t in trips), "away_today": away_today,
                        "destinations": sorted({t["to_city"] for t in trips if t.get("to_city")})}}


# ─────────────────────────────── platform cron → passport / visa nudges · finance digest ───────────────────────────────
_CRON_SEEN: dict = {}
cron_router = APIRouter(prefix="/api/cron", tags=["Cron"])


async def _cron_gate(request: Request, prefix: str) -> Optional[JSONResponse]:
    """Bearer WEBHOOK_CRON_SECRET (constant-time) + run-id dedupe; returns a 202 duplicate response or None to proceed."""
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if body is not None and not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Invalid body")
    run_id = prefix + (request.headers.get("x-webhook-id") or (body or {}).get("run_id") or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M"))
    now = datetime.now(timezone.utc).timestamp()
    for k in [k for k, v in _CRON_SEEN.items() if now - v > 86400]:
        _CRON_SEEN.pop(k, None)
    if run_id in _CRON_SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _CRON_SEEN[run_id] = now
    request.state.run_id = run_id
    return None


@cron_router.post("/travel-finance-digest")
async def cron_finance_digest(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    dup = await _cron_gate(request, "digest:")
    if dup:
        return dup
    run_id = request.state.run_id

    async def work():
        from routes.travel_notify import run_finance_digest
        try:
            res = await run_finance_digest()
            logger.info("[travel-finance-digest] run %s → %s", run_id, res)
        except Exception as e:  # noqa: BLE001
            logger.error("[travel-finance-digest] run %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)


@cron_router.post("/travel-approver-digest")
async def cron_approver_digest(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    dup = await _cron_gate(request, "approver-digest:")
    if dup:
        return dup
    run_id = request.state.run_id

    async def work():
        from routes.travel_notify import run_approver_digest
        try:
            res = await run_approver_digest()  # idempotent per UAE day — the hourly in-app loop may already have sent it
            logger.info("[travel-approver-digest] run %s → %s", run_id, {k: v for k, v in res.items() if k != "details"})
        except Exception as e:  # noqa: BLE001
            logger.error("[travel-approver-digest] run %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)


@cron_router.post("/travel-passport-nudges")
async def cron_passport_nudges(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    if body is not None and not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Invalid body")
    run_id = request.headers.get("x-webhook-id") or (body or {}).get("run_id") or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M")
    now = datetime.now(timezone.utc).timestamp()
    for k in [k for k, v in _CRON_SEEN.items() if now - v > 86400]:
        _CRON_SEEN.pop(k, None)
    if run_id in _CRON_SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _CRON_SEEN[run_id] = now

    async def work():
        from routes.travel_notify import run_passport_nudges
        try:
            res = await run_passport_nudges(force=True)
            logger.info("[travel-passport-nudges] run %s → %s", run_id, res)
        except Exception as e:  # noqa: BLE001
            logger.error("[travel-passport-nudges] run %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)
