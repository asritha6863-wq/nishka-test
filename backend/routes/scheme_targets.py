"""pt.380 — Scheme targets (AED of NEW monthly instalment value, same row as the GP target),
POS "INSTALLMENT REPORT" importer (upload the POS export as-is) and overdue-instalment reminders.

Collections: scheme_incentives (one doc per enrolment, key = invoice_number — shared with the
Scheme Incentives module), scheme_upload_batches, scheme_overdue_reminder_log,
employee_sales_targets.scheme_target_amount."""
from __future__ import annotations

from helpers.resp_cache import cached  # pt.571

import hashlib
import hmac
import io
import json
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from openpyxl import load_workbook
from pydantic import BaseModel
from pymongo import UpdateOne

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch
from helpers.email_settings import normalize_phone_intl
from helpers.notifications import create_bulk_notifications
from helpers.salesperson_match import normalize_person_name, resolve_salesperson_codes
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Scheme Targets"])
cron_router = APIRouter(prefix="/api/cron", tags=["Cron"])

COL = "scheme_incentives"
BATCHES = "scheme_upload_batches"
REMIND_LOG = "scheme_overdue_reminder_log"
EMP_TARGETS_COL = "employee_sales_targets"
NOT_COUNTED = {"PENDING", "FUND WITHDRAW", "FUND TRANSFER", "WITHDRAWN", "CANCELLED", "CANCELED", "REJECTED"}
UPLOAD_ROLES = {"superadmin", "hr", "coo", "chairman", "md", "director", "manager", "admin"}
OVERDUE_GRACE_DAYS = 3
REMIND_EVERY_DAYS = 7

POS_COLS = {
    "customer": "customer_name", "scheme name": "scheme_type", "sale person": "sales_person_raw", "inst type": "inst_type",
    "redemption on": "redemption_on", "joining dt": "joining_date", "maturity dt": "maturity_date", "inst amt": "inst_amount",
    "total amt": "total_amount", "paid amt": "paid_amount", "bal amt": "balance_amount", "mobile": "mobile", "email": "email",
    "gold wt": "gold_wt", "next payment date": "next_payment_date", "payment date": "last_payment_date", "invoice no": "invoice_number",
    "against invoice no": "against_invoice_no", "against invoice date": "against_invoice_date", "account no": "account_no",
    "no of installment": "installments", "no of days": "days", "extra bonus": "extra_bonus", "status": "pos_status", "branch name": "branch",
}


def _now():
    return datetime.now(timezone.utc)


def _today_uae() -> date:
    return (_now() + timedelta(hours=4)).date()


def _hdr(v) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[.\-_]", " ", str(v or ""))).strip().lower()


def _date(v) -> Optional[str]:
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()[:19]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[: len(fmt) + 2 if "%H" in fmt else 10], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _num(v) -> float:
    if v in (None, ""):
        return 0.0
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return 0.0


def _installments(v) -> tuple:
    s = str(v or "").strip()
    m = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*$", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    try:
        return int(float(s)), None
    except ValueError:
        return 0, None


def paid_count(paid_amount, inst_amount, total_n, pos_n: int) -> int:
    """pt.489 — the POS 'No. of Installment' counts instalments that have come DUE; paid = paid amount ÷ instalment."""
    inst = float(inst_amount or 0)
    if inst <= 0:
        return pos_n
    n = int(float(paid_amount or 0) / inst + 1e-6)
    return min(n, int(total_n)) if total_n else n


def _legacy_status(pos: str) -> str:
    p = (pos or "").strip().upper()
    if p in ("", "ACTIVE", "RUNNING", "LIVE", "OVERDUE"):
        return "Active"
    if p == "PENDING":
        return "Pending"
    if p in ("FUND WITHDRAW", "FUND TRANSFER", "WITHDRAWN", "CLOSED", "CANCELLED", "CANCELED", "REJECTED"):
        return "Closed"
    if p in ("MATURED", "REDEEMED", "COMPLETED", "SETTLED"):
        return "Completed"
    return pos.strip().title()


def _ddmm(iso: Optional[str]) -> str:
    if not iso:
        return "—"
    try:
        return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso


def _month_bounds(year: int, month: int) -> tuple:
    start = f"{year}-{month:02d}-01"
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    return start, f"{ny}-{nm:02d}-01"


async def _actor(employee_id: Optional[str]) -> dict:
    if not employee_id:
        return {}
    return await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "branch_id": 1}) or {}


def _can_upload(u: dict) -> bool:
    return bool(u) and ((u.get("role") or "").lower() in UPLOAD_ROLES or u.get("is_admin") is True)


# ───────────────────────────── importer ─────────────────────────────
def _is_pos_report(headers: List[str]) -> bool:
    h = set(headers)
    return {"sale person", "inst amt", "invoice no"}.issubset(h)


def _locate_header(rows_iter) -> tuple:
    """The POS export may start with a title block (company / branch / 'Report From … To …') — find the real header row."""
    titles: List[str] = []
    for _ in range(30):
        try:
            row = next(rows_iter)
        except StopIteration:
            break
        headers = [_hdr(c) for c in row]
        if _is_pos_report(headers):
            return headers, " ".join(titles)
        titles.extend(str(c) for c in row if c not in (None, ""))
    return None, " ".join(titles)


def report_as_of(paid_dates: List[str], uploaded_at: datetime) -> str:
    """pt.598 — owner: a report is 'as of' the newest paid date in the file, never later than the day before the upload
    (a file exported on the 25th holds the payments till the 24th)."""
    from helpers.uae_date import UAE_TZ
    before = (uploaded_at if uploaded_at.tzinfo else uploaded_at.replace(tzinfo=timezone.utc)).astimezone(UAE_TZ).date() - timedelta(days=1)
    newest = max((d for d in paid_dates if d), default=None)
    return min(newest, before.isoformat()) if newest else before.isoformat()


async def fix_report_dates() -> int:
    """pt.598 — one-off and idempotent: uploads whose 'report as of' is the upload day (or later) move to the day before."""
    from helpers.uae_date import UAE_TZ
    n = 0
    async for b in db[BATCHES].find({}, {"_id": 0, "batch_id": 1, "uploaded_at": 1, "report_as_of": 1}):
        ua = b.get("uploaded_at")
        if not isinstance(ua, datetime) or not b.get("report_as_of"):
            continue
        before = ((ua if ua.tzinfo else ua.replace(tzinfo=timezone.utc)).astimezone(UAE_TZ).date() - timedelta(days=1)).isoformat()
        if b["report_as_of"] > before:
            await db[BATCHES].update_one({"batch_id": b["batch_id"]}, {"$set": {"report_as_of": before, "report_as_of_was": b["report_as_of"]}})
            await db[COL].update_many({"paid_history.batch_id": b["batch_id"]}, {"$set": {"paid_history.$[e].report_as_of": before}}, array_filters=[{"e.batch_id": b["batch_id"]}])
            n += 1
    return n


