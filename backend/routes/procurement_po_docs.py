"""pt.343 — PO document extras: company logo on the PDF (Settings upload), signature readiness (nudges + blocking Issue / E-mail),
one-tap "E-mail PO to supplier" with the PDF attached, supplier detail with purchase-order history."""
from helpers.resp_cache import cached  # pt.571
import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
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
SIG_NUDGE_HOUR_UAE = 10   # pt.569 — owner rule: morning reminders at 10:00 UAE, Mon–Sat
EMAILABLE = ("issued", "partially_received", "received", "billed")   # pt.563 — bill POs go to the supplier for acceptance too
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def split_emails(*vals) -> list:
    """pt.568 — 'a@x.com, b@y.com; c@z.com' → ['a@x.com', 'b@y.com', 'c@z.com'] (order kept, duplicates dropped, case-insensitive)."""
    out, seen = [], set()
    for v in vals:
        for a in re.split(r"[,;\s]+", str(v or "")):
            a = a.strip().strip("<>")
            if a and a.lower() not in seen:
                seen.add(a.lower())
                out.append(a)
    return out


def bad_emails(addrs: list) -> list:
    return [a for a in addrs if not EMAIL_RE.match(a)]


async def supplier_to(po: dict) -> list:
    """Where supplier mail for this PO goes: the supplier card first (edited after the scan → the new address wins), then the PO's own copy,
    then the address it was last mailed to."""
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "email": 1}) if po.get("supplier_id") else None
    mails = po.get("supplier_emails") or []
    for src in ((sup or {}).get("email"), (po.get("supplier") or {}).get("email"), mails[-1].get("to") if mails else ""):
        got = [a for a in split_emails(src) if EMAIL_RE.match(a)]
        if got:
            return got
    return []


async def supplier_contacts(po: dict) -> dict:
    """pt.598 — the e-mail, mobile and WhatsApp a PO needs before it is issued (supplier card first, then the PO's own copy)."""
    from routes.procurement_grnproof import _digits_phone
    s = (await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "email": 1, "phone": 1, "whatsapp": 1}) if po.get("supplier_id") else None) or {}
    c = po.get("supplier") or {}
    email = ", ".join(a for a in split_emails(s.get("email") or c.get("email")) if EMAIL_RE.match(a))
    phone, wa = (s.get("phone") or c.get("phone") or "").strip(), (s.get("whatsapp") or c.get("whatsapp") or "").strip()
    missing = [k for k, v in (("e-mail", email), ("mobile number", _digits_phone(phone)), ("WhatsApp number", _digits_phone(wa))) if not v]
    return {"email": email, "phone": phone, "whatsapp": wa, "missing": missing}


def require_contacts(c: dict) -> None:
    if c["missing"]:
        raise HTTPException(status_code=400, detail=f"Add the supplier's {' and '.join(c['missing'])} before issuing — the PO goes to the supplier by e-mail and WhatsApp")


class ContactsIn(BaseModel):
    email: str = ""
    phone: str = ""
    whatsapp: str = ""


def clean_contacts(body: ContactsIn, require_all: bool) -> dict:
    """pt.598/599 — e-mail(s) + mobile + WhatsApp checked the same way everywhere; blanks allowed only when `require_all` is off."""
    from routes.procurement_grnproof import _digits_phone
    tos = split_emails(body.email)
    if bad_emails(tos):
        raise HTTPException(status_code=400, detail=f"“{bad_emails(tos)[0]}” is not a valid e-mail address")
    if require_all and not tos:
        raise HTTPException(status_code=400, detail="Type the supplier's e-mail")
    for label, v in (("mobile number", body.phone), ("WhatsApp number", body.whatsapp)):
        if (require_all or (v or "").strip()) and not _digits_phone(v):
            raise HTTPException(status_code=400, detail=f"Type the supplier's {label} with the country code (e.g. +971 50 123 4567)")
    return {"email": ", ".join(tos), "phone": (body.phone or "").strip(), "whatsapp": (body.whatsapp or "").strip()}


def card_missing(s: dict) -> list:
    from routes.procurement_grnproof import _digits_phone
    return [k for k, ok in (("e-mail", any(EMAIL_RE.match(a) for a in split_emails(s.get("email")))), ("mobile", bool(_digits_phone(s.get("phone") or ""))),
                            ("WhatsApp", bool(_digits_phone(s.get("whatsapp") or "")))) if not ok]


_OPEN_PO = ["draft", "issued", "partially_received", "received", "billed"]


@router.get("/supplier-contacts/missing")
async def suppliers_missing_contacts(request: Request):
    """pt.599 — active suppliers without an e-mail, mobile or WhatsApp (a PO cannot be issued to them); most used first."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    sups = await db.proc_suppliers.find({"is_active": {"$ne": False}}, {"_id": 0, "supplier_id": 1, "name": 1, "code": 1, "email": 1, "phone": 1, "whatsapp": 1, "contact_person": 1, "categories": 1}).to_list(3000)
    stats = {a["_id"]: a async for a in db.proc_purchase_orders.aggregate([
        {"$match": {"status": {"$ne": "cancelled"}}},
        {"$group": {"_id": "$supplier_id", "po_count": {"$sum": 1}, "last_po_at": {"$max": "$created_at"},
                    "open_pos": {"$sum": {"$cond": [{"$in": ["$status", _OPEN_PO]}, 1, 0]}}}}])}
    rows = []
    for s in sups:
        miss = card_missing(s)
        if miss:
            st = stats.get(s["supplier_id"]) or {}
            rows.append({**s, "missing": miss, "po_count": st.get("po_count", 0), "open_pos": st.get("open_pos", 0), "last_po_at": st.get("last_po_at")})
    rows.sort(key=lambda r: (-r["open_pos"], -r["po_count"], (r.get("name") or "").lower()))
    by = {k: sum(1 for r in rows if k in r["missing"]) for k in ("e-mail", "mobile", "WhatsApp")}
    return {"active": len(sups), "missing": len(rows), "by_missing": by, "with_open_pos": sum(1 for r in rows if r["open_pos"]),
            "can_edit": bool(caps.get("supplier_editor")), "suppliers": rows}


@router.post("/supplier-contacts/whatsapp-from-mobile")
async def whatsapp_from_mobile(request: Request):
    """pt.599 — most suppliers' WhatsApp is their mobile: copy it for every active supplier that has a valid mobile and no WhatsApp yet."""
    from routes.procurement import _audit, _ctx, _now, _who
    from routes.procurement_grnproof import _digits_phone
    actor, settings, caps = await _ctx(request)
    if not caps.get("supplier_editor"):
        raise HTTPException(status_code=403, detail="Only procurement (or the people named under 'Can add / edit suppliers') can edit suppliers")
    n = 0
    async for s in db.proc_suppliers.find({"is_active": {"$ne": False}, "whatsapp": {"$in": [None, ""]}, "phone": {"$nin": [None, ""]}}, {"_id": 0, "supplier_id": 1, "phone": 1}):
        if _digits_phone(s["phone"]):
            await db.proc_suppliers.update_one({"supplier_id": s["supplier_id"]}, {"$set": {"whatsapp": s["phone"].strip(), "updated_at": _now(), "updated_by": _who(actor)}})
            await db.proc_purchase_orders.update_many({"supplier_id": s["supplier_id"], "status": {"$in": _OPEN_PO}, "supplier.whatsapp": {"$in": [None, ""]}},
                                                      {"$set": {"supplier.whatsapp": s["phone"].strip()}})
            n += 1
    if n:
        await _audit(actor, "supplier_updated", "supplier", "bulk", "", f"WhatsApp copied from the mobile for {n} suppliers")
    return {"ok": True, "updated": n}


@router.put("/supplier-contacts/{supplier_id}")
async def save_supplier_contacts(supplier_id: str, body: ContactsIn, request: Request):
    """pt.599 — fill a supplier's e-mail / mobile / WhatsApp from the contact check; open POs get the new details too."""
    from routes.procurement import _audit, _ctx, _hist, _now, _who
    actor, settings, caps = await _ctx(request)
    if not caps.get("supplier_editor"):
        raise HTTPException(status_code=403, detail="Only procurement (or the people named under 'Can add / edit suppliers') can edit suppliers")
    sup = await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")
    new = clean_contacts(body, require_all=False)
    diff = {k: v for k, v in new.items() if v and v != (sup.get(k) or "")}
    if not diff:
        raise HTTPException(status_code=400, detail="Nothing new to save — type the missing e-mail, mobile or WhatsApp")
    await db.proc_suppliers.update_one({"supplier_id": supplier_id}, {"$set": {**diff, "updated_at": _now(), "updated_by": _who(actor)}})
    note = "Supplier contacts filled from the contact check — " + " · ".join(f"{k} {sup.get(k) or '—'} → {v}" for k, v in diff.items())
    r = await db.proc_purchase_orders.update_many({"supplier_id": supplier_id, "status": {"$in": _OPEN_PO}},
                                                  {"$set": {**{f"supplier.{k}": v for k, v in diff.items()}, "updated_at": _now()}, "$push": {"history": _hist(actor, "supplier_contacts", note)}})
    await _audit(actor, "supplier_updated", "supplier", supplier_id, sup.get("code", ""), note)
    out = await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0, "supplier_id": 1, "name": 1, "code": 1, "email": 1, "phone": 1, "whatsapp": 1})
    return {"ok": True, "supplier": {**out, "missing": card_missing(out)}, "open_pos_updated": r.modified_count}


@router.put("/purchase-orders/{po_id}/supplier-contacts")
async def set_supplier_contacts(po_id: str, body: ContactsIn, request: Request):
    """pt.598 — fix the supplier's e-mail / mobile / WhatsApp from the PO (issue window, failed-e-mail banner); saved on the supplier card too."""
    from routes.procurement import _ctx, _get_po, _hist, _now, can_manage_po, get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not await can_manage_po(po, actor, caps):
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can change the supplier's contacts")
    new = clean_contacts(body, require_all=True)
    old = await supplier_contacts(po)
    diff = [f"{k} {old[k] or '—'} → {v}" for k, v in new.items() if v != old[k]]
    if not diff:
        return {"ok": True, "changed": False, "po": await get_po(po_id, request)}
    if po.get("supplier_id"):
        await db.proc_suppliers.update_one({"supplier_id": po["supplier_id"]}, {"$set": {**new, "updated_at": _now()}})
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {f"supplier.{k}": v for k, v in new.items()} | {"updated_at": _now()},
                                                                 "$push": {"history": _hist(actor, "supplier_contacts", "Supplier contacts updated — " + " · ".join(diff))}})
    return {"ok": True, "changed": True, "po": await get_po(po_id, request)}


async def flag_email_problem(po: dict, kind: str, to: str, reason: str, at: Optional[str] = None, actor: Optional[dict] = None, notify: bool = True) -> dict:
    """pt.598 — a supplier e-mail that failed to send or bounced back (read from the Nishka One inbox) is pinned on the PO until a send works."""
    from routes.procurement import _hist, _now
    prob = {"kind": kind, "to": to, "reason": reason.strip().rstrip(". ")[:300] or "unknown error", "at": at or _now().isoformat()}
    verb = "bounced back" if kind == "bounced" else "could not be sent"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"email_problem": prob},
                                                                       "$push": {"history": _hist(actor or BILL_SENDER, "email_failed", f"E-mail to {to} {verb}: {prob['reason']}")}})
    if notify:
        alerts.kick(_tell_email_problem(po, prob, verb))
    return prob


async def _tell_email_problem(po: dict, prob: dict, verb: str) -> None:
    from routes.ticket_escalation import _ping
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1, "requested_by": 1}) or {}
    mails = po.get("supplier_emails") or []
    ids = [str(((mails[-1].get("by") or {}) if mails else {}).get("employee_id") or ""), str((pr.get("requested_by") or {}).get("employee_id") or "")]
    ids += [p["employee_id"] for p in await alerts.po_team(pr, {})]
    sup = (po.get("supplier") or {}).get("name") or "the supplier"
    title = f"{po['number']} — supplier e-mail {verb}"
    msg = f"The e-mail of {po['number']} to {prob['to']} ({sup}) {verb}: {prob['reason']}. Open the PO, fix the supplier's e-mail and send it again."
    wa = f"*{po['number']} — e-mail to the supplier {verb}*\n{sup}\nTo: {prob['to']}\nReason: {prob['reason']}\n\nOpen the PO in Nishka One → Fix e-mail → Send again."
    for eid in dict.fromkeys(i for i in ids if i and i != "system"):
        try:
            await _ping(eid, title, msg, wa, "po_email_problem", po["po_id"], reference_type="purchase_order")
        except Exception as e:  # noqa: BLE001
            logger.warning("[po-mail] problem alert to %s failed: %s", eid, e)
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


