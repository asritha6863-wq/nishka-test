"""pt.459 — WhatsApp (and SMS) through **e& enterprise Nexus** (Ngage CPaaS, https://nexus.eandenterprise.com).

Swagger: https://nexus.eandenterprise.com/api-docs/enterprise/  · server https://nexus.eandenterprise.com/api
Auth: Bearer JWT — either an API key from Developers → API keys (NEXUS_API_KEY) or a portal login
      (NEXUS_LOGIN_EMAIL / NEXUS_LOGIN_PASSWORD → POST /v1/accounts/users/login, 30-min token + refresh).
Send:  POST /v1/whatsapp/send   {from, to, category, template, language, clientTxnId, templateValues}  (approved template, any time)
       POST /v1/whatsapp/text   {from, to, type:"text", text:{body}, country}                         (only inside a 24-h customer window)
       POST /v1/sms/send        {msg, recipient, sender, category: promo|otp|txn, clientTxnId}
Lists: GET /v1/whatsapp/templates?pgSize&pgIndex · GET /v1/whatsapp/profiles
`templateValues` is ONE string "header,button,body1,body2,…" — the header and button slots are always present (",,text"
for a body-only template) and every value is made comma-safe
(U+201A looks like a comma but does not split).  Credentials live in env (secrets), the choices (sender number,
templates, mode) in notification_channels {channel:"whatsapp", provider:"nexus"}.
"""
import asyncio
import logging
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp (e& Nexus)"])

COL = "notification_channels"
Q = {"channel": "whatsapp", "provider": "nexus"}
DEFAULT_BASE = "https://nexus.eandenterprise.com/api"
MODES = ("nexus_first", "nexus_only", "engati_only")
_tok: Dict[str, Any] = {"access": None, "refresh": None, "exp": 0.0, "source": None}
_tpl_cache: Dict[str, Any] = {"ts": 0.0, "rows": []}
_lock = asyncio.Lock()


# ── config / credentials ─────────────────────────────────────────────
def creds_status() -> Dict[str, Any]:
    key = bool((os.environ.get("NEXUS_API_KEY") or "").strip())
    login = bool((os.environ.get("NEXUS_LOGIN_EMAIL") or "").strip() and (os.environ.get("NEXUS_LOGIN_PASSWORD") or "").strip())
    expired = key and bool(_key_state["since"])
    return {"api_key": key, "login": login, "any": key or login,
            "login_email": (os.environ.get("NEXUS_LOGIN_EMAIL") or "").strip() if login else "",
            "api_key_expired": expired, "api_key_error": _key_state["error"] if expired else "",
            "auth_in_use": ("login" if (not key or (expired and login)) else "api_key") if (key or login) else None}


# pt.470 — Nexus API keys expire; when Nexus answers 401 to the key we switch to the portal login (email + password)
# at once, keep retrying the key every 6 h, and tell SuperAdmins once a day until a fresh key is saved.
_key_state: Dict[str, Any] = {"dead_until": 0.0, "since": None, "error": ""}
KEY_RETRY_SEC = 6 * 3600


def _server_id() -> str:
    """Preview and live share the database but hold different keys — expired-key state is kept per server."""
    return "preview" if _safety_mode() else "live"


def _use_api_key() -> bool:
    if not _api_key():
        return False
    if time.time() < _key_state["dead_until"] and creds_status()["login"]:
        return False
    return True


async def _mark_key_dead(err: str) -> None:
    now = time.time()
    first = not _key_state["since"]
    _key_state.update(dead_until=now + KEY_RETRY_SEC, error=(err or "").strip()[:200] or "401 Unauthorized")
    if first:
        _key_state["since"] = datetime.now(timezone.utc).isoformat()
    logger.warning("[nexus] API key rejected (%s) — using the portal login instead", _key_state["error"])
    try:
        cfg = await get_nexus_config() or {}
        st = dict(cfg.get("api_key_state") or {})
        last = st.get("notified_at")
        stale = True
        if last:
            try:
                stale = (datetime.now(timezone.utc) - datetime.fromisoformat(str(last).replace("Z", "+00:00"))).total_seconds() > 86400
            except Exception:  # noqa: BLE001
                stale = True
        if st.get("server") not in (None, _server_id()):
            st = {}  # the other server's record — start our own
        st.update(expired_at=st.get("expired_at") or _key_state["since"], error=_key_state["error"], last_seen_at=datetime.now(timezone.utc).isoformat(), server=_server_id())
        if stale:
            st["notified_at"] = datetime.now(timezone.utc).isoformat()
            await _notify_admins("e& Nexus API key expired — WhatsApp continues via portal login",
                                 f"Nexus rejected the saved API key ({_key_state['error']}). Messages keep going through Nexus with your portal "
                                 "login (email + password), so nothing is lost — but please generate a fresh key in Nexus → Developers → API Keys "
                                 "(no expiry, or a long one) and ask the assistant to update NEXUS_API_KEY.", "nexus_api_key")
        await db[COL].update_one(Q, {"$set": {"api_key_state": st}})
    except Exception as e:  # noqa: BLE001
        logger.info("[nexus] api-key state persist failed: %s", e)


async def _mark_key_alive() -> None:
    """The key works (again): clear the in-memory flag and the persisted `api_key_state` — also when another server
    (preview) wrote it and this one simply has a fresh key."""
    was_dead_here = bool(_key_state["since"])
    _key_state.update(dead_until=0.0, since=None, error="")
    try:
        cfg = await get_nexus_config() or {}
        mine = (cfg.get("api_key_state") or {}).get("server") == _server_id()
        if not mine and not was_dead_here:
            return
        logger.info("[nexus] API key accepted — clearing expired-key state")
        await db[COL].update_one(Q, {"$unset": {"api_key_state": ""}})
        await _notify_admins("e& Nexus API key is working again", "Nexus accepted the saved API key again — WhatsApp sends use it as before.", "nexus_api_key")
    except Exception as e:  # noqa: BLE001
        logger.info("[nexus] api-key alive persist failed: %s", e)


async def note_engati_fallback(error: str, *, source: str = "") -> None:
    """A message had to go through Engati (old number) because Nexus failed — remember it and alert SuperAdmins
    at most once every 6 h so a silent fallback never goes unnoticed."""
    now = datetime.now(timezone.utc)
    try:
        cfg = await get_nexus_config() or {}
        last = dict(cfg.get("last_fallback") or {})
        notify = True
        if last.get("notified_at"):
            try:
                notify = (now - datetime.fromisoformat(str(last["notified_at"]).replace("Z", "+00:00"))).total_seconds() > 6 * 3600
            except Exception:  # noqa: BLE001
                notify = True
        today = now.astimezone(_UAE).date().isoformat()
        count = (int(last.get("count_today") or 0) + 1) if last.get("day") == today else 1
        rec = {"at": now.isoformat(), "error": (error or "")[:300], "source": source, "day": today, "count_today": count,
               "notified_at": now.isoformat() if notify else last.get("notified_at")}
        await db[COL].update_one(Q, {"$set": {"last_fallback": rec}})
        if notify:
            await _notify_admins("WhatsApp fell back to Engati (old number)",
                                 f"Nexus could not send ({(error or 'unknown error')[:160]}), so the message went out through Engati. "
                                 "Open IT → Messaging provider (Nexus) → Test connection to see why.", "nexus_fallback")
    except Exception as e:  # noqa: BLE001
        logger.info("[nexus] fallback note failed: %s", e)


async def get_nexus_config() -> Optional[Dict[str, Any]]:
    """Saved Nexus choices, or None when nothing is saved yet. Credentials are checked separately (creds_status)."""
    cfg = await db[COL].find_one(Q, {"_id": 0})
    return cfg or None


def nexus_active(cfg: Optional[Dict[str, Any]]) -> bool:
    """True when WhatsApp sends should go to Nexus (saved, enabled, sender chosen, credentials present, not 'engati_only')."""
    return bool(cfg and cfg.get("enabled", True) and cfg.get("from_number") and creds_status()["any"]
                and (cfg.get("mode") or "nexus_first") != "engati_only")


def nexus_fallback_to_engati(cfg: Optional[Dict[str, Any]]) -> bool:
    return bool(cfg) and (cfg.get("mode") or "nexus_first") == "nexus_first"


def _base(cfg: Optional[Dict[str, Any]]) -> str:
    return ((cfg or {}).get("api_base") or DEFAULT_BASE).rstrip("/")


