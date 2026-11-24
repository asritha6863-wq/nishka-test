"""
Excel Upload routes for JewelStep Sales Analysis data.
Parses Gold and Diamond/Stone Excel exports, saves invoice-level data to DB,
supports monthly accumulation with deduplication, and provides date-range queries.
"""
from fastapi import APIRouter, HTTPException, UploadFile, File, Query, Form, Request
from pydantic import BaseModel
from helpers.audit import log_audit
from typing import Optional, List
from datetime import datetime, timezone, timedelta, date
import uuid
import asyncio
import json
import logging
import io
import os
import re
import time
import hashlib
import csv
from fastapi.responses import Response

from database import db
from helpers.gp_expr import GUARDED_RAW_GP_EXPR, SAFE_GP_EXPR, SILVER_GUARD_EXEMPT, get_gp_plausible_ratio, get_gp_whitelist
from routes.sales_dashboard.core import normalize_gold_article_type, GOLD_COINBAR_REGEX_STR, SILVER_TYPES
from helpers import column_inference as ci

router = APIRouter(prefix="/api/excel-upload", tags=["Excel Upload"])
logger = logging.getLogger(__name__)

SALES_COLLECTION = "sales_invoices"
UPLOAD_HISTORY = "excel_uploads"


def _invalidate_dashboard_cache():
    """pt.251 — drop the (possibly keep-warm) dashboard cache after sales rows change."""
    try:
        from routes.sales_dashboard.dashboard import invalidate_dashboard_cache
        invalidate_dashboard_cache()
    except Exception:
        pass


def _portal_fix_link(batch_id: str) -> str:
    base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    return f"{base}/api/portal?page=sales-analysis&fix_batch={batch_id}"


async def _notify_unassigned_rows(batch_id: str, file_name: str, created_by: str, count: int, new_rows: list) -> None:
    """pt.252 — after an upload that saved UNASSIGNED rows: in-app + WhatsApp to the
    uploader and the Finance HOD with a deep link that opens the Fix modal."""
    try:
        from helpers.notifications import create_notification
        from helpers.email_settings import normalize_phone_intl
        from helpers.org import get_department_head
        from routes.whatsapp_service import send_whatsapp_text
        ua_rows = [r for r in new_rows if (r.get("sales_person") or "") == "UNASSIGNED"]
        net = round(sum(float(r.get("net_amount") or 0) for r in ua_rows), 2)
        branches = sorted({r.get("branch") or "?" for r in ua_rows})
        invoices = sorted({r.get("invoice_no") for r in ua_rows if r.get("invoice_no")})
        link = _portal_fix_link(batch_id)
        recipients = []
        if created_by and created_by.upper() not in ("SYSTEM",):
            recipients.append(created_by)
        hod = await get_department_head("FINANCE & ACCOUNTS")
        if hod and hod not in recipients:
            recipients.append(hod)
        title = f"{count} sale row{'s' if count != 1 else ''} saved with no salesperson"
        msg = (f"{file_name}: {count} row{'s' if count != 1 else ''} (AED {net:,.2f}, {len(invoices)} invoice{'s' if len(invoices) != 1 else ''}, "
               f"{', '.join(branches)}) had a blank Sales Person and are credited to nobody. Fix: {link}")
        wa = []
        mail = []
        from helpers.security_alerts import login_alert_email
        for rid in recipients:
            await create_notification(title=title, message=msg, notification_type="sales_unassigned_rows",
                                      recipient_employee_id=rid, reference_type="upload", reference_id=batch_id)
            u = await db.users.find_one({"employee_id": rid}, {"_id": 0, "mobile_number": 1, "name": 1, "work_email": 1, "email": 1, "personal_email": 1})
            phone = normalize_phone_intl((u or {}).get("mobile_number"))
            if phone:
                res = await send_whatsapp_text(phone, f"Nishka One: {title}. {msg}")
                wa.append({"employee_id": rid, "status": "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])})
            else:
                wa.append({"employee_id": rid, "status": "no mobile"})
            addr, _k = login_alert_email(u or {})
            if addr:
                mail.append(addr)
        # pt.253 — e-mail too (official address first, else personal)
        email_status = "no email"
        if mail:
            try:
                from routes.email_service import send_email
                inv_txt = ", ".join(invoices[:10]) + ("…" if len(invoices) > 10 else "")
                html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937;max-width:560px'><h2 style='color:#B45309;margin:0 0 8px'>{title}</h2>"
                        f"<p><b>{file_name}</b>: {count} row{'s' if count != 1 else ''} worth <b>AED {net:,.2f}</b> across {len(invoices)} invoice{'s' if len(invoices) != 1 else ''} "
                        f"({', '.join(branches)}) had a blank Sales Person and are credited to nobody.</p>"
                        f"<p style='color:#6B7280;font-size:13px'>Invoices: {inv_txt}</p>"
                        f"<p><a href='{link}' style='background:#B45309;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;font-weight:700;display:inline-block'>Fix now in the Admin Portal</a></p>"
                        f"<p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One after the upload.</p></div>")
                res = await send_email(sorted(set(mail)), f"[Nishka One] {title} — {file_name}", html)
                email_status = "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])
            except Exception as e:
                email_status = f"failed: {e}"[:80]
        await db["security_events"].insert_one({"type": "unassigned_rows_alert", "batch_id": batch_id, "file_name": file_name, "count": count,
                                                "net": net, "recipients": recipients, "whatsapp": wa, "email": {"to": sorted(set(mail)), "status": email_status},
                                                "at": datetime.now(timezone.utc).isoformat()})
        logger.info(f"[unassigned-alert] batch {batch_id}: {count} rows → {recipients} wa={wa} email={email_status}")
    except Exception as e:
        logger.warning(f"[unassigned-alert] failed: {e}")


async def _notify_stone_anomalies(batch_id: str, file_name: str, created_by: str, new_rows: list) -> None:
    """pt.265 — rows that collected a STONE charge but have NO stone weight
    (gross = net) → e-mail + in-app to Finance HOD, the COO and the uploader so
    the item gets corrected in Jewelsteps the same day."""
    try:
        from helpers.notifications import create_notification
        from helpers.org import get_department_head
        from helpers.security_alerts import login_alert_email
        from routes.email_service import send_email
        from routes.zero_cost_sales import _has_stone
        bad = [r for r in new_rows if (r.get("stone_collected") or 0) > 0 and not _has_stone(r)]
        if not bad:
            return
        charge = round(sum(float(r.get("stone_collected") or 0) for r in bad), 2)
        branches = sorted({r.get("branch") or "?" for r in bad})
        base = (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
        link = f"{base}/api/portal?page=sales-analysis"
        recipients = []
        for rid in ((created_by if created_by and created_by.upper() != "SYSTEM" else None), await get_department_head("FINANCE & ACCOUNTS"), "007"):
            if rid and rid not in recipients:
                recipients.append(rid)
        title = f"{len(bad)} stone charge{'s' if len(bad) != 1 else ''} without stone weight"
        msg = (f"{file_name}: {len(bad)} sale row{'s' if len(bad) != 1 else ''} ({', '.join(branches)}) collected a stone charge (AED {charge:,.2f}) "
               f"but gross = net, so the item has no stone weight — a stone cost cannot be recorded. Please correct the item in Jewelsteps. Review: {link}")
        mail = []
        for rid in recipients:
            await create_notification(title=title, message=msg, notification_type="sales_stone_anomaly",
                                      recipient_employee_id=rid, reference_type="upload", reference_id=batch_id)
            u = await db.users.find_one({"employee_id": rid}, {"_id": 0, "name": 1, "work_email": 1, "email": 1, "personal_email": 1})
            addr, _k = login_alert_email(u or {})
            if addr:
                mail.append(addr)
        trs = "".join(
            f"<tr style='background:{'#fff' if i % 2 else '#FAFAFA'}'><td style='padding:6px 8px'>{(r.get('date') or '')[8:10]}/{(r.get('date') or '')[5:7]}/{(r.get('date') or '')[0:4]}</td>"  # date-fmt-ok
            f"<td style='padding:6px 8px'>{r.get('branch') or ''}</td><td style='padding:6px 8px;font-family:monospace'>{r.get('invoice_no') or ''}</td>"
            f"<td style='padding:6px 8px'>{(r.get('product') or '')[:40]}</td><td style='padding:6px 8px;text-align:right'>{float(r.get('gross_wt') or 0):.3f}</td>"
            f"<td style='padding:6px 8px;text-align:right'>{float(r.get('net_wt') or 0):.3f}</td><td style='padding:6px 8px;text-align:right'><b>{float(r.get('stone_collected') or 0):,.2f}</b></td></tr>"
            for i, r in enumerate(bad[:40]))
        html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937;max-width:720px'><h2 style='color:#B45309;margin:0 0 8px'>{title}</h2>"
                f"<p><b>{file_name}</b> ({', '.join(branches)}): the rows below collected a <b>stone charge of AED {charge:,.2f}</b> in total, "
                f"but Gross weight = Net weight, i.e. the item has <b>no stone weight</b>. A stone cost cannot be recorded for them, so the charge is likely keyed "
                f"on the wrong item or field in Jewelsteps — please correct it today.</p>"
                f"<table style='border-collapse:collapse;font-size:12px;width:100%'><thead><tr style='background:#7A1E38;color:#fff'>"
                f"<th style='padding:6px 8px;text-align:left'>Date</th><th style='padding:6px 8px;text-align:left'>Branch</th><th style='padding:6px 8px;text-align:left'>Invoice</th>"
                f"<th style='padding:6px 8px;text-align:left'>Product</th><th style='padding:6px 8px'>Gross</th><th style='padding:6px 8px'>Net</th><th style='padding:6px 8px'>Stone charge</th></tr></thead>"
                f"<tbody>{trs}</tbody></table>{('<p style=' + chr(39) + 'color:#6B7280;font-size:12px' + chr(39) + '>+' + str(len(bad) - 40) + ' more rows in the Zero-Cost report.</p>') if len(bad) > 40 else ''}"
                f"<p><a href='{link}' style='background:#7A1E38;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;font-weight:700;display:inline-block'>Open the Zero-Cost report</a></p>"
                f"<p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One after the upload (batch {batch_id}).</p></div>")
        email_status = "no email"
        if mail:
            res = await send_email(sorted(set(mail)), f"[Nishka One] {title} — {file_name}", html)
            email_status = "sent" if res.get("success") else ("suppressed" if res.get("suppressed") else f"failed: {res.get('error', '')}"[:80])
        await db["security_events"].insert_one({"type": "stone_anomaly_alert", "batch_id": batch_id, "file_name": file_name, "count": len(bad),
                                                "charge": charge, "recipients": recipients, "email": {"to": sorted(set(mail)), "status": email_status},
                                                "invoices": sorted({r.get("invoice_no") for r in bad if r.get("invoice_no")})[:200],
                                                "at": datetime.now(timezone.utc).isoformat()})
        logger.info(f"[stone-anomaly] batch {batch_id}: {len(bad)} rows → {recipients} email={email_status}")
    except Exception as e:
        logger.warning(f"[stone-anomaly] failed: {e}")


# ============== HELPERS ==============

def normalize_sales_person(name: str) -> str:
    if not name:
        return ""
    name = name.strip()
    if name.upper().startswith("SP-"):
        name = name[3:].strip()
    return name.upper()


def detect_file_type(headers: list) -> str:
    header_set = set(h.lower().strip() for h in headers if h)
    if "diamond wt" in header_set or "diamond carat" in header_set or "gemstone wt" in header_set:
        return "diamond_stone"
    return "gold"


def parse_purity(purity_str, product_str=None) -> str:
    """Parse purity from dedicated Purity column, or fall back to Product name."""
    if purity_str:
        s = str(purity_str).upper().strip()
        if "24" in s:
            return "24K"
        if "22" in s:
            return "22K"
        if "18" in s:
            return "18K"
        if "14" in s:
            return "14K"
    # Fall back to product name
    if product_str:
        p = str(product_str).upper().strip()
        if "24 KARAT" in p or "24K" in p or "99.9" in p:
            return "24K"
        if "22 KARAT" in p or "22K" in p:
            return "22K"
        if "18 KARAT" in p or "18K" in p:
            return "18K"
        if "14 KARAT" in p or "14K" in p:
            return "14K"
        if "INGOT" in p:
            return "24K"
    return "OTHER"


# pt.228 — Silver line. A silver product name is a coin/bar/bullion when it
# matches this pattern (→ SCSB), else it's Silver Jewellery (→ SJW). Only used
# as a safety net for silver rows whose Article code is blank/unknown; coded
# rows (SJW/SCSB/SA) are classified directly in detect_article_type below.
_SILVER_COINBAR_RE = re.compile(r"COIN|INGOT|BULLION|BISCUIT|IDOL|BULK|\bBAR\b")


def parse_silver_purity(purity_str, product_str=None) -> str:
    """pt.228 — Silver purity buckets: 925 (sterling), 999 (fine), 45 (low-grade).
    Read from the dedicated Purity column, falling back to the product name."""
    s = str(purity_str or "").upper().strip()
    if s:
        if "92.5" in s or s in ("925", "92"):
            return "925"
        if "99.9" in s or "999" in s:
            return "999"
        if s.startswith("45"):
            return "45"
    p = str(product_str or "").upper()
    if "92.5" in p or "925 SILVER" in p:
        return "925"
    if "99.9" in p or "999 SILVER" in p:
        return "999"
    if "45 SILVER" in p or p.startswith("45 "):
        return "45"
    return "925"


def detect_article_type(article_str: str) -> str:
    if not article_str:
        return "OTHER"
    s = article_str.upper().strip()
    # pt.228 — Silver codes recognised BEFORE the gold OTHER→GJW fallback so
    # silver is never mislabeled as Gold Jewellery. SCSB = Silver Coins & Bars;
    # SJW & SA (silver anklets/accessories) → Silver Jewellery.
    if s == "SCSB" or s.startswith("SCSB") or s.startswith("SCS "):
        return "SCSB"
    if s == "SJW" or s.startswith("SJW") or s == "SA" or s.startswith("SA "):
        return "SJW"
    if "PTJW" in s or s.startswith("PT "):
        return "PTJW"
    if "UDJW" in s or s.startswith("UD "):
        return "UDJW"
    if "PRJW" in s or s.startswith("PR "):
        return "PRJW"
    if "DJW" in s or s.startswith("DMD ") or s.startswith("DIAMOND"):
        return "DJW"
    if "GCGB" in s or "GCG" in s:
        return "GCGB"
    if "GJW" in s:
        return "GJW"
    return "OTHER"


def is_sales_return(invoice_no: str) -> bool:
    if not invoice_no:
        return False
    s = str(invoice_no).upper().strip()
    return bool(re.search(r'(SR[-\s]|RETURN|SLRT|KARSR|MUSSR|SARSR|BARSR|HAMSR)', s))


def safe_float(val) -> float:
    if val is None:
        return 0.0
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def safe_int(val) -> int:
    if val is None:
        return 0
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return 0


def _to_ddmm(iso_date: Optional[str]) -> str:
    """Return the UAE-standard DD/MM/YYYY form of an ISO YYYY-MM-DD string.

    Defensive: empty / malformed input → empty string. Used by upload-response
    payloads so that any frontend (mobile, portal, curl) can render the
    UAE-format date without needing its own formatter.
    """
    if not iso_date or not isinstance(iso_date, str):
        return ""
    m = iso_date[:10]
    if len(m) != 10 or m[4] != "-" or m[7] != "-":
        return ""
    try:
        return f"{m[8:10]}/{m[5:7]}/{m[0:4]}"
    except Exception:
        return ""


def _compute_upload_diff(cur: dict, prev: Optional[dict]) -> dict:
    """pt.116 — "what changed vs the last upload" recap for finance.

    Compares the CURRENT upload's meta (branches / date_range / row counts)
    against the PREVIOUS upload of the SAME file_type. Pure function (no DB) so
    it's reused by both `/upload` (immediate recap) and `/history` (per-row,
    incl. historical rows). Returns a small serialisable dict.
    """
    from datetime import datetime as _dt

    cur_branches = set(b for b in (cur.get("branches") or []) if b)
    cur_dr = cur.get("date_range") or {}
    cur_from, cur_to = cur_dr.get("from"), cur_dr.get("to")
    cur_total = int(cur.get("total_rows") or 0)
    cur_new = int(cur.get("new_rows_inserted") or 0)
    cur_dup = int(cur.get("duplicates_skipped") or 0)

    if not prev:
        return {
            "is_first": True,
            "prev_file_name": None,
            "prev_created_at": None,
            "new_branches": sorted(cur_branches),
            "missing_branches": [],
            "date": {
                "from_ddmm": _to_ddmm(cur_from), "to_ddmm": _to_ddmm(cur_to),
                "prev_to_ddmm": "", "extends_days": None, "extends_new": False,
            },
            "rows": {
                "total_rows": cur_total, "new_rows_inserted": cur_new,
                "duplicates_skipped": cur_dup,
                "prev_total_rows": None, "total_rows_delta": None, "prev_new_rows": None,
            },
        }

    prev_branches = set(b for b in (prev.get("branches") or []) if b)
    prev_dr = prev.get("date_range") or {}
    prev_to = prev_dr.get("to")
    prev_total = prev.get("total_rows")
    prev_new = prev.get("new_rows_inserted")

    extends_days = None
    extends_new = False
    if cur_to and prev_to:
        try:
            ct = _dt.strptime(str(cur_to)[:10], "%Y-%m-%d")
            pt = _dt.strptime(str(prev_to)[:10], "%Y-%m-%d")
            extends_days = (ct - pt).days
            extends_new = extends_days > 0
        except Exception:
            pass

    return {
        "is_first": False,
        "prev_file_name": prev.get("file_name"),
        "prev_created_at": prev.get("created_at"),
        "new_branches": sorted(cur_branches - prev_branches),
        "missing_branches": sorted(prev_branches - cur_branches),
        "date": {
            "from_ddmm": _to_ddmm(cur_from), "to_ddmm": _to_ddmm(cur_to),
            "prev_to_ddmm": _to_ddmm(prev_to),
            "extends_days": extends_days, "extends_new": extends_new,
        },
        "rows": {
            "total_rows": cur_total, "new_rows_inserted": cur_new,
            "duplicates_skipped": cur_dup,
            "prev_total_rows": prev_total,
            "total_rows_delta": (cur_total - int(prev_total)) if prev_total is not None else None,
            "prev_new_rows": prev_new,
        },
    }



def parse_excel_date(val) -> str:
    """Parse date from Excel cell. Returns ISO date string YYYY-MM-DD or None."""
    from datetime import date as date_cls, timedelta

    if val is None:
        return None

    # Handle datetime objects
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")

    # Handle date objects (not datetime)
    if isinstance(val, date_cls):
        return val.strftime("%Y-%m-%d")

    # Handle Excel serial date numbers (e.g., 45292 = 2024-01-01)
    if isinstance(val, (int, float)):
        try:
            serial = int(val)
            if 1 < serial < 100000:
                excel_epoch = datetime(1899, 12, 30)
                result = excel_epoch + timedelta(days=serial)
                return result.strftime("%Y-%m-%d")
        except (ValueError, OverflowError):
            pass

    s = str(val).strip()
    if not s:
        return None

    # Try numeric string (Excel serial date as string)
    try:
        serial = int(float(s))
        if 1 < serial < 100000:
            excel_epoch = datetime(1899, 12, 30)
            result = excel_epoch + timedelta(days=serial)
            return result.strftime("%Y-%m-%d")
    except (ValueError, OverflowError):
        pass

    for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%Y", "%d %b %Y",
                "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S",
                "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%Y/%m/%d", "%Y.%m.%d",
                "%d.%m.%Y", "%b %d, %Y", "%B %d, %Y",
                "%d-%m-%Y %I:%M:%S %p", "%d/%m/%Y %I:%M:%S %p",
                "%d-%m-%Y %I:%M %p", "%d/%m/%Y %I:%M %p"]:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def find_header_row(ws, max_rows: int = 50):
    """Find the header row in a single worksheet. Returns (row_idx, headers) or (None, None).

    Robust to extra title/logo/blank rows at the top — scans up to `max_rows` rows and
    uses substring matching so variants like 'Branch Name', 'Store Branch', 'Inv. Date'
    all match.
    """
    def _has(cells, needles):
        return any(any(n in c for n in needles) for c in cells if c)

    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=max_rows, values_only=True), start=1):
        cells = [str(c).strip().lower() if c is not None else "" for c in row]
        has_branch = _has(cells, ["branch", "store", "outlet"])
        has_date = _has(cells, ["date", "inv date", "invoice date", "inv. date", "trans date", "bill date"])
        if has_branch and has_date:
            return row_idx, [str(c).strip() if c is not None else "" for c in row]

    # Fallback: branch + invoice/salesperson (no explicit date)
    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=max_rows, values_only=True), start=1):
        cells = [str(c).strip().lower() if c is not None else "" for c in row]
        has_branch = _has(cells, ["branch", "store", "outlet"])
        has_other = _has(cells, ["invoice", "sales person", "sales_person", "salesman", "bill no"])
        if has_branch and has_other:
            return row_idx, [str(c).strip() if c is not None else "" for c in row]
    return None, None


def find_header_anywhere(wb):
    """Scan every worksheet in the workbook for a header row. Returns (ws, row_idx, headers).

    Lets users upload workbooks where the data lives on a non-default sheet or where
    logo/title blocks push headers past the first 10 rows.
    """
    # Prefer the active sheet first
    try:
        active = wb.active
        row_idx, headers = find_header_row(active)
        if headers:
            return active, row_idx, headers
    except Exception:
        pass
    for name in wb.sheetnames:
        ws = wb[name]
        row_idx, headers = find_header_row(ws)
        if headers:
            return ws, row_idx, headers
    return None, None, None


# pt.282 — header inference for headerless / partially-labelled sheets ---------
_CRITICAL_HEADER_KEYS = {
    "branch": ("Branch",),
    "date": ("Date", "Inv Date", "Inv. Date", "Invoice Date", "Trans Date", "Transaction Date"),
    "invoice_no": ("Invoice No", "Invoice_No", "Invoice No.", "Inv No", "Inv_No"),
    "sales_amount": ("Sales Amount", "Sales_Amount"),
    "gross_wt": ("Gross Wt", "Gross_Wt", "Wt"),
    "sales_person": ("Sales Person", "Sales_Person"),
}
_VOCAB_CACHE = {"at": 0.0, "data": None}
MAPPINGS_COLLECTION = "excel_column_mappings"


def _missing_critical_headers(headers: list) -> list:
    col_map = build_col_map(headers)
    return [f for f, keys in _CRITICAL_HEADER_KEYS.items() if get_cell(headers, col_map, *keys) in (None, "")]


