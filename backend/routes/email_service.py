"""
Email Service - Handles all email sending for Nishka One.
Uses Microsoft 365 SMTP (smtp.office365.com:587).
Configuration stored in DB and managed via Admin Portal.
"""
from fastapi import APIRouter, HTTPException, Query, Body, Request
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
import logging
import asyncio
import os
import sys

from database import db
from helpers.session_auth import require_admin

_ADMIN_PAGES = ("email-settings", "notification-center")   # admin-portal pages that own the mail set-up

router = APIRouter(prefix="/api/email", tags=["Email Service"])
logger = logging.getLogger(__name__)


def _is_preview_pod() -> bool:
    """v213.232 — True on preview/fork pods (SAFETY_MODE=true), False on the live
    Render service. Preview pods share the production DB + SMTP creds and run the
    same schedulers, so they must NOT send real emails (dead preview links)."""
    return os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")

EMAIL_CONFIG_COL = "email_config"
EMAIL_LOG_COL = "email_log"

DEFAULT_CONFIG = {
    "smtp_server": "smtp.office365.com",
    "smtp_port": 587,
    "sender_email": "",
    "sender_password": "",
    "sender_name": "Nishka One",
    "use_tls": True,
    "is_configured": False
}


async def get_email_config():
    """Get email configuration from DB."""
    doc = await db[EMAIL_CONFIG_COL].find_one({}, {"_id": 0})
    if doc:
        return doc
    return DEFAULT_CONFIG.copy()


# ---------------------------------------------------------------- HTTPS mail API (hosts that block SMTP ports)
# Render's free web services cannot open outbound connections on ports 25 / 465 / 587, so SMTP mail never leaves.
# With RESEND_API_KEY (or BREVO_API_KEY) set, every e-mail goes through that service's HTTPS API instead (port 443).
# The sender must be on a domain verified with the service: MAIL_FROM (e.g. "Nishka HR <hr@nishkajewellery.com>")
# or, if empty, the sender saved in Email Settings. Resend wins when both keys are set.
RESEND_URL = "https://api.resend.com/emails"
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _mail_provider() -> str:
    if (os.environ.get("RESEND_API_KEY") or "").strip():
        return "resend"
    if (os.environ.get("BREVO_API_KEY") or "").strip():
        return "brevo"
    return ""


def _mail_api_key() -> str:
    p = _mail_provider()
    return (os.environ.get("RESEND_API_KEY" if p == "resend" else "BREVO_API_KEY") or "").strip() if p else ""


def _sender(config: dict) -> dict:
    """{name, email} from MAIL_FROM ('Name <a@b.c>' or 'a@b.c'), else from the saved Email Settings."""
    raw = (os.environ.get("MAIL_FROM") or "").strip()
    if raw:
        if "<" in raw and raw.endswith(">"):
            name, _, addr = raw[:-1].partition("<")
            return {"name": name.strip().strip('"') or config.get("sender_name") or "Nishka One", "email": addr.strip()}
        return {"name": config.get("sender_name") or "Nishka One", "email": raw}
    return {"name": config.get("sender_name") or "Nishka One", "email": config.get("sender_email") or ""}


def _mail_ready(config: dict) -> bool:
    if _mail_api_key():
        return bool(_sender(config)["email"])
    return bool(config.get("is_configured") and config.get("sender_email") and config.get("sender_password"))


