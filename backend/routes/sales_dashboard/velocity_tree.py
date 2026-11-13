# ruff: noqa: F403, F405
"""pt.515 — Stock Velocity Radar: one fixed drill order (Supplier → Product → Category → Sub-category → Collection → Make)
with a trend per row, and a PDF / Excel download holding every level in one file (sorted by units sold or by trend)."""
import calendar
import io
import re
from datetime import date as _date, datetime as _dt

from .core import *  # noqa: F401,F403

TREE_LEVELS = [("supplier_name", "Supplier"), ("product", "Product"), ("category", "Category"), ("sub_category", "Sub-category"),
               ("collection", "Collection"), ("sub_brand", "Make")]
SORTS = {"pcs": "Units sold (most first)", "trend": "Trend (fast to slow moving)"}


def month_window(months: int, from_date: Optional[str], to_date: Optional[str]) -> tuple:
    """Same window as the radar: last N calendar months, or the dashboard's custom range."""
    today = _date.today()
    starts, y, m = [], today.year, today.month
    for _ in range(months):
        starts.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    starts.reverse()
    ly, lm = map(int, starts[-1].split("-"))
    date_from, date_to = from_date[:10] if from_date else f"{starts[0]}-01", to_date[:10] if to_date else f"{starts[-1]}-{calendar.monthrange(ly, lm)[1]:02d}"
    try:
        df, dt = _dt.strptime(date_from, "%Y-%m-%d").date(), _dt.strptime(date_to, "%Y-%m-%d").date()
        if df <= dt:
            starts, y, m = [], df.year, df.month
            while (y, m) <= (dt.year, dt.month):
                starts.append(f"{y:04d}-{m:02d}")
                m += 1
                if m == 13:
                    m, y = 1, y + 1
    except ValueError:
        pass
    return date_from, date_to, starts


def trend_of(monthly: dict, starts: list) -> dict:
    """Prior half vs recent half of the window (pieces per month) → trend % and a plain movement word."""
    half = max(1, len(starts) // 2)
    prior, recent = starts[:half], starts[half:] or starts[-1:]
    pa = sum(float((monthly.get(k) or {}).get("pcs", 0)) for k in prior) / len(prior)
    ra = sum(float((monthly.get(k) or {}).get("pcs", 0)) for k in recent) / len(recent)
    pct = round((ra - pa) / pa * 100, 1) if pa > 0 else None
    if pa > 0 and ra <= 0:
        move = "Stopped"
    elif pa <= 0:   # no baseline (returns can make a month negative)
        move = "New" if ra > 0 else "—"
    else:
        move = "Fast" if pct >= 20 else "Slowing" if pct <= -20 else "Steady"
    return {"prior_avg_pcs": round(pa, 1), "recent_avg_pcs": round(ra, 1), "trend_pct": pct, "movement": move}


def sort_key(sort: str):
    if sort == "trend":   # fast → slow: new lines first, stopped last; ties by pieces
        return lambda g: (1e9 if g.get("movement") == "New" else (g["trend_pct"] if g.get("trend_pct") is not None else -1e9), g.get("pcs", 0))
    return lambda g: (g.get("pcs", 0), g.get("amount", 0))


async def scope_match(employee_id: str, article_type: Optional[str], purities: Optional[str], branches: Optional[str], date_from: str, date_to: str) -> dict:
    """Same scope as the radar: article types, purity chip, RBAC branches ∩ the dashboard's branch chip."""
    from helpers.branch_scope import get_user_allowed_branches
    at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()] if article_type else list(GOLD_WEIGHT_TYPES) + list(STUDDED_TYPES)
    match: dict = {"date": {"$gte": date_from, "$lte": date_to}, "article_type": {"$in": at_list}, "supplier_name": {"$nin": [None, ""]}}
    p_list = [p.strip().upper() for p in (purities or "").split(",") if p.strip()]
    if p_list:
        match["purity"] = {"$in": p_list}
    allowed = {(b or "").strip().upper() for b in (await get_user_allowed_branches(db, employee_id) or [])}
    if branches:
        wanted = {b.strip().upper() for b in branches.split(",") if b.strip()}
        allowed = allowed & wanted if allowed else wanted
    if allowed:
        expanded: set = set()
        for cn in allowed:
            expanded.update(get_all_variants(cn))
        if expanded:
            match["branch"] = {"$in": list(expanded)}
    return match


