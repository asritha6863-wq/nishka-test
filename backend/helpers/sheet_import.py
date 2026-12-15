"""Read an uploaded Excel (.xlsx) or CSV file into rows of text cells, and write simple Excel files.
Used by the Internal Control imports (budget, chart of accounts, ledger entries). Nothing here touches the database."""
import base64
import binascii
import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 50_000


class SheetError(ValueError):
    pass


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        d = Decimal(repr(v))
        return format(d.normalize(), "f") if d == d.to_integral() else format(d, "f")
    return str(v).strip()


def read_rows(filename: str, content_base64: Optional[str] = None, text: Optional[str] = None) -> List[List[str]]:
    """Rows of the first sheet (Excel) or of the CSV, every cell as trimmed text. Empty trailing rows are dropped."""
    if text is not None:
        if len(text) > MAX_BYTES:
            raise SheetError("The file is too large (8 MB at most).")
        return _clean(list(csv.reader(io.StringIO(text.lstrip("\ufeff")))))
    try:
        raw = base64.b64decode(content_base64 or "", validate=False)
    except (binascii.Error, ValueError):
        raise SheetError("The file could not be read.")
    if not raw:
        raise SheetError("The file is empty.")
    if len(raw) > MAX_BYTES:
        raise SheetError("The file is too large (8 MB at most).")
    name = (filename or "").lower()
    if raw[:2] == b"PK" or name.endswith((".xlsx", ".xlsm")):
        if raw[:2] != b"PK":
            raise SheetError("This is not a real Excel (.xlsx) file.")
        import openpyxl
        try:
            wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except Exception:
            raise SheetError("The Excel file could not be opened. Save it again as .xlsx and retry.")
        ws = wb.worksheets[0]
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append([_cell(v) for v in r])
            if len(rows) > MAX_ROWS + 1:
                raise SheetError(f"The file has more than {MAX_ROWS} rows. Split it and import the parts.")
        wb.close()
        return _clean(rows)
    if name.endswith(".xls"):
        raise SheetError("Old Excel files (.xls) are not supported. Save it as .xlsx or CSV.")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return _clean(list(csv.reader(io.StringIO(raw.decode(enc)))))
        except UnicodeDecodeError:
            continue
    raise SheetError("The file could not be read as CSV.")


def _clean(rows: List[List[str]]) -> List[List[str]]:
    rows = [[(c or "").strip() for c in r] for r in rows]
    while rows and not any(rows[-1]):
        rows.pop()
    if len(rows) > MAX_ROWS + 1:
        raise SheetError(f"The file has more than {MAX_ROWS} rows. Split it and import the parts.")
    return rows


def xlsx_base64(sheets: List[dict]) -> str:
    """sheets: [{"title", "headers", "rows", "widths"?}] -> base64 of an .xlsx with bold headers and frozen header row."""
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sh in sheets:
        ws = wb.create_sheet(str(sh["title"])[:31])
        if sh.get("note"):
            ws.append([sh["note"]])
            ws.append([])
        ws.append(list(sh["headers"]))
        hdr = ws.max_row
        for c in ws[hdr]:
            c.font = Font(bold=True)
        ws.freeze_panes = f"A{hdr + 1}"   # a coordinate, not ws.cell(): that would create an empty row before the data
        for r in sh["rows"]:
            ws.append(list(r))
        for i, w in enumerate(sh.get("widths") or [], start=1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue()).decode()