async def _api_send(config: dict, to_emails: list, cc, subject: str, html_body: str, files=None, inline=None) -> dict:
    """Send one message through Resend or Brevo. files = [(filename, bytes, mime)]; inline = [(content_id, bytes, subtype)]
    (Resend shows them in the body through cid:; Brevo has no cid images, so they go as plain attachments)."""
    import base64
    import httpx
    provider = _mail_provider()
    clean = lambda n: n.encode("ascii", "ignore").decode("ascii") or "file.bin"   # noqa: E731
    b64 = lambda b: base64.b64encode(b).decode()                                 # noqa: E731
    files, inline = list(files or []), list(inline or [])
    if provider == "resend":
        snd = _sender(config)
        body = {"from": f"{snd['name']} <{snd['email']}>", "to": to_emails, "subject": subject, "html": html_body}
        if cc:
            body["cc"] = cc
        att = [{"filename": clean(n), "content": b64(b)} for n, b, _m in files]
        att += [{"filename": f"{cid}.{st or 'png'}", "content": b64(d), "content_id": cid} for cid, d, st in inline]
        if att:
            body["attachments"] = att
        url, headers = RESEND_URL, {"Authorization": f"Bearer {_mail_api_key()}"}
    else:
        files += [(f"{cid}.{st or 'png'}", d, f"image/{st or 'png'}") for cid, d, st in inline]
        body = {"sender": _sender(config), "to": [{"email": e} for e in to_emails], "subject": subject, "htmlContent": html_body}
        if cc:
            body["cc"] = [{"email": e} for e in cc]
        if files:
            body["attachment"] = [{"name": clean(n), "content": b64(b)} for n, b, _m in files]
        url, headers = BREVO_URL, {"api-key": _mail_api_key()}
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(url, json=body, headers={**headers, "accept": "application/json"})
        if r.status_code >= 300:
            try:
                why = r.json().get("message") or r.text
            except Exception:  # noqa: BLE001
                why = r.text
            res = {"success": False, "error": f"Mail API error {r.status_code}: {str(why)[:200]}"}
        else:
            res = {"success": True, "message": f"Email sent to {len(to_emails) + len(cc or [])} recipient(s)"}
    except Exception as e:  # noqa: BLE001
        res = {"success": False, "error": f"Mail API not reachable: {str(e)[:200]}"}
    try:  # the Message Log shows every e-mail and, when one fails, why
        await db[EMAIL_LOG_COL].insert_one({"to": to_emails, "cc": cc or [], "subject": subject, "status": "sent" if res["success"] else "failed", "via": provider,
                                            **({"attachment_filename": ", ".join(n for n, _b, _m in files)} if files else {}),
                                            **({} if res["success"] else {"error": res["error"][:300]}), "sent_at": datetime.now(timezone.utc).isoformat()})
    except Exception:  # noqa: BLE001
        pass
    if not res["success"]:
        logger.warning("[email] %s (to %s)", res["error"], to_emails)
    return res


def _flat(addrs) -> list:
    """pt.568 — 'a@x.com, b@y.com' entries (a supplier card with several e-mails) become separate recipients."""
    import re as _re
    return list(dict.fromkeys(a.strip() for x in (addrs or []) for a in _re.split(r"[,;\s]+", str(x or "")) if "@" in a))


async def _monday_hold(fn: str, to: list, cc, subject: str, html: str, caller: str, attachments=None, inline=None) -> tuple:
    """pt.605 — a store head's copy on a Monday waits for Tuesday 10:00 UAE (helpers/store_head_hold); the rest goes now."""
    try:
        from helpers import store_head_hold
        return await store_head_hold.hold_email(fn, to, cc, subject, html, caller, attachments=attachments, inline=inline)
    except Exception as e:  # noqa: BLE001
        logger.warning("[store-head-hold] e-mail check failed: %s", e)
        return to, cc, None


