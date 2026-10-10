"""pt.343 — PO document extras: company logo on the PDF (Settings upload), signature readiness (nudges + blocking Issue / E-mail),
one-tap "E-mail PO to supplier" with the PDF attached, supplier detail with purchase-order history."""
import logging
import os
import re
import uuid
from datetime import timedelta
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel

from database import db
from helpers import object_storage
from routes import procurement_alerts as alerts

router = APIRouter(prefix="/api/procurement", tags=["Procurement"])
logger = logging.getLogger(__name__)

LOGO_MAX_BYTES = 2 * 1024 * 1024
DEFAULT_LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "po_logo_default.png")
SIG_NUDGE_LOG = "proc_signature_nudge_log"
SIG_NUDGE_HOUR_UAE = 9
EMAILABLE = ("issued", "partially_received", "received")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_default_logo: Optional[bytes] = None


# ─────────────────────────────── company logo ───────────────────────────────
def _logo_png(contents: bytes) -> tuple:
    """Any image → RGBA PNG trimmed of white / transparent margins, ≤ 1200px wide."""
    from PIL import Image, ImageChops
    im = Image.open(BytesIO(contents)).convert("RGBA")
    rgb = Image.new("RGB", im.size, (255, 255, 255))
    rgb.paste(im, mask=im.split()[3])
    bbox = ImageChops.difference(rgb, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if bbox:
        im = im.crop(bbox)
    if im.width > 1200:
        im = im.resize((1200, max(1, int(im.height * 1200 / im.width))), Image.LANCZOS)
    out = BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue(), im.width, im.height


def default_logo() -> Optional[bytes]:
    global _default_logo
    if _default_logo is None and os.path.exists(DEFAULT_LOGO):
        with open(DEFAULT_LOGO, "rb") as f:
            _default_logo = f.read()
    return _default_logo


async def logo_for_pdf(settings: dict) -> dict:
    """{bytes, custom} — the uploaded company logo, else the bundled Nishka emblem (drawn with the wordmark text)."""
    logo = settings.get("company_logo") or {}
    if logo.get("path"):
        res = await run_in_threadpool(object_storage.get_object, logo["path"])
        if res:
            return {"bytes": res[0], "custom": True}
    return {"bytes": default_logo(), "custom": False}


@router.post("/settings/logo")
async def upload_logo(request: Request, file: UploadFile = File(...)):
    from routes.procurement import SETTINGS_KEY, _audit, _ctx, _now
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only SuperAdmin can change the company logo")
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed (PNG, JPG or WEBP)")
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(contents) > LOGO_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 2 MB)")
    try:
        png, w, h = await run_in_threadpool(_logo_png, contents)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="Could not read the image. Please try a PNG or JPG.")
    path = f"{object_storage.APP_NAME}/company/logo-{uuid.uuid4().hex}.png"
    stored = await run_in_threadpool(object_storage.put_object, path, png, "image/png")
    if not stored:
        raise HTTPException(status_code=503, detail="File storage is unavailable right now — please try again shortly")
    logo = {"path": stored.get("path") or path, "w": w, "h": h, "size": len(png), "at": _now(), "by": str(actor.get("employee_id") or ""), "name": (file.filename or "")[:80]}
    await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {"company_logo": logo, "updated_at": _now(), "updated_by": actor.get("employee_id")}}, upsert=True)
    await _audit(actor, "settings_updated", "settings", SETTINGS_KEY, note="company_logo")
    return {"success": True, "company_logo": logo}


