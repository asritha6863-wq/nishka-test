"""pt.436 — Delivery note signature + proof of delivery.
The receiver signs on the phone / screen when goods are received (optional). The strokes become a PNG, a stamped
"Goods received · signed delivery note" PDF is built (lines + the photographed note + RECEIVED stamp with the signature),
kept on the GRN and the request, and sent to the supplier (WhatsApp + e-mail) as proof of delivery via a tokenised link."""
import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from database import db
from helpers import object_storage
from helpers.grn_proof_pdf import build_grn_proof_pdf
from routes import procurement_alerts as alerts
from routes import procurement_catalog as catalog
from routes import procurement_po_docs as po_docs

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["Procurement · delivery proof"])

PROOF_TOKENS = "proc_grn_proof_tokens"
PROOF_TTL = timedelta(days=90)
IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}


class SignIn(BaseModel):
    strokes: list
    width: float
    height: float
    signer_name: Optional[str] = ""
    send_proof: Optional[bool] = None  # None → settings.grn_proof_to_supplier


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), raw.encode(), hashlib.sha256).hexdigest()


def _digits_phone(p: str) -> str:
    d = re.sub(r"\D", "", str(p or ""))
    if d.startswith("00"):
        d = d[2:]
    if len(d) in (9, 10) and d.startswith("0"):
        d = "971" + d[1:]
    elif len(d) == 9 and d[0] == "5":
        d = "971" + d
    return d if len(d) >= 11 else ""


def _uae_date(iso: Optional[str]) -> str:
    return alerts._ddmmyyyy(iso) if iso else "—"


def _uae_stamp(iso: Optional[str]) -> str:
    dt = alerts._parse(iso) if iso else None
    if not dt:
        return "—"
    dt = dt.astimezone(timezone.utc) + timedelta(hours=4)
    return dt.strftime("%d/%m/%Y %H:%M") + " UAE"


async def _note_images(grn: dict) -> list:
    f = grn.get("delivery_note_file") or {}
    if not f.get("file_id"):
        return []
    doc = await db[catalog.FILES].find_one({"file_id": f["file_id"], "deleted": {"$ne": True}}, {"_id": 0})
    if not doc:
        return []
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"])
    if not res:
        return []
    data = res[0]
    ext = (doc["name"].rsplit(".", 1)[-1].lower() if "." in doc["name"] else "")
    try:
        from routes.procurement_quotescan import _to_png_pages
        pages = await run_in_threadpool(_to_png_pages, data, ext if ext in IMAGE_EXT | {"pdf", "heic", "heif"} else "jpg")
        return pages[:3]
    except Exception as e:  # noqa: BLE001
        logger.warning("[grn-proof] delivery note could not be rendered: %s", e)
        return []


async def _proof_ctx(grn: dict, po: dict, settings: dict, signature_png: Optional[bytes]) -> dict:
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "address": 1, "address2": 1}) or {}
    by_line = {l["line_id"]: l for l in po.get("lines") or []}
    lines, short = [], []
    for l in grn.get("lines") or []:
        pl = by_line.get(l.get("line_id")) or {}
        lines.append({"description": l.get("description") or pl.get("description"), "model": pl.get("model") or "", "unit": l.get("unit") or pl.get("unit") or "",
                      "ordered_qty": pl.get("qty"), "received_qty": l.get("received_qty"), "rejected_qty": l.get("rejected_qty"), "remarks": l.get("remarks") or ""})
    for pl in po.get("lines") or []:
        remaining = float(pl.get("qty") or 0) - float(pl.get("received_qty") or 0)
        if remaining > 1e-9:
            short.append(f"{pl.get('description')} — {remaining:g} {pl.get('unit') or ''} still to come".strip())
    sig = grn.get("signature") or {}
    return {"company_name": settings.get("company_name") or "Nishka Jewellery LLC", "company_address": settings.get("company_address") or "", "branch": po.get("branch"),
            "company_trn": settings.get("company_trn") or "", "company_trade_licence": settings.get("company_trade_licence") or "",   # pt.553
            "po_number": po.get("number"), "grn_number": grn.get("number"), "supplier_name": (po.get("supplier") or {}).get("name"),
            "supplier_address": " · ".join(x for x in (sup.get("address"), sup.get("address2")) if x), "delivery_note_no": grn.get("delivery_note_no") or "",
            "received_on": _uae_date(grn.get("received_at")), "received_by": (grn.get("received_by") or {}).get("name") or "",
            "signer_name": sig.get("name") or (grn.get("received_by") or {}).get("name") or "", "signer_id": sig.get("employee_id") or "", "signed_at": _uae_stamp(sig.get("at")),
            "signature_png": signature_png, "notes": grn.get("notes") or "", "lines": lines, "short_lines": short, "note_images": await _note_images(grn),
            "seal": po_docs.company_seal()}   # pt.552 — company seal on every goods receipt


