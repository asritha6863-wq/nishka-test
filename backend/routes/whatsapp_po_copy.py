"""pt.379 — PO copy from WhatsApp: the recorder replies to the "PO copy missing" reminder with a photo / PDF of the PO and it lands on the
request as the `po` attachment automatically.
  POST /api/whatsapp/engati/inbound-webhook?token=…   ← ConnectPanels / Engati "incoming message" webhook (same secret as the status webhook)
  GET  /api/procurement/deliveries/po-copy-inbox       ← admin view: webhook URL + recent inbound events (parsed or not) for tuning
Provider payloads differ (Kaleyra / Meta / Twilio shapes under Engati), so the parser is tolerant: it walks the JSON for a sender phone, a
caption / text and a media URL (image / pdf). Every event is kept in `whatsapp_inbound_inbox`, parsed or not, exactly like the status webhook."""
import json
import logging
import mimetypes
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Request
from starlette.datastructures import UploadFile as StarletteUploadFile

from database import db
from helpers.email_settings import normalize_phone_intl
from routes import procurement_quotescan as quotescan

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["WhatsApp inbound"])
INBOX = "whatsapp_inbound_inbox"
PR_RX = re.compile(r"\bPR-\d{4}-\d{3,6}\b", re.I)
PO_WORDS = ("po", "purchase order", "copy")
PHONE_KEYS = ("from", "phone", "phonenumber", "phone_number", "sender", "mobile", "wa_id", "waid", "msisdn", "customer_phone", "user_phone", "contact")
TEXT_KEYS = ("text", "caption", "body", "message_text", "msg", "content", "title")
URL_KEYS = ("media_url", "mediaurl", "url", "link", "file_url", "fileurl", "attachment_url", "image_url", "document_url", "payload_url", "media")
MEDIA_EXT = {"jpg", "jpeg", "png", "webp", "heic", "pdf"}


def _walk(o: Any, depth: int = 0):
    if depth > 8:
        return
    if isinstance(o, dict):
        for k, v in o.items():
            yield str(k).lower(), v
            yield from _walk(v, depth + 1)
    elif isinstance(o, list):
        for v in o[:50]:
            yield from _walk(v, depth + 1)


def _phone_like(v) -> Optional[str]:
    s = str(v or "").strip()
    digits = re.sub(r"\D", "", s)
    return normalize_phone_intl(s) if 9 <= len(digits) <= 15 and not re.search(r"[a-zA-Z]", s) else None


def _is_media_url(u: str) -> bool:
    if not isinstance(u, str) or not u.lower().startswith("http"):
        return False
    path = u.split("?")[0].lower()
    return any(path.endswith("." + e) for e in MEDIA_EXT) or any(w in u.lower() for w in ("media", "image", "attachment", "document", "file", "whatsapp", "mmg"))


def parse_inbound(body: Any) -> dict:
    """{phone, text, media_url, media_type, pr_numbers} — best effort across provider shapes."""
    phone = text = media = mtype = None
    for k, v in _walk(body):
        if phone is None and k in PHONE_KEYS:
            if isinstance(v, dict):
                phone = _phone_like(v.get("phone") or v.get("number") or v.get("id") or v.get("wa_id"))
            else:
                phone = _phone_like(v)
        if text is None and k in TEXT_KEYS and isinstance(v, str) and v.strip() and not v.lower().startswith("http"):
            text = v.strip()[:500]
        if text is None and k in TEXT_KEYS and isinstance(v, dict) and isinstance(v.get("body"), str):
            text = v["body"].strip()[:500]
        if media is None and k in URL_KEYS:
            cand = v.get("url") or v.get("link") if isinstance(v, dict) else v
            if _is_media_url(cand):
                media = cand
        if mtype is None and k in ("mime_type", "mimetype", "content_type", "media_type") and isinstance(v, str):
            mtype = v
        if media is None and k in ("image", "document", "file") and isinstance(v, dict):
            cand = v.get("url") or v.get("link") or v.get("media_url")
            if _is_media_url(cand):
                media, mtype = cand, mtype or v.get("mime_type")
    if media is None:  # last resort: any http url that looks like a file
        for _, v in _walk(body):
            if isinstance(v, str) and _is_media_url(v) and re.search(r"\.(jpe?g|png|webp|heic|pdf)(\?|$)", v, re.I):
                media = v
                break
    return {"phone": phone, "text": text, "media_url": media, "media_type": mtype, "pr_numbers": [m.upper() for m in PR_RX.findall(text or "")]}


