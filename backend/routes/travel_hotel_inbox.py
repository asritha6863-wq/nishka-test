"""pt.511 — hotel replies read straight from the Nishka One mailbox (Microsoft Graph, app-only, Mail.Read).
Every 3 minutes the inbox is listed since the last cursor; a mail that carries a hotel reference (Ref H-xxxxxx) or comes from a hotel asked /
booked on a live trip goes through the same reader as a forwarded mail (`inbound_hotel_reply`): rates land as that hotel's answer, booking-stage
mails are attached for the desk. Read-only — nothing is moved or marked; each message id is processed once (unique index)."""
import asyncio
import base64
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, HTTPException, Request
from pymongo.errors import DuplicateKeyError

from database import db
from helpers.org import ACTIVE_FILTER
from routes.travel import REQ, _ctx, _now, get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel hotel inbox"])

GRAPH = "https://graph.microsoft.com/v1.0"
STATE = "travel_inbox_state"
SEEN = "travel_inbox_seen"
POLL_SEC = 180
NUDGE_EVERY_SEC = 900
_NUDGE_RUN = {"at": datetime(2000, 1, 1, tzinfo=timezone.utc)}
MAX_ATTACH = 10 * 1024 * 1024
LIVE_HOTEL = ("with_travel_desk", "options_sent", "option_selected", "hotel_requested", "hotel_confirmed", "payment_sent", "booked")
SKIP_RX = re.compile(r"^(undeliverable|delivery status notification|mail delivery failed|automatic reply|auto(matic)?[- ]?reply|out of (the )?office|returned mail)", re.I)
SKIP_SENDER = re.compile(r"(mailer-daemon|postmaster|no-?reply|microsoftexchange)", re.I)
_token = {"value": None, "exp": 0.0}
_lock = asyncio.Lock()


def _cfg() -> dict:
    return {"tenant": os.environ.get("MS_GRAPH_TENANT_ID") or "", "client": os.environ.get("MS_GRAPH_CLIENT_ID") or "", "secret": os.environ.get("MS_GRAPH_CLIENT_SECRET") or ""}


def configured() -> bool:
    return all(_cfg().values())


async def _mailbox() -> str:
    from routes.email_service import get_email_config
    return os.environ.get("MS_GRAPH_MAILBOX") or (await get_email_config()).get("sender_email") or ""


async def _access_token(client: httpx.AsyncClient) -> str:
    now = asyncio.get_running_loop().time()
    if _token["value"] and now < _token["exp"] - 120:
        return _token["value"]
    c = _cfg()
    r = await client.post(f"https://login.microsoftonline.com/{c['tenant']}/oauth2/v2.0/token",
                          data={"client_id": c["client"], "client_secret": c["secret"], "scope": "https://graph.microsoft.com/.default", "grant_type": "client_credentials"})
    if r.status_code != 200:
        raise RuntimeError(f"Microsoft sign-in failed ({r.status_code}): {(r.json().get('error_description') if r.headers.get('content-type', '').startswith('application/json') else r.text)[:200]}")
    data = r.json()
    _token.update({"value": data["access_token"], "exp": now + int(data.get("expires_in", 3600))})
    return _token["value"]


async def _get(client: httpx.AsyncClient, url: str, params=None, headers=None) -> dict:
    for attempt in range(4):
        h = {"Authorization": f"Bearer {await _access_token(client)}", "Accept": "application/json", **(headers or {})}
        r = await client.get(url if url.startswith("http") else GRAPH + url, params=params, headers=h)
        if r.status_code in (429, 500, 502, 503, 504):
            await asyncio.sleep(min(30, int(r.headers.get("Retry-After") or 2 ** attempt)))
            continue
        if r.status_code == 401 and attempt == 0:
            _token["value"] = None
            continue
        if r.status_code != 200:
            raise RuntimeError(f"Microsoft Graph {r.status_code}: {r.text[:200]}")
        return r.json()
    raise RuntimeError("Microsoft Graph kept throttling — will retry")