def _safety_mode() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")


# ── bearer token ─────────────────────────────────────────────────────
_login_hold: Dict[str, Any] = {"until": 0.0, "why": ""}


async def _login(base: str) -> Dict[str, Any]:
    if time.time() < _login_hold["until"]:
        raise RuntimeError(f"Nexus login paused for {int((_login_hold['until'] - time.time()) / 60) + 1} min after '{_login_hold['why']}' — "
                           "fix NEXUS_LOGIN_EMAIL / NEXUS_LOGIN_PASSWORD on this server first (Nexus locks the account after 3 wrong attempts)")
    email = (os.environ.get("NEXUS_LOGIN_EMAIL") or "").strip()
    pwd = os.environ.get("NEXUS_LOGIN_PASSWORD") or ""
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(f"{base}/v1/accounts/users/login", json={"email": email, "password": pwd})
    try:
        data = r.json()
    except Exception:  # noqa: BLE001
        data = {"raw": r.text[:300]}
    if r.status_code != 200 or not (isinstance(data, dict) and data.get("access_token")):
        if r.status_code in (400, 401) and "credential" in str(data).lower():
            _login_hold.update(until=time.time() + 3600, why="Invalid Credentials")
        raise RuntimeError(f"Nexus login failed (HTTP {r.status_code}): {str(data)[:200]}")
    return data


async def _refresh(base: str, refresh_token: str) -> Optional[Dict[str, Any]]:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(f"{base}/v1/accounts/users/refreshtoken", json={"refresh_token": refresh_token})
    if r.status_code != 200:
        return None
    try:
        data = r.json()
    except Exception:  # noqa: BLE001
        return None
    return data if isinstance(data, dict) and data.get("access_token") else None


def _api_key() -> str:
    return (os.environ.get("NEXUS_API_KEY") or "").strip()


async def auth_headers(cfg: Optional[Dict[str, Any]] = None, force: bool = False) -> Dict[str, str]:
    """Nexus REST auth: the enterprise API key travels as `x-api-key` (it is NOT a JWT); without a key we sign in
    with email + password and send the Bearer JWT. Either way the caller's IP must be whitelisted in Nexus."""
    if _use_api_key():
        return {"x-api-key": _api_key()}
    return {"Authorization": f"Bearer {await bearer_token(cfg, force=force)}"}


async def bearer_token(cfg: Optional[Dict[str, Any]] = None, force: bool = False) -> str:
    """Login JWT (email + password), cached and refreshed/renewed when it is about to expire."""
    st = creds_status()
    if not st["login"]:
        raise RuntimeError("Nexus credentials missing — add NEXUS_API_KEY or NEXUS_LOGIN_EMAIL + NEXUS_LOGIN_PASSWORD")
    async with _lock:
        if not force and _tok["access"] and time.time() < _tok["exp"] - 60:
            return _tok["access"]
        base = _base(cfg if cfg is not None else await get_nexus_config())
        data = None
        if _tok.get("refresh") and not force:
            try:
                data = await _refresh(base, _tok["refresh"])
            except Exception as e:  # noqa: BLE001
                logger.info("[nexus] refresh failed, logging in again: %s", e)
        if not data:
            data = await _login(base)
        _tok["access"] = data["access_token"]
        _tok["refresh"] = data.get("refresh_token")
        _tok["exp"] = time.time() + float(data.get("expires_in") or 1800)
        _tok["source"] = "login"
        return _tok["access"]


async def _api(method: str, path: str, *, cfg: Optional[Dict[str, Any]] = None, json_body: Any = None,
               params: Optional[Dict[str, Any]] = None, timeout: float = 30.0) -> Tuple[int, Any]:
    """One authenticated call. 401 on the API key → switch to the portal login and retry; 401 on a cached login
    token → fresh login and ONE retry."""
    cfg = cfg if cfg is not None else await get_nexus_config()
    base = _base(cfg)
    forced = False
    for _attempt in range(3):
        use_key = _use_api_key()
        if use_key:
            headers = {"x-api-key": _api_key()}
        else:
            headers = {"Authorization": f"Bearer {await bearer_token(cfg, force=forced)}"}
        headers.update({"Content-Type": "application/json", "Accept": "application/json"})
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.request(method, f"{base}{path}", json=json_body, params=params, headers=headers)
        if r.status_code == 401:
            if use_key and creds_status()["login"]:
                await _mark_key_dead(r.text)
                continue
            if not use_key and not forced:
                forced = True
                continue
        elif use_key and (_key_state["since"] or ((cfg or {}).get("api_key_state") or {}).get("server") == _server_id()):
            await _mark_key_alive()
        try:
            data = r.json()
        except Exception:  # noqa: BLE001
            data = {"raw": (r.text or "")[:500]}
        return r.status_code, data
    return 401, {"error": "unauthorized"}


# ── value helpers ────────────────────────────────────────────────────
def _digits(phone: str) -> str:
    return re.sub(r"\D", "", str(phone or ""))


def _safe_value(s: Any) -> str:
    """WhatsApp drops params with newlines/tabs/4+ spaces; Nexus splits templateValues on commas."""
    t = str(s if s is not None else "")
    t = re.sub(r"[\r\n\t]+", " ", t)
    t = re.sub(r" {4,}", "   ", t)
    return t.replace(",", "\u201a").strip()