async def send_email(to_emails: List[str], subject: str, html_body: str, cc: List[str] = None, inline_images: Optional[List[tuple]] = None) -> dict:
    """Send an email using configured SMTP settings. inline_images (pt.594): [(content_id, bytes, 'png'|'jpeg')] → <img src="cid:content_id">."""
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    to_emails, cc = _flat(to_emails), (_flat(cc) or None)
    from helpers import delivery_trial  # pt.531 — scheduled-job trial: goes to the trial person only
    if delivery_trial.active():
        return await delivery_trial.email(to_emails, subject, html_body, cc=cc)
    to_emails, cc, held = await _monday_hold("send_email", to_emails, cc, subject, html_body, sys._getframe(1).f_globals.get("__name__", ""), inline=inline_images)
    if held and not to_emails:
        return {"success": True, "held": True, "message": "Store head on a Monday — held for Tuesday 10:00 UAE"}
    config = await get_email_config()

    if not _mail_ready(config):
        return {"success": False, "error": "Email not configured. Set up SMTP credentials in Admin Portal (or RESEND_API_KEY + MAIL_FROM on the server)."}

    if _is_preview_pod():
        logger.warning("[email] SAFETY_MODE active — email to %s SUPPRESSED (preview/non-prod pod)", to_emails)
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview"}

    if _mail_api_key():
        return await _api_send(config, to_emails, cc, subject, html_body, inline=inline_images)

    try:
        msg = MIMEMultipart("related" if inline_images else "alternative")
        msg["Subject"] = subject
        msg["From"] = f"{config.get('sender_name', 'Nishka One')} <{config['sender_email']}>"
        msg["To"] = ", ".join(to_emails)
        if cc:
            msg["Cc"] = ", ".join(cc)

        if inline_images:
            from email.mime.image import MIMEImage
            alt = MIMEMultipart("alternative")
            alt.attach(MIMEText(html_body, "html"))
            msg.attach(alt)
            for cid, data, subtype in inline_images:
                img = MIMEImage(data, _subtype=subtype or "png")
                img.add_header("Content-ID", f"<{cid}>")
                img.add_header("Content-Disposition", "inline", filename=f"{cid}.{subtype or 'png'}")
                msg.attach(img)
        else:
            msg.attach(MIMEText(html_body, "html"))

        all_recipients = to_emails + (cc or [])

        def _send():
            context = ssl.create_default_context()
            with smtplib.SMTP(config["smtp_server"], config["smtp_port"], timeout=30) as server:
                if config.get("use_tls", True):
                    server.starttls(context=context)
                server.login(config["sender_email"], config["sender_password"])
                server.sendmail(config["sender_email"], all_recipients, msg.as_string())

        await asyncio.to_thread(_send)

        # Log the email
        await db[EMAIL_LOG_COL].insert_one({
            "to": to_emails,
            "cc": cc or [],
            "subject": subject,
            "status": "sent",
            "sent_at": datetime.now(timezone.utc).isoformat()
        })

        return {"success": True, "message": f"Email sent to {len(all_recipients)} recipients"}

    except smtplib.SMTPAuthenticationError:
        res = {"success": False, "error": "Authentication failed. Check email/password. Ensure SMTP is enabled in Microsoft 365."}
    except smtplib.SMTPException as e:
        res = {"success": False, "error": f"SMTP error: {str(e)}"}
    except Exception as e:
        logger.error(f"Email send error: {e}", exc_info=True)
        res = {"success": False, "error": f"Failed to send: {str(e)}"}
    try:  # pt.532 — failures are logged too (Message Log shows why an e-mail did not go)
        await db[EMAIL_LOG_COL].insert_one({"to": to_emails, "cc": cc or [], "subject": subject, "status": "failed", "error": res["error"][:300],
                                            "sent_at": datetime.now(timezone.utc).isoformat()})
    except Exception:  # noqa: BLE001
        pass
    return res