async def _attachments(client: httpx.AsyncClient, mb: str, mid: str) -> list:
    out = []
    page = await _get(client, f"/users/{mb}/messages/{mid}/attachments", params={"$select": "id,name,contentType,size,isInline"})
    for a in page.get("value") or []:
        if a.get("@odata.type") != "#microsoft.graph.fileAttachment" or a.get("isInline") or int(a.get("size") or 0) > MAX_ATTACH:
            continue
        one = await _get(client, f"/users/{mb}/messages/{mid}/attachments/{a['id']}")
        if one.get("contentBytes"):
            out.append({"name": (a.get("name") or "attachment")[:140], "content_type": a.get("contentType") or "application/octet-stream", "data": base64.b64decode(one["contentBytes"])})
    return out[:6]


async def _find_trip(subject: str, text: str, sender: str):
    from routes.travel_hotel import REF_RX
    m = REF_RX.search(f"{subject}\n{text[:6000]}")
    if m:
        ref = m.group(1).lower()
        doc = await db[REQ].find_one({"$or": [{"hotel_rfq.hotels.rfq_id": ref}, {"hotel_booking.hotel.rfq_id": ref}]}, {"_id": 0})
        if doc:
            return doc
    if sender:
        return await db[REQ].find_one({"status": {"$in": list(LIVE_HOTEL)}, "$or": [{"hotel_rfq.hotels.email": sender}, {"hotel_booking.hotel.email": sender}]}, {"_id": 0},
                                      sort=[("updated_at", -1)])
    return None


async def _handle(client: httpx.AsyncClient, mb: str, m: dict, s: dict) -> dict:
    from routes.travel_desk_tools import _email_inputs, route_agency_mail
    from routes.travel_hotel import inbound_hotel_reply
    subject = m.get("subject") or ""
    frm = (m.get("from") or {}).get("emailAddress") or {}
    sender = (frm.get("address") or "").lower()
    if SKIP_RX.search(subject.strip()) or SKIP_SENDER.search(sender) or sender == mb.lower():
        return {"status": "skipped", "reason": "auto-reply / bounce / own mail"}
    text = ((m.get("body") or {}).get("content") or "")[:20000]
    doc = await _find_trip(subject, text, sender)
    how, saved = "hotel", False
    if not doc:
        doc, how, saved = await _agency_trip(subject, text, sender, mb, s)
    if not doc:
        return {"status": "ignored"}
    if doc.get("status") in ("rejected", "withdrawn", "cancelled", "paid"):
        return {"status": "closed_trip", "number": doc.get("number")}
    mail = {"subject": subject, "sender": f"{frm.get('name') or ''} <{sender}>".strip(), "text": text,
            "attachments": await _attachments(client, mb, m["id"]) if m.get("hasAttachments") else []}
    if how != "hotel":   # pt.513 — travel agency quote / e-ticket
        res = await route_agency_mail(mail, s, doc=doc, log_extra={"log_id": m["id"][-24:], "source": "graph", "matched_by": how}, from_agency=saved, drop_empty=True)
        kind = ("agency_ticket" if res.get("ticket") else "agency_quote" if res.get("inbox_id")
                else "hotel" if res.get("hotel_email") or res.get("hotel_rates") or res.get("hotel_stage") else None)
        return {"status": "matched" if kind else "ignored", "kind": kind, "number": doc.get("number"),
                **{k: v for k, v in res.items() if k in ("reason", "pnr", "auto_booked", "flight", "files", "inbox_id")}}
    txt, imgs, _ = _email_inputs(mail)
    log = {"log_id": m["id"][-24:], "at": _now(), "subject": subject[:200], "sender": mail["sender"][:160], "attachments": [a["name"] for a in mail["attachments"]][:10],
           "number": doc.get("number"), "trip_id": doc["trip_id"], "source": "graph"}
    res = await inbound_hotel_reply(doc, mail, txt, imgs, s, log)
    return {"status": "matched" if res else "unmatched_hotel", "number": doc.get("number"), **(res or {})}


FWD_RX = re.compile(r"^\s*(re:\s*)*(fwd?|fw)\s*:", re.I)
AGENCY_OPEN = ("with_travel_desk", "options_sent", "option_selected", "pending_reapproval", "booked")


