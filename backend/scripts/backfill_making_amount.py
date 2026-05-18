"""v212.0 (16/05/2026) — One-time backfill of `making_amount` from a gold-sales Excel file.

Context: Pre-v212 the importer mapped the gross 'Making Amt.' Excel column
into `collected_making` (later corrected by v157) but never persisted the
gross figure. Without the gross we cannot compute Gold Making Discount.

This script re-reads a gold-sales workbook and UPDATES (does not insert)
existing sales_invoices rows by matching the canonical row fingerprint:

    md5( f"{date}|{branch}|{sp}|{article_type}|{round(gross_wt,3)}|"
         f"{round(sales_amount,2)}|{round(net_amount,2)}|"
         f"{round(profit,2)}|{round(collected_making,2)}" )

Idempotent — rerunning the script on the same file is a no-op once the
field is populated.

Usage (one-shot, from the host running the backend):

    cd /app/backend
    python -m scripts.backfill_making_amount \
        --xlsx-url "https://customer-assets.emergentagent.com/.../Gold_Sales_Analysis_till%2015_05_2026%20new.xlsx"

Or with a local file path:

    python -m scripts.backfill_making_amount --xlsx-path /tmp/gold.xlsx
"""
import argparse
import asyncio
import hashlib
import os
import sys
import tempfile

import openpyxl
import requests
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient


load_dotenv("/app/backend/.env")
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]


def _safe_float(v) -> float:
    if v is None:
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        try:
            return float(str(v).replace(",", "").strip())
        except (TypeError, ValueError):
            return 0.0


def _header_index(ws, candidates: list[str]) -> int | None:
    """Find a header row and return the column index (0-based) for the
    first matching candidate name. The gold workbook from BioStar/Nishka
    puts the data headers a few rows below the report-title rows."""
    cand_lower = {c.lower().strip() for c in candidates}
    for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if row_idx > 30:  # headers always in the first 30 rows
            break
        for col_idx, cell in enumerate(row):
            if cell and str(cell).lower().strip() in cand_lower:
                return col_idx, row_idx  # also return the row so we know where data starts
    return None, None


def _build_fingerprint(date_str, branch, sp, article_type,
                       gross_wt, sales_amount, net_amount, profit, collected_making) -> str:
    fp = (f"{date_str}|{branch}|{sp}|{article_type}|"
          f"{round(gross_wt, 3)}|{round(sales_amount, 2)}|"
          f"{round(net_amount, 2)}|{round(profit, 2)}|"
          f"{round(collected_making, 2)}")
    return hashlib.md5(fp.encode()).hexdigest()


def _normalize_date(v) -> str:
    """Excel dates may arrive as datetime, date or string. Persist as YYYY-MM-DD."""
    from datetime import date, datetime
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()
    # Try common UAE/Excel formats
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s


def _detect_article(raw: str) -> str:
    s = (raw or "").upper()
    if "GJW" in s or "GOLD JEW" in s:
        return "GJW"
    if "GCGB" in s or "COIN" in s or "BAR" in s:
        return "GCGB"
    if "DJW" in s or "DIAMOND" in s:
        return "DJW"
    if "PRJW" in s or "PRECIOUS" in s:
        return "PRJW"
    if "UDJW" in s or "UNCUT" in s:
        return "UDJW"
    if "PTJW" in s or "PLATINUM" in s:
        return "PTJW"
    return "OTHER"


