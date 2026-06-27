"""
Incentive Pool Distribution (v213.237, 27/06/2026).

Each eligible salesperson's GROSS incentive splits 3 ways (all configurable):
  • split_direct_pct      -> paid directly to the salesperson (their app)
  • split_store_pool_pct  -> that store's support pool (Managers / Senior Sales
                             Managers / Cashiers / Guest Relations) — store-wise
  • split_ho_pool_pct     -> company-wide Head-Office pool

This module stores ONLY the configuration (the split %s live on the active
incentive setting; the recipient lists + their %s live in
`incentive_pool_distribution`). The monthly pool computation/payout is a
separate step (built next).

Recipient %s use the "enter % for some, split the remainder equally" rule:
recipients with an explicit pct keep it; the rest share (100 - sum_explicit)
equally.
"""
from fastapi import APIRouter, HTTPException, Query, Body
from fastapi.responses import Response
from typing import Optional, Dict, List
from datetime import datetime, timezone
import calendar
import logging
import asyncio

from database import db
from helpers.branch_scope import normalize_branch

router = APIRouter(prefix="/api/incentive-pool", tags=["Incentive Pool"])
logger = logging.getLogger(__name__)

ALLOWED_ROLES = {"superadmin", "hr"}
# Wider set allowed to PULL the read-only payout sheet (HR + executive/accounting).
PAYOUT_ROLES = {"superadmin", "hr", "coo", "md", "chairman", "director"}
DIST_COLLECTION = "incentive_pool_distribution"
DIST_ID = "global"

# Designation keywords that qualify someone for the STORE support pool.
STORE_SUPPORT_KEYWORDS = ["MANAGER", "CASHIER", "GUEST RELATION"]
HO_BRANCH_KEYS = {"HO", "HEAD OFFICE"}

DEFAULT_SPLIT = {"split_direct_pct": 75.0, "split_store_pool_pct": 20.0, "split_ho_pool_pct": 5.0}


async def _verify(employee_id: str):
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in ALLOWED_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. SuperAdmin or HR role required.")
    return u


def _is_store_support(designation: str) -> bool:
    d = (designation or "").upper()
    return any(k in d for k in STORE_SUPPORT_KEYWORDS)


async def _active_store_branches() -> List[str]:
    """Canonical names of active branches, excluding Head Office."""
    out = []
    async for b in db.branches.find({}):
        name = b.get("name")
        status = (b.get("status") or "active").lower()
        if not name or status == "inactive":
            continue
        canon = normalize_branch(name)
        if canon and canon.upper() not in HO_BRANCH_KEYS and canon not in out:
            out.append(canon)
    return sorted(out)


async def _candidates():
    """All active store staff grouped by canonical branch (with a `suggested`
    flag for likely support roles) + all active Head-Office staff."""
    store_branches = await _active_store_branches()
    store: Dict[str, list] = {b: [] for b in store_branches}
    ho: list = []
    async for u in db.users.find(
        {"status": {"$ne": "inactive"}},
        {"employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "role": 1},
    ):
        canon = normalize_branch(u.get("branch_id") or "")
        desig = u.get("designation") or ""
        person = {
            "employee_id": u.get("employee_id"),
            "name": u.get("name"),
            "designation": desig,
            "suggested": _is_store_support(desig),
        }
        if canon and canon.upper() in HO_BRANCH_KEYS:
            ho.append(person)
        elif canon in store:
            store[canon].append(person)
    # suggested support staff first, then the rest — both alphabetical
    for b in store:
        store[b].sort(key=lambda p: (not p["suggested"], p["name"] or ""))
    ho.sort(key=lambda p: (p["name"] or ""))
    return store, ho


@router.get("/config")
async def get_pool_config(employee_id: str = Query(...)):
    await _verify(employee_id)

    setting = await db.incentive_settings.find_one({"is_active": True}) or {}
    split = {
        "split_direct_pct": setting.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]),
        "split_store_pool_pct": setting.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]),
        "split_ho_pool_pct": setting.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]),
    }

    dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    store_candidates, ho_candidates = await _candidates()

    return {
        "split": split,
        "store_recipients": dist.get("store_recipients", {}),   # {branch: [{employee_id, pct}]}
        "ho_recipients": dist.get("ho_recipients", []),         # [{employee_id, pct}]
        "store_candidates": store_candidates,                   # {branch: [{employee_id, name, designation}]}
        "ho_candidates": ho_candidates,
        "payout_email_recipients": dist.get("payout_email_recipients", []),
        "updated_at": dist.get("updated_at"),
        "updated_by": dist.get("updated_by"),
    }


