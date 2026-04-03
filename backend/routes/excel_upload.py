"""
Excel Upload routes for JewelStep Sales Analysis data.
Parses Gold and Diamond/Stone Excel exports, groups by Sales Person,
deduplicates invoices, and returns aggregated data per salesperson.
"""
from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from typing import Optional
from datetime import datetime, timezone
import uuid
import logging
import io
import re

from database import db

router = APIRouter(prefix="/api/excel-upload", tags=["Excel Upload"])
logger = logging.getLogger(__name__)

COLLECTION = "excel_uploads"


def normalize_sales_person(name: str) -> str:
    """Remove SP- prefix and normalize salesperson name."""
    if not name:
        return ""
    name = name.strip()
    if name.upper().startswith("SP-"):
        name = name[3:].strip()
    return name.upper()


def detect_file_type(headers: list) -> str:
    """Detect if Excel is Gold or Diamond/Stone based on columns."""
    header_set = set(h.lower().strip() for h in headers if h)
    if "diamond wt" in header_set or "diamond carat" in header_set or "gemstone wt" in header_set:
        return "diamond_stone"
    return "gold"


def parse_purity(purity_str) -> str:
    """Extract purity category (14K, 18K, 22K, 24K) from purity string."""
    if not purity_str:
        return "OTHER"
    s = str(purity_str).upper().strip()
    if "24" in s:
        return "24K"
    if "22" in s:
        return "22K"
    if "18" in s:
        return "18K"
    if "14" in s:
        return "14K"
    return "OTHER"


def detect_article_type(article_str: str) -> str:
    """Detect article type from article string: GJW, GCGB, DJW, UDJW, PRJW, OTHER."""
    if not article_str:
        return "OTHER"
    s = article_str.upper().strip()
    # Check in specific order (longer prefixes first)
    if "UDJW" in s:
        return "UDJW"
    if "PRJW" in s:
        return "PRJW"
    if "DJW" in s:
        return "DJW"
    if "GCGB" in s or "GCG" in s:
        return "GCGB"
    if "GJW" in s:
        return "GJW"
    return "OTHER"


def is_sales_return(invoice_no: str) -> bool:
    """Check if an invoice is a Sales Return based on invoice number pattern.
    Sales Returns often have 'KARSR', 'SR', 'RET', 'RETURN' in them."""
    if not invoice_no:
        return False
    s = str(invoice_no).upper().strip()
    # Common return prefixes/patterns in JewelStep
    return bool(re.search(r'(SR[-\s]|RETURN|KARSR|MUSSR|SARSR)', s))


def safe_float(val) -> float:
    """Safely convert to float, handling None and errors."""
    if val is None:
        return 0.0
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def safe_int(val) -> int:
    """Safely convert to int."""
    if val is None:
        return 0
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return 0


def find_header_row(ws):
    """Find the header row in a worksheet (first row with 'Branch' and 'Date')."""
    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
        cells = [str(c).strip().lower() if c else "" for c in row]
        if "branch" in cells and "date" in cells:
            return row_idx, [str(c).strip() if c else "" for c in row]
    return None, None


def build_col_map(headers: list) -> dict:
    """Build a mapping of normalized column names to indices."""
    col_map = {}
    for i, h in enumerate(headers):
        if h:
            key = h.strip().lower().replace(".", "").replace(" ", "_")
            col_map[key] = i
    return col_map


def get_cell(row, col_map, *keys, default=None):
    """Get cell value from row using column map, trying multiple key variants."""
    for key in keys:
        normalized = key.strip().lower().replace(".", "").replace(" ", "_")
        if normalized in col_map:
            idx = col_map[normalized]
            if idx < len(row):
                return row[idx]
    return default


