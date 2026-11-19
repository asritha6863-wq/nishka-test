"""pt.495 — store licences out and in: one-tap renewal calendar (Excel + PDF, next 6 / 12 months, overdue first, with the
renewal checklist) for accountants, plus a fill-in sheet (every store's e-mail, phone, Trade licence / Ejari / labour card
number + issue + expiry) that can be uploaded back — empty cells keep what is saved, a preview lists every change first."""
import io
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from routes.branch_docs import KINDS, STEPS, _ddmm, _stores, apply_set, build_set, require, snapshot

router = APIRouter(prefix="/api/branch-docs", tags=["Store licences"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
COLS: List[Tuple[str, Tuple[str, ...]]] = [("Branch ID", ("branch_id",)), ("Store", ("name",)), ("Store e-mail", ("email",)), ("Store phone", ("phone",)),
                                          ("Store address", ("address",)), ("Map location (Google Maps link)", ("map_url",))] + [
    (f"{label} {h}", ("docs", k, f)) for k, label in KINDS.items() for h, f in (("no.", "number"), ("issue date", "issue_date"), ("expiry date", "expiry_date"))]


def _month_keys(today: str, n: int) -> List[str]:
    y, m = int(today[:4]), int(today[5:7])
    return [f"{y + (m - 1 + i) // 12}-{(m - 1 + i) % 12 + 1:02d}" for i in range(n)]


def _renew_from(iso: str) -> str:
    return (date.fromisoformat(iso) - timedelta(days=60)).isoformat()


def calendar_data(snap: dict, months: int) -> dict:
    ev = []
    for b in snap["branches"]:
        for k, d in b["docs"].items():
            if d["expiry_date"]:
                ev.append({"store": b["name"], "label": d["label"], "number": d.get("number") or "", "issue_date": d.get("issue_date"),
                           "expiry_date": d["expiry_date"], "days_left": d["days_left"], "status": d["status"], "steps": d["steps"]})
    ev.sort(key=lambda e: (e["expiry_date"], e["store"]))
    keys = _month_keys(snap["today"], months)
    return {"keys": keys, "overdue": [e for e in ev if e["status"] == "expired"],
            "by_month": {mk: [e for e in ev if e["status"] != "expired" and e["expiry_date"][:7] == mk] for mk in keys},
            "later": sum(1 for e in ev if e["expiry_date"][:7] > keys[-1]), "missing": snap["counts"]["missing"]}


def _when(e: dict) -> str:
    n = e["days_left"]
    return f"expired {-n} d ago" if n < 0 else "today" if n == 0 else f"{n} days"


def _step_txt(v: Optional[dict], tick: str) -> str:
    return f"{tick} {(v.get('by_name') or '').split(' ')[0].title()} {_ddmm((v.get('at') or '')[:10]) if v.get('at') else ''}".strip() if v else "—"


def _month_label(mk: str) -> str:
    return f"{MONTHS[int(mk[5:7]) - 1]} {mk[:4]}"


def _fname(ext: str, today: str, months: int) -> str:
    return f"Nishka_licence_renewals_{today}_{months}m.{ext}"


def _xlsx_calendar(snap: dict, cal: dict, months: int) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Renewal calendar"
    head = ["Expiry date", "Store", "Document", "Number", "Issue date", "Renew from", "Days left", "Documents prepared", "Fees paid", "Application submitted"]
    ws.append([f"Store licence renewal calendar — next {months} months from {_ddmm(snap['today'])}"])
    ws.append([f"Company TRN {snap['trn']} · renew at least 2 months before expiry · {cal['missing']} documents still have no expiry date"])
    ws["A1"].font = Font(bold=True, size=14, color="C04365")
    ws["A2"].font = Font(italic=True, color="6B7280")
    ws.append([])
    ws.append(head)
    for c in ws[4]:
        c.font, c.fill = Font(bold=True, color="C04365"), PatternFill("solid", fgColor="F8E8EC")

    def section(title: str, rows: List[dict], fill: str, font: str):
        ws.append([title])
        r = ws.max_row
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(head))
        ws.cell(r, 1).font, ws.cell(r, 1).fill = Font(bold=True, color=font), PatternFill("solid", fgColor=fill)
        if not rows:
            ws.append(["", "Nothing due"])
            ws.cell(ws.max_row, 2).font = Font(italic=True, color="9CA3AF")
        for e in rows:
            ws.append([date.fromisoformat(e["expiry_date"]), e["store"], e["label"], e["number"], date.fromisoformat(e["issue_date"]) if e["issue_date"] else None,
                       date.fromisoformat(_renew_from(e["expiry_date"])), _when(e)] + [_step_txt(e["steps"].get(s), "✓") for s in STEPS])
            rr = ws.max_row
            for col in (1, 5, 6):
                ws.cell(rr, col).number_format = "DD/MM/YYYY"
            ws.cell(rr, 7).font = Font(bold=True, color="B91C1C" if e["days_left"] < 0 else "B45309" if e["days_left"] <= 60 else "166534")
    if cal["overdue"]:
        section(f"OVERDUE — expired, renew now ({len(cal['overdue'])})", cal["overdue"], "FEE2E2", "991B1B")
    for mk in cal["keys"]:
        section(f"{_month_label(mk)} — {len(cal['by_month'][mk])} due", cal["by_month"][mk], "1E1B2E", "FFFFFF")
    if cal["later"]:
        ws.append([f"{cal['later']} more after {_month_label(cal['keys'][-1])}"])
    for i, w in enumerate((13, 18, 15, 18, 12, 12, 16, 20, 18, 22), start=1):
        ws.column_dimensions[ws.cell(4, i).column_letter].width = w
    ws.freeze_panes = "A5"
    ws2 = wb.create_sheet("All stores")
    ws2.append([h for h, _ in COLS[1:]])
    for c in ws2[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="C04365"), PatternFill("solid", fgColor="F8E8EC"), Alignment(wrap_text=True)
    for b in snap["branches"]:
        ws2.append(_store_row(b)[1:])
        _date_formats(ws2, ws2.max_row, offset=1)
    for i in range(1, len(COLS)):
        ws2.column_dimensions[ws2.cell(1, i).column_letter].width = 16
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _store_row(b: dict) -> list:
    out = []
    for _h, path in COLS:
        v = b.get(path[0]) if len(path) == 1 else (b["docs"][path[1]].get(path[2]))
        out.append(date.fromisoformat(v) if v and path[-1] in ("issue_date", "expiry_date") else (v or None))
    return out


def _date_formats(ws, row: int, offset: int = 0):
    for i, (_h, path) in enumerate(COLS, start=1):
        if path[-1] in ("issue_date", "expiry_date") and i - offset >= 1:
            ws.cell(row, i - offset).number_format = "DD/MM/YYYY"


def _pdf_calendar(snap: dict, cal: dict, months: int) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title="Store licence renewal calendar")
    ss = getSampleStyleSheet()
    rose, ink = colors.HexColor("#C04365"), colors.HexColor("#1E1B2E")
    story = [Paragraph(f"<font color='#C04365'><b>Store licence renewal calendar</b></font> — next {months} months from {_ddmm(snap['today'])}", ss["Title"]),
             Paragraph(f"Nishka Jewellery · Company TRN {snap['trn']} · renew at least 2 months before expiry · "
                       f"{cal['missing']} documents still have no expiry date", ss["Normal"]), Spacer(1, 6)]
    head = ["Expiry", "Store", "Document", "Number", "Renew from", "Days left", "Documents", "Fees paid", "Submitted"]
    widths = [22 * mm, 34 * mm, 30 * mm, 38 * mm, 24 * mm, 26 * mm, 32 * mm, 32 * mm, 32 * mm]

    def block(title: str, rows: List[dict], bg):
        data = [head] + ([[_ddmm(e["expiry_date"]), e["store"], e["label"], e["number"] or "—", _ddmm(_renew_from(e["expiry_date"])), _when(e)]
                          + [_step_txt(e["steps"].get(s), "Done") for s in STEPS] for e in rows] or [["", "Nothing due", "", "", "", "", "", "", ""]])
        t = Table(data, colWidths=widths, repeatRows=1)
        style = [("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8), ("TEXTCOLOR", (0, 0), (-1, 0), rose),
                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F8E8EC")), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E5E7EB")),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        for i, e in enumerate(rows, start=1):
            style.append(("TEXTCOLOR", (5, i), (5, i), colors.HexColor("#B91C1C" if e["days_left"] < 0 else "#B45309" if e["days_left"] <= 60 else "#166534")))
        if not rows:
            style.append(("TEXTCOLOR", (1, 1), (1, 1), colors.HexColor("#9CA3AF")))
        t.setStyle(TableStyle(style))
        bar = Table([[title]], colWidths=[sum(widths)])
        bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                                 ("FONT", (0, 0), (-1, -1), "Helvetica-Bold", 9)]))
        story.append(KeepTogether([bar, t, Spacer(1, 6)]))
    if cal["overdue"]:
        block(f"OVERDUE — expired, renew now ({len(cal['overdue'])})", cal["overdue"], colors.HexColor("#B91C1C"))
    for mk in cal["keys"]:
        block(f"{_month_label(mk)} — {len(cal['by_month'][mk])} due", cal["by_month"][mk], ink)
    if cal["later"]:
        story.append(Paragraph(f"{cal['later']} more after {_month_label(cal['keys'][-1])}.", ss["Normal"]))
    doc.build(story)
    return buf.getvalue()


