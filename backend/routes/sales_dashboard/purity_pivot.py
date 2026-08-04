# ruff: noqa: F403, F405
"""Purity / pivot / stock-detail endpoints — extracted verbatim from the former
routes/sales_dashboard.py (package split, v213.117). Logic unchanged;
shared names (router, constants, helpers, imports) come from `.core`."""
from .core import *  # noqa: F401,F403


async def _scoped_branch_filter(employee_id: str, branch):
    """Resolve the branch clause for a drill-down, honouring the caller's
    role-based branch scope (director/manager → only their branches) and any
    explicit `branch` query param on top.

    Returns a Mongo `{"$in": [...variants...]}` clause, or None when the caller
    is management with no explicit branch (i.e. all branches). Raises 403 if the
    requested branch falls outside the caller's allowed scope. This mirrors the
    privacy logic already used by /v2/stock-detail so drill-downs can never leak
    another branch's data (bug 04/08/2026: a HAMDAN director's 24K product drill
    was returning every store's totals)."""
    from helpers.branch_scope import get_user_allowed_branches
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_upper = {(b or "").strip().upper() for b in (allowed or [])}
    requested_upper = None
    if branch:
        requested_upper = {b.strip().upper() for b in branch.split(",") if b.strip()}
        if allowed_upper and not requested_upper.issubset(allowed_upper):
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Requested branches outside your scope.")
    final_branches = (requested_upper or allowed_upper)
    if not final_branches:
        return None
    expanded = set()
    for cn in final_branches:
        expanded.update(get_all_variants(cn))
    return {"$in": list(expanded)} if expanded else None


@router.get("/v2/studded-purity")
async def get_studded_purity(
    employee_id: str = Query(...),
    article_type: str = Query(..., description="DJW, PRJW, UDJW, or PTJW"),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """Return purity breakdown for a specific studded article type (drill-down level 1)."""
    import calendar

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    at = article_type.strip().upper()
    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": at,
    }
    _scoped_bf = await _scoped_branch_filter(employee_id, branch)
    if _scoped_bf is not None:
        match_filter["branch"] = _scoped_bf

    _home = await home_branch_stages_from_match(db, match_filter)
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": "$purity",
            "net_amount": {"$sum": "$net_amount"},
            "gross_wt": {"$sum": "$gross_wt"},
            "profit": {"$sum": "$profit"},
            "count": {"$sum": 1},
            "invoices": {"$addToSet": "$invoice_no"},
        }},
        {"$sort": {"net_amount": -1}},
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    purities = []
    for r in rows:
        purity_label = r["_id"] or "OTHER"
        purities.append({
            "purity": purity_label,
            "net_amount": round(r["net_amount"], 2),
            "gross_wt": round(r["gross_wt"], 3),
            "profit": round(r["profit"], 2),
            "count": r["count"],
            "bills": len(r.get("invoices", [])),
        })

    return {
        "article_type": at,
        "label": ARTICLE_LABELS.get(at, at),
        "purities": purities,
    }


def _metal_color_group_expr(field: str = "$metal_color"):
    """Bucket empty / purely-numeric metal_color values into 'UNKNOWN'.

    A bad product-catalog upload mapped a numeric column onto `metal_color`
    for ~5k rows (values like '1504.64', '-1117.13'). Those pollute the
    'By Metal Color' pivot and, being numeric, sort to the top of the list.
    Collapse them into a single UNKNOWN bucket so the real colours show."""
    return {
        "$let": {
            "vars": {"mc": {"$trim": {"input": {"$ifNull": [field, ""]}}}},
            "in": {"$cond": [
                {"$or": [
                    {"$eq": ["$$mc", ""]},
                    {"$regexMatch": {"input": "$$mc", "regex": r"^-?[0-9]+(\.[0-9]+)?$"}},
                ]},
                "UNKNOWN",
                "$$mc",
            ]},
        }
    }