async def import_pos_report(contents: bytes, filename: str, uploaded_by: str, preview: bool = False) -> dict:
    file_hash = hashlib.sha256(contents).hexdigest()  # pt.449 — the very same file is never imported twice
    dup = await db[BATCHES].find_one({"file_hash": file_hash}, {"_id": 0, "uploaded_at": 1, "uploaded_by": 1, "filename": 1})
    if dup:
        ua = dup.get("uploaded_at")
        when = ua.strftime("%d/%m/%Y %H:%M") if isinstance(ua, datetime) else str(ua or "")
        raise HTTPException(status_code=409, detail=f"This exact file was already uploaded on {when} by {dup.get('uploaded_by') or '?'} ({dup.get('filename')}). Export a fresh report from the POS and upload that.")
    wb = load_workbook(io.BytesIO(contents), data_only=True, read_only=True)
    ws = wb.worksheets[0]
    rows_iter = ws.iter_rows(values_only=True)
    headers, title = _locate_header(rows_iter)
    if not headers:
        raise HTTPException(status_code=400, detail="This is not the POS Installment Report (expected columns: Customer, Scheme Name, Sale Person, Inst. Amt., Invoice No., Status, Branch Name…)")
    keys = [POS_COLS.get(h) for h in headers]
    parsed: List[dict] = []
    skipped = 0
    for row in rows_iter:
        rec = {k: v for k, v in zip(keys, row) if k}
        inv = str(rec.get("invoice_number") or "").strip()
        if not inv or not str(rec.get("customer_name") or "").strip():
            skipped += 1
            continue
        due_n, total_n = _installments(rec.get("installments"))
        paid_n = paid_count(_num(rec.get("paid_amount")), _num(rec.get("inst_amount")), total_n, due_n)
        pos_status = str(rec.get("pos_status") or "Active").strip()
        parsed.append({
            "invoice_number": inv,
            "customer_name": str(rec.get("customer_name") or "").strip().upper(),
            "scheme_type": str(rec.get("scheme_type") or "").strip().upper(),
            "sales_person_raw": normalize_person_name(rec.get("sales_person_raw")),
            "inst_type": str(rec.get("inst_type") or "").strip() or None,
            "redemption_on": str(rec.get("redemption_on") or "").strip() or None,
            "invoice_date": _date(rec.get("joining_date")),
            "maturity_date": _date(rec.get("maturity_date")),
            "first_installment_amount": _num(rec.get("inst_amount")),
            "total_scheme_value": _num(rec.get("total_amount")) or None,
            "paid_amount": _num(rec.get("paid_amount")),
            "balance_amount": _num(rec.get("balance_amount")),
            "mobile": str(rec.get("mobile") or "").strip() or None,
            "email": str(rec.get("email") or "").strip() or None,
            "gold_wt": _num(rec.get("gold_wt")),
            "next_payment_date": _date(rec.get("next_payment_date")),
            "last_installment_date": _date(rec.get("last_payment_date")),
            "against_invoice_no": str(rec.get("against_invoice_no") or "").strip() or None,
            "account_no": str(rec.get("account_no") or "").strip() or None,
            "installments_paid": paid_n,
            "installments_due": due_n,
            "installments_total": total_n,
            "days_since_joining": int(_num(rec.get("days"))),
            "extra_bonus": _num(rec.get("extra_bonus")) or None,
            "pos_status": pos_status,
            "scheme_status": _legacy_status(pos_status),
            "store_branch": normalize_branch(str(rec.get("branch") or "")) or None,
        })
    if not parsed:
        raise HTTPException(status_code=400, detail="No enrolment rows found (every row needs an Invoice No. and a Customer)")

    resolved = await resolve_salesperson_codes(db, sorted({p["sales_person_raw"] for p in parsed if p["sales_person_raw"]}))
    batch_id = str(uuid.uuid4())
    now = _now()
    unmatched: Dict[str, int] = {}
    by_branch: Dict[str, dict] = {}
    by_status: Dict[str, int] = {}
    by_type: Dict[str, int] = {}
    pending = withdrawn = 0
    dates = [p["invoice_date"] for p in parsed if p["invoice_date"]]
    paid_dates = [p["last_installment_date"] for p in parsed if p["last_installment_date"]]
    as_of = report_as_of(paid_dates, now)
    newest_paid = max(paid_dates) if paid_dates else None
    await _ensure_index()
    # only rows whose POS data (or seller link) changed are rewritten — a 4,000-row full export otherwise takes > 60 s
    existing = {d["invoice_number"]: d async for d in db[COL].find({"invoice_number": {"$in": [p["invoice_number"] for p in parsed]}}, {"_id": 0, "invoice_number": 1, "row_hash": 1, "installments_paid": 1, "paid_amount": 1, "crm.state": 1, "seller_assigned": 1})}
    # pt.458 — manager-assigned sellers win over the POS 'Sale Person' (blank or not) on every upload
    overrides = {o["invoice_number"]: o async for o in db["scheme_seller_overrides"].find({"invoice_number": {"$in": [p["invoice_number"] for p in parsed]}}, {"_id": 0})}
    ops: List[UpdateOne] = []
    unchanged: List[str] = []
    added = changed = 0
    paid_progress = recovered_from_overdue = 0  # pt.393 — customers who paid since the previous report (merge, never replace)
    paid_progress_amount = 0.0
    from routes.scheme_part_payments import new_item as _part_new, schedule_alert as _part_alert
    part_new: List[dict] = []  # pt.492 — payments that are not a whole number of instalments → 007 + store heads
    for p in parsed:
        pn = _part_new(p, existing.get(p["invoice_number"]))
        if pn:
            part_new.append(pn)
        hit = resolved.get(p["sales_person_raw"]) or {}
        emp_id = str(hit.get("code") or "")
        emp_name = normalize_person_name(hit.get("name") or p["sales_person_raw"])
        ovr = overrides.get(p["invoice_number"])
        if ovr and ovr.get("employee_id"):
            emp_id, emp_name = str(ovr["employee_id"]), normalize_person_name(ovr.get("employee_name") or emp_name)
        elif not emp_id and p["sales_person_raw"]:
            unmatched[p["sales_person_raw"]] = unmatched.get(p["sales_person_raw"], 0) + 1
        inv_dt = p["invoice_date"]
        week = year = None
        if inv_dt:
            d = datetime.strptime(inv_dt, "%Y-%m-%d")
            week, year = d.isocalendar()[1], d.year
        row_hash = hashlib.md5(json.dumps({**p, "employee_id": emp_id, "employee_name": emp_name}, sort_keys=True, default=str).encode()).hexdigest()
        inv = p["invoice_number"]
        prev = existing.get(inv)
        if prev and prev.get("row_hash") == row_hash:
            unchanged.append(inv)
        else:
            doc = {**p, "employee_id": emp_id, "employee_name": emp_name, "scheme_id": f"SCH-{inv}", "row_hash": row_hash,
                   "week_number": week, "year": year, "source": "pos_report", "uploaded_by": uploaded_by,
                   "updated_at": now, "last_seen_batch_id": batch_id, "last_seen_at": now}
            upd: dict = {"$set": doc, "$setOnInsert": {"uploaded_at": now, "first_batch_id": batch_id}}
            old_paid = int((prev or {}).get("installments_paid") or 0)
            old_amt = float((prev or {}).get("paid_amount") or 0)
            if prev and (p["installments_paid"] > old_paid or (p["paid_amount"] or 0) > old_amt + 0.5):
                # payment progress between reports — the Monday sheet uses it to spot customers crossing the 6-payment streak;
                # Scheme Customers shows "+n paid since last report" and the Paid-since-last-report filter
                was_overdue = ((prev.get("crm") or {}).get("state") or "") in ("overdue", "lapsed")
                prog = {"from": old_paid, "to": p["installments_paid"], "amount_from": old_amt, "amount_to": p["paid_amount"] or 0, "at": now, "report_as_of": as_of, "batch_id": batch_id, "was_overdue": was_overdue}
                upd["$push"] = {"paid_history": prog}
                doc["last_paid_progress"] = prog
                paid_progress += 1
                paid_progress_amount += max(0.0, (p["paid_amount"] or 0) - old_amt)
                if was_overdue:
                    recovered_from_overdue += 1
            ops.append(UpdateOne({"invoice_number": inv}, upd, upsert=True))
            if prev:
                changed += 1
            else:
                added += 1
        st = p["pos_status"].upper()
        by_status[p["pos_status"].title()] = by_status.get(p["pos_status"].title(), 0) + 1
        by_type[p["scheme_type"] or "OTHER"] = by_type.get(p["scheme_type"] or "OTHER", 0) + 1
        if st == "PENDING":
            pending += 1
        elif st in NOT_COUNTED and st != "FUND TRANSFER":
            withdrawn += 1
        b = by_branch.setdefault(p["store_branch"] or "—", {"rows": 0, "inst_amount": 0.0, "counted": 0})
        b["rows"] += 1
        if st not in NOT_COUNTED:
            b["counted"] += 1
            b["inst_amount"] = round(b["inst_amount"] + p["first_installment_amount"], 2)
    updated = len(parsed) - added
    today = _today_uae()
    cut_grace, cut_3m = (today - timedelta(days=OVERDUE_GRACE_DAYS)).isoformat(), (today - timedelta(days=60)).isoformat()
    live = [p["next_payment_date"] for p in parsed if p["pos_status"].upper() in ("ACTIVE", "OVERDUE") and p["next_payment_date"]]
    # pt.486 — an Overdue-only export (every row Status = Overdue) is the POS "overdue list", not the Installment Report:
    # it carries no new / active schemes, so Scheme target-vs-actual silently reads 0 for everyone who is paying on time.
    statuses = {p["pos_status"].upper() for p in parsed}
    filtered_export = statuses == {"OVERDUE"}
    filtered_warning = None
    if filtered_export:
        filtered_warning = (f"This file lists ONLY overdue customers ({len(parsed)} rows, every Status = Overdue). New and active schemes are "
                            "not in it, so Scheme targets vs actual and 'joined' counts will NOT update. Export the full Installment Report "
                            "(all statuses) from the POS and upload that.")
    batch = {"batch_id": batch_id, "filename": filename, "uploaded_by": uploaded_by, "uploaded_at": now, "rows": len(parsed), "skipped": skipped, "file_hash": file_hash,
             "added": added, "updated": updated, "changed": changed, "unchanged": len(unchanged), "pending": pending, "withdrawn": withdrawn, "closed": by_status.get("Fund Transfer", 0),
             "filtered_export": filtered_export, "warning": filtered_warning,
             "paid_progress": paid_progress, "paid_progress_amount": round(paid_progress_amount, 2), "recovered_from_overdue": recovered_from_overdue,
             "part_payments_new": len(part_new),
             "not_in_file": await db[COL].count_documents({"source": "pos_report", "invoice_number": {"$nin": [p["invoice_number"] for p in parsed]}}),
             "completed": by_status.get("Completed", 0), "overdue_pos": by_status.get("Overdue", 0), "by_status": by_status, "by_type": by_type,
             "unmatched": [{"name": k, "rows": v} for k, v in sorted(unmatched.items(), key=lambda kv: -kv[1])],
             "by_branch": by_branch, "joining_from": min(dates) if dates else None, "joining_to": max(dates) if dates else None, "report_as_of": as_of, "newest_paid_date": newest_paid,
             "overdue": sum(1 for d in live if d < cut_grace), "overdue_three_months_plus": sum(1 for d in live if d <= cut_3m)}

    if preview:   # pt.599 — the check shown before saving: nothing is written
        return await _upload_check(batch, newest_paid, now)
    stored = {**batch, "queued": False}

    async def write():
        for i in range(0, len(ops), 1000):
            await db[COL].bulk_write(ops[i:i + 1000], ordered=False)
        if unchanged:
            await db[COL].update_many({"invoice_number": {"$in": unchanged}}, {"$set": {"last_seen_batch_id": batch_id, "last_seen_at": now}})
        from routes.scheme_crm import refresh_crm, snapshot_trend  # pt.385 — materialised CRM states + weekly store trend
        await refresh_crm()
        await snapshot_trend(as_of)
        if part_new:
            _part_alert(batch_id, part_new, as_of, uploaded_by)

    # a first-time full export (thousands of changed rows) takes > 60 s on the DB — finish it in the background so the proxy does not time out
    if len(ops) > 600:
        import asyncio

        # pt.455 — the history row appears at once, marked "writing", so the page never looks as if the upload was lost;
        # it flips to done (or failed) when the background write ends and the page polls for that.
        await db[BATCHES].insert_one({**stored, "writing": True})

        async def bg():
            try:
                await write()
                await db[BATCHES].update_one({"batch_id": batch_id}, {"$set": {"writing": False}})
                logger.info("[scheme-import] %s: %s rows written in background", batch_id, len(ops))
            except Exception as e:  # noqa: BLE001
                await db[BATCHES].update_one({"batch_id": batch_id}, {"$set": {"writing": False, "failed": str(e)[:300]}})
                logger.error("[scheme-import] %s background write failed: %s", batch_id, e)
        task = asyncio.create_task(bg())
        _BG_TASKS.add(task)
        task.add_done_callback(_BG_TASKS.discard)
        batch["queued"] = True
        batch["eta_seconds"] = int(len(ops) * 0.02) + 5
    else:
        await write()
        await db[BATCHES].insert_one(stored)
        batch["queued"] = False
    batch["uploaded_at"] = now.isoformat()
    try:  # pt.460 — plain-English note on what this report changed (Claude, in the background; shown under the upload result)
        from routes.ai_assistant import schedule_upload_summary
        schedule_upload_summary("scheme_report", batch_id, {k: v for k, v in batch.items() if k not in ("by_branch",)} | {"by_branch": dict(list((batch.get("by_branch") or {}).items())[:12]) if isinstance(batch.get("by_branch"), dict) else batch.get("by_branch")},
                                title="Scheme instalment report (POS export)", actor=uploaded_by)
    except Exception:  # noqa: BLE001
        pass
    return {"success": True, **batch}