async def _agency_trip(subject: str, text: str, sender: str, mb: str, s: dict) -> tuple:
    """pt.513 — (trip, how, from_saved_agency). A trip number in the mail wins (our own staff only when they forward);
    else a saved agency address → its most recent open trip it was asked about (RFQ or booking request)."""
    from routes.travel_desk_tools import TRIP_RX, agency_key
    vendors = s.get("vendors") or []
    key, _ = agency_key(sender, vendors)
    saved = key in {v.get("name") for v in vendors if v.get("name")}
    internal = sender.endswith("@" + mb.split("@")[-1])
    hit = TRIP_RX.search(subject) or TRIP_RX.search(text[:6000])
    if hit:
        if internal and not FWD_RX.search(subject):
            return None, None, False
        doc = await db[REQ].find_one({"number": hit.group(0).upper()}, {"_id": 0})
        return (doc, "trip_number", saved) if doc else (None, None, False)
    if not saved or internal:
        return None, None, False
    doc = await db[REQ].find_one({"status": {"$in": list(AGENCY_OPEN)}, "$or": [{"rfq_sent.vendors": key}, {"booking_orders.vendor": key}]}, {"_id": 0}, sort=[("updated_at", -1)])
    return (doc, "agency_address", True) if doc else (None, None, False)


async def _process(client: httpx.AsyncClient, mb: str, m: dict, s: dict, out: dict) -> dict:
    try:
        r = await _handle(client, mb, m, s)
    except Exception as e:  # noqa: BLE001
        logger.error("[hotel-inbox] message %s failed: %s", m.get("id", "")[-12:], e)
        out["errors"] += 1
        return {"status": "error", "error": str(e)[:200]}
    out["matched" if r["status"] == "matched" else "ignored"] += 1
    return r


async def _retry_failed(client: httpx.AsyncClient, mb: str, s: dict, out: dict):
    """A mail that failed (reader / attachment hiccup) is fetched again on the next passes — up to 3 attempts."""
    for row in await db[SEEN].find({"result.status": "error", "attempts": {"$lt": 3}}, {"_id": 0, "msg_id": 1}).to_list(10):
        try:
            m = await _get(client, f"/users/{mb}/messages/{row['msg_id']}", params={"$select": "id,receivedDateTime,subject,from,body,hasAttachments"},
                           headers={"Prefer": 'IdType="ImmutableId", outlook.body-content-type="text"'})
        except Exception as e:  # noqa: BLE001
            await db[SEEN].update_one({"msg_id": row["msg_id"]}, {"$inc": {"attempts": 1}, "$set": {"result.error": str(e)[:200]}})
            continue
        r = await _process(client, mb, m, s, out)
        await db[SEEN].update_one({"msg_id": row["msg_id"]}, {"$set": {"result": r, "retried_at": _now()}, "$inc": {"attempts": 1}})