async def _signature_bytes(grn: dict) -> Optional[bytes]:
    fid = (grn.get("signature") or {}).get("file_id")
    if not fid:
        return None
    doc = await db[catalog.FILES].find_one({"file_id": fid}, {"_id": 0, "storage_path": 1})
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"]) if doc else None
    return res[0] if res else None


async def mint_proof_link(grn: dict) -> str:
    raw = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    await db[PROOF_TOKENS].insert_one({"token_hash": _hash(raw), "grn_id": grn["grn_id"], "number": grn.get("number"), "created_at": now, "expires_at": now + PROOF_TTL})
    return f"{alerts._base_url()}/api/procurement/grn-proof/{raw}.pdf"  # pt.474 — .pdf suffix: Nexus validates document links by extension


async def sign_grn(grn: dict, po: dict, actor: dict, body: SignIn, settings: dict) -> dict:
    """Strokes → PNG → stamped proof PDF; both stored; GRN + request updated; proof sent to the supplier (background) when wanted."""
    from routes.procurement import _audit, _hist, _now, _who
    from routes.users import _render_strokes
    strokes = [s for s in (body.strokes or []) if isinstance(s, list) and s]
    if not strokes or sum(len(s) for s in strokes) < 6:
        raise HTTPException(status_code=400, detail="Please sign on the pad before saving")
    if not (50 <= body.width <= 4000 and 30 <= body.height <= 4000) or sum(len(s) for s in strokes) > 20000:
        raise HTTPException(status_code=400, detail="Signature pad size is not valid")
    png = await run_in_threadpool(_render_strokes, strokes, body.width, body.height)
    now = _now()
    signer = (body.signer_name or "").strip() or actor.get("name") or actor.get("display_name") or ""
    sig_doc = await catalog.store_bytes(png, f"{grn['number']}-signature.png", "image/png", actor, po.get("pr_id"), ext="png", kind="grn_signature")
    grn["signature"] = {"name": signer, "employee_id": str(actor.get("employee_id") or ""), "at": now, "file_id": sig_doc["file_id"]}
    pdf = await run_in_threadpool(build_grn_proof_pdf, await _proof_ctx(grn, po, settings, png))
    proof_doc = await catalog.store_bytes(pdf, f"{grn['number']}-signed-delivery-note.pdf", "application/pdf", actor, po.get("pr_id"), ext="pdf", kind="delivery_proof")
    grn["proof_file"] = catalog.public_file(proof_doc)
    await db.proc_grns.update_one({"grn_id": grn["grn_id"]}, {"$set": {"signature": grn["signature"], "proof_file": grn["proof_file"], "updated_at": now}})
    if po.get("pr_id"):
        att = {**catalog.public_file(proof_doc), "kind": "delivery_proof", "by": _who(actor), "at": now, "source": "grn", "grn_number": grn["number"]}
        await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$push": {"attachments": att, "history": _hist(actor, "attachment_added", f"Signed delivery note · {grn['number']}")}, "$set": {"updated_at": now}})
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "grn_signed", f"{grn['number']} signed by {signer}")}, "$set": {"updated_at": now}})
    await _audit(actor, "grn_signed", "purchase_order", po["po_id"], po.get("number", ""), f"{grn['number']} · {signer}", po.get("branch", ""))
    want = settings.get("grn_proof_to_supplier", True) if body.send_proof is None else bool(body.send_proof)
    if want:
        alerts.kick(send_proof(grn, po, settings, actor))
        grn["proof_sent"] = {"status": "sending", "at": now}
    return grn