async def _upload_check(batch: dict, newest_paid: Optional[str], now: datetime) -> dict:
    """pt.599 — owner: show the newest paid date found in the file (and the date the report is saved as) before it is saved."""
    def dmy(d):
        return "/".join(reversed(d.split("-"))) if d else "—"
    prev = await db[BATCHES].find_one({"failed": {"$exists": False}}, {"_id": 0, "report_as_of": 1, "uploaded_at": 1, "filename": 1, "uploaded_by": 1, "rows": 1}, sort=[("uploaded_at", -1)])
    if prev and isinstance(prev.get("uploaded_at"), datetime):
        prev["uploaded_at"] = prev["uploaded_at"].isoformat()
    checks = []
    if batch.get("warning"):
        checks.append(batch["warning"])
    if not newest_paid:
        checks.append(f"No paid date was found in the file — it is saved as of the day before the upload ({dmy(batch['report_as_of'])}).")
    elif newest_paid > batch["report_as_of"]:
        checks.append(f"Some payments are dated {dmy(newest_paid)} (the upload day) — the report is saved as of the day before, {dmy(batch['report_as_of'])}.")
    if prev and prev.get("report_as_of"):
        if batch["report_as_of"] < prev["report_as_of"]:
            checks.append(f"This report (as of {dmy(batch['report_as_of'])}) is OLDER than the last one uploaded (as of {dmy(prev['report_as_of'])}). Check that you exported the latest report.")
        elif batch["report_as_of"] == prev["report_as_of"]:
            checks.append(f"Same date as the last upload (as of {dmy(prev['report_as_of'])}) — make sure this is a fresh export.")
    if batch.get("unmatched"):
        checks.append(f"{len(batch['unmatched'])} seller name(s) are not linked to an employee: " + ", ".join(u["name"] for u in batch["unmatched"][:5]) + ("…" if len(batch["unmatched"]) > 5 else ""))
    out = {k: v for k, v in batch.items() if k not in ("file_hash", "batch_id", "by_branch")}
    return {**out, "success": True, "preview": True, "uploaded_at": now.isoformat(), "previous": prev, "checks": checks}


