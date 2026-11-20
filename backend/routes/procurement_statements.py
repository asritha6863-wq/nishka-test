"""pt.286 — Supplier statements: a month's approved (and paid) invoices per supplier as a PDF for payment runs."""
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response

from database import db
from helpers import proc_fx as fx  # pt.544
from helpers.pdf_table import generate_sections_pdf, generate_table_pdf

router = APIRouter(prefix="/api/procurement", tags=["procurement-statements"])
UAE = timedelta(hours=4)
STATUSES = ("approved", "paid")


def _r2(v) -> float:
    try:
        return round(float(v or 0), 2)
    except Exception:
        return 0.0


def _month(m: Optional[str]) -> str:
    return m if m and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", m) else (datetime.now(timezone.utc) + UAE).strftime("%Y-%m")


def _ddmmyyyy(s: Optional[str]) -> str:
    return f"{s[8:10]}/{s[5:7]}/{s[0:4]}" if s and len(s) >= 10 else "—"


def _label(m: str) -> str:
    return datetime(int(m[:4]), int(m[5:7]), 1).strftime("%B %Y")


def _skey(inv: dict) -> str:
    return inv.get("supplier_id") or f"name:{str(inv.get('supplier_name') or '').strip().lower()}"


async def _invoices(month: str, scope: dict) -> list:
    q = {**scope, "status": {"$in": list(STATUSES)}, "approved_at": {"$regex": f"^{month}"}}
    return [_in_aed(i) for i in await db.proc_invoices.find(q, {"_id": 0, "history": 0}).sort([("supplier_name", 1), ("approved_at", 1)]).to_list(2000)]


def _in_aed(inv: dict) -> dict:
    """pt.544 — statements are in AED: a USD / INR invoice is converted at its PO's rate (the original amount stays in the description)."""
    cur = fx.norm(inv.get("currency"))
    if cur == "AED":
        return inv
    rate = inv.get("fx_per_aed")
    lines = [dict(x) for x in inv.get("lines") or [{}]]
    lines[0]["description"] = f"{lines[0].get('description') or ''} [{fx.money(inv.get('total'), cur)}]"
    return {**inv, "lines": lines, "subtotal": fx.to_aed(inv.get("subtotal"), cur, rate), "vat_amount": fx.to_aed(inv.get("vat_amount"), cur, rate),
            "total": inv.get("total_aed") if inv.get("total_aed") is not None else fx.to_aed(inv.get("total"), cur, rate)}


def _group(invs: list) -> list:
    groups: dict = {}
    for inv in invs:
        g = groups.setdefault(_skey(inv), {"supplier_key": _skey(inv), "supplier_id": inv.get("supplier_id"), "supplier_name": inv.get("supplier_name") or "—", "count": 0, "total": 0.0, "vat": 0.0,
                                            "paid_total": 0.0, "unpaid_total": 0.0, "paid_count": 0, "unpaid_count": 0, "branches": set(), "invoices": []})
        g["count"] += 1
        g["total"] += _r2(inv.get("total"))
        g["vat"] += _r2(inv.get("vat_amount"))
        if inv.get("status") == "paid":
            g["paid_total"] += _r2(inv.get("total")); g["paid_count"] += 1
        else:
            g["unpaid_total"] += _r2(inv.get("total")); g["unpaid_count"] += 1
        g["branches"].add(inv.get("branch") or "")
        g["invoices"].append(inv)
    out = []
    for g in groups.values():
        g["branches"] = sorted(b for b in g["branches"] if b)
        for k in ("total", "vat", "paid_total", "unpaid_total"):
            g[k] = _r2(g[k])
        out.append(g)
    out.sort(key=lambda g: (-g["unpaid_total"], -g["total"]))
    return out


def _rows(invs: list) -> list:
    rows = []
    for i, inv in enumerate(invs, 1):
        ref = inv.get("po_number") or inv.get("pr_number") or "—"
        desc = (inv.get("lines") or [{}])[0].get("description") or inv.get("notes") or ""
        if len(inv.get("lines") or []) > 1:
            desc += f" (+{len(inv['lines']) - 1} more)"
        status = f"PAID {_ddmmyyyy(inv.get('paid_at'))}" + (f" · {inv.get('payment_ref')}" if inv.get("payment_ref") else "") if inv.get("status") == "paid" else "UNPAID"
        rows.append([i, inv.get("supplier_invoice_no") or "—", _ddmmyyyy(inv.get("invoice_date")), _ddmmyyyy(inv.get("approved_at")), ref, inv.get("branch") or "", desc[:70],
                     _r2(inv.get("subtotal")), _r2(inv.get("vat_amount")), _r2(inv.get("total")), status])
    return rows


COLUMNS = ["#", "Invoice no", "Inv. date", "Approved", "PO / PR", "Store", "Description", "Subtotal", "VAT", "Total (AED)", "Status"]
WIDTHS = [8, 30, 20, 20, 26, 22, 68, 22, 18, 24, 34]