_seal: dict = {}


def company_seal() -> Optional[bytes]:
    """pt.552 — the round company seal (transparent PNG) stamped over the PO signature boxes."""
    if "b" not in _seal:
        path = os.path.join(os.path.dirname(DEFAULT_LOGO), "company_seal.png")
        _seal["b"] = open(path, "rb").read() if os.path.exists(path) else None
    return _seal["b"]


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


# ─────────────────────────────── pt.346 — one-tap sign links · on-behalf log · status board ───────────────────────────────
SIGN_TOKENS = "proc_sign_tokens"
SIGN_TOKEN_DAYS = 7
SIGN_FOR_OTHERS_IDS = ("007", "110")


async def make_sign_token(employee_id: str, po: dict, label: str) -> str:
    """Tokenised link for a WhatsApp / e-mail reminder: tells the app WHO is signing and WHICH PO (the signer still logs in)."""
    from routes.procurement import _now
    now = datetime.now(timezone.utc)
    tok = uuid.uuid4().hex
    await db[SIGN_TOKENS].insert_one({"token": tok, "employee_id": str(employee_id), "po_id": po.get("po_id"), "number": po.get("number"), "label": label,
                                      "created_at": _now(), "expires_at": now + timedelta(days=SIGN_TOKEN_DAYS), "used_at": None})
    try:
        await db[SIGN_TOKENS].create_index("expires_at", expireAfterSeconds=0)
    except Exception:  # noqa: BLE001
        pass
    return tok


async def can_sign_for_others(actor: dict, settings: Optional[dict] = None) -> bool:
    """SuperAdmin / admins / 007 / HR 110 / the Procurement team may set a signature on another signer's behalf."""
    from routes.procurement import get_settings
    eid = str(actor.get("employee_id") or "")
    if not eid:
        return False
    if actor.get("is_admin") or str(actor.get("role") or "").lower() == "superadmin" or eid in SIGN_FOR_OTHERS_IDS:
        return True
    settings = settings or await get_settings()
    if eid in [str(x) for x in (settings.get("procurement_ids") or [])]:
        return True
    me = await db.users.find_one({"employee_id": eid}, {"_id": 0, "department": 1}) or {}
    dept = str(me.get("department") or actor.get("department") or "").upper()
    return "PROCUREMENT" in dept or "PURCHAS" in dept


async def consume_sign_token(token: str, employee_id: str) -> None:
    await db[SIGN_TOKENS].update_one({"token": token, "employee_id": str(employee_id)}, {"$set": {"used_at": datetime.now(timezone.utc).isoformat()}})


async def note_signature_set(actor: dict, employee_id: str, po_id: Optional[str], source: str) -> Optional[dict]:
    """After a signature is saved: when it was done ON BEHALF of someone (or via a PO link) write it to the PO history + audit. Returns the PO's signature status."""
    from routes.procurement import _audit, _now
    if not po_id:
        return None
    po = await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0})
    if not po:
        return None
    actor_id = str(actor.get("employee_id") or "")
    signer = await db.users.find_one({"employee_id": str(employee_id)}, {"_id": 0, "name": 1}) or {}
    on_behalf = actor_id != str(employee_id)
    note = (f"Signature {source} by {actor.get('name') or actor_id} on behalf of {signer.get('name') or employee_id}" if on_behalf
            else f"{signer.get('name') or employee_id} signed ({source})")
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"history": {"at": _now(), "by": {"employee_id": actor_id, "name": actor.get("name") or ""}, "action": "signature_set" if not on_behalf else "signature_set_on_behalf", "note": note, "for": str(employee_id)}}})
    await _audit(actor, "signature_set_on_behalf" if on_behalf else "signature_set", "purchase_order", po_id, number=po.get("number") or "", note=note, branch=po.get("branch") or "")
    return await signature_status(po)


@router.get("/signatures/sign-link/{token}")
async def sign_link(token: str, request: Request):
    """Resolve a one-tap sign link: who signs, which PO, whether it is the signed-in user (or someone allowed to sign on their behalf)."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    t = await db[SIGN_TOKENS].find_one({"token": token}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="This sign link is not valid any more — open Profile → Signature in the app instead")
    exp = t.get("expires_at")
    expired = bool(exp and (exp if isinstance(exp, datetime) else datetime.fromisoformat(str(exp))).replace(tzinfo=timezone.utc) < datetime.now(timezone.utc))
    signer = await db.users.find_one({"employee_id": t["employee_id"]}, {"_id": 0, "employee_id": 1, "name": 1, "signature": 1}) or {}
    po = await db.proc_purchase_orders.find_one({"po_id": t.get("po_id")}, {"_id": 0, "po_id": 1, "number": 1, "branch": 1, "status": 1, "total": 1, "supplier": 1, "pr_id": 1}) or {}
    st = await signature_status(po) if po else None
    me = str(actor.get("employee_id") or "")
    return {"token": token, "employee_id": t["employee_id"], "name": signer.get("name") or t["employee_id"], "label": t.get("label"), "expired": expired, "used_at": t.get("used_at"),
            "has_signature": bool((signer.get("signature") or {}).get("path")), "is_me": me == str(t["employee_id"]), "can_sign_for": await can_sign_for_others(actor, settings),
            "po": {"po_id": po.get("po_id"), "number": po.get("number") or t.get("number"), "branch": po.get("branch"), "status": po.get("status"), "total": po.get("total"), "supplier": (po.get("supplier") or {}).get("name")} if po else None,
            "signatures": st}


async def _likely_signers(settings: dict) -> dict:
    """employee_id → list of reasons they sign POs (Procurement team, Operations Head, MD, Category Head / validator / PO owner / fixed signer, raised a PO)."""
    roles: dict = {}

    def add(eid, why):
        if eid:
            roles.setdefault(str(eid), [])
            if why not in roles[str(eid)]:
                roles[str(eid)].append(why)
    for eid in settings.get("procurement_ids") or []:
        add(eid, "Procurement team")
    for eid in settings.get("operations_ids") or []:
        add(eid, "Operations Head")
    for eid in settings.get("md_ids") or []:
        add(eid, "Managing Director")
    async for c in db.proc_categories.find({"is_active": {"$ne": False}}, {"_id": 0, "name": 1, "owner_ids": 1, "validator_ids": 1, "po_issuer_ids": 1, "po_checked_by_id": 1, "po_approved_by_id": 1,
                                                                           "po_line_manager_id": 1, "po_director_id": 1, "po_owner_id": 1}):
        nm = str(c.get("name") or "").split(" (")[0]
        for eid in c.get("owner_ids") or []:
            add(eid, f"Category Head · {nm}")
        for eid in c.get("validator_ids") or []:
            add(eid, f"Technical Validator · {nm}")
        for eid in c.get("po_issuer_ids") or []:
            add(eid, f"Raises POs · {nm}")
        add(c.get("po_checked_by_id"), f"Checked by · {nm}")
        add(c.get("po_approved_by_id"), f"Approved by · {nm}")
        add(c.get("po_line_manager_id"), f"Line Manager box · {nm}")
        add(c.get("po_director_id"), f"Director box · {nm}")
        add(c.get("po_owner_id"), f"Owner box · {nm}")
    async for po in db.proc_purchase_orders.find({}, {"_id": 0, "created_by": 1}):
        add((po.get("created_by") or {}).get("employee_id"), "Raised a PO")
    async for u in db.users.find({"is_active": {"$ne": False}, "role": {"$in": list(alerts.COO_ROLES)}}, {"_id": 0, "employee_id": 1}):
        add(u.get("employee_id"), "Operations default (COO)")
    return roles


@router.get("/signatures/board")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def signatures_board(request: Request):
    """Signature Status Board: draft POs still waiting on signatures (+ who), the signed-in user's own gaps, and likely signers with no signature on file."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    me = str(actor.get("employee_id") or "")
    manager = bool(caps["admin"] or caps["procurement"] or caps["finance"] or caps["operations"] or me in SIGN_FOR_OTHERS_IDS or str(actor.get("role") or "").lower() == "hr")
    pending, mine = [], []
    drafts = await db.proc_purchase_orders.find({"status": "draft"}, {"_id": 0, "history": 0}).sort("created_at", 1).to_list(500)
    import asyncio as _aio
    for po, st in zip(drafts, await _aio.gather(*(signature_status(po) for po in drafts))):   # pt.571 — side by side
        if st["complete"]:
            continue
        row = {"po_id": po["po_id"], "pr_id": po.get("pr_id"), "number": po.get("number"), "branch": po.get("branch"), "supplier": (po.get("supplier") or {}).get("name"), "total": po.get("total"),
               "created_at": po.get("created_at"), "created_by": po.get("created_by"), "signed": st["signed"], "total_boxes": st["total"], "missing": st["missing"], "last_nudge": po.get("signature_nudge")}
        if any(m.get("employee_id") == me for m in st["missing"]):
            mine.append({**row, "my_labels": [m["label"] for m in st["missing"] if m.get("employee_id") == me]})
        if manager or str((po.get("created_by") or {}).get("employee_id")) == me:
            pending.append(row)
    out = {"count": len(pending), "pending": pending, "mine": mine, "can_remind": bool(caps["admin"] or caps["procurement"] or caps["finance"]),
           "can_sign_for": await can_sign_for_others(actor, settings), "manager": manager, "has_signature": bool(((await db.users.find_one({"employee_id": me}, {"_id": 0, "signature": 1}) or {}).get("signature") or {}).get("path"))}
    if manager:
        roles = await _likely_signers(settings)
        gaps = []
        async for u in db.users.find({"employee_id": {"$in": list(roles)}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1, "signature": 1}):
            if not (u.get("signature") or {}).get("path"):
                gaps.append({"employee_id": u["employee_id"], "name": u.get("name") or "", "designation": u.get("designation") or "", "department": u.get("department") or "", "roles": roles.get(u["employee_id"], [])})
        gaps.sort(key=lambda g: (-len(g["roles"]), g["name"]))
        out["staff_without_signature"] = gaps
        out["likely_signers"] = len(roles)
    return out


def require_signatures(st: dict, action: str) -> None:
    if st.get("complete"):
        return
    raise HTTPException(status_code=400, detail=f"Signatures missing — {missing_text(st)}. The PO can be {action} once every signature is uploaded (Profile → Signature in the app). Use “Remind signers” on the PO to nudge them again.")