async def poll_once(manual: bool = False) -> dict:
    """One pass over the inbox since the cursor; safe to call from two pods (each message is claimed once)."""
    if not configured():
        return {"configured": False}
    if _lock.locked():
        return {"busy": True}
    async with _lock:
        s = await get_settings()
        mb = await _mailbox()
        st = await db[STATE].find_one({"key": "hotel_inbox"}, {"_id": 0}) or {}
        since = st.get("cursor") or (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        out = {"checked": 0, "matched": 0, "ignored": 0, "errors": 0, "since": since}
        newest = since
        await db[SEEN].create_index("msg_id", unique=True)
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
                url, params, pages = f"/users/{mb}/mailFolders/inbox/messages", {
                    "$filter": f"receivedDateTime gt {since}", "$orderby": "receivedDateTime asc", "$top": "50",
                    "$select": "id,internetMessageId,receivedDateTime,subject,from,body,hasAttachments"}, 0
                while url and pages < 6:
                    page = await _get(client, url, params=params, headers={"Prefer": 'IdType="ImmutableId", outlook.body-content-type="text"'})
                    params, pages = None, pages + 1
                    for m in page.get("value") or []:
                        out["checked"] += 1
                        newest = max(newest, m.get("receivedDateTime") or newest)
                        try:
                            await db[SEEN].insert_one({"msg_id": m["id"], "at": _now(), "received": m.get("receivedDateTime"), "subject": (m.get("subject") or "")[:200],
                                                       "sender": (((m.get("from") or {}).get("emailAddress") or {}).get("address") or "")[:160]})
                        except DuplicateKeyError:
                            continue
                        r = await _process(client, mb, m, s, out)
                        await db[SEEN].update_one({"msg_id": m["id"]}, {"$set": {"result": r}, "$inc": {"attempts": 1}})
                    url = page.get("@odata.nextLink")
                await _retry_failed(client, mb, s, out)
            await db[STATE].update_one({"key": "hotel_inbox"}, {"$set": {"cursor": newest, "last_run": _now(), "last_ok": _now(), "last_error": None, "mailbox": mb,
                                                                         "last_result": out, "manual": manual}}, upsert=True)
        except Exception as e:  # noqa: BLE001 — cursor not advanced; next pass retries
            logger.error("[hotel-inbox] poll failed: %s", e)
            await db[STATE].update_one({"key": "hotel_inbox"}, {"$set": {"last_run": _now(), "last_error": str(e)[:300], "mailbox": mb}}, upsert=True)
            out["error"] = str(e)[:300]
        return out


async def _loop():
    from routes.email_service import _is_preview_pod
    await asyncio.sleep(60)
    logger.info("[hotel-inbox] poller started (every %ss, configured=%s)", POLL_SEC, configured())
    while True:
        try:
            if configured() and not _is_preview_pod():
                res = await poll_once()
                if res.get("matched") or res.get("error"):
                    logger.info("[hotel-inbox] %s", res)
                lk = ((await db[STATE].find_one({"key": "hotel_inbox"}, {"_id": 0, "lock": 1}) or {}).get("lock") or {})
                if not lk.get("checked_at") or datetime.now(timezone.utc) - datetime.fromisoformat(lk["checked_at"]) > timedelta(hours=24):
                    await lock_check()
            if not _is_preview_pod() and (datetime.now(timezone.utc) - _NUDGE_RUN["at"]).total_seconds() >= NUDGE_EVERY_SEC:
                _NUDGE_RUN["at"] = datetime.now(timezone.utc)   # pt.515 — reply watch right after the fresh replies were read
                from routes.travel import get_settings
                from routes.travel_reply_watch import run_reply_nudges
                res = await run_reply_nudges(await get_settings())
                if res.get("trips"):
                    logger.info("[travel-reply-watch] %s", res)
        except Exception as e:  # noqa: BLE001
            logger.error("[hotel-inbox] loop error: %s", e)
        await asyncio.sleep(POLL_SEC)


# ─────────────── pt.513 — is the app locked to the Nishka One mailbox? (Exchange RBAC for Applications) ───────────────
LOCK_SCOPE = "Nishka One mailbox only"


def _claims(tok: str) -> dict:
    try:
        p = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except Exception:  # noqa: BLE001
        return {}


def _mask(e: str) -> str:
    u, _, d = e.partition("@")
    return f"{u[:1]}***@{d}"


def lock_commands(app_id: str, sp_oid: str, mb: str) -> list:
    """The Exchange Online PowerShell lines that limit this app to the one mailbox (pasted by the owner / IT)."""
    return ["Connect-ExchangeOnline",
            f'New-ServicePrincipal -AppId {app_id} -ObjectId {sp_oid or "<enterprise-app-object-id>"} -DisplayName "Nishka One mail reader"',
            f"New-ManagementScope -Name \"{LOCK_SCOPE}\" -RecipientRestrictionFilter \"PrimarySmtpAddress -eq '{mb}'\"",
            f'New-ManagementRoleAssignment -App {app_id} -Role "Application Mail.Read" -CustomResourceScope "{LOCK_SCOPE}"',
            f"Test-ServicePrincipalAuthorization -Identity {app_id} -Resource {mb}"]


async def _can_read(client: httpx.AsyncClient, addr: str) -> int:
    r = await client.get(f"{GRAPH}/users/{addr}/mailFolders/inbox/messages", params={"$top": "1", "$select": "id"},
                         headers={"Authorization": f"Bearer {await _access_token(client)}", "Accept": "application/json"})
    return r.status_code


async def _other_mailboxes(mb: str) -> list:
    dom = mb.split("@")[-1]
    rx = {"$regex": f"@{re.escape(dom)}$", "$options": "i"}
    out = []
    async for u in db.users.find({"$or": [{"work_email": rx}, {"email": rx}], **ACTIVE_FILTER}, {"_id": 0, "work_email": 1, "email": 1}).sort("employee_id", 1).limit(40):
        for e in (u.get("work_email"), u.get("email")):
            e = (e or "").strip().lower()
            if e.endswith("@" + dom) and e != mb and e not in out:
                out.append(e)
    return out


async def lock_check() -> dict:
    """Read-only: can the app open the Nishka One inbox, and is another company inbox refused? Only the HTTP status is looked at — no mail is read."""
    mb = (await _mailbox()).lower()
    others = await _other_mailboxes(mb)
    _token["value"] = None   # a fresh token, so a Microsoft change made a moment ago is seen
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
        cl = _claims(await _access_token(client))
        own, other = await _can_read(client, mb), None
        for e in others[:6]:
            code = await _can_read(client, e)
            if code != 404:
                other = {"address": _mask(e), "status": code}
                break
    codes = [own] + ([other["status"]] if other else [])
    state = ("error" if any(c >= 500 or c == 429 for c in codes) else "own_blocked" if own != 200
             else "unknown" if not other or other["status"] not in (200, 401, 403) else "open" if other["status"] == 200 else "locked")
    app_id = cl.get("appid") or _cfg()["client"]
    lock = {"state": state, "checked_at": _now(), "mailbox": mb, "own_status": own, "other": other, "app_id": app_id, "sp_oid": cl.get("oid") or "",
            "entra_mail_roles": sorted(r for r in cl.get("roles") or [] if r.startswith("Mail.")), "commands": lock_commands(app_id, cl.get("oid") or "", mb)}
    await db[STATE].update_one({"key": "hotel_inbox"}, {"$set": {"lock": lock}}, upsert=True)
    return lock


def start_hotel_inbox_poller():
    asyncio.ensure_future(_loop())


@router.get("/hotel-inbox")
async def inbox_status(request: Request):
    from routes.email_service import _is_preview_pod
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"] or caps["ops_head"]):
        raise HTTPException(status_code=403, detail="Only the travel desk, Operations Head or admins can see the hotel inbox")
    st = await db[STATE].find_one({"key": "hotel_inbox"}, {"_id": 0}) or {}
    recent = await db[SEEN].find({"result.status": {"$in": ["matched", "unmatched_hotel", "error"]}}, {"_id": 0, "msg_id": 0}).sort("at", -1).to_list(8)
    return {"configured": configured(), "mailbox": await _mailbox(), "auto": configured() and not _is_preview_pod(), "every_min": POLL_SEC // 60,
            "last_run": st.get("last_run"), "last_ok": st.get("last_ok"), "last_error": st.get("last_error"), "last_result": st.get("last_result"), "recent": recent,
            "lock": st.get("lock")}


@router.post("/hotel-inbox/lock-check")
async def inbox_lock_check(request: Request):
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk or admins can check the mailbox lock")
    if not configured():
        raise HTTPException(status_code=400, detail="The Nishka One mailbox is not connected yet — IT adds the 3 Microsoft codes first")
    try:
        return await lock_check()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Could not check the lock — {str(e)[:200]}")


@router.post("/hotel-inbox/check")
async def inbox_check(request: Request):
    actor, s, caps = await _ctx(request)
    if not (caps["desk"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the travel desk or admins can check the hotel inbox")
    if not configured():
        raise HTTPException(status_code=400, detail="The Nishka One mailbox is not connected yet — IT adds the 3 Microsoft codes first")
    return await poll_once(manual=True)