async def send_proof(grn: dict, po: dict, settings: dict, actor: Optional[dict] = None) -> dict:
    """Proof of delivery to the supplier: WhatsApp (doc template when configured, else text + link) and e-mail with the PDF attached."""
    from routes.email_service import send_email_with_attachments
    from routes.procurement import _audit, _hist, _now
    from routes.whatsapp_service import send_whatsapp_text
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "phone": 1, "email": 1, "name": 1}) or {}
    phone = _digits_phone((po.get("supplier") or {}).get("phone") or sup.get("phone") or "")
    mails = po.get("supplier_emails") or []
    email = str((mails[-1].get("to") if mails else "") or (po.get("supplier") or {}).get("email") or sup.get("email") or "").strip()
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    units = sum(float(l.get("received_qty") or 0) for l in grn.get("lines") or [])
    link = await mint_proof_link(grn)
    text = (f"✅ {co} — goods received against your PO {po.get('number')}" + (f" (delivery note {grn['delivery_note_no']})" if grn.get("delivery_note_no") else "")
            + f" at {po.get('branch')} on {_uae_date(grn.get('received_at'))}: {units:g} unit(s) on {len(grn.get('lines') or [])} line(s), signed by {(grn.get('signature') or {}).get('name') or (grn.get('received_by') or {}).get('name')}."
            f" Signed delivery note: {link}")
    out = {"at": _now(), "to_phone": phone or None, "to_email": email or None, "whatsapp": "no phone", "email": "no e-mail", "link": link}
    if phone:
        try:
            cfg = None
            try:
                from routes.whatsapp_engati import get_engati_config, send_engati_document
                cfg = await get_engati_config()
                tmpl = (cfg or {}).get("report_template_name")
                if cfg and tmpl:
                    r = await send_engati_document(phone, link, f"{grn['number']}.pdf", text, template_name=tmpl, config=cfg)
                else:
                    r = await send_whatsapp_text(phone, text, context={"module": "routes.procurement_grnproof", "kind": "delivery_proof", "po_id": po["po_id"]})
            except Exception:  # noqa: BLE001
                r = await send_whatsapp_text(phone, text, context={"module": "routes.procurement_grnproof", "kind": "delivery_proof", "po_id": po["po_id"]})
            out["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            out["whatsapp"] = f"failed: {e}"
    if email:
        try:
            pdf_doc = await db[catalog.FILES].find_one({"file_id": (grn.get("proof_file") or {}).get("file_id")}, {"_id": 0, "storage_path": 1})
            res = await run_in_threadpool(object_storage.get_object, pdf_doc["storage_path"]) if pdf_doc else None
            atts = [(f"{grn['number']}-signed-delivery-note.pdf", res[0], "application/pdf")] if res else []
            html = alerts._html(f"Goods received · {po.get('number')}", text.replace("✅ ", ""),
                                [("Purchase order", po.get("number", "")), ("Delivery note", grn.get("delivery_note_no") or "—"), ("Store", po.get("branch", "")),
                                 ("Received on", _uae_date(grn.get("received_at"))), ("Units received", f"{units:g}"), ("Signed by", (grn.get("signature") or {}).get("name") or "—")],
                                "Open the signed delivery note", link, "#0F766E")
            r = await send_email_with_attachments([email], f"Proof of delivery — PO {po.get('number')} received at {po.get('branch')} — {co}", html, atts)
            out["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or 'unknown'}"
        except Exception as e:  # noqa: BLE001
            out["email"] = f"failed: {e}"
    out["status"] = "sent" if "sent" in (out["whatsapp"], out["email"]) else "suppressed" if "suppressed" in (out["whatsapp"], out["email"]) else "not_sent"
    await db.proc_grns.update_one({"grn_id": grn["grn_id"]}, {"$set": {"proof_sent": out}, "$push": {"proof_sends": out}})
    note = f"Proof of delivery {grn['number']} → supplier: WhatsApp {out['whatsapp']} · e-mail {out['email']}"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor or alerts.SYSTEM, "grn_proof_sent", note)}})
    await _audit(actor or alerts.SYSTEM, "grn_proof_sent", "purchase_order", po["po_id"], po.get("number", ""), note, po.get("branch", ""))
    return out