async def _known_vocab() -> "ci.Known":
    """Branch / staff / supplier … vocabulary from the live DB (cached 15 min)."""
    if _VOCAB_CACHE["data"] is not None and time.time() - _VOCAB_CACHE["at"] < 900:
        return _VOCAB_CACHE["data"]
    from helpers.branch_scope import _BRANCH_ALIAS_MAP
    sales = db[SALES_COLLECTION]

    async def _distinct(field):
        try:
            return await sales.distinct(field)
        except Exception:
            return []

    async def _names(coll, field):
        return [d.get(field) async for d in db[coll].find({}, {"_id": 0, field: 1})]

    async def _prefixes():
        out = set()
        try:
            async for d in sales.aggregate([{"$sample": {"size": 200}}, {"$project": {"_id": 0, "invoice_no": 1}}]):
                m = re.match(r"^([A-Za-z]+)", d.get("invoice_no") or "")
                if m:
                    out.add(m.group(1).upper())
        except Exception:
            pass
        return out

    (br_names, sp, staff, suppliers, cats, subcats, brands, colls, genders, colors, prefixes) = await asyncio.gather(
        _names("branches", "name"), _distinct("sales_person"), _names("users", "name"), _distinct("supplier_name"),
        _distinct("category"), _distinct("sub_category"), _distinct("sub_brand"), _distinct("collection"),
        _distinct("gender"), _distinct("metal_color"), _prefixes(),
    )
    known = ci.Known(
        branches=list(br_names) + list(_BRANCH_ALIAS_MAP.keys()) + list(_BRANCH_ALIAS_MAP.values()) + list(await _distinct("branch")),
        staff=list(sp) + list(staff), suppliers=suppliers, categories=cats, sub_categories=subcats,
        sub_brands=brands, collections=colls, genders=genders, metal_colors=colors, invoice_prefixes=prefixes,
    )
    _VOCAB_CACHE.update({"at": time.time(), "data": known})
    return known


async def resolve_sheet(wb, mapping: Optional[str] = None):
    """Locate the data sheet + build headers. Returns (ws, header_row_idx, headers, inference_info).

    Fast path: a real header row with every critical column → unchanged behaviour (info None).
    Otherwise the columns are inferred from their contents (`helpers.column_inference`), a
    remembered mapping for the same layout is applied, and finally the caller's confirmed
    `mapping` ({column index: field}) overrides everything.
    """
    ws, header_row_idx, headers = find_header_anywhere(wb)
    if headers and not _missing_critical_headers(headers) and not mapping:
        return ws, header_row_idx, headers, None
    known = await _known_vocab()
    info = None
    if headers:
        info = ci.infer_sheet(ws, known, header_row_idx=header_row_idx, headers=headers)
    else:
        for name in ([wb.active.title] if wb.active is not None else []) + [n for n in wb.sheetnames if wb.active is None or n != wb.active.title]:
            info = ci.infer_sheet(wb[name], known)
            if info:
                break
    if not info:
        return None, None, None, None
    remembered = await db[MAPPINGS_COLLECTION].find_one({"signature": info["signature"]}, {"_id": 0})
    if remembered and remembered.get("mapping") and not mapping:
        info = ci.apply_mapping(info, remembered["mapping"], source="remembered")
        info["remembered"] = {"saved_by": remembered.get("saved_by"), "saved_at": remembered.get("saved_at"), "uses": remembered.get("uses", 0)}
    if mapping:
        try:
            user_map = json.loads(mapping) if isinstance(mapping, str) else dict(mapping)
        except Exception:
            raise HTTPException(status_code=400, detail="mapping must be a JSON object of {column index: field}")
        info = ci.apply_mapping(info, user_map, source="user")
    return info["ws"], info["data_start_row"] - 1, info["headers"], info


async def _remember_mapping(info: dict, file_type: str, saved_by: str) -> None:
    """Persist a confirmed layout so the next headerless file with the same shape saves itself."""
    mapping = {str(c["index"]): c["field"] for c in info["columns"] if c["field"]}
    await db[MAPPINGS_COLLECTION].update_one(
        {"signature": info["signature"]},
        {"$set": {"mapping": mapping, "file_type": file_type, "headers": info["headers"],
                  "saved_by": saved_by, "saved_at": datetime.now(timezone.utc).isoformat()},
         "$inc": {"uses": 1}},
        upsert=True,
    )


def build_col_map(headers: list) -> dict:
    col_map = {}
    for i, h in enumerate(headers):
        if h:
            key = h.strip().lower().replace(".", "").replace(" ", "_")
            col_map[key] = i
    return col_map


def get_cell(row, col_map, *keys, default=None):
    for key in keys:
        normalized = key.strip().lower().replace(".", "").replace(" ", "_")
        if normalized in col_map:
            idx = col_map[normalized]
            if idx < len(row):
                return row[idx]
    # Fuzzy fallback: header variants like "Branch Name", "Branch Code", "Inv. Date",
    # "Invoice Date" should match the logical key "branch" / "date" via substring.
    for key in keys:
        needle = key.strip().lower().replace(".", "").replace(" ", "_")
        if not needle:
            continue
        for mapped_key, idx in col_map.items():
            if needle in mapped_key or mapped_key in needle:
                if idx < len(row):
                    return row[idx]
    return default


def _numeric_str(val) -> bool:
    """True when a cell value is purely numeric (a symptom of a mis-mapped
    numeric column landing in a TEXT attribute like Metal Color)."""
    s = str(val or "").strip()
    return bool(s) and bool(re.match(r'^-?\d+(\.\d+)?$', s))


def _text_attr(val):
    """Reject purely-numeric values for TEXT attributes (e.g. Metal Color).

    Some POS product exports omit a 'Metal Color' column; the fuzzy header
    matcher then latched onto a numeric 'Metal' column, storing values like
    '1504.64' as the metal colour. Blank those out so they don't pollute the
    'By Metal Color' pivot / stock exports."""
    if _numeric_str(val):
        return ""
    return str(val or "").strip()



def extract_sales_row(row, col_map, file_type):
    """Single source of truth for mapping ONE JewelStep Excel data row to
    normalized fields. Shared by the persistence path (`/upload`) and the
    preview path (`/parse`) so both use identical column-mapping and type
    coercion. Returns ``None`` for spacer / "TOTAL" rows.

    Every text column is read through ``str(... or "").strip()`` so a numeric
    Excel cell (openpyxl coerces whole numbers to int / decimals to float)
    can never raise ``'float' object has no attribute 'strip'`` (v213.132).

    Callers keep their own business logic: synthetic invoice numbers, dedup
    fingerprints, sales-person defaults, profit sanitisation and aggregation.
    `article_type` is post-fallback; `article_type_base` is the raw
    `detect_article_type` result (used by /upload's category derivation to
    preserve historical behaviour).
    """
    branch_raw = get_cell(row, col_map, "Branch")
    if not branch_raw or str(branch_raw).strip().upper() == "TOTAL":
        return None

    article_raw = str(get_cell(row, col_map, "Article") or "").strip()
    article_type_base = detect_article_type(article_raw)
    article_type = article_type_base
    product_name = str(get_cell(row, col_map, "Product") or "").strip()

    # pt.228 — Silver safety net: a row whose Article code was blank/unknown but
    # whose PRODUCT name is clearly silver must not fall through to the gold
    # OTHER→GJW fallback below. Coded silver rows already resolve in
    # detect_article_type; this only rescues blank-code silver rows.
    if article_type == "OTHER":
        _pu = product_name.upper()
        if "SILVER" in _pu or _pu.startswith("92.5 ") or _pu.startswith("99.9 SILVER"):
            article_type = "SCSB" if _SILVER_COINBAR_RE.search(_pu) else "SJW"

    sales_amount = safe_float(get_cell(row, col_map, "Sales Amount", "Sales_Amount"))
    invoice_no = str(get_cell(row, col_map, "Invoice No", "Invoice_No", "Invoice No.", "Inv No", "Inv_No", "Ledger Name") or "").strip()
    # Customer identity for CRM linkage. The sales export's "Ledger Name" is the
    # customer (retail ledger). Captured SEPARATELY from invoice_no (which is the
    # branch-prefixed BILL number) so CRM can compute each customer's lifetime
    # spend and VIP/Elite tier by matching this against the contact name.
    ledger_name = str(get_cell(row, col_map, "Ledger Name", "Ledger_Name", "Ledger", "Customer Name", "Customer_Name", "Customer", "Party Name", "Party_Name", "Party", "A/c Name", "Account Name") or "").strip()
    is_return = is_sales_return(invoice_no) or sales_amount < 0

    net_amount_raw = get_cell(row, col_map, "Net Amount", "Net_Amount", "Net Amt", "Net_Amt", "Net_Amt_")
    net_amount = safe_float(net_amount_raw) if net_amount_raw is not None else sales_amount

    date_raw = get_cell(row, col_map, "Date", "Inv Date", "Inv. Date", "Invoice Date", "Trans Date", "Transaction Date")

    diamond_carat = 0.0
    gemstone_carat = 0.0
    if file_type == "diamond_stone":
        diamond_carat = safe_float(get_cell(row, col_map, "Diamond Carat", "Diamond_Carat", "D CT"))
        gemstone_carat = safe_float(get_cell(row, col_map, "GemStone Carat", "Gemstone_Carat"))
        if article_type == "OTHER":
            product = str(get_cell(row, col_map, "Product", "Product Category", "Category") or "").upper()
            if "PLATINUM" in product or "PTJW" in product:
                article_type = "PTJW"
            elif "UD " in product or "UNCUT" in product:
                article_type = "UDJW"
            elif "PR " in product or "PRECIOUS" in product:
                article_type = "PRJW"
            elif "DMD" in product or "DIAMOND" in product:
                article_type = "DJW"
    elif file_type == "gold" and article_type == "OTHER":
        article_type = "GJW"

    # pt.126.9 — Normalise coins/bars to GCGB at INGEST (single source of truth
    # in core.normalize_gold_article_type). Many coins/bars arrive tagged GJW
    # (blank Article code) but their product NAME is a coin/bar; logging them as
    # GCGB here means every downstream aggregation (dashboard, incentive,
    # exports, stock-turn) counts them correctly without per-report patches.
    article_type = normalize_gold_article_type(article_type, product_name)

    pcs = safe_int(get_cell(row, col_map, "Pcs", default=1))
    if pcs == 0:
        pcs = 1

    return {
        "branch_name": str(branch_raw).strip().upper(),
        "sp_name": normalize_sales_person(str(get_cell(row, col_map, "Sales Person", "Sales_Person") or "")),
        "invoice_no": invoice_no,
        "date_raw": date_raw,
        "date_str": parse_excel_date(date_raw),
        "article_raw": article_raw,
        "article_type": article_type,
        "article_type_base": article_type_base,
        "product_name": product_name,
        "purity": (
            "PT950" if article_type == "PTJW"
            else parse_silver_purity(get_cell(row, col_map, "Purity"), product_name) if article_type in ("SJW", "SCSB")
            else parse_purity(get_cell(row, col_map, "Purity"), product_name)
        ),
        "sales_amount": sales_amount,
        "net_amount": net_amount,
        "is_return": is_return,
        "gross_wt": safe_float(get_cell(row, col_map, "Gross Wt", "Gross_Wt", "Wt")),
        "net_wt": safe_float(get_cell(row, col_map, "Net Wt", "Net_Wt", "Wt. Net")),
        # pt.262 — optional explicit stone weight (falls back to gross − net downstream)
        "stone_wt": safe_float(get_cell(row, col_map, "Stone Wt", "Stone_Wt", "Stone Wt.", "Stone Weight", "Stone_Weight", "St. Wt", "St Wt", "St_Wt")),
        "profit": safe_float(get_cell(row, col_map, "Profit")),
        "collected_making": safe_float(get_cell(row, col_map, "Collected Making Amount", "Collected_Making_Amount", "Collected Making Charge", "Collected_Making_Charge", "Making Amt. Collected", "Making_Amt_Collected")),
        "making_amount": safe_float(get_cell(row, col_map, "Making Amt.", "Making_Amt.", "Making Amt", "Making_Amt", "Making Amount", "Making_Amount", "MakingAmt", "Mkng Amt", "Mkng_Amt")),
        "making_cost": safe_float(get_cell(row, col_map, "Making Cost", "Making_Cost", "Mkng Cost", "Mkng_Cost", "Making Charge", "Making_Charge")),
        "category_val": str(get_cell(row, col_map, "Category", "Category_") or "").strip(),
        "sub_category": str(get_cell(row, col_map, "SUB CATEGORY", "Sub Category", "Sub_Category") or "").strip(),
        "supplier_name": str(get_cell(row, col_map, "Supplier Name", "Supplier_Name", "Supplier") or "").strip(),
        "sub_brand": str(get_cell(row, col_map, "SUB BRAND", "Sub Brand", "Sub_Brand", "SubBrand") or "").strip(),
        "gender": str(get_cell(row, col_map, "GENDER", "Gender") or "").strip(),
        "metal_color": _text_attr(get_cell(row, col_map, "METAL COLOR", "Metal Color", "Metal_Color")),
        "metal_color_numeric_raw": _numeric_str(get_cell(row, col_map, "METAL COLOR", "Metal Color", "Metal_Color")),
        "collection": str(get_cell(row, col_map, "COLLECTION", "Collection") or "").strip(),
        "product_desc": str(get_cell(row, col_map, "Product", "Product_") or "").strip(),
        "barcode_val": str(get_cell(row, col_map, "Barcode", "Barcode_") or "").strip(),
        "stone_collected": safe_float(get_cell(row, col_map, "Stone Charge", "Stone_Charge", "Stone Amt. Collected", "Stone_Amt_Collected", "Stone Collected", "Stone_Collected", "Stone Amt Collected", "Stone Charge Collected", "Stone_Charge_Collected", "St. Amt Collected", "St Amt Collected")),
        "stone_cost": safe_float(get_cell(row, col_map, "Stone Cost", "Stone_Cost", "St. Cost", "St Cost", "Stone Actual Cost", "Stone_Actual_Cost")),
        "discount": safe_float(get_cell(row, col_map, "Discount", "Discount Amt", "Discount_Amt", "Disc", "Disc Amt")),
        "diamond_charge": safe_float(get_cell(row, col_map, "Diamond Charge", "Diamond_Charge")),
        "diamond_charge_collected": safe_float(get_cell(row, col_map, "Diamond Charge Collected", "Diamond_Charge_Collected")),
        "pcs": pcs,
        "diamond_carat": diamond_carat,
        "gemstone_carat": gemstone_carat,
        "ledger_name": ledger_name,
    }


# ============== UPLOAD & SAVE ==============

@router.get("/data-coverage")
async def get_data_coverage():
    """v213.59 — Reports which date ranges have gold-only data, diamond-only
    data, and both. Useful when the user uploads only the Gold Excel and
    forgets the Diamond Excel — the dashboard would otherwise silently
    under-count diamond performance for the latest dates.
    """
    async def _range(filt):
        cur = db.sales_invoices.aggregate([
            {"$match": filt},
            {"$group": {
                "_id": None,
                "min_date": {"$min": "$date"},
                "max_date": {"$max": "$date"},
                "rows": {"$sum": 1},
            }},
        ])
        async for r in cur:
            return {
                "min_date": r.get("min_date"),
                "max_date": r.get("max_date"),
                "rows": r.get("rows", 0),
                "min_date_ddmm": _to_ddmm(r.get("min_date")),
                "max_date_ddmm": _to_ddmm(r.get("max_date")),
            }
        return {"min_date": None, "max_date": None, "rows": 0,
                "min_date_ddmm": "", "max_date_ddmm": ""}

    gold = await _range({"article_type": {"$in": ["GJW", "GCGB"]}})
    diamond = await _range({"article_type": {"$in": ["DJW", "PRJW", "UDJW", "PTJW"]}})

    # Identify divergence: gold has data past diamond's latest, or vice versa.
    gap_warning = None
    if gold["max_date"] and diamond["max_date"]:
        from datetime import datetime as _dt
        try:
            g_max = _dt.strptime(gold["max_date"], "%Y-%m-%d")
            d_max = _dt.strptime(diamond["max_date"], "%Y-%m-%d")
            delta_days = (g_max - d_max).days
            if delta_days > 0:
                gap_warning = {
                    "type": "diamond_missing",
                    "days_behind": delta_days,
                    "message": (
                        f"Gold data goes up to {gold['max_date_ddmm']} but Diamond data "
                        f"stops at {diamond['max_date_ddmm']} ({delta_days} day{'s' if delta_days != 1 else ''} behind). "
                        f"Upload the latest Diamond Excel to refresh diamond metrics."
                    ),
                }
            elif delta_days < 0:
                gap_warning = {
                    "type": "gold_missing",
                    "days_behind": -delta_days,
                    "message": (
                        f"Diamond data goes up to {diamond['max_date_ddmm']} but Gold data "
                        f"stops at {gold['max_date_ddmm']} ({-delta_days} day{'s' if -delta_days != 1 else ''} behind). "
                        f"Upload the latest Gold Excel to refresh gold metrics."
                    ),
                }
        except Exception:
            pass

    return {
        "gold": gold,
        "diamond": diamond,
        "gap_warning": gap_warning,
    }


# v213.64 — Per-branch coverage diagnostic. Answers "why is BARSHA showing
# 0?" by listing every distinct branch in sales_invoices for the selected
# month with its row count + max date. Surfaced on Compare Branches when
# a side is zero so the user knows whether it's a missing-upload or a
# branch-name mismatch.

@router.get("/per-branch-coverage")
async def per_branch_coverage(year: int, month: int):
    from calendar import monthrange
    sd = f"{year:04d}-{month:02d}-01"
    ed = f"{year:04d}-{month:02d}-{monthrange(year, month)[1]:02d}"

    cur = db.sales_invoices.aggregate([
        {"$match": {"date": {"$gte": sd, "$lte": ed}}},
        {"$group": {
            "_id": {"$ifNull": ["$branch", "(missing)"]},
            "rows": {"$sum": 1},
            "max_date": {"$max": "$date"},
            "min_date": {"$min": "$date"},
            "total_amount": {"$sum": {"$ifNull": ["$sales_amount", 0]}},
            "total_net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
        }},
        {"$sort": {"rows": -1}},
    ])
    rows = []
    async for r in cur:
        branch_raw = r.get("_id") or "(missing)"
        # Skip HO from the dashboard view (administrative, not retail).
        bu = "".join(ch for ch in str(branch_raw).upper() if ch.isalnum())
        if bu in {"HO", "HEADOFFICE"}:
            continue
        rows.append({
            "branch": branch_raw,
            "rows": r.get("rows", 0),
            "min_date": r.get("min_date"),
            "max_date": r.get("max_date"),
            "min_date_ddmm": _to_ddmm(r.get("min_date")),
            "max_date_ddmm": _to_ddmm(r.get("max_date")),
            "total_amount": int(r.get("total_amount") or 0),
            "total_net_amount": int(r.get("total_net_amount") or 0),
        })
    return {
        "year": year,
        "month": month,
        "start": sd,
        "end": ed,
        "branches": rows,
        "total_branches_with_data": len(rows),
    }


# v213.65 — Cross-time branch staleness. Returns the LATEST invoice date
# for every branch so the UI can show a "Last upload N days ago" chip
# without having to pin a year+month. Cheap aggregation that matches
# every branch in `sales_invoices`.

@router.get("/branch-staleness")
async def branch_staleness():
    from datetime import datetime as _dt
    cur = db.sales_invoices.aggregate([
        {"$group": {
            "_id": {"$ifNull": ["$branch", "(missing)"]},
            "max_date": {"$max": "$date"},
            "rows": {"$sum": 1},
        }},
    ])
    today = _dt.utcnow().date()
    out = []
    async for r in cur:
        branch_raw = r.get("_id") or "(missing)"
        bu = "".join(ch for ch in str(branch_raw).upper() if ch.isalnum())
        if bu in {"HO", "HEADOFFICE"}:
            continue
        max_date_s = r.get("max_date")
        days_since = None
        if max_date_s:
            try:
                d = _dt.strptime(max_date_s[:10], "%Y-%m-%d").date()
                days_since = (today - d).days
            except Exception:
                pass
        out.append({
            "branch": branch_raw,
            "max_date": max_date_s,
            "max_date_ddmm": _to_ddmm(max_date_s) if max_date_s else "",
            "days_since": days_since,
            "rows": r.get("rows", 0),
        })
    # Sort by oldest data first so the worst stragglers surface visually.
    out.sort(key=lambda x: (x["days_since"] is None, -(x["days_since"] or 0)), reverse=True)
    return {"branches": out}


