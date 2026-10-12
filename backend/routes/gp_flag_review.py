"""pt.359 — Profit-warning (capped bill) REVIEW from the app / one-tap links.

  GET  /api/gp-flags/review            rows for a month, an upload or ONE bill — scoped to the viewer
  POST /api/gp-flags/review/{fp}/accept "Count full profit" (GP managers anywhere; directors in their own branches)
  POST /api/gp-flags/review/{fp}/nudge  "Please count this" → Tharique / Javeed / Finance (anyone who may view but not accept)
"""
import uuid
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from database import db
from helpers.gp_expr import get_gp_plausible_ratio, get_gp_whitelist
from helpers.gp_flags import SALES_COL, ddmm, gp_flag_stages, month_range
from routes.procurement_alerts import UAE, _contacts, _dispatch, _iso, _now

router = APIRouter(prefix="/api/gp-flags", tags=["GP flags"])
NUDGES = "gp_flag_nudges"
_MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
_VIEW_ONLY_ROLES = {"hr", "coo", "md", "chairman"}


async def _viewer(request: Request) -> tuple:
    """(actor, scope, can_accept) — scope None = all branches; set = director's branches. HR / exec roles view all, accept nothing."""
    from helpers.session_auth import current_actor
    from routes.excel_upload import _trust_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    try:
        _, scope = await _trust_actor(request)
        return actor, scope, True
    except HTTPException as e:
        if e.status_code == 401:
            raise
    if (actor.get("role") or "").lower() in _VIEW_ONLY_ROLES:
        return actor, None, False
    raise HTTPException(status_code=403, detail="Profit warnings are for directors, HR, Finance and admins")


def _norm(b) -> str:
    from helpers.branch_scope import normalize_branch
    return normalize_branch(b or "") or (b or "")


def _project():
    from routes.excel_upload import _gp_flag_row_project
    return _gp_flag_row_project()


async def _rows(match: dict, limit: int = 500) -> list:
    stages = gp_flag_stages(match, get_gp_plausible_ratio(), get_gp_whitelist())
    stages += [{"$sort": {"_status": 1, "_excluded": -1}}, {"$limit": limit}, _project()]
    rows = await db[SALES_COL].aggregate(stages).to_list(limit)
    for r in rows:
        r["date_ddmm"] = ddmm(r.get("date"))
    return rows


@router.get("/review")
async def review(request: Request, year: Optional[int] = Query(None), month: Optional[int] = Query(None, ge=1, le=12),
                 batch_id: Optional[str] = Query(None), row: Optional[str] = Query(None, description="row_fingerprint")):
    actor, scope, can_accept = await _viewer(request)
    if row:
        match, label = {"row_fingerprint": row}, "one bill"
    elif batch_id:
        hist = await db.excel_uploads.find_one({"upload_id": batch_id}, {"_id": 0, "file_name": 1}) or {}
        match, label = {"upload_batch_id": batch_id}, f"upload {hist.get('file_name') or batch_id}"
    else:
        now_uae = _now() + UAE
        year, month = year or now_uae.year, month or now_uae.month
        frm, to = month_range(year, month)
        match, label = {"date": {"$gte": frm, "$lte": to}}, f"{_MONTHS[month]} {year}"
    rows = [r for r in await _rows(match) if scope is None or _norm(r.get("branch")) in scope]
    fps = [r["row_fingerprint"] for r in rows if r.get("row_fingerprint")]
    nudges = {n["row_fingerprint"]: n async for n in db[NUDGES].find({"row_fingerprint": {"$in": fps}}, {"_id": 0}).sort("at", -1)} if fps else {}
    by_branch: dict = {}
    for r in rows:
        r["can_accept"] = can_accept and (scope is None or _norm(r.get("branch")) in scope)
        n = nudges.get(r.get("row_fingerprint"))
        r["nudge"] = {"at": n["at"], "by": n.get("by_name") or n.get("by"), "at_ddmm": ddmm(n["at"])} if n else None
        if r["status"] == "capped":
            b = by_branch.setdefault(r.get("branch") or "?", {"count": 0, "excluded_gp": 0.0})
            b["count"] += 1
            b["excluded_gp"] = round(b["excluded_gp"] + float(r.get("excluded_profit") or 0), 2)
    counts = {"total": len(rows), "open": sum(1 for r in rows if r["status"] == "capped"), "accepted": sum(1 for r in rows if r["status"] == "accepted"),
              "reclaimed": sum(1 for r in rows if r["status"] == "reclaimed"),
              "excluded_profit": round(sum(float(r["excluded_profit"] or 0) for r in rows if r["status"] == "capped"), 2)}
    return {"label": label, "year": year, "month": month, "batch_id": batch_id, "cap_pct": round(get_gp_plausible_ratio() * 100, 1),
            "counts": counts, "by_branch": by_branch, "rows": rows,
            "viewer": {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name"), "scope": "all" if scope is None else sorted(scope),
                       "can_accept_any": can_accept, "view_only": not can_accept}}


class AcceptIn(BaseModel):
    note: Optional[str] = None
    trusted: bool = True


@router.post("/review/{fp}/accept")
async def accept(fp: str, body: AcceptIn, request: Request):
    from routes.excel_upload import GpTrustIn, set_row_gp_trust
    return await set_row_gp_trust(GpTrustIn(row_fingerprint=fp, trusted=body.trusted, note=body.note), request)


class NudgeIn(BaseModel):
    note: Optional[str] = None