@router.get("/settings/logo")
async def get_logo(request: Request):
    """The logo printed top-right on every PO PDF (custom upload, else the bundled emblem). Any signed-in user."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    logo = await logo_for_pdf(settings)
    if not logo["bytes"]:
        raise HTTPException(status_code=404, detail="No logo")
    return Response(content=logo["bytes"], media_type="image/png", headers={"Cache-Control": "private, max-age=120", "X-Logo-Source": "custom" if logo["custom"] else "default"})


@router.post("/settings/logo/remove")
async def remove_logo(request: Request):
    from routes.procurement import SETTINGS_KEY, _audit, _ctx, _now
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only SuperAdmin can change the company logo")
    await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {"company_logo": None, "updated_at": _now(), "updated_by": actor.get("employee_id")}}, upsert=True)
    await _audit(actor, "settings_updated", "settings", SETTINGS_KEY, note="company_logo removed")
    return {"success": True}


# ─────────────────────────────── signature readiness ───────────────────────────────
async def signature_status(po: dict) -> dict:
    """Who signs this PO and whether each of the three boxes has an uploaded signature."""
    from routes.procurement import _signers_for
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "approvals": 1, "category_id": 1, "number": 1}) or {}
    rows, missing = [], []
    for s in await _signers_for(po, pr):
        has = bool((s.get("signature") or {}).get("path"))
        row = {"label": s["label"], "employee_id": s.get("employee_id") or "", "name": s.get("name") or "", "has_signature": has, "unmapped": not s.get("employee_id")}
        rows.append(row)
        if not has:
            missing.append(row)
    return {"complete": not missing, "signers": rows, "missing": missing, "total": len(rows), "signed": len(rows) - len(missing),
            "last_nudge": po.get("signature_nudge"), "rule": "Issue to supplier and E-mail to supplier stay blocked until all three signature boxes have an uploaded signature (Profile → Signature)."}


def missing_text(st: dict) -> str:
    return "; ".join(f"{m['label']}: {m['name'] or 'not mapped (set the signer in Settings → Categories)'}" for m in st.get("missing") or [])


def require_signatures(st: dict, action: str) -> None:
    if st.get("complete"):
        return
    raise HTTPException(status_code=400, detail=f"Signatures missing — {missing_text(st)}. The PO can be {action} once every signature is uploaded (Profile → Signature in the app). Use “Remind signers” on the PO to nudge them again.")


async def nudge_missing_signers(po: dict, st: dict, settings: dict, actor: Optional[dict] = None, by: str = "system") -> list:
    """WhatsApp + in-app to every signer whose box is blank, with a one-tap link to Profile → Signature. Returns the dispatch rows."""
    from routes.procurement import _now
    link = f"{alerts._base_url()}/profile"
    sup = (po.get("supplier") or {}).get("name") or "supplier"
    pseudo_pr = {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status")}
    rows = []
    for m in st.get("missing") or []:
        if not m.get("employee_id"):
            continue
        people = await alerts._contacts({"employee_id": m["employee_id"]})
        if not people:
            continue
        head = f"✍️ Signature needed · {po.get('number')} · {sup}"
        lead = (f"Your “{m['label']}” box on the purchase-order PDF is blank — upload your signature once under Profile → Signature in the Nishka One app "
                f"(a photo of your signature on white paper is fine). {po.get('number')} cannot be issued or e-mailed to {sup} until all three signatures are in.")
        wa = f"{head} | {lead} | Upload: {link}"
        html = alerts._html(head, lead, [("Purchase order", po.get("number", "")), ("Supplier", sup), ("Store", po.get("branch", "")), ("Order value", alerts._money(po.get("total"))), ("Your box", m["label"])],
                            "Upload my signature", link, "#7C3AED")
        rows += await alerts._dispatch(kind="po_signature_needed", pr=pseudo_pr, people=people, wa_text=wa, subject=f"[Nishka One] {head} — upload your signature", html=html, settings=settings,
                                       notif_title=head[:80], notif_type="proc_po_signature_needed", stage=po.get("status"), po=po, notif_message=lead)
    if rows:
        now = _now()
        day = (alerts._now() + timedelta(hours=4)).date().isoformat()
        names = ", ".join(r["name"] for r in rows)
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {
            "$set": {"signature_nudge": {"at": now, "day": day, "by": by, "to": [r["employee_id"] for r in rows], "names": names}},
            "$push": {"history": {"at": now, "by": (actor and {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or ""}) or alerts.SYSTEM, "action": "signature_nudge",
                                  "note": f"Signature reminder sent to {names}"}}})
        await db[SIG_NUDGE_LOG].insert_one({"log_id": str(uuid.uuid4()), "po_id": po["po_id"], "number": po.get("number"), "branch": po.get("branch"), "day": day, "at": now, "by": by, "recipients": rows})
    return rows


async def check_and_nudge(po: dict, settings: dict, actor: Optional[dict] = None) -> dict:
    """Right after a PO is created: resolve the signers and nudge the ones without a signature."""
    st = await signature_status(po)
    if not st["complete"]:
        await nudge_missing_signers(po, st, settings, actor, by=str((actor or {}).get("employee_id") or "system"))
    return st


async def run_signature_reminders(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Daily from 09:00 UAE (Mon–Sat): draft POs whose signature boxes are still blank → remind the missing signers, once per PO per day."""
    from routes.procurement import get_settings
    settings = await get_settings()
    now = alerts._now()
    now_uae = now + timedelta(hours=4)
    if not force and (now_uae.weekday() == 6 or now_uae.hour < SIG_NUDGE_HOUR_UAE):
        return {"skipped": True, "reason": "Sunday / before 09:00 UAE", "nudged": 0}
    day = now_uae.date().isoformat()
    results, nudged = [], 0
    async for po in db.proc_purchase_orders.find({"status": "draft"}, {"_id": 0, "history": 0}):
        st = await signature_status(po)
        base = {"po_id": po["po_id"], "number": po.get("number"), "branch": po.get("branch"), "supplier": (po.get("supplier") or {}).get("name"), "missing": st["missing"]}
        if st["complete"]:
            continue
        if not force and (po.get("signature_nudge") or {}).get("day") == day:
            results.append({**base, "skipped": "already reminded today"})
            continue
        if dry_run:
            results.append({**base, "would_notify": [{"employee_id": m["employee_id"], "name": m["name"], "label": m["label"]} for m in st["missing"] if m["employee_id"]]})
            continue
        rows = await nudge_missing_signers(po, st, settings, by=requested_by or "scheduler")
        nudged += 1 if rows else 0
        results.append({**base, "nudged": rows})
    return {"day": day, "checked": len(results), "nudged": nudged, "dry_run": dry_run, "results": results, "ran_at": alerts._iso(now),
            "rule": f"draft POs with blank signature boxes · daily from {SIG_NUDGE_HOUR_UAE:02d}:00 UAE (Mon–Sat) · once per PO per day"}