@router.post("/upload-multi")
async def upload_multiple_excels(
    files: List[UploadFile] = File(..., description="One or more JewelStep Excel files"),
    created_by: str = Query("SYSTEM", description="User who uploaded"),
):
    """v213.58 — Bulk refresh multiple monthly Excels in one request.

    Accepts up to ~20 files. Each file goes through the same dedup-with-
    refresh pipeline as `/upload`, so existing rows have their metadata
    (category / sub_category / sub_brand / collection / gender / metal_color
    / supplier_name / product / barcode) refreshed in-place while
    financial values stay immutable.

    Use case: HR/SuperAdmin re-uploads 9 months of historical Gold Excels
    in one drop to refresh every salesperson's analytics dimensions after
    the v213.48 data-quality fix landed.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    if len(files) > 30:
        raise HTTPException(status_code=400, detail="Up to 30 files per request")

    results = []
    total_inserted = 0
    total_refreshed = 0
    total_dups = 0
    total_parsed = 0
    failed = []
    for f in files:
        try:
            res = await upload_and_save(file=f, created_by=created_by)
            results.append({
                "file_name": res.get("file_name"),
                "file_type": res.get("file_type"),
                "total_rows_parsed": res.get("total_rows_parsed", 0),
                "new_rows_inserted": res.get("new_rows_inserted", 0),
                "duplicates_skipped": res.get("duplicates_skipped", 0),
                "metadata_refreshed": res.get("metadata_refreshed", 0),
                "date_range": res.get("date_range", {}),
            })
            total_parsed += res.get("total_rows_parsed", 0)
            total_inserted += res.get("new_rows_inserted", 0)
            total_refreshed += res.get("metadata_refreshed", 0)
            total_dups += res.get("duplicates_skipped", 0)
        except HTTPException as e:
            failed.append({"file_name": f.filename, "error": e.detail})
        except Exception as e:
            failed.append({"file_name": f.filename, "error": str(e)})

    return {
        "success": True,
        "files_processed": len(results),
        "files_failed": len(failed),
        "totals": {
            "rows_parsed": total_parsed,
            "new_rows_inserted": total_inserted,
            "duplicates_skipped": total_dups,
            "metadata_refreshed": total_refreshed,
        },
        "per_file": results,
        "failed": failed,
    }


@router.post("/upload")
async def upload_and_save(
    file: UploadFile = File(...),
    created_by: str = Query("SYSTEM", description="User who uploaded"),
    mapping: Optional[str] = Form(None, description="pt.282 — confirmed {column index: field} JSON for headerless sheets"),
):
    """
    Parse JewelStep Excel export and save invoice rows to DB.
    Deduplicates by invoice_no — existing invoices are skipped.
    Data accumulates month over month.
    pt.282 — headerless / partially-labelled sheets have their columns inferred from
    the values; a low-confidence inference is returned as `needs_confirmation` (nothing
    saved) until the caller re-posts with the confirmed `mapping`. Fix Everything runs
    automatically at the end of every upload (`auto_fix`).
    """
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    try:
        from openpyxl import load_workbook
        content = await file.read()
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)

        ws, header_row_idx, headers, col_info = await resolve_sheet(wb, mapping)
        if not headers:
            tried = ", ".join(wb.sheetnames) or "(no sheets)"
            raise HTTPException(
                status_code=400,
                detail=f"Could not find a header row or recognisable data columns. Scanned sheets: {tried}. Tip: the parser reads the header in any sheet (up to 50 rows deep) and can also work out the columns from their values — the sheet needs a Branch column and a Date column with real data."
            )
        if col_info and col_info["overall"] == "low":
            wb.close()
            return {
                "success": False,
                "needs_confirmation": True,
                "file_name": file.filename,
                "message": "The file has no usable header row and some columns could not be identified with confidence — please confirm the column mapping before saving.",
                "column_inference": ci.public_info(col_info),
            }

        col_map = build_col_map(headers)
        file_type = (col_info or {}).get("file_type_hint") or detect_file_type(headers)
        batch_id = str(uuid.uuid4())[:8]

        # Collect all rows
        rows_to_insert = []
        all_invoice_nos = set()
        branch_set = set()
        date_min = None
        date_max = None
        total_rows = 0
        # pt.37: per-attribute column-health tally (blank / numeric-drift) so a
        # future POS-export format change is caught right after upload.
        _HEALTH_ATTRS = [
            ("metal_color", "Metal Color"),
            ("sub_brand", "Sub-Brand"),
            ("collection", "Collection"),
            ("gender", "Gender"),
            ("supplier_name", "Supplier"),
        ]
        col_health = {a: {"blank": 0, "numeric": 0} for a, _ in _HEALTH_ATTRS}

        for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            f = extract_sales_row(row, col_map, file_type)
            if f is None:
                continue

            branch_name = f["branch_name"]
            branch_set.add(branch_name)
            total_rows += 1

            sp_name = f["sp_name"] or "UNASSIGNED"

            invoice_no = f["invoice_no"]
            if not invoice_no:
                # Generate synthetic invoice from row data when column doesn't exist
                invoice_no = f"{batch_id}-{branch_name}-{total_rows}"

            all_invoice_nos.add(invoice_no)

            # Date is parsed inside extract_sales_row (multiple column variants).
            date_str = f["date_str"]
            if not date_str and f["date_raw"] is not None and total_rows <= 3:
                logger.warning(f"Unparsable date in row {total_rows}: raw={f['date_raw']!r}, type={type(f['date_raw']).__name__}")

            if date_str:
                if date_min is None or date_str < date_min:
                    date_min = date_str
                if date_max is None or date_str > date_max:
                    date_max = date_str

            article_raw = f["article_raw"]
            article_type = f["article_type"]
            product_name = f["product_name"]
            purity = f["purity"]
            sales_amount = f["sales_amount"]
            is_return = f["is_return"]
            net_amount = f["net_amount"]
            gross_wt = f["gross_wt"]
            net_wt = f["net_wt"]

            profit = f["profit"]
            # v213.59 — Sanity-check the Excel `Profit` column. Real-world
            # JewelStep exports sometimes contain rogue formula artefacts
            # (e.g. `-4,937,767` profit on a `5,348` sale) which then
            # pollute every aggregation. If |profit| > 5×|net_amount| AND
            # > 50K, recompute from the canonical making+stone formula.
            # Falls back to 0 if the recomputation is still unusable.
            _abs_p = abs(profit)
            _abs_n = abs(net_amount) if net_amount else 0
            if _abs_p > 50000 and (_abs_n == 0 or _abs_p > 5 * _abs_n):
                _cm_tmp = safe_float(get_cell(row, col_map, "Collected Making Amount", "Collected_Making_Amount", "Collected Making Charge", "Collected_Making_Charge", "Making Amt. Collected", "Making_Amt_Collected"))
                _mc_tmp = safe_float(get_cell(row, col_map, "Making Cost", "Making_Cost", "Mkng Cost", "Mkng_Cost", "Making Charge", "Making_Charge"))
                _sc_tmp = safe_float(get_cell(row, col_map, "Stone Charge", "Stone_Charge", "Stone Collected", "Stone_Collected"))
                _scost_tmp = safe_float(get_cell(row, col_map, "Stone Cost", "Stone_Cost"))
                _recomputed = (_cm_tmp - _mc_tmp) + (_sc_tmp - _scost_tmp)
                if abs(_recomputed) > 5 * _abs_n and abs(_recomputed) > 50000:
                    _recomputed = 0.0
                profit = _recomputed

            collected_making = f["collected_making"]
            making_amount = f["making_amount"]
            making_cost = f["making_cost"]
            category_val = f["category_val"]
            sub_category = f["sub_category"]
            supplier_name = f["supplier_name"]
            sub_brand = f["sub_brand"]
            gender = f["gender"]
            metal_color = f["metal_color"]
            for _attr, _ in _HEALTH_ATTRS:
                if _attr == "metal_color":
                    _is_num = bool(f.get("metal_color_numeric_raw"))
                    _is_blank = (not metal_color) and not _is_num
                else:
                    _v = str(f.get(_attr) or "").strip()
                    _is_num = _numeric_str(_v)
                    _is_blank = (_v == "")
                if _is_num:
                    col_health[_attr]["numeric"] += 1
                elif _is_blank:
                    col_health[_attr]["blank"] += 1
            collection = f["collection"]
            product_desc = f["product_desc"]
            barcode_val = f["barcode_val"]
            stone_collected = f["stone_collected"]
            stone_cost = f["stone_cost"]
            discount = f["discount"]
            # v213.244 — capture DiscountPer + Discount Type via EXACT col_map
            # lookup. get_cell's fuzzy fallback would otherwise wrongly grab the
            # "Discount" amount column when these specific columns are absent.
            _dp_idx = col_map.get("discountper")
            discount_per = safe_float(row[_dp_idx]) if (_dp_idx is not None and _dp_idx < len(row)) else 0.0
            _dt_idx = col_map.get("discount_type")
            discount_type = str(row[_dt_idx] or "").strip() if (_dt_idx is not None and _dt_idx < len(row)) else ""
            diamond_charge = f["diamond_charge"]
            diamond_charge_collected = f["diamond_charge_collected"]
            pcs = f["pcs"]
            diamond_carat = f["diamond_carat"]
            gemstone_carat = f["gemstone_carat"]
            ledger_name = f.get("ledger_name") or ""

            # Extract category (Gold: col M, Diamond: col H - header-based, not position-based).
            # Uses the PRE-fallback article type (article_type_base) for the
            # ARTICLE_TO_CATEGORY fallback to preserve historical behaviour.
            category_raw = str(get_cell(row, col_map, "Category") or "").strip().upper()
            if not category_raw or category_raw == "UNKNOWN CATEGORY":
                # Fallback: derive category from article_type
                ARTICLE_TO_CATEGORY = {
                    "GJW": "GOLD JEWELLERY",
                    "GCGB": "GOLD COINS & BARS",
                    "DJW": "DIAMOND JEWELLERY",
                    "PRJW": "PRECIOUS STONES",
                    "UDJW": "UNCUT DIAMOND",
                    "PTJW": "PLATINUM",
                    "SJW": "SILVER JEWELLERY",
                    "SCSB": "SILVER COINS & BARS",
                }
                category_raw = ARTICLE_TO_CATEGORY.get(f["article_type_base"], f["article_type_base"] or "UNCATEGORIZED")

            # Create content fingerprint for robust dedup (handles re-uploads without invoice_no)
            fp_str = f"{date_str}|{branch_name}|{sp_name}|{article_type}|{round(gross_wt,3)}|{round(sales_amount,2)}|{round(net_amount,2)}|{round(profit,2)}|{round(collected_making,2)}"
            row_fingerprint = hashlib.md5(fp_str.encode()).hexdigest()

            rows_to_insert.append({
                "invoice_no": invoice_no,
                "ledger_name": ledger_name,
                "row_fingerprint": row_fingerprint,
                "date": date_str,
                "branch": branch_name,
                "sales_person": sp_name,
                "article_raw": article_raw,
                "article_type": article_type,
                # v213.48 — `product` now wins from product_desc (raw Excel
                # description like "22 KARAT BANGLE"). The article-type fallback
                # used to be written here, then silently overwritten by a
                # duplicate dict key below — leaving 32K records with the wrong
                # value. Now: use product_desc when present, fall back to
                # product_name (article-type prefix) only when description empty.
                "product": product_desc or product_name,
                # v213.48 — `category` keeps the RAW Excel value (e.g. ANDRA,
                # CASTING, KOLKATA). Falls back to the article-type → category
                # lookup ONLY when the Excel column is empty/UNKNOWN.
                "category": category_val.upper() if category_val and category_val.upper() != "UNKNOWN CATEGORY" else category_raw,
                "purity": purity,
                "gross_wt": round(gross_wt, 3),
                "net_wt": round(net_wt, 3),
                "stone_wt": round(float(f.get("stone_wt") or 0), 3),
                "sales_amount": round(sales_amount, 2),
                "net_amount": round(net_amount, 2),
                "collected_making": round(collected_making, 2),
                # v212.0: gross "Making Amt." (charged to customer, pre-discount).
                # Pair with collected_making to derive Gold Making Discount.
                "making_amount": round(making_amount, 2),
                "making_cost": round(making_cost, 2),
                # v212.2 (18/05/2026): stock attributes for the Gold Weight
                # Breakdown drill-down (also reused for Studded Articles).
                "sub_category": sub_category,
                "supplier_name": supplier_name,
                "sub_brand": sub_brand,
                "gender": gender,
                "metal_color": metal_color,
                "collection": collection,
                "barcode": barcode_val,
                "stone_collected": round(stone_collected, 2),
                "stone_cost": round(stone_cost, 2),
                "discount": round(discount, 2),
                # v213.244 — "DiscountPer" (making-discount %) + "Discount Type"
                # ("On Making Amount" etc.), used to auto-detect zero-making promos.
                "discount_per": round(discount_per, 2),
                "discount_type": discount_type,
                "diamond_charge": round(diamond_charge, 2),
                "diamond_charge_collected": round(diamond_charge_collected, 2),
                "profit": round(profit, 2),
                "pcs": pcs,
                "diamond_carat": round(diamond_carat, 3),
                "gemstone_carat": round(gemstone_carat, 3),
                "is_return": is_return,
                "file_type": file_type,
                "upload_batch_id": batch_id,
                "uploaded_at": datetime.now(timezone.utc).isoformat()
            })

        wb.close()

        # DUAL DEDUPLICATION:
        # 1) By invoice_no (for files with real invoice numbers)
        # 2) By row_fingerprint (catches re-uploads even without invoice numbers)
        existing_invoices = set()
        existing_fingerprints = set()

        if all_invoice_nos:
            cursor = db[SALES_COLLECTION].find(
                {"invoice_no": {"$in": list(all_invoice_nos)}, "file_type": file_type},
                {"_id": 0, "invoice_no": 1}
            )
            async for doc in cursor:
                existing_invoices.add(doc["invoice_no"])

        # Collect all fingerprints from this upload batch
        all_fingerprints = [r["row_fingerprint"] for r in rows_to_insert]
        if all_fingerprints:
            cursor = db[SALES_COLLECTION].find(
                {"row_fingerprint": {"$in": all_fingerprints}, "file_type": file_type},
                {"_id": 0, "row_fingerprint": 1}
            )
            async for doc in cursor:
                existing_fingerprints.add(doc["row_fingerprint"])

        # Filter out duplicates - row is duplicate if EITHER invoice_no or fingerprint already exists.
        # v213.48 — but ALSO build a list of duplicates so we can UPDATE the
        # metadata fields (category, sub_category, sub_brand, collection,
        # gender, metal_color, supplier_name, product) on the existing row.
        # This lets re-uploads of the SAME data with enriched columns refresh
        # the analytics dimensions WITHOUT touching the financial values.
        new_rows = []
        # v213.48 → v213.x (issue B): refresh product attributes on re-upload.
        # We now match existing rows by a STABLE IDENTITY key (barcode, else
        # invoice_no + product) rather than the strict financial fingerprint,
        # so a re-upload that has a populated Category / Metal Color column
        # RELIABLY overwrites the old article-type-fallback ("GOLD JEWELLERY")
        # on the matching existing rows — even when profit / making were
        # recalculated between exports (which changes the fingerprint).
        REFRESH_FIELDS = {
            "category", "sub_category", "sub_brand", "collection",
            "gender", "metal_color", "supplier_name", "product",
            "barcode", "ledger_name",
        }
        refresh_by_key: dict = {}  # stable-key tuple -> (match_filter, $set-dict)

        def _stable_refresh_target(r):
            bc = (r.get("barcode") or "").strip()
            if bc:
                return (("bc", bc), {"barcode": bc, "file_type": file_type})
            inv = (r.get("invoice_no") or "").strip()
            prod = (r.get("product") or "").strip()
            if inv and prod:
                return (("ip", inv, prod), {"invoice_no": inv, "product": prod, "file_type": file_type})
            # No stable identity — fall back to the exact fingerprint.
            return (("fp", r["row_fingerprint"]), {"row_fingerprint": r["row_fingerprint"], "file_type": file_type})

        for r in rows_to_insert:
            is_dup_invoice = r["invoice_no"] and r["invoice_no"] in existing_invoices
            is_dup_fp = r["row_fingerprint"] in existing_fingerprints
            # Build a $set of ONLY non-empty attributes (never wipe an existing
            # value when the re-uploaded row leaves a column blank). Keyed by
            # stable identity; last row wins for a given key.
            set_dict = {k: r[k] for k in REFRESH_FIELDS if r.get(k)}
            if set_dict:
                key, mfilter = _stable_refresh_target(r)
                refresh_by_key[key] = (mfilter, set_dict)
            if is_dup_invoice or is_dup_fp:
                continue
            new_rows.append(r)
        duplicate_count = len(rows_to_insert) - len(new_rows)

        # Insert new rows
        inserted_count = 0
        if new_rows:
            await db[SALES_COLLECTION].insert_many(new_rows)
            inserted_count = len(new_rows)
            _invalidate_dashboard_cache()

        # Bulk-refresh metadata on ALL matching existing rows (by stable key).
        # A brand-new row simply matches itself post-insert (values identical →
        # no-op), so `refreshed_count` reflects genuinely-changed existing rows.
        refreshed_count = 0
        if refresh_by_key:
            from pymongo import UpdateMany
            ops = [UpdateMany(mf, {"$set": sd}) for (mf, sd) in refresh_by_key.values()]
            # Chunk into 1000-op batches to stay under the MongoDB wire size limit
            for i in range(0, len(ops), 1000):
                chunk = ops[i:i + 1000]
                if chunk:
                    res = await db[SALES_COLLECTION].bulk_write(chunk, ordered=False)
                    refreshed_count += res.modified_count

        # Ensure indexes
        await db[SALES_COLLECTION].create_index("invoice_no")
        await db[SALES_COLLECTION].create_index("row_fingerprint")
        await db[SALES_COLLECTION].create_index("barcode")
        await db[SALES_COLLECTION].create_index("date")
        await db[SALES_COLLECTION].create_index("branch")
        await db[SALES_COLLECTION].create_index("sales_person")

        # pt.197 — a sales upload changes the numbers behind Stock Turn, so drop
        # its (scope-keyed) caches and trigger an immediate background re-warm so
        # the report is hot again within seconds of the upload landing.
        if inserted_count or refreshed_count:
            try:
                from routes.sales_dashboard.stock_turn import _clear_stock_turn_cache
                _clear_stock_turn_cache()
            except Exception:
                pass

        await db[SALES_COLLECTION].create_index([("date", 1), ("branch", 1)])

        # Refresh CRM customer purchase totals for the customers in THIS file.
        # pt.281 — incremental + in the background: the old full resync streamed
        # every sales row and every contact through the app on each upload
        # (minutes on the hosted cluster) and held the upload response hostage.
        _batch_names = {r.get("ledger_name") for r in rows_to_insert if r.get("ledger_name")}
        if _batch_names and (inserted_count or refreshed_count):
            async def _crm_resync(names=_batch_names, bid=batch_id):
                try:
                    from routes.crm import recompute_contact_purchases
                    r = await recompute_contact_purchases(names=names)
                    logger.info(f"[excel-upload] CRM purchases resynced for {len(names)} customer(s) after batch {bid}: {r}")
                except Exception as _e:
                    logger.warning(f"[excel-upload] purchase resync skipped: {_e}")
            asyncio.create_task(_crm_resync())

        # pt.282 — Fix Everything runs automatically after every upload so nobody
        # has to press the button. Server-side candidate scan → ~2 s. Never blocks
        # the upload: a failure is reported in `auto_fix.error` instead.
        auto_fix = {"ran": False}
        _fx_t0 = time.time()
        try:
            _fx = await fix_all_records(confirm="YES", scope="needed")
            _fs = _fx.get("stats", {}) if isinstance(_fx, dict) else {}
            auto_fix = {
                "ran": True,
                "seconds": round(time.time() - _fx_t0, 1),
                "total_fixed": sum(int(_fs.get(k, 0) or 0) for k in ("article_type_fixed", "category_fixed", "purity_fixed", "missing_fields_backfilled", "fingerprint_backfilled")),
                "candidates": _fs.get("candidates", 0),
                "total_scanned": _fs.get("total_scanned", 0),
                "article_type_fixed": _fs.get("article_type_fixed", 0),
                "category_fixed": _fs.get("category_fixed", 0),
                "purity_fixed": _fs.get("purity_fixed", 0),
                "missing_fields_backfilled": _fs.get("missing_fields_backfilled", 0),
                "fingerprint_backfilled": _fs.get("fingerprint_backfilled", 0),
            }
        except Exception as _fxe:
            logger.warning(f"[excel-upload] auto Fix Everything failed (non-blocking): {_fxe}")
            auto_fix = {"ran": False, "error": str(_fxe)[:200], "seconds": round(time.time() - _fx_t0, 1)}

        # pt.282 — remember a confirmed / high-confidence inferred layout for next time.
        if col_info and (mapping or col_info["overall"] in ("high", "confirmed")):
            try:
                await _remember_mapping(col_info, file_type, created_by)
            except Exception as _me:
                logger.warning(f"[excel-upload] could not remember column mapping: {_me}")

        # pt.37 — per-column health summary (blank%/numeric%) + drift warnings.
        column_health = []
        warnings = []
        for _attr, _label in _HEALTH_ATTRS:
            if total_rows <= 0:
                break
            nb = col_health[_attr]["numeric"]; bl = col_health[_attr]["blank"]
            np = nb / total_rows * 100; bp = bl / total_rows * 100
            column_health.append({
                "field": _attr, "label": _label,
                "numeric": nb, "blank": bl,
                "numeric_pct": round(np, 1), "blank_pct": round(bp, 1),
            })
            if np >= 20:
                warnings.append(
                    f"{_label} looks mis-mapped: {nb:,} of {total_rows:,} rows ({np:.0f}%) "
                    f"had a numeric value where text was expected — check the source file's '{_label}' column."
                )
            # v213.x — inform on EMPTY fields too (not just numeric mis-maps).
            # Blank text attributes silently bucket as UNKNOWN/UNCATEGORIZED in
            # the drill-downs, so surface them so the user can fix the source.
            if bl > 0:
                warnings.append(
                    f"{_label}: {bl:,} of {total_rows:,} rows ({bp:.0f}%) were blank "
                    f"— these show as UNKNOWN/uncategorized in reports."
                )

        # pt.38 — trend vs the PREVIOUS upload of the same file_type so the admin
        # sees exactly which upload a format drift crept in on (not just current).
        column_health_trend = []
        prev_snap = None
        try:
            prev_snap = await db[UPLOAD_HISTORY].find_one(
                {"file_type": file_type, "column_health": {"$exists": True, "$ne": []}},
                sort=[("created_at", -1)],
                projection={"column_health": 1, "file_name": 1, "created_at": 1},
            )
        except Exception:
            prev_snap = None
        _prev_map = {c.get("field"): c for c in (prev_snap or {}).get("column_health", [])}
        for c in column_health:
            p = _prev_map.get(c["field"])
            if not p:
                continue
            column_health_trend.append({
                "field": c["field"], "label": c["label"],
                "numeric_pct": c["numeric_pct"], "numeric_pct_prev": p.get("numeric_pct"),
                "numeric_pct_delta": round(c["numeric_pct"] - (p.get("numeric_pct") or 0), 1),
                "blank_pct": c["blank_pct"], "blank_pct_prev": p.get("blank_pct"),
                "blank_pct_delta": round(c["blank_pct"] - (p.get("blank_pct") or 0), 1),
            })

        # pt.116 — "what changed vs the last upload" recap. Fetch the true
        # previous upload of this file_type (no column_health filter) so the
        # branch/date/row diff is accurate even for older records.
        prev_for_diff = None
        try:
            prev_for_diff = await db[UPLOAD_HISTORY].find_one(
                {"file_type": file_type},
                sort=[("created_at", -1)],
                projection={"file_name": 1, "created_at": 1, "branches": 1,
                            "date_range": 1, "total_rows": 1, "new_rows_inserted": 1},
            )
        except Exception:
            prev_for_diff = None
        diff_vs_last = _compute_upload_diff(
            {
                "branches": sorted(branch_set),
                "date_range": {"from": date_min, "to": date_max},
                "total_rows": total_rows,
                "new_rows_inserted": inserted_count,
                "duplicates_skipped": duplicate_count,
            },
            prev_for_diff,
        )


        # Save upload history
        history_doc = {
            "upload_id": batch_id,
            "file_name": file.filename,
            "file_type": file_type,
            "total_rows": total_rows,
            "new_rows_inserted": inserted_count,
            "duplicates_skipped": duplicate_count,
            "date_range": {"from": date_min, "to": date_max},
            "branches": sorted(branch_set),
            # pt.38 — persist the column-health snapshot for trend comparison.
            "column_health": column_health,
            # pt.282 — auto Fix Everything result + inferred-column note
            "auto_fix": auto_fix,
            "column_inference": ({"mode": col_info["mode"], "overall": col_info["overall"], "summary": col_info["summary"]} if col_info else None),
            "created_by": created_by,
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        await db[UPLOAD_HISTORY].insert_one(history_doc)

        # pt.291 — notify ONLY 007 + the uploader (no more chairman/COO/director/HR fan-out).
        try:
            uploader_doc = await db.users.find_one(
                {"employee_id": created_by},
                {"_id": 0, "name": 1, "role": 1},
            ) if created_by and created_by.upper() != "SUPERADMIN" else None
            uploader_name = (uploader_doc or {}).get("name") or created_by or "SuperAdmin"
            recipient_ids = sorted({"007", *([created_by] if created_by else [])})
            notif_payload = []
            now_iso = datetime.now(timezone.utc).isoformat()
            file_label = "Gold" if file_type == "gold" else ("Diamond" if file_type == "diamond" else (file_type or "").title())
            for rid in recipient_ids:
                notif_payload.append({
                    "user_id": rid,
                    "type": "sales_excel_uploaded",
                    "title": f"{file_label} Sales Excel uploaded",
                    "message": (
                        f"{uploader_name} uploaded {file.filename} — "
                        f"{inserted_count:,} new rows, "
                        f"{(date_min or '?')} → {(date_max or '?')}."
                    ),
                    "read": False,
                    "created_at": now_iso,
                    "source": "excel_upload",
                    "metadata": {
                        "upload_id": batch_id,
                        "file_type": file_type,
                        "new_rows": inserted_count,
                    },
                })
            if notif_payload:
                await db["notifications"].insert_many(notif_payload)
                logger.info(
                    f"Sales-upload notification fanned out to {len(notif_payload)} leadership users (batch {batch_id})"
                )
        except Exception as _ne:
            logger.warning(f"Failed to send sales-upload notification: {_ne}")

        # pt.65 — Auto-link high-confidence salesperson names right after
        # ingestion so aliases resolve instantly everywhere. Runs INTERNALLY
        # (bypasses the HTTP SAFETY_MODE middleware) and is fully wrapped so a
        # linking hiccup can never block or fail the upload response.
        auto_linked_names = []
        try:
            from routes.salesperson_aliases import run_auto_link
            _al = await run_auto_link(requester_id=created_by)
            auto_linked_names = _al.get("linked", []) or []
            if auto_linked_names:
                logger.info(f"Auto-linked {len(auto_linked_names)} salesperson name(s) after upload (batch {batch_id})")
        except Exception as _ale:
            logger.warning(f"Auto-link on upload failed (non-blocking): {_ale}")

        # pt.252 — rows saved with NO salesperson → nudge the uploader + Finance HOD
        # (in-app + WhatsApp) with a link that opens the Fix modal for this batch.
        unassigned_saved = sum(1 for r in new_rows if (r.get("sales_person") or "") == "UNASSIGNED")
        if unassigned_saved:
            try:
                import asyncio as _aio
                _aio.create_task(_notify_unassigned_rows(batch_id, file.filename, created_by, unassigned_saved, new_rows))
            except Exception as _ue:
                logger.warning(f"Unassigned-rows alert failed (non-blocking): {_ue}")

        # pt.265 — stone charge collected on items with no stone weight → nudge Finance
        try:
            import asyncio as _aio2
            _aio2.create_task(_notify_stone_anomalies(batch_id, file.filename, created_by, new_rows))
        except Exception as _sae:
            logger.warning(f"Stone-anomaly alert failed (non-blocking): {_sae}")

        # Count null dates for debugging
        null_date_count = sum(1 for r in new_rows if r.get("date") is None)

        # pt.358 — capped (profit-warning) bills left by this upload → alert the store director(s) + HR
        _gp_flags = (await _gp_flag_counts([batch_id])).get(batch_id) or {"open": 0, "total": 0}
        if _gp_flags.get("open"):
            try:
                import asyncio as _aio3
                from routes.gp_flag_alerts import run_upload_alert
                _aio3.create_task(run_upload_alert(batch_id, requested_by=created_by or ""))
            except Exception as _gfe:  # noqa: BLE001
                logger.warning(f"Profit-warning alert failed (non-blocking): {_gfe}")

        return {
            "success": True,
            "file_name": file.filename,
            "file_type": file_type,
            "total_rows_parsed": total_rows,
            "new_rows_inserted": inserted_count,
            "duplicates_skipped": duplicate_count,
            # v213.48 — when re-uploading the same file with enriched columns,
            # this counts how many existing rows got their metadata (category,
            # sub_category, sub_brand, collection, gender, metal_color,
            # supplier, product, barcode) refreshed in-place.
            "metadata_refreshed": refreshed_count,
            # pt.65 — high-confidence salesperson names auto-linked to employees
            # as part of this upload (so the admin sees instant confirmation).
            "auto_linked": auto_linked_names,
            "auto_linked_count": len(auto_linked_names),
            "null_date_rows": null_date_count,
            "warnings": warnings,
            "column_health": column_health,
            "column_health_trend": column_health_trend,
            "column_health_prev_file": (prev_snap or {}).get("file_name"),
            "date_range": {
                "from": date_min,
                "to": date_max,
                # v213.48 — pre-formatted DD/MM/YYYY so frontends that don't
                # have access to a date-formatter always show the UAE
                # standard format on the upload-success pill.
                "from_ddmm": _to_ddmm(date_min),
                "to_ddmm": _to_ddmm(date_max),
            },
            "branches_found": sorted(branch_set),
            "upload_batch_id": batch_id,
            # pt.319 — rows of this batch auto-capped by the implausible-GP guard → "Review profit warnings" link
            "gp_flags": _gp_flags,
            # pt.116 — "what changed vs the last upload" recap for finance.
            "diff_vs_last": diff_vs_last,
            "detected_columns": list(col_map.keys()),
            # pt.282 — Fix Everything ran automatically; inferred columns (None when the sheet had a full header row)
            "auto_fix": auto_fix,
            "column_inference": ci.public_info(col_info),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Excel upload error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to process Excel file: {str(e)}")


# v213.134/135 — Pre-flight validation issue catalogue (severity + label).
# Shared by /validate (report) and /rejected-rows-csv (download) so the issue
# definitions live in exactly ONE place.
_ISSUE_META = {
    "missing_branch": ("warning", "Rows with data but no Branch — these will be SKIPPED (not saved)"),
    "unparseable_date": ("warning", "Rows with an unreadable Date — saved but excluded from date-range reports"),
    "missing_date": ("warning", "Rows with no Date — saved but excluded from date-range reports"),
    "missing_sales_person": ("warning", "Rows with no Sales Person — saved as UNASSIGNED"),
    "missing_invoice": ("info", "Rows with no Invoice No — a synthetic invoice number is generated"),
    "implausible_profit": ("info", "Rows with an implausible Profit — auto-recomputed from making+stone (or 0)"),
    "zero_amount": ("warning", "Rows with zero Sales and Net amount — likely blank/junk rows"),
    # v213.x — empty descriptive attributes that silently bucket as
    # UNKNOWN / UNCATEGORIZED in the drill-down reports. Info-severity so
    # they don't block, but the user is INFORMED before uploading.
    "blank_metal_color": ("info", "Rows with a blank Metal Color — shown as UNKNOWN in the 'By Metal Color' breakdown"),
    "blank_category": ("info", "Rows with a blank Category — shown as GOLD JEWELLERY / uncategorized in the 'By Category' breakdown"),
    "blank_sub_category": ("info", "Rows with a blank Sub-Category — shown as UNCATEGORIZED in the 'By Sub-Category' breakdown"),
    # pt.111 — quantity / attribute / GP anomalies. Non-blocking; surfaced so
    # the user can fix the source sheet (or knowingly proceed).
    "high_pcs": ("warning", "Rows with more than 4 pieces on one item — likely a quantity / parsing error (e.g. 1487 pcs)"),
    "blank_purity": ("info", "Gold rows with no discernible Purity — shown as OTHER in the purity breakdowns"),
    "blank_article": ("info", "Rows with a blank Article — bucketed by fallback; the article type may be wrong"),
    "high_gp": ("warning", "Rows whose GP (gold: making + stone margin · diamond/stone: Profit column) is over the configured warning % of the sale — verify the source (rows over the auto-cap % are neutralised in GP reports)"),
    # pt.231 (Tharique's request) — "purchase cost is zero". For GOLD (GJW/GCGB)
    # the GP is derived from the making + stone COST, so a collected making/stone
    # charge with ZERO cost overstates the profit (the buy/making cost is missing
    # from the source sheet). Studded/diamond GP is NOT cost-derived (their cost
    # sits in the diamond charge / source Profit), so a blank making/stone cost is
    # normal there and intentionally NOT flagged — otherwise the warning would
    # fire on ~10% of every upload and be ignored.
    "zero_cost": ("warning", "GOLD sale rows with a Making/Stone charge but ZERO cost — profit is overstated (purchase cost likely missing)"),
}

# Short, single-line labels used in the downloadable rejected-rows CSV.
_ISSUE_SHORT = {
    "missing_branch": "Missing Branch (row skipped)",
    "unparseable_date": "Unreadable Date",
    "missing_date": "Missing Date",
    "missing_sales_person": "Missing Sales Person (saved as UNASSIGNED)",
    "missing_invoice": "Missing Invoice No (synthetic generated)",
    "implausible_profit": "Implausible Profit (auto-sanitised)",
    "zero_amount": "Zero Sales & Net amount",
    "blank_metal_color": "Blank Metal Color (shown as UNKNOWN)",
    "blank_category": "Blank Category (shown as GOLD JEWELLERY / uncategorized)",
    "blank_sub_category": "Blank Sub-Category (shown as UNCATEGORIZED)",
    "high_pcs": "More than 4 Pcs (possible qty error)",
    "blank_purity": "Blank Purity (shown as OTHER)",
    "blank_article": "Blank Article (fallback type)",
    "high_gp": "GP over the warning % of sale (verify)",
    "zero_cost": "Gold sale: making/stone charge but zero cost (profit overstated)",
}


def _issue_sample(key, row_no, info):
    """Build the per-issue sample dict shown in the /validate report. Kept in
    sync with the historical shape so existing clients/tests keep working."""
    if key == "missing_branch":
        return {"row": row_no}
    if key == "unparseable_date":
        return {"row": row_no, "branch": info["branch"], "value": info["date"]}
    if key == "implausible_profit":
        return {"row": row_no, "branch": info["branch"], "profit": round(info["profit"], 2), "net_amount": round(info["net_amount"], 2)}
    if key == "high_gp":
        return {"row": row_no, "branch": info["branch"], "invoice": info.get("invoice", ""), "profit": round(info.get("gp_used", info["profit"]), 2), "excel_profit": round(info["profit"], 2),
                "gp_basis": info.get("gp_basis", ""), "net_amount": round(info["net_amount"], 2), "gp_pct": info.get("gp_pct", 0)}
    if key == "high_pcs":
        return {"row": row_no, "branch": info["branch"], "invoice": info.get("invoice", ""), "pcs": info.get("pcs", 0)}
    if key in ("blank_purity", "blank_article"):
        return {"row": row_no, "branch": info["branch"], "invoice": info.get("invoice", "")}
    if key == "missing_invoice":
        return {"row": row_no, "branch": info["branch"]}
    # missing_date, missing_sales_person, zero_amount
    return {"row": row_no, "branch": info["branch"], "invoice": info["invoice"]}


def _detect_row_issues(row, col_map, file_type, warn_ratio: float = 0.60):
    """Detect data-quality issues for ONE JewelStep Excel data row. Returns
    ``(issue_keys, info)`` or ``None`` for blank / "TOTAL" spacer rows. Shared
    by /validate (counts + samples) and /rejected-rows-csv (full rows) so the
    detection logic lives in exactly ONE place. ``info["valid"]`` is False only
    for content rows that would be skipped on upload (no Branch)."""
    if not any(c not in (None, "") for c in row):
        return None

    branch_raw = get_cell(row, col_map, "Branch")
    branch_str = str(branch_raw).strip() if branch_raw is not None else ""
    if not branch_str or branch_str.upper() == "TOTAL":
        if branch_str.upper() == "TOTAL":
            return None
        date_raw = get_cell(row, col_map, "Date", "Inv Date", "Inv. Date", "Invoice Date", "Trans Date", "Transaction Date")
        info = {
            "valid": False,
            "branch": "",
            "date": str(date_raw) if date_raw is not None else "",
            "invoice": str(get_cell(row, col_map, "Invoice No", "Invoice_No", "Invoice No.", "Inv No", "Inv_No", "Ledger Name") or "").strip(),
            "sales_person": normalize_sales_person(str(get_cell(row, col_map, "Sales Person", "Sales_Person") or "")),
            "sales_amount": safe_float(get_cell(row, col_map, "Sales Amount", "Sales_Amount")),
            "net_amount": 0.0,
            "profit": safe_float(get_cell(row, col_map, "Profit")),
            "is_return": False,
            "date_str": None,
        }
        return (["missing_branch"], info)

    f = extract_sales_row(row, col_map, file_type)
    if f is None:
        return None

    issue_keys = []
    if f["date_raw"] is None or str(f["date_raw"]).strip() == "":
        issue_keys.append("missing_date")
    elif f["date_str"] is None:
        issue_keys.append("unparseable_date")
    if not f["sp_name"]:
        issue_keys.append("missing_sales_person")
    if not f["invoice_no"]:
        issue_keys.append("missing_invoice")
    _abs_p = abs(f["profit"])
    _abs_n = abs(f["net_amount"]) if f["net_amount"] else 0
    if _abs_p > 50000 and (_abs_n == 0 or _abs_p > 5 * _abs_n):
        issue_keys.append("implausible_profit")
    if f["sales_amount"] == 0 and f["net_amount"] == 0:
        issue_keys.append("zero_amount")
    # v213.x — empty descriptive attributes (informational). These silently
    # bucket as UNKNOWN/uncategorized in the drill-downs; flag so the user can
    # populate the source columns before committing the upload.
    if not (f.get("metal_color") or "").strip():
        issue_keys.append("blank_metal_color")
    if not (f.get("category_val") or "").strip():
        issue_keys.append("blank_category")
    if not (f.get("sub_category") or "").strip():
        issue_keys.append("blank_sub_category")
    # pt.111 — quantity / attribute / GP anomalies (all non-blocking).
    if (f.get("pcs") or 0) > 4:
        issue_keys.append("high_pcs")
    if f.get("article_type") in ("GJW", "GCGB") and (f.get("purity") or "OTHER") == "OTHER":
        issue_keys.append("blank_purity")
    if not (f.get("article_raw") or "").strip():
        issue_keys.append("blank_article")
    _hg_net = f["net_amount"] or 0
    # pt.319 — judge GOLD rows by the GP the reports actually use (making + stone
    # margin; the Excel Profit column is ignored for gold) and studded/diamond rows
    # by the Profit column. pt.296 — silver (SJW/SCSB) legitimately runs 80–95 % GP → never flagged.
    _hg_gold = f.get("article_type") in ("GJW", "GCGB")
    _hg_gp = (((f.get("collected_making") or 0) - (f.get("making_cost") or 0))
              + ((f.get("stone_collected") or 0) - (f.get("stone_cost") or 0))) if _hg_gold else f["profit"]
    if _hg_net > 0 and _hg_gp > warn_ratio * _hg_net and f.get("article_type") not in SILVER_GUARD_EXEMPT:
        issue_keys.append("high_gp")
    # pt.231 (Tharique's request) — "purchase cost is zero" for GOLD only.
    # Gold GP = (making collected − making cost) + (stone collected − stone
    # cost); a collected charge with ZERO cost overstates that profit. Scoped
    # to GJW/GCGB SALE rows because studded/diamond legitimately carry a blank
    # making/stone cost (their cost lives in the diamond charge / source Profit).
    if (not f["is_return"] and _hg_net > 0
            and f.get("article_type") in ("GJW", "GCGB")):
        _zc_mk_coll = f.get("collected_making") or 0
        _zc_mk_cost = f.get("making_cost") or 0
        _zc_st_coll = f.get("stone_collected") or 0
        _zc_st_cost = f.get("stone_cost") or 0
        # pt.262 — a stone cost only applies when the item HAS stone weight
        # (explicit Stone Wt column, else gross − net ≥ 0.001 g after 3-dp rounding); gross == net → no stone.
        from routes.zero_cost_sales import _has_stone as _zc_has_stone
        if (_zc_mk_coll > 0 and _zc_mk_cost == 0) or (_zc_st_coll > 0 and _zc_st_cost == 0 and _zc_has_stone(f)):
            issue_keys.append("zero_cost")

    info = {
        "valid": True,
        "branch": f["branch_name"],
        "date": str(f["date_raw"]) if f["date_raw"] is not None else "",
        "invoice": f["invoice_no"],
        "sales_person": f["sp_name"],
        "sales_amount": f["sales_amount"],
        "net_amount": f["net_amount"],
        "profit": f["profit"],
        "is_return": f["is_return"],
        "date_str": f["date_str"],
        "pcs": f.get("pcs", 1),
        "gp_used": round(_hg_gp, 2),
        "gp_basis": "making + stone margin" if _hg_gold else "Profit column",
        "gp_pct": round(_hg_gp / (f["net_amount"] or 1) * 100, 1) if (f["net_amount"] or 0) > 0 else 0,
    }
    return (issue_keys, info)


@router.post("/validate")
async def validate_excel(file: UploadFile = File(...), mapping: Optional[str] = Form(None)):
    """v213.134 — Pre-flight data-quality report for a JewelStep Excel.

    Parses the file through the SAME `extract_sales_row` pipeline as /upload
    but DOES NOT save anything. Surfaces rows that would be silently skipped
    (missing branch), saved with caveats (missing/unreadable date, blank
    salesperson, synthetic invoice) or auto-sanitised (implausible profit) so
    the user can fix the source file before committing. Read-only — exempt
    from preview Safety Mode. pt.282 — returns `column_inference` when the
    sheet has no usable header row (optionally re-checked with a `mapping`).
    """
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    try:
        from openpyxl import load_workbook
        content = await file.read()
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)

        ws, header_row_idx, headers, col_info = await resolve_sheet(wb, mapping)
        if not headers:
            tried = ", ".join(wb.sheetnames) or "(no sheets)"
            raise HTTPException(
                status_code=400,
                detail=f"Could not find a header row or recognisable data columns. Scanned sheets: {tried}."
            )

        col_map = build_col_map(headers)
        file_type = (col_info or {}).get("file_type_hint") or detect_file_type(headers)

        # pt.112 — tunable GP thresholds (Admin → Settings → GP Thresholds).
        _gp_cfg = await db.settings.find_one({"setting_type": "gp_thresholds"}, {"_id": 0})
        _warn_pct = float((_gp_cfg or {}).get("warn_gp_pct", 60))
        _cap_pct = float((_gp_cfg or {}).get("auto_cap_gp_pct", 85))
        _warn_ratio = _warn_pct / 100.0

        MAX_SAMPLES = 5
        issues: dict = {}

        def _add(key, sample):
            it = issues.get(key)
            if it is None:
                sev, label = _ISSUE_META[key]
                it = {"key": key, "severity": sev, "label": label, "count": 0, "samples": []}
                issues[key] = it
            it["count"] += 1
            if len(it["samples"]) < MAX_SAMPLES:
                it["samples"].append(sample)

        total_data_rows = 0
        valid_rows = 0
        returns = 0
        branch_set = set()
        date_min = None
        date_max = None

        for excel_row_no, row in enumerate(
            ws.iter_rows(min_row=header_row_idx + 1, values_only=True),
            start=header_row_idx + 1,
        ):
            res = _detect_row_issues(row, col_map, file_type, _warn_ratio)
            if res is None:
                continue
            issue_keys, info = res

            if info["valid"]:
                total_data_rows += 1
                valid_rows += 1
                branch_set.add(info["branch"])
                if info["is_return"]:
                    returns += 1
                if info["date_str"]:
                    if date_min is None or info["date_str"] < date_min:
                        date_min = info["date_str"]
                    if date_max is None or info["date_str"] > date_max:
                        date_max = info["date_str"]

            for key in issue_keys:
                _add(key, _issue_sample(key, excel_row_no, info))

        wb.close()

        # Warnings first (more actionable), then info; ties broken by count desc.
        issue_list = sorted(
            issues.values(),
            key=lambda x: (0 if x["severity"] == "warning" else 1, -x["count"]),
        )
        has_blocking = valid_rows == 0

        # pt.112 — reflect the LIVE thresholds in the high-GP flag's wording.
        for _it in issue_list:
            if _it["key"] == "high_gp":
                _it["label"] = (
                    f"Rows whose GP is over {_warn_pct:.0f}% of the sale — gold is judged by its making + stone margin, "
                    f"diamond/stone by the Profit column — verify the source (rows over {_cap_pct:.0f}% are auto-capped in GP reports "
                    f"until you accept them in the upload's Profit warnings list)"
                )

        return {
            "ok": not has_blocking,
            "has_blocking": has_blocking,
            "file_name": file.filename,
            "file_type": file_type,
            # pt.282 — inferred columns (None when the sheet had a full header row)
            "column_inference": ci.public_info(col_info),
            "needs_confirmation": bool(col_info and col_info["overall"] == "low"),
            "summary": {
                "total_data_rows": total_data_rows,
                "valid_rows": valid_rows,
                "returns": returns,
                "branches": sorted(branch_set),
                "date_range": {
                    "from": date_min,
                    "to": date_max,
                    "from_ddmm": _to_ddmm(date_min),
                    "to_ddmm": _to_ddmm(date_max),
                },
            },
            "issues": issue_list,
            "total_issue_rows": sum(i["count"] for i in issue_list),
            "gp_thresholds": {"warn_gp_pct": _warn_pct, "auto_cap_gp_pct": _cap_pct},
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Excel validate error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to validate Excel file: {str(e)}")


@router.post("/rejected-rows-csv")
async def rejected_rows_csv(file: UploadFile = File(...), mapping: Optional[str] = Form(None)):
    """v213.135 — Download every flagged row from a pre-flight validation as a
    CSV so HR can fix the source sheet and re-upload, instead of hunting through
    it manually. Read-only (no DB writes); exempt from Safety Mode. Reuses the
    SAME `_detect_row_issues` detection as /validate."""
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    try:
        from openpyxl import load_workbook
        content = await file.read()
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)

        ws, header_row_idx, headers, col_info = await resolve_sheet(wb, mapping)
        if not headers:
            tried = ", ".join(wb.sheetnames) or "(no sheets)"
            raise HTTPException(
                status_code=400,
                detail=f"Could not find a header row or recognisable data columns. Scanned sheets: {tried}."
            )

        col_map = build_col_map(headers)
        file_type = (col_info or {}).get("file_type_hint") or detect_file_type(headers)

        _gp_cfg = await db.settings.find_one({"setting_type": "gp_thresholds"}, {"_id": 0})
        _warn_ratio = float((_gp_cfg or {}).get("warn_gp_pct", 60)) / 100.0

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Excel Row", "Severity", "Issues", "Branch", "Date",
            "Invoice No", "Sales Person", "Sales Amount", "Net Amount", "Profit",
        ])
        flagged = 0
        for excel_row_no, row in enumerate(
            ws.iter_rows(min_row=header_row_idx + 1, values_only=True),
            start=header_row_idx + 1,
        ):
            res = _detect_row_issues(row, col_map, file_type, _warn_ratio)
            if res is None:
                continue
            issue_keys, info = res
            if not issue_keys:
                continue
            severity = "WARNING" if any(_ISSUE_META[k][0] == "warning" for k in issue_keys) else "INFO"
            issue_text = "; ".join(
                (f"GP over {_warn_ratio * 100:.0f}% of sale (verify)" if k == "high_gp" else _ISSUE_SHORT[k])
                for k in issue_keys
            )
            writer.writerow([
                excel_row_no, severity, issue_text,
                info["branch"], info["date"], info["invoice"], info["sales_person"],
                info["sales_amount"], info["net_amount"], info["profit"],
            ])
            flagged += 1

        wb.close()

        base = file.filename.rsplit(".", 1)[0] or "upload"
        safe_base = re.sub(r"[^A-Za-z0-9_-]+", "_", base)[:60] or "upload"
        fname = f"rejected_rows_{safe_base}.csv"
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "X-Rejected-Row-Count": str(flagged),
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Excel rejected-rows-csv error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate rejected-rows CSV: {str(e)}")


@router.post("/admin/dedup-sales")
async def dedup_sales_data():
    """Backfill fingerprints and remove duplicate sales records.
    Safe to run multiple times. Run on production after deployment."""
    import hashlib as hl

    # Step 1: Backfill fingerprints for records that don't have them
    backfilled = 0
    cursor = db[SALES_COLLECTION].find({"row_fingerprint": {"$exists": False}})
    async for doc in cursor:
        fp_str = f"{doc.get('date','')}|{doc.get('branch','')}|{doc.get('sales_person','')}|{doc.get('article_type','')}|{doc.get('gross_wt',0)}|{doc.get('sales_amount',0)}|{doc.get('net_amount',0)}|{doc.get('profit',0)}|{doc.get('collected_making',0)}"
        fp = hl.md5(fp_str.encode()).hexdigest()
        await db[SALES_COLLECTION].update_one({"_id": doc["_id"]}, {"$set": {"row_fingerprint": fp}})
        backfilled += 1

    # Step 2: Find and remove duplicates (keep first of each fingerprint)
    pipeline = [
        {"$group": {"_id": "$row_fingerprint", "count": {"$sum": 1}, "ids": {"$push": "$_id"}}},
        {"$match": {"count": {"$gt": 1}}}
    ]
    removed = 0
    async for d in db[SALES_COLLECTION].aggregate(pipeline):
        ids_to_delete = d["ids"][1:]
        await db[SALES_COLLECTION].delete_many({"_id": {"$in": ids_to_delete}})
        removed += len(ids_to_delete)
    _invalidate_dashboard_cache()

    # Step 3: Create index
    await db[SALES_COLLECTION].create_index("row_fingerprint")

    total = await db[SALES_COLLECTION].count_documents({})
    return {
        "fingerprints_backfilled": backfilled,
        "duplicates_removed": removed,
        "total_records_remaining": total,
        "message": f"Dedup complete. Backfilled {backfilled}, removed {removed} duplicates."
    }



# ============== QUERY ENDPOINTS ==============

@router.get("/sales-data")
async def get_sales_data(
    from_date: str = Query(..., description="Start date YYYY-MM-DD"),
    to_date: str = Query(..., description="End date YYYY-MM-DD"),
    branch: Optional[str] = Query(None, description="Filter by branch"),
    article_types: Optional[str] = Query(None, description="Comma-separated article types e.g. GJW,GCGB,DJW"),
    cap_gold: bool = Query(True, description="Apply the implausible-GP guard to GOLD rows too (default on; mirrors Sales Dashboard)")
):
    """
    Query aggregated sales data for a date range.
    Returns summary, branch totals, and per-salesperson breakdown.
    """
    match_filter = {
        "$or": [
            {"date": {"$gte": from_date, "$lte": to_date}},
            {"date": None}
        ]
    }
    if branch:
        match_filter["branch"] = branch.upper()
    if article_types:
        types_list = [t.strip().upper() for t in article_types.split(",") if t.strip()]
        if types_list:
            match_filter["article_type"] = {"$in": types_list}

    # Categories whose gross weight counts as "gold weight" — only pure gold articles
    GOLD_WEIGHT_TYPES = {"GJW", "GCGB"}
    # Categories treated as "value sales" (studded — all non-gold article types)
    VALUE_SALES_TYPES = {"DJW", "PRJW", "UDJW", "PTJW"}

    # pt.188 — cap_gold (default ON): guard GOLD rows too (mirrors the Sales
    # Dashboard's SAFE_GP_EXPR). With cap_gold OFF the gold making-margin passes
    # through raw (legacy behaviour). Studded is always guarded either way.
    # Both expressions honour the reclaim whitelist inside gp_expr.
    if cap_gold:
        _row_gp_expr = SAFE_GP_EXPR
    else:
        _row_gp_expr = {"$cond": [
            {"$in": ["$article_type", ["GJW", "GCGB"]]},
            {"$add": [
                {"$subtract": [{"$ifNull": ["$collected_making", 0]}, {"$ifNull": ["$making_cost", 0]}]},
                {"$subtract": [{"$ifNull": ["$stone_collected", 0]}, {"$ifNull": ["$stone_cost", 0]}]},
            ]},
            GUARDED_RAW_GP_EXPR,
        ]}

    pipeline = [
        {"$match": match_filter},
        {"$addFields": {"_row_gp": _row_gp_expr}},
        {"$facet": {
            "by_sp_cat": [
                {"$group": {
                    "_id": {
                        "sp": "$sales_person",
                        "cat": "$article_type",
                        "branch": "$branch"
                    },
                    "invoices": {"$addToSet": "$invoice_no"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_wt": {"$sum": "$net_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": "$_row_gp"},
                    "pcs": {"$sum": "$pcs"},
                    "diamond_carat": {"$sum": "$diamond_carat"},
                    "gemstone_carat": {"$sum": "$gemstone_carat"}
                }}
            ],
            "by_branch": [
                {"$group": {
                    "_id": "$branch",
                    "invoices": {"$addToSet": "$invoice_no"},
                    "salespeople": {"$addToSet": "$sales_person"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_wt": {"$sum": "$net_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": "$_row_gp"}
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "overall": [
                {"$group": {
                    "_id": None,
                    "invoices": {"$addToSet": "$invoice_no"},
                    "salespeople": {"$addToSet": "$sales_person"},
                    "branches": {"$addToSet": "$branch"},
                    "dates": {"$addToSet": "$date"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "net_wt": {"$sum": "$net_wt"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "collected_making": {"$sum": "$collected_making"},
                    "profit": {"$sum": "$_row_gp"}
                }}
            ],
            "gold_weight": [
                {"$match": {"$or": [
                    {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}},
                    {"file_type": "gold"}
                ]}},
                {"$group": {"_id": None, "gross_wt": {"$sum": "$gross_wt"}, "gold_making_profit": {"$sum": "$collected_making"}, "gold_making_cost": {"$sum": {"$ifNull": ["$making_cost", 0]}}, "gold_stone_collected": {"$sum": {"$ifNull": ["$stone_collected", 0]}}, "gold_stone_cost": {"$sum": {"$ifNull": ["$stone_cost", 0]}}}}
            ],
            "gold_gp": [
                {"$match": {"$or": [
                    {"article_type": {"$in": list(GOLD_WEIGHT_TYPES)}},
                    {"file_type": "gold"}
                ]}},
                {"$group": {"_id": None, "profit": {"$sum": "$_row_gp"}}}
            ],
            # pt.277 — silver (SJW/SCSB) headline weight, split from gold
            "silver_weight": [
                {"$match": {"article_type": {"$in": list(SILVER_TYPES)}}},
                {"$group": {"_id": None, "gross_wt": {"$sum": "$gross_wt"}, "net_amount": {"$sum": "$net_amount"}, "invoices": {"$addToSet": "$invoice_no"}}}
            ],
            "diamond_profit_facet": [
                {"$match": {"file_type": {"$ne": "gold"}}},
                {"$group": {"_id": None, "profit": {"$sum": "$_row_gp"}}}
            ],
            "value_sales": [
                {"$match": {"article_type": {"$in": list(VALUE_SALES_TYPES)}}},
                {"$group": {"_id": None, "net_amount": {"$sum": "$net_amount"}, "sales_amount": {"$sum": "$sales_amount"}}}
            ],
            "studded_by_type": [
                {"$match": {"article_type": {"$in": list(VALUE_SALES_TYPES)}}},
                {"$group": {"_id": "$article_type", "net_amount": {"$sum": "$net_amount"}}}
            ]
        }}
    ]

    result = await db[SALES_COLLECTION].aggregate(pipeline).to_list(None)
    facets = result[0] if result else {"by_sp_cat": [], "by_branch": [], "overall": [], "gold_weight": [], "value_sales": []}

    # Build overall summary
    overall = facets["overall"][0] if facets["overall"] else {}
    gold_wt_data = facets["gold_weight"][0] if facets.get("gold_weight") else {}
    diamond_profit_data = facets["diamond_profit_facet"][0] if facets.get("diamond_profit_facet") else {}
    value_sales_data = facets["value_sales"][0] if facets.get("value_sales") else {}

    # Gross Profit = Gold Gross Profit (making + stone) + Diamond Profit
    # (matches /v2/dashboard: gold_gross = making + stone, diamond = guarded raw).
    gold_collected = round(gold_wt_data.get("gold_making_profit", 0), 2)
    gold_cost = round(gold_wt_data.get("gold_making_cost", 0), 2) if "gold_making_cost" in gold_wt_data else 0
    gold_making_profit = round(gold_collected - gold_cost, 2)
    gold_stone_profit = round(gold_wt_data.get("gold_stone_collected", 0) - gold_wt_data.get("gold_stone_cost", 0), 2)
    # pt.188 — gold_gross_profit reflects the implausible-GP guard when cap_gold
    # is on (per-row `_row_gp` sum). With cap_gold off it equals making+stone
    # (summation is linear so the guarded facet returns the same total).
    gold_gp_data = facets["gold_gp"][0] if facets.get("gold_gp") else {}
    gold_gross_profit = round(gold_gp_data.get("profit", gold_making_profit + gold_stone_profit), 2)
    diamond_profit_val = round(diamond_profit_data.get("profit", 0), 2)
    combined_profit = round(gold_gross_profit + diamond_profit_val, 2)

    # Average Sale per Day - based on actual days with data
    data_dates = overall.get("dates", [])
    num_days = len([d for d in data_dates if d]) if data_dates else 0
    if num_days == 0:
        from datetime import date as date_type
        try:
            d_from = date_type.fromisoformat(from_date)
            d_to = date_type.fromisoformat(to_date)
            num_days = max((d_to - d_from).days + 1, 1)
        except Exception:
            num_days = 1
    total_sales_val = round(overall.get("sales_amount", 0), 2)
    turnover_net_val = round(overall.get("net_amount", 0), 2)
    gold_gross_wt_val = round(gold_wt_data.get("gross_wt", 0), 3)
    silver_wt_data = facets["silver_weight"][0] if facets.get("silver_weight") else {}
    silver_gross_wt_val = round(silver_wt_data.get("gross_wt", 0), 3)
    avg_sale_per_day = round(total_sales_val / num_days, 2) if total_sales_val > 0 else 0
    avg_turnover_per_day = round(turnover_net_val / num_days, 2) if turnover_net_val > 0 else 0
    avg_weight_per_day = round(gold_gross_wt_val / num_days, 3) if gold_gross_wt_val > 0 else 0
    avg_silver_weight_per_day = round(silver_gross_wt_val / num_days, 3) if silver_gross_wt_val > 0 else 0

    ARTICLE_LABELS = {
        "DJW": "Diamond Jewellery", "PRJW": "Precious Stone",
        "UDJW": "Uncut Diamond", "PTJW": "Platinum Jewellery"
    }
    studded_breakdown = {
        ARTICLE_LABELS.get(s["_id"], s["_id"]): round(s.get("net_amount", 0), 2)
        for s in facets.get("studded_by_type", [])
    }

    summary = {
        "total_sales": total_sales_val,
        "total_gross_wt": round(overall.get("gross_wt", 0), 3),
        "gold_gross_wt": round(gold_wt_data.get("gross_wt", 0), 3),
        "silver_gross_wt": silver_gross_wt_val,
        "silver_turnover": round(silver_wt_data.get("net_amount", 0), 2),
        "silver_bills": len(silver_wt_data.get("invoices", [])),
        "avg_silver_weight_per_day": avg_silver_weight_per_day,
        "diamond_silver_value": round(value_sales_data.get("net_amount", 0), 2),
        "studded_breakdown": studded_breakdown,
        "diamond_silver_sales": round(value_sales_data.get("sales_amount", 0), 2),
        "turnover_net": round(overall.get("net_amount", 0), 2),
        "total_profit": combined_profit,
        "gold_making_profit": gold_making_profit,
        "gold_stone_profit": gold_stone_profit,
        "gold_gross_profit": gold_gross_profit,
        "diamond_profit": diamond_profit_val,
        "total_bills": len(overall.get("invoices", [])),
        "total_collected_making": round(overall.get("collected_making", 0), 2),
        "total_salespeople": len(overall.get("salespeople", [])),
        "total_branches": len(overall.get("branches", [])),
        "average_sale_per_day": avg_sale_per_day,
        "avg_turnover_per_day": avg_turnover_per_day,
        "avg_weight_per_day": avg_weight_per_day,
        "num_days": num_days
    }

    # Build branch totals
    branch_totals = []
    for b in facets["by_branch"]:
        branch_totals.append({
            "branch": b["_id"],
            "bills": len(b["invoices"]),
            "salespeople_count": len(b["salespeople"]),
            "gross_wt": round(b["gross_wt"], 3),
            "net_wt": round(b["net_wt"], 3),
            "sales_amount": round(b["sales_amount"], 2),
            "turnover_net": round(b["net_amount"], 2),
            "collected_making": round(b["collected_making"], 2),
            "profit": round(b["profit"], 2)
        })

    # Build per-salesperson with category breakdown
    sp_map = {}
    for row in facets["by_sp_cat"]:
        sp_name = row["_id"]["sp"]
        cat = row["_id"]["cat"]
        br = row["_id"]["branch"]

        if sp_name not in sp_map:
            sp_map[sp_name] = {
                "sales_person": sp_name,
                "branch": br,
                "categories": {},
                "total_bills": 0,
                "total_gross_wt": 0,
                "total_net_wt": 0,
                "total_sales_amount": 0,
                "total_net_amount": 0,
                "total_collected_making": 0,
                "total_profit": 0
            }

        sp = sp_map[sp_name]
        bills = len(row["invoices"])
        cat_data = {
            "article_type": cat,
            "bills": bills,
            "gross_wt": round(row["gross_wt"], 3),
            "net_wt": round(row["net_wt"], 3),
            "sales_amount": round(row["sales_amount"], 2),
            "net_amount": round(row["net_amount"], 2),
            "collected_making": round(row["collected_making"], 2),
            "profit": round(row["profit"], 2),
            "pcs": row["pcs"],
            "diamond_carat": round(row.get("diamond_carat", 0), 3),
            "gemstone_carat": round(row.get("gemstone_carat", 0), 3)
        }
        sp["categories"][cat] = cat_data
        sp["total_bills"] += bills
        sp["total_gross_wt"] += row["gross_wt"]
        sp["total_net_wt"] += row["net_wt"]
        sp["total_sales_amount"] += row["sales_amount"]
        sp["total_net_amount"] += row["net_amount"]
        sp["total_collected_making"] += row["collected_making"]
        sp["total_profit"] += row["profit"]

    # Round and sort
    salespeople = []
    for sp in sp_map.values():
        sp["total_gross_wt"] = round(sp["total_gross_wt"], 3)
        sp["total_net_wt"] = round(sp["total_net_wt"], 3)
        sp["total_sales_amount"] = round(sp["total_sales_amount"], 2)
        sp["total_net_amount"] = round(sp["total_net_amount"], 2)
        sp["total_collected_making"] = round(sp["total_collected_making"], 2)
        sp["total_profit"] = round(sp["total_profit"], 2)
        salespeople.append(sp)

    salespeople.sort(key=lambda x: x["total_sales_amount"], reverse=True)

    return {
        "from_date": from_date,
        "to_date": to_date,
        "branch_filter": branch,
        "cap_gold": cap_gold,
        "summary": summary,
        "branch_totals": branch_totals,
        "salespeople": salespeople
    }


# ============================================================================
# GP EXCLUSIONS — transparency for the implausible-GP guard (pt.188)
# ----------------------------------------------------------------------------
# The Sales Analysis GP guards every row: a STUDDED row is capped when its raw
# Excel `profit` > cap% of net; a GOLD row is capped when its making+stone
# margin > cap% of net (cap_gold, mirroring SAFE_GP_EXPR). A RECLAIMED
# (whitelisted) barcode is never capped. This endpoint lists exactly which
# rows are capped so admins can reconcile, preview a different cap (`cap_pct`),
# and see a store-by-store breakdown.
# ============================================================================

_GP_ARTICLE_LABELS = {
    "DJW": "Diamond Jewellery", "PRJW": "Precious Stone",
    "UDJW": "Uncut Diamond", "PTJW": "Platinum Jewellery",
    "GJW": "Gold Jewellery", "GCGB": "Gold Coins/Bars",
}


def _gp_exclusion_match(from_date, to_date, branch, article_types):
    match_filter = {"date": {"$gte": from_date, "$lte": to_date}}
    if branch:
        match_filter["branch"] = branch.upper()
    if article_types:
        types_list = [t.strip().upper() for t in article_types.split(",") if t.strip()]
        if types_list:
            match_filter["article_type"] = {"$in": types_list}
    return match_filter


def _gp_exclusion_stages(match_filter, ratio, whitelist):
    """Aggregation stages (up to the computed exclusion fields). Mirrors
    SAFE_GP_EXPR: for GOLD rows the primary GP is the making+stone margin; for
    STUDDED rows it is the raw Excel profit. A row is capped when net > 0 AND
    primary > cap% of net AND the barcode is NOT reclaimed (whitelisted)."""
    making = {"$add": [
        {"$subtract": [{"$ifNull": ["$collected_making", 0]}, {"$ifNull": ["$making_cost", 0]}]},
        {"$subtract": [{"$ifNull": ["$stone_collected", 0]}, {"$ifNull": ["$stone_cost", 0]}]},
    ]}
    return [
        {"$match": match_filter},
        {"$addFields": {
            "_is_gold": {"$in": ["$article_type", ["GJW", "GCGB"]]},
            "_net": {"$ifNull": ["$net_amount", 0]},
            "_raw": {"$ifNull": ["$profit", 0]},
            "_making": making,
            "_wl": {"$in": [{"$toUpper": {"$ifNull": ["$barcode", ""]}}, whitelist]},
        }},
        {"$addFields": {
            "_primary": {"$cond": ["$_is_gold", "$_making", "$_raw"]},
            "_alt": {"$cond": ["$_is_gold", "$_raw", "$_making"]},
            "_ceil": {"$multiply": [ratio, "$_net"]},
        }},
        {"$match": {"$expr": {"$and": [
            {"$gt": ["$_net", 0]},
            {"$gt": ["$_primary", "$_ceil"]},
            {"$eq": ["$_wl", False]},
            {"$not": [{"$in": ["$article_type", SILVER_GUARD_EXEMPT]}]},  # pt.296 — silver never capped
        ]}}},
        {"$addFields": {"_capped": {"$cond": [
            {"$and": [{"$gte": ["$_alt", 0]}, {"$lte": ["$_alt", "$_ceil"]}]},
            "$_alt",
            0,
        ]}}},
        {"$addFields": {"_excluded": {"$subtract": ["$_primary", "$_capped"]}}},
    ]


# ───────────────────────── pt.319 — per-upload "Profit warnings" review ─────────────────────────
from helpers.gp_flags import gp_flag_stages as _gp_flag_stages  # pt.358 — shared with staff card / audit / alerts


async def _gp_flag_counts(batch_ids: list) -> dict:
    out: dict = {}
    stages = _gp_flag_stages({"upload_batch_id": {"$in": list(batch_ids)}}, get_gp_plausible_ratio(), get_gp_whitelist())
    async for g in db[SALES_COLLECTION].aggregate(stages + [{"$group": {"_id": {"b": "$upload_batch_id", "s": "$_status"}, "n": {"$sum": 1}}}]):
        d = out.setdefault(g["_id"]["b"], {"open": 0, "total": 0, "accepted": 0, "reclaimed": 0})
        d["total"] += g["n"]
        d["open" if g["_id"]["s"] == "capped" else g["_id"]["s"]] += g["n"]
    return out


GP_TRUST_MANAGERS = {"107", "007", "superadmin"}


async def _can_trust_gp(request: Request) -> dict:
    """107 / 007 / SuperAdmin (as Reclaim), portal admins and the Finance HOD(s) / procurement finance approvers."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    eid = str(actor.get("employee_id") or "")
    role = (actor.get("role") or "").lower()
    dept = (actor.get("department") or "").upper()
    if eid in GP_TRUST_MANAGERS or role in ("superadmin", "admin"):
        return actor
    if role == "hod" and ("FINANCE" in dept or "ACCOUNT" in dept):
        return actor
    ps = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "finance_ids": 1}) or {}
    if eid in {str(x) for x in (ps.get("finance_ids") or [])}:
        return actor
    raise HTTPException(status_code=403, detail="Only Tharique, Javeed, a Finance HOD or an admin can accept a row's profit")