@router.get("/v2/purity-products")
async def get_purity_products(
    employee_id: str = Query(...),
    purity: str = Query(..., description="e.g. 22K, 24K, 18K"),
    article_type: Optional[str] = Query(None, description="Specific article type e.g. DJW, GJW. Defaults to gold types."),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    # v213.15 (19/05/2026): same group_by toolkit as the leaf-level
    # `/v2/stock-detail` endpoint. Lets the user pivot the "22K Products"
    # screen by Supplier / Sub-Brand / Collection / Gender / Category /
    # Sub-Category / Metal Color, instead of being locked to product name.
    group_by: Optional[str] = Query(
        None,
        description="One of: product (default) | supplier_name | sub_brand | collection | gender | category | sub_category | metal_color. When set to anything other than 'product', the rows are aggregated by that field instead.",
    ),
):
    """Return product-level breakdown for a given purity (drill-down level 2).

    v213.15: When `group_by` is supplied (and not 'product'), the same
    aggregation is pivoted onto that field instead — so the "22K Products"
    screen can show Supplier-rollups, Collection-rollups, etc. without
    leaving the modal.
    """
    import calendar

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Determine which article types to filter
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES)

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "purity": purity.upper(),
    }
    _scoped_bf = await _scoped_branch_filter(employee_id, branch)
    if _scoped_bf is not None:
        match_filter["branch"] = _scoped_bf

    # v213.15: resolve the group key. Whitelist for safety.
    GROUP_FIELDS = {
        "product": "$product",
        "supplier_name": "$supplier_name",
        "sub_brand": "$sub_brand",
        "collection": "$collection",
        "gender": "$gender",
        "category": "$category",
        "sub_category": "$sub_category",
        "metal_color": "$metal_color",
    }
    gb_key = (group_by or "product").strip().lower()
    if gb_key not in GROUP_FIELDS:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"group_by must be one of {sorted(GROUP_FIELDS)}")
    group_field = GROUP_FIELDS[gb_key]
    if gb_key == "metal_color":
        group_field = _metal_color_group_expr()

    _home = await home_branch_stages_from_match(db, match_filter)
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": group_field,
            "gross_wt": {"$sum": "$gross_wt"},
            "net_amount": {"$sum": "$net_amount"},
            "diamond_carat": {"$sum": {"$ifNull": ["$diamond_carat", 0]}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"net_amount": -1}},
        {"$limit": 100 if gb_key != "product" else 50},
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    products = []
    for r in rows:
        name = r["_id"] or "UNKNOWN"
        products.append({
            "product": name,  # client always reads `product` — even when grouped by something else, the label sits here.
            "gross_wt": round(r["gross_wt"], 3),
            "net_amount": round(r["net_amount"], 2),
            "diamond_carat": round(r.get("diamond_carat", 0), 3),
            "count": r["count"],
        })

    return {"purity": purity.upper(), "group_by": gb_key, "products": products}

@router.get("/v2/dashboard-pivot")
async def dashboard_pivot(
    employee_id: str = Query(...),
    dimension: str = Query("supplier_name", description="Field to group by: product | supplier_name | sub_brand | collection | gender | category | sub_category | metal_color | purity | branch | article_type | employee"),
    article_type: Optional[str] = Query(None, description="Optional pre-filter — same multi-select as the dashboard"),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """v213.17 (19/05/2026): Dashboard-level Pivot View — collapses ALL
    sales matching the dashboard filters down to one table grouped by ANY
    dimension. Lets directors answer 'which supplier is killing this
    month?' / 'which collection drove April growth?' / 'which gender
    skew is dominant for 22K?' without drilling into individual products.
    """
    import calendar
    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    match_filter: dict = {"date": {"$gte": date_from, "$lte": date_to}}
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
        if at_list:
            match_filter["article_type"] = {"$in": at_list}
    _scoped_bf = await _scoped_branch_filter(employee_id, branch)
    if _scoped_bf is not None:
        match_filter["branch"] = _scoped_bf

    DIM_FIELDS = {
        "product":       "$product",
        "supplier_name": "$supplier_name",
        "sub_brand":     "$sub_brand",
        "collection":    "$collection",
        "gender":        "$gender",
        "category":      "$category",
        "sub_category":  "$sub_category",
        "metal_color":   "$metal_color",
        "purity":        "$purity",
        "branch":        "$branch",
        "article_type":  "$article_type",
        "employee":      "$employee_name",
    }
    key = (dimension or "supplier_name").strip().lower()
    if key not in DIM_FIELDS:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"dimension must be one of {sorted(DIM_FIELDS)}")
    group_field = DIM_FIELDS[key]
    if key == "metal_color":
        group_field = _metal_color_group_expr()

    _home = await home_branch_stages_from_match(db, match_filter)
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": group_field,
            "items":      {"$sum": 1},
            "pcs":        {"$sum": {"$ifNull": ["$pcs", 1]}},
            "gross_wt":   {"$sum": {"$ifNull": ["$gross_wt", 0]}},
            "net_amount": {"$sum": {"$ifNull": ["$net_amount", 0]}},
        }},
        {"$sort": {"net_amount": -1}},
        {"$limit": 200},
    ]
    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)

    total_amt = sum(r["net_amount"] for r in rows) or 0
    total_wt  = sum(r["gross_wt"]   for r in rows) or 0
    total_items = sum(r["items"]    for r in rows) or 0

    out = []
    for r in rows:
        amt = r["net_amount"] or 0
        out.append({
            "key":         r["_id"] or "UNKNOWN",
            "items":       int(r["items"] or 0),
            "pcs":         int(r["pcs"] or 0),
            "gross_wt":    round(r["gross_wt"] or 0, 3),
            "net_amount":  round(amt, 2),
            "share_pct":   round((amt / total_amt * 100) if total_amt else 0, 2),
        })

    return {
        "dimension": key,
        "totals": {
            "items":      total_items,
            "gross_wt":   round(total_wt, 3),
            "net_amount": round(total_amt, 2),
            "rows":       len(out),
        },
        "rows": out,
    }