def _file(content: bytes, media: str, name: str) -> Response:
    return Response(content=content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@router.get("/calendar.xlsx")
async def calendar_xlsx(request: Request, months: int = Query(12, ge=1, le=24)):
    await require(request, "read")
    snap = await snapshot()
    return _file(_xlsx_calendar(snap, calendar_data(snap, months), months), XLSX, _fname("xlsx", snap["today"], months))


@router.get("/calendar.pdf")
async def calendar_pdf(request: Request, months: int = Query(12, ge=1, le=24)):
    await require(request, "read")
    snap = await snapshot()
    return _file(_pdf_calendar(snap, calendar_data(snap, months), months), "application/pdf", _fname("pdf", snap["today"], months))


@router.get("/template.xlsx")
async def template_xlsx(request: Request):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    await require(request, "edit")
    snap = await snapshot()
    wb = Workbook()
    ws = wb.active
    ws.title = "Store details"
    ws.append([h for h, _ in COLS])
    for c in ws[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="C04365"), PatternFill("solid", fgColor="F8E8EC"), Alignment(wrap_text=True, vertical="center")
    grey = PatternFill("solid", fgColor="F3F4F6")
    for b in snap["branches"]:
        ws.append(_store_row(b))
        r = ws.max_row
        _date_formats(ws, r)
        ws.cell(r, 1).fill = ws.cell(r, 2).fill = grey
    for i, (_h, path) in enumerate(COLS, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = 12 if i == 1 else 34 if path[0] in ("address", "map_url") else 16
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "C2"
    how = wb.create_sheet("How to fill")
    for line in ("How to fill this sheet", "", "1. Keep the Branch ID and Store columns exactly as downloaded (grey).",
                 "2. Type or correct the e-mail, phone, address, numbers and dates — dates as DD/MM/YYYY (e.g. 25/12/2026).",
                 "   Map location: paste the store's Google Maps link (Share → Copy link) or coordinates like 25.2048, 55.2708.",
                 "   Labour card = the store's establishment / labour card.",
                 "3. Leave a cell empty to keep what is already saved.", "4. In Nishka One → Licences & renewals click 'Upload filled sheet',",
                 "   pick 'Update what is saved' (the sheet replaces saved details) or 'Only fill empty boxes' (saved details stay as they are),",
                 "   check the list of changes, then click Save.",
                 "5. New store: add a row at the bottom with a new Branch ID (e.g. JBR) and the store name, then tick",
                 "   'Add new stores from the sheet' when uploading (HR, leadership or administrators only).",
                 "", f"Company TRN (same for every store): {snap['trn']}"):
        how.append([line])
    how["A1"].font = Font(bold=True, size=13, color="C04365")
    how.column_dimensions["A"].width = 90
    buf = io.BytesIO()
    wb.save(buf)
    return _file(buf.getvalue(), XLSX, f"Nishka_store_details_{snap['today']}.xlsx")


_LABELS: Dict[str, str] = {"metadata.email": "Store e-mail", "metadata.phone": "Store phone", "metadata.address": "Store address", "metadata.map_url": "Map location",
                           **{f"metadata.docs.{k}.{f}": f"{label} {h}" for k, label in KINDS.items()
                              for h, f in (("no.", "number"), ("issue date", "issue_date"), ("expiry date", "expiry_date"))}}


def _cell(v, path: Tuple[str, ...]):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _current(md: dict, key: str):
    parts = key.split(".")[1:]
    cur = md
    for p in parts:
        cur = (cur or {}).get(p) if isinstance(cur, dict) else None
    return cur


@router.post("/import")
async def import_sheet(request: Request, file: UploadFile = File(...), apply: bool = Query(False),
                       mode: str = Query("update", pattern="^(update|fill_empty)$"), add_stores: bool = Query(False)):
    """mode update = the sheet replaces what is saved · fill_empty = only boxes that are still empty get filled.
    add_stores = a row with a Branch ID that is not a store yet creates that store (HR / leadership / admins)."""
    from openpyxl import load_workbook
    from helpers.branch_sync import find_branch_master
    from routes.branches import create_branch_master
    p = await require(request, "edit")
    if add_stores and not p["admin"]:
        raise HTTPException(status_code=403, detail="Only HR, leadership or administrators can add a new store")
    data = await file.read()
    if not data or len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Upload the filled Excel sheet (under 5 MB)")
    try:
        ws = load_workbook(io.BytesIO(data), data_only=True).worksheets[0]
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="That is not an Excel (.xlsx) file")
    rows = list(ws.iter_rows(values_only=True))
    hdr = next((i for i, r in enumerate(rows[:5]) if r and str(r[0] or "").strip().lower() == "branch id"), None)
    if hdr is None:
        raise HTTPException(status_code=400, detail="This is not the fill-in sheet — download it again from Licences & renewals")
    idx = {str(h or "").strip().lower(): i for i, h in enumerate(rows[hdr])}
    masters = {str((m.get("metadata") or {}).get("branch_id") or "").upper(): m for m in await _stores()}
    out, stores, kept, new_ids = [], 0, 0, set()
    for r in rows[hdr + 1:]:
        bid = _cell(r[0] if r else None, ("branch_id",))
        if not bid:
            continue
        stores += 1
        m = masters.get(bid.upper())
        if m:
            bid = (m.get("metadata") or {}).get("branch_id") or bid
        typed = _cell(r[1] if len(r) > 1 else None, ("name",))
        res = {"branch_id": bid, "store": (m or {}).get("value") or typed or bid, "changes": [], "error": None, "new_store": not m, "kept": 0}
        if not m:
            twin = await find_branch_master(bid) or (await find_branch_master(typed) if typed else None)
            if twin:
                tm = twin.get("metadata") or {}
                res["error"] = (f"Same store as {twin.get('value')} (Branch ID {tm.get('branch_id')}) — use that Branch ID"
                                + (" — it is switched off, switch it on in Branch Management first" if tm.get("is_active") is False else ""))
            elif not add_stores:
                res["error"] = "Store not found — keep the Branch ID as downloaded, or tick 'Add new stores from the sheet' to add it"
            elif not typed:
                res["error"] = "New store: type the store name in the Store column"
            elif bid.upper() in new_ids:
                res["error"] = "This new store is already in the sheet above"
            if res["error"]:
                out.append(res)
                continue
            new_ids.add(bid.upper())
            res["store"] = typed.upper()
        body: Dict[str, object] = {}
        for h, path in COLS[2:]:
            i = idx.get(h.lower())
            v = _cell(r[i], path) if i is not None and i < len(r) else None
            if v is None:
                continue
            if len(path) == 1:
                body[path[0]] = v
            else:
                body.setdefault("docs", {}).setdefault(path[1], {})[path[2]] = v
        md = (m or {}).get("metadata") or {}
        try:
            st = {k: v for k, v in build_set(body, md).items() if (v or None) != (_current(md, k) or None)}
        except HTTPException as e:
            res["error"] = str(e.detail)
            out.append(res)
            continue
        if mode == "fill_empty" and m:
            full = {k: v for k, v in st.items() if _current(md, k) in (None, "")}
            res["kept"] = len(st) - len(full)
            kept += res["kept"]
            st = full
        res["changes"] = [{"field": _LABELS.get(k, k), "old": _current(md, k), "new": v} for k, v in st.items()]
        if apply and not m:
            try:
                created = await create_branch_master(bid, typed)
            except HTTPException as e:
                res["error"] = str(e.detail)
                out.append(res)
                continue
            bid = created.get("branch_id") or bid.upper()
        if apply and st:
            await apply_set(bid, st, p["eid"])
        if res["changes"] or res["new_store"]:
            out.append(res)
    ok = [x for x in out if not x["error"] and (x["changes"] or x["new_store"])]
    return {"applied": apply, "mode": mode, "add_stores": add_stores, "stores": stores, "rows": out, "changed": len(ok), "kept": kept,
            "new_stores": sum(1 for x in ok if x["new_store"]), "errors": sum(1 for x in out if x["error"]),
            "fields": sum(len(x["changes"]) for x in ok), "can_add_stores": p["admin"]}