async def build_tree(match: dict, starts: list, sort: str) -> list:
    """Flat, depth-first rows of the full Supplier → … → Make tree, children sorted inside their parent."""
    keys = ["s", "p", "c", "sc", "co", "sb"]   # short keys + months as columns: the shared cluster is slow to send big results
    pcs = {"$ifNull": ["$pcs", 1]}
    month = {"$substrBytes": ["$date", 0, 7]}
    pipeline = [{"$match": match}, *await home_branch_stages_from_match(db, match), {"$group": {
        "_id": {k: {"$ifNull": [f"${f}", ""]} for k, (f, _) in zip(keys, TREE_LEVELS)}, "a": {"$sum": "$net_amount"},
        **{f"m{i}": {"$sum": {"$cond": [{"$eq": [month, mo]}, pcs, 0]}} for i, mo in enumerate(starts)}}}]
    root: dict = {"children": {}}
    for r in await db[SALES_COL].aggregate(pipeline, allowDiskUse=True).to_list(None):
        node = root
        months = [r.get(f"m{i}", 0) for i in range(len(starts))]
        for k in keys:
            label = (r["_id"].get(k) or "").strip() or "—"
            node = node["children"].setdefault(label, {"children": {}, "pcs": 0, "amount": 0.0, "monthly": {}})
            node["pcs"] += sum(months)
            node["amount"] += r.get("a", 0) or 0
            for mo, v in zip(starts, months):
                node["monthly"].setdefault(mo, {"pcs": 0})["pcs"] += v
    out: list = []

    def walk(children: dict, depth: int, parent_pcs: float, path: list):
        rows = []
        for label, n in children.items():
            rows.append({"label": label, "pcs": int(n["pcs"]), "amount": round(n["amount"], 2), "node": n, **trend_of(n["monthly"], starts)})
        rows.sort(key=sort_key(sort), reverse=True)
        for g in rows:
            n = g.pop("node")
            out.append({**g, "depth": depth, "level": TREE_LEVELS[depth][1], "path": path + [g["label"]],
                        "share_pct": round(g["pcs"] / parent_pcs * 100, 1) if parent_pcs else 0.0,
                        "monthly": [int((n["monthly"].get(k) or {}).get("pcs", 0)) for k in starts]})
            if depth + 1 < len(TREE_LEVELS):
                walk(n["children"], depth + 1, g["pcs"], path + [g["label"]])

    walk(root["children"], 0, sum(n["pcs"] for n in root["children"].values()), [])
    return out


def _trend_txt(r: dict) -> str:
    return "new" if r["movement"] == "New" else (f"{r['trend_pct']:+.0f}%" if r["trend_pct"] is not None else "—")