@router.get("/v2/dashboard-pivot-export")
async def export_dashboard_pivot(
    employee_id: str = Query(...),
    dimension: str = Query("supplier_name"),
    article_type: Optional[str] = Query(None),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    sort: str = Query("amount", description="amount | weight | items | name"),
    sort_dir: str = Query("desc"),
    search: Optional[str] = Query(None),
):
    """v213.17 — Export of the dashboard pivot view as XLSX or PDF."""
    from fastapi import HTTPException
    if format.lower() not in ("xlsx", "pdf"):
        raise HTTPException(status_code=400, detail="format must be 'xlsx' or 'pdf'")
    # RBAC: downloads must respect the Permission Center 'export' toggle.
    from helpers.permissions import verify_permission
    if not await verify_permission(employee_id, "sales_dashboard", "export"):
        raise HTTPException(status_code=403, detail="You don't have export permission for Sales Dashboard.")

    data = await dashboard_pivot(
        employee_id=employee_id, dimension=dimension, article_type=article_type,
        period=period, year=year, month=month, from_date=from_date,
        to_date=to_date, branch=branch,
    )
    rows = list(data.get("rows") or [])

    if search and search.strip():
        q = search.strip().upper()
        rows = [r for r in rows if q in str(r.get("key", "")).upper()]
    sort_map = {
        "amount": lambda r: r.get("net_amount", 0),
        "weight": lambda r: r.get("gross_wt", 0),
        "items":  lambda r: r.get("items", 0),
        "name":   lambda r: str(r.get("key", "")).upper(),
    }
    rows.sort(key=sort_map.get(sort.lower(), sort_map["amount"]), reverse=(sort_dir.lower() != "asc"))

    total_amt   = sum(r.get("net_amount", 0) for r in rows)
    total_wt    = sum(r.get("gross_wt",   0) for r in rows)
    total_items = sum(r.get("items",      0) for r in rows)

    from helpers.date_format import fmt_range, fmt_month
    if period == "custom" and from_date and to_date:
        period_label = fmt_range(from_date, to_date)
    elif month and year:
        period_label = fmt_month(year, month)
    else:
        period_label = str(year)
    dim_label = {
        "product": "Product", "supplier_name": "Supplier", "sub_brand": "Sub-Brand",
        "collection": "Collection", "gender": "Gender", "category": "Category",
        "sub_category": "Sub-Category", "metal_color": "Metal Color",
        "purity": "Purity", "branch": "Branch", "article_type": "Article Type",
        "employee": "Employee",
    }.get(dimension, dimension)

    import re as _re
    safe_dim = _re.sub(r"[^A-Za-z0-9]+", "", dim_label)
    base_fname = f"Pivot_by_{safe_dim}_{period_label.replace('/', '-').replace(' → ', '_').replace(' ', '_')}"

    _dubai_label = (datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')

    if format.lower() == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        import io as _io

        wb = Workbook()
        ws = wb.active
        ws.title = f"By {dim_label}"[:31]
        ws['A1'] = f"Nishka Jewellery — Pivot by {dim_label}"
        ws['A1'].font = Font(size=14, bold=True, color='1A1A2E')
        ws.merge_cells('A1:F1')
        ws['A2'] = f"Period: {period_label}"
        ws['A2'].font = Font(size=10, color='6B7280', italic=True)
        ws.merge_cells('A2:F2')

        ws['A4'] = "TOTAL ITEMS";   ws['A4'].font = Font(size=9, bold=True, color='2E7D32')
        ws['B4'] = int(total_items)
        ws['C4'] = "TOTAL WEIGHT";  ws['C4'].font = Font(size=9, bold=True, color='D4A017')
        ws['D4'] = f"{total_wt:.3f} g"
        ws['E4'] = "TOTAL AMOUNT";  ws['E4'].font = Font(size=9, bold=True, color='1565C0')
        ws['F4'] = f"AED {total_amt:,.2f}"

        headers = ["#", dim_label, "Items", "Weight (g)", "Amount (AED)", "% Amount"]
        for i, h in enumerate(headers, 1):
            c = ws.cell(row=6, column=i, value=h)
            c.font = Font(size=10, bold=True, color='FFFFFF')
            c.fill = PatternFill(start_color='1A1A2E', end_color='1A1A2E', fill_type='solid')
            c.alignment = Alignment(horizontal='center', vertical='center')

        thin = Side(border_style="thin", color="E5E7EB")
        for i, r in enumerate(rows, 1):
            rownum = 6 + i
            pct = (r.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
            ws.cell(row=rownum, column=1, value=i)
            ws.cell(row=rownum, column=2, value=str(r.get("key", "UNKNOWN")))
            ws.cell(row=rownum, column=3, value=int(r.get("items", 0)))
            ws.cell(row=rownum, column=4, value=round(r.get("gross_wt", 0), 3))
            ws.cell(row=rownum, column=5, value=round(r.get("net_amount", 0), 2))
            ws.cell(row=rownum, column=6, value=f"{pct:.1f}%")
            for col in range(1, 7):
                ws.cell(row=rownum, column=col).border = Border(top=thin, bottom=thin, left=thin, right=thin)

        for i, w in enumerate([5, 38, 10, 14, 18, 12], 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        ws.cell(row=6 + len(rows) + 2, column=1,
                value=f"Generated on {_dubai_label} | Nishka One · sort={sort}/{sort_dir}" + (f" · search='{search}'" if search else "")).font = Font(size=8, color='94A3B8')

        out = _io.BytesIO()
        wb.save(out)
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{base_fname}.xlsx"'},
        )

    # PDF
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors as _c
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    import io as _io

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Title"], fontSize=15, alignment=0)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, textColor=_c.HexColor("#6B7280"), spaceAfter=10)
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=9, leading=11)
    cell_r = ParagraphStyle("CellR", parent=styles["Normal"], fontSize=9, leading=11, alignment=2)

    buf = _io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28,
                            topMargin=28, bottomMargin=28, title=f"Pivot by {dim_label}")
    story: list = []
    story.append(Paragraph(f"Nishka Jewellery — Pivot by {dim_label}", title_style))
    sub_bits = [f"Period: {period_label}"]
    if branch: sub_bits.append(f"Branch: {branch}")
    if search: sub_bits.append(f"Search: '{search}'")
    sub_bits.append(f"Sort: {sort} / {sort_dir}")
    story.append(Paragraph(" &nbsp; · &nbsp; ".join(sub_bits), sub_style))

    totals_data = [[
        Paragraph(f"<b>Rows</b><br/><font color='#2E7D32' size='12'>{len(rows)}</font>", cell),
        Paragraph(f"<b>Items</b><br/><font color='#2E7D32' size='12'>{int(total_items):,}</font>", cell),
        Paragraph(f"<b>Weight</b><br/><font color='#D4A017' size='12'>{total_wt:,.3f} g</font>", cell),
        Paragraph(f"<b>Amount</b><br/><font color='#1565C0' size='12'>AED {total_amt:,.2f}</font>", cell),
    ]]
    t_totals = Table(totals_data, colWidths=[100, 130, 150, 170])
    t_totals.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _c.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, _c.HexColor("#E5E7EB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, _c.HexColor("#E5E7EB")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(t_totals)
    story.append(Spacer(1, 10))

    head = [Paragraph("<b>#</b>", cell), Paragraph(f"<b>{dim_label}</b>", cell),
            Paragraph("<b>Items</b>", cell_r), Paragraph("<b>Weight (g)</b>", cell_r),
            Paragraph("<b>Amount (AED)</b>", cell_r), Paragraph("<b>% Amt</b>", cell_r)]
    rows_data = [head]
    for i, r in enumerate(rows, 1):
        pct = (r.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
        rows_data.append([
            Paragraph(str(i), cell),
            Paragraph(str(r.get("key", "UNKNOWN"))[:48], cell),
            Paragraph(f"{int(r.get('items', 0)):,}", cell_r),
            Paragraph(f"{r.get('gross_wt', 0):.3f}", cell_r),
            Paragraph(f"{r.get('net_amount', 0):,.2f}", cell_r),
            Paragraph(f"{pct:.1f}%", cell_r),
        ])
    t = Table(rows_data, colWidths=[28, 220, 55, 75, 90, 55], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), _c.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, _c.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_c.white, _c.HexColor("#F8FAFC")]),
    ]))
    story.append(t)
    story.append(Spacer(1, 14))
    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=_c.HexColor("#94A3B8"))
    story.append(Paragraph(f"Generated on {_dubai_label} | Nishka One · {len(rows)} rows · sort={sort}/{sort_dir}", footer_style))

    doc.build(story)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{base_fname}.pdf"'},
    )



