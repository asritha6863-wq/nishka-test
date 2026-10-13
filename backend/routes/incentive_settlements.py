"""
Incentive Settlements (pt.47, 28/06/2026).

Tracks which incentive credits have actually been PAID, so an owed amount
stops nagging once it's settled. Two credit types ("kinds"):
  • audit_topup — the one-time retroactive top-up from the Incentive Audit
  • payout      — the regular monthly incentive payout sheet

A settlement is recorded PER salesperson PER (kind, year, month). Convenience
"scopes" let an admin settle a whole company/branch in one click (the client
sends the on-screen rows + amounts); it just fans out to per-person records.

Marking-as-paid is a POST (not DELETE) so it is NOT blocked by SAFETY_MODE in
the preview pod. Undo ("unsettle") is also a POST.

Permissions: SuperAdmin / HR / executive can settle any branch; a Director can
only settle their own branch(es).
"""
from fastapi import APIRouter, HTTPException, Query, Body
from fastapi.responses import Response
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import uuid
import logging

from database import db
from helpers.branch_scope import get_user_allowed_branches, normalize_branch

router = APIRouter(prefix="/api/incentive-settlements", tags=["Incentive Settlements"])
logger = logging.getLogger(__name__)

COL = "incentive_settlements"
EVENTS_COL = "incentive_settlement_events"

# Who may mark payments as paid. Directors are additionally branch-scoped below.
SETTLE_ROLES = {"superadmin", "hr", "coo", "md", "chairman", "director",
                "cluster_director", "zonal_director"}
