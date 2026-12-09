"""pt.583 — monthly branch × category spend sheet (Excel) for HO's budget review: approved spend and POs issued, both AED incl. VAT.
Same visibility as the dashboard spend card (Finance / Chairman / MD / SuperAdmin everything; others only their categories)."""
import io
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from database import db
from routes.procurement_budget import paying, paying_name   # pt.630

router = APIRouter(prefix="/api/procurement", tags=["procurement-spend-export"])
APPROVED = ["approved", "po_created", "invoice_created", "closed"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _month(month: Optional[str]) -> str:
    if month and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", month):
        return month
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _ddmmyyyy(iso) -> str:
    s = str(iso or "")[:10]
    return f"{s[8:10]}/{s[5:7]}/{s[:4]}" if len(s) == 10 else ""


async def spend_rows(request: Request, month: Optional[str]) -> dict:
    from routes import procurement_catalog as catalog
    from routes.procurement import _branch_filter, _cat_in, _ctx, _flat_branch, _r2, _spend_scope, store_names
    actor, settings, caps = await _ctx(request)
    cats = await catalog.list_categories(include_inactive=True)
    vis = _spend_scope(actor, caps, cats, settings)
    if vis and not vis["categories"]:
        raise HTTPException(status_code=403, detail="Spend is shown to Finance, the Chairman, the MD and the heads of each category")
    month = _month(month)
    cat_names = {c["category_id"]: c["name"] for c in cats}
    names = await store_names()
    store = lambda b: names.get(_flat_branch(b)) or str(b or "—").upper()   # noqa: E731
    scope = _cat_in(vis["categories"]) if vis else _branch_filter(actor, caps)
    prs = await db.proc_requisitions.find({**scope, "request_type": {"$in": ["purchase", "bill"]}, "status": {"$in": APPROVED}, "approved_at": {"$regex": f"^{month}"}},
                                          {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "category_id": 1, "category_name": 1, "budget_category_id": 1, "budget_category_name": 1, "request_type": 1, "est_total": 1,
                                           "approved_at": 1, "for_department": 1, "department": 1, "requested_by.name": 1, "bill.supplier_name": 1, "selected_supplier_name": 1}).to_list(5000)
    pos = await db.proc_purchase_orders.find({"status": {"$nin": ["draft", "cancelled"]}, "issued_at": {"$regex": f"^{month}"}},
                                             {"_id": 0, "po_id": 1, "number": 1, "pr_id": 1, "pr_number": 1, "branch": 1, "deliver_branch": 1, "supplier.name": 1, "currency": 1,
                                              "total": 1, "total_aed": 1, "issued_at": 1, "is_bill": 1, "status": 1}).to_list(5000)
    pr_ids = list({p.get("pr_id") for p in pos if p.get("pr_id")} | {r["pr_id"] for r in prs})
    pr_cat = {r["pr_id"]: r async for r in db.proc_requisitions.find({"pr_id": {"$in": pr_ids}}, {"_id": 0, "pr_id": 1, "category_id": 1, "category_name": 1, "budget_category_id": 1, "budget_category_name": 1, "branch": 1})}
    pr_po = {p["pr_id"]: p for p in await db.proc_purchase_orders.find({"pr_id": {"$in": [r["pr_id"] for r in prs]}, "status": {"$ne": "cancelled"}},
                                                                       {"_id": 0, "pr_id": 1, "branch": 1, "supplier.name": 1}).to_list(5000)}
    allowed = set(vis["categories"]) if vis else None
    branches = None if vis or caps["all_branches"] else {store(b) for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b}
    approved = [{"number": r.get("number"), "date": _ddmmyyyy(r.get("approved_at")), "branch": store((pr_po.get(r["pr_id"]) or {}).get("branch") or r.get("branch")),
                 "category": cat_names.get(paying(r), paying_name(r)), "type": "Bill" if r.get("request_type") == "bill" else "Purchase",
                 "department": r.get("for_department") or r.get("department") or "", "supplier": (r.get("bill") or {}).get("supplier_name") or ((pr_po.get(r["pr_id"]) or {}).get("supplier") or {}).get("name") or r.get("selected_supplier_name") or "",
                 "by": (r.get("requested_by") or {}).get("name") or "", "aed": _r2(r.get("est_total"))} for r in prs]
    issued = []
    for p in pos:
        pr = pr_cat.get(p.get("pr_id")) or {}
        cid = paying(pr)   # pt.630 — spend is shown under the budget that pays
        b = store(p.get("branch") or pr.get("branch"))
        if (allowed is not None and cid not in allowed) or (branches is not None and b not in branches):
            continue
        aed = p["total_aed"] if p.get("total_aed") is not None else p.get("total")
        issued.append({"number": p.get("number"), "date": _ddmmyyyy(p.get("issued_at")), "branch": b, "deliver_to": store(p.get("deliver_branch")) if p.get("deliver_branch") else b,
                       "category": cat_names.get(cid, paying_name(pr)), "supplier": (p.get("supplier") or {}).get("name") or "", "pr_number": p.get("pr_number") or "",
                       "type": "Bill PO" if p.get("is_bill") else "PO", "currency": p.get("currency") or "AED", "total": _r2(p.get("total")), "aed": _r2(aed), "status": p.get("status")})
    y, m = int(month[:4]), int(month[5:7])
    return {"month": month, "label": f"{MONTHS[m - 1]} {y}", "approved": approved, "issued": issued, "limited": bool(vis)}


def _grid(rows: list) -> tuple:
    rows = [r for r in rows if abs(r["aed"] or 0) >= 0.005]   # a 0-value request adds no empty column / row (still in the lists)
    cats = sorted({r["category"] for r in rows}, key=lambda c: -sum(r["aed"] for r in rows if r["category"] == c))
    brs = sorted({r["branch"] for r in rows}, key=lambda b: -sum(r["aed"] for r in rows if r["branch"] == b))
    cell = {}
    for r in rows:
        cell[(r["branch"], r["category"])] = cell.get((r["branch"], r["category"]), 0) + r["aed"]
    return brs, cats, cell


@router.get("/spend/branch-sheet")
async def spend_branch_sheet_preview(request: Request, month: Optional[str] = None):
    """The same figures as the Excel, for the screen (totals per branch for both measures)."""
    d = await spend_rows(request, month)
    out = {}
    for k in ("approved", "issued"):
        brs, cats, cell = _grid(d[k])
        out[k] = {"total": round(sum(r["aed"] for r in d[k]), 2), "count": len(d[k]), "branches": [{"branch": b, "value": round(sum(cell.get((b, c), 0) for c in cats), 2)} for b in brs]}
    return {"month": d["month"], "label": d["label"], "limited": d["limited"], **out}


@router.get("/spend/branch-sheet/{month}.xlsx")
async def spend_branch_sheet(month: str, request: Request):
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    d = await spend_rows(request, month)
    wb = openpyxl.Workbook()
    dark, soft, money = PatternFill("solid", fgColor="1F2937"), PatternFill("solid", fgColor="F3F4F6"), '#,##0.00;-#,##0.00;"–"'
    thin = Border(top=Side(style="thin", color="9CA3AF"))

    def grid_sheet(ws, title: str, basis: str, rows: list):
        brs, cats, cell = _grid(rows)
        ws.append([f"{title} — {d['label']}"])
        ws["A1"].font = Font(bold=True, size=13)
        ws.append([f"AED, VAT included · {basis}" + (" · only the categories you look after" if d["limited"] else "")])
        ws["A2"].font = Font(italic=True, color="6B7280")
        ws.append([])
        ws.append(["Branch"] + cats + ["Total"])
        for c in ws[4]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), dark, Alignment(wrap_text=True, vertical="center")
        for b in brs:
            vals = [round(cell.get((b, c), 0), 2) for c in cats]
            ws.append([b] + vals + [round(sum(vals), 2)])
        tot = [round(sum(cell.get((b, c), 0) for b in brs), 2) for c in cats]
        ws.append(["Total"] + tot + [round(sum(tot), 2)])
        last = ws.max_row
        for c in ws[last]:
            c.font, c.fill, c.border = Font(bold=True), soft, thin
        for row in ws.iter_rows(min_row=5, max_row=last, min_col=2, max_col=len(cats) + 2):
            for c in row:
                c.number_format = money
        for i in range(len(cats) + 2):
            ws.column_dimensions[get_column_letter(i + 1)].width = 18 if i else 22
        ws.row_dimensions[4].height = 32
        ws.freeze_panes = "B5"
        if not rows:
            ws.append([])
            ws.append(["Nothing in this month."])

    def list_sheet(ws, head: list, keys: list, rows: list, widths: list):
        ws.append(head)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), dark
        for r in sorted(rows, key=lambda x: (x["branch"], x["category"], x["number"] or "")):
            ws.append([r.get(k) for k in keys])
        for i, w in enumerate(widths):
            ws.column_dimensions[get_column_letter(i + 1)].width = w
        for i, k in enumerate(keys):
            if k in ("aed", "total"):
                for row in ws.iter_rows(min_row=2, min_col=i + 1, max_col=i + 1):
                    for c in row:
                        c.number_format = money
        ws.freeze_panes = "A2"

    ws = wb.active
    ws.title = "Approved spend"
    grid_sheet(ws, "Approved spend by branch × category", "purchase & bill requests whose final approval fell in the month (the dashboard spend card)", d["approved"])
    grid_sheet(wb.create_sheet("POs issued"), "Purchase orders issued by branch × category", "POs issued in the month, by cost-center branch (USD / INR POs in AED)", d["issued"])
    list_sheet(wb.create_sheet("Approved requests"), ["Request", "Approved on", "Branch", "Category", "Type", "Department", "Supplier", "Requested by", "AED incl. VAT"],
               ["number", "date", "branch", "category", "type", "department", "supplier", "by", "aed"], d["approved"], [16, 13, 16, 26, 10, 20, 32, 26, 16])
    list_sheet(wb.create_sheet("PO list"), ["PO", "Issued on", "Branch (cost center)", "Deliver to", "Category", "Supplier", "Request", "Type", "Currency", "Total", "AED incl. VAT", "Status"],
               ["number", "date", "branch", "deliver_to", "category", "supplier", "pr_number", "type", "currency", "total", "aed", "status"], d["issued"], [16, 13, 18, 16, 26, 32, 16, 9, 9, 14, 16, 10])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="branch-spend-{d["month"]}.xlsx"'})