@router.get("/v2/purity-products-export")
async def export_purity_products(
    employee_id: str = Query(...),
    purity: str = Query(..., description="e.g. 22K, 24K, 18K"),
    article_type: Optional[str] = Query(None),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    format: str = Query("xlsx", description="xlsx | pdf"),
    sort: str = Query("amount", description="amount | weight | items"),
    sort_dir: str = Query("desc", description="asc | desc"),
    search: Optional[str] = Query(None, description="Substring filter on product name"),
    top_movers_only: bool = Query(False, description="If true, keep only the top 80% by amount (fast movers)"),
    # v213.15 (19/05/2026): forward `group_by` so the exported file matches
    # the on-screen pivot (Supplier / Sub-Brand / Collection / etc.).
    group_by: Optional[str] = Query("product", description="product (default) | supplier_name | sub_brand | collection | gender | category | sub_category | metal_color"),
):
    """v213.10 (19/05/2026): Excel/PDF export of the purity-products SUMMARY
    (e.g., the "22K Products" page in the mobile app). Aggregates by product
    name and returns one row per category (22 KARAT CHAIN / 22 KARAT NECKLACE
    / ...) with: items count, weight, amount, % shares.

    Honours the same Sort + Search + Fast-Movers filters the user selected
    on the mobile screen so the file matches what they see. Distinct from
    `/v2/stock-detail-export` which dumps individual line items (SKUs).
    """
    if format.lower() not in ("xlsx", "pdf"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="format must be 'xlsx' or 'pdf'")
    # RBAC: downloads must respect the Permission Center 'export' toggle.
    from helpers.permissions import verify_permission
    if not await verify_permission(employee_id, "sales_dashboard", "export"):
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="You don't have export permission for Sales Dashboard.")

    # Reuse the existing aggregation by calling get_purity_products directly.
    summary = await get_purity_products(
        employee_id=employee_id, purity=purity, article_type=article_type,
        period=period, year=year, month=month, from_date=from_date,
        to_date=to_date, branch=branch, group_by=group_by,
    )
    products = list(summary.get("products") or [])

    # Apply search filter (case-insensitive substring on product name).
    if search:
        q = search.strip().upper()
        products = [p for p in products if q in (p.get("product") or "").upper()]

    # Apply sort.
    sort_key_map = {
        "amount": lambda p: p.get("net_amount", 0) or 0,
        "weight": lambda p: p.get("gross_wt", 0) or 0,
        "items":  lambda p: p.get("count", 0) or 0,
        "name":   lambda p: (p.get("product") or "").upper(),
    }
    key_fn = sort_key_map.get(sort.lower(), sort_key_map["amount"])
    products.sort(key=key_fn, reverse=(sort_dir.lower() != "asc"))

    # Fast-movers: keep rows whose cumulative amount % stays under 80.
    if top_movers_only and products:
        total_amt = sum((p.get("net_amount", 0) or 0) for p in products)
        if total_amt > 0:
            cum = 0.0
            cut = []
            for p in products:
                cum += (p.get("net_amount", 0) or 0)
                cut.append(p)
                if (cum / total_amt) * 100 >= 80:
                    break
            products = cut

    total_wt = sum((p.get("gross_wt", 0) or 0) for p in products)
    total_amt = sum((p.get("net_amount", 0) or 0) for p in products)
    total_items = sum((p.get("count", 0) or 0) for p in products)

    # v213.16 (19/05/2026): Use shared `fmt_*` helpers for user-facing
    # dates — see /app/memory/DEV_CONVENTIONS.md rule #1. Internal ISO
    # representation stays untouched.
    from helpers.date_format import fmt_range, fmt_month
    if period == "custom" and from_date and to_date:
        period_label = fmt_range(from_date, to_date)        # "01/05/2026 → 17/05/2026"
    elif month and year:
        period_label = fmt_month(year, month)               # "May 2026"
    elif year:
        period_label = str(year)
    else:
        period_label = period

    # Pretty filename slug: "22K_Products_May_2026.xlsx".
    import calendar as _cal, re as _re
    _safe_purity = _re.sub(r'[^A-Za-z0-9]+', '', (purity or 'ALL').upper())
    if month and year:
        _label = f"{_cal.month_name[month][:3]}_{year}"
    elif year:
        _label = str(year)
    else:
        _label = "report"
    base_fname = f"{_safe_purity}_Products_{_label}"

    if format.lower() == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        import io as _io

        wb = Workbook()
        ws = wb.active
        ws.title = f"{purity.upper()} Products"

        # Header
        ws['A1'] = f"Nishka Jewellery — {purity.upper()} Products Summary"
        ws['A1'].font = Font(size=14, bold=True, color='1A1A2E')
        ws.merge_cells('A1:F1')
        ws['A2'] = f"Period: {period_label}"
        ws['A2'].font = Font(size=10, color='6B7280', italic=True)
        ws.merge_cells('A2:F2')

        # Totals strip
        ws['A4'] = "TOTAL ITEMS"
        ws['A4'].font = Font(size=9, bold=True, color='2E7D32')
        ws['B4'] = total_items
        ws['C4'] = "TOTAL WEIGHT"
        ws['C4'].font = Font(size=9, bold=True, color='D4A017')
        ws['D4'] = f"{total_wt:.3f} g"
        ws['E4'] = "TOTAL AMOUNT"
        ws['E4'].font = Font(size=9, bold=True, color='1565C0')
        ws['F4'] = f"AED {total_amt:,.2f}"

        # Column headers
        headers = ["#", "Product", "Items", "Weight (g)", "Amount (AED)", "% Amount"]
        for col_idx, h in enumerate(headers, 1):
            c = ws.cell(row=6, column=col_idx, value=h)
            c.font = Font(size=10, bold=True, color='FFFFFF')
            c.fill = PatternFill(start_color='1A1A2E', end_color='1A1A2E', fill_type='solid')
            c.alignment = Alignment(horizontal='center', vertical='center')

        thin = Side(border_style="thin", color="E5E7EB")
        for i, p in enumerate(products, 1):
            r = 6 + i
            pct = (p.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
            ws.cell(row=r, column=1, value=i)
            ws.cell(row=r, column=2, value=p.get("product") or "UNKNOWN")
            ws.cell(row=r, column=3, value=int(p.get("count") or 0))
            ws.cell(row=r, column=4, value=round(p.get("gross_wt") or 0, 3))
            ws.cell(row=r, column=5, value=round(p.get("net_amount") or 0, 2))
            ws.cell(row=r, column=6, value=f"{pct:.1f}%")
            for col in range(1, 7):
                cell = ws.cell(row=r, column=col)
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                cell.alignment = Alignment(horizontal='left' if col == 2 else 'right')

        # Column widths
        widths = [5, 38, 10, 14, 18, 12]
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

        # Footer — Asia/Dubai timestamp (see v213.8)
        _dubai_label = (datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')
        footer_r = 6 + len(products) + 2
        ws.cell(row=footer_r, column=1, value=f"Generated on {_dubai_label} | Nishka One · sort={sort}/{sort_dir}" + (f" · search='{search}'" if search else "") + (" · top-movers-only" if top_movers_only else "")).font = Font(size=8, color='94A3B8')

        out = _io.BytesIO()
        wb.save(out)
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{base_fname}.xlsx"'},
        )

    # PDF format
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors as _c
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    import io as _io

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Title"], fontSize=15, alignment=0)
    sub_style = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, textColor=_c.HexColor("#6B7280"), spaceAfter=10)
    cell = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=9, leading=11)
    cell_r = ParagraphStyle("CellR", parent=styles["Normal"], fontSize=9, leading=11, alignment=2)

    buf = _io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=28, rightMargin=28,
                            topMargin=28, bottomMargin=28, title=f"{purity.upper()} Products")
    story: list = []
    story.append(Paragraph(f"Nishka Jewellery — {purity.upper()} Products", title_style))
    sub_bits = [f"Period: {period_label}"]
    if branch: sub_bits.append(f"Branch: {branch}")
    if search: sub_bits.append(f"Search: '{search}'")
    if top_movers_only: sub_bits.append("Top movers (80%) only")
    sub_bits.append(f"Sort: {sort} / {sort_dir}")
    story.append(Paragraph(" &nbsp; · &nbsp; ".join(sub_bits), sub_style))

    # Totals strip
    totals_data = [[
        Paragraph(f"<b>Items</b><br/><font color='#2E7D32' size='12'>{total_items}</font>", cell),
        Paragraph(f"<b>Weight</b><br/><font color='#D4A017' size='12'>{total_wt:.3f} g</font>", cell),
        Paragraph(f"<b>Amount</b><br/><font color='#1565C0' size='12'>AED {total_amt:,.2f}</font>", cell),
    ]]
    t_totals = Table(totals_data, colWidths=[170, 170, 200])
    t_totals.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _c.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, _c.HexColor("#E5E7EB")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, _c.HexColor("#E5E7EB")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(t_totals)
    story.append(Spacer(1, 12))

    # Main table
    head = [Paragraph(f"<b>#</b>", cell),
            Paragraph(f"<b>Product</b>", cell),
            Paragraph(f"<b>Items</b>", cell_r),
            Paragraph(f"<b>Weight (g)</b>", cell_r),
            Paragraph(f"<b>Amount (AED)</b>", cell_r),
            Paragraph(f"<b>% Amt</b>", cell_r)]
    rows_data = [head]
    for i, p in enumerate(products, 1):
        pct = (p.get("net_amount", 0) / total_amt * 100) if total_amt > 0 else 0
        rows_data.append([
            Paragraph(str(i), cell),
            Paragraph((p.get("product") or "UNKNOWN")[:48], cell),
            Paragraph(f"{int(p.get('count') or 0):,}", cell_r),
            Paragraph(f"{(p.get('gross_wt') or 0):.3f}", cell_r),
            Paragraph(f"{(p.get('net_amount') or 0):,.2f}", cell_r),
            Paragraph(f"{pct:.1f}%", cell_r),
        ])
    t = Table(rows_data, colWidths=[28, 220, 55, 75, 90, 55], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), _c.HexColor("#1A1A2E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), _c.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, _c.HexColor("#E5E7EB")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_c.white, _c.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)

    # Footer
    _dubai_label = (datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')
    story.append(Spacer(1, 14))
    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=_c.HexColor("#94A3B8"))
    story.append(Paragraph(f"Generated on {_dubai_label} | Nishka One · {len(products)} rows · sort={sort}/{sort_dir}", footer_style))

    doc.build(story)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{base_fname}.pdf"'},
    )