async def _employee_by_phone(phone: str) -> Optional[dict]:
    """Stored numbers come in every format ('+971 50 937 9000', '0509379000'); compare normalised international forms."""
    want = normalize_phone_intl(phone)
    if not want:
        return None
    tail = re.sub(r"\D", "", want)[-9:]
    async for u in db.users.find({"is_active": {"$ne": False}, "$or": [{"official_mobile": {"$exists": True, "$ne": ""}}, {"mobile_number": {"$exists": True, "$ne": ""}}, {"personal_mobile": {"$exists": True, "$ne": ""}}]},
                                 {"_id": 0, "employee_id": 1, "name": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1}):
        for k in ("official_mobile", "mobile_number", "personal_mobile"):
            n = normalize_phone_intl(u.get(k)) if u.get(k) else ""
            if n and (n == want or re.sub(r"\D", "", n)[-9:] == tail):
                return {"employee_id": u["employee_id"], "name": u.get("name") or u["employee_id"]}
    return None


async def _candidates(eid: str, pr_numbers: list) -> list:
    """Open ERP-recorded POs by this person still missing the PO copy — most recently nudged first; a PR number in the caption pins one."""
    q = {"external_po.po_number": {"$exists": True}, "status": {"$nin": ["closed", "cancelled", "rejected", "draft"]}}
    if pr_numbers:
        q["number"] = {"$in": pr_numbers}
    else:
        q["external_po.by.employee_id"] = eid
    rows = await db.proc_requisitions.find(q, {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "external_po": 1, "attachments": 1, "po_copy_nudge": 1, "updated_at": 1}).to_list(50)
    rows = [r for r in rows if not any(a.get("kind") == "po" for a in r.get("attachments") or [])]
    rows.sort(key=lambda r: ((r.get("po_copy_nudge") or {}).get("at") or "", (r.get("external_po") or {}).get("at") or ""), reverse=True)
    return rows


async def _download(url: str, cfg: dict) -> Optional[tuple]:
    headers = {}
    if cfg.get("api_key") and any(h in url for h in ("engati", "connectpanels")):
        headers["Authorization"] = f"Basic {cfg['api_key']}"
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
            r = await c.get(url, headers=headers)
        if r.status_code != 200 or not r.content:
            return None
        ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower() or "application/octet-stream"
        ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic", "application/pdf": "pdf"}.get(ctype) or (url.split("?")[0].rsplit(".", 1)[-1].lower() if "." in url.split("?")[0].rsplit("/", 1)[-1] else "jpg")
        return r.content, ctype, ext
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] media download failed: %s", e)
        return None


async def _reply(phone: str, text: str) -> dict:
    from routes.whatsapp_engati import send_whatsapp_notification
    try:
        return await send_whatsapp_notification(phone, text)
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] reply failed: %s", e)
        return {"success": False, "error": str(e)}


async def _quote_scan_inbound(emp: dict, phone: str, media: str, pr_numbers: list) -> dict:
    """pt.434 — download the quotation the procurement member sent, read it, reply with the review link."""
    from routes import procurement_catalog as catalog
    from routes.whatsapp_engati import get_engati_config
    got = await _download(media, (await get_engati_config()) or {})
    if not got:
        await _reply(phone, "I couldn't download the quotation. Please try again or upload it in the app (Procurement → Scan quotation).")
        return {"outcome": "download_failed", "employee_id": emp["employee_id"], "kind": "quote"}
    data, ctype, ext = got
    if ext not in {"pdf", "jpg", "jpeg", "png", "webp", "heic"} or len(data) > catalog.MAX_FILE_MB * 1024 * 1024:
        await _reply(phone, f"That file type / size isn't accepted (PDF or photo up to {catalog.MAX_FILE_MB} MB). Please resend the quotation.")
        return {"outcome": "rejected_file", "employee_id": emp["employee_id"], "kind": "quote"}
    res = await quotescan.from_whatsapp(emp, data, ctype, ext)
    await _reply(phone, res["reply"])
    return {"outcome": "quote_scanned" if res["scan"] else "quote_unreadable", "employee_id": emp["employee_id"], "scan_id": (res["scan"] or {}).get("scan_id"), "kind": "quote"}