async def nudge_missing_signers(po: dict, st: dict, settings: dict, actor: Optional[dict] = None, by: str = "system") -> list:
    """WhatsApp + in-app to every signer whose box is blank, with a one-tap tokenised link that opens the signature pad for THIS PO. Returns the dispatch rows."""
    from routes.procurement import _now
    sup = (po.get("supplier") or {}).get("name") or "supplier"
    pseudo_pr = {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status")}
    rows = []
    for m in st.get("missing") or []:
        if not m.get("employee_id"):
            continue
        people = await alerts._contacts({"employee_id": m["employee_id"]})
        if not people:
            continue
        link = f"{alerts.app_url()}/sign?t={await make_sign_token(m['employee_id'], po, m['label'])}"
        head = f"✍️ Signature needed · {po.get('number')} · {sup}"
        lead = (f"Your “{m['label']}” box on {po.get('number')} is blank — tap the link to draw your signature on the screen (or upload a photo of it). "
                f"It is saved once and printed on every PO that names you. {po.get('number')} cannot be issued or e-mailed to {sup} until all three signatures are in.")
        wa = f"{head} | {lead} | Tap to sign: {link}"
        html = alerts._html(head, lead, [("Purchase order", po.get("number", "")), ("Supplier", sup), ("Store", po.get("branch", "")), ("Order value", alerts._money(po.get('total'), po.get('currency'))), ("Your box", m["label"])],
                            "Sign now", link, "#7C3AED")
        rows += await alerts._dispatch(kind="po_signature_needed", pr=pseudo_pr, people=people, wa_text=wa, subject=f"[Nishka One] {head} — tap to sign", html=html, settings=settings,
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
    """Daily from 10:00 UAE (Mon–Sat): draft POs whose signature boxes are still blank → remind the missing signers, once per PO per day."""
    from routes.procurement import get_settings
    settings = await get_settings()
    now = alerts._now()
    now_uae = now + timedelta(hours=4)
    if not force and (now_uae.weekday() == 6 or now_uae.hour < SIG_NUDGE_HOUR_UAE):
        return {"skipped": True, "reason": "Sunday / before 10:00 UAE", "nudged": 0}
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
    wa_nudge: Optional[bool] = True   # pt.582 — the supplier also gets a WhatsApp: click ACCEPT in the e-mail
    payment_due_date: Optional[str] = None   # pt.568 — issue-and-email: asked when the PO is issued
    no_due_date: Optional[bool] = False


def bill_of(po: dict) -> Optional[dict]:
    """pt.563 — the supplier bill behind a bill PO (None for a normal PO)."""
    return (po.get("bill") or {}) if po.get("is_bill") else None


def _bill_ref(b: dict) -> str:
    return f"your bill {b.get('bill_no') or '—'}" + (f" dated {alerts._ddmmyyyy(b.get('bill_date'))}" if b.get("bill_date") else "")


def _cta_button(link: str, label: str) -> str:
    """pt.582 — owner: a big, bold ACCEPT button the supplier cannot miss (a table cell with bgcolor survives Outlook and dark mode)."""
    return (f"<table role='presentation' cellspacing='0' cellpadding='0' border='0' width='100%' style='margin:12px 0 10px'><tr>"
            f"<td align='center' bgcolor='#0F766E' style='background:#0F766E;border-radius:12px;border:3px solid #065F46'>"
            f"<a href='{link}' target='_blank' data-testid='po-mail-accept' style='display:block;padding:18px 24px;font-family:Segoe UI,Arial,sans-serif;font-size:22px;line-height:28px;"
            f"font-weight:800;color:#FFFFFF;text-decoration:none;letter-spacing:.02em'>&#9989; {label}</a></td></tr></table>")


def _supplier_html(po: dict, settings: dict, actor: dict, note: str, cc_names: List[str], ack_link: str = "", reminder: int = 0) -> str:
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    b = bill_of(po)
    if reminder:   # pt.352 — gentle reminder wording; the PDF is attached again
        mx = ack_max(settings)
        note = (f"Gentle reminder ({reminder}{f' of {mx}' if mx else ''}): we have not yet received your confirmation that this purchase order matches {_bill_ref(b)}. "
                f"Please click the green ACCEPT button below — it takes a few seconds and needs no login.") if b else (
                f"Gentle reminder ({reminder}{f' of {mx}' if mx else ''}): we have not yet received your acceptance of this purchase order. "
                f"Please click the green ACCEPT button below to accept it and confirm your delivery date — it takes a few seconds and needs no login.")
    pcs = bool(po.get("with_weights"))   # pt.552 — gold / diamond POs count pieces
    lines = "".join(f"<tr><td style='padding:5px 10px;border-bottom:1px solid #eee'>{i}</td><td style='padding:5px 10px;border-bottom:1px solid #eee'>{(l.get('description') or '')}{(' · ' + l['brand']) if l.get('brand') else ''}</td>"
                    f"<td style='padding:5px 10px;border-bottom:1px solid #eee;text-align:right'>{float(l.get('qty') or 0):g} {'pcs' if pcs else l.get('unit') or ''}</td><td style='padding:5px 10px;border-bottom:1px solid #eee;text-align:right'>{alerts._money(l.get('total'), po.get('currency'))}</td></tr>"
                    for i, l in enumerate(po.get("lines") or [], 1))
    extra = f"<p style='margin:0 0 14px;font-size:14px;color:#374151;white-space:pre-line'>{note.strip()}</p>" if (note or "").strip() else ""
    label = "CLICK HERE TO ACCEPT — PO MATCHES OUR BILL" if b else "CLICK HERE TO ACCEPT THIS PO"
    cta = (f"<p style='margin:18px 0 0;font-size:16px;line-height:22px;font-weight:800;color:#065F46'>Please click the green button below to accept this purchase order — before replying to this e-mail.</p>"
           f"{_cta_button(ack_link, label)}"
           f"<p style='margin:0 0 14px;font-size:12px;color:#6B7280'>{'One click, no login — or raise a query on the same page if anything differs from your bill.' if b else 'One click, no login — the delivery date is pre-filled; change it or raise a query on the same page.'} Link valid 7 days.</p>") if ack_link else ""
    cta_end = _cta_button(ack_link, label) if ack_link else ""
    ask = (f"please find attached our purchase order <b>{po.get('number')}</b> (PDF), raised against {_bill_ref(b)}. Kindly confirm that it matches your bill." if b else
           f"please find attached our purchase order <b>{po.get('number')}</b> (PDF). Kindly confirm receipt and the delivery date{(' — expected on ' + alerts._ddmmyyyy(po.get('expected_delivery'))) if po.get('expected_delivery') else ''}.")
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:620px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#D83A5D;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">{co} · Purchase order</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">Purchase Order {po.get('number')}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151">Dear {(po.get('supplier') or {}).get('contact_person') or (po.get('supplier') or {}).get('name') or 'Supplier'},<br/>
      {ask}</p>
      {extra}{cta}
      <table style="border-collapse:collapse;width:100%;font-size:13px"><tr style="background:#F3F4F6"><th style="padding:6px 10px;text-align:left">#</th><th style="padding:6px 10px;text-align:left">Item</th><th style="padding:6px 10px;text-align:right">{'Pieces' if pcs else 'Qty'}</th><th style="padding:6px 10px;text-align:right">Amount</th></tr>{lines}
      <tr><td colspan="3" style="padding:8px 10px;text-align:right;font-weight:700">Total{' incl. VAT' if float(po.get('vat_pct') or 0) else ''}</td><td style="padding:8px 10px;text-align:right;font-weight:700">{alerts._money(po.get('total'), po.get('currency'))}</td></tr></table>
      {cta_end}
      <p style="margin:16px 0 0;font-size:13px;color:#374151">{'Store' if b else 'Deliver to'}: <b>{po.get('deliver_branch') or po.get('branch')}</b> · Payment terms: {po.get('payment_terms') or '—'}</p>
      <p style="margin:14px 0 0;font-size:13px;color:#374151">Regards,<br/><b>{actor.get('name') or 'Procurement'}</b><br/>{co}</p>
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">Sent from Nishka One Procurement{(' · copied to ' + ', '.join(cc_names)) if cc_names else ''}. Please reply to the sender for any clarification.</p>
    </div></div></body></html>"""


async def po_copy_ids(pr: dict) -> list:
    """pt.552 — supplier PO e-mails also copy the category head(s) (e.g. Vibin for Diamond Ornaments) and the person who raised the request."""
    cat = await db.proc_categories.find_one({"category_id": pr.get("category_id") or ""}, {"_id": 0, "owner_ids": 1}) or {}
    ids = [str(x) for x in (cat.get("owner_ids") or [])] + [str((pr.get("requested_by") or {}).get("employee_id") or "")]
    return [i for i in dict.fromkeys(ids) if i and i != "system"]


@router.post("/purchase-orders/{po_id}/email-supplier")
async def email_po_to_supplier(po_id: str, body: EmailIn, request: Request):
    """One tap: the PO PDF goes to the supplier's e-mail; the sender and the category's PO owners / Procurement team are copied."""
    from routes.procurement import _ctx, _get_po, can_manage_po, get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not await can_manage_po(po, actor, caps):
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can e-mail it to the supplier")
    if po["status"] == "draft":
        raise HTTPException(status_code=400, detail="Issue the purchase order first — only issued POs are sent to the supplier")
    if po["status"] not in EMAILABLE:
        raise HTTPException(status_code=400, detail=f"A {po['status']} purchase order cannot be e-mailed to the supplier")
    rec = await send_po_email(po, actor, settings, body.to or "", body.note or "", wa_nudge=body.wa_nudge is not False)
    return {"ok": True, "status": rec["status"], "to": rec["to"], "cc": rec["cc"], "cc_names": rec["cc_names"], "whatsapp": rec.get("whatsapp"), "record": rec, "po": await get_po(po_id, request)}


async def _wa_nudge(po: dict, settings: dict, actor: dict, to: str) -> Optional[dict]:
    """pt.582 — owner: with the PO e-mail the supplier gets a WhatsApp from the company number: open the e-mail and click ACCEPT first."""
    from routes.procurement import _hist, _now, _who
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "phone": 1, "whatsapp": 1}) or {}
    phone = _supplier_phone(po, sup)
    if not phone:
        return None
    status = await _nexus_send(po, phone, _wa_supplier_text(po, settings, actor, to, True))
    rec = {"at": _now(), "by": _who(actor), "phone": phone, "mode": "auto", "status": status, "version": int(po.get("version") or 0)}
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"supplier_whatsapps": rec, "history": _hist(actor, "whatsapp_supplier",
                                                                     f"WhatsApp to +{phone} with the e-mail ({status}) — asked to click ACCEPT in the e-mail before replying")}})
    return rec


async def send_po_email(po: dict, actor: dict, settings: dict, to: str = "", note: str = "", auto: bool = False, wa_nudge: bool = True) -> dict:
    """Signatures checked → PDF + one-tap confirm link to the supplier, copies to the sender / PO team / category head / raiser; recorded on the PO."""
    from helpers.po_pdf import build_po_pdf
    from routes.email_service import send_email_with_attachments
    from routes.procurement import _audit, _hist, _now, _who, po_pdf_context
    po_id = po["po_id"]
    st = await signature_status(po)
    require_signatures(st, "e-mailed")
    typed = split_emails(to)
    tos = typed or await supplier_to(po)   # pt.568 — the supplier card wins over the address copied onto the PO at the scan; several addresses allowed
    if not tos:
        raise HTTPException(status_code=400, detail="This supplier has no e-mail address — add it on the supplier card, or type one in the box")
    if bad_emails(tos):
        raise HTTPException(status_code=400, detail=f"“{bad_emails(tos)[0]}” is not a valid e-mail address")
    to = ", ".join(tos)
    low = {a.lower() for a in tos}
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1, "number": 1, "branch": 1, "requested_by": 1}) or {}
    sender = await alerts._contacts({"employee_id": str(actor.get("employee_id") or "")}, active_only=False)
    extra = await alerts._contacts({"employee_id": {"$in": await po_copy_ids(pr)}})   # pt.552 — + category head + request raiser
    cc_people = list({p["employee_id"]: p for p in (sender + await alerts.po_team(pr, settings) + extra)}.values())
    cc = list(dict.fromkeys(p["email"] for p in cc_people if p.get("email") and p["email"].lower() not in low))
    cc_names = [alerts._first(p.get("name")) for p in cc_people if p.get("email") and p["email"].lower() not in low]
    pdf = build_po_pdf(await po_pdf_context(po, settings))
    co = settings.get('company_name') or 'Nishka Jewellery LLC'
    b = bill_of(po)
    subject = f"Purchase Order {po['number']} for {_bill_ref(b)} — please confirm · {co}" if b else f"Purchase Order {po['number']} — {co}"
    ack_link = await mint_ack_link(po, to)  # pt.345 — supplier confirms order + delivery date from the e-mail (pt.568: whoever of them confirms first)
    try:
        res = await send_email_with_attachments(tos, subject, _supplier_html(po, settings, actor, note, cc_names, ack_link), [(f"{po['number']}.pdf", pdf, "application/pdf")], cc=cc)
    except Exception as e:  # noqa: BLE001
        res = {"success": False, "error": str(e)}
    status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else "failed"
    if status == "failed":
        await flag_email_problem(po, "failed", to, str(res.get("error") or "unknown error"), actor=actor, notify=auto)   # pt.598 — pinned on the PO
        raise HTTPException(status_code=502, detail=f"E-mail could not be sent: {res.get('error') or 'unknown error'}")
    rec = {"at": _now(), "by": _who(actor), "to": to, "to_list": tos, "cc": cc, "cc_names": cc_names, "status": status, "version": int(po.get("version") or 0), "note": (note or "").strip()[:500], "size": len(pdf), "auto": auto}
    txt = (f"PDF v{rec['version']} e-mailed to {to}" + ((" for acceptance (automatically, bill approved)" if b else " for acceptance (automatically — every sign-off was in)") if auto else " for acceptance" if b else "") + (f" (cc {', '.join(cc_names)})" if cc_names else "")
           + (" — suppressed on preview (Safety Mode)" if status == "suppressed" else ""))
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"supplier_emails": rec, "history": _hist(actor, "emailed_supplier", txt)},
                                                                 "$set": {"emailed_at": rec["at"], "emailed_to": to, "emailed_status": status, "updated_at": _now(),
                                                                          **({} if typed else {"supplier.email": to})}, "$unset": {"email_problem": ""}})
    await _audit(actor, "po_emailed", "purchase_order", po_id, po["number"], f"{to} · {status}" + (" · auto" if auto else ""), po.get("branch", ""))
    if wa_nudge:
        try:
            w = await _wa_nudge(po, settings, actor, to)
        except Exception as e:  # noqa: BLE001 — the e-mail stands; the WhatsApp nudge is a bonus
            logger.warning("[po-mail] WhatsApp nudge failed for %s: %s", po_id, e)
            w = {"at": _now(), "status": f"failed: {e}"[:160]}
        # pt.584 — owner: the PO shows with every e-mail whether the WhatsApp went (sent · failed · no mobile on the supplier card)
        summary = {k: w.get(k) for k in ("at", "phone", "status")} if w else {"at": _now(), "status": "no_phone"}
        rec["whatsapp"] = summary
        upd = {"$set": {"supplier_emails.$.whatsapp": summary}}
        if not w:
            upd["$push"] = {"history": _hist(actor, "whatsapp_supplier", "WhatsApp not sent with the e-mail — no mobile number on the supplier card / PO")}
        await db.proc_purchase_orders.update_one({"po_id": po_id, "supplier_emails.at": rec["at"]}, upd)
    return rec


BILL_SENDER = {"employee_id": "system", "name": "Nishka Procurement"}


async def auto_issue_and_send(po_id: str) -> Optional[dict]:
    """pt.590 — owner: once every sign-off is in, the PO is issued and e-mailed (+ WhatsApp) to the supplier by itself; the buyer and the
    raiser get the copy. When it cannot go, the PO history says why and “Send to supplier” on the PO still sends it by hand."""
    from routes.procurement import ActionIn, _hist, get_settings, issue_core
    from routes import procurement_paydue as paydue
    po = await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0})
    if not po or po.get("status") != "draft" or (po.get("approval") or {}).get("status") != "approved" or po.get("supplier_emails"):
        return None
    settings = await get_settings()
    try:
        require_signatures(await signature_status(po), "issued and sent")
        if not await supplier_to(po):
            raise HTTPException(status_code=400, detail="This supplier has no e-mail address on the supplier card.")
        await issue_core(po, BILL_SENDER, settings, ActionIn(note="Issued automatically — every sign-off is in", payment_due_date=po.get("payment_due_date") or paydue.suggest_due(po)))
        return await send_po_email(await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0}), BILL_SENDER, settings, auto=True)
    except HTTPException as e:
        await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"history": _hist(alerts.SYSTEM, "auto_send_skipped",
                                                                  f"Not sent to the supplier automatically — {e.detail} Use “Send to supplier” on the PO.")}})
        if str(e.detail).startswith("Signatures missing"):
            await check_and_nudge(po, settings)
        return {"skipped": e.detail}
    except Exception as e:  # noqa: BLE001
        logger.warning("[po-auto-send] %s: %s", po_id, e)
        return {"skipped": str(e)}


async def auto_send_bill_po(po_id: str) -> Optional[dict]:
    """pt.563 — the moment a bill is approved its PO goes to the supplier's e-mail for acceptance (all signatures + an e-mail on the supplier card needed).
    When it cannot go, the PO history says why (missing signers are nudged) and “Send to supplier for acceptance” sends it later."""
    from routes.procurement import _hist, get_settings
    po = await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0})
    if not po or not po.get("is_bill") or po.get("supplier_emails") or po.get("status") != "billed":
        return None
    settings = await get_settings()
    try:
        return await send_po_email(po, BILL_SENDER, settings, auto=True)
    except HTTPException as e:
        await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"history": _hist(alerts.SYSTEM, "auto_email_skipped",
                                                                  f"Not e-mailed to the supplier automatically — {e.detail} Use “Send to supplier for acceptance” on the PO.")}})
        if str(e.detail).startswith("Signatures missing"):
            await check_and_nudge(po, settings)
        return {"skipped": e.detail}
    except Exception as e:  # noqa: BLE001
        logger.warning("[bill-po] auto e-mail failed for %s: %s", po_id, e)
        return {"skipped": str(e)}


@router.post("/purchase-orders/{po_id}/issue-and-email")
async def issue_and_email(po_id: str, body: EmailIn, request: Request):
    """pt.435 — one tap from the scan result: issue the draft PO (signatures permitting) and e-mail the PDF to the supplier.
    When the PO gets issued but the e-mail cannot go (no address / invalid), the issue stands and the reply says what to fix."""
    from routes.procurement import ActionIn, _ctx, _get_po, get_po, issue_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    tos = split_emails(body.to) or await supplier_to(po)
    if not tos:  # address problems are reported before anything is issued
        return {"ok": False, "issued_now": False, "status": "not_sent", "error": "This supplier has no e-mail address — add it on the supplier card, or type one in the box", "po": await get_po(po_id, request)}
    if bad_emails(tos):
        return {"ok": False, "issued_now": False, "status": "not_sent", "error": f"“{bad_emails(tos)[0]}” is not a valid e-mail address", "po": await get_po(po_id, request)}
    issued_now = False
    if po["status"] == "draft":
        try:
            await issue_po(po_id, ActionIn(note="Issued together with the e-mail to the supplier", payment_due_date=body.payment_due_date, no_due_date=body.no_due_date), request)
        except HTTPException as e:  # pt.516 — still waiting for an approver / signature: nothing issued, say why
            if e.status_code != 400:
                raise
            return {"ok": False, "issued_now": False, "status": "not_sent", "error": e.detail, "po": await get_po(po_id, request)}
        issued_now = True
    try:
        res = await email_po_to_supplier(po_id, body, request)
    except HTTPException as e:
        if e.status_code in (400, 502):
            return {"ok": False, "issued_now": issued_now, "status": "not_sent", "error": e.detail, "po": await get_po(po_id, request)}
        raise
    return {**res, "issued_now": issued_now}


# ─────────────────────────────── supplier acknowledgement (public, token page) ───────────────────────────────
import hashlib  # noqa: E402
import hmac  # noqa: E402
import html as _html  # noqa: E402
import secrets  # noqa: E402
from fastapi import Form  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402

ACK_TOKENS = "proc_po_ack_tokens"
ACK_TTL = timedelta(days=7)  # pt.516 — owner: the supplier's secure PO / PDF link works 7 days
ACK_REMIND_AFTER_WD = 2      # pt.352 — working days without a confirmation before the request is re-sent
ACK_REMIND_HOUR_UAE = 10


def _ack_hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), raw.encode(), hashlib.sha256).hexdigest()


async def mint_ack_link(po: dict, to: str) -> str:
    raw = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    await db[ACK_TOKENS].insert_one({"token_hash": _ack_hash(raw), "po_id": po["po_id"], "number": po.get("number"), "to": to, "created_at": now, "expires_at": now + ACK_TTL})
    return f"{alerts._base_url()}/api/procurement/po-ack/{raw}"


def _ack_page(title: str, body: str, status: int = 200) -> HTMLResponse:
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>{_html.escape(title)} · Nishka Jewellery</title>
<style>body{{margin:0;background:#FBF4F6;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1F2937}}.box{{max-width:560px;margin:28px auto;background:#fff;border-radius:16px;box-shadow:0 10px 30px rgba(192,67,101,.12);overflow:hidden}}
.hd{{background:#D83A5D;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700}}.bd{{padding:22px 20px}}h1{{font-size:20px;margin:0 0 6px}}p{{margin:0 0 10px;font-size:14px;line-height:1.5}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin:10px 0}}th,td{{padding:6px 8px;border-bottom:1px solid #F3F4F6;text-align:left}}th{{background:#F9FAFB;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#6B7280}}.r{{text-align:right}}
label{{display:block;font-size:12px;font-weight:700;color:#6B7280;margin:12px 0 4px;text-transform:uppercase;letter-spacing:.06em}}input,textarea{{width:100%;box-sizing:border-box;border:1px solid #D1D5DB;border-radius:10px;padding:10px 12px;font-size:15px;font-family:inherit}}
.btns{{display:flex;gap:10px;margin-top:16px;flex-wrap:wrap}}button{{flex:1;border:0;border-radius:999px;font-weight:800;font-size:15px;padding:13px;cursor:pointer}}.ok{{background:#0F766E;color:#fff}}.q{{background:#FEF3C7;color:#92400E}}
.pill{{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700}}.g{{background:#DCFCE7;color:#166534}}.a{{background:#FEF3C7;color:#92400E}}.muted{{color:#6B7280;font-size:12px}}.bad{{color:#B91C1C}}</style></head>
<body><div class="box"><div class="hd">Nishka Jewellery · Purchase order</div><div class="bd">{body}</div></div>
<script>document.querySelectorAll('form').forEach(function(f){{f.addEventListener('submit',function(e){{if(f.dataset.sent){{e.preventDefault();return}}f.dataset.sent='1';f.querySelectorAll('button').forEach(function(b){{b.style.opacity='.6'}})}})}})</script></body></html>"""
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"})


async def _ack_lookup(token: str):
    rec = await db[ACK_TOKENS].find_one({"token_hash": _ack_hash(token)})
    if not rec:
        return None, _ack_page("Link not valid", "<h1 class='bad'>This link is not valid</h1><p>Please use the link from the purchase-order e-mail, or contact Nishka Procurement.</p>", 404)
    exp = rec["expires_at"] if rec["expires_at"].tzinfo else rec["expires_at"].replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        return None, _ack_page("Link expired", "<h1 class='bad'>This link has expired</h1><p>Please reply to the purchase-order e-mail instead.</p>", 410)
    po = await db.proc_purchase_orders.find_one({"po_id": rec["po_id"]}, {"_id": 0, "history": 0})
    if not po:
        return None, _ack_page("Not found", "<h1 class='bad'>Purchase order not found</h1>", 404)
    return (rec, po), None


def _ack_form(po: dict, msg: str = "", err: str = "", pdf: str = "") -> str:
    ack = po.get("supplier_ack") or {}
    closed = po.get("status") in ("cancelled", "closed", "received")
    rows = "".join(f"<tr><td>{i}</td><td>{_html.escape(l.get('description') or '')}{(' · ' + _html.escape(l['brand'])) if l.get('brand') else ''}</td><td class='r'>{float(l.get('qty') or 0):g} {_html.escape(l.get('unit') or '')}</td><td class='r'>{alerts._money(l.get('total'), po.get('currency'))}</td></tr>"
                   for i, l in enumerate(po.get("lines") or [], 1))
    state = ""
    if ack.get("status") == "confirmed":
        state = f"<p><span class='pill g'>✓ Confirmed</span> by {_html.escape(ack.get('name') or '')} on {alerts._ddmmyyyy(ack.get('at'))} · delivery {alerts._ddmmyyyy(ack.get('delivery_date'))}{(' · ' + _html.escape(ack['note'])) if ack.get('note') else ''}</p>"
    elif ack.get("status") == "query":
        state = f"<p><span class='pill a'>Query raised</span> by {_html.escape(ack.get('name') or '')} on {alerts._ddmmyyyy(ack.get('at'))}: {_html.escape(ack.get('note') or '')}</p>"
    b = bill_of(po)
    if b:   # pt.563 — bill PO: the supplier accepts that the PO matches the bill
        head = (f"<h1>Purchase Order {_html.escape(po.get('number') or '')}</h1><p class='muted'>To {_html.escape((po.get('supplier') or {}).get('name') or '')} · raised against "
                f"{_html.escape(_bill_ref(b))} · {_html.escape(po.get('branch') or '')}</p>")
        if ack.get("status") == "confirmed":
            state = f"<p><span class='pill g'>✓ Accepted</span> by {_html.escape(ack.get('name') or '')} on {alerts._ddmmyyyy(ack.get('at'))}{(' · ' + _html.escape(ack['note'])) if ack.get('note') else ''}</p>"
    else:
        head = (f"<h1>Purchase Order {_html.escape(po.get('number') or '')}</h1><p class='muted'>To {_html.escape((po.get('supplier') or {}).get('name') or '')} · deliver to {_html.escape(po.get('deliver_branch') or po.get('branch') or '')}"
                f"{(' · expected ' + alerts._ddmmyyyy(po.get('expected_delivery'))) if po.get('expected_delivery') else ''} · {_html.escape(po.get('payment_terms') or '')}</p>")
    table = f"<table><tr><th>#</th><th>Item</th><th class='r'>Qty</th><th class='r'>Amount</th></tr>{rows}<tr><td colspan='3' class='r'><b>Total{' incl. VAT' if float(po.get('vat_pct') or 0) else ''}</b></td><td class='r'><b>{alerts._money(po.get('total'), po.get('currency'))}</b></td></tr></table>"
    if pdf:  # pt.516 — the PO PDF behind the same link
        table += f"<p><a href='{_html.escape(pdf)}' target='_blank' rel='noopener' style='color:#C04365;font-weight:700' data-testid='ack-pdf'>⬇ Download the purchase order (PDF)</a></p>"
    if closed:
        return head + table + state + f"<p class='muted'>This order is {_html.escape(po.get('status') or '')} — no confirmation is needed.</p>"
    # pt.352 — ONE tap: the big button confirms with the pre-filled name + delivery date; details are editable under "Change"
    who = ack.get("name") or (po.get("supplier") or {}).get("contact_person") or (po.get("supplier") or {}).get("name") or ""
    if b:
        return head + table + state + _bill_ack_form(ack, who, msg, err)
    when = str(ack.get("delivery_date") or po.get("expected_delivery") or "")[:10]
    summary = f"Confirming as <b>{_html.escape(who) or '—'}</b>" + (f" · delivery <b>{alerts._ddmmyyyy(when)}</b>" if when else " · no delivery date yet") + " — <u>change</u>"
    form = f"""{('<p style="background:#DCFCE7;color:#166534;padding:10px 12px;border-radius:10px;font-weight:700">' + _html.escape(msg) + '</p>') if msg else ''}
{('<p style="background:#FEE2E2;color:#991B1B;padding:10px 12px;border-radius:10px;font-weight:700">' + _html.escape(err) + '</p>') if err else ''}
<form method="post">
<div class="btns" style="margin-top:6px"><button class="ok" name="action" value="confirm" data-testid="ack-confirm" style="flex:2;font-size:20px;padding:18px;letter-spacing:.02em">{'✓ Update my acceptance' if ack.get('status') == 'confirmed' else '✓ ACCEPT THIS PO'}</button></div>
<details data-testid="ack-details" {'open' if err else ''} style="margin-top:12px"><summary class="muted" style="cursor:pointer" data-testid="ack-summary">{summary}</summary>
<label>Your name</label><input name="name" maxlength="80" value="{_html.escape(who)}" data-testid="ack-name">
<label>Promised delivery date</label><input type="date" name="delivery_date" value="{_html.escape(when)}" data-testid="ack-date">
<label>Note (optional · required for a query)</label><textarea name="note" rows="3" maxlength="500" placeholder="e.g. 2 pcs ship Monday, balance Thursday" data-testid="ack-note">{_html.escape(ack.get('note') or '') if ack.get('status') == 'query' else ''}</textarea>
</details>
<div class="btns"><button class="q" name="action" value="query" data-testid="ack-query">Raise a query instead</button></div>
</form><p class="muted" style="margin-top:12px">Confirming tells the buyer immediately and updates the expected delivery date at Nishka. A query goes to Nishka Procurement — write it in the note first.</p>"""
    return head + table + state + form


def _bill_ack_form(ack: dict, who: str, msg: str, err: str) -> str:
    """pt.563 — one tap 'the PO matches our bill' · name editable under 'change' · or a query (e.g. the amount differs)."""
    flash = (('<p style="background:#DCFCE7;color:#166534;padding:10px 12px;border-radius:10px;font-weight:700">' + _html.escape(msg) + '</p>') if msg else '') + \
            (('<p style="background:#FEE2E2;color:#991B1B;padding:10px 12px;border-radius:10px;font-weight:700">' + _html.escape(err) + '</p>') if err else '')
    return f"""{flash}
<form method="post">
<div class="btns" style="margin-top:6px"><button class="ok" name="action" value="confirm" data-testid="ack-confirm" style="flex:2;font-size:20px;padding:18px;letter-spacing:.02em">{'✓ Accept again' if ack.get('status') == 'confirmed' else '✓ ACCEPT — this PO matches our bill'}</button></div>
<details data-testid="ack-details" {'open' if err else ''} style="margin-top:12px"><summary class="muted" style="cursor:pointer" data-testid="ack-summary">Accepting as <b>{_html.escape(who) or '—'}</b> — <u>change</u></summary>
<label>Your name</label><input name="name" maxlength="80" value="{_html.escape(who)}" data-testid="ack-name">
<label>Note (optional · required for a query)</label><textarea name="note" rows="3" maxlength="500" placeholder="e.g. our bill total is different / VAT missing" data-testid="ack-note">{_html.escape(ack.get('note') or '') if ack.get('status') == 'query' else ''}</textarea>
</details>
<div class="btns"><button class="q" name="action" value="query" data-testid="ack-query">Raise a query instead</button></div>
</form><p class="muted" style="margin-top:12px">Accepting tells Nishka immediately. A query goes to Nishka Procurement — write it in the note first.</p>"""


@router.get("/po-ack/{token}", response_class=HTMLResponse)
async def po_ack_page(token: str):
    found, err_page = await _ack_lookup(token)
    if err_page:
        return err_page
    rec, po = found
    return _ack_page(f"Purchase Order {po.get('number')}", _ack_form(po, pdf=_pdf_href(token, po)))


@router.post("/po-ack/{token}", response_class=HTMLResponse)
async def po_ack_submit(token: str, request: Request, action: str = Form("confirm"), name: str = Form(""), delivery_date: str = Form(""), note: str = Form("")):
    found, err_page = await _ack_lookup(token)
    if err_page:
        return err_page
    rec, po = found
    name, note, delivery_date = name.strip()[:80], note.strip()[:500], delivery_date.strip()[:10]
    if po.get("status") in ("cancelled", "closed", "received"):
        return _ack_page(f"Purchase Order {po.get('number')}", _ack_form(po))
    sup = po.get("supplier") or {}
    if len(name) < 2:   # pt.352 — one tap: fall back to the contact person / supplier name
        name = (sup.get("contact_person") or sup.get("name") or "Supplier")[:80]
    if action == "query" and not note:
        return _ack_page(f"Purchase Order {po.get('number')}", _ack_form(po, err="Please describe your query in the note (open “change” below the button)."))
    if po.get("is_bill"):   # pt.563 — no delivery date on a bill
        delivery_date = ""
    elif action == "confirm":
        if not delivery_date:
            delivery_date = str(po.get("expected_delivery") or "")[:10] or None
        if delivery_date:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", delivery_date):
                return _ack_page(f"Purchase Order {po.get('number')}", _ack_form(po, err="Please pick a valid delivery date."))
            if delivery_date < (datetime.now(timezone.utc) + timedelta(hours=4)).date().isoformat():
                return _ack_page(f"Purchase Order {po.get('number')}", _ack_form(po, err="The delivery date cannot be in the past — open “change” and pick a new one."))
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    fresh = await apply_supplier_ack(po, action, name, delivery_date if action == "confirm" else None, note, source="link", ip=ip, to=rec.get("to") or "")
    done = ("Thank you — your acceptance has been recorded and Nishka has been told." if po.get("is_bill") else "Thank you — your confirmation has been recorded and the buyer has been told.")
    return _ack_page(f"Purchase Order {po.get('number')}", _ack_form(fresh, msg=done if action == "confirm" else "Thank you — your query has been sent to Nishka Procurement.", pdf=_pdf_href(token, po)))


def _pdf_href(token: str, po: dict) -> str:
    """Relative link (from /po-ack/{token}) to the PO PDF behind the same token."""
    return f"{token}/{re.sub(r'[^A-Za-z0-9._-]', '_', po.get('number') or 'PO')}.pdf"


def ack_to_ids(po: dict) -> set:
    """pt.602 — the e-mail goes To the PO's creator and the requester; everyone else told is CC'd on the same mail."""
    return {str((po.get(k) or {}).get("employee_id") or "") for k in ("created_by", "requested_by")} - {"", "system"}


_PR_DEPT = {"_id": 0, "category_id": 1, "number": 1, "branch": 1, "line_manager_ids": 1, "dept_head_id": 1, "category_owner_ids": 1}


def dept_ids(pr: dict) -> list:
    """pt.602 — the requesting department: the request's line manager / HOD, department head and the category & department heads."""
    return [str(x) for x in (pr.get("line_manager_ids") or []) + [pr.get("dept_head_id")] + (pr.get("category_owner_ids") or []) if x]


async def _uniq_people(po: dict, people: list) -> list:
    seen, out = set(), []
    for p in people:
        if p.get("employee_id") and p["employee_id"] not in seen:
            seen.add(p["employee_id"])
            out.append(p)
    from routes.procurement_po_approval import _is_test
    if await _is_test(po):  # QA purchase orders only ever reach QA accounts
        qa = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": list(seen)}, "is_test_account": True}, {"_id": 0, "employee_id": 1})}
        out = [p for p in out if p["employee_id"] in qa]
    return out


async def ack_people(po: dict, settings: dict) -> list:
    """pt.516 — who hears that the supplier confirmed / raised a query: the PO creator, the requester, Vibin (Settings po_ack_notify_ids,
    default 006) and the category's PO owners / procurement team — de-duplicated. pt.602 — plus the requesting department."""
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, _PR_DEPT) or {}
    ids = [str((po.get(k) or {}).get("employee_id") or "") for k in ("created_by", "requested_by")] + [str(x) for x in (settings.get("po_ack_notify_ids") or ["006"])]
    ids += [str((m.get("by") or {}).get("employee_id") or "") for m in po.get("supplier_emails") or []]   # pt.582 — whoever e-mailed the PO (e.g. Jiji)
    ids += dept_ids(pr)
    people = await alerts._contacts({"employee_id": {"$in": [i for i in dict.fromkeys(ids) if i and i != "system"]}}) + await alerts.po_team(pr, settings)
    return await _uniq_people(po, people)


async def chase_cc_people(po: dict) -> list:
    """pt.603 — copied on every supplier reminder e-mail: the PO creator, the requester and the requesting department."""
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, _PR_DEPT) or {}
    ids = [str((po.get(k) or {}).get("employee_id") or "") for k in ("created_by", "requested_by")] + dept_ids(pr)
    ids = [i for i in dict.fromkeys(ids) if i and i != "system"]
    return await _uniq_people(po, await alerts._contacts({"employee_id": {"$in": ids}})) if ids else []