async def _grn_and_po(grn_id: str, request: Request):
    from routes.procurement import _ctx, _get_po
    actor, settings, caps = await _ctx(request)
    grn = await db.proc_grns.find_one({"grn_id": grn_id}, {"_id": 0})
    if not grn:
        raise HTTPException(status_code=404, detail="Goods receipt not found")
    po = await _get_po(grn["po_id"], actor, caps)
    return actor, settings, caps, grn, po


@router.post("/grns/{grn_id}/sign")
async def sign_grn_route(grn_id: str, body: SignIn, request: Request):
    """Sign (or re-sign) a posted goods receipt — the store manager / procurement / admin."""
    actor, settings, caps, grn, po = await _grn_and_po(grn_id, request)
    if not (caps["procurement"] or caps["manager"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the store manager or procurement can sign a goods receipt")
    return await sign_grn(grn, po, actor, body, settings)


@router.get("/grns/{grn_id}/proof")
async def grn_proof_pdf(grn_id: str, request: Request, download: int = 0):
    """The stamped sheet (signed or not) for people inside the company."""
    actor, settings, caps, grn, po = await _grn_and_po(grn_id, request)
    pdf = await run_in_threadpool(build_grn_proof_pdf, await _proof_ctx(grn, po, settings, await _signature_bytes(grn)))
    disp = "attachment" if download else "inline"
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'{disp}; filename="{grn["number"]}-delivery-note.pdf"', "Cache-Control": "private, no-store"})


@router.post("/grns/{grn_id}/proof/send")
async def grn_proof_send(grn_id: str, request: Request):
    """(Re)send the signed delivery note to the supplier now."""
    actor, settings, caps, grn, po = await _grn_and_po(grn_id, request)
    if not (caps["procurement"] or caps["manager"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the store manager or procurement can send the proof of delivery")
    if not grn.get("signature"):
        raise HTTPException(status_code=400, detail="Sign the goods receipt first — the supplier gets the signed note")
    out = await send_proof(grn, po, settings, actor)
    msgs = []
    if out["to_phone"]:
        msgs.append(f"WhatsApp {out['whatsapp']}")
    if out["to_email"]:
        msgs.append(f"e-mail {out['email']}")
    if not msgs:
        raise HTTPException(status_code=400, detail="This supplier has neither a phone number nor an e-mail on the supplier card")
    return {"ok": out["status"] != "not_sent", "sent": out, "message": "Proof of delivery → supplier: " + " · ".join(msgs) + (" (suppressed on preview)" if out["status"] == "suppressed" else "")}


@router.api_route("/grn-proof/{token}", methods=["GET", "HEAD"])
async def public_grn_proof(token: str):
    """Tokenised link the supplier received — streams the signed delivery note (90 days)."""
    token = token[:-4] if token.lower().endswith(".pdf") else token
    rec = await db[PROOF_TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        return HTMLResponse("<h3 style='font-family:sans-serif'>This link is not valid.</h3>", status_code=404)
    exp = rec["expires_at"] if rec["expires_at"].tzinfo else rec["expires_at"].replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        return HTMLResponse("<h3 style='font-family:sans-serif'>This link has expired — please contact Nishka Procurement.</h3>", status_code=410)
    grn = await db.proc_grns.find_one({"grn_id": rec["grn_id"]}, {"_id": 0})
    if not grn:
        return HTMLResponse("<h3 style='font-family:sans-serif'>Goods receipt not found.</h3>", status_code=404)
    doc = await db[catalog.FILES].find_one({"file_id": (grn.get("proof_file") or {}).get("file_id"), "deleted": {"$ne": True}}, {"_id": 0, "storage_path": 1})
    res = await run_in_threadpool(object_storage.get_object, doc["storage_path"]) if doc else None
    if not res:
        from routes.procurement import get_settings
        po = await db.proc_purchase_orders.find_one({"po_id": grn["po_id"]}, {"_id": 0, "history": 0}) or {}
        pdf = await run_in_threadpool(build_grn_proof_pdf, await _proof_ctx(grn, po, await get_settings(), await _signature_bytes(grn)))
    else:
        pdf = res[0]
    await db[PROOF_TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"opened_at": datetime.now(timezone.utc)}, "$inc": {"opens": 1}})
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{grn["number"]}-signed-delivery-note.pdf"', "Cache-Control": "no-store", "X-Robots-Tag": "noindex"})