@router.get("/v2/product-categories")
async def get_product_categories(
    employee_id: str = Query(...),
    product: str = Query(..., description="Product name e.g. '22 KARAT CHAIN'"),
    purity: str = Query(..., description="e.g. 22K, 18K"),
    article_type: Optional[str] = Query(None, description="Specific article type e.g. DJW, GJW."),
    period: str = Query("year"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
):
    """Return category breakdown for a given product+purity (drill-down level 3)."""
    import calendar

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES)

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "purity": purity.upper(),
        "product": product,
    }
    _scoped_bf = await _scoped_branch_filter(employee_id, branch)
    if _scoped_bf is not None:
        match_filter["branch"] = _scoped_bf

    # NOTE (v213.119): the drill-down "Category" level groups by the real
    # Excel sub-category (CASTING / MACHINE MADE / HAND MADE / HOLLOW / …).
    # The legacy `category` field only ever holds the article-type label
    # ("GOLD JEWELLERY" / "GOLD COINS & BARS") so grouping on it produced a
    # single useless row that auto-skipped. `sub_category` is the granular
    # field users think of as "Category". Empty values bucket as
    # "UNCATEGORIZED" (round-trips to the stock-detail filter).
    _home = await home_branch_stages_from_match(db, match_filter)
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": {"$ifNull": ["$sub_category", ""]},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_amount": {"$sum": "$net_amount"},
            "diamond_carat": {"$sum": {"$ifNull": ["$diamond_carat", 0]}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"net_amount": -1}},
    ]

    rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
    categories = []
    for r in rows:
        cat_name = (str(r["_id"]).strip() if r["_id"] else "") or "UNCATEGORIZED"
        categories.append({
            "category": cat_name,
            "gross_wt": round(r["gross_wt"], 3),
            "net_amount": round(r["net_amount"], 2),
            "diamond_carat": round(r.get("diamond_carat", 0), 3),
            "count": r["count"],
        })

    return {"product": product, "purity": purity.upper(), "categories": categories}