_DIRECTOR_ROLES = ("director", "zonal_director", "cluster_director")


async def _trust_actor(request: Request) -> tuple:
    """(actor, scope) — scope None = may accept ANY row (GP managers / admins); a set of normalized
    branches = a store / zonal director may accept rows in their own branches only (pt.359)."""
    try:
        return await _can_trust_gp(request), None
    except HTTPException as e:
        if e.status_code == 401:
            raise
    from helpers.session_auth import current_actor
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    actor = dict(current_actor(request) or {})
    if (actor.get("role") or "").lower() in _DIRECTOR_ROLES:
        allowed = await get_user_allowed_branches(db, str(actor.get("employee_id") or ""))
        if allowed is None:
            return actor, None
        return actor, {normalize_branch(b) or b for b in allowed}
    raise HTTPException(status_code=403, detail="Only Tharique, Javeed, Finance, admins or the store's director can accept a bill's profit")


def _in_scope(scope, branch) -> bool:
    from helpers.branch_scope import normalize_branch
    return scope is None or (normalize_branch(branch or "") or branch) in scope


def _gp_flag_row_project():
    return {"$project": {
        "_id": 0, "row_fingerprint": 1, "branch": 1, "date": 1, "invoice_no": {"$ifNull": ["$invoice_no", ""]}, "sales_person": 1,
        "barcode": {"$ifNull": ["$barcode", ""]}, "product": {"$ifNull": ["$product", ""]}, "article_type": 1, "category": {"$ifNull": ["$category", ""]},
        "is_gold": "$_is_gold", "net_amount": {"$round": ["$_net", 2]}, "sales_amount": {"$round": [{"$ifNull": ["$sales_amount", 0]}, 2]},
        "collected_making": {"$round": [{"$ifNull": ["$collected_making", 0]}, 2]}, "making_cost": {"$round": [{"$ifNull": ["$making_cost", 0]}, 2]},
        "stone_collected": {"$round": [{"$ifNull": ["$stone_collected", 0]}, 2]}, "stone_cost": {"$round": [{"$ifNull": ["$stone_cost", 0]}, 2]},
        "excel_profit": {"$round": ["$_raw", 2]}, "formula_gp": {"$round": ["$_making", 2]}, "gp_used": {"$round": ["$_primary", 2]},
        "gp_pct": {"$round": [{"$multiply": [{"$divide": ["$_primary", "$_net"]}, 100]}, 1]},
        "counted_now": {"$round": ["$_capped", 2]}, "excluded_profit": {"$round": ["$_excluded", 2]}, "status": "$_status",
        "gp_trusted_by": 1, "gp_trusted_by_name": 1, "gp_trusted_at": 1, "gp_trusted_note": 1,
    }}