@router.put("/config")
async def save_pool_config(employee_id: str = Query(...), payload: Dict = Body(...)):
    await _verify(employee_id)

    split = payload.get("split") or {}
    d = float(split.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]))
    s = float(split.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]))
    h = float(split.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]))
    for v in (d, s, h):
        if v < 0 or v > 100:
            raise HTTPException(400, "Split percentages must be between 0 and 100.")
    if abs((d + s + h) - 100.0) > 0.01:
        raise HTTPException(400, f"Split must total 100% (got {round(d + s + h, 2)}%).")

    # validate recipient %s don't exceed 100 within each group
    def _validate_pcts(items, label):
        total = sum(float(it.get("pct") or 0) for it in items)
        if total > 100.01:
            raise HTTPException(400, f"{label}: explicit %s total {round(total,2)}% (>100%).")

    store_recipients = payload.get("store_recipients") or {}
    ho_recipients = payload.get("ho_recipients") or []
    for br, items in store_recipients.items():
        _validate_pcts(items, f"Store {br}")
    _validate_pcts(ho_recipients, "Head Office")

    now = datetime.now(timezone.utc).isoformat()

    # split %s live on the active incentive setting
    await db.incentive_settings.update_many(
        {"is_active": True},
        {"$set": {"split_direct_pct": d, "split_store_pool_pct": s, "split_ho_pool_pct": h,
                  "common_pool_pct": round(s + h, 2), "updated_at": now}},
    )

    # recipients live in the distribution singleton
    await db[DIST_COLLECTION].update_one(
        {"_id": DIST_ID},
        {"$set": {"store_recipients": store_recipients, "ho_recipients": ho_recipients,
                  "updated_at": now, "updated_by": employee_id}},
        upsert=True,
    )

    return {"success": True, "split": {"split_direct_pct": d, "split_store_pool_pct": s, "split_ho_pool_pct": h}}


# ============================================================================
# Monthly Incentive Payout Sheet (v213.238, 27/06/2026)
# ----------------------------------------------------------------------------
# A ready-to-use, store-wise + employee-wise document for the accounting team.
# For the chosen month it shows, per salesperson, the GROSS incentive and its
# 3-way split (Direct take-home / Store pool / HO pool), then distributes each
# store's pool to that store's configured recipients and the company-wide HO
# pool to the HO recipients (using the same "explicit % else split remainder
# equally" rule as the config UI). Exportable to Excel and PDF.
# ============================================================================


def _effective_pcts(recipients: List[dict]) -> List[dict]:
    """Resolve each recipient's effective % within a pool group.
    Recipients with an explicit `pct` keep it; the rest share (100 - sum_explicit)
    equally. Returns [{employee_id, pct}]."""
    explicit_sum = sum(float(r.get("pct")) for r in recipients if r.get("pct") is not None)
    blanks = [r for r in recipients if r.get("pct") is None]
    remainder_each = (max(0.0, 100.0 - explicit_sum) / len(blanks)) if blanks else 0.0
    out = []
    for r in recipients:
        pct = float(r["pct"]) if r.get("pct") is not None else remainder_each
        out.append({"employee_id": r.get("employee_id"), "pct": round(pct, 4)})
    return out