async def backfill(xlsx_path: str) -> dict:
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    coll = db["sales_invoices"]

    wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)
    ws = wb.active

    # Locate headers
    headers_map = {}
    header_row = None
    for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if row_idx > 30:
            break
        normalized = [str(c).strip() if c else "" for c in row]
        # The header row contains both "Branch" and "Making Amt." together.
        if "Branch" in normalized and any("Making Amt" in (h or "") for h in normalized):
            for col_idx, h in enumerate(normalized):
                if h:
                    headers_map[h.lower().strip()] = col_idx
            header_row = row_idx
            break
    if not header_row:
        return {"matched": 0, "updated": 0, "skipped_no_header": 1,
                "error": "Could not find header row containing 'Branch' + 'Making Amt.'"}

    def col(key_options: list[str]) -> int | None:
        for k in key_options:
            i = headers_map.get(k.lower().strip())
            if i is not None:
                return i
        return None

    c_branch = col(["Branch"])
    c_date = col(["Date"])
    c_sp = col(["Sales Person", "SalesPerson"])
    c_article = col(["Article"])
    c_gross_wt = col(["Gross Wt", "Gross Wt.", "Wt"])
    c_sales = col(["Sales Amount", "Sales_Amount"])
    c_net = col(["Net Amount", "Net Amt"])
    c_profit = col(["Profit"])
    c_collected = col(["Collected Making Amount", "Collected Making Charge",
                       "Making Amt. Collected"])
    c_making = col(["Making Amt.", "Making Amt", "Making Amount"])

    if c_making is None:
        return {"matched": 0, "updated": 0, "error": "No 'Making Amt.' column found in workbook"}

    matched = 0
    updated = 0
    skipped_zero_making = 0
    not_found = 0
    seen_fps: set[str] = set()

    # Stream rows AFTER the header
    rows_iter = ws.iter_rows(min_row=header_row + 1, values_only=True)
    for row in rows_iter:
        if not row or not row[c_branch]:
            continue
        branch = str(row[c_branch]).strip().upper()
        date_str = _normalize_date(row[c_date])
        sp_name = str(row[c_sp] or "").strip()
        article_raw = str(row[c_article] or "").strip()
        article_type = _detect_article(article_raw)
        if article_type == "OTHER":
            article_type = "GJW"   # gold workbook default — matches importer

        gross_wt = _safe_float(row[c_gross_wt])
        sales_amount = _safe_float(row[c_sales])
        net_amount = _safe_float(row[c_net]) if c_net is not None else sales_amount
        profit = _safe_float(row[c_profit]) if c_profit is not None else 0.0
        collected_making = _safe_float(row[c_collected]) if c_collected is not None else 0.0
        making_amount = _safe_float(row[c_making])

        if making_amount == 0:
            skipped_zero_making += 1
            continue

        fp = _build_fingerprint(date_str, branch, sp_name, article_type,
                                gross_wt, sales_amount, net_amount, profit, collected_making)
        if fp in seen_fps:
            # Excel sometimes has duplicate rows; we only need to update once.
            continue
        seen_fps.add(fp)

        # Atomic update on fingerprint match. Only writes when the field is
        # missing or stale — keeps the script idempotent for repeated runs.
        res = await coll.update_many(
            {"row_fingerprint": fp,
             "$or": [{"making_amount": {"$exists": False}},
                     {"making_amount": {"$ne": round(making_amount, 2)}}]},
            {"$set": {"making_amount": round(making_amount, 2)}}
        )
        if res.matched_count:
            matched += res.matched_count
            updated += res.modified_count
        else:
            not_found += 1

    wb.close()
    client.close()
    return {
        "matched": matched,
        "updated": updated,
        "skipped_zero_making": skipped_zero_making,
        "not_found_in_db": not_found,
        "total_unique_fps_in_xlsx": len(seen_fps),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--xlsx-url", help="HTTPS URL to the gold-sales workbook")
    parser.add_argument("--xlsx-path", help="Local path to the gold-sales workbook")
    args = parser.parse_args()

    if not args.xlsx_url and not args.xlsx_path:
        parser.error("Provide --xlsx-url or --xlsx-path")

    if args.xlsx_url:
        print(f"Downloading {args.xlsx_url} ...")
        r = requests.get(args.xlsx_url, timeout=180)
        r.raise_for_status()
        tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        tmp.write(r.content)
        tmp.flush()
        path = tmp.name
    else:
        path = args.xlsx_path

    print(f"Backfilling making_amount from {path} ...")
    result = asyncio.run(backfill(path))
    print("Result:", result)
    return 0 if result.get("updated", 0) or result.get("matched", 0) else 1


if __name__ == "__main__":
    sys.exit(main())