@router.get("/v2/stock-detail")
async def get_stock_detail(
    employee_id: str = Query(...),
    purity: str = Query(..., description="22K / 24K / 18K / 14K — required so the result set stays bounded"),
    product: Optional[str] = Query(None, description="Optional narrower filter, e.g. '22 KARAT CHAIN'"),
    sub_category: Optional[str] = Query(None, description="Optional Category (Excel sub-category) filter, e.g. 'CASTING' / 'MACHINE MADE'. 'UNCATEGORIZED' matches rows with no sub-category."),
    article_type: Optional[str] = Query(None, description="GJW / GCGB / DJW / PRJW / UDJW / PTJW. Defaults to gold types when omitted."),
    period: str = Query("month"),
    year: int = Query(None),
    month: Optional[int] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    branch: Optional[str] = Query(None),
    group_by: Optional[str] = Query(
        None,
        description="One of: supplier_name | sub_brand | collection | gender | category | sub_category | metal_color. "
                    "When set, returns grouped totals only (no individual line items)."
    ),
    metal_color: Optional[str] = Query(None, description="Filter to one metal-colour group (e.g. 'YELLOW'). 'UNKNOWN' matches blank/numeric metal_color."),
    category: Optional[str] = Query(None, description="Filter to one Category value (e.g. 'UAE'). 'UNKNOWN' matches blank."),
    supplier_name: Optional[str] = Query(None, description="Filter to one supplier."),
    sub_brand: Optional[str] = Query(None, description="Filter to one sub-brand."),
    collection: Optional[str] = Query(None, description="Filter to one collection."),
    gender: Optional[str] = Query(None, description="Filter to one gender."),
    limit: int = Query(500, le=2000, description="Max line items returned in flat mode (safety cap)."),
):
    """Level-4 stock-item drill-down for the Gold Weight Breakdown (and Studded
    when article_type is overridden). Returns per-item rows in flat mode, or
    aggregated buckets when `group_by` is set so the user can pivot on
    supplier / sub-brand / collection / gender / category / sub-category /
    metal-color with one tap.

    User-approved scope (18/05/2026 ask_human): "I want stock details — what is
    sold — category, supplier name, sub-brand, gender, sub-category, metal
    color, collection-wise". Honours the active period filter and the user's
    branch-scope privacy (only branches the user is allowed to see are
    aggregated; data leakage to unauthorised branches is impossible).
    """
    import calendar
    from helpers.branch_scope import get_user_allowed_branches

    now = datetime.now(timezone.utc)
    if not year:
        year = now.year

    if period == "custom" and from_date and to_date:
        date_from, date_to = from_date, to_date
    elif period == "month" and month:
        last_day = calendar.monthrange(year, month)[1]
        date_from = f"{year}-{month:02d}-01"
        date_to = f"{year}-{month:02d}-{last_day}"
    else:
        date_from = f"{year}-01-01"
        date_to = f"{year}-12-31"

    # Article-type scope. Default = gold (GJW + GCGB) so the Gold Weight
    # Breakdown drill-down doesn't accidentally include studded rows that
    # happen to share the same Excel sheet.
    if article_type:
        at_list = [t.strip().upper() for t in article_type.split(",") if t.strip()]
    else:
        at_list = list(GOLD_WEIGHT_TYPES)

    match_filter = {
        "date": {"$gte": date_from, "$lte": date_to},
        "article_type": {"$in": at_list},
        "purity": purity.upper(),
    }
    if product:
        match_filter["product"] = product
    # v213.119: optional Category (Excel sub-category) filter forwarded from
    # the drill-down "Category" level. "UNCATEGORIZED"/"—"/"" matches rows
    # with a missing/empty sub_category so the bucket round-trips correctly.
    if sub_category is not None:
        sc = str(sub_category).strip()
        if sc.upper() in ("UNCATEGORIZED", "—", ""):
            match_filter["$or"] = [
                {"sub_category": {"$in": [None, ""]}},
                {"sub_category": {"$exists": False}},
            ]
        else:
            match_filter["sub_category"] = sc

    # v213.x — optional single-value filters forwarded when the user taps a
    # ROW in a non-product grouping (By Metal Color / By Category / By
    # Supplier / …). Lets "tap YELLOW" drill into the YELLOW items. Each is
    # a trim+case-insensitive exact match; the "UNKNOWN" bucket round-trips
    # to blank (and, for metal_color, blank-or-numeric) so the drill matches
    # exactly what the grouped list showed.
    import re as _re

    def _dim_match(field: str, value: str):
        v = (value or "").strip()
        if v == "" or v.upper() == "UNKNOWN":
            conds = [{field: {"$in": [None, ""]}}, {field: {"$exists": False}}]
            if field == "metal_color":
                conds.append({field: {"$regex": r"^\s*-?[0-9]+(\.[0-9]+)?\s*$"}})
            return {"$or": conds}
        return {field: {"$regex": f"^\\s*{_re.escape(v)}\\s*$", "$options": "i"}}

    _extra_and = []
    for _field, _val in [
        ("metal_color", metal_color), ("category", category),
        ("supplier_name", supplier_name), ("sub_brand", sub_brand),
        ("collection", collection), ("gender", gender),
    ]:
        if _val is not None:
            _extra_and.append(_dim_match(_field, _val))
    if _extra_and:
        match_filter.setdefault("$and", []).extend(_extra_and)

    # v212.2: branch scope — apply user privacy FIRST, then the explicit
    # `branch` query filter on top. A user limited to HAMDAN cannot get
    # KARAMA data even if they spoof the URL.
    allowed = await get_user_allowed_branches(db, employee_id)
    allowed_upper = {(b or "").strip().upper() for b in (allowed or [])}
    requested_upper: set | None = None
    if branch:
        requested_upper = {b.strip().upper() for b in branch.split(",") if b.strip()}
        if allowed_upper and not requested_upper.issubset(allowed_upper):
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Requested branches outside your scope.")
    final_branches = (requested_upper or allowed_upper)
    if final_branches:
        expanded: set = set()
        for cn in final_branches:
            expanded.update(get_all_variants(cn))
        if expanded:
            match_filter["branch"] = {"$in": list(expanded)}

    # v213.168 — re-attribute each bill's branch to the salesperson's HOME
    # (Employee-Management) branch before any branch filter/group. Computed once
    # and spliced into every pipeline below (match_filter no longer holds branch).
    _home = await home_branch_stages_from_match(db, match_filter)

    # Grouped mode — one bucket per distinct value of the chosen attribute.
    GROUPABLE = {
        "supplier_name": "$supplier_name",
        "sub_brand": "$sub_brand",
        "collection": "$collection",
        "gender": "$gender",
        "category": "$category",
        "sub_category": "$sub_category",
        "metal_color": "$metal_color",
    }
    if group_by:
        if group_by not in GROUPABLE:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail=f"group_by must be one of {sorted(GROUPABLE)}")
        pipeline = [
            {"$match": match_filter},
            *_home,
            {"$group": {
                "_id": (_metal_color_group_expr() if group_by == "metal_color" else GROUPABLE[group_by]),
                "gross_wt": {"$sum": "$gross_wt"},
                "net_amount": {"$sum": "$net_amount"},
                "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
                "items": {"$sum": 1},
            }},
            {"$sort": {"net_amount": -1}},
        ]
        rows = await db[SALES_COL].aggregate(pipeline).to_list(None)
        groups = []
        for r in rows:
            key = r["_id"] or "—"
            groups.append({
                "key": str(key),
                "gross_wt": round(r.get("gross_wt", 0) or 0, 3),
                "net_amount": round(r.get("net_amount", 0) or 0, 2),
                "pcs": int(r.get("pcs", 0) or 0),
                "items": r.get("items", 0),
            })
        totals = {
            "items": sum(g["items"] for g in groups),
            "pcs": sum(g["pcs"] for g in groups),
            "gross_wt": round(sum(g["gross_wt"] for g in groups), 3),
            "net_amount": round(sum(g["net_amount"] for g in groups), 2),
        }
        return {
            "mode": "grouped", "group_by": group_by, "purity": purity.upper(),
            "product": product, "totals": totals, "groups": groups,
        }

    # Flat mode — return up to `limit` individual line items, sorted by amount desc.
    pipeline = [
        {"$match": match_filter},
        *_home,
        {"$sort": {"net_amount": -1}},
        {"$limit": limit},
        {"$project": {
            "_id": 0,
            "branch": 1,
            "date": 1,
            "invoice_no": 1,
            "article_code": "$article_code",   # may be missing → null
            "barcode": {"$ifNull": ["$barcode", ""]},
            "product": {"$ifNull": ["$product", ""]},
            # v212.2 (18/05/2026): use $ifNull on every stock attribute so
            # rows ingested before the v212.2 importer still produce a
            # consistent JSON shape (empty string instead of missing key).
            # Frontend treats "" as "no value" and hides the chip.
            "category": {"$ifNull": ["$category", ""]},
            "sub_category": {"$ifNull": ["$sub_category", ""]},
            "supplier_name": {"$ifNull": ["$supplier_name", ""]},
            "sub_brand": {"$ifNull": ["$sub_brand", ""]},
            "gender": {"$ifNull": ["$gender", ""]},
            "metal_color": {"$ifNull": ["$metal_color", ""]},
            "collection": {"$ifNull": ["$collection", ""]},
            "gross_wt": 1,
            "net_amount": 1,
            "pcs": {"$ifNull": ["$pcs", 1]},
        }},
    ]
    items = await db[SALES_COL].aggregate(pipeline).to_list(None)
    # Round numerics for display
    for it in items:
        it["gross_wt"] = round(it.get("gross_wt", 0) or 0, 3)
        it["net_amount"] = round(it.get("net_amount", 0) or 0, 2)
        it["pcs"] = int(it.get("pcs", 1) or 1)

    # Compute totals from the *filtered* match (not just the page) so the
    # summary doesn't lie when limit truncates.
    totals_agg = await db[SALES_COL].aggregate([
        {"$match": match_filter},
        *_home,
        {"$group": {
            "_id": None,
            "items": {"$sum": 1},
            "pcs": {"$sum": {"$ifNull": ["$pcs", 1]}},
            "gross_wt": {"$sum": "$gross_wt"},
            "net_amount": {"$sum": "$net_amount"},
        }},
    ]).to_list(1)
    totals = totals_agg[0] if totals_agg else {"items": 0, "pcs": 0, "gross_wt": 0, "net_amount": 0}
    totals.pop("_id", None)
    totals = {
        "items": int(totals.get("items", 0) or 0),
        "pcs": int(totals.get("pcs", 0) or 0),
        "gross_wt": round(totals.get("gross_wt", 0) or 0, 3),
        "net_amount": round(totals.get("net_amount", 0) or 0, 2),
    }
    return {
        "mode": "flat", "purity": purity.upper(), "product": product,
        "totals": totals,
        "returned": len(items),
        "truncated": len(items) >= limit and totals["items"] > len(items),
        "items": items,
    }



