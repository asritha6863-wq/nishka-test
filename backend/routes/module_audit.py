"""pt.402 — Module Audit Report: who can see which module, per store — JSON for the Permission Center tab, Excel
download, and a print-ready one-page summary (+ per-store detail pages) for HO review.

Visibility is computed with the SAME function the app uses (`/my-modules`), so the report never drifts from reality.
"""
import asyncio
import io
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from database import db
from helpers.module_registry import get_module_registry
from helpers.session_auth import current_actor

router = APIRouter(prefix="/api", tags=["Module Audit"])

STORE_ORDER = ["HO", "BARSHA", "HAMDAN", "KARAMA", "MUSAFFAH", "SAFARI MALL"]


def _is_admin(u: dict) -> bool:
    return bool(u.get("is_admin") or (u.get("role") or "").lower() == "superadmin")


def _store(u: dict) -> str:
    return str(u.get("branch_id") or "UNASSIGNED").upper()


_cache: Dict[str, tuple] = {}
CACHE_SECONDS = 120


async def build_report(branch: Optional[str] = None, refresh: bool = False) -> Dict:
    """Cached for 2 minutes so JSON → Excel → print reuse one computation (each user costs ~5 DB round trips)."""
    key = branch or "*"
    hit = _cache.get(key)
    if hit and not refresh and (datetime.now(timezone.utc) - hit[0]).total_seconds() < CACHE_SECONDS:
        return hit[1]
    rep = await _build_report(branch)
    _cache[key] = (datetime.now(timezone.utc), rep)
    return rep


async def _build_report(branch: Optional[str] = None) -> Dict:
    from routes.permissions import get_my_modules  # same answer as the app
    registry = await get_module_registry()
    modules = [{"key": m["key"], "label": m["label"], "category": m["category"], "rbac": m["rbac"]} for m in registry]
    q: Dict = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}
    if branch:
        q["branch_id"] = branch
    users = await db.users.find(q, {"_id": 0, "profile_picture": 0}).to_list(3000)  # full docs: the rules read dept / is_admin / …
    overrides = {o["employee_id"]: o for o in await db.user_rbac_overrides.find({}, {"_id": 0}).to_list(3000)}
    roles = {r["role"]: r for r in await db.rbac_permissions.find({}, {"_id": 0}).to_list(100)}
    from helpers.rbac_prefetch import PREFETCH
    token = PREFETCH.set({"users": {u["employee_id"]: u for u in users}, "roles": roles, "overrides": overrides})
    sem = asyncio.Semaphore(32)

    async def one(u):
        async with sem:
            try:
                ans = await get_my_modules(u["employee_id"])
                mods = ans.get("modules") or {}
            except Exception:  # noqa: BLE001
                mods = {}
        o = overrides.get(u["employee_id"]) or {}
        return {
            "employee_id": u["employee_id"], "name": u.get("name") or "", "role": u.get("role") or "", "store": _store(u),
            "designation": u.get("designation") or "",
            "modules": {m["key"]: bool(mods.get(m["key"])) for m in modules},
            "has_override": bool(o), "locked": bool(o.get("locked")), "preset": o.get("preset"),
        }

    try:
        rows = await asyncio.gather(*(one(u) for u in users))
    finally:
        PREFETCH.reset(token)
    rows.sort(key=lambda r: (STORE_ORDER.index(r["store"]) if r["store"] in STORE_ORDER else 99, r["store"], r["name"]))
    stores: Dict[str, Dict] = {}
    for r in rows:
        st = stores.setdefault(r["store"], {"store": r["store"], "employees": 0, "locked": 0, "custom": 0, "counts": {m["key"]: 0 for m in modules}})
        st["employees"] += 1
        st["locked"] += 1 if r["locked"] else 0
        st["custom"] += 1 if (r["has_override"] and not r["locked"]) else 0
        for k, v in r["modules"].items():
            if v:
                st["counts"][k] += 1
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "branch": branch,
        "modules": modules,
        "rows": rows,
        "stores": list(stores.values()),
        "totals": {"employees": len(rows), "locked": sum(1 for r in rows if r["locked"]), "custom": sum(1 for r in rows if r["has_override"] and not r["locked"])},
    }