@router.get("/uploads/{batch_id}/gp-flags")
async def get_upload_gp_flags(batch_id: str, request: Request):
    """pt.319 — every row of ONE upload whose GP (gold: making + stone margin · studded: Profit column) exceeds the auto-cap % of its net sale,
    with what the reports count right now and whether it was accepted (gp_trusted) or reclaimed (barcode whitelist)."""
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    hist = await db[UPLOAD_HISTORY].find_one({"upload_id": batch_id}, {"_id": 0, "file_name": 1, "file_type": 1, "created_at": 1, "date_range": 1})
    if not hist:
        raise HTTPException(status_code=404, detail="Upload not found")
    ratio = get_gp_plausible_ratio()
    stages = _gp_flag_stages({"upload_batch_id": batch_id}, ratio, get_gp_whitelist())
    rows = await db[SALES_COLLECTION].aggregate(stages + [{"$sort": {"_status": 1, "_excluded": -1}}, {"$limit": 2000}, _gp_flag_row_project()]).to_list(2000)
    for r in rows:
        r["article_label"] = _GP_ARTICLE_LABELS.get(r.get("article_type"), r.get("article_type") or "")
        r["date_ddmm"] = _to_ddmm(r.get("date"))
        r["gp_basis"] = "making + stone margin" if r.get("is_gold") else "Profit column"
    counts = {"total": len(rows), "open": sum(1 for r in rows if r["status"] == "capped"), "accepted": sum(1 for r in rows if r["status"] == "accepted"),
              "reclaimed": sum(1 for r in rows if r["status"] == "reclaimed"),
              "excluded_profit": round(sum(r["excluded_profit"] for r in rows), 2), "gold": sum(1 for r in rows if r["is_gold"]), "studded": sum(1 for r in rows if not r["is_gold"])}
    can = False
    scope = set()
    try:
        _, scope = await _trust_actor(request)
        can = True
    except HTTPException:
        can = False
    for r in rows:
        r["can_accept"] = can and _in_scope(scope, r.get("branch"))
    return {"batch_id": batch_id, "file_name": hist.get("file_name"), "file_type": hist.get("file_type"), "uploaded_at": hist.get("created_at"), "date_range": hist.get("date_range"),
            "cap_pct": round(ratio * 100, 1), "counts": counts, "rows": rows, "can_trust": can and scope is None, "can_accept_some": can,
            "viewer": str(actor.get("employee_id") or "")}


