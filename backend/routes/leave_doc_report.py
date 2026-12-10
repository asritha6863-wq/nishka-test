# ruff: noqa: E501
"""pt.635 — Leave Documents report (admin portal): every leave request with its documents — open or download each one, all the
documents of the list in one ZIP, the list itself as Excel. It opens for whoever holds 'Leave Documents Report' in the
Permission Center (HR by default; Super Admin / 007 always). QA test accounts only ever see QA leave requests, nobody else sees those."""
import io
import re
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from database import db
from helpers import object_storage
from helpers.date_fmt import fmt_ddmmyyyy
from helpers.permissions import verify_permission
from routes import leave_documents as LD

router = APIRouter(prefix="/api/leave/documents-report", tags=["leave-documents-report"])
MODULE = "leave_documents"
STATUSES = ("pending", "approved", "rejected", "cancelled")
DOCS = {
    "all": lambda r: True,
    "with": lambda r: bool(r["attachments"]),
    "none": lambda r: not r["attachments"],
    "missing": lambda r: r["status"] == "pending" and r["document"]["missing"],
    "return_ticket": lambda r: r["return_ticket"]["asked"],
}
MAX_ROWS, ZIP_MAX_FILES, ZIP_MAX_MB = 1000, 300, 200
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _who(request: Request, action: str = "view") -> dict:
    actor = LD._actor(request)
    if not await verify_permission(str(actor["employee_id"]), MODULE, action):
        raise HTTPException(status_code=403, detail="The Leave Documents report is for HR, Super Admin and the people ticked for it in the Permission Center" if action == "view"
                            else "Downloading from the Leave Documents report is not switched on for you")
    return actor


def _iso(v) -> str:
    return v.isoformat() if isinstance(v, datetime) else str(v or "")


def _row(lv: dict, fs: List[dict], need: Dict[str, str], names: Dict[str, str], hr: bool) -> dict:
    rem = lv.get("doc_reminder") or {}
    return {"leave_id": lv["leave_id"], "employee_id": str(lv.get("employee_id") or ""), "employee_name": lv.get("employee_name") or "", "branch": lv.get("branch_id") or "",
            "department": lv.get("department") or "", "leave_type": lv.get("leave_type"), "leave_name": LD.LEAVE_NAME.get(str(lv.get("leave_type")), "Leave"),
            "start_date": lv.get("start_date"), "end_date": lv.get("end_date"), "days_count": lv.get("days_count"), "status": lv.get("status"), "reason": lv.get("reason") or "",
            "approver_id": lv.get("approver_id"), "approver_name": names.get(str(lv.get("approver_id") or "")) or "", "decided_by_name": names.get(str(lv.get("approved_by") or "")) or "",
            "requested_at": _iso(lv.get("created_at")), "document": LD.state(lv.get("leave_type"), len(LD.doc_files(fs)), need), "attachments": [LD._public(f) for f in fs],
            "return_ticket": LD.return_ticket_state(lv, fs, hr), "reminders": {"count": int(rem.get("count") or 0), "last_day": rem.get("day")}}


async def _scope(actor: dict) -> dict:
    qa = await db.users.distinct("employee_id", {"is_test_account": True})
    return {"employee_id": {"$in" if str(actor["employee_id"]) in qa else "$nin": qa}}


async def _load(actor: dict, date_from: str, date_to: str, leave_type: str, status: str, branch: str, q: str, docs: str) -> Tuple[List[dict], Dict[str, List[dict]]]:
    """The filtered rows (newest leave first) and the stored files per leave."""
    if any(d and not _DAY.match(d) for d in (date_from, date_to)):
        raise HTTPException(status_code=400, detail="Dates must be YYYY-MM-DD")
    if docs not in DOCS or (leave_type and leave_type not in LD.TYPES) or (status and status not in STATUSES):
        raise HTTPException(status_code=400, detail="Unknown filter value")
    flt = await _scope(actor)
    if leave_type:
        flt["leave_type"] = leave_type
    if status:
        flt["status"] = status
    if date_from:
        flt["end_date"] = {"$gte": date_from}
    if date_to:
        flt["start_date"] = {"$lte": date_to}
    if branch:
        flt["branch_id"] = branch
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{"employee_name": rx}, {"employee_id": rx}, {"leave_id": rx}]
    leaves = await db.leave_requests.find(flt, {"_id": 0}).sort([("start_date", -1), ("created_at", -1)]).to_list(MAX_ROWS)
    by_leave = await LD.files_of([lv["leave_id"] for lv in leaves])
    need = await LD.rules()
    ids = sorted({str(lv[k]) for lv in leaves for k in ("approver_id", "approved_by") if lv.get(k)})
    names = {u["employee_id"]: u.get("name") or "" async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1})}
    hr = LD.is_hr(actor)
    rows = [_row(lv, by_leave.get(lv["leave_id"], []), need, names, hr) for lv in leaves]
    return [r for r in rows if DOCS[docs](r)], by_leave


def _summary(rows: List[dict]) -> dict:
    return {"leaves": len(rows), "with_documents": sum(1 for r in rows if r["attachments"]), "files": sum(len(r["attachments"]) for r in rows),
            "missing_pending": sum(1 for r in rows if DOCS["missing"](r)),
            "return_ticket_waiting": sum(1 for r in rows if r["return_ticket"]["asked"] and not r["return_ticket"]["uploaded"] and r["status"] == "pending")}


