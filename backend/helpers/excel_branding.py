"""
Excel branding helpers for Nishka One.

Every Excel workbook downloaded from the system should carry the Nishka emblem
and a consistent title/subtitle band. This module exposes a single helper
`brand_workbook()` that inserts the logo and a title row into the first sheet
of any openpyxl Workbook.

Usage:
    from helpers.excel_branding import brand_workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Report"
    brand_workbook(wb, title="Sales Report — April 2026", subtitle="Nishka Jewellery")
    # continue writing your data starting from row 6 (brand_workbook reserves rows 1-5)
    ...
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

# Brand colors (aligned with /app/frontend/constants/Colors.ts)
BRAND_DEEP_PLUM = "36121B"      # Text primary
BRAND_ROYAL_HEATH = "C04365"    # Primary
BRAND_CLASSIC_ROSE = "F3C3D0"   # Accent

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "nishka_emblem.png"

# We reserve the first 5 rows for the branding band.
BRAND_HEADER_ROWS = 5


def _insert_logo(ws: Worksheet, anchor: str = "B2", height_px: int = 64) -> None:
    """Inserts the Nishka emblem at the given cell anchor.

    The emblem is scaled proportionally to the requested height (default 64px).
    """
    if not LOGO_PATH.exists():
        return
    try:
        img = XLImage(str(LOGO_PATH))
        # preserve aspect ratio
        if img.height and img.width:
            ratio = img.width / img.height
            img.height = height_px
            img.width = int(height_px * ratio)
        img.anchor = anchor
        ws.add_image(img)
    except Exception:
        # never let branding failure break the download
        pass


def brand_workbook(
    wb: Workbook,
    *,
    title: str,
    subtitle: Optional[str] = None,
    tagline: str = "Simply Seamless",
    sheet_name: Optional[str] = None,
    span_cols: int = 10,
) -> Worksheet:
    """Insert the Nishka branding band on the active (or named) sheet.

    If the sheet already has content in row 1, we insert BRAND_HEADER_ROWS
    blank rows at the top so the existing data is preserved and simply pushed
    down. If the sheet is empty, the band becomes the first 5 rows.

    Returns the branded worksheet. If you're building a fresh sheet, you can
    start writing data from `BRAND_HEADER_ROWS + 1` onwards.
    """
    ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active

    # Idempotent — don't double-brand
    if ws.cell(1, 1).value == "__NISHKA_BRAND__":
        return ws

    has_existing_content = any(
        ws.cell(1, c).value is not None for c in range(1, min(ws.max_column + 1, 30))
    )
    if has_existing_content:
        ws.insert_rows(1, amount=BRAND_HEADER_ROWS)

    # Marker so we don't double-brand (hidden in tiny white font)
    ws.cell(1, 1).value = "__NISHKA_BRAND__"
    ws.cell(1, 1).font = Font(color="FFFFFF", size=1)

    # Logo column widths — don't shrink if caller has set custom widths
    try:
        if not ws.column_dimensions["A"].width or ws.column_dimensions["A"].width < 2:
            ws.column_dimensions["A"].width = 2
        if not ws.column_dimensions["B"].width or ws.column_dimensions["B"].width < 14:
            ws.column_dimensions["B"].width = 14
    except Exception:
        pass

    # Row heights for header band
    ws.row_dimensions[2].height = 28
    ws.row_dimensions[3].height = 22
    ws.row_dimensions[4].height = 16

    _insert_logo(ws, anchor="B2", height_px=68)

    # Title band: merge C2 → end col
    end_col = max(3, span_cols)

    # Title row (row 2)
    try:
        ws.merge_cells(start_row=2, start_column=3, end_row=2, end_column=end_col)
    except Exception:
        pass
    c = ws.cell(2, 3)
    c.value = title
    c.font = Font(name="Calibri", size=16, bold=True, color=BRAND_DEEP_PLUM)
    c.alignment = Alignment(horizontal="left", vertical="center")

    # Subtitle row (row 3)
    try:
        ws.merge_cells(start_row=3, start_column=3, end_row=3, end_column=end_col)
    except Exception:
        pass
    s = ws.cell(3, 3)
    s.value = subtitle or "Nishka Jewellery · UAE"
    s.font = Font(name="Calibri", size=10, italic=True, color=BRAND_ROYAL_HEATH)
    s.alignment = Alignment(horizontal="left", vertical="center")

    # Tagline (row 4)
    try:
        ws.merge_cells(start_row=4, start_column=3, end_row=4, end_column=end_col)
    except Exception:
        pass
    t = ws.cell(4, 3)
    t.value = tagline
    t.font = Font(name="Calibri", size=9, color="967E84")
    t.alignment = Alignment(horizontal="left", vertical="center")

    # Divider band (row 5)
    try:
        ws.merge_cells(start_row=5, start_column=2, end_row=5, end_column=end_col)
    except Exception:
        pass
    d = ws.cell(5, 2)
    d.fill = PatternFill("solid", fgColor=BRAND_CLASSIC_ROSE)
    d.value = " "
    ws.row_dimensions[5].height = 4

    # Freeze header band
    ws.freeze_panes = f"A{BRAND_HEADER_ROWS + 1}"

    return ws


def brand_all_sheets(
    wb: Workbook,
    *,
    title: str,
    subtitle: Optional[str] = None,
    span_cols: int = 10,
) -> None:
    """Apply Nishka branding to every sheet in the workbook."""
    for name in wb.sheetnames:
        brand_workbook(wb, title=title, subtitle=subtitle, sheet_name=name, span_cols=span_cols)
