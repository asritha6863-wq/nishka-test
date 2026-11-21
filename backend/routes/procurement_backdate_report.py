"""pt.550 — Back-Date Report: every PO date change in a month (who, which PO, real date → PO date, how many days back, why),
on the computer portal and the phone app. SuperAdmin, 007, Finance and the people allowed to back-date. Excel download."""
import io
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from database import db

router = APIRouter(prefix="/api/procurement", tags=["procurement-backdate-report"])
UAE = timedelta(hours=4)
_NOTE_DATE = re.compile(r"PO date set to (\d{2})/(\d{2})/(\d{4})")


async def _ctx(request: Request):
    from routes.procurement import _ctx as ctx
    from routes.procurement_pages import page_ok
    actor, settings, caps = await ctx(request)
    if not await page_ok(actor, caps, settings, "/back-dated"):   # pt.564 — default = can_back_date_report, or ticked per person
        raise HTTPException(status_code=403, detail="The Back-Date Report is for SuperAdmin, 007, Finance and the people allowed to back-date")
    return actor


def _month(month: Optional[str]) -> tuple:
    now = datetime.now(timezone.utc) + UAE
    m = (month or now.strftime("%Y-%m")).strip()[:7]
    try:
        start = datetime.strptime(m + "-01", "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    end = (start + timedelta(days=32)).replace(day=1)
    utc = lambda d: (d - UAE).replace(tzinfo=timezone.utc).isoformat()  # noqa: E731
    return m, utc(start), utc(end)


def _dmy(iso: Optional[str]) -> Optional[str]:
    return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y") if iso else None


def _row(po: dict, h: dict) -> dict:
    from routes.procurement import _uae_day
    created = str(po.get("created_at") or "")
    d = h.get("po_date") if "po_date" in h else None
    reason = h.get("reason")
    if "po_date" not in h:   # history written before pt.550 — read the note
        m = _NOTE_DATE.search(h.get("note") or "")
        d = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
        reason = (h.get("note") or "").split(" — ")[1] if m and " — " in (h.get("note") or "") else ""
    days = h.get("days_back") if h.get("days_back") is not None else ((_uae_day(created) - datetime.strptime(d, "%Y-%m-%d").date()).days if d and created else None)
    at = datetime.fromisoformat(h["at"]) + UAE
    stage = h.get("stage") or ("after_issue" if "after issue" in (h.get("note") or "") else "draft")
    return {"at": h["at"], "at_display": at.strftime("%d/%m/%Y %H:%M"), "po_id": po["po_id"], "number": po.get("number"), "pr_id": po.get("pr_id"),
            "pr_number": po.get("pr_number"), "supplier": (po.get("supplier") or {}).get("name"), "branch": po.get("branch"), "status": po.get("status"),
            "created": _dmy(created) if created else None, "po_date": _dmy(d), "days_back": days, "kind": "set" if d else "reset",
            "reason": reason or "", "by": h.get("by") or {}, "stage": stage, "version": h.get("version"), "prev_po_date": _dmy(h.get("prev_po_date"))}


async def report_rows(month: Optional[str]) -> dict:
    m, s, e = _month(month)
    rows = []
    async for po in db.proc_purchase_orders.aggregate([
        {"$match": {"history": {"$elemMatch": {"action": "po_date_set", "at": {"$gte": s, "$lt": e}}}}},
        {"$project": {"_id": 0, "po_id": 1, "number": 1, "pr_id": 1, "pr_number": 1, "supplier.name": 1, "branch": 1, "status": 1, "created_at": 1, "history": 1}},
    ]):
        for h in po.get("history") or []:
            if h.get("action") == "po_date_set" and s <= str(h.get("at") or "") < e:
                rows.append(_row(po, h))
    rows.sort(key=lambda r: r["at"], reverse=True)
    sets = [r for r in rows if r["kind"] == "set" and r["days_back"] is not None]
    people: dict = {}
    for r in rows:
        k = (r["by"].get("employee_id") or "", r["by"].get("name") or "—")
        people[k] = people.get(k, 0) + 1
    start = datetime.strptime(m + "-01", "%Y-%m-%d")
    return {"month": m, "month_label": start.strftime("%B %Y"), "rows": rows,
            "summary": {"changes": len(rows), "pos": len({r["po_id"] for r in rows}), "resets": sum(1 for r in rows if r["kind"] == "reset"),
                        "after_issue": sum(1 for r in rows if r["stage"] == "after_issue"),
                        "max_days": max((r["days_back"] for r in sets), default=None),
                        "avg_days": round(sum(r["days_back"] for r in sets) / len(sets), 1) if sets else None,
                        "by_person": [{"employee_id": k[0], "name": k[1], "count": n} for k, n in sorted(people.items(), key=lambda x: -x[1])]}}


@router.get("/reports/back-dated")
async def back_dated(request: Request, month: Optional[str] = None):
    await _ctx(request)
    return await report_rows(month)


@router.get("/reports/back-dated/{month}.xlsx")
async def back_dated_xlsx(month: str, request: Request):
    await _ctx(request)
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    d = await report_rows(month)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Back-dated POs"
    ws.append([f"Back-dated POs — {d['month_label']}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"{d['summary']['changes']} change(s) on {d['summary']['pos']} PO(s)"])
    ws.append([])
    head = ["Changed on", "PO", "Request", "Supplier", "Store", "Real date (created)", "PO date", "Days back", "Changed by", "ID", "Reason", "When", "Version", "PO status"]
    ws.append(head)
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F2937")
    for r in d["rows"]:
        ws.append([r["at_display"], r["number"], r["pr_number"], r["supplier"], r["branch"], r["created"], r["po_date"] or "back to the real date",
                   r["days_back"], r["by"].get("name"), r["by"].get("employee_id"), r["reason"],
                   "after issue (PDF re-sent)" if r["stage"] == "after_issue" else "on Create PO" if r["stage"] == "create" else "draft", r["version"], r["status"]])
    for col, w in zip("ABCDEFGHIJKLMN", (17, 16, 16, 28, 12, 14, 14, 10, 26, 8, 48, 22, 9, 12)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="back-dated-pos-{d["month"]}.xlsx"'})