class GpTrustIn(BaseModel):
    row_fingerprint: str
    trusted: bool = True
    note: Optional[str] = None


@router.post("/rows/gp-trust")
async def set_row_gp_trust(body: GpTrustIn, request: Request):
    """pt.319 — accept ONE sale row as genuine ("Count full profit"): its real profit counts in store AND incentive GP. `trusted:false` undoes it.
    pt.359 — a store / zonal director may do this for bills in their own branches."""
    actor, scope = await _trust_actor(request)
    row = await db[SALES_COLLECTION].find_one({"row_fingerprint": body.row_fingerprint}, {"_id": 0, "invoice_no": 1, "barcode": 1, "product": 1, "branch": 1, "date": 1, "upload_batch_id": 1,
                                                                                        "net_amount": 1, "profit": 1, "gp_trusted": 1})
    if not row:
        raise HTTPException(status_code=404, detail="Sale row not found")
    if not _in_scope(scope, row.get("branch")):
        raise HTTPException(status_code=403, detail=f"You may only accept bills in your own branch(es) — this bill is {row.get('branch')}")
    now = datetime.now(timezone.utc)
    eid = str(actor.get("employee_id") or "")
    if body.trusted:
        upd = {"$set": {"gp_trusted": True, "gp_trusted_by": eid, "gp_trusted_by_name": actor.get("name") or eid, "gp_trusted_at": now.isoformat(), "gp_trusted_note": (body.note or "").strip()}}
    else:
        upd = {"$unset": {"gp_trusted": "", "gp_trusted_by": "", "gp_trusted_by_name": "", "gp_trusted_at": "", "gp_trusted_note": ""}}
    await db[SALES_COLLECTION].update_one({"row_fingerprint": body.row_fingerprint}, upd)
    await db.gp_trust_audit.insert_one({"action": "accept" if body.trusted else "undo", "row_fingerprint": body.row_fingerprint, "invoice_no": row.get("invoice_no"), "barcode": row.get("barcode"),
                                        "product": row.get("product"), "branch": row.get("branch"), "date": row.get("date"), "upload_batch_id": row.get("upload_batch_id"),
                                        "net_amount": row.get("net_amount"), "profit": row.get("profit"), "note": (body.note or "").strip(), "changed_by": eid,
                                        "changed_by_name": actor.get("name") or eid, "timestamp": now.isoformat(), "timestamp_display": (now + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M")})
    try:
        await log_audit(action="gp_row_trust" if body.trusted else "gp_row_trust_undo", employee_id=eid,
                        details=f"{'Accepted' if body.trusted else 'Un-accepted'} full profit on {row.get('invoice_no')} ({row.get('barcode')}) · {row.get('branch')} {_to_ddmm(row.get('date'))}")
    except Exception as _e:  # noqa: BLE001
        logger.warning(f"[gp-trust] audit failed: {_e}")
    counts = (await _gp_flag_counts([row.get("upload_batch_id")])).get(row.get("upload_batch_id")) if row.get("upload_batch_id") else None
    return {"ok": True, "row_fingerprint": body.row_fingerprint, "status": "accepted" if body.trusted else "capped", "counts": counts,
            "message": ("Full profit now counts in store and incentive GP for this row." if body.trusted else "Row is capped again by the implausible-GP guard.")}


@router.get("/gp-exclusions")
async def get_gp_exclusions(
    from_date: str = Query(..., description="Start date YYYY-MM-DD"),
    to_date: str = Query(..., description="End date YYYY-MM-DD"),
    branch: Optional[str] = Query(None, description="Filter by branch"),
    article_types: Optional[str] = Query(None, description="Comma-separated article types"),
    format: str = Query("json", description="json | csv"),
    limit: int = Query(500, description="Max detail rows returned in JSON"),
    cap_pct: Optional[float] = Query(None, description="Preview a different cap % (1-100) without persisting"),
):
    """List every row (studded + gold) whose GP is auto-capped by the
    implausible-GP guard. Read-only. `cap_pct` previews the impact at a
    hypothetical cap without persisting anything.

    JSON: {auto_cap_pct, effective_pct, is_preview, summary, gold_summary,
           studded_summary, by_category[], by_branch[], rows[], whitelist[]}
    CSV : one row per excluded invoice line (finance download).
    """
    live_ratio = get_gp_plausible_ratio()
    if cap_pct is not None:
        try:
            r = float(cap_pct)
        except (TypeError, ValueError):
            r = live_ratio * 100
        r = min(100.0, max(1.0, r))
        ratio = r / 100.0
        is_preview = True
    else:
        ratio = live_ratio
        is_preview = False

    whitelist = get_gp_whitelist()
    match_filter = _gp_exclusion_match(from_date, to_date, branch, article_types)
    base_stages = _gp_exclusion_stages(match_filter, ratio, whitelist)

    row_project = {"$project": {
        "_id": 0,
        "branch": 1,
        "date": 1,
        "barcode": {"$ifNull": ["$barcode", ""]},
        "product": {"$ifNull": ["$product", ""]},
        "article_type": 1,
        "category": {"$ifNull": ["$category", ""]},
        "invoice_no": {"$ifNull": ["$invoice_no", ""]},
        "is_gold": "$_is_gold",
        "net_amount": {"$round": ["$_net", 2]},
        "raw_profit": {"$round": ["$_primary", 2]},
        "capped_gp": {"$round": ["$_capped", 2]},
        "excluded_profit": {"$round": ["$_excluded", 2]},
        "gp_pct": {"$round": [{"$cond": [
            {"$gt": ["$_net", 0]}, {"$multiply": [{"$divide": ["$_primary", "$_net"]}, 100]}, 0,
        ]}, 1]},
    }}

    if format.lower() == "csv":
        cursor = db[SALES_COLLECTION].aggregate(
            base_stages + [{"$sort": {"_excluded": -1}}, row_project]
        )
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Type", "Branch", "Date", "Barcode", "Product", "Category", "Article Type",
            "Net Sale (AED)", "Uncapped GP (AED)", "GP %",
            "Capped GP Used (AED)", "Excluded Profit (AED)",
        ])
        count = 0
        async for r in cursor:
            writer.writerow([
                "Gold" if r.get("is_gold") else "Studded",
                r.get("branch", ""), _to_ddmm(r.get("date")), r.get("barcode", ""),
                r.get("product", ""), r.get("category", ""),
                _GP_ARTICLE_LABELS.get(r.get("article_type"), r.get("article_type", "")),
                r.get("net_amount", 0), r.get("raw_profit", 0), r.get("gp_pct", 0),
                r.get("capped_gp", 0), r.get("excluded_profit", 0),
            ])
            count += 1
        fname = f"gp_exclusions_{from_date}_to_{to_date}.csv"  # date-fmt-ok (internal filename)
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "X-Excluded-Row-Count": str(count),
            },
        )

    _sum_group = lambda: {
        "_id": None, "rows": {"$sum": 1},
        "raw_profit": {"$sum": "$_primary"}, "capped_gp": {"$sum": "$_capped"},
        "excluded_profit": {"$sum": "$_excluded"}, "net_amount": {"$sum": "$_net"},
    }

    pipeline = base_stages + [{"$facet": {
        "rows": [{"$sort": {"_excluded": -1}}, {"$limit": max(1, int(limit))}, row_project],
        "by_category": [
            {"$group": {
                "_id": {"gold": "$_is_gold", "at": "$article_type", "cat": {"$ifNull": ["$category", ""]}},
                "rows": {"$sum": 1},
                "raw_profit": {"$sum": "$_primary"},
                "capped_gp": {"$sum": "$_capped"},
                "excluded_profit": {"$sum": "$_excluded"},
                "net_amount": {"$sum": "$_net"},
            }},
            {"$sort": {"excluded_profit": -1}},
        ],
        "by_branch": [
            {"$group": {
                "_id": "$branch",
                "rows": {"$sum": 1},
                "raw_profit": {"$sum": "$_primary"},
                "capped_gp": {"$sum": "$_capped"},
                "excluded_profit": {"$sum": "$_excluded"},
                "net_amount": {"$sum": "$_net"},
            }},
            {"$sort": {"excluded_profit": -1}},
        ],
        "overall": [{"$group": _sum_group()}],
        "overall_gold": [{"$match": {"_is_gold": True}}, {"$group": _sum_group()}],
        "overall_studded": [{"$match": {"_is_gold": False}}, {"$group": _sum_group()}],
    }}]

    result = await db[SALES_COLLECTION].aggregate(pipeline).to_list(None)
    facets = result[0] if result else {}

    def _mk_summary(facet_key):
        arr = facets.get(facet_key) or []
        ov = arr[0] if arr else {}
        return {
            "excluded_rows": int(ov.get("rows", 0)),
            "raw_profit": round(ov.get("raw_profit", 0), 2),
            "capped_gp": round(ov.get("capped_gp", 0), 2),
            "excluded_profit": round(ov.get("excluded_profit", 0), 2),
            "net_amount": round(ov.get("net_amount", 0), 2),
        }

    summary = _mk_summary("overall")
    gold_summary = _mk_summary("overall_gold")
    studded_summary = _mk_summary("overall_studded")

    by_category = [{
        "article_type": g["_id"]["at"],
        "article_label": _GP_ARTICLE_LABELS.get(g["_id"]["at"], g["_id"]["at"]),
        "category": g["_id"]["cat"],
        "is_gold": bool(g["_id"].get("gold")),
        "rows": g["rows"],
        "raw_profit": round(g.get("raw_profit", 0), 2),
        "capped_gp": round(g.get("capped_gp", 0), 2),
        "excluded_profit": round(g.get("excluded_profit", 0), 2),
        "net_amount": round(g.get("net_amount", 0), 2),
    } for g in facets.get("by_category", [])]

    by_branch = [{
        "branch": g["_id"],
        "rows": g["rows"],
        "raw_profit": round(g.get("raw_profit", 0), 2),
        "capped_gp": round(g.get("capped_gp", 0), 2),
        "excluded_profit": round(g.get("excluded_profit", 0), 2),
        "net_amount": round(g.get("net_amount", 0), 2),
    } for g in facets.get("by_branch", [])]

    rows = facets.get("rows", [])
    for r in rows:
        r["date_ddmm"] = _to_ddmm(r.get("date"))
        r["article_label"] = _GP_ARTICLE_LABELS.get(r.get("article_type"), r.get("article_type"))

    wl_doc = await db.settings.find_one({"setting_type": "gp_cap_whitelist"}, {"_id": 0}) or {}
    wl_entries = wl_doc.get("entries", [])

    return {
        "from_date": from_date,
        "to_date": to_date,
        "branch_filter": branch,
        "article_types_filter": article_types,
        "auto_cap_ratio": live_ratio,
        "auto_cap_pct": round(live_ratio * 100, 1),
        "effective_ratio": ratio,
        "effective_pct": round(ratio * 100, 1),
        "is_preview": is_preview,
        "summary": summary,
        "gold_summary": gold_summary,
        "studded_summary": studded_summary,
        "by_category": by_category,
        "by_branch": by_branch,
        "rows": rows,
        "rows_returned": len(rows),
        "rows_truncated": summary["excluded_rows"] > len(rows),
        "rows_limit": int(limit),
        "whitelist": wl_entries,
        "whitelist_count": len(wl_doc.get("barcodes", [])),
    }



@router.get("/date-range")
async def get_date_range():
    """Get the earliest and latest dates in the saved sales data."""
    pipeline = [
        {"$facet": {
            "dated": [
                {"$match": {"date": {"$ne": None}}},
                {"$group": {
                    "_id": None,
                    "min_date": {"$min": "$date"},
                    "max_date": {"$max": "$date"},
                }}
            ],
            "totals": [
                {"$group": {
                    "_id": None,
                    "total_records": {"$sum": 1},
                    "branches": {"$addToSet": "$branch"}
                }}
            ]
        }}
    ]
    result = await db[SALES_COLLECTION].aggregate(pipeline).to_list(None)
    if not result:
        return {"min_date": None, "max_date": None, "total_records": 0, "branches": []}

    r = result[0]
    dated = r.get("dated", [{}])
    totals = r.get("totals", [{}])
    d = dated[0] if dated else {}
    t = totals[0] if totals else {}
    return {
        "min_date": d.get("min_date"),
        "max_date": d.get("max_date"),
        "total_records": t.get("total_records", 0),
        "branches": sorted(t.get("branches", []))
    }


@router.get("/branches")
async def get_branches():
    """Get all unique branches in the sales data (+ every ACTIVE store from Branch Management — pt.446, so a new store is
    pickable in the Sales Dashboard / targets before its first sales file). pt.486 — every spelling is folded to its
    canonical store name, so 'SILVER - MUSAFFAH' / 'SILVER-MUSAFFAH' / 'SILVER-MUSSAFAH' list once."""
    from routes.sales_dashboard.core import normalize_branch as _canon
    branches = {_canon(str(b)) for b in await db[SALES_COLLECTION].distinct("branch") if b}
    async for m in db.masters.find({"master_type": "branch", "metadata.is_active": {"$ne": False}}, {"_id": 0, "value": 1}):
        v = (m.get("value") or "").strip().upper()
        if v:
            branches.add(v)
    return {"branches": sorted(branches)}


@router.get("/monthly-trends")
async def get_monthly_trends(
    from_date: str = Query(...),
    to_date: str = Query(...),
    branch: Optional[str] = Query(None)
):
    """Monthly aggregated sales data for trend charts."""
    match_filter = {
        "$or": [
            {"date": {"$gte": from_date, "$lte": to_date}},
            {"date": None}
        ]
    }
    if branch:
        match_filter["branch"] = branch.upper()

    pipeline = [
        {"$match": match_filter},
        {"$addFields": {"month_key": {"$substr": ["$date", 0, 7]}}},
        {"$group": {
            "_id": {"month": "$month_key", "branch": "$branch"},
            "sales_amount": {"$sum": "$sales_amount"},
            "net_amount": {"$sum": "$net_amount"},
            "profit": {"$sum": "$profit"},
            "gross_wt": {"$sum": "$gross_wt"},
            "invoices": {"$addToSet": "$invoice_no"}
        }},
        {"$sort": {"_id.month": 1}}
    ]

    rows = await db[SALES_COLLECTION].aggregate(pipeline).to_list(None)

    # Group by month
    months_map = {}
    for r in rows:
        mk = r["_id"]["month"]
        br = r["_id"]["branch"]
        if mk not in months_map:
            months_map[mk] = {"month": mk, "sales_amount": 0, "net_amount": 0, "profit": 0, "gross_wt": 0, "bills": 0, "branches": {}}
        m = months_map[mk]
        bills = len(r["invoices"])
        m["sales_amount"] += r["sales_amount"]
        m["net_amount"] += r["net_amount"]
        m["profit"] += r["profit"]
        m["gross_wt"] += r["gross_wt"]
        m["bills"] += bills
        m["branches"][br] = {
            "sales_amount": round(r["sales_amount"], 2),
            "net_amount": round(r["net_amount"], 2),
            "profit": round(r["profit"], 2),
            "gross_wt": round(r["gross_wt"], 3),
            "bills": bills
        }

    months = []
    for mk in sorted(months_map.keys()):
        m = months_map[mk]
        m["sales_amount"] = round(m["sales_amount"], 2)
        m["net_amount"] = round(m["net_amount"], 2)
        m["profit"] = round(m["profit"], 2)
        m["gross_wt"] = round(m["gross_wt"], 3)
        months.append(m)

    return {"months": months}



def _upload_kind(doc: dict) -> str:
    """gold | diamond | silver — silver files come through the gold template but only carry SILVER - … branches."""
    if (doc.get("file_type") or "") == "diamond_stone":
        return "diamond"
    branches = [str(b or "").upper() for b in (doc.get("branches") or [])]
    if branches and all(b.startswith("SILVER") for b in branches):
        return "silver"
    if not branches and "SILVER" in (doc.get("file_name") or "").upper():
        return "silver"
    return "gold"


@router.get("/history")
async def get_upload_history(limit: int = 10, offset: int = 0, kind: str = "", q: str = ""):
    """Get recent Excel upload history with resolved uploader name.
    pt.387 — `kind` filter (gold | diamond | silver), `q` (file name / dd/mm date), `offset` + `total` for "Show more"."""
    kind = (kind or "").strip().lower()
    needle = (q or "").strip().lower()
    all_docs = []
    async for doc in db[UPLOAD_HISTORY].find({}, {"column_health": 0, "column_mapping": 0, "warnings": 0}).sort("created_at", -1):
        doc["id"] = str(doc.pop("_id"))
        doc["kind"] = _upload_kind(doc)
        if kind and kind != "all" and doc["kind"] != kind:
            continue
        if needle:
            dr = doc.get("date_range") or {}
            hay = " ".join([str(doc.get("file_name") or ""), str(dr.get("from") or ""), str(dr.get("to") or ""), str(doc.get("created_at") or "")[:10],
                            " ".join(doc.get("branches") or [])]).lower()
            # allow dd/mm or dd/mm/yyyy searches against the ISO dates
            m = re.match(r"^(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?$", needle)
            if m:
                iso = f"-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
                if iso not in hay:
                    continue
            elif needle not in hay:
                continue
        all_docs.append(doc)
    total = len(all_docs)
    uploads = all_docs[max(0, offset):max(0, offset) + max(1, min(limit, 200))]

    # v212.5 (18/05/2026): resolve `created_by` (employee_id) to the friendly
    # display "Name (id)" — historical records that stored "SUPERADMIN" still
    # render as "SUPERADMIN" but any new upload with a real employee_id gets
    # a proper name. Batched in one query for efficiency.
    emp_ids = sorted({
        (d.get("created_by") or "")
        for d in uploads
        if (d.get("created_by") or "").strip()
        and (d.get("created_by") or "").upper() not in ("SUPERADMIN", "SYSTEM")
    })
    name_map: dict = {}
    if emp_ids:
        async for u in db.users.find(
            {"employee_id": {"$in": list(emp_ids)}},
            {"_id": 0, "employee_id": 1, "name": 1, "role": 1},
        ):
            eid = u.get("employee_id")
            nm = u.get("name") or eid
            role = (u.get("role") or "").title()
            name_map[eid] = f"{nm} ({eid})" + (f" — {role}" if role else "")
    for d in uploads:
        cb = d.get("created_by") or ""
        d["uploaded_by_display"] = name_map.get(cb, cb or "—")

    # pt.251 — how many rows of each batch are still saved as UNASSIGNED
    # (blank salesperson) so the portal can offer a one-tap fix per batch.
    batch_ids = [d.get("upload_id") for d in uploads if d.get("upload_id")]
    ua_counts: dict = {}
    if batch_ids:
        async for g in db[SALES_COLLECTION].aggregate([
            {"$match": {"sales_person": "UNASSIGNED", "upload_batch_id": {"$in": batch_ids}}},
            {"$group": {"_id": "$upload_batch_id", "n": {"$sum": 1}}},
        ]):
            ua_counts[g["_id"]] = g["n"]
    for d in uploads:
        d["unassigned_count"] = ua_counts.get(d.get("upload_id"), 0)
    # pt.319 — rows of each batch still auto-capped by the implausible-GP guard (the "Profit warnings" list)
    flag_counts = await _gp_flag_counts(batch_ids) if batch_ids else {}
    for d in uploads:
        fc = flag_counts.get(d.get("upload_id")) or {}
        d["gp_flag_count"] = fc.get("open", 0)
        d["gp_flag_total"] = fc.get("total", 0)

    # pt.116 — attach a "what changed vs the last upload" recap to each row by
    # comparing it to the immediately-preceding upload of the SAME file_type
    # (works for historical rows too, no re-upload needed).
    for d in uploads:
        prev = await db[UPLOAD_HISTORY].find_one(
            {"file_type": d.get("file_type"), "created_at": {"$lt": d.get("created_at")}},
            sort=[("created_at", -1)],
            projection={"file_name": 1, "created_at": 1, "branches": 1,
                        "date_range": 1, "total_rows": 1, "new_rows_inserted": 1},
        )
        d["diff_vs_last"] = _compute_upload_diff(d, prev)
    return {"uploads": uploads, "total": total, "offset": max(0, offset), "kind": kind or "all"}


_KIND_EXPR = {"$switch": {"branches": [
    {"case": {"$eq": ["$file_type", "diamond_stone"]}, "then": "diamond"},
    {"case": {"$in": ["$article_type", list(SILVER_TYPES)]}, "then": "silver"},
    {"case": {"$regexMatch": {"input": {"$ifNull": ["$branch", ""]}, "regex": "^SILVER"}}, "then": "silver"},
], "default": "gold"}}


@router.get("/coverage")
async def get_upload_coverage(days: int = 21):
    """pt.387 — which sale dates have Gold / Diamond / Silver rows in the system. A past date with no rows of a
    kind is a PENDING upload (yesterday = due today, older = overdue); today is only due tomorrow."""
    from zoneinfo import ZoneInfo
    days = max(7, min(days, 92))
    today = datetime.now(ZoneInfo("Asia/Dubai")).date()
    start = today - timedelta(days=days - 1)
    counts: dict = {}
    async for g in db[SALES_COLLECTION].aggregate([
        {"$match": {"date": {"$gte": start.isoformat(), "$lte": today.isoformat()}, "is_return": {"$ne": True}}},
        {"$group": {"_id": {"d": "$date", "k": _KIND_EXPR}, "n": {"$sum": 1}}},
    ]):
        counts.setdefault(g["_id"]["d"], {})[g["_id"]["k"]] = g["n"]
    # when was each (date, kind) last uploaded — from the upload history ranges
    uploaded: dict = {}
    async for u in db[UPLOAD_HISTORY].find({"date_range.to": {"$gte": start.isoformat()}}, {"_id": 0, "file_type": 1, "branches": 1, "file_name": 1, "date_range": 1, "created_at": 1}):
        k = _upload_kind(u)
        dr = u.get("date_range") or {}
        try:
            d0, d1 = date.fromisoformat(str(dr.get("from"))[:10]), date.fromisoformat(str(dr.get("to"))[:10])
        except (TypeError, ValueError):
            continue
        d = max(d0, start)
        while d <= min(d1, today):
            cur = uploaded.get((d.isoformat(), k))
            if not cur or str(u.get("created_at") or "") > str(cur.get("at") or ""):
                uploaded[(d.isoformat(), k)] = {"at": u.get("created_at"), "file": u.get("file_name")}
            d += timedelta(days=1)
    kinds = ["gold", "diamond", "silver"]
    out, pending = [], {k: [] for k in kinds}
    d = start
    while d <= today:
        iso = d.isoformat()
        row = {"date": iso, "weekday": d.strftime("%a"), "is_today": d == today, "kinds": {}}
        for k in kinds:
            n = int((counts.get(iso) or {}).get(k) or 0)
            up = uploaded.get((iso, k)) or {}
            status = "ok" if n else ("today" if d == today else ("due" if d == today - timedelta(days=1) else "missing"))
            row["kinds"][k] = {"rows": n, "status": status, "uploaded_at": up.get("at"), "file": up.get("file")}
            if status in ("due", "missing"):
                pending[k].append(iso)
        out.append(row)
        d += timedelta(days=1)
    return {"days": out, "pending": pending, "from": start.isoformat(), "to": today.isoformat(), "today": today.isoformat(),
            "pending_total": sum(len(v) for v in pending.values())}