_INDEXED = False
_BG_TASKS: set = set()


async def _ensure_index():
    global _INDEXED
    if not _INDEXED:
        try:
            await db[COL].create_index("invoice_number", name="scheme_invoice_number")
        except Exception as e:  # noqa: BLE001
            logger.warning("scheme_incentives index: %s", e)
        _INDEXED = True


@router.post("/scheme-enrolments/upload")
async def upload_pos_report(request: Request, file: UploadFile = File(...), uploaded_by: str = Query(...), preview: bool = Query(False)):
    from helpers.customer_access import can_upload_customer_data  # pt.395 — only the configured customer-data uploaders (+ admins), gated on the TOKEN user
    u = await _actor(str(current_actor(request).get("employee_id") or uploaded_by))
    if not await can_upload_customer_data(u):
        raise HTTPException(status_code=403, detail="Only the customer-data uploaders (head office) can load the scheme report — ask an admin to add you")
    if not (file.filename or "").lower().endswith((".xlsx", ".xlsm", ".xls")):
        raise HTTPException(status_code=400, detail="Please upload the Excel export (.xlsx)")
    contents = await file.read()
    if len(contents) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File is larger than 25 MB")
    return await import_pos_report(contents, file.filename or "report.xlsx", uploaded_by, preview=preview)


@router.post("/scheme-incentives/upload")
async def upload_scheme_file(request: Request, file: UploadFile = File(...), uploaded_by: str = Query("system"), preview: bool = Query(False)):
    """Legacy entry point used by the HR Scheme Incentives screen — accepts the POS report OR the old template."""
    from helpers.customer_access import can_upload_customer_data  # pt.395 — gated on the TOKEN user
    u = await _actor(str(current_actor(request).get("employee_id") or uploaded_by))
    if not await can_upload_customer_data(u):
        raise HTTPException(status_code=403, detail="Only the customer-data uploaders (head office) can load scheme data — ask an admin to add you")
    contents = await file.read()
    try:
        ws = load_workbook(io.BytesIO(contents), read_only=True).worksheets[0]
        first = [_hdr(c) for c in next(ws.iter_rows(values_only=True))]
        pos_headers, _ = _locate_header(ws.iter_rows(values_only=True))
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="Could not read the Excel file")
    if pos_headers:
        return await import_pos_report(contents, file.filename or "report.xlsx", uploaded_by, preview=preview)
    if not {"employee id", "invoice number"}.issubset(set(first)):
        raise HTTPException(status_code=400, detail="This is not the POS Installment Report (expected columns: Customer, Scheme Name, Sale Person, Inst. Amt., Invoice No., Status, Branch Name…) nor the legacy template (employee_id, invoice_number…)")
    if preview:   # the old employee template has no paid dates — nothing to check, it is saved as is
        return {"success": True, "preview": True, "legacy_template": True}
    from routes.schemes import upload_scheme_incentives
    file.file.seek(0)
    res = await upload_scheme_incentives(file, uploaded_by)
    if not (res.get("total_processed") or 0):
        raise HTTPException(status_code=400, detail="No rows imported — every row needs employee_id and invoice_number" + (f" ({res['errors'][0]})" if res.get("errors") else ""))
    return res


@router.get("/scheme-enrolments/batches")
async def list_batches(request: Request, employee_id: str = Query(...), limit: int = Query(12, ge=1, le=100)):
    if not _is_management(current_actor(request)):
        raise HTTPException(status_code=403, detail="Not permitted")
    rows = await db[BATCHES].find({}, {"_id": 0}).sort("uploaded_at", -1).to_list(limit)
    for r in rows:
        if isinstance(r.get("uploaded_at"), datetime):
            r["uploaded_at"] = r["uploaded_at"].isoformat()
        if not r.get("filtered_export") and {str(k).upper() for k in (r.get("by_status") or {}).keys()} == {"OVERDUE"}:
            r["filtered_export"] = True  # pt.486 — history rows uploaded before the guard existed
    return {"batches": rows}


# ───────────────────────────── pt.449 · deleting uploads ─────────────────────────────
TRASH = "scheme_trash"


async def _uploader(request: Request) -> dict:
    from helpers.customer_access import can_upload_customer_data
    u = await _actor(str(current_actor(request).get("employee_id") or ""))
    if not await can_upload_customer_data(u):
        raise HTTPException(status_code=403, detail="Only the customer-data uploaders (head office) can delete scheme uploads")
    return u


async def _latest_batch_id() -> Optional[str]:
    last = await db[BATCHES].find_one({}, {"_id": 0, "batch_id": 1}, sort=[("uploaded_at", -1)])
    return (last or {}).get("batch_id")


async def _remove_orphans(deleted_batch_ids: List[str], actor: str, reason: str) -> int:
    """Customers whose most recent report is one of the deleted uploads (no later report had them) — copied to the trash, then removed."""
    remaining = {b["batch_id"] async for b in db[BATCHES].find({}, {"_id": 0, "batch_id": 1})}
    q = {"last_seen_batch_id": {"$in": deleted_batch_ids, "$nin": sorted(remaining)}}
    docs = await db[COL].find(q, {"_id": 0}).to_list(50000)
    if docs:
        now = _now()
        await db[TRASH].insert_many([{"kind": "scheme_customer", "doc": d, "deleted_by": actor, "deleted_at": now, "reason": reason} for d in docs])
        await db[COL].delete_many({"invoice_number": {"$in": [d["invoice_number"] for d in docs]}})
        await db.scheme_followups.delete_many({"invoice_number": {"$in": [d["invoice_number"] for d in docs]}})
    return len(docs)