def _xlsx(rows: list, starts: list, title: str, sub: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Velocity tree"
    ws["A1"], ws["A2"] = title, sub
    ws["A1"].font, ws["A2"].font = Font(size=14, bold=True, color="7E1B27"), Font(size=10, italic=True, color="6B7280")
    heads = ["Level", "Supplier / item", "Pieces", "Amount (AED)", "Share of parent %", "Prior avg pcs/mo", "Recent avg pcs/mo", "Trend %", "Movement"] + [
        _dt.strptime(k, "%Y-%m").strftime("%b %Y") for k in starts]
    for ci, h in enumerate(heads, 1):
        c = ws.cell(row=4, column=ci, value=h)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1A1A2E"), Alignment(horizontal="center", vertical="center", wrap_text=True)
    fills = {0: "F4E5A1", 1: "FAF7F2"}
    moves = {"Fast": "15803D", "New": "1565C0", "Slowing": "B45309", "Stopped": "B91C1C"}
    for ri, r in enumerate(rows, 5):
        vals = [r["level"], r["label"], r["pcs"], r["amount"], r["share_pct"], r["prior_avg_pcs"], r["recent_avg_pcs"], r["trend_pct"], r["movement"]] + r["monthly"]
        for ci, v in enumerate(vals, 1):
            c = ws.cell(row=ri, column=ci, value=v)
            if r["depth"] in fills:
                c.fill = PatternFill("solid", fgColor=fills[r["depth"]])
            if r["depth"] == 0:
                c.font = Font(bold=True)
        ws.cell(row=ri, column=2).alignment = Alignment(indent=r["depth"] * 2)
        if r["movement"] in moves:
            ws.cell(row=ri, column=9).font = Font(bold=True, color=moves[r["movement"]])
        ws.cell(row=ri, column=4).number_format = "#,##0.00"
        if r["depth"]:
            ws.row_dimensions[ri].outline_level = min(r["depth"], 7)
    for i, w in enumerate([12, 46, 9, 14, 10, 11, 11, 9, 10] + [9] * len(starts), 1):
        ws.column_dimensions[ws.cell(row=4, column=i).column_letter].width = w
    ws.freeze_panes = "C5"
    ws.sheet_properties.outlinePr.summaryBelow = False
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


PDF_CAP = 4000


def _pdf(rows: list, title: str, sub: str) -> bytes:
    from reportlab.lib import colors as _c
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=20, rightMargin=20, topMargin=22, bottomMargin=22, title=title)
    story = [Paragraph(title, ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=_c.HexColor("#7E1B27"))),
             Paragraph(sub, ParagraphStyle("s", fontName="Helvetica", fontSize=8.5, leading=11, textColor=_c.HexColor("#6B7280"))), Spacer(1, 6)]
    data = [["Level", "Supplier / item", "Pieces", "Amount (AED)", "Share", "Prior /mo", "Recent /mo", "Trend", "Movement"]]
    st = [("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")), ("TEXTCOLOR", (0, 0), (-1, 0), _c.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
          ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("GRID", (0, 0), (-1, -1), 0.3, _c.HexColor("#E5E7EB")),
          ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]
    moves = {"Fast": "#15803D", "New": "#1565C0", "Slowing": "#B45309", "Stopped": "#B91C1C"}
    for i, r in enumerate(rows[:PDF_CAP], 1):
        data.append([r["level"], r["label"][:70], f"{r['pcs']:,}", f"{r['amount']:,.2f}", f"{r['share_pct']:.1f}%", f"{r['prior_avg_pcs']:.1f}",
                     f"{r['recent_avg_pcs']:.1f}", _trend_txt(r), r["movement"]])
        st.append(("LEFTPADDING", (1, i), (1, i), 3 + r["depth"] * 9))
        if r["depth"] == 0:
            st += [("BACKGROUND", (0, i), (-1, i), _c.HexColor("#F4E5A1")), ("FONTNAME", (0, i), (-1, i), "Helvetica-Bold")]
        elif r["depth"] == 1:
            st.append(("BACKGROUND", (0, i), (-1, i), _c.HexColor("#FAF7F2")))
        if r["movement"] in moves:
            st.append(("TEXTCOLOR", (7, i), (8, i), _c.HexColor(moves[r["movement"]])))
    t = Table(data, colWidths=[62, 330, 50, 80, 45, 50, 52, 45, 55], repeatRows=1)
    t.setStyle(TableStyle(st))
    story.append(t)
    if len(rows) > PDF_CAP:
        story += [Spacer(1, 6), Paragraph(f"<i>First {PDF_CAP:,} of {len(rows):,} rows — download Excel for the full tree.</i>", ParagraphStyle("n", fontSize=8))]
    doc.build(story)
    return buf.getvalue()


@router.get("/v2/stock-velocity-radar/tree-export")
async def velocity_tree_export(
    employee_id: str = Query(...),
    format: str = Query("xlsx", description="xlsx | pdf"),
    sort: str = Query("pcs", description="pcs (units sold) | trend (fast to slow moving)"),
    supplier: Optional[str] = Query(None, description="One supplier only (download from the drill); omit = every supplier in scope"),
    months: int = Query(6, ge=3, le=12),
    article_type: Optional[str] = Query(None),
    purities: Optional[str] = Query(None),
    branches: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
):
    from fastapi.responses import Response
    from helpers.date_format import fmt_date
    from helpers.permissions import verify_sales_export
    fmt, sort = (format or "").lower(), (sort or "pcs").lower()
    if fmt not in ("xlsx", "pdf") or sort not in SORTS:
        raise HTTPException(status_code=400, detail="format must be xlsx | pdf and sort must be pcs | trend")
    if not await verify_sales_export(employee_id):
        raise HTTPException(status_code=403, detail="You don't have export permission for Sales Dashboard.")
    date_from, date_to, starts = month_window(months, from_date, to_date)
    match = await scope_match(employee_id, article_type, purities, branches, date_from, date_to)
    if supplier:
        match["supplier_name"] = supplier
    rows = await build_tree(match, starts, sort)
    half = max(1, len(starts) // 2)
    scope = " · ".join(x for x in [supplier or "All suppliers", (branches or "").replace(",", ", "), (article_type or "").replace(",", ", "), (purities or "").replace(",", ", ")] if x)
    title = "Nishka Jewellery — Stock Velocity Radar · Supplier › Product › Category › Sub-category › Collection › Make"
    sub = (f"{scope} · {fmt_date(date_from)} → {fmt_date(date_to)} · trend = recent {len(starts) - half} months vs prior {half} months (pieces per month) · "
           f"sorted by {SORTS[sort].lower()} · {sum(1 for r in rows if r['depth'] == 0)} suppliers, {len(rows):,} rows")
    name = "velocity_tree_" + re.sub(r"[^A-Za-z0-9]+", "_", supplier or "all_suppliers").strip("_")[:40] + f"_{sort}"
    if fmt == "pdf":
        return Response(content=_pdf(rows, title, sub), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(content=_xlsx(rows, starts, title, sub), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