VALID_KINDS = {"audit_topup", "payout"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _settle_key(employee_id: Optional[str], name: str) -> str:
    """Stable identity for a salesperson row. Prefer employee_id; fall back to
    the (normalised) name for ad-hoc names that only exist on invoices."""
    if employee_id:
        return f"emp:{str(employee_id).strip()}"
    return "name:" + " ".join((name or "").strip().upper().split())


async def _actor(employee_id: Optional[str]) -> Dict[str, Any]:
    if not employee_id:
        raise HTTPException(401, "actor_employee_id is required")
    u = await db.users.find_one(
        {"employee_id": str(employee_id).strip()},
        {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1},
    )
    if not u:
        raise HTTPException(404, "Actor not found")
    role = (u.get("role") or "").strip().lower()
    if role not in SETTLE_ROLES and not u.get("is_admin"):
        raise HTTPException(403, "You don't have permission to settle incentive payments.")
    # Branch scope: None = all branches (global roles); else the allowed set.
    allowed = await get_user_allowed_branches(db, str(employee_id).strip())
    return {"employee_id": u.get("employee_id"), "name": u.get("name"),
            "role": role, "allowed_branches": allowed}


def _kind(kind: str) -> str:
    k = (kind or "").strip().lower()
    if k not in VALID_KINDS:
        raise HTTPException(422, f"Invalid kind '{kind}'. Must be one of {sorted(VALID_KINDS)}.")
    return k


async def _reject_if_closed(year: int, month: int) -> None:
    """pt.360 — months up to the "books closed through" cutoff are fully paid: nothing to settle or undo."""
    from helpers.incentive_books import closed_info
    c = await closed_info(year, month)
    if c:
        raise HTTPException(400, f"Books are closed through {c['through_label']} — {c['message']}")


@router.get("/status")
async def settlement_status(
    kind: str = Query(...),
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = Query(None),
    employee_id: Optional[str] = Query(None, description="Viewer — scopes what they see + whether they can settle"),
):
    """Which salespeople are already settled for (kind, year, month). Powers the
    PAID badges + show/hide-settled toggle + summary on the client."""
    k = _kind(kind)
    q: dict = {"kind": k, "year": year, "month": month, "active": True}

    viewer_allowed = None
    can_settle = False
    viewer_role = None
    if employee_id:
        u = await db.users.find_one(
            {"employee_id": str(employee_id).strip()},
            {"_id": 0, "role": 1, "is_admin": 1},
        )
        if u:
            viewer_role = (u.get("role") or "").strip().lower()
            can_settle = viewer_role in SETTLE_ROLES or bool(u.get("is_admin"))
            viewer_allowed = await get_user_allowed_branches(db, str(employee_id).strip())

    if branch:
        q["branch_norm"] = normalize_branch(branch)
    elif viewer_allowed is not None:
        q["branch_norm"] = {"$in": [normalize_branch(b) for b in viewer_allowed]}

    settled: Dict[str, Any] = {}
    total = 0.0
    async for d in db[COL].find(q, {"_id": 0}):
        settled[d["settle_key"]] = {
            "amount": d.get("amount", 0),
            "settled_at": d.get("settled_at"),
            "settled_by": d.get("settled_by"),
            "settled_by_name": d.get("settled_by_name"),
            "note": d.get("note"),
            "branch": d.get("branch"),
            "name": d.get("name"),
            "employee_id": d.get("employee_id"),
        }
        total += float(d.get("amount") or 0)

    from helpers.incentive_books import closed_info
    books_closed = await closed_info(year, month)
    return {
        "kind": k, "year": year, "month": month,
        "settled": settled,
        "summary": {"settled_count": len(settled), "settled_amount": round(total, 2)},
        "can_settle": can_settle and not books_closed,
        "books_closed": books_closed,
        "viewer_role": viewer_role,
        "viewer_branches": viewer_allowed,
    }


@router.post("/settle")
async def settle(body: Dict[str, Any] = Body(...)):
    """Mark one or more salespeople as PAID for (kind, year, month). The client
    sends the exact rows (+ amounts) currently on screen, so company/branch/
    employee scopes are all just different-sized `entries` lists."""
    k = _kind(body.get("kind"))
    year = int(body.get("year"))
    month = int(body.get("month"))
    if not (1 <= month <= 12):
        raise HTTPException(422, "month must be 1..12")
    actor = await _actor(body.get("actor_employee_id"))
    await _reject_if_closed(year, month)
    scope = (body.get("scope") or "employee").strip().lower()
    note = (body.get("note") or "").strip() or None
    entries = body.get("entries") or []
    if not isinstance(entries, list) or not entries:
        raise HTTPException(422, "entries is required and must be a non-empty list")

    allowed_norm = None
    if actor["allowed_branches"] is not None:
        allowed_norm = {normalize_branch(b) for b in actor["allowed_branches"]}

    ts = _now_iso()
    settled_count = 0
    total_amount = 0.0
    touched_branches: set = set()
    for e in entries:
        name = (e.get("name") or "").strip()
        emp_id = e.get("employee_id")
        br = (e.get("branch") or "").strip()
        br_norm = normalize_branch(br) if br else ""
        amount = round(float(e.get("amount") or 0), 2)
        if not name and not emp_id:
            continue
        # Director scoping: can only settle their own branch(es).
        if allowed_norm is not None and br_norm and br_norm not in allowed_norm:
            raise HTTPException(403, f"You can only settle payments for your own branch(es). '{br}' is out of scope.")
        # Honour an explicit settle_key (e.g. store-level "branch:MUSAFFAH" for
        # payout settlement); otherwise derive from employee_id / name.
        key = (e.get("settle_key") or "").strip() or _settle_key(emp_id, name)
        doc = {
            "kind": k, "year": year, "month": month,
            "settle_key": key,
            "employee_id": emp_id, "name": name,
            "branch": br, "branch_norm": br_norm,
            "amount": amount, "note": note,
            "settled_by": actor["employee_id"], "settled_by_name": actor["name"],
            "settled_at": ts, "updated_at": ts, "active": True,
        }
        existing = await db[COL].find_one(
            {"kind": k, "year": year, "month": month, "settle_key": key},
            {"_id": 1},
        )
        if existing:
            await db[COL].update_one({"_id": existing["_id"]}, {"$set": doc})
        else:
            doc["id"] = str(uuid.uuid4())
            await db[COL].insert_one(doc)
        settled_count += 1
        total_amount += amount
        if br:
            touched_branches.add(br)

    await db[EVENTS_COL].insert_one({
        "id": str(uuid.uuid4()), "kind": k, "year": year, "month": month,
        "action": "settle", "scope": scope,
        "branch": (body.get("branch") or (", ".join(sorted(touched_branches)) if touched_branches else None)),
        "count": settled_count, "total_amount": round(total_amount, 2),
        "actor": actor["employee_id"], "actor_name": actor["name"],
        "note": note, "at": ts,
    })

    return {"ok": True, "settled_count": settled_count,
            "total_amount": round(total_amount, 2), "kind": k,
            "year": year, "month": month}


@router.post("/unsettle")
async def unsettle(body: Dict[str, Any] = Body(...)):
    """Undo a settlement (POST so SAFETY_MODE doesn't block it)."""
    k = _kind(body.get("kind"))
    year = int(body.get("year"))
    month = int(body.get("month"))
    actor = await _actor(body.get("actor_employee_id"))
    await _reject_if_closed(year, month)
    keys = body.get("settle_keys") or []
    if not isinstance(keys, list) or not keys:
        raise HTTPException(422, "settle_keys is required")

    allowed_norm = None
    if actor["allowed_branches"] is not None:
        allowed_norm = {normalize_branch(b) for b in actor["allowed_branches"]}

    ts = _now_iso()
    q: dict = {"kind": k, "year": year, "month": month, "settle_key": {"$in": keys}, "active": True}
    if allowed_norm is not None:
        q["branch_norm"] = {"$in": list(allowed_norm)}

    docs = await db[COL].find(q, {"_id": 0, "amount": 1, "branch": 1}).to_list(None)
    res = await db[COL].update_many(q, {"$set": {"active": False, "updated_at": ts,
                                                 "unsettled_by": actor["employee_id"],
                                                 "unsettled_by_name": actor["name"],
                                                 "unsettled_at": ts}})
    total = round(sum(float(d.get("amount") or 0) for d in docs), 2)
    await db[EVENTS_COL].insert_one({
        "id": str(uuid.uuid4()), "kind": k, "year": year, "month": month,
        "action": "unsettle", "scope": "manual",
        "branch": None, "count": res.modified_count, "total_amount": total,
        "actor": actor["employee_id"], "actor_name": actor["name"],
        "note": None, "at": ts,
    })
    return {"ok": True, "unsettled_count": res.modified_count, "total_amount": total}


@router.get("/export")
async def export_settlements(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    requester_id: str = Query(...),
    kind: Optional[str] = Query(None, description="payout | audit_topup | (all)"),
    format: str = Query("excel", description="excel | json"),
):
    """Portal-wide 'who got paid this month' report — every settlement record for
    the month (individual payouts, store lumps, audit top-ups) with amounts,
    who marked them and when. Management only."""
    await _actor(requester_id)  # enforces SETTLE_ROLES / admin

    q: Dict[str, Any] = {"year": year, "month": month}
    if kind in VALID_KINDS:
        q["kind"] = kind
    rows = await db[COL].find(q, {"_id": 0}).sort([("branch_norm", 1), ("settled_at", -1)]).to_list(None)

    _MONTHS = ["", "January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]
    period = f"{_MONTHS[month]} {year}"

    def _scope(d):
        k = d.get("settle_key") or ""
        if k.startswith("branch:"):
            return "Store"
        if k.startswith("emp:"):
            return "Individual"
        return "Ad-hoc name"

    def _kind_label(d):
        return {"payout": "Monthly payout", "audit_topup": "Audit top-up"}.get(d.get("kind"), d.get("kind") or "")

    def _dt(v):
        if not v:
            return ""
        try:
            return datetime.fromisoformat(str(v).replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
        except Exception:
            return str(v)[:16]

    records = []
    for d in rows:
        records.append({
            "scope": _scope(d),
            "kind": _kind_label(d),
            "employee_id": d.get("employee_id") or "",
            "name": d.get("name") or "",
            "branch": d.get("branch") or "",
            "amount": round(float(d.get("amount") or 0), 2),
            "status": "PAID" if d.get("active") else "Undone",
            "settled_by": d.get("settled_by_name") or d.get("settled_by") or "",
            "settled_at": _dt(d.get("settled_at")),
            "unsettled_by": d.get("unsettled_by_name") or "",
            "unsettled_at": _dt(d.get("unsettled_at")),
        })

    total_paid = round(sum(r["amount"] for r in records if r["status"] == "PAID"), 2)

    if format == "json":
        return {"year": year, "month": month, "period_label": period,
                "count": len(records), "total_paid": total_paid, "records": records}

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from io import BytesIO

    wb = Workbook()
    ws = wb.active
    ws.title = "Settlements"
    headers = ["Type", "Payout kind", "Emp ID", "Employee / Store", "Branch",
               "Amount (AED)", "Status", "Marked PAID by", "Marked on", "Undone by", "Undone on"]
    hfill = PatternFill("solid", fgColor="C04365")
    hfont = Font(bold=True, color="FFFFFF")
    ws.append([f"Settlements — {period}"])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    ws.cell(row=1, column=1).font = Font(bold=True, size=13, color="C04365")
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=c)
        cell.fill = hfill
        cell.font = hfont
        cell.alignment = Alignment(horizontal="center")
    for r in records:
        ws.append([r["scope"], r["kind"], r["employee_id"], r["name"], r["branch"],
                   r["amount"], r["status"], r["settled_by"], r["settled_at"],
                   r["unsettled_by"], r["unsettled_at"]])
    ws.append([])
    ws.append(["", "", "", "", "TOTAL PAID", total_paid])
    ws.cell(row=ws.max_row, column=5).font = Font(bold=True)
    ws.cell(row=ws.max_row, column=6).font = Font(bold=True)
    widths = [14, 15, 8, 34, 14, 14, 10, 22, 17, 18, 17]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=2, column=i).column_letter].width = w

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"settlements_{year}-{month:02d}.xlsx"
    return Response(
        content=buf.read(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/employee-history")
async def employee_settlement_history(
    employee_id: str = Query(..., description="Whose payment history to fetch"),
    requester_id: str = Query(..., description="Caller — management sees anyone; staff see only themselves"),
):
    """Per-employee payment timeline: every settlement recorded against this
    person (individual 'Mark PAID' payouts + audit top-ups), newest first, so an
    admin can see who was paid individually and when."""
    req = await db.users.find_one(
        {"employee_id": str(requester_id).strip()},
        {"_id": 0, "role": 1, "is_admin": 1},
    )
    if not req:
        raise HTTPException(404, "Requester not found")
    is_mgmt = (req.get("role") or "").strip().lower() in SETTLE_ROLES or req.get("is_admin")
    if not is_mgmt and str(requester_id).strip() != str(employee_id).strip():
        raise HTTPException(403, "You can only view your own payment history.")

    target = await db.users.find_one(
        {"employee_id": str(employee_id).strip()},
        {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1},
    )

    _MONTHS = ["", "January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]
    records = []
    total_paid = 0.0
    cur = db[COL].find({"employee_id": str(employee_id).strip()}, {"_id": 0}).sort(
        [("year", -1), ("month", -1), ("settled_at", -1)]
    )
    async for d in cur:
        yr, mo = d.get("year"), d.get("month")
        amt = round(float(d.get("amount") or 0), 2)
        if d.get("active"):
            total_paid += amt
        records.append({
            "kind": d.get("kind"),
            "year": yr, "month": mo,
            "period_label": (f"{_MONTHS[mo]} {yr}" if mo and 1 <= mo <= 12 else f"{mo}/{yr}"),
            "amount": amt,
            "active": bool(d.get("active")),
            "settled_at": d.get("settled_at"),
            "settled_by_name": d.get("settled_by_name"),
            "unsettled_at": d.get("unsettled_at"),
            "unsettled_by_name": d.get("unsettled_by_name"),
        })

    return {
        "employee_id": str(employee_id).strip(),
        "name": (target or {}).get("name"),
        "branch": (target or {}).get("branch_id"),
        "records": records,
        "count": len(records),
        "total_paid": round(total_paid, 2),
    }


@router.get("/history")
async def settlement_history(
    kind: str = Query(...),
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    branch: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
):
    """Chronological settle/unsettle events for the Settlements history log."""
    k = _kind(kind)
    q: dict = {"kind": k, "year": year, "month": month}
    events = []
    async for e in db[EVENTS_COL].find(q, {"_id": 0}).sort("at", -1).limit(limit):
        events.append(e)
    return {"kind": k, "year": year, "month": month, "events": events}


@router.get("/history.xlsx")
async def settlement_history_excel(kind: str = Query(...), year: int = Query(...), month: int = Query(..., ge=1, le=12), limit: int = Query(500, ge=1, le=2000)):
    """pt.361 — the settlement history as Excel (same columns as the portal list: When · Action · Scope · Count · Branch · Amount · By · ID · Note)."""
    import asyncio
    k = _kind(kind)
    events = await db[EVENTS_COL].find({"kind": k, "year": year, "month": month}, {"_id": 0}).sort("at", -1).to_list(limit)
    label = datetime(year, month, 1).strftime("%B %Y")

    def _build() -> bytes:
        from io import BytesIO
        from zoneinfo import ZoneInfo
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        wb = Workbook()
        ws = wb.active
        ws.title = "Settlement history"
        ws.append([f"Settlement history — {'Payout Sheet' if k == 'payout' else 'Incentive Audit top-ups'} — {label}"])
        ws.cell(row=1, column=1).font = Font(bold=True, size=13, color="C04365")
        ws.append([])
        cols = ["When (UAE)", "Action", "Scope", "Count", "Branch", "Amount (AED)", "By", "By ID", "Note"]
        ws.append(cols)
        for c in range(1, len(cols) + 1):
            cell = ws.cell(row=3, column=c)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="C04365")
            cell.alignment = Alignment(horizontal="center")
        scope_lbl = {"company": "Whole month", "branch": "Store", "employee": "Individual", "manual": "Manual"}
        uae = ZoneInfo("Asia/Dubai")
        for e in events:
            when = ""
            if e.get("at"):
                try:
                    when = datetime.fromisoformat(e["at"]).astimezone(uae).strftime("%d/%m/%Y %H:%M")
                except ValueError:
                    when = e["at"]
            ws.append([when, "PAID" if e.get("action") == "settle" else "Undone", scope_lbl.get(e.get("scope"), e.get("scope") or ""), e.get("count") or 0,
                       e.get("branch") or "", round(float(e.get("total_amount") or 0), 2), e.get("actor_name") or "", e.get("actor") or "", e.get("note") or ""])
            ws.cell(row=ws.max_row, column=6).number_format = '#,##0.00'
        ws.append([])
        ws.append(["", "TOTAL PAID", "", "", "", round(sum(float(e.get("total_amount") or 0) for e in events if e.get("action") == "settle"), 2)])
        ws.cell(row=ws.max_row, column=2).font = Font(bold=True)
        ws.cell(row=ws.max_row, column=6).font = Font(bold=True)
        ws.cell(row=ws.max_row, column=6).number_format = '#,##0.00'
        for idx, w in enumerate([18, 10, 14, 7, 16, 14, 28, 8, 40], start=1):
            ws.column_dimensions[chr(64 + idx)].width = w
        ws.freeze_panes = "A4"
        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    content = await asyncio.to_thread(_build)
    fname = f"settlement_history_{k}_{year}-{month:02d}.xlsx"
    return Response(content=content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})