def _same_ack(po: dict, action: str, delivery_date: Optional[str], note: str) -> bool:
    """pt.603 — the supplier tapped ACCEPT again (or refreshed the page) and nothing changed: record it, tell nobody again."""
    old = po.get("supplier_ack") or {}
    want = "confirmed" if action == "confirm" else "query"
    return (old.get("status") == want and (old.get("note") or "").strip() == (note or "").strip()
            and (want == "query" or str(old.get("delivery_date") or "")[:10] == str(delivery_date or "")[:10]))


def _src_text(source: str, by: Optional[dict]) -> str:
    """pt.582 — how the acceptance reached Nishka, in words."""
    return {"email": "by e-mail reply", "email_recorded": f"by e-mail reply (recorded by {(by or {}).get('name') or 'the team'})"}.get(source, "via the e-mail link")


async def apply_supplier_ack(po: dict, action: str, name: str, delivery_date: Optional[str], note: str, *, source: str = "link", ip: str = "", to: str = "",
                             by: Optional[dict] = None, at: Optional[str] = None) -> dict:
    """Record a supplier confirmation / query on the PO (one-tap page, an e-mail reply, or a reply the team records) and tell the buyer side
    by WhatsApp + e-mail. pt.582 — `by` / `at`: the person who recorded an e-mail reply and when the supplier's mail arrived."""
    from routes.procurement import _audit, _hist, _now, get_settings
    now = at or _now()
    sup_name = (po.get("supplier") or {}).get("name") or "Supplier"
    actor = {"employee_id": "supplier", "name": f"{name} · {sup_name}"}
    via = f" ({_src_text(source, by)})" if source != "link" else ""
    b = bill_of(po)
    if b:   # pt.563 — a bill PO is accepted as matching the bill; no delivery date
        delivery_date = None
    if _same_ack(po, action, delivery_date, note):
        what = "accepted" if action == "confirm" else "sent the same query"
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": _hist(actor, "supplier_repeat", f"Supplier {what} again{via} — nothing changed, nobody re-notified")},
                                                                         "$set": {"updated_at": _now()}})
        return await db.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0, "history": 0})
    ack = {"status": "confirmed" if action == "confirm" else "query", "name": name, "delivery_date": delivery_date if action == "confirm" else None, "note": note, "at": now, "ip": ip, "to": to, "source": source,
           **({"by": by, "recorded_at": _now()} if by else {})}
    sets = {"supplier_ack": ack, "updated_at": _now()}
    hist = []
    old = str(po.get("expected_delivery") or "")[:10]
    if action == "confirm" and b:
        hist.append(_hist(actor, "supplier_confirmed", f"Bill PO accepted{via} — matches {_bill_ref(b).replace('your bill', 'their bill')}" + (f" · {note}" if note else "")))
    elif action == "confirm":
        when = f" · delivery {alerts._ddmmyyyy(delivery_date)}" if delivery_date else " · no delivery date given"
        if delivery_date and delivery_date != old:
            sets["expected_delivery"] = delivery_date
            hist.append(_hist(actor, "supplier_confirmed", f"Order confirmed{via}{when}" + (f" (was {alerts._ddmmyyyy(old)})" if old else " (expected date was blank)") + (f" · {note}" if note else "")))
        else:
            hist.append(_hist(actor, "supplier_confirmed", f"Order confirmed{via}{when}" + (f" · {note}" if note else "")))
    else:
        hist.append(_hist(actor, "supplier_query", f"{note}{via}"))
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": sets, "$push": {"history": {"$each": hist}, "supplier_ack_history": ack}})
    await _audit(actor, "po_supplier_confirmed" if action == "confirm" else "po_supplier_query", "purchase_order", po["po_id"], po.get("number", ""), (note or delivery_date or "") + via, po.get("branch", ""))
    try:
        settings = await get_settings()
        people = await ack_people(po, settings)
        pseudo_pr = {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status")}
        link = f"{alerts._base_url()}/api/portal?page=procurement&route=/purchase-orders/{po['po_id']}"
        how = f" {_src_text(source, by)}"
        stamp = alerts._parse(now)
        on = f" on {(stamp + alerts.UAE).strftime('%d/%m/%Y at %H:%M')}" if stamp else ""   # pt.582 — the date AND time it was accepted
        if action == "confirm" and b:
            head = f"✅ Supplier accepted · {po.get('number')} · bill {b.get('bill_no') or '—'}"
            lead = f"{name} ({sup_name}) accepted{how}{on} that {po.get('number')} matches their bill {b.get('bill_no') or ''}" + (f". Note: {note}" if note else ".")
            tone = "#0F766E"
        elif action == "confirm":
            head = f"✅ Supplier accepted the PO · {po.get('number')} · {sup_name}"
            lead = f"{name} accepted the order{how}{on}; " + (f"delivery promised {alerts._ddmmyyyy(delivery_date)}" if delivery_date else "no delivery date given") + (f" (expected date updated from {alerts._ddmmyyyy(old)})" if old and delivery_date and delivery_date != old else "") + (f". Note: {note}" if note else ".")
            tone = "#0F766E"
        else:
            head = f"❓ Supplier query · {po.get('number')} · {sup_name}"
            lead = f"{name} raised a query on the order{how}{on}: {note}"
            tone = "#B45309"
        rows = [("Purchase order", po.get("number", "")), ("Supplier", sup_name), ("Store", po.get("branch", "")), ("Order value", alerts._money(po.get('total'), po.get('currency'))),
                ("Supplier bill", b.get("bill_no") or "—") if b else ("Delivery", alerts._ddmmyyyy(delivery_date) if action == "confirm" and delivery_date else "—")]
        await alerts._dispatch(kind="supplier_ack" if action == "confirm" else "supplier_query", pr=pseudo_pr, people=people, wa_text=f"{head} | {lead} | Open: {link}",
                               subject=f"[Nishka One] {head}", html=alerts._html(head, lead, rows, "Open the PO", link, tone), settings=settings,
                               notif_title=head[:80], notif_type="proc_supplier_ack" if action == "confirm" else "proc_supplier_query", stage=po.get("status"), po=po, notif_message=lead,
                               email_to_ids=ack_to_ids(po))
    except Exception as e:  # noqa: BLE001
        logger.warning("[po-ack] notify failed: %s", e)
    return await db.proc_purchase_orders.find_one({"po_id": po["po_id"]}, {"_id": 0, "history": 0})


class SupplierReplyIn(BaseModel):
    text: Optional[str] = ""
    intent: Optional[str] = None          # confirm | query
    delivery_date: Optional[str] = None
    note: Optional[str] = ""
    name: Optional[str] = ""              # who replied at the supplier
    received_at: Optional[str] = None     # when the supplier's e-mail arrived — UAE local "YYYY-MM-DDTHH:MM" or ISO
    preview: bool = False                 # only read the pasted reply (AI) — nothing is recorded


def _uae_to_iso(v: str) -> str:
    try:
        d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail="When did the reply arrive? Use a date and time")
    d = (d - alerts.UAE).replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    if d > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise HTTPException(status_code=400, detail="The reply cannot have arrived in the future")
    return d.isoformat()


