"""pt.547 — WhatsApp links: one short, uniform address for every link the system sends + who gets one-tap approve links.

• Every URL in an outgoing WhatsApp becomes  <backend host>/l/<7-char code>  (api.nishkaone.nishkajewellery.com/l/7Kq2mXa):
  nothing about the module, request or token is visible; the code 302s to the real page (old long links keep working).
• One-tap Approve / Reject on WhatsApp only for the 'management' list (Settings → Messaging Provider; starts with the
  Management department). Everyone else gets the alert text only — "Please approve in the Nishka One portal or by e-mail."
  (their e-mail keeps the Approve / Reject buttons)."""
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from database import db
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(tags=["WhatsApp links"])
LINKS = "short_links"
SETTINGS_KEY = "wa_links"
PORTAL_TAIL = "Please approve in the Nishka One portal or by e-mail."
_ALPHABET = "23456789abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"   # no 0/O, 1/l/I
_URL_RE = re.compile(r"https?://[^\s|<>\"'()\[\]]+")
_KEEP_DAYS = 180
_cache = {"at": 0.0, "ids": None}
_indexed = False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def short_base() -> str:
    """The backend host serves every path in production (server.py catch-all) → /l/<code>; preview pods only route /api."""
    pub = (os.environ.get("PUBLIC_BASE_URL") or "").rstrip("/")
    base = pub or (os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")
    return f"{base}/l" if pub and "emergentagent.com" not in pub else f"{base}/api/l"


def _is_short(url: str) -> bool:
    p = urlparse(url)
    return bool(re.fullmatch(r"/(api/)?l/[A-Za-z0-9]{5,12}", p.path or ""))


async def _ensure_indexes() -> None:
    global _indexed
    if not _indexed:
        try:
            await db[LINKS].create_index("code", unique=True)
            await db[LINKS].create_index("url")
            _indexed = True
        except Exception as e:  # noqa: BLE001
            logger.warning("[wa-links] index setup: %s", e)


async def shorten(url: str) -> str:
    """Same long URL → same code while it is alive (an alert to 20 people = one code)."""
    if not url or _is_short(url):
        return url
    await _ensure_indexes()
    now = _now()
    hit = await db[LINKS].find_one({"url": url, "expires_at": {"$gt": now}}, {"_id": 0, "code": 1})
    if hit:
        return f"{short_base()}/{hit['code']}"
    for _ in range(5):
        code = "".join(secrets.choice(_ALPHABET) for _ in range(7))
        try:
            await db[LINKS].insert_one({"code": code, "url": url, "created_at": now, "expires_at": now + timedelta(days=_KEEP_DAYS), "hits": 0})
            return f"{short_base()}/{code}"
        except Exception:  # noqa: BLE001 — duplicate code, try another
            continue
    return url


async def shorten_text(text: str) -> str:
    """Every link in a WhatsApp text → its short code (trailing . , ; : ! ? stay outside the link)."""
    if not text or "http" not in text:
        return text
    out, last = [], 0
    for m in _URL_RE.finditer(text):
        url = m.group(0)
        trail = ""
        while url and url[-1] in ".,;:!?":
            trail, url = url[-1] + trail, url[:-1]
        try:
            short = await shorten(url)
        except Exception as e:  # noqa: BLE001 — never block a message on the link service
            logger.warning("[wa-links] shorten failed: %s", e)
            short = url
        out += [text[last:m.start()], short, trail]
        last = m.end()
    out.append(text[last:])
    return "".join(out)


async def _management_default() -> List[str]:
    return [u["employee_id"] async for u in db.users.find({"department": {"$regex": r"^\s*management\s*$", "$options": "i"}, "is_active": {"$ne": False}},
                                                          {"_id": 0, "employee_id": 1}).sort("employee_id", 1)]


async def one_tap_ids() -> List[str]:
    if _cache["ids"] is not None and time.time() - _cache["at"] < 60:
        return _cache["ids"]
    doc = await db.app_settings.find_one({"key": SETTINGS_KEY}, {"_id": 0, "one_tap_ids": 1}) or {}
    ids = [str(x) for x in doc["one_tap_ids"]] if isinstance(doc.get("one_tap_ids"), list) else await _management_default()
    _cache.update(at=time.time(), ids=ids)
    return ids


async def one_tap_on_whatsapp(employee_id: str) -> bool:
    """Only the management list gets one-tap Approve / Reject links on WhatsApp."""
    return str(employee_id or "") in await one_tap_ids()


# ─────────────────────────────── routes ───────────────────────────────
def _gone_page() -> HTMLResponse:
    return HTMLResponse("<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>Nishka One</title>"
                        "<style>body{font-family:Segoe UI,Arial,sans-serif;background:#F8FAFC;color:#1E293B;display:flex;min-height:90vh;align-items:center;justify-content:center;margin:0}"
                        ".c{background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:26px 28px;max-width:420px}h1{font-size:19px;margin:0 0 8px;color:#C04365}</style></head>"
                        "<body><div class='c' data-testid='short-link-gone'><h1>This link has expired</h1><p>Open the Nishka One app or portal to see it.</p></div></body></html>", status_code=410)


async def _follow(code: str):
    if not re.fullmatch(r"[A-Za-z0-9]{5,12}", code or ""):
        return _gone_page()
    row = await db[LINKS].find_one_and_update({"code": code, "expires_at": {"$gt": _now()}}, {"$inc": {"hits": 1}, "$set": {"last_at": _now()}}, projection={"_id": 0, "url": 1})
    if not row:
        return _gone_page()
    return RedirectResponse(row["url"], status_code=302, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/l/{code}", include_in_schema=False)
async def follow_root(code: str):
    return await _follow(code)


@router.get("/api/l/{code}", include_in_schema=False)
async def follow_api(code: str):
    return await _follow(code)


def _admin(request: Request) -> dict:
    me = current_actor(request)
    if not is_full_access(str(me.get("employee_id") or ""), str(me.get("role") or "")):
        raise HTTPException(status_code=403, detail="Only SuperAdmin can change who gets one-tap approve links")
    return me


async def _people(ids: List[str]) -> list:
    rows = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1})}
    return [rows.get(i) or {"employee_id": i, "name": i} for i in ids]