async def handle_inbound(parsed: dict, raw_ref: Optional[str] = None) -> dict:
    """Attach the media to the right request as the PO copy; always tells the sender what happened."""
    from routes import procurement_catalog as catalog
    from routes.procurement import _now, _hist
    from routes.whatsapp_engati import get_engati_config
    phone = parsed.get("phone")
    if not phone:
        return {"outcome": "no_phone"}
    emp = await _employee_by_phone(phone)
    if not emp:
        return {"outcome": "unknown_sender"}
    media = parsed.get("media_url")
    pr_numbers = parsed.get("pr_numbers") or []
    if not media:
        if pr_numbers or any(w in (parsed.get("text") or "").lower() for w in PO_WORDS):
            await _reply(phone, "To attach a PO copy, send the photo or PDF of the PO as an attachment (add the PR number, e.g. PR-2026-0103, as the caption if you have several open).")
            return {"outcome": "no_media", "employee_id": emp["employee_id"]}
        return {"outcome": "ignored_text", "employee_id": emp["employee_id"]}
    cands = await _candidates(emp["employee_id"], pr_numbers)
    # pt.434 — a procurement member sending a supplier quotation (caption says "quote…" / "proforma", or no PO copy is awaited) → scan → review link
    text_l = (parsed.get("text") or "").lower()
    wants_quote = any(w in text_l for w in ("quot", "proforma", "new po", "create po", "make po"))
    if wants_quote or (not cands and not pr_numbers and await quotescan.is_procurement_member(emp["employee_id"])):
        return await _quote_scan_inbound(emp, phone, media, pr_numbers)
    if not cands:
        await _reply(phone, f"Thanks {emp['name'].split(' ')[0]} — I couldn't find a purchase order recorded by you that is still missing its copy" + (f" for {', '.join(pr_numbers)}" if pr_numbers else "") + ". If it is someone else's request, send the photo with its PR number as the caption.")
        return {"outcome": "no_candidate", "employee_id": emp["employee_id"]}
    if len(cands) > 1 and not pr_numbers:
        opts = " · ".join(f"{c['number']} ({(c.get('external_po') or {}).get('po_number')})" for c in cands[:4])
        await _reply(phone, f"You have {len(cands)} POs waiting for a copy: {opts}. Please resend the photo with the PR number as the caption, e.g. {cands[0]['number']}.")
        return {"outcome": "ambiguous", "employee_id": emp["employee_id"], "candidates": [c["number"] for c in cands]}
    pr = cands[0]
    got = await _download(media, (await get_engati_config()) or {})
    if not got:
        await _reply(phone, f"I couldn't download the file for {pr['number']}. Please try again or attach it in the app.")
        return {"outcome": "download_failed", "pr": pr["number"]}
    data, ctype, ext = got
    if ext not in catalog.ALLOWED_EXT or len(data) > catalog.MAX_FILE_MB * 1024 * 1024:
        await _reply(phone, f"That file type / size isn't accepted (PDF or photo up to {catalog.MAX_FILE_MB} MB). Please resend for {pr['number']}.")
        return {"outcome": "rejected_file", "pr": pr["number"]}
    actor = {"employee_id": emp["employee_id"], "name": emp["name"]}
    po_no = (pr.get("external_po") or {}).get("po_number") or "PO"
    up = StarletteUploadFile(filename=f"{po_no}-whatsapp.{ext}", file=__import__("io").BytesIO(data), headers={"content-type": ctype or mimetypes.guess_type(f"x.{ext}")[0] or "application/octet-stream"})
    stored = await catalog._store(up, actor, pr["pr_id"])
    att = {"file_id": stored["file_id"], "name": stored["name"], "size": stored["size"], "content_type": stored["content_type"], "kind": "po", "by": actor, "at": _now(), "source": "whatsapp"}
    await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"attachments": att, "history": _hist(actor, "attachment_added", f"PO copy for {po_no} received on WhatsApp")},
                                                                   "$set": {"updated_at": _now(), "po_copy_nudge.resolved_at": _now(), "po_copy_nudge.resolved_via": "whatsapp"}})
    await _reply(phone, f"✅ Got it — attached as the PO copy to {pr['number']} ({po_no}). No more reminders for this one. Thank you!")
    return {"outcome": "attached", "pr": pr["number"], "pr_id": pr["pr_id"], "file_id": stored["file_id"], "employee_id": emp["employee_id"]}