@router.delete("/scheme-enrolments/batches/{batch_id}")
async def delete_batch(request: Request, batch_id: str, remove_customers: bool = Query(True), reason: Optional[str] = None):
    """Remove one upload from the history. With remove_customers, customers that no later report contains go too (trash copy).
    The current (latest) report's customers are never removed this way — use the wipe for a full restart."""
    u = await _uploader(request)
    b = await db[BATCHES].find_one({"batch_id": batch_id}, {"_id": 0})
    if not b:
        raise HTTPException(status_code=404, detail="Upload not found")
    is_latest = batch_id == await _latest_batch_id()
    await db[TRASH].insert_one({"kind": "upload_batch", "doc": b, "deleted_by": u.get("employee_id"), "deleted_at": _now(), "reason": (reason or "").strip()})
    await db[BATCHES].delete_one({"batch_id": batch_id})
    removed = 0
    if remove_customers and not is_latest:
        removed = await _remove_orphans([batch_id], str(u.get("employee_id")), f"upload {b.get('filename')} deleted")
    if removed:
        from routes.scheme_crm import refresh_crm
        await refresh_crm()
    return {"deleted": True, "batch_id": batch_id, "filename": b.get("filename"), "customers_removed": removed,
            "note": "This was the current report — its customers were kept (use Wipe everything to start again)." if is_latest and remove_customers else None}


class CleanIn(BaseModel):
    employee_id: str
    dry_run: bool = False


@router.post("/scheme-enrolments/batches/clean-repeats")
async def clean_repeat_batches(request: Request, body: CleanIn):
    """A repeat = an upload that added no customer and has an earlier upload of the same size on the same day (the same report
    loaded again). The first upload of a report and the latest upload always stay. Repeats carry no unique customers."""
    u = await _uploader(request)
    rows = await db[BATCHES].find({}, {"_id": 0, "batch_id": 1, "filename": 1, "uploaded_at": 1, "rows": 1, "added": 1}).sort("uploaded_at", 1).to_list(1000)
    latest = rows[-1]["batch_id"] if rows else None
    seen: Dict[tuple, str] = {}
    repeats: List[dict] = []
    for r in rows:
        ua = r.get("uploaded_at")
        day = ua.strftime("%Y-%m-%d") if isinstance(ua, datetime) else str(ua)[:10]
        key = (day, int(r.get("rows") or 0))
        if key in seen and int(r.get("added") or 0) == 0 and r["batch_id"] != latest:
            repeats.append({**r, "uploaded_at": ua.isoformat() if isinstance(ua, datetime) else ua, "first": seen[key]})
        else:
            seen.setdefault(key, r["batch_id"])
    if not body.dry_run and repeats:
        ids = [r["batch_id"] for r in repeats]
        docs = await db[BATCHES].find({"batch_id": {"$in": ids}}, {"_id": 0}).to_list(1000)
        await db[TRASH].insert_many([{"kind": "upload_batch", "doc": d, "deleted_by": u.get("employee_id"), "deleted_at": _now(), "reason": "repeat upload"} for d in docs])
        await db[BATCHES].delete_many({"batch_id": {"$in": ids}})
        # rows whose last report was a repeat really belong to the first upload of that report
        for r in repeats:
            await db[COL].update_many({"last_seen_batch_id": r["batch_id"]}, {"$set": {"last_seen_batch_id": r["first"]}})
    return {"repeats": repeats, "removed": 0 if body.dry_run else len(repeats), "dry_run": body.dry_run, "remaining": len(rows) - (0 if body.dry_run else len(repeats))}


class WipeIn(BaseModel):
    employee_id: str
    confirm: str = ""


@router.post("/scheme-enrolments/wipe")
async def wipe_scheme_data(request: Request, body: WipeIn):
    """Owner / admin only, confirm="WIPE": every upload, every scheme customer, follow-up note and trend snapshot is removed
    (copies in scheme_trash). Staff payout runs are kept. Upload the latest POS report once afterwards."""
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586
    me = current_actor(request)
    actor = await _actor(str(me.get("employee_id") or ""))
    if not (actor.get("is_admin") or str(actor.get("employee_id")) in ("007", "superadmin") or (actor.get("role") or "").lower() in ("superadmin", "coo")):
        raise HTTPException(status_code=403, detail="Only the owner / admin can wipe the scheme data")
    if (body.confirm or "").strip().upper() != "WIPE":
        raise HTTPException(status_code=400, detail="Type WIPE to confirm")
    now = _now()
    counts = {}
    for col, kind in ((COL, "scheme_customer"), (BATCHES, "upload_batch"), ("scheme_followups", "followup"), ("scheme_trend_snapshots", "trend_snapshot")):
        docs = await db[col].find({}, {"_id": 0}).to_list(100000)
        if docs:
            for i in range(0, len(docs), 2000):
                await db[TRASH].insert_many([{"kind": kind, "doc": d, "deleted_by": actor.get("employee_id"), "deleted_at": now, "reason": "wipe"} for d in docs[i:i + 2000]])
            await db[col].delete_many({})
        counts[col] = len(docs)
    from routes.scheme_crm import refresh_crm
    await refresh_crm()
    return {"wiped": True, "counts": counts, "by": actor.get("employee_id"), "at": now.isoformat()}


# ───────────────────────────── targets vs actuals ─────────────────────────────
async def _scheme_targets_for(year: int, month: int) -> Dict[str, dict]:
    """Canonical UPPER name → {amount, employee_id, branch} (most-recently-updated row wins)."""
    from helpers.salesperson_match import target_canon_keys
    rows = await db[EMP_TARGETS_COL].find({"year": year, "month": month, "scheme_target_amount": {"$gt": 0}}, {"_id": 0}).to_list(None)
    if not rows:
        return {}
    keys = await target_canon_keys(db, rows)
    out: Dict[str, dict] = {}
    for r, k in zip(rows, keys):
        k = (k or r.get("employee_name") or "").upper()
        prev = out.get(k)
        ua = str(r.get("updated_at") or "")
        if not prev or ua >= prev["_ua"]:
            out[k] = {"amount": float(r.get("scheme_target_amount") or 0), "employee_id": r.get("employee_id") or "", "branch": normalize_branch(r.get("branch") or ""), "_ua": ua}
    return out


async def _enrolments(start: str, end: str) -> List[dict]:
    return await db[COL].find({"invoice_date": {"$gte": start, "$lt": end}},
                              {"_id": 0, "invoice_number": 1, "employee_id": 1, "employee_name": 1, "sales_person_raw": 1, "store_branch": 1,
                               "scheme_type": 1, "first_installment_amount": 1, "pos_status": 1, "scheme_status": 1, "customer_name": 1,
                               "invoice_date": 1, "next_payment_date": 1, "installments_paid": 1, "installments_total": 1, "paid_amount": 1,
                               "redemption_on": 1, "total_scheme_value": 1}).to_list(None)


def _counted(e: dict) -> bool:
    return (e.get("pos_status") or e.get("scheme_status") or "").strip().upper() not in NOT_COUNTED