@router.post("/purchase-orders/{po_id}/supplier-reply")
async def record_supplier_reply(po_id: str, body: SupplierReplyIn, request: Request):
    """pt.582 — the supplier answered the PO e-mail instead of clicking ACCEPT: the team records it on the PO (paste the reply → the AI
    reads it) and the buyer side is told exactly like a click on the e-mail link."""
    from routes.procurement import _ctx, _get_po, _who, can_manage_po, get_po
    from routes.procurement_inbox import OPEN, classify, new_part
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (await can_manage_po(po, actor, caps) or caps["coo"]):
        raise HTTPException(status_code=403, detail="Only procurement, Vibin, 007, the person who raised this PO or the category's PO owner can record the supplier's reply")
    if po["status"] not in OPEN:
        raise HTTPException(status_code=400, detail=f"A {po['status']} purchase order does not need the supplier's acceptance")
    text = new_part(body.text or "")
    if body.preview:
        if not text:
            raise HTTPException(status_code=400, detail="Paste the supplier's e-mail reply first")
        c = await classify(po, "", text)
        return {"intent": c["intent"], "delivery_date": c["delivery_date"], "summary": c["summary"], "how": c["how"]}
    if body.intent not in ("confirm", "query"):
        raise HTTPException(status_code=400, detail="Choose what the supplier said: accepted the PO, or raised a query")
    dd = (body.delivery_date or "").strip()[:10] or None
    if dd and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dd):
        raise HTTPException(status_code=400, detail="Delivery date must be a date")
    note = (body.note or "").strip()[:500]
    if body.intent == "query" and not note:
        raise HTTPException(status_code=400, detail="Write the supplier's query in the note")
    sup = po.get("supplier") or {}
    name = (body.name or "").strip()[:80] or sup.get("contact_person") or sup.get("name") or "Supplier"
    at = _uae_to_iso(body.received_at) if (body.received_at or "").strip() else None
    when = (dd or str(po.get("expected_delivery") or "")[:10] or None) if body.intent == "confirm" else None
    await apply_supplier_ack(po, body.intent, name, when, note, source="email_recorded", by=_who(actor), at=at)
    return {"ok": True, "po": await get_po(po_id, request)}