@router.get("/data-quality-history")
async def get_data_quality_history(limit: int = 20):
    """Column-health timeline for the admin 'Data Quality' view — the last N
    uploads (returned oldest→newest) that carry a `column_health` snapshot, so
    the portal can chart each attribute's numeric%/blank% trend across uploads."""
    docs = []
    async for doc in db[UPLOAD_HISTORY].find(
        {"column_health": {"$exists": True, "$ne": []}}
    ).sort("created_at", -1).limit(max(1, min(limit, 100))):
        docs.append(doc)
    docs.reverse()  # chronological (oldest first)

    # Canonical field order/labels taken from the most recent snapshot.
    fields = []
    seen = set()
    for d in reversed(docs):  # newest first for label source
        for c in d.get("column_health", []):
            f = c.get("field")
            if f and f not in seen:
                seen.add(f)
                fields.append({"field": f, "label": c.get("label") or f})

    uploads = []
    for d in docs:
        hmap = {c.get("field"): c for c in d.get("column_health", [])}
        uploads.append({
            "file_name": d.get("file_name"),
            "file_type": d.get("file_type"),
            "created_at": d.get("created_at"),
            "total_rows": d.get("total_rows"),
            "health": {
                f["field"]: {
                    "numeric_pct": (hmap.get(f["field"]) or {}).get("numeric_pct"),
                    "blank_pct": (hmap.get(f["field"]) or {}).get("blank_pct"),
                } for f in fields
            },
        })
    return {"fields": fields, "uploads": uploads}


@router.get("/last-upload")
async def get_last_upload():
    """Compact "when was the last Sales Excel uploaded?" widget data —
    powers the small status card on the Sales Dashboard header so
    leadership knows whether the daily upload cadence is actually
    happening (without opening the full Sales Analysis page).

    Returns the most-recent upload for BOTH file types (gold + diamond)
    plus an `overall` field that picks the very latest of the two. Each
    entry includes a human-readable "uploaded X minutes ago" string so
    the frontend doesn't have to do timezone math.
    """
    from datetime import datetime, timezone

    def _ago(iso_str: str) -> str:
        try:
            dt = datetime.fromisoformat((iso_str or "").replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            delta = datetime.now(timezone.utc) - dt
            secs = int(delta.total_seconds())
            if secs < 60:
                return f"{secs}s ago"
            mins = secs // 60
            if mins < 60:
                return f"{mins} min ago"
            hrs = mins // 60
            if hrs < 24:
                return f"{hrs}h {mins % 60}m ago"
            days = hrs // 24
            return f"{days}d ago"
        except Exception:
            return ""

    async def _latest(file_types):
        # Accept a single file_type or a list of candidates. Diamond uploads are
        # stored as "diamond_stone" (not "diamond"), which is why this widget
        # previously reported "Diamond — never" despite diamond uploads existing.
        if file_types is None:
            q = {}
        elif isinstance(file_types, (list, tuple, set)):
            q = {"file_type": {"$in": list(file_types)}}
        else:
            q = {"file_type": file_types}
        doc = await db[UPLOAD_HISTORY].find_one(
            q,
            {
                "_id": 0, "upload_id": 1, "file_name": 1, "file_type": 1,
                "total_rows": 1, "new_rows_inserted": 1, "duplicates_skipped": 1,
                "date_range": 1, "branches": 1, "created_by": 1, "created_at": 1,
            },
            sort=[("created_at", -1)],
        )
        if not doc:
            return None
        # Resolve uploader name from users collection so the UI can show
        # "by Rashid (Accounts)" instead of the raw employee_id.
        created_by = doc.get("created_by") or ""
        uploader_name = created_by
        if created_by and created_by.upper() != "SUPERADMIN":
            try:
                u = await db.users.find_one(
                    {"employee_id": created_by},
                    {"_id": 0, "name": 1, "role": 1},
                )
                if u:
                    uploader_name = u.get("name") or created_by
                    if u.get("role"):
                        uploader_name = f"{uploader_name} ({(u.get('role') or '').title()})"
            except Exception:
                pass
        doc["uploaded_by_display"] = uploader_name
        doc["uploaded_ago"] = _ago(doc.get("created_at") or "")
        return doc

    gold = await _latest("gold")
    diamond = await _latest(["diamond", "diamond_stone", "stone"])
    overall = None
    candidates = [d for d in (gold, diamond) if d]
    if candidates:
        overall = max(candidates, key=lambda d: d.get("created_at") or "")

    # pt.41 — pairing gap: Gold & Diamond are uploaded as a daily pair. Flag when
    # the latest business date differs between them (one side lags or is missing),
    # so a half-finished daily upload is caught immediately.
    def _to_date(doc):
        return ((doc or {}).get("date_range") or {}).get("to")

    def _ddmmyyyy(s):
        p = str(s or "").split("-")
        return f"{p[2][:2]}/{p[1]}/{p[0]}" if len(p) == 3 else (s or "")

    g_date = _to_date(gold)
    d_date = _to_date(diamond)
    pairing = {"gap": False, "message": None}
    if gold and not diamond:
        pairing = {"gap": True, "missing": "diamond", "date": g_date,
                   "message": f"Diamond never uploaded — only Gold exists (latest {_ddmmyyyy(g_date)})."}
    elif diamond and not gold:
        pairing = {"gap": True, "missing": "gold", "date": d_date,
                   "message": f"Gold never uploaded — only Diamond exists (latest {_ddmmyyyy(d_date)})."}
    elif gold and diamond and g_date and d_date and g_date != d_date:
        if g_date > d_date:
            pairing = {"gap": True, "missing": "diamond", "date": g_date,
                       "message": f"Diamond missing for {_ddmmyyyy(g_date)} — Gold is uploaded through {_ddmmyyyy(g_date)} but Diamond only through {_ddmmyyyy(d_date)}."}
        else:
            pairing = {"gap": True, "missing": "gold", "date": d_date,
                       "message": f"Gold missing for {_ddmmyyyy(d_date)} — Diamond is uploaded through {_ddmmyyyy(d_date)} but Gold only through {_ddmmyyyy(g_date)}."}

    return {
        "gold": gold,
        "diamond": diamond,
        "overall": overall,
        "pairing": pairing,
        # Stale-data warning: true if no upload in the last 48h (gives
        # leadership a clear red signal when the daily cadence breaks).
        "is_stale": overall is None or (overall.get("uploaded_ago", "").endswith("d ago") and overall.get("uploaded_ago", "").split("d")[0].strip().isdigit() and int(overall.get("uploaded_ago", "0d").split("d")[0].strip()) >= 2),
    }



@router.delete("/clear-data")
async def clear_all_sales_data(confirm: str = Query(...)):
    """Clear all sales data (for admin use). Pass confirm=YES to proceed."""
    raise HTTPException(status_code=410, detail="Switched off for good (owner, 24/11/2026): nothing in Nishka One is ever deleted all together. Edit the records, or delete them one at a time.")   # pt.586 — it emptied all sales data (no login check)
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to clear all data")
    result = await db[SALES_COLLECTION].delete_many({})
    await db[UPLOAD_HISTORY].delete_many({})
    _invalidate_dashboard_cache()
    return {"deleted": result.deleted_count, "uploads_cleared": True}


@router.delete("/upload/{upload_id}")
async def delete_upload(upload_id: str, confirm: str = Query(...)):
    """Delete a specific upload and its associated sales records."""
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to delete")

    # Try multiple lookup strategies for robustness
    upload = await db[UPLOAD_HISTORY].find_one({"upload_id": upload_id})
    if not upload:
        # Fallback: try by MongoDB _id string
        from bson import ObjectId
        try:
            upload = await db[UPLOAD_HISTORY].find_one({"_id": ObjectId(upload_id)})
        except Exception:
            pass

    if not upload:
        raise HTTPException(status_code=404, detail="Upload not found")

    # Use the upload_id from the found record (may differ from path param if found by _id)
    actual_upload_id = upload.get("upload_id", upload_id)

    # Delete associated sales records (field is upload_batch_id in sales_invoices)
    deleted_sales = await db[SALES_COLLECTION].delete_many({"upload_batch_id": actual_upload_id})
    _invalidate_dashboard_cache()
    # Delete the upload history record
    await db[UPLOAD_HISTORY].delete_one({"_id": upload["_id"]})
    return {
        "deleted_sales_records": deleted_sales.deleted_count,
        "file_name": upload.get("file_name", ""),
        "message": f"Deleted upload and {deleted_sales.deleted_count} sales records"
    }



@router.get("/targets-last-upload")
async def get_targets_last_upload():
    """Compact "when were the per-employee GP targets last uploaded?" widget.

    Powers a small "Last updated" pill on the Data Upload page's Upload
    Targets card so directors know whether anyone has actually pushed
    targets recently (and which month they're for) without opening the
    Sales Dashboard. User asked (15/05/2026): "when I come back again
    it's not showing when was last updated".

    Returns the most-recent `employee_sales_targets` row keyed by
    (year, month, uploaded_by) — gives a quick snapshot of the last
    upload batch.
    """
    from datetime import datetime, timezone

    def _ago(value) -> str:
        try:
            if isinstance(value, datetime):
                dt = value
            else:
                dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            delta = datetime.now(timezone.utc) - dt
            secs = int(delta.total_seconds())
            if secs < 60:
                return f"{secs}s ago"
            mins = secs // 60
            if mins < 60:
                return f"{mins} min ago"
            hrs = mins // 60
            if hrs < 24:
                return f"{hrs}h {mins % 60}m ago"
            return f"{hrs // 24}d ago"
        except Exception:
            return ""

    # Find the single most-recent target row.
    doc = await db.employee_sales_targets.find_one(
        {},
        {"_id": 0, "employee_id": 1, "employee_name": 1, "branch": 1,
         "year": 1, "month": 1, "gp_target_amount": 1, "target_amount": 1,
         "assigned_by": 1, "updated_at": 1},
        sort=[("updated_at", -1)],
    )
    if not doc:
        return {"latest": None}

    latest_ts = doc.get("updated_at")
    year = doc.get("year")
    month = doc.get("month")
    uploaded_by = doc.get("assigned_by") or ""

    # Normalize `updated_at` → a tz-aware `datetime` in UTC regardless of
    # whether the underlying value is a native datetime (older rows) or an
    # ISO-8601 string (newer rows). Older rows (v205 and earlier) stored
    # `datetime.utcnow()` without tzinfo, which would otherwise serialize to
    # a tz-naive ISO string and JavaScript would interpret as local time →
    # ~4hr off for Dubai (GST UTC+4) viewers.
    ts_dt: Optional[datetime] = None
    if isinstance(latest_ts, datetime):
        ts_dt = latest_ts if latest_ts.tzinfo else latest_ts.replace(tzinfo=timezone.utc)
    elif isinstance(latest_ts, str) and latest_ts:
        try:
            ts_dt = datetime.fromisoformat(latest_ts.replace("Z", "+00:00"))
            if ts_dt.tzinfo is None:
                ts_dt = ts_dt.replace(tzinfo=timezone.utc)
        except Exception:
            ts_dt = None

    # Count how many rows are in the SAME batch (same year+month+timestamp
    # within ±2 minutes — assumes one Excel upload = one batch).
    batch_count = 0
    branches_in_batch: list = []
    if ts_dt is not None:
        from datetime import timedelta
        window_start = ts_dt - timedelta(minutes=2)
        window_end = ts_dt + timedelta(minutes=2)
        # Match BOTH date-typed and string-typed updated_at within the window.
        ts_clauses = [
            {"updated_at": {"$gte": window_start, "$lte": window_end}},
            {"updated_at": {"$gte": window_start.isoformat(), "$lte": window_end.isoformat()}},
        ]
        batch_filter = {"year": year, "month": month, "$or": ts_clauses}
        try:
            batch_count = await db.employee_sales_targets.count_documents(batch_filter)
            branches_in_batch = await db.employee_sales_targets.distinct("branch", batch_filter)
        except Exception:
            batch_count = 0
            branches_in_batch = []

    # Resolve uploader name from users collection.
    uploader_label = uploaded_by
    if uploaded_by and uploaded_by.upper() != "SUPERADMIN":
        try:
            u = await db.users.find_one(
                {"employee_id": uploaded_by},
                {"_id": 0, "name": 1},
            )
            if u and u.get("name"):
                uploader_label = f"{u['name']} ({uploaded_by})"
        except Exception:
            pass

    # Build a Dubai-local (GST UTC+4) human-readable timestamp string so the
    # portal can display it WITHOUT relying on browser locale (some directors
    # log in from outside UAE and would otherwise see their own local TZ).
    updated_at_gst = ""
    updated_at_iso = ""
    if ts_dt is not None:
        try:
            from datetime import timedelta as _td
            ts_gst = ts_dt.astimezone(timezone(_td(hours=4)))
            updated_at_gst = ts_gst.strftime("%d/%m/%Y, %H:%M") + " GST"
            updated_at_iso = ts_dt.isoformat()
        except Exception:
            updated_at_gst = ""
            updated_at_iso = ts_dt.isoformat()

    return {
        "latest": {
            "year": year,
            "month": month,
            "month_label": (
                ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                 "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][month]
                if month and 1 <= month <= 12 else str(month)
            ),
            "updated_at": updated_at_iso or (str(latest_ts) if latest_ts else ""),
            "updated_at_gst": updated_at_gst,
            "updated_ago": _ago(ts_dt or latest_ts),
            "uploaded_by": uploaded_by,
            "uploader_label": uploader_label,
            "rows_in_batch": batch_count,
            "branches": sorted(branches_in_batch),
        }
    }


@router.post("/admin/cleanup-target-ghosts")
async def cleanup_target_ghosts(
    confirm: str = Query(..., description="Pass confirm=YES to proceed"),
    actor: str = Query("superadmin", description="employee_id of the caller (audit)")
):
    """Delete ghost test rows from `employee_sales_targets`.

    Removes any row whose `employee_name` starts with TEST/E2E/FOO (any
    casing) OR whose `employee_id` is in the known synthetic-test pool
    {999, 998, 9001, 888}.

    Also normalizes naive `updated_at` datetime values to UTC-aware ISO
    strings so the portal's Data Upload pill displays the correct Dubai
    GST timestamp on every device.

    Safe to re-run — idempotent.
    """
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to proceed")

    # Authorize: only superadmin / chairman / md / coo may run this.
    if actor and actor.lower() != "superadmin":
        u = await db.users.find_one(
            {"employee_id": actor},
            {"_id": 0, "role": 1, "name": 1},
        )
        role = ((u or {}).get("role") or "").lower()
        if role not in {"superadmin", "chairman", "md", "coo"}:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{role or 'unknown'}' not permitted to run cleanup. Need superadmin/chairman/md/coo.",
            )

    ghost_filter = {
        "$or": [
            {"employee_name": {"$regex": "^TEST", "$options": "i"}},
            {"employee_name": {"$regex": "^E2E", "$options": "i"}},
            {"employee_name": {"$regex": "^FOO", "$options": "i"}},
            {"employee_id": {"$in": ["999", "998", "9001", "888"]}},
        ]
    }
    # Capture sample names for audit visibility before deleting.
    sample = []
    async for d in db.employee_sales_targets.find(ghost_filter, {"_id": 0, "employee_id": 1, "employee_name": 1, "branch": 1}).limit(20):
        sample.append(d)
    res = await db.employee_sales_targets.delete_many(ghost_filter)

    # Normalize naive `updated_at` datetimes → UTC-aware ISO strings.
    normalized = 0
    async for d in db.employee_sales_targets.find(
        {"updated_at": {"$type": "date"}}, {"_id": 1, "updated_at": 1}
    ):
        ts = d.get("updated_at")
        if isinstance(ts, datetime):
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            await db.employee_sales_targets.update_one(
                {"_id": d["_id"]},
                {"$set": {"updated_at": ts.isoformat()}},
            )
            normalized += 1

    return {
        "success": True,
        "deleted": res.deleted_count,
        "deleted_sample": sample,
        "naive_timestamps_normalized": normalized,
        "actor": actor,
    }


@router.post("/admin/fix-numeric-metal-color")
async def fix_numeric_metal_color(
    confirm: str = Query(..., description="Pass confirm=YES to proceed"),
    actor: str = Query("superadmin", description="employee_id of the caller (audit)")
):
    """One-shot cleanup: blank out `metal_color` values in `sales_invoices`
    that are purely numeric (e.g. '1504.64', '-1117.13') — the residue of a
    product-catalog upload whose 'Metal Color' column was mis-mapped onto a
    numeric column. Aggregations already bucket these as 'UNKNOWN'; this makes
    raw line-item / export views consistent too. Safe to re-run (idempotent)."""
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to proceed")

    # Authorize: only superadmin / chairman / md / coo may run this.
    if actor and actor.lower() != "superadmin":
        u = await db.users.find_one({"employee_id": actor}, {"_id": 0, "role": 1})
        role = ((u or {}).get("role") or "").lower()
        if role not in {"superadmin", "chairman", "md", "coo"}:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{role or 'unknown'}' not permitted. Need superadmin/chairman/md/coo.",
            )

    numeric_filter = {"metal_color": {"$regex": r"^\s*-?[0-9]+(\.[0-9]+)?\s*$"}}
    before = await db.sales_invoices.count_documents(numeric_filter)
    # Sample a few for audit visibility before wiping.
    sample = []
    async for d in db.sales_invoices.find(numeric_filter, {"_id": 0, "barcode": 1, "product": 1, "metal_color": 1}).limit(10):
        sample.append(d)
    res = await db.sales_invoices.update_many(numeric_filter, {"$set": {"metal_color": ""}})
    # Post-cleanup health snapshot.
    remaining = await db.sales_invoices.count_documents(numeric_filter)
    distinct_colours = await db.sales_invoices.distinct("metal_color", {"metal_color": {"$regex": "[A-Za-z]"}})
    return {
        "success": True,
        "matched": before,
        "cleared": res.modified_count,
        "remaining_numeric": remaining,
        "distinct_valid_colours": len(distinct_colours),
        "cleared_sample": sample,
        "actor": actor,
    }


@router.post("/admin/backfill-target-emp-ids")
async def backfill_target_employee_ids(
    confirm: str = Query(..., description="Pass confirm=YES to proceed"),
    actor: str = Query("superadmin", description="employee_id of the caller (audit)")
):
    """Backfill missing `employee_id` fields in `employee_sales_targets`
    by looking up `employee_name` in the `users` collection.

    Strategies (in priority order):
      1. EXACT match on uppercased `users.name`
      2. Branch-scoped match where the user's first-name token equals the
         target's first-name token AND the branch matches (canonicalised)

    Returns the count of rows backfilled and a list of rows that remained
    unmatched (these are legitimate salespeople not registered in `users`
    — surfaced for HR follow-up).

    Safe to re-run — idempotent.
    """
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to proceed")

    if actor and actor.lower() != "superadmin":
        u = await db.users.find_one(
            {"employee_id": actor}, {"_id": 0, "role": 1}
        )
        role = ((u or {}).get("role") or "").lower()
        if role not in {"superadmin", "chairman", "md", "coo"}:
            raise HTTPException(
                status_code=403,
                detail=f"Role '{role or 'unknown'}' not permitted to run backfill.",
            )

    _BRANCH_ALIASES = {
        "KARAMA":   {"ALKARAMA", "KARAMA"},
        "BARSHA":   {"ALBARSHA", "BARSHA"},
        "HAMDAN":   {"HAMDAN"},
        "MUSAFFAH": {"MUSAFFAH", "MUSSAFAH", "MUSSAFFAH"},
        "MEENABAZAR": {"MEENABAZAR", "MEENABAZAAR"},
        "HO":       {"HO", "HEADOFFICE"},
    }
    def _canon_branch(b: str) -> str:
        key = "".join(ch for ch in str(b or "").upper() if ch.isalnum())
        if not key:
            return ""
        for canon, aliases in _BRANCH_ALIASES.items():
            if key in aliases:
                return canon
        return key

    # Build user index
    name_to_id: dict = {}
    user_index: list = []
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1}):
        nm = (u.get("name") or "").upper().strip()
        eid = u.get("employee_id") or ""
        br = (u.get("branch_id") or "").upper().strip()
        if nm and eid:
            name_to_id[nm] = eid
            user_index.append({"name": nm, "eid": eid, "branch": _canon_branch(br)})

    backfilled_exact = 0
    backfilled_fuzzy = 0
    unmatched = []

    missing_q = {"$or": [
        {"employee_id": {"$exists": False}},
        {"employee_id": ""},
        {"employee_id": None},
    ]}
    async for d in db.employee_sales_targets.find(
        missing_q,
        {"_id": 1, "employee_name": 1, "branch": 1},
    ):
        tname = (d.get("employee_name") or "").upper().strip()
        tbranch = _canon_branch(d.get("branch"))

        # Strategy 1: exact match
        eid = name_to_id.get(tname)
        if eid:
            await db.employee_sales_targets.update_one(
                {"_id": d["_id"]}, {"$set": {"employee_id": eid}}
            )
            backfilled_exact += 1
            continue

        # Strategy 2: first-name + branch
        first_token = tname.split()[0] if tname else ""
        if first_token:
            cands = []
            for u in user_index:
                ufirst = u["name"].split()[0] if u["name"] else ""
                if ufirst == first_token and u["branch"] == tbranch:
                    cands.append(u)
            if len(cands) == 1:
                await db.employee_sales_targets.update_one(
                    {"_id": d["_id"]}, {"$set": {"employee_id": cands[0]["eid"]}}
                )
                backfilled_fuzzy += 1
                continue

        unmatched.append({"employee_name": tname, "branch": tbranch})

    return {
        "success": True,
        "backfilled_exact": backfilled_exact,
        "backfilled_fuzzy": backfilled_fuzzy,
        "unmatched_count": len(unmatched),
        "unmatched_sample": unmatched[:50],
        "note": "Unmatched rows are legitimate salespeople not present in the `users` collection. Consider HR follow-up to register them.",
        "actor": actor,
    }


@router.get("/debug-dates")
async def debug_dates():
    """Debug: show sample date values from sales_invoices to diagnose parsing issues."""
    # Get a sample of records with null dates
    null_dates = []
    async for doc in db[SALES_COLLECTION].find({"date": None}, {"_id": 0, "invoice_no": 1, "date": 1, "branch": 1, "sales_person": 1}).limit(5):
        null_dates.append(doc)

    # Get a sample of records with valid dates
    valid_dates = []
    async for doc in db[SALES_COLLECTION].find({"date": {"$ne": None}}, {"_id": 0, "invoice_no": 1, "date": 1, "branch": 1}).limit(5):
        valid_dates.append(doc)

    total = await db[SALES_COLLECTION].count_documents({})
    null_count = await db[SALES_COLLECTION].count_documents({"date": None})

    return {
        "total_records": total,
        "null_date_count": null_count,
        "valid_date_count": total - null_count,
        "sample_null_dates": null_dates,
        "sample_valid_dates": valid_dates
    }


