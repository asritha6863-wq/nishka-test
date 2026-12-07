"""pt.617 — Download Log (admin portal): who downloaded which attendance file and when. Rows are written by helpers/download_log.py."""
import re
from datetime import datetime, timedelta, timezone

import io

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from database import db
from helpers.download_log import COL, KINDS, UAE
from helpers.session_auth import require_admin

router = APIRouter(prefix="/api/download-log", tags=["Download Log"])


@router.get("")
async def list_downloads(request: Request, days: int = Query(30, ge=1, le=365), q: str = "", kind: str = ""):
    actor = await require_admin(request, "download-log")
    me = await db.users.find_one({"employee_id": str(actor.get("employee_id"))}, {"_id": 0, "is_test_account": 1}) or {}
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    flt: dict = {"at": {"$gte": since}, "qa": True if me.get("is_test_account") else {"$ne": True}}
    if kind in KINDS:
        flt["kind"] = kind
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{"name": rx}, {"employee_id": rx}, {"what": rx}, {"viewed_as.name": rx}]
    rows = await db[COL].find(flt, {"_id": 0, "query": 0, "qa": 0}).sort("at", -1).limit(1000).to_list(1000)
    by_kind = {k: 0 for k in KINDS}
    people: dict = {}
    for r in rows:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
        p = people.setdefault(r["employee_id"], {"employee_id": r["employee_id"], "name": r["name"], "files": 0, "last": r["at"]})
        p["files"] += 1
    return {"rows": rows, "total": len(rows), "days": days, "kinds": KINDS, "by_kind": by_kind,
            "people": sorted(people.values(), key=lambda p: -p["files"])[:8]}


@router.get("/export.xlsx")
async def export_downloads(request: Request, start: str = Query(..., pattern=r"^\d{4}-\d{2}$"), end: str = Query(..., pattern=r"^\d{4}-\d{2}$")):
    """pt.619 — the Download Log of the chosen months (UAE time) as Excel: every file, then totals per person and per file."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    actor = await require_admin(request, "download-log")
    me = await db.users.find_one({"employee_id": str(actor.get("employee_id"))}, {"_id": 0, "is_test_account": 1}) or {}
    a, b = sorted([start, end])
    try:
        first = datetime(int(a[:4]), int(a[5:]), 1, tzinfo=timezone.utc)
        y, m = int(b[:4]), int(b[5:])
        last = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=timezone.utc) if 1 <= m <= 12 else None
    except ValueError:
        first = last = None
    if not first or not last:
        raise HTTPException(400, "Choose the months as YYYY-MM")
    months = (last.year - first.year) * 12 + last.month - first.month
    if months > 24:
        raise HTTPException(400, "Choose 24 months or fewer in one file")
    rows = await db[COL].find({"at": {"$gte": (first - UAE).isoformat(), "$lt": (last - UAE).isoformat()}, "qa": True if me.get("is_test_account") else {"$ne": True}},
                              {"_id": 0}).sort("at", 1).to_list(50000)
    label = lambda k: datetime(int(k[:4]), int(k[5:]), 1).strftime("%B %Y")  # noqa: E731
    period = label(a) if a == b else f"{label(a)} to {label(b)}"

    def uae(iso: str) -> str:
        try:
            return (datetime.fromisoformat(iso) + UAE).strftime("%d/%m/%Y %H:%M")
        except ValueError:
            return iso

    wb = Workbook()
    head, fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="C04365")

    def sheet(ws, title, cols, data):
        ws.title = title
        ws.append([f"Download Log — {period} (UAE time) · {len(rows)} file{'' if len(rows) == 1 else 's'}"])
        ws["A1"].font = Font(bold=True, size=13)
        ws.append([c for c, _ in cols])
        for i, (_, w) in enumerate(cols, 1):
            cell = ws.cell(row=2, column=i)
            cell.font, cell.fill, cell.alignment = head, fill, Alignment(vertical="center")
            ws.column_dimensions[cell.column_letter].width = w
        for line in data:
            ws.append(line)
        ws.freeze_panes = "A3"

    sheet(wb.active, "Downloads", [("When (UAE)", 18), ("Name", 30), ("Employee ID", 13), ("Role", 14), ("Designation", 28), ("Store", 16), ("File", 28), ("Which one", 36),
                                    ("File name", 36), ("Type", 8), ("While viewing as", 30), ("Device", 30), ("IP", 16)],
          [[uae(r.get("at") or ""), r.get("name"), r.get("employee_id"), str(r.get("role") or "").upper(), r.get("designation"), r.get("branch_id"), r.get("file"), r.get("what"),
            r.get("filename"), r.get("format"), f"{r['viewed_as'].get('name')} #{r['viewed_as'].get('employee_id')}" if r.get("viewed_as") else "", r.get("device_label"), r.get("ip")]
           for r in rows])
    people, files = {}, {}
    for r in rows:
        p = people.setdefault(r.get("employee_id"), [r.get("name"), r.get("employee_id"), r.get("branch_id"), 0, ""])
        p[3] += 1
        p[4] = uae(r.get("at") or "")
        files[r.get("file")] = files.get(r.get("file"), 0) + 1
    sheet(wb.create_sheet(), "By person", [("Name", 30), ("Employee ID", 13), ("Store", 16), ("Files", 9), ("Last download (UAE)", 20)], sorted(people.values(), key=lambda p: -p[3]))
    sheet(wb.create_sheet(), "By file", [("File", 32), ("Files", 9)], sorted(files.items(), key=lambda f: -f[1]))
    out = io.BytesIO()
    wb.save(out)
    name = f"Download_Log_{a}.xlsx" if a == b else f"Download_Log_{a}_to_{b}.xlsx"
    return Response(content=out.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