@router.get("/po-ack/{token}/{fname}")
async def po_ack_pdf(token: str, fname: str):
    """pt.516 — the PO PDF behind the supplier's link (WhatsApp message / confirmation page); no login, same 7-day token."""
    from helpers.po_pdf import build_po_pdf
    from routes.procurement import get_settings, po_pdf_context
    if not fname.lower().endswith(".pdf"):
        raise HTTPException(status_code=404, detail="Not found")
    found, err_page = await _ack_lookup(token)
    if err_page:
        return err_page
    _, po = found
    pdf = build_po_pdf(await po_pdf_context(po, await get_settings()))
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{po.get("number") or "PO"}.pdf"', "Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"})


class WhatsAppIn(BaseModel):
    phone: Optional[str] = None
    mode: str = "link"   # link = wa.me message with PDF link · share = the phone's share sheet with the PDF file


def _wa_supplier_text(po: dict, settings: dict, actor: dict, to: str, emailed: bool) -> str:
    """pt.517 — a short note only (no links — the supplier is outside Nishka One): the PO is in his e-mail, confirm by e-mail."""
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    sup = po.get("supplier") or {}
    mail = f"to your e-mail {to}" if to else "to your e-mail"
    b = bill_of(po)
    if b:   # pt.563
        return (f"Dear {sup.get('contact_person') or sup.get('name') or 'Supplier'},\n"
                f"Our Purchase Order *{po.get('number')}* ({alerts._money(po.get('total'), po.get('currency'))}) for {_bill_ref(b)} {'has been sent' if emailed else 'is being sent'} {mail}.\n"
                f"Please open that e-mail and click the green button *CLICK HERE TO ACCEPT* if it matches your bill — before replying to anything. One click, no login.\n"
                f"Regards,\n{actor.get('name') or 'Procurement'}\n{co}")
    return (f"Dear {sup.get('contact_person') or sup.get('name') or 'Supplier'},\n"
            f"Our Purchase Order *{po.get('number')}* ({alerts._money(po.get('total'), po.get('currency'))}{' incl. VAT' if float(po.get('vat_pct') or 0) else ''}) {'has been sent' if emailed else 'is being sent'} {mail}.\n"
            f"Please open that e-mail and click the green button *CLICK HERE TO ACCEPT THIS PO* — before replying to anything. One click, no login; you can confirm your delivery date there.\n"
            f"Regards,\n{actor.get('name') or 'Procurement'}\n{co}")