async def send_email_with_attachment(
    to_emails: List[str],
    subject: str,
    html_body: str,
    attachment_bytes: bytes,
    attachment_filename: str,
    attachment_mime: str = "application/octet-stream",
    cc: List[str] = None,
) -> dict:
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    to_emails, cc = _flat(to_emails), (_flat(cc) or None)
    """Send an email with a binary file attachment (PDF / XLSX / etc).

    Companion to `send_email`. Kept separate so the original signature stays
    untouched for every existing caller. Used by the async export-report
    flow ("Email me when ready") so heavy PDFs don't hit Render's 30s
    request timeout — the file is generated in the background and dropped
    into the requester's inbox the moment it's ready.
    """
    from helpers import delivery_trial
    if delivery_trial.active():
        return await delivery_trial.email(to_emails, subject, html_body, [(attachment_filename, attachment_bytes, attachment_mime)], cc=cc)
    to_emails, cc, held = await _monday_hold("send_email_with_attachment", to_emails, cc, subject, html_body, sys._getframe(1).f_globals.get("__name__", ""),
                                             attachments=[(attachment_filename, attachment_bytes, attachment_mime)])
    if held and not to_emails:
        return {"success": True, "held": True, "message": "Store head on a Monday — held for Tuesday 10:00 UAE"}
    config = await get_email_config()
    if not _mail_ready(config):
        return {"success": False, "error": "Email not configured. Set up SMTP credentials in Admin Portal (or RESEND_API_KEY + MAIL_FROM on the server)."}

    if _is_preview_pod():
        logger.warning("[email] SAFETY_MODE active — email-with-attachment to %s SUPPRESSED (preview/non-prod pod)", to_emails)
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview"}

    if _mail_api_key():
        return await _api_send(config, to_emails, cc, subject, html_body, [(attachment_filename, attachment_bytes, attachment_mime)])

    try:
        # `mixed` for body + attachment; the HTML still appears inline.
        msg = MIMEMultipart("mixed")
        msg["Subject"] = subject
        msg["From"] = f"{config.get('sender_name', 'Nishka One')} <{config['sender_email']}>"
        msg["To"] = ", ".join(to_emails)
        if cc:
            msg["Cc"] = ", ".join(cc)

        body_part = MIMEMultipart("alternative")
        body_part.attach(MIMEText(html_body, "html"))
        msg.attach(body_part)

        # Attachment part
        maintype, _, subtype = attachment_mime.partition("/")
        att = MIMEApplication(attachment_bytes, _subtype=(subtype or "octet-stream"))
        # Strip non-ASCII chars from filename so legacy Outlook clients render it.
        safe_name = attachment_filename.encode("ascii", "ignore").decode("ascii") or "report.bin"
        att.add_header("Content-Disposition", "attachment", filename=safe_name)
        msg.attach(att)

        all_recipients = to_emails + (cc or [])

        def _send():
            context = ssl.create_default_context()
            # Heavier timeout — SMTP servers can be slow to accept a 2-3 MB attachment.
            with smtplib.SMTP(config["smtp_server"], config["smtp_port"], timeout=60) as server:
                if config.get("use_tls", True):
                    server.starttls(context=context)
                server.login(config["sender_email"], config["sender_password"])
                server.sendmail(config["sender_email"], all_recipients, msg.as_string())

        await asyncio.to_thread(_send)

        await db[EMAIL_LOG_COL].insert_one({
            "to": to_emails,
            "cc": cc or [],
            "subject": subject,
            "attachment_filename": safe_name,
            "attachment_bytes_size": len(attachment_bytes),
            "status": "sent",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": f"Email with {safe_name} sent to {len(all_recipients)} recipient(s)"}

    except smtplib.SMTPAuthenticationError:
        return {"success": False, "error": "Authentication failed. Check email/password."}
    except smtplib.SMTPException as e:
        return {"success": False, "error": f"SMTP error: {str(e)}"}
    except Exception as e:
        logger.error(f"Email-with-attachment error: {e}", exc_info=True)
        return {"success": False, "error": f"Failed to send: {str(e)}"}


async def send_email_with_attachments(
    to_emails: List[str],
    subject: str,
    html_body: str,
    attachments: List[tuple],  # [(filename, bytes, mime), ...]
    cc: List[str] = None,
) -> dict:
    """Send ONE email carrying multiple binary attachments (e.g. an Excel +
    a PDF payout sheet in a single message). Mirrors `send_email_with_attachment`
    but accepts a list of (filename, bytes, mime) tuples."""
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    to_emails, cc = _flat(to_emails), (_flat(cc) or None)
    from helpers import delivery_trial
    if delivery_trial.active():
        return await delivery_trial.email(to_emails, subject, html_body, attachments, cc=cc)
    to_emails, cc, held = await _monday_hold("send_email_with_attachments", to_emails, cc, subject, html_body, sys._getframe(1).f_globals.get("__name__", ""), attachments=attachments)
    if held and not to_emails:
        return {"success": True, "held": True, "message": "Store head on a Monday — held for Tuesday 10:00 UAE"}
    config = await get_email_config()
    if not _mail_ready(config):
        return {"success": False, "error": "Email not configured. Set up SMTP credentials in Admin Portal (or RESEND_API_KEY + MAIL_FROM on the server)."}

    if _is_preview_pod():
        logger.warning("[email] SAFETY_MODE active — multi-attachment email to %s SUPPRESSED (preview/non-prod pod)", to_emails)
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview"}

    if _mail_api_key():
        return await _api_send(config, to_emails, cc, subject, html_body, list(attachments or []))

    try:
        msg = MIMEMultipart("mixed")
        msg["Subject"] = subject
        msg["From"] = f"{config.get('sender_name', 'Nishka One')} <{config['sender_email']}>"
        msg["To"] = ", ".join(to_emails)
        if cc:
            msg["Cc"] = ", ".join(cc)

        body_part = MIMEMultipart("alternative")
        body_part.attach(MIMEText(html_body, "html"))
        msg.attach(body_part)

        saved_names = []
        for filename, content, mime in attachments:
            maintype, _, subtype = (mime or "application/octet-stream").partition("/")
            att = MIMEApplication(content, _subtype=(subtype or "octet-stream"))
            safe_name = filename.encode("ascii", "ignore").decode("ascii") or "report.bin"
            att.add_header("Content-Disposition", "attachment", filename=safe_name)
            msg.attach(att)
            saved_names.append(safe_name)

        all_recipients = to_emails + (cc or [])

        def _send():
            context = ssl.create_default_context()
            with smtplib.SMTP(config["smtp_server"], config["smtp_port"], timeout=90) as server:
                if config.get("use_tls", True):
                    server.starttls(context=context)
                server.login(config["sender_email"], config["sender_password"])
                server.sendmail(config["sender_email"], all_recipients, msg.as_string())

        await asyncio.to_thread(_send)

        await db[EMAIL_LOG_COL].insert_one({
            "to": to_emails,
            "cc": cc or [],
            "subject": subject,
            "attachment_filename": ", ".join(saved_names),
            "status": "sent",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"success": True, "message": f"Email with {len(saved_names)} attachment(s) sent to {len(all_recipients)} recipient(s)"}

    except smtplib.SMTPAuthenticationError:
        return {"success": False, "error": "Authentication failed. Check email/password."}
    except smtplib.SMTPException as e:
        return {"success": False, "error": f"SMTP error: {str(e)}"}
    except Exception as e:
        logger.error(f"Multi-attachment email error: {e}", exc_info=True)
        return {"success": False, "error": f"Failed to send: {str(e)}"}


# ============ CONFIG ENDPOINTS ============

@router.get("/config")
async def get_config(request: Request):
    """Get email configuration (password masked)."""
    await require_admin(request, *_ADMIN_PAGES)
    config = await get_email_config()
    safe = {**config}
    if safe.get("sender_password"):
        safe["sender_password"] = "••••••••"
        safe["is_configured"] = True
    return safe


class EmailConfigUpdate(BaseModel):
    smtp_server: str = "smtp.office365.com"
    smtp_port: int = 587
    sender_email: str
    sender_password: str
    sender_name: str = "Nishka One"
    use_tls: bool = True


@router.put("/config")
async def update_config(config: EmailConfigUpdate, request: Request):
    """Update email SMTP configuration."""
    actor = await require_admin(request, *_ADMIN_PAGES)
    doc = {
        "smtp_server": config.smtp_server,
        "smtp_port": config.smtp_port,
        "sender_email": config.sender_email,
        "sender_password": config.sender_password,
        "sender_name": config.sender_name,
        "use_tls": config.use_tls,
        "is_configured": True,
        "updated_by": actor.get("employee_id"),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    await db[EMAIL_CONFIG_COL].update_one({}, {"$set": doc}, upsert=True)
    return {"success": True, "message": "Email configuration saved"}


@router.post("/test")
async def send_test_email(request: Request, to_email: str = Query(...)):
    """Send a test email to verify SMTP configuration."""
    await require_admin(request, *_ADMIN_PAGES)
    html = """
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:20px">
        <div style="background:#1a1a2e;color:#fff;padding:20px;border-radius:10px 10px 0 0;text-align:center">
            <h2 style="margin:0">Nishka One</h2>
            <p style="margin:5px 0 0;opacity:0.8;font-size:13px">Test Email</p>
        </div>
        <div style="background:#fff;padding:24px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 10px 10px">
            <p>This is a test email from <strong>Nishka One</strong> platform.</p>
            <p>If you received this email, your SMTP configuration is working correctly.</p>
            <p style="color:#888;font-size:12px;margin-top:20px">Sent at: """ + (datetime.utcnow() + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST") + """</p>
        </div>
    </div>"""

    result = await send_email([to_email], "Nishka One - Test Email", html)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.get("/log")
async def get_email_log(request: Request, limit: int = 20):
    """Get recent email send log."""
    await require_admin(request, *_ADMIN_PAGES)
    logs = []
    async for doc in db[EMAIL_LOG_COL].find({}, {"_id": 0}).sort("sent_at", -1).limit(limit):
        logs.append(doc)
    return {"logs": logs}