@router.post("/reclassify-articles")
async def reclassify_articles(confirm: str = Query(...)):
    """
    Reclassify existing sales_invoices records that have article_type='OTHER'.
    Uses the article_raw field and product-column fallback to determine the correct article_type.
    Pass confirm=YES to proceed.
    """
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to reclassify")

    # Find all OTHER records
    others = []
    async for doc in db[SALES_COLLECTION].find({"article_type": "OTHER"}, {"_id": 1, "article_raw": 1, "file_type": 1}):
        others.append(doc)

    if not others:
        return {"message": "No OTHER records found", "reclassified": 0}

    reclassified = 0
    breakdown = {}
    for doc in others:
        article_raw = doc.get("article_raw", "")
        new_type = detect_article_type(article_raw)

        if new_type == "OTHER" and doc.get("file_type") == "gold":
            new_type = "GJW"

        if new_type != "OTHER":
            await db[SALES_COLLECTION].update_one(
                {"_id": doc["_id"]},
                {"$set": {"article_type": new_type}}
            )
            reclassified += 1
            breakdown[new_type] = breakdown.get(new_type, 0) + 1

    remaining = len(others) - reclassified
    return {
        "total_other_records": len(others),
        "reclassified": reclassified,
        "remaining_other": remaining,
        "breakdown": breakdown
    }


# pt.126.9 — GCGB normalisation backfill. New uploads are normalised at ingest
# (extract_sales_row → core.normalize_gold_article_type), but records imported
# BEFORE this fix still have coins/bars tagged GJW. The preview endpoint (GET,
# read-only) reports how many rows would flip; the apply endpoint (POST) does
# the migration. Filter mirrors the ingest rule exactly (GJW + coin/bar name).
def _gcgb_backfill_filter():
    return {
        "article_type": "GJW",
        "product": {"$regex": GOLD_COINBAR_REGEX_STR, "$options": "i"},
    }


@router.get("/normalize-gcgb/preview")
async def normalize_gcgb_preview(limit_samples: int = 15):
    """READ-ONLY: count sales_invoices rows (currently GJW) whose product name
    is a coin/bar and would be reclassified to GCGB. Safe to run in preview."""
    filt = _gcgb_backfill_filter()
    candidates = await db[SALES_COLLECTION].count_documents(filt)
    total_gjw = await db[SALES_COLLECTION].count_documents({"article_type": "GJW"})

    by_branch = {}
    async for r in db[SALES_COLLECTION].aggregate([
        {"$match": filt},
        {"$group": {"_id": "$branch", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]):
        by_branch[r["_id"] or "—"] = r["count"]

    samples = await db[SALES_COLLECTION].distinct("product", filt)
    return {
        "candidates_to_reclassify": candidates,
        "current_gjw_total": total_gjw,
        "by_branch": by_branch,
        "sample_products": samples[:max(0, limit_samples)],
        "note": "POST /api/excel-upload/normalize-gcgb?confirm=YES to apply. New uploads are already normalised at ingest.",
    }


@router.post("/normalize-gcgb")
async def normalize_gcgb(confirm: str = Query(...)):
    """Reclassify existing sales_invoices coins/bars (product name matches the
    coin/bar pattern) from GJW → GCGB so the WHOLE app (dashboard, incentive,
    exports, stock-turn) reflects them as Gold Coins & Bars. Idempotent —
    re-running only touches rows still tagged GJW. Pass confirm=YES to proceed.

    NOTE: this POST lives under /excel-upload/ so preview Safety Mode blocks it
    (returns 403); run it on the live Render site after deploying the ingest fix.
    """
    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to normalize GCGB")

    filt = _gcgb_backfill_filter()
    before = await db[SALES_COLLECTION].count_documents(filt)
    res = await db[SALES_COLLECTION].update_many(filt, {"$set": {"article_type": "GCGB"}})
    remaining = await db[SALES_COLLECTION].count_documents(filt)
    return {
        "candidates_before": before,
        "matched": res.matched_count,
        "reclassified_to_gcgb": res.modified_count,
        "remaining_candidates": remaining,
    }


@router.post("/fix-all")
async def fix_all_records(confirm: str = Query(...), scope: str = Query("needed", description="needed (default) = only rows a rule can change · full = stream every row")):
    """
    Advanced Fix Everything: fixes every sales record that a rule can change:
    1. Article type reclassification (OTHER -> correct type)
    2. Category assignment (derive from article_type)
    3. Purity values (re-derive from product name when missing/wrong)
    4. Missing diamond_charge / diamond_charge_collected fields
    5. Missing stone_collected / stone_cost fields
    6. Fingerprint backfill for dedup
    pt.281 — the scan is now a SERVER-SIDE filter (`needs_fix`) that returns only the
    candidate rows, projected to the fields the rules read. The old version streamed
    every full document to the app (38k+ rows ≈ minutes on the hosted cluster) even
    when nothing needed fixing. `scope=full` keeps the exhaustive stream for audits.
    Uses bulk_write for fast batch processing. Pass confirm=YES to proceed.
    """
    from pymongo import UpdateOne

    if confirm != "YES":
        raise HTTPException(status_code=400, detail="Pass confirm=YES to fix all")
    scope = scope if isinstance(scope, str) else "needed"

    stats = {
        "total_scanned": 0,
        "candidates": 0,
        "article_type_fixed": 0,
        "category_fixed": 0,
        "purity_fixed": 0,
        "missing_fields_backfilled": 0,
        "fingerprint_backfilled": 0,
        "article_breakdown": {},
        "category_breakdown": {},
        "purity_breakdown": {},
        "scope": scope,
    }

    ARTICLE_CAT_MAP = {
        "GJW": "GOLD JEWELLERY",
        "GCGB": "GOLD COINS & BARS",
        "DJW": "DIAMOND JEWELLERY",
        "PRJW": "PRECIOUS STONES",
        "UDJW": "UNCUT DIAMOND",
        "PTJW": "PLATINUM",
    }
    BACKFILL_FIELDS = ["diamond_charge", "diamond_charge_collected", "stone_collected", "stone_cost", "making_cost", "collected_making", "discount", "net_amount"]
    BAD_CATS = [None, "", "UNKNOWN CATEGORY", "UNCATEGORIZED", "OTHER"]

    needs_fix = {"$or": [
        {"article_type": {"$in": ["OTHER", None, ""]}},
        {"purity": {"$in": ["OTHER", None, ""]}},
        {"row_fingerprint": {"$in": [None, ""]}},
        {"category": {"$in": BAD_CATS}},
        *[{f: {"$exists": False}} for f in BACKFILL_FIELDS],
        *[{"article_type": a, "category": {"$ne": c}} for a, c in ARTICLE_CAT_MAP.items()],
        {"article_type": {"$nin": list(ARTICLE_CAT_MAP) + ["OTHER", None, ""]},
         "$expr": {"$ne": [{"$toUpper": {"$trim": {"input": {"$ifNull": ["$category", ""]}}}}, "$article_type"]}},
    ]}
    query = {} if scope == "full" else needs_fix
    projection = {"article_type": 1, "article_raw": 1, "product": 1, "file_type": 1, "category": 1, "purity": 1, "row_fingerprint": 1,
                  "date": 1, "branch": 1, "sales_person": 1, "gross_wt": 1, "sales_amount": 1, "profit": 1, **{f: 1 for f in BACKFILL_FIELDS}}

    stats["total_scanned"] = await db[SALES_COLLECTION].estimated_document_count()

    batch_ops = []
    BATCH_SIZE = 500

    cursor = db[SALES_COLLECTION].find(query, projection).batch_size(5000)
    async for doc in cursor:
        stats["candidates"] += 1
        updates = {}

        current_article = doc.get("article_type", "OTHER")
        article_raw = doc.get("article_raw", "")
        product_name = doc.get("product", "")
        file_type = doc.get("file_type", "gold")

        if current_article == "OTHER" or not current_article:
            new_article = detect_article_type(article_raw)
            if new_article == "OTHER" and product_name:
                p = product_name.upper()
                if "PLATINUM" in p or "PTJW" in p:
                    new_article = "PTJW"
                elif "UNCUT" in p or "UDJW" in p:
                    new_article = "UDJW"
                elif "PRECIOUS" in p or "PRJW" in p:
                    new_article = "PRJW"
                elif "DIAMOND" in p or "DMD" in p or "DJW" in p:
                    new_article = "DJW"
            if new_article == "OTHER" and file_type == "gold":
                new_article = "GJW"
            if new_article != current_article:
                updates["article_type"] = new_article
                stats["article_type_fixed"] += 1
                stats["article_breakdown"][new_article] = stats["article_breakdown"].get(new_article, 0) + 1

        resolved_article = updates.get("article_type", current_article)

        current_category = (doc.get("category") or "").strip().upper()
        expected_category = ARTICLE_CAT_MAP.get(resolved_article, resolved_article or "UNCATEGORIZED")
        if not current_category or current_category in ("UNKNOWN CATEGORY", "UNCATEGORIZED", "OTHER") or current_category != expected_category:
            if expected_category and expected_category != current_category:
                updates["category"] = expected_category
                stats["category_fixed"] += 1
                stats["category_breakdown"][expected_category] = stats["category_breakdown"].get(expected_category, 0) + 1

        current_purity = doc.get("purity", "OTHER")
        if current_purity == "OTHER" or not current_purity:
            new_purity = parse_purity(None, product_name)
            if new_purity != "OTHER" and new_purity != current_purity:
                updates["purity"] = new_purity
                stats["purity_fixed"] += 1
                stats["purity_breakdown"][new_purity] = stats["purity_breakdown"].get(new_purity, 0) + 1

        backfilled_any = False
        for field in BACKFILL_FIELDS:
            if field not in doc:
                updates[field] = 0.0
                backfilled_any = True
        if backfilled_any:
            stats["missing_fields_backfilled"] += 1

        if not doc.get("row_fingerprint"):
            fp_str = f"{doc.get('date', '')}|{doc.get('branch', '')}|{doc.get('sales_person', '')}|{resolved_article}|{doc.get('gross_wt', 0)}|{doc.get('sales_amount', 0)}|{doc.get('net_amount', 0)}|{doc.get('profit', 0)}|{doc.get('collected_making', 0)}"
            updates["row_fingerprint"] = hashlib.md5(fp_str.encode()).hexdigest()
            stats["fingerprint_backfilled"] += 1

        if updates:
            batch_ops.append(UpdateOne({"_id": doc["_id"]}, {"$set": updates}))

        if len(batch_ops) >= BATCH_SIZE:
            await db[SALES_COLLECTION].bulk_write(batch_ops, ordered=False)
            batch_ops = []

    if batch_ops:
        await db[SALES_COLLECTION].bulk_write(batch_ops, ordered=False)

    total_fixed = (
        stats["article_type_fixed"] + stats["category_fixed"] +
        stats["purity_fixed"] + stats["missing_fields_backfilled"] +
        stats["fingerprint_backfilled"]
    )
    if total_fixed:
        _invalidate_dashboard_cache()

    return {
        "success": True,
        "message": f"Fix All complete. Checked {stats['total_scanned']} records ({stats['candidates']} candidates), applied {total_fixed} fixes.",
        "stats": stats
    }




# ============== LEGACY PARSE ENDPOINT (kept for backward compatibility) ==============

@router.post("/parse")
async def parse_excel(
    file: UploadFile = File(...),
    branch_filter: Optional[str] = Query(None, description="Filter by branch name")
):
    """
    Parse a JewelStep Excel export (Gold or Diamond/Stone).
    Returns aggregated data per Sales Person with purity breakdown.
    NOTE: This endpoint does NOT save data. Use /upload for persistent storage.
    """
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    try:
        from openpyxl import load_workbook
        content = await file.read()
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)

        ws, header_row_idx, headers, col_info = await resolve_sheet(wb)
        if not headers:
            tried = ", ".join(wb.sheetnames) or "(no sheets)"
            raise HTTPException(
                status_code=400,
                detail=f"Could not find a header row or recognisable data columns. Scanned sheets: {tried}."
            )

        col_map = build_col_map(headers)
        file_type = (col_info or {}).get("file_type_hint") or detect_file_type(headers)

        salespeople = {}
        all_invoices = set()
        total_rows = 0
        skipped_rows = 0
        branch_set = set()

        for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            f = extract_sales_row(row, col_map, file_type)
            if f is None:
                continue

            branch_name = f["branch_name"]
            branch_set.add(branch_name)

            if branch_filter and branch_name != branch_filter.upper():
                skipped_rows += 1
                continue

            total_rows += 1

            sp_name = f["sp_name"]
            if not sp_name:
                skipped_rows += 1
                continue

            invoice_no = f["invoice_no"]
            is_return = f["is_return"]
            sales_amount = f["sales_amount"]
            gross_wt = f["gross_wt"]
            net_wt = f["net_wt"]
            profit = f["profit"]
            collected_making = f["collected_making"]
            pcs = f["pcs"]
            purity = f["purity"]
            article_type = f["article_type"]
            diamond_carat = f["diamond_carat"]
            gemstone_carat = f["gemstone_carat"]

            if sp_name not in salespeople:
                salespeople[sp_name] = {
                    "sales_person": sp_name,
                    "branch": branch_name,
                    "invoices": set(),
                    "return_invoices": set(),
                    "categories": {},
                    "purity_breakdown": {},
                    "totals": {
                        "bills": 0, "gross_wt": 0, "net_wt": 0,
                        "sales_amount": 0, "collected_making": 0,
                        "profit": 0, "pcs": 0,
                        "diamond_carat": 0, "gemstone_carat": 0
                    }
                }

            sp = salespeople[sp_name]

            if invoice_no:
                if is_return:
                    sp["return_invoices"].add(invoice_no)
                else:
                    sp["invoices"].add(invoice_no)
                all_invoices.add(invoice_no)

            cat_key = article_type
            if cat_key not in sp["categories"]:
                sp["categories"][cat_key] = {
                    "article_type": cat_key,
                    "bills": set(),
                    "gross_wt": 0, "net_wt": 0,
                    "sales_amount": 0, "collected_making": 0,
                    "profit": 0, "pcs": 0,
                    "diamond_carat": 0, "gemstone_carat": 0,
                    "is_return_count": 0,
                    "purity_breakdown": {}
                }

            cat = sp["categories"][cat_key]

            if invoice_no and not is_return:
                cat["bills"].add(invoice_no)

            if is_return:
                cat["is_return_count"] += 1

            cat["gross_wt"] += gross_wt
            cat["net_wt"] += net_wt
            cat["sales_amount"] += sales_amount
            cat["collected_making"] += collected_making
            cat["profit"] += profit
            cat["pcs"] += pcs
            cat["diamond_carat"] += diamond_carat
            cat["gemstone_carat"] += gemstone_carat

            if purity not in cat["purity_breakdown"]:
                cat["purity_breakdown"][purity] = {
                    "gross_wt": 0, "net_wt": 0, "sales_amount": 0,
                    "collected_making": 0, "profit": 0, "pcs": 0, "bills": set()
                }
            pb = cat["purity_breakdown"][purity]
            pb["gross_wt"] += gross_wt
            pb["net_wt"] += net_wt
            pb["sales_amount"] += sales_amount
            pb["collected_making"] += collected_making
            pb["profit"] += profit
            pb["pcs"] += pcs
            if invoice_no and not is_return:
                pb["bills"].add(invoice_no)

            sp["totals"]["gross_wt"] += gross_wt
            sp["totals"]["net_wt"] += net_wt
            sp["totals"]["sales_amount"] += sales_amount
            sp["totals"]["collected_making"] += collected_making
            sp["totals"]["profit"] += profit
            sp["totals"]["pcs"] += pcs
            sp["totals"]["diamond_carat"] += diamond_carat
            sp["totals"]["gemstone_carat"] += gemstone_carat

            if purity not in sp["purity_breakdown"]:
                sp["purity_breakdown"][purity] = {
                    "gross_wt": 0, "net_wt": 0, "sales_amount": 0, "profit": 0
                }
            sp["purity_breakdown"][purity]["gross_wt"] += gross_wt
            sp["purity_breakdown"][purity]["net_wt"] += net_wt
            sp["purity_breakdown"][purity]["sales_amount"] += sales_amount
            sp["purity_breakdown"][purity]["profit"] += profit

        wb.close()

        result_salespeople = []
        store_totals = {
            "bills": 0, "gross_wt": 0, "net_wt": 0,
            "sales_amount": 0, "collected_making": 0,
            "profit": 0, "pcs": 0,
            "diamond_carat": 0, "gemstone_carat": 0,
            "categories": {}
        }

        for sp_name_key, sp in sorted(salespeople.items()):
            unique_bills = len(sp["invoices"])
            sp["totals"]["bills"] = unique_bills

            cat_list = []
            for cat_key, cat in sp["categories"].items():
                cat_bills = len(cat["bills"])

                pb_serialized = {}
                for purity, pb in cat["purity_breakdown"].items():
                    pb_serialized[purity] = {
                        "bills": len(pb["bills"]),
                        "gross_wt": round(pb["gross_wt"], 3),
                        "net_wt": round(pb["net_wt"], 3),
                        "sales_amount": round(pb["sales_amount"], 2),
                        "collected_making": round(pb["collected_making"], 2),
                        "profit": round(pb["profit"], 2),
                        "pcs": pb["pcs"]
                    }

                cat_entry = {
                    "article_type": cat_key,
                    "bills": cat_bills,
                    "gross_wt": round(cat["gross_wt"], 3),
                    "net_wt": round(cat["net_wt"], 3),
                    "sales_amount": round(cat["sales_amount"], 2),
                    "collected_making": round(cat["collected_making"], 2),
                    "profit": round(cat["profit"], 2),
                    "pcs": cat["pcs"],
                    "diamond_carat": round(cat["diamond_carat"], 3),
                    "gemstone_carat": round(cat["gemstone_carat"], 3),
                    "returns_count": cat["is_return_count"],
                    "purity_breakdown": pb_serialized,
                    "incentive_eligible": cat_key in ("GJW", "DJW", "UDJW", "PRJW")
                }
                cat_list.append(cat_entry)

                if cat_key not in store_totals["categories"]:
                    store_totals["categories"][cat_key] = {
                        "bills": 0, "gross_wt": 0, "net_wt": 0,
                        "sales_amount": 0, "collected_making": 0,
                        "profit": 0, "pcs": 0, "diamond_carat": 0, "gemstone_carat": 0
                    }
                st_cat = store_totals["categories"][cat_key]
                st_cat["bills"] += cat_bills
                st_cat["gross_wt"] += cat["gross_wt"]
                st_cat["net_wt"] += cat["net_wt"]
                st_cat["sales_amount"] += cat["sales_amount"]
                st_cat["collected_making"] += cat["collected_making"]
                st_cat["profit"] += cat["profit"]
                st_cat["pcs"] += cat["pcs"]
                st_cat["diamond_carat"] += cat["diamond_carat"]
                st_cat["gemstone_carat"] += cat["gemstone_carat"]

            pb_overall = {}
            for purity, vals in sp["purity_breakdown"].items():
                pb_overall[purity] = {
                    "gross_wt": round(vals["gross_wt"], 3),
                    "net_wt": round(vals["net_wt"], 3),
                    "sales_amount": round(vals["sales_amount"], 2),
                    "profit": round(vals["profit"], 2)
                }

            sp_entry = {
                "sales_person": sp_name_key,
                "branch": sp["branch"],
                "total_bills": unique_bills,
                "total_return_invoices": len(sp["return_invoices"]),
                "categories": cat_list,
                "purity_breakdown": pb_overall,
                "totals": {k: round(v, 3) if isinstance(v, float) else v for k, v in sp["totals"].items()}
            }
            result_salespeople.append(sp_entry)

            store_totals["bills"] += unique_bills
            for k in ["gross_wt", "net_wt", "sales_amount", "collected_making", "profit", "pcs", "diamond_carat", "gemstone_carat"]:
                store_totals[k] += sp["totals"][k]

        for cat_key in store_totals["categories"]:
            for k, v in store_totals["categories"][cat_key].items():
                if isinstance(v, float):
                    store_totals["categories"][cat_key][k] = round(v, 3)
        for k, v in store_totals.items():
            if isinstance(v, float):
                store_totals[k] = round(v, 3)

        return {
            "file_name": file.filename,
            "file_type": file_type,
            "total_rows_parsed": total_rows,
            "skipped_rows": skipped_rows,
            "branches_found": sorted(branch_set),
            "salespeople_count": len(result_salespeople),
            "unique_invoices": len(all_invoices),
            "salespeople": result_salespeople,
            "store_totals": store_totals,
            "parsed_at": datetime.now(timezone.utc).isoformat()
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Excel parse error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to parse Excel file: {str(e)}")


# ── Migration: Fix UNKNOWN CATEGORY ────────────────────

ARTICLE_TO_CATEGORY = {
    "GJW": "GOLD JEWELLERY",
    "GCGB": "GOLD COINS & BARS",
    "DJW": "DIAMOND JEWELLERY",
    "PRJW": "PRECIOUS STONES",
    "UDJW": "UNCUT DIAMOND",
    "PTJW": "PLATINUM",
    "SJW": "SILVER JEWELLERY",
    "SCSB": "SILVER COINS & BARS",
}

@router.post("/migrate-unknown-categories")
async def migrate_unknown_categories():
    """
    One-time migration: Fix all records with 'UNKNOWN CATEGORY' or missing category
    by deriving category from article_type field.
    """
    # Find records with UNKNOWN CATEGORY or empty/missing category
    filter_query = {
        "$or": [
            {"category": {"$regex": "unknown", "$options": "i"}},
            {"category": ""},
            {"category": None},
            {"category": {"$exists": False}},
        ]
    }

    total = await db[SALES_COLLECTION].count_documents(filter_query)
    if total == 0:
        return {"message": "No UNKNOWN CATEGORY records found", "updated": 0}

    # Update in batches
    updated = 0
    cursor = db[SALES_COLLECTION].find(filter_query, {"_id": 1, "article_type": 1})
    async for doc in cursor:
        article_type = (doc.get("article_type") or "").upper().strip()
        new_category = ARTICLE_TO_CATEGORY.get(article_type, article_type or "UNCATEGORIZED")
        await db[SALES_COLLECTION].update_one(
            {"_id": doc["_id"]},
            {"$set": {"category": new_category}}
        )
        updated += 1

    # Verify
    remaining = await db[SALES_COLLECTION].count_documents(filter_query)

    return {
        "message": f"Migration complete. Updated {updated} records.",
        "total_found": total,
        "updated": updated,
        "remaining_unknown": remaining,
    }


@router.get("/category-audit")
async def category_audit():
    """Audit: Show current category distribution across all sales invoices."""
    pipeline = [
        {"$group": {
            "_id": {"category": {"$ifNull": ["$category", "MISSING"]}, "article_type": "$article_type"},
            "count": {"$sum": 1},
        }},
        {"$sort": {"count": -1}},
    ]
    results = await db[SALES_COLLECTION].aggregate(pipeline).to_list(100)

    categories = {}
    for r in results:
        cat = r["_id"]["category"]
        at = r["_id"]["article_type"]
        if cat not in categories:
            categories[cat] = {"total": 0, "article_types": {}}
        categories[cat]["total"] += r["count"]
        categories[cat]["article_types"][at] = r["count"]

    return {
        "total_invoices": await db[SALES_COLLECTION].count_documents({}),
        "categories": categories,
    }