async def scheme_actuals_between(start_iso: str, end_iso: str) -> dict:
    """pt.389 — new-scheme AED (Σ Inst. Amt. of counted enrolments joined start..end inclusive) keyed three ways so the
    Sales-dashboard Target-vs-Actual and the PDF can attach it to a seller (employee_id / canonical name) or a store."""
    out = {"by_eid": {}, "by_name": {}, "by_branch": {}, "total": {"actual": 0.0, "count": 0}}

    def add(bucket: dict, key: str, amt: float):
        if not key:
            return
        r = bucket.setdefault(key, {"actual": 0.0, "count": 0})
        r["actual"] = round(r["actual"] + amt, 2)
        r["count"] += 1

    async for e in db[COL].find({"source": "pos_report", "invoice_date": {"$gte": start_iso, "$lte": end_iso}},
                                {"_id": 0, "employee_id": 1, "employee_name": 1, "sales_person_raw": 1, "store_branch": 1, "first_installment_amount": 1, "pos_status": 1, "scheme_status": 1}):
        if not _counted(e):
            continue
        amt = float(e.get("first_installment_amount") or 0)
        add(out["by_eid"], str(e.get("employee_id") or ""), amt)
        add(out["by_name"], normalize_person_name(e.get("employee_name") or e.get("sales_person_raw") or ""), amt)
        add(out["by_branch"], normalize_branch(e.get("store_branch") or ""), amt)
        out["total"]["actual"] = round(out["total"]["actual"] + amt, 2)
        out["total"]["count"] += 1
    return out


async def _home_branches(names: List[str], eids: List[str]) -> Dict[str, str]:
    q = {"$or": [{"employee_id": {"$in": [e for e in eids if e]}}, {"name": {"$in": names}}]} if (names or eids) else {"employee_id": {"$in": []}}
    out: Dict[str, str] = {}
    async for u in db.users.find(q, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1, "branch": 1}):
        b = normalize_branch(u.get("branch_id") or u.get("branch") or "")
        if b:
            out[str(u.get("employee_id") or "")] = b
            out[(u.get("name") or "").strip().upper()] = b
    return out


async def build_month(year: int, month: int, caller: Optional[str], with_suggestions: bool = True) -> dict:
    start, end = _month_bounds(year, month)
    allowed = await get_user_allowed_branches(db, caller) if caller else None
    allowed_norm = None if allowed is None else {normalize_branch(b) for b in allowed}
    targets = await _scheme_targets_for(year, month)
    enrol = await _enrolments(start, end)
    py, pm = (year - 1, 10) if month <= 3 else (year, month - 3)
    hist = await _enrolments(_month_bounds(py, pm)[0], start) if with_suggestions else []

    rows: Dict[str, dict] = {}

    def row_for(name: str, eid: str) -> dict:
        key = normalize_person_name(name)
        r = rows.get(key)
        if not r:
            r = rows[key] = {"name": key, "employee_id": eid or "", "branch": "", "target": 0.0, "actual": 0.0, "count": 0, "pending_count": 0,
                             "withdrawn_count": 0, "closed_count": 0, "by_type": {}, "enrolments": [], "suggested": 0.0}
        if eid and not r["employee_id"]:
            r["employee_id"] = eid
        return r

    for k, t in targets.items():
        r = row_for(k, t["employee_id"])
        r["target"] = t["amount"]
        if t["branch"]:
            r["branch"] = t["branch"]
    for e in enrol:
        r = row_for(e.get("employee_name") or e.get("sales_person_raw") or "", e.get("employee_id") or "")
        st = (e.get("pos_status") or "").strip().upper()
        if not r["branch"] and e.get("store_branch"):
            r["branch"] = e["store_branch"]
        r["enrolments"].append({"invoice_number": e["invoice_number"], "customer": e.get("customer_name"), "scheme_type": e.get("scheme_type"),
                                "inst_amount": e.get("first_installment_amount") or 0, "joined": e.get("invoice_date"), "status": e.get("pos_status"),
                                "next_payment_date": e.get("next_payment_date"), "paid": f"{e.get('installments_paid') or 0}/{e.get('installments_total') or '—'}",
                                "counted": _counted(e)})
        if st == "PENDING":
            r["pending_count"] += 1
            continue
        if st in NOT_COUNTED:
            r["closed_count" if st == "FUND TRANSFER" else "withdrawn_count"] += 1
            continue
        amt = float(e.get("first_installment_amount") or 0)
        r["actual"] = round(r["actual"] + amt, 2)
        r["count"] += 1
        bt = r["by_type"].setdefault(e.get("scheme_type") or "OTHER", {"count": 0, "amount": 0.0})
        bt["count"] += 1
        bt["amount"] = round(bt["amount"] + amt, 2)
    # pt.381 — suggestion = trailing average of the previous 3 months; a partial latest month is projected to a full month
    hist_by_month: Dict[str, Dict[str, float]] = {}
    last_join: Dict[str, str] = {}
    for e in hist:
        if not _counted(e):
            continue
        k = normalize_person_name(e.get("employee_name") or e.get("sales_person_raw"))
        ym = (e.get("invoice_date") or "")[:7]
        hist_by_month.setdefault(k, {})[ym] = hist_by_month.setdefault(k, {}).get(ym, 0) + float(e.get("first_installment_amount") or 0)
        if (e.get("invoice_date") or "") > last_join.get(ym, ""):
            last_join[ym] = e.get("invoice_date") or ""
    import calendar
    for k, months in hist_by_month.items():
        vals = []
        for ym, amt in months.items():
            try:
                y_, m_ = int(ym[:4]), int(ym[5:7])
                dim = calendar.monthrange(y_, m_)[1]
                lj = last_join.get(ym) or ""
                elapsed = int(lj[8:10]) if lj else dim
                if ym == max(months) and elapsed < dim - 2:
                    amt = amt * dim / max(elapsed, 1)
            except ValueError:
                pass
            vals.append(amt)
        if vals:
            rows.setdefault(k, row_for(k, ""))["suggested"] = round(sum(vals) / len(vals) / 100) * 100

    homes = await _home_branches([r["name"] for r in rows.values()], [r["employee_id"] for r in rows.values()])
    out_rows = []
    for r in rows.values():
        r["branch"] = homes.get(r["employee_id"]) or homes.get(r["name"]) or r["branch"] or ""
        if allowed_norm is not None and normalize_branch(r["branch"]) not in allowed_norm:
            continue
        r["pct"] = round(r["actual"] / r["target"] * 100, 1) if r["target"] > 0 else None
        r["gap"] = round(r["actual"] - r["target"], 2) if r["target"] > 0 else 0.0
        r["status"] = "no_target" if r["target"] <= 0 else "hit" if r["pct"] >= 95 else "nearly" if r["pct"] >= 70 else "missed"
        r["unlinked"] = not r["employee_id"]
        r["enrolments"].sort(key=lambda x: (x.get("joined") or ""), reverse=True)
        out_rows.append(r)
    out_rows.sort(key=lambda x: (x["pct"] if x["pct"] is not None else -1, x["actual"]), reverse=True)

    branches: Dict[str, dict] = {}
    for r in out_rows:
        b = branches.setdefault(r["branch"] or "—", {"branch": r["branch"] or "—", "target": 0.0, "actual": 0.0, "count": 0, "pending_count": 0, "withdrawn_count": 0, "closed_count": 0, "people": 0, "with_target": 0})
        b["target"] = round(b["target"] + r["target"], 2)
        b["actual"] = round(b["actual"] + r["actual"], 2)
        b["count"] += r["count"]
        b["pending_count"] += r["pending_count"]
        b["withdrawn_count"] += r["withdrawn_count"]
        b["closed_count"] += r["closed_count"]
        b["people"] += 1
        if r["target"] > 0:
            b["with_target"] += 1
            b["actual_with_target"] = round(b.get("actual_with_target", 0.0) + r["actual"], 2)
    for b in branches.values():
        # achievement % compares only people who HAVE a target (else 2 targets vs 57 people's actuals reads 600 %)
        b["pct"] = round(b.get("actual_with_target", 0.0) / b["target"] * 100, 1) if b["target"] > 0 else None
    tot = {"target": round(sum(r["target"] for r in out_rows), 2), "actual": round(sum(r["actual"] for r in out_rows), 2),
           "count": sum(r["count"] for r in out_rows), "pending_count": sum(r["pending_count"] for r in out_rows),
           "withdrawn_count": sum(r["withdrawn_count"] for r in out_rows), "closed_count": sum(r["closed_count"] for r in out_rows), "people": len(out_rows),
           "hit": sum(1 for r in out_rows if r["status"] == "hit"), "nearly": sum(1 for r in out_rows if r["status"] == "nearly"),
           "missed": sum(1 for r in out_rows if r["status"] == "missed"), "no_target": sum(1 for r in out_rows if r["status"] == "no_target")}
    tot["with_target"] = sum(1 for r in out_rows if r["target"] > 0)
    tot["actual_with_target"] = round(sum(r["actual"] for r in out_rows if r["target"] > 0), 2)
    tot["pct"] = round(tot["actual_with_target"] / tot["target"] * 100, 1) if tot["target"] > 0 else None
    by_type: Dict[str, dict] = {}
    for r in out_rows:
        for t, v in r["by_type"].items():
            bt = by_type.setdefault(t, {"count": 0, "amount": 0.0})
            bt["count"] += v["count"]
            bt["amount"] = round(bt["amount"] + v["amount"], 2)
    last = await db[BATCHES].find_one({}, {"_id": 0, "uploaded_at": 1, "report_as_of": 1, "rows": 1, "filename": 1, "uploaded_by": 1, "filtered_export": 1, "by_status": 1}, sort=[("uploaded_at", -1)])
    if last and isinstance(last.get("uploaded_at"), datetime):
        last["uploaded_at"] = last["uploaded_at"].isoformat()
    if last:
        # pt.486 — an upload history whose latest report is the Overdue-only list (or whose rows are all Overdue) cannot
        # show new / active schemes: flag it so Performance Review and the Scheme pages say why the actuals read 0
        _bs = {str(k).upper() for k in (last.pop("by_status", None) or {}).keys()}
        last["filtered_export"] = bool(last.get("filtered_export")) or (_bs == {"OVERDUE"})
        if last["filtered_export"]:
            last["warning"] = (f"The last Installment Report ({last.get('filename') or 'POS export'}) contains ONLY overdue customers — new and active "
                               "schemes are missing, so actuals and 'joined' counts are incomplete. Upload the full Installment Report (all statuses).")
    unlinked = sorted({r["name"] for r in out_rows if r["unlinked"] and (r["count"] or r["pending_count"])})
    return {"year": year, "month": month, "rows": out_rows, "branches": sorted(branches.values(), key=lambda b: -b["actual"]), "totals": tot,
            "by_type": by_type, "last_upload": last, "unlinked_sellers": unlinked, "basis": "Sum of Inst. Amt. of schemes joined in the month (Pending / Fund Withdraw / Fund Transfer not counted — a scheme closed before 3 or 6 months is deducted from the seller's incentive instead)"}