@router.post("/purchase-orders/{po_id}/whatsapp-supplier")
async def whatsapp_po_to_supplier(po_id: str, body: WhatsAppIn, request: Request):
    """pt.516 / pt.517 — "Send to supplier" on WhatsApp: a short note ("your PO has been sent to your e-mail — please confirm through the
    e-mail", no links) that opens in the sender's own WhatsApp (wa.me), or the note + PDF for the phone's share sheet. Recorded on the PO;
    the supplier's e-mail reply is read by the procurement inbox watcher."""
    from urllib.parse import quote
    from routes.procurement import _audit, _ctx, _get_po, _hist, _now, _who, can_manage_po, get_po
    from routes.procurement_grnproof import _digits_phone
    from routes.travel_hotel_inbox import _mailbox
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (await can_manage_po(po, actor, caps) or caps["coo"]):
        raise HTTPException(status_code=403, detail="Only procurement, Vibin, 007, the person who raised this PO or the category's PO owner can send it to the supplier")
    if po["status"] == "draft":
        raise HTTPException(status_code=400, detail="Issue the purchase order first (after every approval) — only issued POs go to the supplier")
    if po["status"] not in EMAILABLE:
        raise HTTPException(status_code=400, detail=f"A {po['status']} purchase order cannot be sent to the supplier")
    require_signatures(await signature_status(po), "sent")
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "phone": 1, "whatsapp": 1, "email": 1}) or {}
    phone = _digits_phone(body.phone or "") if (body.phone or "").strip() else _supplier_phone(po, sup)
    mode = body.mode if body.mode in ("send", "share") else "link"
    if mode == "send" and not phone:
        raise HTTPException(status_code=400, detail="Add the supplier's WhatsApp number (on the supplier or in the box) to send from the company WhatsApp")
    mails = po.get("supplier_emails") or []
    to = ", ".join(await supplier_to(po))   # pt.568 — supplier card first
    mailbox = await _mailbox()
    text = _wa_supplier_text(po, settings, actor, to, bool(mails))
    wa_url = f"https://wa.me/{phone}?text={quote(text)}" if phone else f"https://wa.me/?text={quote(text)}"
    rec = {"at": _now(), "by": _who(actor), "phone": phone or None, "mode": mode, "version": int(po.get("version") or 0)}
    if mode == "send":  # pt.518 — one tap: straight from the company WhatsApp number (e& Nexus), nothing opens on the sender's phone
        rec["status"] = await _nexus_send(po, phone, text)
        if rec["status"].startswith("failed"):
            raise HTTPException(status_code=502, detail=f"WhatsApp could not send to +{phone} — {rec['status'][8:] or 'unknown error'}. Check the number, or use the e-mail.")
    how = {"send": f"sent from the company WhatsApp ({rec.get('status')})", "share": "shared from the phone", "link": "note opened in the sender's WhatsApp"}[mode]
    note = (f"PO {how} to {(po.get('supplier') or {}).get('name') or 'the supplier'}" + (f" (+{phone})" if phone else " (contact picked in WhatsApp)")
            + f" — told the PO is in his e-mail{(' ' + to) if to else ''}; asked to confirm through the e-mail")
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$push": {"supplier_whatsapps": rec, "history": _hist(actor, "whatsapp_supplier", note)}, "$set": {"whatsapp_sent_at": rec["at"], "updated_at": _now()}})
    await _audit(actor, "po_whatsapp_supplier", "purchase_order", po_id, po["number"], f"{mode} · +{phone}" if phone else mode, po.get("branch", ""))
    msg = (f"Sent on WhatsApp to +{phone} from the company number" if rec.get("status") == "sent" else f"WhatsApp to +{phone}: {rec.get('status')}") if mode == "send" else ""
    return {"ok": True, "mode": mode, "wa_url": wa_url, "text": text, "phone": phone or None, "to": to or None, "emailed": bool(mails), "mailbox": mailbox, "status": rec.get("status"),
            "message": msg, "filename": f"{po['number']}.pdf", "record": rec, "po": await get_po(po_id, request)}


async def _nexus_send(po: dict, phone: str, text: str) -> str:
    """Company WhatsApp (e& Nexus template text) — QA POs never reach a real number."""
    from routes.procurement_po_approval import _is_test
    from routes.whatsapp_service import send_whatsapp_text
    if await _is_test(po):
        return "skipped (QA PO)"
    try:
        r = await send_whatsapp_text(phone, " ".join(text.split("\n")), context={"module": "routes.procurement_po_docs", "kind": "po_to_supplier", "po_id": po["po_id"]})
    except Exception as e:  # noqa: BLE001
        r = {"success": False, "error": str(e)}
    return "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"


# ─────────────────────────────── pt.352 — confirmation reminders to the supplier · pt.436 — WhatsApp chase ───────────────────────────────
CHASE_MODES = {"once": 1, "three": 3, "forever": None}
ESCALATE_AT_FOREVER = 3  # in "forever" mode the buyer is told after the 3rd reminder, the chase carries on


def ack_max(settings: Optional[dict]) -> Optional[int]:
    """Automatic reminders per PO from the chase mode (once · three · forever=None)."""
    mode = str((settings or {}).get("ack_chase_mode") or "three")
    return CHASE_MODES.get(mode, 3)


def _supplier_phone(po: dict, sup: Optional[dict] = None) -> str:
    from routes.procurement_grnproof import _digits_phone
    c, s = po.get("supplier") or {}, sup or {}   # pt.598 — the supplier's WhatsApp number first, else the mobile
    return _digits_phone(c.get("whatsapp") or s.get("whatsapp") or "") or _digits_phone(c.get("phone") or s.get("phone") or "")


def ack_state(po: dict, now: Optional[datetime] = None, settings: Optional[dict] = None) -> dict:
    """Where the supplier confirmation stands: not requested · awaiting (with reminder count / next auto reminder) · confirmed · query."""
    ack = po.get("supplier_ack") or {}
    mails = po.get("supplier_emails") or []
    sends = sorted(mails + (po.get("supplier_whatsapps") or []), key=lambda r: str(r.get("at") or ""))  # pt.516 — WhatsApp sends count too
    reminders = po.get("supplier_ack_reminders") or []
    auto = [r for r in reminders if r.get("auto")]
    mx = ack_max(settings)
    mode = str((settings or {}).get("ack_chase_mode") or "three")
    esc = po.get("supplier_ack_escalated") or None
    base = {"reminders": len(reminders), "auto_reminders": len(auto), "max": mx, "mode": mode, "after_working_days": ACK_REMIND_AFTER_WD,
            "requested_at": sends[0]["at"] if sends else None, "to": (mails[-1].get("to") if mails else None), "phone": _supplier_phone(po) or None,
            "next_due_at": None, "due": False, "can_remind": False, "escalated": esc}
    if not sends:
        return {**base, "requested": False, "status": "not_requested"}
    if ack.get("status"):
        return {**base, "requested": True, "status": ack["status"]}
    last_at = max([sends[-1]["at"]] + [r["at"] for r in reminders])
    now = now or alerts._now()
    last = alerts._parse(last_at) or now
    waiting = alerts.working_seconds(last, now) / 86400.0
    open_po = po.get("status") in EMAILABLE
    exhausted = mx is not None and len(auto) >= mx
    return {**base, "requested": True, "status": "awaiting", "last_sent_at": last_at, "waiting_days": round(waiting, 1), "exhausted": exhausted, "can_remind": open_po,
            "due": open_po and not exhausted and waiting >= ACK_REMIND_AFTER_WD,
            "next_due_at": None if (exhausted or not open_po) else alerts._iso(alerts._next_working_instant(last, ACK_REMIND_AFTER_WD))}


def _chase_text(po: dict, settings: dict, n: int, to: str = "") -> str:
    """pt.517 — WhatsApp reminder without links: the PO is in the supplier's e-mail, please confirm through the e-mail."""
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    mails = sorted((po.get("supplier_emails") or []) + (po.get("supplier_whatsapps") or []), key=lambda r: str(r.get("at") or ""))
    sent_on = alerts._ddmmyyyy(mails[0]["at"]) if mails else ""
    b = bill_of(po)
    if b:   # pt.563
        return (f"Reminder {n} from {co}: Purchase Order {po.get('number')} ({alerts._money(po.get('total'), po.get('currency'))}) for {_bill_ref(b)}" + (f", sent {sent_on}" if sent_on else "") + ", is still awaiting your acceptance. "
                f"It was sent to your e-mail{(' ' + to) if to else ''} — please open it and click the green button CLICK HERE TO ACCEPT if it matches your bill.")
    return (f"Reminder {n} from {co}: Purchase Order {po.get('number')} ({alerts._money(po.get('total'), po.get('currency'))}" + (f", sent {sent_on}" if sent_on else "") + ") is still awaiting your acceptance. "
            f"It was sent to your e-mail{(' ' + to) if to else ''} — please open it and click the green button CLICK HERE TO ACCEPT THIS PO (one click, no login).")


async def send_ack_reminder(po: dict, settings: dict, actor: Optional[dict] = None, by: str = "system", auto: bool = False) -> dict:
    """Re-send the confirmation request to the supplier — WhatsApp (one-tap link) and / or e-mail (fresh link, PDF attached), per Settings. Recorded on the PO."""
    from helpers.po_pdf import build_po_pdf
    from routes.email_service import send_email_with_attachments
    from routes.procurement import _audit, _hist, _now, po_pdf_context
    from routes.whatsapp_service import send_whatsapp_text
    mails = po.get("supplier_emails") or []
    sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "phone": 1, "whatsapp": 1, "email": 1}) or {}
    to = ", ".join(await supplier_to(po))   # pt.568 — supplier card first
    phone = _supplier_phone(po, sup)
    use_email = settings.get("ack_chase_email", True) and bool(to)
    use_wa = settings.get("ack_chase_whatsapp", True) and bool(phone)
    if not (use_email or use_wa):
        raise HTTPException(status_code=400, detail="No supplier e-mail or WhatsApp number on record for this PO — add one on the supplier card")
    n = len(po.get("supplier_ack_reminders") or []) + 1
    sender = (mails[-1].get("by") if mails else None) or actor or alerts.SYSTEM
    link = await mint_ack_link(po, to or phone)
    co = settings.get("company_name") or "Nishka Jewellery LLC"
    email_status = wa_status = "skipped"
    cc, cc_names = [], []
    if use_email:
        low = {a.strip().lower() for a in to.split(",")}
        for p in await chase_cc_people(po):   # pt.603 — the creator, the requester and the requesting department are copied
            if p.get("email") and p["email"].lower() not in low and p["email"] not in cc:
                cc.append(p["email"])
                cc_names.append(alerts._first(p.get("name")))
        pdf = build_po_pdf(await po_pdf_context(po, settings))
        try:
            subj = f"Reminder {n}: please accept Purchase Order {po['number']} for {_bill_ref(bill_of(po))} — {co}" if po.get("is_bill") else f"Reminder {n}: please confirm Purchase Order {po['number']} — {co}"
            res = await send_email_with_attachments([to], subj, _supplier_html(po, settings, sender, "", cc_names, link, reminder=n), [(f"{po['number']}.pdf", pdf, "application/pdf")], cc=cc or None)
        except Exception as e:  # noqa: BLE001
            res = {"success": False, "error": str(e)}
        email_status = "sent" if res.get("success") else "suppressed" if res.get("suppressed") else f"failed: {res.get('error') or 'unknown'}"
    if use_wa:
        try:
            r = await send_whatsapp_text(phone, _chase_text(po, settings, n, to), context={"module": "routes.procurement_po_docs", "kind": "supplier_ack_chase", "po_id": po["po_id"]})
        except Exception as e:  # noqa: BLE001
            r = {"success": False, "error": str(e)}
        wa_status = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
    outcomes = [s for s in (email_status, wa_status) if s != "skipped"]
    status = "sent" if "sent" in outcomes else "suppressed" if "suppressed" in outcomes else "failed"
    if status == "failed":
        raise HTTPException(status_code=502, detail="Reminder could not be sent: " + " · ".join(outcomes))
    now = _now()
    rec = {"n": n, "at": now, "to": to or None, "phone": phone or None, "status": status, "email": email_status, "whatsapp": wa_status, "by": by, "auto": auto, "day": (alerts._now() + timedelta(hours=4)).date().isoformat(),
           "cc": cc, "cc_names": cc_names}
    chan = " + ".join(c for c, s in (("e-mail", email_status), ("WhatsApp", wa_status)) if s != "skipped")
    note = (f"Confirmation reminder {n} → supplier by {chan}" + (f" (cc {', '.join(cc_names)})" if cc_names and email_status != "skipped" else "") + (" (automatic)" if auto else "")
            + (" — suppressed on preview (Safety Mode)" if status == "suppressed" else ""))
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"supplier_ack_reminders": rec, "history": _hist(actor or alerts.SYSTEM, "supplier_ack_reminder", note)}, "$set": {"updated_at": now}})
    await _audit(actor or alerts.SYSTEM, "po_ack_reminder", "purchase_order", po["po_id"], po.get("number", ""), f"{chan} · #{n} · {status}", po.get("branch", ""))
    po.setdefault("supplier_ack_reminders", []).append(rec)
    return rec