@router.post("/parse")
async def parse_excel(
    file: UploadFile = File(...),
    branch_filter: Optional[str] = Query(None, description="Filter by branch name")
):
    """
    Parse a JewelStep Excel export (Gold or Diamond/Stone).
    Returns aggregated data per Sales Person with purity breakdown.
    """
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only .xlsx files are supported")

    try:
        from openpyxl import load_workbook
        content = await file.read()
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active

        # Find header row
        header_row_idx, headers = find_header_row(ws)
        if not headers:
            raise HTTPException(status_code=400, detail="Could not find header row (expecting 'Branch' and 'Date' columns)")

        col_map = build_col_map(headers)
        file_type = detect_file_type(headers)

        # Parse all data rows
        salespeople = {}
        all_invoices = set()
        total_rows = 0
        skipped_rows = 0
        branch_set = set()

        for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            # Skip empty rows and total rows
            branch_val = get_cell(row, col_map, "Branch")
            if not branch_val or str(branch_val).strip().upper() == "TOTAL":
                continue

            branch_name = str(branch_val).strip().upper()
            branch_set.add(branch_name)

            # Apply branch filter if specified
            if branch_filter and branch_name != branch_filter.upper():
                skipped_rows += 1
                continue

            total_rows += 1

            # Extract common fields
            sp_raw = get_cell(row, col_map, "Sales Person", "Sales_Person")
            sp_name = normalize_sales_person(str(sp_raw) if sp_raw else "")
            if not sp_name:
                skipped_rows += 1
                continue

            invoice_no = str(get_cell(row, col_map, "Invoice No", "Invoice_No", "Invoice No.") or "").strip()
            article_raw = str(get_cell(row, col_map, "Article") or "").strip()

            # Determine if this is a sales return
            is_return = is_sales_return(invoice_no)

            # Also check if values are negative (another indicator of returns)
            sales_amount = safe_float(get_cell(row, col_map, "Sales Amount", "Sales_Amount"))
            if sales_amount < 0:
                is_return = True

            # Get other numeric fields
            gross_wt = safe_float(get_cell(row, col_map, "Gross Wt", "Gross_Wt", "Wt"))
            net_wt = safe_float(get_cell(row, col_map, "Net Wt", "Net_Wt", "Wt. Net"))
            profit = safe_float(get_cell(row, col_map, "Profit"))
            collected_making = safe_float(get_cell(row, col_map, "Collected Making Charge", "Collected_Making_Charge", "Making Amt. Collected", "Making_Amt_Collected"))
            pcs = safe_int(get_cell(row, col_map, "Pcs", default=1))
            if pcs == 0:
                pcs = 1

            # Purity
            purity_raw = get_cell(row, col_map, "Purity")
            purity = parse_purity(purity_raw)

            # Article type detection
            article_type = detect_article_type(article_raw)

            # For diamond file, also check the Article column prefix
            if file_type == "diamond_stone" and article_type == "OTHER":
                # Try to detect from other clues
                product = str(get_cell(row, col_map, "Product", "Product Category") or "").upper()
                if "UD " in product or "UNCUT" in product:
                    article_type = "UDJW"
                elif "PR " in product or "PRECIOUS" in product:
                    article_type = "PRJW"
                elif "DMD" in product or "DIAMOND" in product:
                    article_type = "DJW"

            # Diamond-specific fields
            diamond_carat = 0
            gemstone_carat = 0
            if file_type == "diamond_stone":
                diamond_carat = safe_float(get_cell(row, col_map, "Diamond Carat", "Diamond_Carat", "D CT"))
                gemstone_carat = safe_float(get_cell(row, col_map, "GemStone Carat", "Gemstone_Carat"))

            # Initialize salesperson if not exists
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

            # Track invoices (deduplicate for bill count)
            if invoice_no:
                if is_return:
                    sp["return_invoices"].add(invoice_no)
                else:
                    sp["invoices"].add(invoice_no)
                all_invoices.add(invoice_no)

            # Category key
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

            # Add invoice to category (for unique bill count)
            if invoice_no and not is_return:
                cat["bills"].add(invoice_no)

            if is_return:
                cat["is_return_count"] += 1

            # Accumulate values (returns will have negative amounts)
            cat["gross_wt"] += gross_wt
            cat["net_wt"] += net_wt
            cat["sales_amount"] += sales_amount
            cat["collected_making"] += collected_making
            cat["profit"] += profit
            cat["pcs"] += pcs
            cat["diamond_carat"] += diamond_carat
            cat["gemstone_carat"] += gemstone_carat

            # Purity breakdown within category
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

            # Totals
            sp["totals"]["gross_wt"] += gross_wt
            sp["totals"]["net_wt"] += net_wt
            sp["totals"]["sales_amount"] += sales_amount
            sp["totals"]["collected_making"] += collected_making
            sp["totals"]["profit"] += profit
            sp["totals"]["pcs"] += pcs
            sp["totals"]["diamond_carat"] += diamond_carat
            sp["totals"]["gemstone_carat"] += gemstone_carat

            # Overall purity breakdown for salesperson
            if purity not in sp["purity_breakdown"]:
                sp["purity_breakdown"][purity] = {
                    "gross_wt": 0, "net_wt": 0, "sales_amount": 0, "profit": 0
                }
            sp["purity_breakdown"][purity]["gross_wt"] += gross_wt
            sp["purity_breakdown"][purity]["net_wt"] += net_wt
            sp["purity_breakdown"][purity]["sales_amount"] += sales_amount
            sp["purity_breakdown"][purity]["profit"] += profit

        wb.close()

        # Convert sets to counts and serialize
        result_salespeople = []
        store_totals = {
            "bills": 0, "gross_wt": 0, "net_wt": 0,
            "sales_amount": 0, "collected_making": 0,
            "profit": 0, "pcs": 0,
            "diamond_carat": 0, "gemstone_carat": 0,
            "categories": {}
        }

        for sp_name, sp in sorted(salespeople.items()):
            unique_bills = len(sp["invoices"])
            sp["totals"]["bills"] = unique_bills

            # Process categories
            cat_list = []
            for cat_key, cat in sp["categories"].items():
                cat_bills = len(cat["bills"])

                # Process purity breakdown - convert sets to counts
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

                # Accumulate store totals per category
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

            # Purity breakdown serialized
            pb_overall = {}
            for purity, vals in sp["purity_breakdown"].items():
                pb_overall[purity] = {
                    "gross_wt": round(vals["gross_wt"], 3),
                    "net_wt": round(vals["net_wt"], 3),
                    "sales_amount": round(vals["sales_amount"], 2),
                    "profit": round(vals["profit"], 2)
                }

            sp_entry = {
                "sales_person": sp_name,
                "branch": sp["branch"],
                "total_bills": unique_bills,
                "total_return_invoices": len(sp["return_invoices"]),
                "categories": cat_list,
                "purity_breakdown": pb_overall,
                "totals": {k: round(v, 3) if isinstance(v, float) else v for k, v in sp["totals"].items()}
            }
            result_salespeople.append(sp_entry)

            # Accumulate store totals
            store_totals["bills"] += unique_bills
            for k in ["gross_wt", "net_wt", "sales_amount", "collected_making", "profit", "pcs", "diamond_carat", "gemstone_carat"]:
                store_totals[k] += sp["totals"][k]

        # Round store totals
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


@router.post("/save-parsed")
async def save_parsed_data(
    data: dict,
    created_by: str = Query(...)
):
    """
    Save parsed Excel data as an upload record for future reference.
    """
    upload_id = str(uuid.uuid4())[:8]
    doc = {
        "upload_id": upload_id,
        "file_name": data.get("file_name", ""),
        "file_type": data.get("file_type", ""),
        "total_rows": data.get("total_rows_parsed", 0),
        "salespeople_count": data.get("salespeople_count", 0),
        "store_totals": data.get("store_totals", {}),
        "salespeople": data.get("salespeople", []),
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    await db[COLLECTION].insert_one(doc)
    doc.pop("_id", None)
    return {"message": "Upload saved", "upload_id": upload_id}


@router.get("/history")
async def get_upload_history(limit: int = 10):
    """Get recent Excel upload history."""
    uploads = []
    async for doc in db[COLLECTION].find(
        {}, {"_id": 0, "salespeople": 0}
    ).sort("created_at", -1).limit(limit):
        uploads.append(doc)
    return {"uploads": uploads}