async def _build_payout_data(year: int, month: int) -> dict:
    """Compute the full company payout sheet for (year, month).

    Mirrors the /sales-dashboard/performance incentive math exactly so the
    figures reconcile with the app: per-person target → achievement % →
    calc_incentive() → gross + store/HO pool contributions.
    """
    # Lazy import to avoid any circular import at module load.
    from routes.sales_dashboard.core import (
        aggregate_salespeople_performance,
        get_incentive_setting,
        calc_incentive,
        EMP_TARGETS_COL,
    )

    # Company-wide (unscoped) roster + per-person totals.
    sp_map, blocked_names = await aggregate_salespeople_performance(year, month, employee_id=None)

    # Targets keyed by name, deduped to the most-recently-updated row per person.
    emp_sales_t: Dict[str, float] = {}
    emp_gp_t: Dict[str, float] = {}
    _best: Dict[str, dict] = {}
    async for t in db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        key = (t.get("employee_name") or "").strip().upper()
        if not key:
            continue
        ua = str(t.get("updated_at") or "").replace(" ", "T")[:26]
        prev = _best.get(key)
        if prev is None or ua >= str(prev.get("updated_at") or "").replace(" ", "T")[:26]:
            _best[key] = t
    for key, t in _best.items():
        st = float(t.get("target_amount") or 0)
        gt = float(t.get("gp_target_amount") or 0)
        if st:
            emp_sales_t[key] = st
        if gt:
            emp_gp_t[key] = gt

    setting = await get_incentive_setting()
    split = {
        "split_direct_pct": setting.get("split_direct_pct", DEFAULT_SPLIT["split_direct_pct"]),
        "split_store_pool_pct": setting.get("split_store_pool_pct", DEFAULT_SPLIT["split_store_pool_pct"]),
        "split_ho_pool_pct": setting.get("split_ho_pool_pct", DEFAULT_SPLIT["split_ho_pool_pct"]),
    }

    # Name/id directory for display + recipient resolution.
    by_name: Dict[str, dict] = {}
    by_id: Dict[str, dict] = {}
    async for u in db.users.find({}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1}):
        nm = (u.get("name") or "").strip().upper()
        rec = {"employee_id": u.get("employee_id"), "name": u.get("name"), "designation": u.get("designation") or ""}
        if nm:
            by_name[nm] = rec
        if u.get("employee_id"):
            by_id[str(u["employee_id"])] = rec

    employees: List[dict] = []
    stores: Dict[str, dict] = {}
    for sp_name, s in sp_map.items():
        key = (sp_name or "").strip().upper()
        if key in blocked_names:
            continue
        sales_t = emp_sales_t.get(key, 0)
        gp_t = emp_gp_t.get(key, 0)
        if sales_t > 0:
            ach = (s["total_sales"] / sales_t * 100) if sales_t else 0
        elif gp_t > 0:
            ach = (s["total_profit"] / gp_t * 100) if gp_t else 0
        else:
            ach = 0
        inc = calc_incentive(ach, s, setting)
        gross = float(inc.get("gross_incentive") or 0)
        direct = float(inc.get("direct_to_staff") or 0)
        store_c = float(inc.get("store_pool_contribution") or 0)
        ho_c = float(inc.get("ho_pool_contribution") or 0)
        branch = normalize_branch(s.get("branch") or "") or (s.get("branch") or "")
        emp = {
            "employee_id": (by_name.get(key) or {}).get("employee_id"),
            "name": sp_name,
            "branch": branch,
            "total_sales": round(s["total_sales"], 2),
            "total_gp": round(s["total_profit"], 2),
            "achievement_pct": round(ach, 1),
            "eligible": bool(inc.get("eligible")),
            "gross": round(gross, 2),
            "direct": round(direct, 2),
            "store_pool": round(store_c, 2),
            "ho_pool": round(ho_c, 2),
        }
        employees.append(emp)
        st = stores.setdefault(branch, {
            "branch": branch, "employees_count": 0, "total_sales": 0.0, "total_gp": 0.0,
            "gross": 0.0, "direct": 0.0, "store_pool": 0.0, "ho_pool": 0.0,
        })
        st["employees_count"] += 1
        st["total_sales"] += s["total_sales"]
        st["total_gp"] += s["total_profit"]
        st["gross"] += gross
        st["direct"] += direct
        st["store_pool"] += store_c
        st["ho_pool"] += ho_c

    employees.sort(key=lambda e: (e["branch"], -e["gross"], e["name"]))

    # Distribute pools to configured recipients.
    dist = await db[DIST_COLLECTION].find_one({"_id": DIST_ID}) or {}
    store_recipients_cfg = dist.get("store_recipients", {}) or {}
    ho_recipients_cfg = dist.get("ho_recipients", []) or []

    def _recip_rows(cfg_list, pool_amount):
        eff = _effective_pcts(cfg_list)
        rows = []
        for r in eff:
            ref = by_id.get(str(r["employee_id"])) or {}
            rows.append({
                "employee_id": r["employee_id"],
                "name": ref.get("name") or r["employee_id"],
                "designation": ref.get("designation") or "",
                "pct": round(r["pct"], 2),
                "amount": round(pool_amount * r["pct"] / 100.0, 2),
            })
        return rows

    store_list = []
    for br, st in stores.items():
        st["total_sales"] = round(st["total_sales"], 2)
        st["total_gp"] = round(st["total_gp"], 2)
        st["gross"] = round(st["gross"], 2)
        st["direct"] = round(st["direct"], 2)
        st["store_pool"] = round(st["store_pool"], 2)
        st["ho_pool"] = round(st["ho_pool"], 2)
        st["recipients"] = _recip_rows(store_recipients_cfg.get(br, []), st["store_pool"])
        store_list.append(st)
    store_list.sort(key=lambda x: x["branch"])

    ho_pool_total = round(sum(e["ho_pool"] for e in employees), 2)
    ho_block = {
        "amount": ho_pool_total,
        "recipients": _recip_rows(ho_recipients_cfg, ho_pool_total),
    }

    totals = {
        "employees_count": len(employees),
        "eligible_count": sum(1 for e in employees if e["eligible"] and e["gross"] > 0),
        "gross": round(sum(e["gross"] for e in employees), 2),
        "direct": round(sum(e["direct"] for e in employees), 2),
        "store_pool": round(sum(e["store_pool"] for e in employees), 2),
        "ho_pool": ho_pool_total,
    }

    return {
        "year": year,
        "month": month,
        "period_label": datetime(year, month, 1).strftime("%B %Y"),
        "split": split,
        "totals": totals,
        "employees": employees,
        "stores": store_list,
        "ho_pool": ho_block,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _build_payout_excel(data: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from io import BytesIO

    BRAND = "C04365"
    head_fill = PatternFill("solid", fgColor=BRAND)
    head_font = Font(color="FFFFFF", bold=True, size=11)
    bold = Font(bold=True)
    money = '#,##0.00'
    thin = Side(style="thin", color="E5E7EB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    wb = Workbook()
    sp = data["split"]

    def _style_header(ws, ncols):
        for col in range(1, ncols + 1):
            cell = ws.cell(row=1, column=col)
            cell.fill = head_fill
            cell.font = head_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

    # --- Sheet 1: Employee Payout ---
    ws = wb.active
    ws.title = "Employee Payout"
    cols = ["#", "Emp ID", "Name", "Branch", "Sales (AED)", "GP (AED)", "Ach %",
            f"Gross Incentive", f"Direct ({sp['split_direct_pct']:.0f}%)",
            f"Store Pool ({sp['split_store_pool_pct']:.0f}%)", f"HO Pool ({sp['split_ho_pool_pct']:.0f}%)"]
    ws.append(cols)
    _style_header(ws, len(cols))
    for i, e in enumerate(data["employees"], start=1):
        ws.append([i, e["employee_id"] or "-", e["name"], e["branch"],
                   e["total_sales"], e["total_gp"], e["achievement_pct"],
                   e["gross"], e["direct"], e["store_pool"], e["ho_pool"]])
    t = data["totals"]
    ws.append(["", "", "TOTAL", "", "", "", "", t["gross"], t["direct"], t["store_pool"], t["ho_pool"]])
    last = ws.max_row
    for col in range(1, len(cols) + 1):
        ws.cell(row=last, column=col).font = bold
    for r in range(2, ws.max_row + 1):
        for c in range(5, len(cols) + 1):
            cell = ws.cell(row=r, column=c)
            if c != 7:  # Ach % column stays plain
                cell.number_format = money
    widths = [5, 9, 28, 16, 15, 14, 8, 16, 16, 16, 16]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + idx)].width = w
    ws.freeze_panes = "A2"

    # --- Sheet 2: Store Pool Distribution ---
    ws2 = wb.create_sheet("Store Pool")
    ws2.append([f"Store Pool Distribution — {data['period_label']}"])
    ws2.cell(row=1, column=1).font = Font(bold=True, size=13, color=BRAND)
    ws2.append([])
    for st in data["stores"]:
        hr = ws2.max_row + 1
        ws2.append([st["branch"], f"Store Pool: AED {st['store_pool']:,.2f}",
                    f"(Gross AED {st['gross']:,.2f} · {st['employees_count']} staff)"])
        for c in range(1, 4):
            ws2.cell(row=hr, column=c).font = bold
            ws2.cell(row=hr, column=c).fill = PatternFill("solid", fgColor="F8E8EC")
        ws2.append(["", "Recipient", "Designation", "Share %", "Amount (AED)"])
        for c in range(2, 6):
            ws2.cell(row=ws2.max_row, column=c).font = Font(bold=True, size=9, color="666666")
        if st["recipients"]:
            for rcp in st["recipients"]:
                ws2.append(["", f"{rcp['name']} ({rcp['employee_id']})", rcp["designation"], rcp["pct"], rcp["amount"]])
                ws2.cell(row=ws2.max_row, column=5).number_format = money
        else:
            ws2.append(["", "— No recipients configured (pool unallocated) —"])
        ws2.append([])
    for idx, w in enumerate([18, 32, 26, 10, 16], start=1):
        ws2.column_dimensions[chr(64 + idx)].width = w

    # --- Sheet 3: HO Pool Distribution ---
    ws3 = wb.create_sheet("HO Pool")
    ws3.append([f"Head-Office Pool Distribution — {data['period_label']}"])
    ws3.cell(row=1, column=1).font = Font(bold=True, size=13, color=BRAND)
    ws3.append([f"Total HO Pool: AED {data['ho_pool']['amount']:,.2f}"])
    ws3.cell(row=2, column=1).font = bold
    ws3.append([])
    ws3.append(["Recipient", "Designation", "Share %", "Amount (AED)"])
    _style_header(ws3, 4)
    # header is row 4 here — restyle it
    for col in range(1, 5):
        ws3.cell(row=1, column=col).fill = PatternFill(fill_type=None)
        ws3.cell(row=1, column=col).font = Font(bold=True, size=13, color=BRAND)
    hdr_row = 4
    for col in range(1, 5):
        cell = ws3.cell(row=hdr_row, column=col)
        cell.fill = head_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="center")
    if data["ho_pool"]["recipients"]:
        for rcp in data["ho_pool"]["recipients"]:
            ws3.append([f"{rcp['name']} ({rcp['employee_id']})", rcp["designation"], rcp["pct"], rcp["amount"]])
            ws3.cell(row=ws3.max_row, column=4).number_format = money
    else:
        ws3.append(["— No HO recipients configured (pool unallocated) —"])
    for idx, w in enumerate([34, 26, 10, 16], start=1):
        ws3.column_dimensions[chr(64 + idx)].width = w

    # --- Sheet 4: Branch Summary (per-store totals) ---
    ws4 = wb.create_sheet("Branch Summary")
    bcols = ["Branch", "Staff", "Sales (AED)", "GP (AED)",
             f"Total Incentive ({sp['split_direct_pct']:.0f}%)",
             f"Store Pool ({sp['split_store_pool_pct']:.0f}%)",
             f"HO Pool ({sp['split_ho_pool_pct']:.0f}%)", "Gross Incentive"]
    ws4.append(bcols)
    _style_header(ws4, len(bcols))
    for st in data["stores"]:
        ws4.append([st["branch"], st["employees_count"], st["total_sales"], st["total_gp"],
                    st["direct"], st["store_pool"], st["ho_pool"], st["gross"]])
    tt = data["totals"]
    ws4.append(["TOTAL", tt["employees_count"], "", "", tt["direct"], tt["store_pool"], tt["ho_pool"], tt["gross"]])
    blast = ws4.max_row
    for col in range(1, len(bcols) + 1):
        ws4.cell(row=blast, column=col).font = bold
    for r in range(2, ws4.max_row + 1):
        for c in range(3, len(bcols) + 1):
            ws4.cell(row=r, column=c).number_format = money
    for idx, w in enumerate([16, 7, 16, 16, 18, 16, 14, 16], start=1):
        ws4.column_dimensions[chr(64 + idx)].width = w
    ws4.freeze_panes = "A2"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_payout_pdf(data: dict) -> bytes:
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

    BRAND = colors.HexColor("#C04365")
    BRAND_LIGHT = colors.HexColor("#FFF0F5")
    GRID = colors.HexColor("#E5E7EB")
    base = getSampleStyleSheet()
    title_st = ParagraphStyle("t", parent=base["Title"], fontSize=18, textColor=BRAND, alignment=0, spaceAfter=2)
    sub_st = ParagraphStyle("st", parent=base["Normal"], fontSize=10, textColor=colors.HexColor("#6B7280"), spaceAfter=8)
    sec_st = ParagraphStyle("se", parent=base["Heading2"], fontSize=12, textColor=colors.HexColor("#111827"), spaceBefore=10, spaceAfter=4)

    sp = data["split"]
    t = data["totals"]
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title="Incentive Payout Sheet", author="Nishka One")
    story: list = []
    story.append(Paragraph("Incentive Payout Sheet", title_st))
    story.append(Paragraph(
        f"{data['period_label']} · Split {sp['split_direct_pct']:.0f}% direct / "
        f"{sp['split_store_pool_pct']:.0f}% store / {sp['split_ho_pool_pct']:.0f}% HO · "
        f"Generated {datetime.now().strftime('%d/%m/%Y %H:%M')}", sub_st))

    # KPI strip
    kpis = [
        ("Employees", f"{t['employees_count']}"),
        ("Eligible", f"{t['eligible_count']}"),
        ("Gross (AED)", f"{t['gross']:,.0f}"),
        ("Direct (AED)", f"{t['direct']:,.0f}"),
        ("Store Pool (AED)", f"{t['store_pool']:,.0f}"),
        ("HO Pool (AED)", f"{t['ho_pool']:,.0f}"),
    ]
    kpi_tbl = Table([[Paragraph(f"<b>{l}</b>", sub_st) for l, _ in kpis],
                     [Paragraph(v, sec_st) for _, v in kpis]], hAlign="LEFT")
    kpi_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, GRID), ("INNERGRID", (0, 0), (-1, -1), 0.25, GRID),
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_tbl)

    def _money(v):
        return f"{v:,.2f}"

    def _table(headers, rows, widths, total_row=None):
        body = [headers] + rows
        if total_row:
            body.append(total_row)
        tbl = Table(body, colWidths=[w * mm for w in widths], repeatRows=1, hAlign="LEFT")
        styles = [
            ("BACKGROUND", (0, 0), (-1, 0), BRAND), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"), ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.25, GRID),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]
        if total_row:
            styles.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
            styles.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FCE7EE")))
        tbl.setStyle(TableStyle(styles))
        return tbl

    # Branch summary
    story.append(Paragraph("Branch Summary", sec_st))
    b_headers = ["Branch", "Staff", "Sales", "GP",
                 f"Incentive {sp['split_direct_pct']:.0f}%", f"Store {sp['split_store_pool_pct']:.0f}%",
                 f"HO {sp['split_ho_pool_pct']:.0f}%", "Gross"]
    b_rows = []
    for st in data["stores"]:
        b_rows.append([(st["branch"] or "")[:14], str(st["employees_count"]), _money(st["total_sales"]),
                       _money(st["total_gp"]), _money(st["direct"]), _money(st["store_pool"]),
                       _money(st["ho_pool"]), _money(st["gross"])])
    b_total = ["TOTAL", str(t["employees_count"]), "", "", _money(t["direct"]),
               _money(t["store_pool"]), _money(t["ho_pool"]), _money(t["gross"])]
    story.append(_table(b_headers, b_rows, [34, 16, 36, 32, 34, 30, 26, 32], total_row=b_total))

    # Employee-wise table
    story.append(Paragraph("Employee-wise Payout", sec_st))
    e_headers = ["#", "ID", "Name", "Branch", "Sales", "GP", "Ach%", "Gross",
                 f"Direct {sp['split_direct_pct']:.0f}%", f"Store {sp['split_store_pool_pct']:.0f}%", f"HO {sp['split_ho_pool_pct']:.0f}%"]
    e_rows = []
    for i, e in enumerate(data["employees"], start=1):
        e_rows.append([str(i), e["employee_id"] or "-", (e["name"] or "")[:26], (e["branch"] or "")[:12],
                       _money(e["total_sales"]), _money(e["total_gp"]), f"{e['achievement_pct']:.0f}%",
                       _money(e["gross"]), _money(e["direct"]), _money(e["store_pool"]), _money(e["ho_pool"])])
    e_total = ["", "", "TOTAL", "", "", "", "", _money(t["gross"]), _money(t["direct"]), _money(t["store_pool"]), _money(t["ho_pool"])]
    story.append(_table(e_headers, e_rows, [8, 12, 50, 24, 26, 24, 13, 24, 26, 26, 24], total_row=e_total))

    # Store pool distribution
    story.append(Paragraph("Store Pool Distribution", sec_st))
    for st in data["stores"]:
        story.append(Spacer(1, 4))
        story.append(Paragraph(
            f"<b>{st['branch']}</b> — Store Pool AED {st['store_pool']:,.2f} "
            f"(Gross AED {st['gross']:,.2f} · {st['employees_count']} staff)", sub_st))
        if st["recipients"]:
            r_rows = [[r["name"][:34], (r["designation"] or "")[:26], f"{r['pct']:.2f}%", _money(r["amount"])]
                      for r in st["recipients"]]
            story.append(_table(["Recipient", "Designation", "Share %", "Amount"], r_rows, [70, 60, 24, 30]))
        else:
            story.append(Paragraph("<i>No recipients configured — pool unallocated.</i>", sub_st))

    # HO pool distribution
    story.append(Paragraph("Head-Office Pool Distribution", sec_st))
    story.append(Paragraph(f"<b>Total HO Pool AED {data['ho_pool']['amount']:,.2f}</b>", sub_st))
    if data["ho_pool"]["recipients"]:
        h_rows = [[r["name"][:34], (r["designation"] or "")[:26], f"{r['pct']:.2f}%", _money(r["amount"])]
                  for r in data["ho_pool"]["recipients"]]
        story.append(_table(["Recipient", "Designation", "Share %", "Amount"], h_rows, [70, 60, 24, 30]))
    else:
        story.append(Paragraph("<i>No HO recipients configured — pool unallocated.</i>", sub_st))

    doc.build(story)
    return buf.getvalue()


@router.get("/payout-sheet")
async def payout_sheet(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    employee_id: str = Query(...),
    format: str = Query("json", description="json | excel | pdf"),
):
    """Monthly incentive payout sheet (store-wise + employee-wise) with the
    75/20/5 split and pool distribution. JSON for preview; excel/pdf to download."""
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in PAYOUT_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required to view payout sheets.")

    data = await _build_payout_data(year, month)

    fmt = (format or "json").lower()
    if fmt == "excel":
        content = await asyncio.to_thread(_build_payout_excel, data)
        fname = f"incentive_payout_{year}-{month:02d}.xlsx"
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    if fmt == "pdf":
        content = await asyncio.to_thread(_build_payout_pdf, data)
        fname = f"incentive_payout_{year}-{month:02d}.pdf"
        return Response(
            content=content, media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    return data


@router.post("/payout-sheet/email")
async def email_payout_sheet(
    employee_id: str = Query(...),
    payload: Dict = Body(...),
):
    """Generate the month's Excel + PDF payout sheet and email BOTH to the
    Accounts team in one message. Recipients are saved for next time. On preview
    pods (SAFETY_MODE) the send is suppressed by the email service (no live mail)."""
    u = await db.users.find_one({"employee_id": employee_id})
    if not u:
        raise HTTPException(404, "User not found")
    if u.get("role") not in PAYOUT_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "Access denied. Executive / HR role required.")

    year = int(payload.get("year"))
    month = int(payload.get("month"))
    if month < 1 or month > 12:
        raise HTTPException(400, "month must be 1..12")

    # Parse + validate recipients (accept list or comma/space/semicolon string).
    raw = payload.get("recipients")
    if isinstance(raw, str):
        raw = [p for p in raw.replace(";", ",").replace(" ", ",").split(",")]
    recipients = [r.strip() for r in (raw or []) if r and "@" in r]
    if not recipients:
        raise HTTPException(400, "Provide at least one valid email recipient.")

    data = await _build_payout_data(year, month)
    xlsx = await asyncio.to_thread(_build_payout_excel, data)
    pdf = await asyncio.to_thread(_build_payout_pdf, data)

    t = data["totals"]
    sp = data["split"]
    html = (
        f"<div style='font-family:Arial,sans-serif;color:#1A1A1A'>"
        f"<h2 style='color:#C04365;margin:0 0 8px'>Nishka Jewellery — Incentive Payout Sheet</h2>"
        f"<p style='margin:0 0 12px;color:#555'>Period: <b>{data['period_label']}</b> · "
        f"Split {sp['split_direct_pct']:.0f}% direct / {sp['split_store_pool_pct']:.0f}% store / {sp['split_ho_pool_pct']:.0f}% HO</p>"
        f"<table style='border-collapse:collapse;font-size:14px'>"
        f"<tr><td style='padding:4px 12px'>Employees</td><td style='padding:4px 12px;font-weight:700'>{t['employees_count']} ({t['eligible_count']} eligible)</td></tr>"
        f"<tr><td style='padding:4px 12px'>Gross incentive</td><td style='padding:4px 12px;font-weight:700'>AED {t['gross']:,.2f}</td></tr>"
        f"<tr><td style='padding:4px 12px'>Direct take-home</td><td style='padding:4px 12px;font-weight:700'>AED {t['direct']:,.2f}</td></tr>"
        f"<tr><td style='padding:4px 12px'>Store pool</td><td style='padding:4px 12px;font-weight:700'>AED {t['store_pool']:,.2f}</td></tr>"
        f"<tr><td style='padding:4px 12px'>HO pool</td><td style='padding:4px 12px;font-weight:700'>AED {t['ho_pool']:,.2f}</td></tr>"
        f"</table>"
        f"<p style='margin:14px 0 0;color:#777;font-size:12px'>Attached: full employee-wise + store-wise sheet (Excel) and a printable PDF. "
        f"Automated message — please do not reply.</p></div>"
    )
    fname = f"incentive_payout_{year}-{month:02d}"

    from routes.email_service import send_email_with_attachments
    result = await send_email_with_attachments(
        to_emails=recipients,
        subject=f"Nishka Incentive Payout Sheet — {data['period_label']}",
        html_body=html,
        attachments=[
            (f"{fname}.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            (f"{fname}.pdf", pdf, "application/pdf"),
        ],
    )

    # Persist the recipient list for next time (even if the send was suppressed).
    await db[DIST_COLLECTION].update_one(
        {"_id": DIST_ID},
        {"$set": {"payout_email_recipients": recipients,
                  "payout_email_updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )

    if result.get("suppressed"):
        return {"success": True, "suppressed": True, "recipients": recipients,
                "message": "Preview (Safety Mode): email NOT sent to avoid live mail. Recipients saved. "
                           "Sends for real on production."}
    if not result.get("success"):
        raise HTTPException(502, result.get("error") or "Email send failed.")
    return {"success": True, "recipients": recipients, "message": result.get("message")}