@router.get("/signature-nudges/status")
async def signature_nudges_status(request: Request):
    await alerts._gate(request)
    last = await db[SIG_NUDGE_LOG].find({}, {"_id": 0}).sort("at", -1).limit(20).to_list(20)
    preview = await run_signature_reminders(force=True, dry_run=True)
    return {"rule": preview["rule"], "pending": [r for r in preview["results"] if "would_notify" in r], "recent": last}


@router.post("/signature-nudges/run-now")
async def signature_nudges_run_now(body: alerts.RunIn, request: Request):
    actor, settings, caps = await alerts._gate(request)
    return await run_signature_reminders(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.post("/purchase-orders/{po_id}/signatures/remind")
async def remind_signers(po_id: str, request: Request):
    """Manual “Remind signers” from the PO page (procurement / admin / the person who raised the PO)."""
    from routes.procurement import _ctx, _get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (caps["procurement"] or caps["admin"] or str((po.get("created_by") or {}).get("employee_id")) == str(actor.get("employee_id"))):
        raise HTTPException(status_code=403, detail="Only procurement or the person who raised this PO can remind the signers")
    st = await signature_status(po)
    if st["complete"]:
        return {"ok": True, "nudged": [], "signatures": st, "message": "All three signatures are already in"}
    rows = await nudge_missing_signers(po, st, settings, actor, by=str(actor.get("employee_id") or ""))
    return {"ok": True, "nudged": rows, "signatures": await signature_status(await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0}) or po),
            "message": f"Reminded {', '.join(r['name'] for r in rows)}" if rows else "Nobody to remind — the missing signer is not mapped (Settings → Categories)"}


# ─────────────────────────────── e-mail the PO to the supplier ───────────────────────────────
class EmailIn(BaseModel):
    to: Optional[str] = None
    note: Optional[str] = None