def _values_from_meta_template(template: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """(header, button, body) values from a Meta/Engati-shaped template object."""
    header: List[str] = []
    button: List[str] = []
    body: List[str] = []
    for comp in template.get("components") or []:
        ctype = str(comp.get("type") or "").lower()
        for p in comp.get("parameters") or []:
            ptype = str(p.get("type") or "").lower()
            if ptype == "text":
                val = p.get("text", "")
            elif ptype in ("document", "image", "video"):
                val = (p.get(ptype) or {}).get("link", "")
            else:
                val = p.get("payload") or p.get("text") or ""
            (header if ctype == "header" else button if ctype == "button" else body).append(str(val))
    return header, button, body


def _mask(phone: str) -> str:
    p = _digits(phone)
    return p if len(p) <= 5 else p[:4] + "•" * (len(p) - 7) + p[-3:]


# ── templates / profiles ─────────────────────────────────────────────
def _normalize_template(t: Dict[str, Any]) -> Dict[str, Any]:
    info = t.get("template_info") or t.get("components") or []
    body = next((c for c in info if str(c.get("type", "")).upper() == "BODY"), {})
    header = next((c for c in info if str(c.get("type", "")).upper() == "HEADER"), {})
    text = body.get("text") or ""
    return {
        "name": t.get("template_name") or t.get("name"), "language": t.get("template_language") or t.get("language") or "en",
        "status": str(t.get("status") or "").lower(), "category": (t.get("template_category") or t.get("category") or "").upper(),
        "var_count": len(set(re.findall(r"{{(\d+)}}", text))), "body": text,
        "header_format": str(header.get("format") or "").upper() if header else "", "waba_number": t.get("waba_number"),
        "namespace": t.get("namespace"),
    }


async def list_templates(cfg: Optional[Dict[str, Any]] = None, *, fresh: bool = False) -> List[Dict[str, Any]]:
    if not fresh and _tpl_cache["rows"] and time.time() - _tpl_cache["ts"] < 300:
        return _tpl_cache["rows"]
    rows: List[Dict[str, Any]] = []
    for idx in range(0, 10):
        status, data = await _api("GET", "/v1/whatsapp/templates", cfg=cfg, params={"pgSize": 100, "pgIndex": idx})
        if status != 200:
            raise RuntimeError(f"Nexus template list returned HTTP {status}: {str(data)[:200]}")
        page = data if isinstance(data, list) else (data.get("data") or data.get("templates") or data.get("rows") or []) if isinstance(data, dict) else []
        rows.extend(_normalize_template(t) for t in page if isinstance(t, dict))
        if len(page) < 100:
            break
    _tpl_cache["rows"], _tpl_cache["ts"] = rows, time.time()
    return rows


async def list_profiles(cfg: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    status, data = await _api("GET", "/v1/whatsapp/profiles", cfg=cfg)
    if status != 200:
        raise RuntimeError(f"Nexus profiles returned HTTP {status}: {str(data)[:200]}")
    page = data if isinstance(data, list) else (data.get("data") or []) if isinstance(data, dict) else []
    return [{"wa_number": p.get("wa_number"), "wa_name": p.get("wa_name"), "phone_number_id": p.get("phone_number_id"),
             "quality_rating": p.get("quality_rating"), "callback_url": p.get("callback_url")} for p in page if isinstance(p, dict)]


async def _template_meta(name: str, lang: str, cfg: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    try:
        rows = await list_templates(cfg)
    except Exception as e:  # noqa: BLE001
        logger.info("[nexus] template list unavailable for category lookup: %s", e)
        return {}
    return next((t for t in rows if t["name"] == name and (t["language"] or "en") == (lang or "en")), {}) or \
        next((t for t in rows if t["name"] == name), {})


# ── pt.464 — the Nishka One template catalogue, created on Nexus straight from the backend ──
SAMPLE_PDF = "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"
_FOOT = "Automated notification - please do not reply"
# pt.471 — transactional wording so Meta classes the resubmitted templates UTILITY (cheaper per send than MARKETING).
_UTIL_FOOT = "You receive this service message because of activity on your Nishka One staff account. Sign in to the portal for details."
from helpers.customer_wa_templates import CUSTOMER_TEMPLATES  # noqa: E402  pt.490 — customer-facing templates (scheme + CRM)


REQUIRED_TEMPLATES: List[Dict[str, Any]] = [
    {"name": "nishka_one_alert", "category": "UTILITY", "config_key": "notification_template_name",
     "purpose": "Every free-text alert: password resets, approvals, scheme reminders, morning briefing, AI replies",
     "components": [{"type": "BODY", "text": f"🔔 *Nishka One*\n\n{{{{1}}}}\n\n{_FOOT}",
                     "example": {"body_text": [["Your leave request for 5-7 June has been approved by HR."]]}}]},
    {"name": "nishka_one_report", "category": "UTILITY", "config_key": "report_template_name",
     "purpose": "PDF attached: daily sales report, GRN / signed delivery notes",
     "components": [{"type": "HEADER", "format": "DOCUMENT", "example": {"header_handle": [SAMPLE_PDF]}},
                    {"type": "BODY", "text": f"🔔 *Nishka One*\n\n{{{{1}}}}\n\nAutomated report - please do not reply",
                     "example": {"body_text": [["Daily Sales Report - 05/11/2026 - all stores (PDF attached)"]]}}]},
    {"name": "nishka_one_alert_util", "category": "UTILITY", "config_key": "notification_template_name", "utility_retry": "nishka_one_alert",
     "purpose": "UTILITY retry of the alert template (transactional wording) — adopted automatically once Meta approves it as UTILITY",
     "components": [{"type": "BODY", "text": f"Nishka One account notice\n\n{{{{1}}}}\n\n{_UTIL_FOOT}",
                     "example": {"body_text": [["Your leave request LR-1042 (5-7 June) was approved by HR on 04/06/2026."]]}}]},
    {"name": "nishka_one_report_util", "category": "UTILITY", "config_key": "report_template_name", "utility_retry": "nishka_one_report",
     "purpose": "UTILITY retry of the PDF report template (transactional wording) — adopted automatically once Meta approves it as UTILITY",
     "components": [{"type": "HEADER", "format": "DOCUMENT", "example": {"header_handle": [SAMPLE_PDF]}},
                    {"type": "BODY", "text": f"Nishka One report delivery\n\nThe report you are subscribed to is attached: {{{{1}}}}\n\n{_UTIL_FOOT}",
                     "example": {"body_text": [["Daily Sales Report 05/11/2026 - all stores"]]}}]},
    {"name": "nishka_walkin_store", "category": "UTILITY", "config_key": None,
     "purpose": "Daily walk-in report for one store (store manager / director)",
     "components": [{"type": "BODY", "text": "🔔 Nishka One\n\n*Daily Walk-In Report*\n\n*TODAY ({{1}})*\n{{2}}: {{3}}\n\n*Walk-In & Bill Report*\n*YESTERDAY ({{4}})*\n{{5}}: {{6}}\n\n" + _FOOT,
                     "example": {"body_text": [["15/06/2026", "KARAMA", "194 walk-ins (down vs 356 yesterday)", "14/06/2026", "KARAMA", "356 walk-ins - 221 bills - 62% conv"]]}}]},
    {"name": "nishka_scheme_due_reminder", "category": "UTILITY", "config_key": None,  # pt.489 — one-click customer payment reminder
     "purpose": "Scheme customer instalment reminder (Scheme Customers → WhatsApp / Remind all overdue)",
     "components": [{"type": "BODY", "text": "Dear {{1}},\n\nYour {{2}} instalment of AED {{3}} was due on {{4}}. Please pay at Nishka {{5}} at your earliest convenience.\n\n"
                                             "If you have already paid, please ignore this message.\n\nThank you for saving with Nishka Jewellery.",
                     "example": {"body_text": [["Sumesh", "Golden Future", "1,000", "01/10/2026", "Karama"]]}}]},
    *CUSTOMER_TEMPLATES,
]
NEXUS_ALIASES: Dict[str, str] = {}
_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen"]


async def walkin_all_stores_template() -> Dict[str, Any]:
    """pt.465 — the all-stores walk-in template for EVERY active store (walk-in module decides the list + body);
    Nexus names allow no digits, so the store count is spelled out: nishka_walkin_eight_stores."""
    from routes.walk_in_summary import _build_combined_template_body, _combined_template_examples, _detect_combined_store_drift, get_summary_settings
    drift = await _detect_combined_store_drift(await get_summary_settings())
    stores = drift["recommended_template_stores"]
    n = len(stores)
    return {"name": f"nishka_walkin_{_WORDS[n] if n < len(_WORDS) else n}_stores", "category": "UTILITY", "config_key": None, "walkin_combined": True,
            "stores": stores, "purpose": f"Daily walk-in report, all {n} stores ({', '.join(stores)}) — adopted for the COO report automatically once approved",
            "components": [{"type": "BODY", "text": _build_combined_template_body(stores), "example": {"body_text": [_combined_template_examples(stores)]}}]}


async def required_templates() -> List[Dict[str, Any]]:
    try:
        extra = [await walkin_all_stores_template()]
    except Exception as e:  # noqa: BLE001
        logger.warning("[nexus] walk-in template definition unavailable: %s", e)
        extra = []
    return REQUIRED_TEMPLATES[:2] + extra + REQUIRED_TEMPLATES[2:]


def _nexus_category(t: Optional[Dict[str, Any]]) -> str:
    return str((t or {}).get("category") or "").upper()


def _utility_adoption(required: List[Dict[str, Any]], by_name: Dict[str, Dict[str, Any]], cfg: Dict[str, Any]) -> Dict[str, str]:
    """A UTILITY retry replaces the template currently configured for its slot once Meta has approved it AS UTILITY
    (approved-but-MARKETING is no saving, so the old one stays). Never downgrades a UTILITY already in the slot."""
    patch: Dict[str, str] = {}
    for d in required:
        old = d.get("utility_retry")
        if not old or not d.get("config_key"):
            continue
        new = by_name.get(d["name"])
        if not new or (new.get("status") or "") != "approved" or _nexus_category(new) != "UTILITY":
            continue
        current = cfg.get(d["config_key"])
        if current == d["name"] or (current and current != old and _nexus_category(by_name.get(current)) == "UTILITY"):
            continue
        patch[d["config_key"]] = d["name"]
    return patch


async def _upload_sample_pdf(cfg: Dict[str, Any]) -> str:
    """Nexus turns a file on its own storage into Meta's header sample (external URLs are silently dropped)."""
    import io
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 760, "Nishka One - sample report")
    c.drawString(72, 740, "This PDF is only the sample Meta needs to approve the template.")
    c.save()
    headers = await auth_headers(cfg)
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"{_base(cfg)}/v1/wa/file_service/_upload", headers=headers,
                              files={"file": ("nishka_one_sample.pdf", buf.getvalue(), "application/pdf")})
    data = r.json() if r.status_code in (200, 201) else None
    url = (data[0].get("url") if isinstance(data, list) and data else (data or {}).get("url") if isinstance(data, dict) else None) if data else None
    if not url:
        raise RuntimeError(f"sample upload failed (HTTP {r.status_code}): {r.text[:200]}")
    return url


async def create_template(defn: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """POST /v1/whatsapp/templates/{waNumber} — Nexus forwards it to Meta for review."""
    comps = [dict(c) for c in defn["components"]]
    for c in comps:
        if c.get("type") == "HEADER" and c.get("format") in ("DOCUMENT", "IMAGE", "VIDEO"):
            try:
                c["example"] = {"header_handle": [await _upload_sample_pdf(cfg)]}
            except Exception as e:  # noqa: BLE001
                return {"success": False, "http_status": 0, "response": None, "error": str(e)[:300]}
    body = {"category": defn["category"], "name": defn["name"], "language": cfg.get("template_lang") or "en",
            "allow_category_change": True, "components": comps}
    status, data = await _api("POST", f"/v1/whatsapp/templates/{_digits(cfg.get('from_number'))}", cfg=cfg, json_body=body, timeout=60)
    ok = _ok(status, data)
    return {"success": ok, "http_status": status, "response": data, "error": None if ok else _err(status, data)}


async def delete_template(name: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    status, data = await _api("DELETE", f"/v1/whatsapp/templates/{_digits(cfg.get('from_number'))}/{name}", cfg=cfg, timeout=60)
    ok = _ok(status, data)
    _tpl_cache["ts"] = 0.0
    return {"success": ok, "http_status": status, "response": data, "error": None if ok else _err(status, data)}


async def set_profile_callback(callback_url: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """POST /v1/whatsapp/profile/{phone_number_id} (multipart) — where Nexus posts delivery receipts (callback_url) and
    inbound messages (notification_url). Needs the portal-login JWT (the API key answers 'Invalid Scopes') and the
    whole profile re-sent (vertical / about / websites[i] …) or Nexus rejects with NO_BUSINESS_VERTICAL / INVALID_WEBSITE."""
    if not creds_status()["login"]:
        return {"success": False, "error": "Profile updates need the Nexus portal login (NEXUS_LOGIN_EMAIL + NEXUS_LOGIN_PASSWORD) — the API key has no profile scope"}
    headers = {"Authorization": f"Bearer {await bearer_token(cfg, force=True)}"}
    base = _base(cfg)
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.get(f"{base}/v1/whatsapp/profiles", headers=headers)
        page = (r.json().get("data") if r.status_code == 200 and isinstance(r.json(), dict) else None) or []
        prof = next((p for p in page if _digits(p.get("wa_number")) == _digits(cfg.get("from_number"))), None)
        if not prof or not prof.get("phone_number_id"):
            return {"success": False, "error": "WhatsApp number not found on the Nexus account"}
        cd = prof.get("channel_details") or {}
        form = [("callback_url", callback_url), ("notification_url", callback_url), ("vertical", cd.get("vertical") or "RETAIL"),
                ("about", cd.get("about") or ""), ("address", cd.get("address") or ""), ("description", cd.get("description") or ""),
                ("email", cd.get("email") or "")] + [(f"websites[{i}]", w) for i, w in enumerate(cd.get("websites") or [])]
        r = await client.post(f"{base}/v1/whatsapp/profile/{prof['phone_number_id']}", headers=headers, files=[(k, (None, v)) for k, v in form])
    try:
        data = r.json()
    except Exception:  # noqa: BLE001
        data = {"raw": (r.text or "")[:300]}
    ok = _ok(r.status_code, data)
    return {"success": ok, "http_status": r.status_code, "response": data, "error": None if ok else _err(r.status_code, data), "callback_url": callback_url}


async def provision_templates(cfg: Dict[str, Any], *, dry_run: bool = False) -> Dict[str, Any]:
    """Create every missing Nishka One template on the Nexus WhatsApp number, then point the config at the approved
    ones (notification / report names are only filled in once Meta has approved them)."""
    required = await required_templates()
    rows = await list_templates(cfg, fresh=True)
    by_name = {t["name"]: t for t in rows}
    retired = dict(cfg.get("retired_templates") or {})
    results: List[Dict[str, Any]] = []
    created = 0
    for d in required:
        cur = by_name.get(d["name"])
        item = {"name": d["name"], "purpose": d["purpose"], "config_key": d["config_key"], "category": d["category"], "walkin_combined": bool(d.get("walkin_combined")),
                "utility_retry": d.get("utility_retry"), "nexus_category": _nexus_category(cur) or None, "in_use": bool(d["config_key"] and cfg.get(d["config_key"]) == d["name"])}
        if d["name"] in retired and not cur:
            item.update(action="retired", status="retired", replaced_by=retired[d["name"]].get("replaced_by"))  # pt.472 — never re-created
        elif cur:
            item.update(action="exists", status=cur["status"] or "unknown")
        elif dry_run:
            item.update(action="missing", status="missing")
        else:
            r = await create_template(d, cfg)
            created += int(r["success"])
            item.update(action="created" if r["success"] else "error", status="pending" if r["success"] else "missing",
                        error=r["error"], http_status=r["http_status"])
        results.append(item)
    if created:
        await asyncio.sleep(1.5)
        rows = await list_templates(cfg, fresh=True)
        by_name = {t["name"]: t for t in rows}
        for item in results:
            if item["action"] == "created" and by_name.get(item["name"]):
                item["status"] = by_name[item["name"]]["status"] or "pending"
                item["nexus_category"] = _nexus_category(by_name[item["name"]]) or None
    patch = {d["config_key"]: d["name"] for d in required
             if d["config_key"] and not d.get("utility_retry") and not cfg.get(d["config_key"]) and (by_name.get(d["name"]) or {}).get("status") == "approved"}
    patch.update(_utility_adoption(required, by_name, cfg))
    for item in results:
        if item["config_key"] and patch.get(item["config_key"]) == item["name"]:
            item["in_use"] = True
        elif item["config_key"] and patch.get(item["config_key"]):
            item["in_use"] = False
    if patch:
        await db[COL].update_one(Q, {"$set": {**patch, "updated_at": datetime.now(timezone.utc).isoformat()}})
        _tpl_cache["ts"] = 0.0
    return {"results": results, "templates": rows, "config_patch": patch, "dry_run": dry_run}


# ── pt.465 — template watcher (approval alerts, auto-adopt) + 7-day health → automatic "Nexus only" ──
WATCH_INTERVAL_SEC = 15 * 60
CLEAN_DAYS_REQUIRED = 7
_UAE = timezone(timedelta(hours=4))


async def _superadmin_ids() -> List[str]:
    out = []
    async for u in db.users.find({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}, {"_id": 0, "employee_id": 1, "role": 1}):
        if is_full_access(str(u.get("employee_id") or ""), str(u.get("role") or "")):
            out.append(str(u["employee_id"]))
    return sorted(set(out))


async def _notify_admins(title: str, message: str, ref: str) -> int:
    from helpers.notifications import create_bulk_notifications
    ids = await _superadmin_ids()
    if not ids:
        return 0
    return await create_bulk_notifications(employee_ids=ids, title=title, message=message, notification_type="nexus_provider",
                                           reference_type="nexus_provider", reference_id=ref)


async def _whatsapp_admins(message: str, *, kind: str) -> int:
    """pt.472 — the same news on WhatsApp (SuperAdmins with a mobile on record), through the active provider."""
    from helpers.email_settings import normalize_phone_intl
    from routes.whatsapp_service import send_whatsapp_text
    sent = 0
    seen: set = set()
    try:
        ids = await _superadmin_ids()
        users = await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "official_mobile": 1, "mobile_number": 1, "personal_mobile": 1, "mobile": 1}).to_list(100)
    except Exception as e:  # noqa: BLE001
        logger.warning("[nexus-watch] admin phones unavailable: %s", e)
        return 0
    for u in users:
        raw = next((u.get(k) for k in ("official_mobile", "mobile_number", "personal_mobile", "mobile") if u.get(k)), None)
        phone = normalize_phone_intl(raw) if raw else None
        if not phone or phone in seen:
            continue  # the owner holds two admin accounts on one number — one WhatsApp
        seen.add(phone)
        try:
            res = await send_whatsapp_text(phone, message, context={"module": "routes.whatsapp_nexus", "kind": kind, "employee_id": str(u["employee_id"])})
            sent += int(bool(res.get("success")))
        except Exception as e:  # noqa: BLE001
            logger.warning("[nexus-watch] WhatsApp to admin %s failed: %s", u.get("employee_id"), e)
    return sent


async def _retire_replaced_templates(cfg: Dict[str, Any], required: List[Dict[str, Any]], by_name: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """pt.472 — once a UTILITY retry is the template in use, delete the MARKETING one it replaced from the Nexus
    number and remember the swap (`retired_templates`) so old names keep resolving and are never re-created."""
    retired = dict(cfg.get("retired_templates") or {})
    done: List[Dict[str, Any]] = []
    for d in required:
        old = d.get("utility_retry")
        if not old or old in retired or cfg.get(d["config_key"]) != d["name"]:
            continue
        if _nexus_category(by_name.get(d["name"])) != "UTILITY":
            continue
        rec = {"replaced_by": d["name"], "at": datetime.now(timezone.utc).isoformat(), "deleted": False, "error": None}
        if by_name.get(old):
            res = await delete_template(old, cfg)
            rec["deleted"] = bool(res.get("success"))
            rec["error"] = res.get("error")
        else:
            rec["deleted"] = True
        retired[old] = rec
        done.append({"name": old, **rec})
    if done:
        await db[COL].update_one(Q, {"$set": {"retired_templates": retired}})
        cfg["retired_templates"] = retired
    return done


async def nexus_health(days: int = CLEAN_DAYS_REQUIRED) -> Dict[str, Any]:
    """Per UAE day over the last `days`: real Nexus sends that succeeded / failed (suppressed previews ignored).
    A day is clean when it has at least one success and no failure; 'ready' = every one of the last `days` days clean."""
    today = datetime.now(_UAE).date()
    start = datetime.combine(today - timedelta(days=days - 1), datetime.min.time(), tzinfo=_UAE)
    buckets: Dict[str, Dict[str, int]] = {(today - timedelta(days=i)).isoformat(): {"ok": 0, "failed": 0} for i in range(days)}
    async for r in db["whatsapp_send_log"].find({"provider": {"$in": ["nexus", "nexus_sms"]}, "suppressed": {"$ne": True},
                                                  "sent_at": {"$gte": start.astimezone(timezone.utc).isoformat()}},
                                                 {"_id": 0, "sent_at": 1, "success": 1}):
        try:
            d = datetime.fromisoformat(str(r["sent_at"]).replace("Z", "+00:00")).astimezone(_UAE).date().isoformat()
        except Exception:  # noqa: BLE001
            continue
        if d in buckets:
            buckets[d]["ok" if r.get("success") else "failed"] += 1
    rows = [{"date": d, **v, "clean": v["ok"] > 0 and v["failed"] == 0} for d, v in sorted(buckets.items())]
    clean = sum(1 for r in rows if r["clean"])
    return {"days": rows, "clean_days": clean, "required": days, "ready": clean == days,
            "total_ok": sum(r["ok"] for r in rows), "total_failed": sum(r["failed"] for r in rows)}


async def _adopt_walkin(name: str) -> Optional[str]:
    try:
        from routes.walk_in_summary import adopt_combined_template, get_summary_settings
        cur = ((await get_summary_settings()).get("whatsapp") or {}).get("coo_template_name")
        if cur == name:
            return None
        out = await adopt_combined_template(name, "nexus-watch")
        return out.get("note")
    except Exception as e:  # noqa: BLE001
        logger.warning("[nexus-watch] walk-in adopt failed for %s: %s", name, e)
        return f"could not switch the walk-in report to {name}: {getattr(e, 'detail', e)}"


async def check_templates_and_health(*, notify: bool = True) -> Dict[str, Any]:
    """One watcher pass: template status changes → in-app alert to SuperAdmins (+ config fill / walk-in adopt);
    7 clean days + auto_nexus_only → mode 'nexus_only' + alert."""
    cfg = await get_nexus_config()
    if not cfg or not cfg.get("from_number") or not creds_status()["any"]:
        return {"skipped": "nexus not configured"}
    out: Dict[str, Any] = {"changes": [], "alerts": 0, "whatsapps": 0, "switched": False, "retired": []}
    prov = await provision_templates(cfg, dry_run=True)
    cfg = await get_nexus_config() or cfg  # provision may have adopted a UTILITY retry
    by_name = {t["name"]: t for t in prov["templates"]}
    out["retired"] = await _retire_replaced_templates(cfg, await required_templates(), by_name)
    seen = dict(cfg.get("template_status") or {})
    for item in prov["results"]:
        prev, now = seen.get(item["name"]), item["status"]
        if prev == now:
            continue
        seen[item["name"]] = now
        if prev is None and now != "approved":
            continue  # first sighting of a pending template is not news
        if now == "retired":
            continue  # we removed it ourselves — the approval alert of its replacement says so
        out["changes"].append({"name": item["name"], "from": prev, "to": now})
        extra = ""
        if now == "approved":
            if item.get("walkin_combined"):
                extra = await _adopt_walkin(item["name"]) or ""
            elif item.get("utility_retry"):
                if item["config_key"] and prov["config_patch"].get(item["config_key"]) == item["name"]:
                    ret = next((r for r in out["retired"] if r["name"] == item["utility_retry"]), None)
                    extra = (f"Meta classed it UTILITY — it has replaced {item['utility_retry']} as the {item['config_key'].replace('_', ' ')}; every send is now billed at the cheaper utility rate."
                             + (f" The old MARKETING template {item['utility_retry']} has been removed from Nexus." if ret and ret.get("deleted") else ""))
                else:
                    extra = f"Meta classed it {item.get('nexus_category') or 'unknown'}, not UTILITY — no saving, so {item['utility_retry']} stays in use. Edit the wording in Nexus → WhatsApp → Templates and resubmit, or appeal the category with Meta."
            elif item["config_key"] and prov["config_patch"].get(item["config_key"]):
                extra = f"It is now the {item['config_key'].replace('_', ' ')} for Nexus."
            title, msg = f"WhatsApp template approved: {item['name']}", f"Meta approved '{item['name']}' on e& Nexus ({item['purpose']}). {extra}".strip()
        elif now == "rejected":
            title, msg = f"WhatsApp template rejected: {item['name']}", f"Meta rejected '{item['name']}' on e& Nexus — open Nexus → WhatsApp → Templates for the reason, fix and resubmit."
        else:
            title, msg = f"WhatsApp template {now}: {item['name']}", f"'{item['name']}' on e& Nexus is now {now}."
        if notify:
            out["alerts"] += await _notify_admins(title, msg, item["name"])
            if now in ("approved", "rejected"):
                out["whatsapps"] += await _whatsapp_admins(f"{title}. {msg}", kind="template_approval")
    health = await nexus_health()
    out["health"] = {k: health[k] for k in ("clean_days", "required", "ready", "total_ok", "total_failed")}
    patch: Dict[str, Any] = {"template_status": seen, "last_watch_at": datetime.now(timezone.utc).isoformat()}
    if health["ready"] and cfg.get("auto_nexus_only", True) and (cfg.get("mode") or "nexus_first") == "nexus_first":
        patch.update(mode="nexus_only", switched_to_nexus_only_at=patch["last_watch_at"])
        out["switched"] = True
        if notify:
            out["alerts"] += await _notify_admins("WhatsApp now runs on e& Nexus only",
                                                  f"Nexus delivered cleanly for {health['required']} straight days ({health['total_ok']} messages, 0 failures) — the Engati fallback has been switched off. Every WhatsApp now goes through the Nexus portal.", "nexus_only")
        try:
            from helpers.audit import log_audit
            await log_audit(employee_id="nexus-watch", action="whatsapp_provider_updated", details=f"e& Nexus: mode=nexus_only (automatic after {health['required']} clean days)")
        except Exception:  # noqa: BLE001
            pass
    await db[COL].update_one(Q, {"$set": patch})
    return out


async def _watch_loop():
    await asyncio.sleep(90)
    while True:
        try:
            res = await check_templates_and_health()
            if res.get("changes") or res.get("switched"):
                logger.info("[nexus-watch] %s", res)
        except Exception as e:  # noqa: BLE001
            logger.warning("[nexus-watch] pass failed: %s", e)
        await asyncio.sleep(WATCH_INTERVAL_SEC)


def start_nexus_watch_scheduler():
    asyncio.ensure_future(_watch_loop())
    logger.info("[nexus-watch] scheduler task created")


# ── sending ──────────────────────────────────────────────────────────
def _ok(status: int, data: Any) -> bool:
    if status not in (200, 201, 202):
        return False
    if isinstance(data, dict):
        sc = data.get("statusCode")
        if sc not in (None, 0, "0"):
            return False
        if data.get("error") or data.get("errors"):
            return False
    return True


def _err(status: int, data: Any) -> str:
    if isinstance(data, dict):
        main = data.get("error") or data.get("message") or data.get("statusMsg") or data.get("raw") or f"HTTP {status}"
        details = data.get("errors")
        if details:
            main = f"{main}: {'; '.join(map(str, details)) if isinstance(details, list) else details}"
        return str(main)[:300]
    return f"HTTP {status}: {str(data)[:200]}"


async def send_template(phone: str, template_name: str, values: List[str], *, lang: Optional[str] = None,
                        header_values: Optional[List[str]] = None, button_values: Optional[List[str]] = None,
                        category: Optional[str] = None, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Approved-template send (POST /v1/whatsapp/send). `values` are the BODY placeholders in order."""
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    cfg = config if config is not None else await get_nexus_config()
    if not cfg:
        return {"success": False, "error": "e& Nexus WhatsApp not configured", "provider": "nexus"}
    if not cfg.get("enabled", True):
        return {"success": False, "error": "e& Nexus WhatsApp channel disabled", "provider": "nexus"}
    if not creds_status()["any"]:
        return {"success": False, "error": "e& Nexus credentials missing (NEXUS_API_KEY or login)", "provider": "nexus"}
    if _safety_mode():
        logger.warning("[nexus] SAFETY_MODE active — WhatsApp send to %s SUPPRESSED (preview/non-prod pod)", phone)
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview", "phone": phone, "provider": "nexus"}
    template_name = NEXUS_ALIASES.get(template_name, template_name)
    swap = (cfg.get("retired_templates") or {}).get(template_name)
    if swap and swap.get("replaced_by"):
        template_name = swap["replaced_by"]  # pt.472 — old MARKETING name still resolves to its UTILITY replacement
    lang = lang or cfg.get("template_lang") or "en"
    meta = await _template_meta(template_name, lang, cfg)
    if meta and meta.get("status") and meta["status"] != "approved":
        return {"success": False, "provider": "nexus", "error": f"Template '{template_name}' is {meta['status']} on Nexus — not approved by Meta yet"}
    if not meta and _tpl_cache["rows"]:
        return {"success": False, "provider": "nexus", "error": f"Template '{template_name}' does not exist on the Nexus number"}
    lang = meta.get("language") or lang
    cat = (category or meta.get("category") or cfg.get("default_category") or "UTILITY").upper()
    # Nexus portal builds it exactly as  header + "," + button + "," + body-values-joined-by-commas  — the two
    # leading slots are ALWAYS present (",,text" for a body-only template); without them Nexus read our text as the
    # header value and filled the body with the template's sample ("Your leave request…").  pt.467
    hv = "".join(_safe_value(v) for v in (header_values or []))
    bv = "".join(_safe_value(v) for v in (button_values or []))
    body_vals = ",".join(_safe_value(v) for v in (values or []))
    if hv.startswith("http") and not re.search(r"\.(pdf|png|jpe?g|mp4|3gp)(\?|$)", hv, re.I):
        # pt.474 — Nexus checks a media header by file extension only; a tokenised link without one is refused
        # (TEMPLATE_PLACEHOLDER_CONTENT_INVALID) and the message would silently fall back to Engati.
        return {"success": False, "provider": "nexus", "http_status": 409,
                "error": f"Document link must end in .pdf for Nexus ({hv[:80]}…) — fix the link builder, do not retry"}
    body: Dict[str, Any] = {"from": _digits(cfg.get("from_number")), "to": _digits(phone), "category": cat,
                            "template": template_name, "language": lang, "clientTxnId": f"nishka-{uuid.uuid4().hex[:20]}"}
    if hv or bv or body_vals:
        body["templateValues"] = f"{hv},{bv},{body_vals}"
    try:
        status, data = await _api("POST", "/v1/whatsapp/send", cfg=cfg, json_body=body)
    except Exception as e:  # noqa: BLE001
        logger.exception("[nexus] send exception")
        return {"success": False, "error": str(e)[:300], "provider": "nexus"}
    ok = _ok(status, data)
    if not ok:
        logger.warning("[nexus] send failed: HTTP %s %s", status, str(data)[:300])
    return {"success": ok, "provider": "nexus", "http_status": status, "response": data,
            "message_id": (data.get("txnId") if isinstance(data, dict) else None) or ("nexus" if ok else None),
            "error": None if ok else _err(status, data)}


async def send_meta_template(phone: str, template: Dict[str, Any], *, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Route a Meta/Engati-shaped template object ({name, language, components}) through Nexus."""
    header, button, body = _values_from_meta_template(template)
    lang = ((template.get("language") or {}).get("code") if isinstance(template.get("language"), dict) else template.get("language")) or None
    return await send_template(phone, template.get("name") or "", body, lang=lang, header_values=header, button_values=button, config=config)


async def send_notification(phone: str, message: str, *, template_name: Optional[str] = None, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Free text goes into the configured one-variable notification template."""
    cfg = config if config is not None else await get_nexus_config()
    if not cfg:
        return {"success": False, "error": "e& Nexus WhatsApp not configured", "provider": "nexus"}
    name = template_name or cfg.get("notification_template_name") or "alert_template"
    return await send_template(phone, name, [message], config=cfg)


async def send_text(phone: str, text: str, *, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Session text (POST /v1/whatsapp/text) — Nexus answers 409 when the person has not written to us in 24 h."""
    return await _session(phone, {"type": "text", "text": {"body": str(text or "")[:4000]}}, config)


async def send_audio(phone: str, link: str, *, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """pt.640 — a voice note inside the open 24-hour chat (same call, type audio): `link` = the public https address of an Ogg / Opus recording."""
    return await _session(phone, {"type": "audio", "audio": {"link": link}}, config)


async def _session(phone: str, part: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    from helpers.view_as import viewing   # pt.617 — nothing is sent while someone only views as another person
    if viewing():
        return {"success": False, "suppressed": True, "reason": "view_as"}
    cfg = config if config is not None else await get_nexus_config()
    if not cfg:
        return {"success": False, "error": "e& Nexus WhatsApp not configured", "provider": "nexus"}
    if _safety_mode():
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview", "phone": phone, "provider": "nexus"}
    body = {"from": _digits(cfg.get("from_number")), "to": _digits(phone), **part, "country": (cfg.get("country") or "AE").upper()}
    try:
        status, data = await _api("POST", "/v1/whatsapp/text", cfg=cfg, json_body=body)
    except Exception as e:  # noqa: BLE001
        return {"success": False, "error": str(e)[:300], "provider": "nexus"}
    ok = _ok(status, data)
    return {"success": ok, "provider": "nexus", "http_status": status, "response": data,
            "message_id": (data.get("txnId") if isinstance(data, dict) else None) or (str(data.get("raw"))[:60] if isinstance(data, dict) and data.get("raw") else None),
            "error": None if ok else ("No open 24-hour chat with this number — use a template" if status == 409 else _err(status, data))}


async def send_sms(phone: str, text: str, *, category: str = "txn", config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """SMS via POST /v1/sms/send with the configured alphanumeric sender ID."""
    cfg = config if config is not None else await get_nexus_config()
    if not cfg or not cfg.get("sms_sender"):
        return {"success": False, "error": "SMS sender ID not configured", "provider": "nexus_sms"}
    if _safety_mode():
        return {"success": False, "suppressed": True, "reason": "safety_mode_preview", "phone": phone, "provider": "nexus_sms"}
    body = {"msg": str(text or "")[:1600], "recipient": _digits(phone), "sender": cfg["sms_sender"],
            "category": category if category in ("promo", "otp", "txn") else "txn", "clientTxnId": f"nishka-{uuid.uuid4().hex[:20]}"}
    try:
        status, data = await _api("POST", "/v1/sms/send", cfg=cfg, json_body=body)
    except Exception as e:  # noqa: BLE001
        return {"success": False, "error": str(e)[:300], "provider": "nexus_sms"}
    ok = _ok(status, data)
    return {"success": ok, "provider": "nexus_sms", "http_status": status, "response": data,
            "message_id": (data.get("txnId") if isinstance(data, dict) else None), "error": None if ok else _err(status, data)}


# ── admin endpoints (SuperAdmin / owner only) ───────────────────────
async def _admin(request: Request) -> Dict[str, Any]:
    me = current_actor(request)
    if not is_full_access(str(me.get("employee_id") or ""), str(me.get("role") or "")):
        raise HTTPException(status_code=403, detail="Only SuperAdmin / Owner can manage the messaging provider")
    return me


def _webhook_url(cfg: Optional[Dict[str, Any]]) -> str:
    base = (os.environ.get("PUBLIC_BASE_URL") or "").rstrip("/")
    token = (cfg or {}).get("webhook_token") or ""
    return f"{base}/api/whatsapp/nexus/delivery-webhook" + (f"?token={token}" if token else "") if base else ""


async def _public_config(cfg: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = cfg or {}
    st = creds_status()
    ks = cfg.get("api_key_state") or {}
    if ks.get("server") not in (None, _server_id()):
        ks = {}  # the other server's expired key is not this server's problem
    engati = await db[COL].find_one({"channel": "whatsapp", "provider": "engati"}, {"_id": 0, "api_key": 1, "customer_id": 1, "bot_key": 1, "enabled": 1,
                                                                                    "notification_template_name": 1, "report_template_name": 1, "sender_number": 1})
    engati_ok = bool(engati and engati.get("api_key") and engati.get("customer_id") and engati.get("bot_key"))
    return {
        "saved": bool(cfg), "enabled": cfg.get("enabled", True) if cfg else False, "mode": cfg.get("mode") or "nexus_first",
        "api_base": _base(cfg), "from_number": cfg.get("from_number") or "", "country": cfg.get("country") or "AE",
        "template_lang": cfg.get("template_lang") or "en", "default_category": cfg.get("default_category") or "UTILITY",
        "notification_template_name": cfg.get("notification_template_name") or "", "report_template_name": cfg.get("report_template_name") or "",
        "sms_sender": cfg.get("sms_sender") or "", "sms_fallback": bool(cfg.get("sms_fallback")),
        "webhook_token": cfg.get("webhook_token") or "", "delivery_webhook_url": _webhook_url(cfg),
        "updated_at": cfg.get("updated_at"), "updated_by": cfg.get("updated_by"),
        "credentials": {"api_key": st["api_key"], "login": st["login"], "login_email": st["login_email"], "auth_in_use": st["auth_in_use"],
                        "api_key_expired": st["api_key_expired"] or bool(ks), "api_key_error": st["api_key_error"] or (ks.get("error") or ""),
                        "api_key_expired_at": ks.get("expired_at")},
        "last_fallback": cfg.get("last_fallback"),
        "active": nexus_active(cfg), "safety_mode": _safety_mode(),
        "engati": {"configured": engati_ok, "enabled": bool(engati and engati.get("enabled", True)) if engati_ok else False,
                   "notification_template_name": (engati or {}).get("notification_template_name") or "",
                   "report_template_name": (engati or {}).get("report_template_name") or "", "sender_number": (engati or {}).get("sender_number") or ""},
        "last_test": cfg.get("last_test"),
        # pt.465
        "auto_nexus_only": cfg.get("auto_nexus_only", True), "template_status": cfg.get("template_status") or {},
        "last_watch_at": cfg.get("last_watch_at"), "switched_to_nexus_only_at": cfg.get("switched_to_nexus_only_at"),
        "callback_registered_at": cfg.get("callback_registered_at"), "callback_registered_url": cfg.get("callback_registered_url"),
        "catalogue": [{k: d.get(k) for k in ("name", "purpose", "config_key", "walkin_combined", "utility_retry")} for d in await required_templates()],
        "retired_templates": cfg.get("retired_templates") or {},
        "health": await nexus_health(),
    }


@router.get("/nexus/config")
async def nexus_get_config(request: Request):
    await _admin(request)
    return await _public_config(await get_nexus_config())


class NexusConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    mode: Optional[str] = None
    api_base: Optional[str] = None
    from_number: Optional[str] = None
    country: Optional[str] = None
    template_lang: Optional[str] = None
    default_category: Optional[str] = None
    notification_template_name: Optional[str] = None
    report_template_name: Optional[str] = None
    sms_sender: Optional[str] = None
    sms_fallback: Optional[bool] = None
    webhook_token: Optional[str] = None
    auto_nexus_only: Optional[bool] = None


@router.put("/nexus/config")
async def nexus_put_config(update: NexusConfigUpdate, request: Request):
    me = await _admin(request)
    patch = {k: v for k, v in update.dict().items() if v is not None}
    if "mode" in patch and patch["mode"] not in MODES:
        raise HTTPException(status_code=400, detail=f"mode must be one of {MODES}")
    for k in ("api_base", "from_number", "country", "template_lang", "default_category", "notification_template_name", "report_template_name", "sms_sender", "webhook_token"):
        if k in patch and isinstance(patch[k], str):
            patch[k] = patch[k].strip()
    if "from_number" in patch:
        patch["from_number"] = _digits(patch["from_number"])
    if "sms_sender" in patch and patch["sms_sender"] and not re.fullmatch(r"[A-Za-z0-9]{4,12}", patch["sms_sender"]):
        raise HTTPException(status_code=400, detail="SMS sender ID must be 4–12 letters/digits (as registered in Nexus → Numbers)")
    if not patch:
        raise HTTPException(status_code=400, detail="No fields to update")
    existing = await get_nexus_config() or {}
    if not existing.get("webhook_token") and not patch.get("webhook_token"):
        patch["webhook_token"] = uuid.uuid4().hex
    patch.update({"channel": "whatsapp", "provider": "nexus", "updated_at": datetime.now(timezone.utc).isoformat(), "updated_by": str(me.get("employee_id") or "")})
    await db[COL].update_one(Q, {"$set": patch}, upsert=True)
    try:
        from helpers.audit import log_audit
        changed = ", ".join(f"{k}={patch[k]}" for k in patch if k not in ("channel", "provider", "updated_at", "updated_by", "webhook_token"))
        await log_audit(employee_id=str(me.get("employee_id") or ""), action="whatsapp_provider_updated", details=f"e& Nexus: {changed}"[:900])
    except Exception:  # noqa: BLE001
        pass
    _tpl_cache["ts"] = 0.0
    return await _public_config(await get_nexus_config())


@router.post("/nexus/connection-test")
async def nexus_connection_test(request: Request):
    """Signs in (or uses the API key) and lists the WhatsApp numbers + approved templates — no message is sent."""
    await _admin(request)
    cfg = await get_nexus_config()
    st = creds_status()
    if not st["any"]:
        return {"ok": False, "step": "credentials", "error": "No Nexus credentials saved yet (NEXUS_API_KEY or NEXUS_LOGIN_EMAIL + NEXUS_LOGIN_PASSWORD)"}
    egress = await server_egress_ip()
    if st["api_key"]:
        _key_state["dead_until"] = 0.0  # a manual test always re-tries the key
    try:
        await auth_headers(cfg, force=True)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "step": "login", "error": str(e)[:300], "auth": st["auth_in_use"], "server_ip": egress,
                "hint": _whitelist_hint(str(e), egress)}
    out: Dict[str, Any] = {"ok": True, "auth": st["auth_in_use"], "profiles": [], "templates": [], "errors": {}, "server_ip": egress}
    try:
        out["profiles"] = await list_profiles(cfg)
    except Exception as e:  # noqa: BLE001
        out["errors"]["profiles"] = str(e)[:300]
    try:
        out["templates"] = await list_templates(cfg, fresh=True)
    except Exception as e:  # noqa: BLE001
        out["errors"]["templates"] = str(e)[:300]
    st = creds_status()
    out["auth"] = st["auth_in_use"]
    out["api_key_expired"] = st["api_key_expired"]
    if st["api_key_expired"]:
        out["key_hint"] = (f"Nexus rejected the saved API key ({st['api_key_error']}). Messages are going through your portal login "
                           f"({st['login_email']}) so nothing stops — generate a new key in Nexus → Developers → API Keys and ask the assistant to update NEXUS_API_KEY.")
    out["ok"] = not out["errors"] or bool(out["profiles"]) or bool(out["templates"])
    if not out["ok"]:
        out["hint"] = _whitelist_hint(" ".join(out["errors"].values()), egress)
    return out


_EGRESS: Dict[str, Any] = {"ip": None, "at": 0.0}


async def server_egress_ip() -> Optional[str]:
    """This server's public outbound IP — the one Nexus must whitelist (cached 10 min)."""
    if _EGRESS["ip"] and time.time() - _EGRESS["at"] < 600:
        return _EGRESS["ip"]
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get("https://api.ipify.org")
        if r.status_code == 200 and r.text.strip():
            _EGRESS.update(ip=r.text.strip(), at=time.time())
    except Exception as e:  # noqa: BLE001
        logger.info("[nexus] egress ip lookup failed: %s", e)
    return _EGRESS["ip"]


def _whitelist_hint(err: str, egress: Optional[str]) -> Optional[str]:
    if "whitelist" in (err or "").lower():
        return (f"Nexus only accepts calls from whitelisted IP addresses. In the Nexus portal add this server's IP "
                f"{egress or '(unknown)'} to the enterprise whitelist (REST interface), then run the test again. "
                f"Production runs on a different server — whitelist its outbound IP too.")
    return None


@router.get("/nexus/templates")
async def nexus_templates(request: Request, fresh: bool = False):
    await _admin(request)
    try:
        rows = await list_templates(await get_nexus_config(), fresh=fresh)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(e)[:300])
    return {"rows": rows, "approved": [t for t in rows if t["status"] == "approved"]}


@router.post("/nexus/templates/provision")
async def nexus_templates_provision(request: Request, dry_run: bool = False):
    """Create the Nishka One templates (alert, PDF report, walk-in ×2) on the Nexus number; dry_run only reports status."""
    me = await _admin(request)
    cfg = await get_nexus_config()
    if not cfg or not cfg.get("from_number"):
        raise HTTPException(status_code=400, detail="Save the WhatsApp sender number first")
    try:
        out = await provision_templates(cfg, dry_run=dry_run)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(e)[:300])
    if not dry_run:
        try:
            from helpers.audit import log_audit
            await log_audit(employee_id=str(me.get("employee_id") or ""), action="whatsapp_templates_provisioned",
                            details="e& Nexus: " + ", ".join(f"{r['name']}={r['action']}" for r in out["results"]))
        except Exception:  # noqa: BLE001
            pass
    return out


@router.delete("/nexus/templates/{name}")
async def nexus_template_delete(name: str, request: Request):
    """Remove a template from the Nexus number (only ones that are not in use by the app)."""
    me = await _admin(request)
    cfg = await get_nexus_config()
    if not cfg or not cfg.get("from_number"):
        raise HTTPException(status_code=400, detail="Save the WhatsApp sender number first")
    in_use = {cfg.get("notification_template_name"), cfg.get("report_template_name")} | {d["name"] for d in await required_templates()}
    if name in in_use:
        raise HTTPException(status_code=400, detail=f"'{name}' is used by the app — change the settings first")
    res = await delete_template(name, cfg)
    if not res["success"]:
        raise HTTPException(status_code=400, detail=res["error"])
    try:
        from helpers.audit import log_audit
        await log_audit(employee_id=str(me.get("employee_id") or ""), action="whatsapp_template_deleted", details=f"e& Nexus: {name}")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "name": name}


class CallbackBody(BaseModel):
    callback_url: Optional[str] = None


@router.post("/nexus/profile/callback")
async def nexus_register_callback(body: CallbackBody, request: Request):
    """Write the delivery-webhook URL into the Nexus WhatsApp profile (ticks + inbound replies)."""
    me = await _admin(request)
    cfg = await get_nexus_config()
    if not cfg or not cfg.get("from_number"):
        raise HTTPException(status_code=400, detail="Save the WhatsApp sender number first")
    url = (body.callback_url or "").strip() or _webhook_url(cfg)
    if not url.startswith("https://"):
        raise HTTPException(status_code=400, detail="Callback URL must be https (set PUBLIC_BASE_URL or pass callback_url)")
    try:
        res = await set_profile_callback(url, cfg)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(e)[:300])
    if not res["success"]:
        raise HTTPException(status_code=400, detail=res["error"] or "Nexus refused the callback URL")
    await db[COL].update_one(Q, {"$set": {"callback_registered_at": datetime.now(timezone.utc).isoformat(), "callback_registered_url": url}})
    try:
        from helpers.audit import log_audit
        await log_audit(employee_id=str(me.get("employee_id") or ""), action="whatsapp_provider_updated", details=f"e& Nexus: callback_url={url.split('?')[0]}")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "callback_url": url, "response": res.get("response")}


@router.post("/nexus/watch/run")
async def nexus_watch_run(request: Request, notify: bool = True):
    """Run one watcher pass now (approval alerts, auto-adopt, 7-day health, auto 'Nexus only')."""
    await _admin(request)
    return await check_templates_and_health(notify=notify)


@router.get("/nexus/health")
async def nexus_health_endpoint(request: Request, days: int = CLEAN_DAYS_REQUIRED):
    await _admin(request)
    return await nexus_health(max(1, min(days, 30)))


@router.get("/nexus/profiles")
async def nexus_profiles(request: Request):
    await _admin(request)
    try:
        return {"rows": await list_profiles(await get_nexus_config())}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(e)[:300])


class NexusTest(BaseModel):
    phone: str
    kind: str = "template"  # template | text | sms | document | voice
    message: Optional[str] = None
    template_name: Optional[str] = None
    values: Optional[List[str]] = None


@router.post("/nexus/test")
async def nexus_test(body: NexusTest, request: Request):
    """Fire ONE real message to a phone number (the admin's own, normally) and remember the outcome."""
    me = await _admin(request)
    cfg = await get_nexus_config()
    if not cfg:
        raise HTTPException(status_code=400, detail="Save the Nexus settings first")
    msg = body.message or f"Nishka One test from e& Nexus · {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M')} UTC"  # date-fmt-ok
    if body.kind == "text":
        res = await send_text(body.phone, msg, config=cfg)
    elif body.kind == "voice":   # pt.640 — the chatbot's voice reply: one spoken sentence as a voice note (needs an open 24-hour chat, like a session text)
        from routes.ai_voice import spoken_answer
        sp = await spoken_answer(body.message or "This is a test voice note from Nishka One. If you can hear it, voice replies work on this number.")
        if not sp:
            raise HTTPException(status_code=502, detail="The voice could not be made — please try again")
        msg = f"🔊 voice note · {sp['ogg']}"
        res = await send_audio(body.phone, sp["ogg"], config=cfg)
    elif body.kind == "sms":
        res = await send_sms(body.phone, msg, category="txn", config=cfg)
    elif body.kind == "document":
        tmpl = body.template_name or cfg.get("report_template_name")
        if not tmpl:
            raise HTTPException(status_code=400, detail="Pick the document (PDF) template first")
        res = await send_template(body.phone, tmpl, [msg], header_values=["https://www.w3.org/WHO/TR/WD-html40-970917/html40.pdf"], config=cfg)
    else:
        tmpl = body.template_name or cfg.get("notification_template_name")
        if not tmpl:
            raise HTTPException(status_code=400, detail="Pick the notification template first")
        res = await send_template(body.phone, tmpl, body.values or [msg], config=cfg)
    try:
        from routes.whatsapp_delivery import log_send
        await log_send(body.phone, msg, res, "routes.whatsapp_nexus", {"module": "routes.whatsapp_nexus", "kind": f"nexus_test_{body.kind}", "employee_id": me.get("employee_id")})
    except Exception:  # noqa: BLE001
        pass
    await db[COL].update_one(Q, {"$set": {"last_test": {"at": datetime.now(timezone.utc).isoformat(), "by": str(me.get("employee_id") or ""), "kind": body.kind,
                                                        "to": _mask(body.phone), "success": bool(res.get("success")), "suppressed": bool(res.get("suppressed")),
                                                        "error": res.get("error") or res.get("reason"), "http_status": res.get("http_status")}}})
    return {"kind": body.kind, "to": _mask(body.phone), **{k: res.get(k) for k in ("success", "suppressed", "reason", "error", "http_status", "message_id", "provider")},
            "response": res.get("response")}


@router.get("/nexus/delivery-webhook")
async def nexus_webhook_verify(request: Request):
    from routes.whatsapp_engati import delivery_webhook_verify
    return await delivery_webhook_verify(request)


@router.post("/nexus/delivery-webhook")
async def nexus_webhook(request: Request):
    """Nexus WhatsApp profile callback URL → same parser/store as the Engati receipts (Meta-style status events)."""
    from routes.whatsapp_engati import delivery_webhook
    return await delivery_webhook(request)