def _section(g: dict, month: str) -> dict:
    rows = _rows(g["invoices"])
    rows.append(["", "", "", "", "", "", "TOTAL", _r2(sum(_r2(i.get("subtotal")) for i in g["invoices"])), g["vat"], g["total"], f"unpaid {g['unpaid_total']:,.2f}"])
    return {"heading": f"{g['supplier_name']} — {g['count']} invoice(s) · AED {g['total']:,.2f} · unpaid AED {g['unpaid_total']:,.2f}",
            "kpis": [("Invoices", str(g["count"])), ("Total", f"AED {g['total']:,.2f}"), ("Paid", f"AED {g['paid_total']:,.2f} ({g['paid_count']})"), ("To pay", f"AED {g['unpaid_total']:,.2f} ({g['unpaid_count']})"), ("Stores", ", ".join(g["branches"]) or "—")],
            "columns": COLUMNS, "rows": rows, "col_widths": WIDTHS}


def _pdf_name(month: str, name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40] or "supplier"
    return f"Statement_{safe}_{month}.pdf"


async def _ctx(request: Request):
    from routes.procurement import _ctx as ctx, _branch_filter
    actor, settings, caps = await ctx(request)
    if not (caps["finance"] or caps["procurement"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Finance and procurement can see supplier statements")
    return actor, settings, caps, _branch_filter(actor, caps)


@router.get("/statements")
async def statements(request: Request, month: Optional[str] = None):
    """Suppliers with approved / paid invoices in the month (by Finance approval date)."""
    actor, settings, caps, scope = await _ctx(request)
    month = _month(month)
    groups = _group(await _invoices(month, scope))
    sups = [{k: v for k, v in g.items() if k != "invoices"} | {"invoice_ids": [i["inv_id"] for i in g["invoices"]]} for g in groups]
    return {"month": month, "label": _label(month), "suppliers": sups, "count": sum(g["count"] for g in groups), "total": _r2(sum(g["total"] for g in groups)),
            "unpaid_total": _r2(sum(g["unpaid_total"] for g in groups)), "paid_total": _r2(sum(g["paid_total"] for g in groups)),
            "basis": "Invoices approved by Finance in the month (bill-approval requests included); paid ones are marked with the payment date."}


@router.get("/statements/pdf")
async def statement_pdf(request: Request, month: Optional[str] = None, supplier: Optional[str] = None, all: bool = False, unpaid_only: bool = False):
    """One supplier (supplier = supplier_id or 'name:<lower name>' key) or all suppliers sectioned in one PDF."""
    actor, settings, caps, scope = await _ctx(request)
    month = _month(month)
    invs = await _invoices(month, scope)
    if unpaid_only:
        invs = [i for i in invs if i.get("status") != "paid"]
    groups = _group(invs)
    company = f"{settings.get('company_name') or 'Nishka Jewellery'}" + (f" · TRN {settings['company_trn']}" if settings.get("company_trn") else "") + (f" · Trade licence no. {settings['company_trade_licence']}" if settings.get("company_trade_licence") else "")
    if not all:
        g = next((g for g in groups if g["supplier_key"] == supplier), None)
        if not g:
            raise HTTPException(status_code=404, detail="No approved invoices for that supplier in this month")
        sec = _section(g, month)
        pdf = generate_table_pdf(title=f"Supplier statement — {g['supplier_name']}", columns=COLUMNS, rows=sec["rows"], period_label=f"{_label(month)} · approved invoices{' · unpaid only' if unpaid_only else ''}",
                                 summary_kpis=sec["kpis"], col_widths=WIDTHS, landscape_mode=True,
                                 note=f"{company}  |  Statement of invoices approved by Finance in {_label(month)}; PAID rows show the payment date{' and reference' if any(i.get('payment_ref') for i in g['invoices']) else ''}. Prepared by {actor.get('name')}.")
        await _audit_stmt(actor, month, g["supplier_name"], g["count"], g["total"])
        return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{_pdf_name(month, g["supplier_name"])}"'})
    if not groups:
        raise HTTPException(status_code=404, detail="No approved invoices in this month")
    total = _r2(sum(g["total"] for g in groups))
    unpaid = _r2(sum(g["unpaid_total"] for g in groups))
    kpis = [("Suppliers", str(len(groups))), ("Invoices", str(sum(g["count"] for g in groups))), ("Total", f"AED {total:,.2f}"), ("To pay", f"AED {unpaid:,.2f}"), ("Paid", f"AED {total - unpaid:,.2f}")]
    summary_rows = [[i, g["supplier_name"], g["count"], g["paid_count"], g["unpaid_count"], g["total"], g["unpaid_total"]] for i, g in enumerate(groups, 1)]
    sections = [{"heading": "Payment run summary", "columns": ["#", "Supplier", "Invoices", "Paid", "Unpaid", "Total (AED)", "To pay (AED)"], "rows": summary_rows, "col_widths": [8, 90, 22, 18, 20, 32, 32]}]
    sections += [{**_section(g, month), "page_break": True} for g in groups]
    pdf = generate_sections_pdf(title="Supplier statements — payment run", sections=sections, period_label=f"{_label(month)} · {len(groups)} supplier(s){' · unpaid only' if unpaid_only else ''}", summary_kpis=kpis,
                                landscape_mode=True, note=f"{company}  |  Invoices approved by Finance in {_label(month)}; PAID rows show the payment date. Prepared by {actor.get('name')}.")
    await _audit_stmt(actor, month, "ALL SUPPLIERS", sum(g["count"] for g in groups), total)
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="Statements_all_suppliers_{month}.pdf"'})


async def _audit_stmt(actor, month, name, n, total):
    from routes.procurement import _audit
    await _audit(actor, "statement_downloaded", "statement", f"{month}:{name}", name, f"{_label(month)} · {n} invoice(s) · AED {total:,.2f}", "")