@router.get("/whatsapp/engati/inbound-webhook")
async def inbound_verify(request: Request):
    from fastapi.responses import PlainTextResponse
    ch = request.query_params.get("hub.challenge") or request.query_params.get("challenge")
    return PlainTextResponse(ch) if ch else {"ok": True, "endpoint": "engati-inbound-webhook"}


@router.post("/whatsapp/engati/inbound-webhook")
async def inbound_webhook(request: Request):
    from routes.whatsapp_engati import get_engati_config
    cfg = await get_engati_config() or {}
    required = cfg.get("webhook_token")
    auth = request.headers.get("authorization") or ""
    presented = request.query_params.get("token") or request.headers.get("x-webhook-token") or (auth[7:] if auth.lower().startswith("bearer ") else "") or ""
    token_ok = (not required) or presented == required
    raw = ""
    body: Any = None
    try:
        raw = (await request.body()).decode("utf-8", "replace")[:8000]
        body = json.loads(raw) if raw.strip() else None
    except Exception:  # noqa: BLE001
        body = None
    parsed = parse_inbound(body) if token_ok and body is not None else {}
    result = {"outcome": "bad_token" if not token_ok else "unparsed"}
    if token_ok and parsed.get("phone"):
        try:
            result = await handle_inbound(parsed)
        except Exception as e:  # noqa: BLE001
            logger.exception("[wa-inbound] handling failed")
            result = {"outcome": "error", "error": str(e)[:200]}
    try:
        ph = parsed.get("phone") or ""
        await db[INBOX].insert_one({"received_at": datetime.now(timezone.utc).isoformat(), "token_ok": token_ok, "phone": (ph[:5] + "…" + ph[-3:]) if ph else None,
                                    "text": (parsed.get("text") or "")[:200], "media": bool(parsed.get("media_url")), "pr_numbers": parsed.get("pr_numbers") or [], "result": result, "raw": raw[:3000],
                                    "ip": (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "") or "").split(",")[0].strip()})
        cnt = await db[INBOX].estimated_document_count()
        if cnt > 400:
            old = await db[INBOX].find({}, {"_id": 1}).sort("received_at", 1).limit(cnt - 300).to_list(200)
            if old:
                await db[INBOX].delete_many({"_id": {"$in": [d["_id"] for d in old]}})
    except Exception as e:  # noqa: BLE001
        logger.warning("[wa-inbound] inbox write failed: %s", e)
    return {"ok": True, "outcome": result.get("outcome")}


@router.get("/procurement/deliveries/po-copy-inbox")
async def po_copy_inbox(request: Request, limit: int = 15):
    from routes.procurement_alerts import _gate
    from routes.whatsapp_engati import get_engati_config, webhook_public_url
    await _gate(request)
    cfg = await get_engati_config() or {}
    url = webhook_public_url(cfg.get("webhook_token") or "")
    rows = await db[INBOX].find({}, {"_id": 0, "raw": 0}).sort("received_at", -1).limit(max(1, min(limit, 50))).to_list(50)
    return {"webhook_url": url.replace("delivery-webhook", "inbound-webhook") if url else None,
            "hint": "Paste this URL (keep ?token=…) into ConnectPanels → Configure → Deployment → WhatsApp → Incoming message / User message webhook. Staff then reply to the reminder with a photo of the PO.",
            "recent": rows, "attached_30d": await db.proc_requisitions.count_documents({"attachments": {"$elemMatch": {"kind": "po", "source": "whatsapp"}}})}