@router.get("")
async def report(request: Request, date_from: str = "", date_to: str = "", leave_type: str = "", status: str = "", branch: str = "", q: str = "", docs: str = "all", limit: int = 300):
    actor = await _who(request)
    rows, _ = await _load(actor, date_from, date_to, leave_type, status, branch, q, docs)
    branches = sorted(b for b in await db.leave_requests.distinct("branch_id", await _scope(actor)) if b)
    return {"rows": rows[:max(1, min(limit, MAX_ROWS))], "total": len(rows), "summary": _summary(rows), "branches": branches,
            "can_export": await verify_permission(str(actor["employee_id"]), MODULE, "export"), "can_ask": LD.is_hr(actor),
            "zip_max_files": ZIP_MAX_FILES, "zip_max_mb": ZIP_MAX_MB}


def _rt_text(rt: dict) -> str:
    if not rt["asked"]:
        return ""
    return f"Asked {fmt_ddmmyyyy(rt['asked_at'])} by {rt.get('asked_by_name') or 'HR'} — {'uploaded' if rt['uploaded'] else 'not uploaded'}"


def _workbook(rows: List[dict]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Leave documents"
    head = ["Leave ID", "Emp ID", "Name", "Store", "Department", "Leave type", "From", "To", "Days", "Status", "Approver", "Requested on", "Document needed",
            "Files", "File names", "Document missing", "Return ticket", "Reminders sent"]
    ws.append(head)
    for c in ws[1]:
        c.font, c.alignment, c.fill = Font(bold=True), Alignment(wrap_text=True, vertical="center"), PatternFill("solid", fgColor="F1F5F9")
    for r in rows:
        d = r["document"]
        ws.append([r["leave_id"], r["employee_id"], r["employee_name"], r["branch"], r["department"], r["leave_name"], fmt_ddmmyyyy(r["start_date"]), fmt_ddmmyyyy(r["end_date"]),
                   r["days_count"], str(r["status"] or "").title(), r["approver_name"], fmt_ddmmyyyy(r["requested_at"][:10]), d["label"] if d["need"] != "none" else "Not needed",
                   len(r["attachments"]), ", ".join(("Return ticket: " if f["kind"] == LD.RT else "") + f["name"] for f in r["attachments"]),
                   "Yes" if d["missing"] else "", _rt_text(r["return_ticket"]), r["reminders"]["count"] or ""])
        if d["missing"] and r["status"] == "pending":
            ws.cell(row=ws.max_row, column=16).font = Font(bold=True, color="B91C1C")
    ws.freeze_panes = "D2"
    for i, w in enumerate([22, 9, 28, 16, 18, 16, 12, 12, 6, 11, 24, 13, 26, 6, 46, 10, 44, 10], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _stamp() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%d")


@router.get("/export.xlsx")
async def export_xlsx(request: Request, date_from: str = "", date_to: str = "", leave_type: str = "", status: str = "", branch: str = "", q: str = "", docs: str = "all"):
    actor = await _who(request, "export")
    rows, _ = await _load(actor, date_from, date_to, leave_type, status, branch, q, docs)
    return StreamingResponse(io.BytesIO(_workbook(rows)), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="leave-documents-{_stamp()}.xlsx"'})


def _safe(s: str) -> str:
    return ("".join(c if c.isalnum() or c in "._- ()" else "_" for c in str(s or "")).strip() or "file")[:80]


@router.get("/export.zip")
async def export_zip(request: Request, date_from: str = "", date_to: str = "", leave_type: str = "", status: str = "", branch: str = "", q: str = "", docs: str = "all"):
    """Every document of the filtered list: one folder per person, one per leave request, plus the list itself as Excel."""
    actor = await _who(request, "export")
    rows, by_leave = await _load(actor, date_from, date_to, leave_type, status, branch, q, docs)
    files = [(r, f) for r in rows for f in by_leave.get(r["leave_id"], [])]
    if not files:
        raise HTTPException(status_code=400, detail="There is no document in this list")
    mb = sum(int(f.get("size") or 0) for _, f in files) / (1024 * 1024)
    if len(files) > ZIP_MAX_FILES or mb > ZIP_MAX_MB:
        raise HTTPException(status_code=400, detail=f"This list holds {len(files)} documents ({mb:.0f} MB) — one ZIP takes up to {ZIP_MAX_FILES} files / {ZIP_MAX_MB} MB. "
                                                    "Narrow the dates, the store or the leave type.")
    buf, lost, n = io.BytesIO(), [], {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for r, f in files:
            res = await run_in_threadpool(object_storage.get_object, f["path"])
            if not res:
                lost.append(f"{r['leave_id']} · {r['employee_name']} · {f.get('name')}")
                continue
            n[r["leave_id"]] = n.get(r["leave_id"], 0) + 1
            folder = f"{_safe(r['employee_name'])} ({_safe(r['employee_id'])})/{_safe(r['leave_name'])} {r['start_date']} to {r['end_date']} {_safe(r['leave_id'])}"
            z.writestr(f"{folder}/{n[r['leave_id']]}-{'return-ticket-' if f.get('kind') == LD.RT else ''}{_safe(f.get('name') or 'document')}", res[0])
        z.writestr("leave-documents.xlsx", _workbook(rows))
        if lost:
            z.writestr("files-not-found.txt", "These documents are listed but could not be read from storage:\n" + "\n".join(lost))
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="leave-documents-{_stamp()}.zip"'})