async def _gp_managers() -> list:
    from routes.excel_upload import GP_TRUST_MANAGERS
    ps = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "finance_ids": 1}) or {}
    ids = {str(x) for x in GP_TRUST_MANAGERS if x != "superadmin"} | {str(x) for x in (ps.get("finance_ids") or [])}
    people = await _contacts({"employee_id": {"$in": sorted(ids)}})
    seen = {p["employee_id"] for p in people}
    for p in await _contacts({"role": "hod", "department": {"$regex": "FINANCE|ACCOUNT", "$options": "i"}}):
        if p["employee_id"] not in seen:
            people.append(p)
    return people


@router.post("/review/{fp}/nudge")
async def nudge(fp: str, body: NudgeIn, request: Request):
    """Ask the GP managers to count this bill — for directors outside their scope, HR and other viewers. Once per bill per day."""
    from routes.procurement import get_settings as _proc_settings
    from routes.procurement_alerts import _base_url, short_link
    from routes.gp_flag_alerts import LOG, _row_link
    actor, _scope, _can = await _viewer(request)
    rows = await _rows({"row_fingerprint": fp}, 1)
    if not rows:
        raise HTTPException(status_code=404, detail="Bill not found or not flagged")
    r = rows[0]
    if r["status"] != "capped":
        raise HTTPException(status_code=400, detail="This bill is no longer capped")
    last = await db[NUDGES].find_one({"row_fingerprint": fp}, {"_id": 0}, sort=[("at", -1)])
    if last and (_now() - _parse(last["at"])).total_seconds() < 86400:
        raise HTTPException(status_code=409, detail=f"Already asked today by {last.get('by_name') or last.get('by')} — Finance has it")
    people = await _gp_managers()
    if not people:
        raise HTTPException(status_code=400, detail="No GP managers configured")
    by = str(actor.get("employee_id") or "")
    by_name = actor.get("name") or by
    note = (body.note or "").strip()
    link = await short_link(_row_link({**r, "upload_batch_id": r.get("upload_batch_id")})) if r.get("upload_batch_id") else f"{_base_url()}/api/portal?page=sales-analysis"
    head = f"Please count full profit — {r.get('invoice_no')} ({r.get('branch')})"
    wa = (f"{by_name} asks you to review a capped bill: {r.get('branch')} · {r.get('date_ddmm')} · {r.get('invoice_no')} · {r.get('sales_person')} · "
          f"sale AED {float(r.get('net_amount') or 0):,.2f} · GP {r.get('gp_pct')}% → AED {float(r.get('excluded_profit') or 0):,.2f} not counted."
          + (f" Note: {note}" if note else "") + f" | Count full profit: {link}")
    html = (f"<div style='font-family:Arial,sans-serif;color:#1F2937;max-width:720px'><h2 style='color:#B45309;margin:0 0 8px'>{head}</h2>"
            f"<p><b>{by_name}</b> asks you to review this capped bill before payout:</p>"
            f"<ul><li>Store: <b>{r.get('branch')}</b> · {r.get('date_ddmm')}</li><li>Invoice: <b>{r.get('invoice_no')}</b> · {r.get('barcode') or ''}</li>"
            f"<li>Salesperson: {r.get('sales_person')}</li><li>Product: {(r.get('product') or '')[:60]}</li>"
            f"<li>Sale AED {float(r.get('net_amount') or 0):,.2f} · GP {r.get('gp_pct')}% → <b>AED {float(r.get('excluded_profit') or 0):,.2f}</b> not counted</li></ul>"
            + (f"<p><i>Note: {note}</i></p>" if note else "")
            + f"<p><a href='{_row_link(r)}' style='background:#2d6a4f;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;font-weight:700'>Count full profit</a></p>"
            f"<p style='color:#6B7280;font-size:12px'>Auto-generated by Nishka One · Sales Analysis → Profit warnings.</p></div>")
    sent = await _dispatch(kind="gp_flags_nudge", pr={"pr_id": None, "number": r.get("invoice_no"), "branch": r.get("branch")}, people=people,
                           wa_text=wa, subject=f"[Nishka One] {head}", html=html, settings=await _proc_settings(), exclude_id=by,
                           notif_title=head, notif_type="gp_flags_review", ref=("gp_flags", f"row:{fp}"),
                           notif_message=f"{by_name}: AED {float(r.get('excluded_profit') or 0):,.2f} not counted on {r.get('invoice_no')}" + (f" — {note}" if note else ""))
    doc = {"nudge_id": str(uuid.uuid4()), "row_fingerprint": fp, "invoice_no": r.get("invoice_no"), "branch": r.get("branch"), "at": _iso(_now()),
           "by": by, "by_name": by_name, "note": note, "recipients": sent}
    await db[NUDGES].insert_one(dict(doc))
    await db[LOG].insert_one({"log_id": str(uuid.uuid4()), "kind": "gp_flags_nudge", "ref": fp, "label": head, "at": doc["at"], "by": by, "bills": 1,
                              "excluded": float(r.get("excluded_profit") or 0), "recipients": sent})
    return {"ok": True, "sent": len(sent), "recipients": [{"employee_id": s["employee_id"], "name": s["name"]} for s in sent],
            "nudge": {"at": doc["at"], "by": by_name, "at_ddmm": ddmm(doc["at"])}}


def _parse(iso: str):
    from datetime import datetime, timezone
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001
        return _now()