@router.get("/rbac/module-audit")
async def module_audit(request: Request, branch: Optional[str] = Query(None), refresh: bool = Query(False)):
    if not _is_admin(current_actor(request)):
        raise HTTPException(status_code=403, detail="Admins only")
    return await build_report(branch, refresh=refresh)


@router.get("/rbac/module-audit.xlsx")
async def module_audit_xlsx(request: Request, branch: Optional[str] = Query(None)):
    if not _is_admin(current_actor(request)):
        raise HTTPException(status_code=403, detail="Admins only")
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    rep = await build_report(branch)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary by store"
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="C04365")
    ws.append(["Store", "Employees", "Locked", "Custom"] + [m["label"] for m in rep["modules"]])
    for c in ws[1]:
        c.font, c.fill, c.alignment = head, fill, Alignment(horizontal="center", vertical="center", wrap_text=True)
    for st in rep["stores"]:
        ws.append([st["store"], st["employees"], st["locked"], st["custom"]] + [st["counts"][m["key"]] for m in rep["modules"]])
    ws.freeze_panes = "B2"
    ws.row_dimensions[1].height = 48
    for i in range(1, len(rep["modules"]) + 5):
        ws.column_dimensions[get_column_letter(i)].width = 12 if i > 4 else 16
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    ws2 = wb.create_sheet("Who sees what")
    ws2.append(["Store", "Employee ID", "Name", "Role", "Access"] + [m["label"] for m in rep["modules"]])
    for c in ws2[1]:
        c.font, c.fill, c.alignment = head, fill, Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws2.row_dimensions[1].height = 48
    for r in rep["rows"]:
        acc = ("LOCKED" + (f" · {r['preset']}" if r["preset"] else "")) if r["locked"] else ("CUSTOM" if r["has_override"] else "ROLE")
        ws2.append([r["store"], r["employee_id"], r["name"], r["role"], acc] + ["✓" if r["modules"][m["key"]] else "" for m in rep["modules"]])
    ws2.freeze_panes = "F2"
    for i in range(1, len(rep["modules"]) + 6):
        ws2.column_dimensions[get_column_letter(i)].width = 6 if i > 5 else (26 if i == 3 else 13)
    for row in ws2.iter_rows(min_row=2, min_col=6):
        for c in row:
            c.alignment = Alignment(horizontal="center")
    ws2.page_setup.orientation = "landscape"
    ws2.page_setup.fitToWidth = 1
    ws2.sheet_properties.pageSetUpPr.fitToPage = True

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    name = f"module-audit-{(branch or 'all').replace(' ', '_')}-{datetime.now(timezone.utc):%Y%m%d}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/rbac/module-audit/print", response_class=HTMLResponse)
async def module_audit_print(request: Request, branch: Optional[str] = Query(None)):
    """Print-ready: page 1 = one-page summary (store × module counts); then one page per store with ✓ per employee."""
    if not _is_admin(current_actor(request)):
        raise HTTPException(status_code=403, detail="Admins only")
    rep = await build_report(branch)
    mods = rep["modules"]
    when = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST")  # date-fmt-ok (print footer, UAE time)
    css = """
    @page { size: A4 landscape; margin: 10mm; }
    body { font-family: Arial, Helvetica, sans-serif; color: #1E1B2E; margin: 0; font-size: 10px; }
    h1 { font-size: 16px; margin: 0 0 2px; color: #C04365; } h2 { font-size: 13px; margin: 0 0 6px; color: #C04365; }
    .meta { color: #6B7280; font-size: 10px; margin-bottom: 8px; }
    table { border-collapse: collapse; width: 100%; } th, td { border: 1px solid #E5E7EB; padding: 2px 3px; }
    th { background: #F9FAFB; font-weight: 700; } th.v { writing-mode: vertical-rl; transform: rotate(180deg); height: 124px; font-size: 8.5px; white-space: nowrap; }
    td.c { text-align: center; } td.n { text-align: center; font-weight: 700; } td.z { color: #D1D5DB; text-align: center; }
    .page { page-break-after: always; } .page:last-child { page-break-after: auto; }
    .tag { font-size: 8px; font-weight: 700; padding: 0 4px; border-radius: 6px; } .lock { background: #1E293B; color: #fff; } .cust { background: #FEF3C7; color: #92400E; }
    .legend { font-size: 9px; color: #6B7280; margin-top: 6px; } .toolbar { margin: 8px 0; } @media print { .toolbar { display: none; } }
    """
    th_mods = "".join(f'<th class="v">{escape(m["label"])}</th>' for m in mods)
    html = [f"<!doctype html><html><head><meta charset='utf-8'><title>Module Audit — Nishka One</title><style>{css}</style></head><body>"]
    html.append('<div class="toolbar"><button onclick="window.print()" data-testid="module-audit-print-btn" style="padding:6px 14px;background:#C04365;color:#fff;border:none;border-radius:6px;font-weight:700;cursor:pointer">Print / Save as PDF</button></div>')
    # page 1 — summary
    html.append('<div class="page" data-testid="module-audit-summary-page">')
    html.append(f"<h1>Module Audit — who can see which module</h1><div class='meta'>Nishka One · generated {when}"
                f"{' · store ' + escape(branch) if branch else ' · all stores'} · {rep['totals']['employees']} employees · "
                f"{rep['totals']['locked']} locked · {rep['totals']['custom']} custom overrides</div>")
    html.append("<table><thead><tr><th>Store</th><th>Staff</th><th>Locked</th><th>Custom</th>" + th_mods + "</tr></thead><tbody>")
    for st in rep["stores"]:
        cells = "".join(f'<td class="{"n" if st["counts"][m["key"]] else "z"}">{st["counts"][m["key"]] or "·"}</td>' for m in mods)
        html.append(f"<tr><td><b>{escape(st['store'])}</b></td><td class='c'>{st['employees']}</td><td class='c'>{st['locked']}</td><td class='c'>{st['custom']}</td>{cells}</tr>")
    html.append("</tbody></table><div class='legend'>Numbers = employees in that store who can open the module (role defaults → Permission Center → per-user override / lock, exactly as the app decides). Detail pages follow, one per store.</div></div>")
    # detail pages — one per store
    for st in rep["stores"]:
        rows = [r for r in rep["rows"] if r["store"] == st["store"]]
        html.append(f'<div class="page" data-testid="module-audit-store-page-{escape(st["store"]).replace(" ", "_")}"><h2>{escape(st["store"])} — {len(rows)} employees</h2>')
        html.append("<table><thead><tr><th>ID</th><th>Name</th><th>Role</th><th>Access</th>" + th_mods + "</tr></thead><tbody>")
        for r in rows:
            acc = (f'<span class="tag lock">LOCKED{" · " + escape(r["preset"]) if r["preset"] else ""}</span>' if r["locked"]
                   else '<span class="tag cust">CUSTOM</span>' if r["has_override"] else 'role')
            cells = "".join(f'<td class="{"c" if r["modules"][m["key"]] else "z"}">{"✓" if r["modules"][m["key"]] else "·"}</td>' for m in mods)
            html.append(f"<tr><td>{escape(r['employee_id'])}</td><td>{escape(r['name'])}</td><td>{escape(r['role'])}</td><td>{acc}</td>{cells}</tr>")
        html.append("</tbody></table></div>")
    html.append("</body></html>")
    return HTMLResponse("".join(html))