@router.get("/api/whatsapp/links/settings")
async def get_link_settings(request: Request):
    _admin(request)
    doc = await db.app_settings.find_one({"key": SETTINGS_KEY}, {"_id": 0}) or {}
    ids = await one_tap_ids()
    return {"one_tap_ids": ids, "people": await _people(ids), "from_default": not isinstance(doc.get("one_tap_ids"), list),
            "example": f"{short_base()}/7Kq2mXa", "portal_tail": PORTAL_TAIL, "updated_by": doc.get("updated_by"), "updated_at": doc.get("updated_at")}


@router.get("/api/whatsapp/links/people")
async def search_people(request: Request, q: str = ""):
    _admin(request)
    s = (q or "").strip()
    if len(s) < 2:
        return {"rows": []}
    rx = {"$regex": re.escape(s), "$options": "i"}
    rows = await db.users.find({"is_active": {"$ne": False}, "$or": [{"name": rx}, {"employee_id": rx}, {"designation": rx}]},
                               {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "department": 1}).limit(15).to_list(15)
    return {"rows": rows}


class LinkSettingsIn(BaseModel):
    one_tap_ids: Optional[List[str]] = None
    reset_to_management: Optional[bool] = None


@router.put("/api/whatsapp/links/settings")
async def save_link_settings(body: LinkSettingsIn, request: Request):
    me = _admin(request)
    if body.reset_to_management:
        upd = {"one_tap_ids": None}
    elif body.one_tap_ids is not None:
        ids = list(dict.fromkeys(str(x).strip() for x in body.one_tap_ids if str(x).strip()))[:60]
        found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1})}
        unknown = [i for i in ids if i not in found]
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown employee ID(s): {', '.join(unknown)}")
        upd = {"one_tap_ids": ids}
    else:
        raise HTTPException(status_code=400, detail="Nothing to save")
    await db.app_settings.update_one({"key": SETTINGS_KEY}, {"$set": {**upd, "key": SETTINGS_KEY, "updated_at": _now().isoformat(), "updated_by": {"employee_id": me.get("employee_id"), "name": me.get("name")}}}, upsert=True)
    _cache.update(at=0.0, ids=None)
    return await get_link_settings(request)