MANAGEMENT_ROLES = {"superadmin", "hr", "coo", "chairman", "md", "director", "zonal_director", "cluster_director", "manager", "admin", "ceo"}


def _is_management(u: dict) -> bool:
    return bool(u) and ((u.get("role") or "").lower() in MANAGEMENT_ROLES or u.get("is_admin") is True)


@router.get("/scheme-targets/month")
async def scheme_month(request: Request, year: int = Query(...), month: int = Query(..., ge=1, le=12), employee_id: Optional[str] = Query(None), with_enrolments: bool = Query(False)):
    """Scoped to the TOKEN user: management sees their allowed branches; a salesperson sees only their own row."""
    me = current_actor(request)
    my_id = str(me.get("employee_id") or "")
    if not _is_management(me):
        data = await build_month(year, month, None)
        data["rows"] = [r for r in data["rows"] if r["employee_id"] == my_id]
        data["branches"], data["unlinked_sellers"] = [], []
        data["totals"] = {k: (v if k in ("target", "actual", "count", "pending_count", "withdrawn_count", "closed_count") else None) for k, v in data["totals"].items()}
        for k in data["totals"]:
            if k in ("target", "actual", "count", "pending_count", "withdrawn_count", "closed_count"):
                data["totals"][k] = round(sum(r[k] for r in data["rows"]), 2) if data["rows"] else 0
    else:
        data = await build_month(year, month, employee_id or my_id)
    if not with_enrolments:
        for r in data["rows"]:
            r.pop("enrolments", None)
    return data


@router.get("/scheme-targets/my")
@cached("sales", 300)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def scheme_my(employee_id: str = Query(...), year: int = Query(...), month: int = Query(..., ge=1, le=12)):
    u = await db.users.find_one({"employee_id": employee_id}, {"_id": 0, "name": 1, "employee_id": 1})
    if not u:
        raise HTTPException(status_code=404, detail="Unknown employee")
    data = await build_month(year, month, None, with_suggestions=False)
    me = next((r for r in data["rows"] if r["employee_id"] == employee_id), None) or next((r for r in data["rows"] if r["name"] == (u.get("name") or "").strip().upper()), None)
    overdue = await overdue_rows(employee_id=employee_id)
    return {"year": year, "month": month, "name": u.get("name"), "row": me, "overdue": overdue, "payout": await my_payout_line(employee_id), "last_upload": data["last_upload"], "basis": data["basis"]}


async def my_payout_line(employee_id: str) -> Optional[dict]:
    """The seller's latest Monday-sheet line — a negative carry means a deduction is still being recovered from coming weeks."""
    run = await db.scheme_payout_runs.find_one({"lines.employee_id": employee_id}, {"_id": 0, "week_start": 1, "week_end": 1, "status": 1, "lines.$": 1}, sort=[("week_start", -1)])
    if not run or not run.get("lines"):
        return None
    ln = run["lines"][0]
    return {"week_start": run["week_start"], "week_end": run["week_end"], "sheet_status": run.get("status"), "gross": ln.get("gross", 0), "deductions": ln.get("deductions", 0),
            "carry_in": ln.get("carry_in", 0), "payable": ln.get("payable", 0), "carry_out": ln.get("carry_out", 0), "paid": bool(ln.get("paid")),
            "new_schemes": len(ln.get("new") or []), "clawbacks": len(ln.get("clawbacks") or [])}


