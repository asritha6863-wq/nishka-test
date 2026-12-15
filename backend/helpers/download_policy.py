"""pt.576 — managers and employees never download PDF / Excel / CSV files from any module.
Only exceptions: their own payslip, training certificates (their own; HR and the training planner: of the staff), Purchase Orders + supplier statements (Procurement team
only) and their own travel trip pack. Files people uploaded themselves (ticket / request attachments, e-tickets, store documents) still open."""
import re

from fastapi.responses import JSONResponse

from database import db
from helpers.permissions import can_download, download_modules

_FILE_TYPES = ("application/pdf", "spreadsheetml", "ms-excel", "text/csv", "application/zip", "x-zip")
_FILE_NAME = re.compile(r"filename\*?=[^;]*\.(pdf|xlsx|xlsm|xls|csv|zip)\b", re.I)

_PAYSLIP = re.compile(r"^/api/payroll/payslips/([^/]+)/pdf$")
_PO_DOCS = re.compile(r"^/api/procurement/(purchase-orders/[^/]+/(pdf|print-preview|payment-statement\.pdf)|statements/pdf)$")
_HR_CV = re.compile(r"^/api/hr/candidates/[^/]+/(cv|documents/[^/]+|offer/letter|offer/signed)$")   # HR step 3: a recruiter (HR capability on an ordinary employee) may open candidates' CVs; the endpoint itself re-checks
_HR_INTERVIEW_CV = re.compile(r"^/api/hr/interviews/[^/]+/cv$")
_TRIP_PACK = re.compile(r"^/api/travel/requests/([^/]+)/trip-pack\.pdf$")
# pt.629 — the person's own certificate · pt.630 — anybody's, for whoever opens the attendance report (the endpoint checks that itself)
_CERTIFICATE = re.compile(r"^/api/tickets/[^/]+/training/(certificate|certificates/[^/]+)\.pdf$")
_UPLOADED = re.compile(r"^/api/(assets/files/|branch-docs/[^/]+/[^/]+/file$|crm/attachments/|duty-roster/sick-notes/[^/]+/file$|leave/files/[^/]+$|"
                       r"procurement/files/|tickets/[^/]+/attachments/|tasks/[^/]+/attachments/|travel/files/|portal-assets/|users/[^/]+/signature$)")

# pt.615 / pt.616 — personal switch in the Permission Center: the attendance Excel files
_MODULE_FILES = {"attendance_sheet": re.compile(r"^/api/attendance-sheet/export$"), "attendance_board": re.compile(r"^/api/attendance/board/export$")}

MESSAGE = "Downloads are turned off for your role. You can still see everything on screen."


def is_file(resp) -> bool:
    ct = (resp.headers.get("content-type") or "").lower()
    return any(t in ct for t in _FILE_TYPES) or bool(_FILE_NAME.search(resp.headers.get("content-disposition") or ""))


async def is_procurement_team(user: dict) -> bool:
    from routes.procurement import _caps, get_settings
    if _caps(user, await get_settings())["procurement"]:
        return True
    return bool(await db.proc_categories.find_one({"po_issuer_ids": str(user.get("employee_id") or "")}, {"_id": 1}))


async def _own_trip(trip_id: str, eid: str) -> bool:
    doc = await db.travel_requests.find_one({"trip_id": trip_id}, {"_id": 0, "requested_by": 1, "travelers": 1})
    if not doc:
        return False
    return str((doc.get("requested_by") or {}).get("employee_id")) == eid or any(
        str(t.get("employee_id")) == eid and t.get("status") != "removed" for t in doc.get("travelers") or [])


async def allowed_for_locked(path: str, user: dict) -> bool:
    eid = str(user.get("employee_id") or "")
    if _UPLOADED.match(path) or _CERTIFICATE.match(path) or any(_MODULE_FILES[m].match(path) for m in download_modules(user)):
        return True
    if _HR_INTERVIEW_CV.match(path):       # an interviewer opens the CV of the candidate whose round it is; the endpoint checks the turn itself
        return True
    if _HR_CV.match(path):
        row = await db.users.find_one({"employee_id": eid}, {"_id": 0, "hr_roles": 1})
        return "recruiter" in ((row or {}).get("hr_roles") or [])
    m = _PAYSLIP.match(path)
    if m:
        ps = await db.payslips.find_one({"payslip_id": m.group(1)}, {"_id": 0, "employee_id": 1})
        return bool(ps and str(ps.get("employee_id")) == eid)
    if _PO_DOCS.match(path):
        return await is_procurement_team(user)
    m = _TRIP_PACK.match(path)
    return bool(m and await _own_trip(m.group(1), eid))


async def guard(path: str, user: dict, response):
    """The response to send instead of a file this person may not download (None = let it through)."""
    if response.status_code >= 400 or can_download(user) or not is_file(response):
        return None
    if await allowed_for_locked(path, user):
        return None
    return JSONResponse(status_code=403, content={"code": "download_blocked", "detail": MESSAGE})
