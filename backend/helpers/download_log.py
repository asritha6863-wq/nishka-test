"""pt.617 — Download Log: every attendance file that leaves the system is written down — who took it, which file, when and from
where. Written by the session gate once the file is let through (helpers/session_auth.py); read in routes/download_log.py."""
import re
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

from database import db
from helpers.download_policy import is_file

COL = "download_log"
UAE = timedelta(hours=4)
FILES = (
    ("attendance_board", "Staff Attendance (one day)", re.compile(r"^/api/attendance/board/export$")),
    ("attendance_sheet", "Monthly Attendance Sheet", re.compile(r"^/api/attendance-sheet/export$")),
    ("training_report", "Training Attendance Report", re.compile(r"^/api/tickets/training/report\.(xlsx|pdf)$")),
    ("download_log", "Download Log (Excel)", re.compile(r"^/api/download-log/export\.xlsx$")),   # pt.619 — taking the log out is written down too
    ("leave_documents", "Leave Documents (Excel list / ZIP of documents)", re.compile(r"^/api/leave/documents-report/export\.(xlsx|zip)$")),   # pt.635
)
KINDS = {k: label for k, label, _ in FILES}
_NAME = re.compile(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)\"?", re.I)
_indexed = False


def _dmy(day: str) -> str:
    try:
        return datetime.strptime(day[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return day


def _month(m: str) -> str:
    try:
        return datetime.strptime(m[:7], "%Y-%m").strftime("%B %Y")
    except ValueError:
        return m


def what(kind: str, q: dict) -> str:
    """Which file it was, in plain words (day or month · store · filters)."""
    today = datetime.now(timezone.utc) + UAE
    store = q.get("branch") or "all stores"
    if kind == "attendance_board":
        bits = [_dmy(q.get("date") or today.strftime("%Y-%m-%d")), store] + ([f"only: {q['status']}"] if q.get("status") else [])
    elif kind == "attendance_sheet":
        bits = [_month(q.get("month") or ""), store] + [f"{k}: {q[n]}" for n, k in (("q", "search"), ("code", "code"), ("day", "day")) if q.get(n)]
    elif kind == "leave_documents":
        a, b = q.get("date_from"), q.get("date_to")
        bits = [f"{_dmy(a) if a else 'start'} to {_dmy(b) if b else 'today'}" if a or b else "all dates", store] + \
               [f"{k}: {q[n]}" for n, k in (("leave_type", "leave"), ("status", "status"), ("docs", "documents"), ("q", "search")) if q.get(n)]
    elif kind == "download_log":
        a, b = sorted([q.get("start") or "", q.get("end") or ""])
        bits = [_month(a) if a == b else f"{_month(a)} to {_month(b)}"]
    else:
        bits = [_month(q.get("month") or today.strftime("%Y-%m"))]
    return " · ".join(b for b in bits if b)


async def record(request, real: dict, view, claims: dict, response) -> None:
    """One row per attendance file handed out. `real` is the person signed in; `view` is set when he looked as somebody else."""
    global _indexed
    if request.method != "GET" or response.status_code != 200:
        return
    path = request.url.path
    hit = next(((k, label) for k, label, rx in FILES if rx.match(path)), None)
    if not hit or not is_file(response):
        return
    from helpers.session_auth import client_ip, describe_client
    q = {k: v[0][:120] for k, v in parse_qs(request.url.query).items() if k not in ("_tk", "_t", "employee_id")}
    name = _NAME.search(response.headers.get("content-disposition") or "")
    info = describe_client(request)
    eid = str(real.get("employee_id") or "")
    who = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "role": 1, "designation": 1, "branch_id": 1, "is_test_account": 1}) or real
    if not _indexed:
        await db[COL].create_index([("at", -1)])
        _indexed = True
    await db[COL].insert_one({
        "id": uuid.uuid4().hex, "kind": hit[0], "file": hit[1], "what": what(hit[0], q), "filename": name.group(1).strip() if name else "",
        "format": "PDF" if "pdf" in (response.headers.get("content-type") or "").lower() else "ZIP" if "zip" in (response.headers.get("content-type") or "").lower() else "Excel",
        "employee_id": eid, "name": who.get("name") or "", "role": who.get("role") or "",
        "designation": who.get("designation") or "", "branch_id": who.get("branch_id") or "", "qa": bool(who.get("is_test_account")),
        "viewed_as": {"employee_id": view["target"], "name": view["name"]} if view else None,
        "at": datetime.now(timezone.utc).isoformat(), "ip": client_ip(request), "device_label": info["device_label"], "platform": info["platform"], "query": q,
    })