# ───────────────────────────── overdue instalments ─────────────────────────────
async def overdue_rows(grace_days: int = OVERDUE_GRACE_DAYS, employee_id: Optional[str] = None, branches: Optional[set] = None) -> List[dict]:
    today = _today_uae()
    cutoff = (today - timedelta(days=grace_days)).isoformat()
    out = []
    q: dict = {"source": "pos_report", "pos_status": {"$regex": "^(active|overdue)$", "$options": "i"}, "next_payment_date": {"$ne": None, "$lt": cutoff}}
    if employee_id is not None:
        q["employee_id"] = employee_id
    if branches is not None:
        q["store_branch"] = {"$in": sorted(branches)}
    async for e in db[COL].find(q,
                                {"_id": 0, "invoice_number": 1, "employee_id": 1, "employee_name": 1, "store_branch": 1, "customer_name": 1, "mobile": 1,
                                 "scheme_type": 1, "first_installment_amount": 1, "next_payment_date": 1, "last_installment_date": 1,
                                 "installments_paid": 1, "installments_total": 1, "last_seen_at": 1, "balance_amount": 1}):
        due = datetime.strptime(e["next_payment_date"], "%Y-%m-%d").date()
        days = (today - due).days
        seen = e.get("last_seen_at")
        out.append({**e, "days_overdue": days, "months_missed": days // 30 + 1,
                    "report_age_days": (today - (seen + timedelta(hours=4)).date()).days if isinstance(seen, datetime) else None})
    out.sort(key=lambda x: -x["days_overdue"])
    for o in out:
        o.pop("last_seen_at", None)
    return out


@router.get("/scheme-enrolments/overdue")
async def list_overdue(employee_id: str = Query(...), mine: bool = Query(False)):
    u = await _actor(employee_id)
    if mine or not (u and ((u.get("role") or "").lower() in UPLOAD_ROLES or u.get("is_admin"))):
        rows = await overdue_rows(employee_id=employee_id)
    else:
        allowed = await get_user_allowed_branches(db, employee_id)
        rows = await overdue_rows(branches=None if allowed is None else {normalize_branch(b) for b in allowed})
    by_seller: Dict[str, dict] = {}
    for r in rows:
        s = by_seller.setdefault(r.get("employee_name") or "—", {"name": r.get("employee_name") or "—", "employee_id": r.get("employee_id") or "", "branch": r.get("store_branch"), "customers": 0, "amount_due": 0.0, "max_months": 0})
        s["customers"] += 1
        s["amount_due"] = round(s["amount_due"] + float(r.get("first_installment_amount") or 0), 2)
        s["max_months"] = max(s["max_months"], r["months_missed"])
    return {"today": _today_uae().isoformat(), "grace_days": OVERDUE_GRACE_DAYS, "rows": rows, "by_seller": sorted(by_seller.values(), key=lambda s: -s["amount_due"]),
            "three_months_plus": sum(1 for r in rows if r["months_missed"] >= 3)}


async def run_overdue_reminders(dry_run: bool = False, requested_by: str = "scheduler") -> dict:
    """One WhatsApp + in-app note per salesperson listing their overdue scheme customers (max once per REMIND_EVERY_DAYS per enrolment)."""
    from routes.whatsapp_service import send_whatsapp_text
    rows = await overdue_rows()
    since = _now() - timedelta(days=REMIND_EVERY_DAYS)
    recent = {r["invoice_number"] async for r in db[REMIND_LOG].find({"at": {"$gte": since}}, {"_id": 0, "invoice_number": 1})}
    todo = [r for r in rows if r["invoice_number"] not in recent and r.get("employee_id")]
    by_emp: Dict[str, List[dict]] = {}
    for r in todo:
        by_emp.setdefault(r["employee_id"], []).append(r)
    users = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": list(by_emp)}}, {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "is_active": 1})}
    sent = []
    for eid, items in by_emp.items():
        u = users.get(eid)
        if not u or u.get("is_active") is False:
            continue
        items.sort(key=lambda x: -x["days_overdue"])
        total = round(sum(float(i.get("first_installment_amount") or 0) for i in items), 2)
        parts = [f"{i['customer_name']} (AED {float(i.get('first_installment_amount') or 0):,.0f}, due {_ddmm(i['next_payment_date'])}, {i['months_missed']} mo)" for i in items[:6]]
        more = f" +{len(items) - 6} more" if len(items) > 6 else ""
        head = f"⏰ Scheme instalments overdue · {len(items)} customer{'s' if len(items) != 1 else ''} · AED {total:,.0f}"
        wa = f"{head} | {'; '.join(parts)}{more} | Please follow up — as per the latest instalment report. Unpaid 3 months affects your scheme incentive."
        row = {"employee_id": eid, "name": u.get("name"), "customers": len(items), "amount": total, "whatsapp": None}
        if not dry_run:
            mobile = normalize_phone_intl(u.get("official_mobile") or u.get("mobile_number") or u.get("personal_mobile"))
            if mobile:
                try:
                    r = await send_whatsapp_text(mobile, wa, context={"module": "routes.scheme_targets", "kind": "scheme_overdue", "employee_id": eid})
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["whatsapp"] = "no mobile"
            await create_bulk_notifications([eid], head, "; ".join(parts) + more, "scheme_overdue", reference_type="scheme_overdue", reference_id=eid)
            await db[REMIND_LOG].insert_many([{"log_id": str(uuid.uuid4()), "invoice_number": i["invoice_number"], "employee_id": eid, "at": _now(), "by": requested_by,
                                               "days_overdue": i["days_overdue"], "months_missed": i["months_missed"]} for i in items])
        sent.append(row)
    res = {"at": _now().isoformat(), "dry_run": dry_run, "overdue_total": len(rows), "reminded_people": len(sent), "reminded_enrolments": len(todo),
           "skipped_recent": len(rows) - len(todo), "people": sent, "by": requested_by}
    if not dry_run:
        await db.settings.update_one({"setting_type": "scheme_overdue_last_run"}, {"$set": {"setting_type": "scheme_overdue_last_run", "run": res}}, upsert=True)
    return res


@router.post("/scheme-enrolments/remind-overdue")
async def remind_overdue(employee_id: str = Query(...), dry_run: bool = Query(False)):
    u = await _actor(employee_id)
    if not _can_upload(u):
        raise HTTPException(status_code=403, detail="Not permitted")
    return await run_overdue_reminders(dry_run=dry_run, requested_by=employee_id)


@router.get("/scheme-enrolments/remind-overdue/status")
async def remind_overdue_status(employee_id: str = Query(...)):
    doc = await db.settings.find_one({"setting_type": "scheme_overdue_last_run"}, {"_id": 0, "run": 1})
    return {"last_run": (doc or {}).get("run"), "every_days": REMIND_EVERY_DAYS, "grace_days": OVERDUE_GRACE_DAYS}


_CRON_SEEN: Dict[str, float] = {}


@cron_router.post("/scheme-overdue-reminders")
async def cron_scheme_overdue(request: Request, background: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    secret = os.environ.get("WEBHOOK_CRON_SECRET") or ""
    auth = request.headers.get("authorization") or ""
    token = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    run_id = "scheme-overdue:" + (request.headers.get("x-webhook-id") or _now().strftime("%Y%m%dT%H%M"))
    now = _now().timestamp()
    for k in [k for k, v in _CRON_SEEN.items() if now - v > 86400]:
        _CRON_SEEN.pop(k, None)
    if run_id in _CRON_SEEN:
        return JSONResponse({"accepted": True, "duplicate": True, "run_id": run_id}, status_code=202)
    _CRON_SEEN[run_id] = now

    async def work():
        try:
            res = await run_overdue_reminders()
            logger.info("[scheme-overdue] %s → %s people", run_id, res.get("reminded_people"))
        except Exception as e:  # noqa: BLE001
            logger.error("[scheme-overdue] %s failed: %s", run_id, e)

    background.add_task(work)
    return JSONResponse({"accepted": True, "run_id": run_id}, status_code=202)