async def escalate_ack(po: dict, settings: dict, n: int) -> dict:
    """pt.436 — the supplier still has not confirmed after the reminders: tell the buyer side, once. pt.603 — the same people who hear of an
    acceptance (creator, requester, the requesting department, Vibin, procurement team): ONE e-mail To creator + requester, the rest CC."""
    from routes.procurement import _audit, _hist, _now
    uniq = await ack_people(po, settings)
    sup_name = (po.get("supplier") or {}).get("name") or "the supplier"
    st = ack_state(po, settings=settings)
    link = f"{alerts._base_url()}/api/portal?page=procurement&route=/purchase-orders/{po['po_id']}"
    head = f"⚠️ No supplier confirmation · {po.get('number')} · {sup_name}"
    lead = (f"{sup_name} has not {'accepted the bill PO' if po.get('is_bill') else 'confirmed the order'} after {n} reminder{'s' if n != 1 else ''} ({st.get('waiting_days', 0)} working days since the last one). "
            + ("The chase continues every 2 working days — " if ack_max(settings) is None else "Automatic reminders are finished — ") + "please call the supplier or re-source.")
    rows = [("Purchase order", po.get("number", "")), ("Supplier", sup_name), ("Sent to", " · ".join(x for x in (st.get("to"), st.get("phone")) if x) or "—"),
            ("Store", po.get("branch", "")), ("Order value", alerts._money(po.get('total'), po.get('currency'))), ("Reminders", str(n))]
    pseudo_pr = {"pr_id": po.get("pr_id"), "number": po.get("pr_number"), "branch": po.get("branch"), "status": po.get("status")}
    sent = await alerts._dispatch(kind="supplier_ack_overdue", pr=pseudo_pr, people=uniq, wa_text=f"{head} | {lead} | Open: {link}", subject=f"[Nishka One] {head}",
                                  html=alerts._html(head, lead, rows, "Open the PO", link, "#B45309"), settings=settings, notif_title=head[:80], notif_type="proc_supplier_ack_overdue",
                                  stage=po.get("status"), po=po, notif_message=lead, email_to_ids=ack_to_ids(po))
    now = _now()
    esc = {"at": now, "after_reminders": n, "people": [{"employee_id": p.get("employee_id"), "name": p.get("name")} for p in uniq]}
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"supplier_ack_escalated": esc, "updated_at": now},
                                                                      "$push": {"history": _hist(alerts.SYSTEM, "supplier_ack_overdue", f"Buyer told: no confirmation after {n} reminder(s) → {', '.join(p.get('name') or '' for p in uniq) or 'nobody'}")}})
    await _audit(alerts.SYSTEM, "po_ack_overdue", "purchase_order", po["po_id"], po.get("number", ""), f"after {n} reminders · {len(uniq)} told", po.get("branch", ""))
    return {**esc, "sent": sent}


async def run_supplier_ack_reminders(force: bool = False, dry_run: bool = False, requested_by: str = "") -> dict:
    """Mon–Sat from 10:00 UAE: e-mailed POs with no supplier confirmation after 2 working days → WhatsApp + e-mail chase (once · 3× · forever per Settings,
    once per PO per day); when the automatic reminders are used up (or after the 3rd in 'forever' mode) the buyer side is told once.
    pt.603 — every reminder e-mail copies the PO creator, the requester and the requesting department; the escalation reaches them too."""
    from routes.procurement import get_settings
    settings = await get_settings()
    now = alerts._now()
    now_uae = now + timedelta(hours=4)
    if not force and (now_uae.weekday() == 6 or now_uae.hour < ACK_REMIND_HOUR_UAE):
        return {"skipped": True, "reason": "Sunday / before 10:00 UAE", "sent": 0}
    day = now_uae.date().isoformat()
    mx = ack_max(settings)
    results, sent, escalated = [], 0, 0
    async for po in db.proc_purchase_orders.find({"status": {"$in": list(EMAILABLE)}, "$or": [{"supplier_emails.0": {"$exists": True}}, {"supplier_whatsapps.0": {"$exists": True}}]}, {"_id": 0, "history": 0}):
        st = ack_state(po, now, settings)
        if st["status"] != "awaiting":
            continue
        base = {"po_id": po["po_id"], "number": po.get("number"), "branch": po.get("branch"), "supplier": (po.get("supplier") or {}).get("name"), "to": st["to"], "phone": st["phone"],
                "waiting_days": st["waiting_days"], "reminders": st["auto_reminders"], "escalated": bool(st["escalated"])}
        if st["exhausted"] and not st["escalated"] and not dry_run:  # mode lowered later, or an old PO: tell the buyer now
            await escalate_ack(po, settings, st["auto_reminders"])
            escalated += 1
            results.append({**base, "skipped": "exhausted", "escalated_now": True})
            continue
        if not st["due"]:
            results.append({**base, "skipped": "exhausted" if st["exhausted"] else f"next reminder {alerts._ddmmyyyy(st['next_due_at'])}"})
            continue
        if not force and any(r.get("day") == day for r in po.get("supplier_ack_reminders") or []):
            results.append({**base, "skipped": "already reminded today"})
            continue
        if dry_run:
            results.append({**base, "would_send": True})
            continue
        try:
            rec = await send_ack_reminder(po, settings, by=requested_by or "scheduler", auto=True)
            sent += 1
            n_auto = len([r for r in po.get("supplier_ack_reminders") or [] if r.get("auto")])
            row = {**base, "sent": rec}
            if not st["escalated"] and ((mx is not None and n_auto >= mx) or (mx is None and n_auto >= ESCALATE_AT_FOREVER)):
                row["escalation"] = await escalate_ack(po, settings, n_auto)
                escalated += 1
            results.append(row)
        except HTTPException as e:
            results.append({**base, "error": e.detail})
    mode_txt = {"once": "1 automatic reminder", "three": "max 3 automatic reminders", "forever": "reminders continue until confirmed (buyer told after the 3rd)"}[str(settings.get("ack_chase_mode") or "three") if str(settings.get("ack_chase_mode") or "three") in CHASE_MODES else "three"]
    chan = " + ".join(c for c, on in (("WhatsApp", settings.get("ack_chase_whatsapp", True)), ("e-mail", settings.get("ack_chase_email", True))) if on) or "no channel enabled"
    return {"day": day, "checked": len(results), "sent": sent, "escalated": escalated, "dry_run": dry_run, "results": results, "ran_at": alerts._iso(now),
            "rule": f"e-mailed POs without a supplier confirmation · chased by {chan} after {ACK_REMIND_AFTER_WD} working days (Mon–Sat) · {mode_txt} · from {ACK_REMIND_HOUR_UAE:02d}:00 UAE · reminder e-mails copy the PO creator, the requester and the requesting department"}


@router.get("/ack-chase/awaiting")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def ack_chase_awaiting(request: Request):
    """pt.436 — the 'Awaiting confirmation' board: every open PO whose confirmation is still outstanding, plus recent supplier replies."""
    from routes.procurement import _branch_filter, _ctx
    actor, settings, caps = await _ctx(request)
    if not (caps["admin"] or caps["procurement"] or caps["finance"] or caps["manager"]):
        raise HTTPException(status_code=403, detail="Procurement, finance, admins or store managers only")
    filt = {"$and": [_branch_filter(actor, caps), {"status": {"$in": list(EMAILABLE)}}, {"$or": [{"supplier_emails.0": {"$exists": True}}, {"supplier_whatsapps.0": {"$exists": True}}]}]}
    now = alerts._now()
    awaiting, responded = [], []
    for po in await db.proc_purchase_orders.find(filt, {"_id": 0, "history": 0}).sort("updated_at", -1).to_list(600):
        st = ack_state(po, now, settings)
        row = {"po_id": po["po_id"], "number": po.get("number"), "pr_id": po.get("pr_id"), "pr_number": po.get("pr_number"), "branch": po.get("branch"), "supplier": (po.get("supplier") or {}).get("name"),
               "total": po.get("total"), "expected_delivery": po.get("expected_delivery"), "status": po.get("status"), "ack": st, "created_by": po.get("created_by"),
               "can_remind": st["status"] == "awaiting" and st["can_remind"] and (caps["procurement"] or caps["admin"] or str((po.get("created_by") or {}).get("employee_id")) == str(actor.get("employee_id")))}
        if st["status"] == "awaiting":
            awaiting.append(row)
        elif st["status"] in ("confirmed", "query") and (po.get("supplier_ack") or {}).get("at", "") >= alerts._iso(now - timedelta(days=14)):
            row["responded"] = po.get("supplier_ack")
            responded.append(row)
    awaiting.sort(key=lambda r: -(r["ack"].get("waiting_days") or 0))
    responded.sort(key=lambda r: (r.get("responded") or {}).get("at") or "", reverse=True)
    mode = str(settings.get("ack_chase_mode") or "three")
    return {"awaiting": awaiting, "responded": responded, "count": len(awaiting), "overdue": sum(1 for r in awaiting if r["ack"].get("waiting_days", 0) >= ACK_REMIND_AFTER_WD),
            "escalated": sum(1 for r in awaiting if r["ack"].get("escalated")), "mode": mode, "max": ack_max(settings), "after_working_days": ACK_REMIND_AFTER_WD,
            "whatsapp": bool(settings.get("ack_chase_whatsapp", True)), "email": bool(settings.get("ack_chase_email", True))}


@router.get("/ack-reminders/status")
async def ack_reminders_status(request: Request):
    await alerts._gate(request)
    preview = await run_supplier_ack_reminders(force=True, dry_run=True)
    return {"rule": preview["rule"], "pending": [r for r in preview["results"] if r.get("would_send")], "waiting": preview["results"]}


@router.post("/ack-reminders/run-now")
async def ack_reminders_run_now(body: alerts.RunIn, request: Request):
    actor, settings, caps = await alerts._gate(request)
    return await run_supplier_ack_reminders(force=True, dry_run=bool(body.dry_run), requested_by=str(actor.get("employee_id") or ""))


@router.post("/purchase-orders/{po_id}/ack/remind")
async def remind_supplier_ack(po_id: str, request: Request):
    """Manual “Remind supplier” from the PO page — procurement / admin / the person who raised the PO."""
    from routes.procurement import _ctx, _get_po, get_po
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (caps["procurement"] or caps["admin"] or str((po.get("created_by") or {}).get("employee_id")) == str(actor.get("employee_id"))):
        raise HTTPException(status_code=403, detail="Only procurement or the person who raised this PO can remind the supplier")
    st = ack_state(po, settings=settings)
    if st["status"] == "not_requested":
        raise HTTPException(status_code=400, detail="E-mail the PO to the supplier first — the confirmation request goes with it")
    if st["status"] in ("confirmed", "query"):
        raise HTTPException(status_code=400, detail=f"The supplier has already responded ({st['status']})")
    if not st["can_remind"]:
        raise HTTPException(status_code=400, detail=f"A {po.get('status')} purchase order needs no confirmation")
    rec = await send_ack_reminder(po, settings, actor, by=str(actor.get("employee_id") or ""))
    chan = " + ".join(c for c, s in (("e-mail", rec.get("email")), ("WhatsApp", rec.get("whatsapp"))) if s and s != "skipped")
    return {"ok": True, "record": rec, "message": f"Reminder {rec['n']} sent to the supplier by {chan}" + (" (suppressed on preview)" if rec["status"] == "suppressed" else ""), "po": await get_po(po_id, request)}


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
                     "date": po.get("po_date") or po.get("issued_at") or po.get("created_at"), "created_at": po.get("created_at"), "issued_at": po.get("issued_at"), "total": po.get("total"), "currency": po.get("currency") or "AED",
                     "version": int(po.get("version") or 0), "received_pct": _receive_pct(po), "expected_delivery": po.get("expected_delivery"), "delivery": alerts.delivery_state(po, lead=lead),
                     "emailed": {"at": last["at"], "to": last.get("to"), "status": last.get("status"), "by": (last.get("by") or {}).get("name"), "version": last.get("version")} if last else None,
                     "email_count": len(mails), "supplier_ack": po.get("supplier_ack"), "lines_brief": alerts._po_lines_brief(po), "requested_by": (po.get("requested_by") or {}).get("name"), "line_count": len(po.get("lines") or [])})
    card = await _supplier_scorecard(scope, settings)
    sc = next((s for s in card["suppliers"] if s["supplier_id"] == supplier_id), None) or {}
    counted = [r for r in rows if r["status"] not in ("draft", "cancelled")]
    summary = {"po_count": len(counted), "open": sum(1 for r in rows if r["status"] in ("issued", "partially_received")), "spend": _r2(sum(float(r.get("total") or 0) for r in counted)),
               "last_po_at": rows[0]["date"] if rows else None, "emailed": sum(1 for r in rows if r.get("emailed")), "confirmed": sum(1 for r in rows if (r.get("supplier_ack") or {}).get("status") == "confirmed"),
               "overdue": sum(1 for r in rows if (r["delivery"].get("days_to_due") or 0) < 0)}
    return {"supplier": sup, "purchase_orders": rows, "scorecard": {k: sc.get(k) for k in ("on_time_pct", "avg_days_late", "price_variance_pct", "grade", "rated_deliveries", "invoice_count", "mismatch_count", "overdue_open")},
            "tolerance_pct": card["tolerance_pct"], "legend": card["legend"], "summary": summary}