def _supplier_html(po: dict, settings: dict, actor: dict, note: str, cc_names: List[str]) -> str:
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    lines = "".join(f"<tr><td style='padding:5px 10px;border-bottom:1px solid #eee'>{i}</td><td style='padding:5px 10px;border-bottom:1px solid #eee'>{(l.get('description') or '')}{(' · ' + l['brand']) if l.get('brand') else ''}</td>"
                    f"<td style='padding:5px 10px;border-bottom:1px solid #eee;text-align:right'>{float(l.get('qty') or 0):g} {l.get('unit') or ''}</td><td style='padding:5px 10px;border-bottom:1px solid #eee;text-align:right'>{alerts._money(l.get('total'))}</td></tr>"
                    for i, l in enumerate(po.get("lines") or [], 1))
    extra = f"<p style='margin:0 0 14px;font-size:14px;color:#374151;white-space:pre-line'>{note.strip()}</p>" if (note or "").strip() else ""
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:620px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#D83A5D;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">{co} · Purchase order</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">Purchase Order {po.get('number')}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151">Dear {(po.get('supplier') or {}).get('contact_person') or (po.get('supplier') or {}).get('name') or 'Supplier'},<br/>
      please find attached our purchase order <b>{po.get('number')}</b> (PDF). Kindly confirm receipt and the delivery date{(' — expected on ' + alerts._ddmmyyyy(po.get('expected_delivery'))) if po.get('expected_delivery') else ''}.</p>
      {extra}
      <table style="border-collapse:collapse;width:100%;font-size:13px"><tr style="background:#F3F4F6"><th style="padding:6px 10px;text-align:left">#</th><th style="padding:6px 10px;text-align:left">Item</th><th style="padding:6px 10px;text-align:right">Qty</th><th style="padding:6px 10px;text-align:right">Amount</th></tr>{lines}
      <tr><td colspan="3" style="padding:8px 10px;text-align:right;font-weight:700">Total incl. VAT</td><td style="padding:8px 10px;text-align:right;font-weight:700">{alerts._money(po.get('total'))}</td></tr></table>
      <p style="margin:16px 0 0;font-size:13px;color:#374151">Deliver to: <b>{po.get('branch')}</b> · Payment terms: {po.get('payment_terms') or '—'}</p>
      <p style="margin:14px 0 0;font-size:13px;color:#374151">Regards,<br/><b>{actor.get('name') or 'Procurement'}</b><br/>{co}</p>
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">Sent from Nishka One Procurement{(' · copied to ' + ', '.join(cc_names)) if cc_names else ''}. Please reply to the sender for any clarification.</p>
    </div></div></body></html>"""


@router.post("/purchase-orders/{po_id}/email-supplier")
async def email_po_to_supplier(po_id: str, body: EmailIn, request: Request):
    """One tap: the PO PDF goes to the supplier's e-mail; the sender and the category's PO owners / Procurement team are copied."""
    from helpers.po_pdf import build_po_pdf
    from routes.email_service import send_email_with_attachments
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who, get_po, po_pdf_context
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (caps["procurement"] or caps["admin"] or str((po.get("created_by") or {}).get("employee_id")) == str(actor.get("employee_id"))):
        raise HTTPException(status_code=403, detail="Only procurement or the person who raised this PO can e-mail it to the supplier")
    if po["status"] == "draft":
        raise HTTPException(status_code=400, detail="Issue the purchase order first — only issued POs are sent to the supplier")
    if po["status"] not in EMAILABLE:
        raise HTTPException(status_code=400, detail=f"A {po['status']} purchase order cannot be e-mailed to the supplier")
    st = await signature_status(po)
    require_signatures(st, "e-mailed")
    sup_live = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "email": 1, "name": 1}) or {}
    to = (body.to or "").strip() or str((po.get("supplier") or {}).get("email") or sup_live.get("email") or "").strip()
    if not to:
        raise HTTPException(status_code=400, detail="This supplier has no e-mail address — add it on the supplier card, or type one in the box")
    if not EMAIL_RE.match(to):
        raise HTTPException(status_code=400, detail=f"“{to}” is not a valid e-mail address")
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1, "number": 1, "branch": 1}) or {}
    sender = await alerts._contacts({"employee_id": str(actor.get("employee_id") or "")}, active_only=False)
    cc_people = list({p["employee_id"]: p for p in (sender + await alerts.po_team(pr, settings))}.values())
    cc = list(dict.fromkeys(p["email"] for p in cc_people if p.get("email") and p["email"].lower() != to.lower()))
    cc_names = [alerts._first(p.get("name")) for p in cc_people if p.get("email") and p["email"].lower() != to.lower()]
    pdf = build_po_pdf(await po_pdf_context(po, settings))
    subject = f"Purchase Order {po['number']} — {settings.get('company_name') or 'Nishka Jewellery LLC'}"
    try:
        res = await send_email_with_attachments([to], subject, _supplier_html(po, settings, actor, body.note or "", cc_names), [(f"{po['number']}.pdf", pdf, "application/pdf")], cc=cc)
    except Exception as e:  # noqa: BLE001
        res = {"success": False, "error": str(e)}
    status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else "failed"
    if status == "failed":
        raise HTTPException(status_code=502, detail=f"E-mail could not be sent: {res.get('error') or 'unknown error'}")
    rec = {"at": _now(), "by": _who(actor), "to": to, "cc": cc, "cc_names": cc_names, "status": status, "version": int(po.get("version") or 0), "note": (body.note or "").strip()[:500], "size": len(pdf)}
    note = f"PDF v{rec['version']} e-mailed to {to}" + (f" (cc {', '.join(cc_names)})" if cc_names else "") + (" — suppressed on preview (Safety Mode)" if status == "suppressed" else "")
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"supplier_emails": rec, "history": _hist(actor, "emailed_supplier", note)},
                                                                 "$set": {"emailed_at": rec["at"], "emailed_to": to, "emailed_status": status, "updated_at": _now()}})
    await _audit(actor, "po_emailed", "purchase_order", po_id, po["number"], f"{to} · {status}", po.get("branch", ""))
    return {"ok": True, "status": status, "to": to, "cc": cc, "cc_names": cc_names, "record": rec, "po": await get_po(po_id, request)}


# ─────────────────────────────── supplier detail + PO history ───────────────────────────────
@router.get("/suppliers/{supplier_id}")
async def supplier_detail(supplier_id: str, request: Request):
    from routes.procurement import _branch_filter, _ctx, _r2, _receive_pct, _supplier_scorecard
    actor, settings, caps = await _ctx(request)
    sup = await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")
    scope = _branch_filter(actor, caps)
    lead = alerts.lead_days(settings)
    rows = []
    async for po in db.proc_purchase_orders.find({**scope, "supplier_id": supplier_id}, {"_id": 0, "history": 0}).sort("created_at", -1):
        mails = po.get("supplier_emails") or []
        last = mails[-1] if mails else None
        rows.append({"po_id": po["po_id"], "number": po.get("number"), "pr_id": po.get("pr_id"), "pr_number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status"),
                     "date": po.get("issued_at") or po.get("created_at"), "created_at": po.get("created_at"), "issued_at": po.get("issued_at"), "total": po.get("total"), "currency": po.get("currency") or "AED",
                     "version": int(po.get("version") or 0), "received_pct": _receive_pct(po), "expected_delivery": po.get("expected_delivery"), "delivery": alerts.delivery_state(po, lead=lead),
                     "emailed": {"at": last["at"], "to": last.get("to"), "status": last.get("status"), "by": (last.get("by") or {}).get("name"), "version": last.get("version")} if last else None,
                     "email_count": len(mails), "lines_brief": alerts._po_lines_brief(po), "requested_by": (po.get("requested_by") or {}).get("name"), "line_count": len(po.get("lines") or [])})
    card = await _supplier_scorecard(scope, settings)
    sc = next((s for s in card["suppliers"] if s["supplier_id"] == supplier_id), None) or {}
    counted = [r for r in rows if r["status"] not in ("draft", "cancelled")]
    summary = {"po_count": len(counted), "open": sum(1 for r in rows if r["status"] in ("issued", "partially_received")), "spend": _r2(sum(float(r.get("total") or 0) for r in counted)),
               "last_po_at": rows[0]["date"] if rows else None, "emailed": sum(1 for r in rows if r.get("emailed")), "overdue": sum(1 for r in rows if (r["delivery"].get("days_to_due") or 0) < 0)}
    return {"supplier": sup, "purchase_orders": rows, "scorecard": {k: sc.get(k) for k in ("on_time_pct", "avg_days_late", "price_variance_pct", "grade", "rated_deliveries", "invoice_count", "mismatch_count", "overdue_open")},
            "tolerance_pct": card["tolerance_pct"], "legend": card["legend"], "summary": summary}
