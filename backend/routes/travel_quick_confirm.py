"""pt.376 — Requester quick confirm: a single-quote recommendation carries a one-tap link in the WhatsApp / e-mail message.
  GET  /api/travel/confirm/{token}  → shows the recommended flight / hotel + a Confirm button (GET never mutates — WhatsApp fetches links for previews)
  POST /api/travel/confirm/{token}  → single-use: selects the recommended option AS THE REQUESTER (same quote-validity / policy / re-approval rules as the app)
Tokens are HMAC-SHA256 hashed with JWT_SECRET, bound to the options batch (options.sent_at), retire when options are re-sent and expire with the quote (max 7 days)."""
import hashlib
import hmac
import html
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from database import db
from routes.travel import REQ, CABINS, STATUSES, _now, _r2, ddmmyyyy, to_aed, _active_lines, get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/travel", tags=["Travel quick confirm"])
TOKENS = "travel_confirm_tokens"
MAX_DAYS = 7
UAE = timedelta(hours=4)


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), raw.encode(), hashlib.sha256).hexdigest()


def _base() -> str:
    return (os.environ.get("PUBLIC_BASE_URL") or os.environ.get("REACT_APP_BACKEND_URL") or "").rstrip("/")


def _ip(request: Request) -> str:
    return request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")


def _utc(dt) -> datetime:
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hhmm(dt) -> str:
    return (_utc(dt) + UAE).strftime("%d/%m/%Y %H:%M")


def _money(v, cur: str) -> str:
    return f"{cur} {float(v or 0):,.2f}"


async def make_confirm_link(doc: dict) -> Optional[dict]:
    """Called from put_options for single-quote sends: one fresh token per options batch (older live tokens for the trip retire)."""
    opts = doc.get("options") or {}
    req = str((doc.get("requested_by") or {}).get("employee_id") or "")
    if not req or not _base():
        return None
    now = datetime.now(timezone.utc)
    exp = now + timedelta(days=MAX_DAYS)
    valid = [o["valid_until"] for o in (opts.get("flight") or []) + (opts.get("hotel") or []) if o.get("valid_until")]
    if valid:
        try:  # end of the quote's last day (UAE), but never less than an hour from now
            exp = min(exp, max(datetime.fromisoformat(min(valid)).replace(tzinfo=timezone.utc) + timedelta(days=1) - UAE, now + timedelta(hours=1)))
        except ValueError:
            pass
    raw = secrets.token_urlsafe(24)
    await db[TOKENS].update_many({"trip_id": doc["trip_id"], "used_at": None}, {"$set": {"used_at": now, "superseded": True}})
    await db[TOKENS].insert_one({"token_hash": _hash(raw), "trip_id": doc["trip_id"], "number": doc.get("number"), "employee_id": req, "sent_at": opts.get("sent_at"),
                                 "created_at": now, "expires_at": exp, "used_at": None})
    try:
        await db[TOKENS].create_index("expires_at", expireAfterSeconds=0)
    except Exception:  # noqa: BLE001
        pass
    return {"link": f"{_base()}/api/travel/confirm/{raw}", "at": _now(), "expires_at": exp.isoformat(), "sent_at": opts.get("sent_at")}


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>{html.escape(title)} · Nishka One</title>
<style>body{{margin:0;background:#FBF4F6;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1F2937}}.box{{max-width:460px;margin:28px auto;background:#fff;border-radius:16px;box-shadow:0 10px 30px rgba(192,67,101,.12);overflow:hidden}}
.hd{{background:#C04365;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700}}.bd{{padding:22px 20px}}h1{{font-size:20px;margin:0 0 10px}}p{{margin:0 0 10px;font-size:14px;line-height:1.5}}
dl{{margin:12px 0;font-size:13px;display:grid;grid-template-columns:auto 1fr;gap:4px 12px}}dt{{color:#6B7280}}dd{{margin:0;font-weight:600}}
.opt{{border:1px solid #E5E7EB;border-radius:12px;padding:12px 14px;margin:10px 0;background:#F9FAFB}}.opt b{{font-size:15px}}.opt .sub{{font-size:12.5px;color:#4B5563;margin-top:4px;line-height:1.5}}.opt .amt{{font-size:15px;font-weight:800;color:#0F766E;margin-top:6px}}
.total{{display:flex;justify-content:space-between;align-items:baseline;font-size:15px;font-weight:800;padding:10px 2px;border-top:2px solid #111827;margin-top:8px}}.total small{{font-weight:500;color:#6B7280;font-size:12px}}
.note{{border-left:3px solid #C04365;background:#FDF2F5;padding:8px 12px;font-size:13px;margin:10px 0;border-radius:0 8px 8px 0}}.amber{{border-left-color:#B45309;background:#FFFBEB}}
button{{width:100%;border:0;border-radius:999px;background:#0F766E;color:#fff;font-weight:800;font-size:15px;padding:13px;cursor:pointer;margin-top:6px}}button:hover{{background:#0B5E58}}
a.alt{{display:block;text-align:center;margin-top:12px;font-size:13.5px;color:#C04365;font-weight:700;text-decoration:none}}.ok{{color:#0F766E}}.bad{{color:#B91C1C}}.muted{{color:#6B7280;font-size:12px}}</style></head>
<body><div class="box"><div class="hd">Nishka One · Travel</div><div class="bd">{body}</div></div></body></html>"""
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"})


def _app(doc: dict) -> str:
    return f"{_base()}/travel/{doc['trip_id']}"


def _state(rec: dict, doc: Optional[dict]) -> str:
    if not doc:
        return "gone"
    if rec.get("used_at"):
        return "superseded" if rec.get("superseded") else "used"
    if datetime.now(timezone.utc) > _utc(rec["expires_at"]):
        return "expired"
    if (doc.get("options") or {}).get("sent_at") != rec.get("sent_at"):
        return "superseded"
    if doc.get("status") != "options_sent":
        return "moved"
    return "ok"


def _closed_page(state: str, rec: dict, doc: Optional[dict]) -> HTMLResponse:
    num = html.escape(rec.get("number") or "")
    app = f"<a class='alt' href='{html.escape(_app(doc))}' data-testid='confirm-link-app'>Open the trip in the app</a>" if doc else ""
    if state == "used":
        sel = (doc or {}).get("selection") or {}
        when = f" at {_hhmm(rec['used_at'])} GST" if rec.get("used_at") else ""
        return _page("Already confirmed", f"<h1 class='ok'>✓ Already confirmed</h1><p>The option for <b>{num}</b> was confirmed{when}{' by ' + html.escape((sel.get('by') or {}).get('name') or '') if sel.get('by') else ''}. The travel desk is booking it — tickets appear under My Trips.</p>{app}", 410)
    if state == "superseded":
        return _page("Options updated", f"<h1 class='bad'>These options were replaced</h1><p>The travel desk sent newer options for <b>{num}</b> after this message. Please use the latest message or open the app.</p>{app}", 410)
    if state == "expired":
        return _page("Link expired", f"<h1 class='bad'>This link has expired</h1><p>Confirm links last until the quote's validity (max 7 days). Open the trip in the app to choose, or ask the travel desk for fresh options.</p>{app}", 410)
    if state == "moved":
        st = STATUSES.get((doc or {}).get("status"), (doc or {}).get("status") or "")
        return _page("Nothing to confirm", f"<h1>Nothing to confirm</h1><p><b>{num}</b> is now <b>{html.escape(str(st))}</b> — the option was already chosen or the request moved on.</p>{app}", 410)
    return _page("Link not valid", "<h1 class='bad'>This link is not valid</h1><p>It may have expired. Open <b>My Trips</b> in the Nishka One app to see your options.</p>", 404)


def _when(v) -> str:
    """Desk free-text times stay as typed; ISO-looking values ('2026-11-24 08:10' / '2026-11-24T08:10') print as DD/MM/YYYY HH:MM."""
    s = str(v or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}:\d{2}))?", s)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" + (f" {m.group(4)}" if m.group(4) else "") if m else s


def _flight_html(fo: dict, cur: str) -> str:
    sub = " · ".join(x for x in [CABINS.get(fo.get("cabin_class"), ""), f"dep {_when(fo['depart_at'])}" if fo.get("depart_at") else "", f"arr {_when(fo['arrive_at'])}" if fo.get("arrive_at") else "",
                                f"back {_when(fo['return_depart_at'])}" if fo.get("return_depart_at") else "", fo.get("baggage") or "", fo.get("rules") or ""] if x)
    tail = " · ".join(x for x in [f"quote valid till {ddmmyyyy(fo['valid_until'])}" if fo.get("valid_until") else "", fo.get("note") or ""] if x)
    return (f"<div class='opt' data-testid='confirm-link-flight'>✈️ <b>{html.escape(fo.get('airline') or '')}</b> <span class='muted'>{html.escape(fo.get('flight_numbers') or '')}</span>"
            f"<div class='sub'>{html.escape(sub)}</div>" + (f"<div class='sub' style='white-space:pre-line'>{html.escape(fo['itinerary'])}</div>" if fo.get("itinerary") else "")
            + f"<div class='amt'>{_money(fo.get('total'), cur)} <small class='muted' style='font-weight:500'>· {_money(fo.get('fare_per_person'), cur)}/person" + (f" + {_money(fo.get('taxes'), cur)} taxes" if _r2(fo.get("taxes")) else "") + "</small></div>"
            + (f"<div class='sub'>{html.escape(tail)}</div>" if tail else "") + "</div>")


def _hotel_html(ho: dict, cur: str) -> str:
    sub = " · ".join(x for x in [ho.get("room_type") or "", ho.get("address") or "", ho.get("distance") or ""] if x)
    tail = " · ".join(x for x in [f"quote valid till {ddmmyyyy(ho['valid_until'])}" if ho.get("valid_until") else "", ho.get("note") or ""] if x)
    return (f"<div class='opt' data-testid='confirm-link-hotel'>🏨 <b>{html.escape(ho.get('name') or '')}</b><div class='sub'>{html.escape(sub)}</div>"
            f"<div class='amt'>{_money(ho.get('total'), cur)} <small class='muted' style='font-weight:500'>· {_money(ho.get('rate_per_night'), cur)}/night × {ho.get('nights') or 1} night(s) × {ho.get('rooms') or 1} room(s)" + (f" + {_money(ho.get('taxes'), cur)} taxes" if _r2(ho.get("taxes")) else "") + "</small></div>"
            + (f"<div class='sub'>{html.escape(tail)}</div>" if tail else "") + "</div>")


def _body(doc: dict, s: dict, rec: dict) -> str:
    from helpers import travel_policy
    cur = doc.get("currency") or "AED"
    opts = doc.get("options") or {}
    fo = (opts.get("flight") or [None])[0]
    ho = (opts.get("hotel") or [None])[0]
    total = _r2((fo or {}).get("total")) + _r2((ho or {}).get("total"))
    aed = f"<small>≈ AED {to_aed(total, cur, s):,.0f}</small>" if cur != "AED" else ""
    dates = ddmmyyyy(doc.get("depart_date")) + (f" – {ddmmyyyy(doc.get('return_date'))}" if doc.get("return_date") and doc.get("return_date") != doc.get("depart_date") else "")
    who = ", ".join(t["name"] for t in _active_lines(doc)) or "—"
    pol = travel_policy.evaluate_select(doc, fo, ho, s)
    msg = f"<div class='note' data-testid='confirm-link-message'>💬 Travel desk: {html.escape(opts.get('message') or '')}</div>" if opts.get("message") else ""
    sender = html.escape(((opts.get("sent_by") or {}).get("name") or "the travel desk"))
    route = doc.get("route") or f"{doc.get('from_city')} → {doc.get('to_city')}"
    if pol["blocked"]:
        action = (f"<div class='note amber' data-testid='confirm-link-blocked'>⚠ Travel policy: {html.escape(' · '.join(pol['blocked']))}. This option cannot be confirmed — please open the app and ask the desk for alternatives.</div>"
                  f"<a class='alt' href='{html.escape(_app(doc))}' data-testid='confirm-link-app'>Open the trip in the app</a>")
    else:
        ops = f"<div class='note amber' data-testid='confirm-link-reapproval'>⚠ {html.escape('; '.join(pol['ops']))} — confirming sends it to the Operations Head for re-approval before booking.</div>" if pol["ops"] else ""
        action = (f"{ops}<form method='post'><button type='submit' data-testid='confirm-link-accept'>Confirm this option</button></form>"
                  f"<a class='alt' href='{html.escape(_app(doc))}' data-testid='confirm-link-app'>I'd like alternatives — open the app</a>")
    return (f"<h1>Confirm this option?</h1><p>{sender} recommends the option below for <b>{html.escape(doc.get('number') or '')}</b>. One tap and the desk books it.</p>"
            f"<dl><dt>Route</dt><dd>{html.escape(route)}</dd><dt>Dates</dt><dd>{html.escape(dates)}</dd><dt>Travelers</dt><dd>{html.escape(who)}</dd></dl>"
            f"{msg}{_flight_html(fo, cur) if fo else ''}{_hotel_html(ho, cur) if ho else ''}"
            f"<div class='total' data-testid='confirm-link-total'><span>Total for the party</span><span>{_money(total, cur)} {aed}</span></div>{action}"
            f"<p class='muted' style='margin-top:14px'>This link is for {html.escape((doc.get('requested_by') or {}).get('name') or 'the requester')} only · single-use · valid till {_hhmm(rec['expires_at'])} GST.</p>")


@router.get("/confirm/{token}", response_class=HTMLResponse)
async def confirm_page(token: str):
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        return _closed_page("gone", {}, None)
    doc = await db[REQ].find_one({"trip_id": rec["trip_id"]}, {"_id": 0})
    state = _state(rec, doc)
    if state != "ok":
        return _closed_page(state, rec, doc)
    return _page(f"Confirm your travel option · {doc.get('number')}", _body(doc, await get_settings(), rec))


@router.post("/confirm/{token}", response_class=HTMLResponse)
async def confirm_consume(token: str, request: Request):
    from routes.travel_desk import apply_selection
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        return _closed_page("gone", {}, None)
    doc = await db[REQ].find_one({"trip_id": rec["trip_id"]}, {"_id": 0})
    state = _state(rec, doc)
    if state != "ok":
        return _closed_page(state, rec, doc)
    now = datetime.now(timezone.utc)
    got = await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": now, "used_ip": _ip(request)}})
    if not got:
        return _closed_page("used", {**rec, "used_at": now}, doc)
    s = await get_settings()
    actor = await db.users.find_one({"employee_id": rec["employee_id"]}, {"_id": 0, "employee_id": 1, "name": 1}) or {"employee_id": rec["employee_id"], "name": rec["employee_id"]}
    opts = doc.get("options") or {}
    fo, ho = (opts.get("flight") or [None])[0], (opts.get("hotel") or [None])[0]
    doc["quick_confirm"] = {**(doc.get("quick_confirm") or {}), "confirmed_at": _now()}
    try:
        await apply_selection(doc, fo, ho, actor, s, on_behalf=False, comment="Confirmed from the WhatsApp / e-mail link", via="quick_confirm")
    except HTTPException as e:
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None, "last_error": str(e.detail)[:200]}})   # give the link back — nothing changed
        return _page("Could not confirm", f"<h1 class='bad'>Could not confirm</h1><p data-testid='confirm-link-error'>{html.escape(str(e.detail))}</p><a class='alt' href='{html.escape(_app(doc))}' data-testid='confirm-link-app'>Open the trip in the app</a>", 400)
    sel = doc.get("selection") or {}
    cur = doc.get("currency") or "AED"
    if sel.get("reapproval_reasons"):
        body = (f"<h1 class='ok'>✓ Confirmed — awaiting re-approval</h1><p data-testid='confirm-link-done'>You confirmed <b>{_money(sel.get('total'), cur)}</b> for <b>{html.escape(doc.get('number') or '')}</b>. "
                f"Because {html.escape('; '.join(sel['reapproval_reasons']))}, the Operations Head must re-approve it; the desk books right after.</p>")
    else:
        body = f"<h1 class='ok'>✓ Confirmed</h1><p data-testid='confirm-link-done'>You confirmed <b>{_money(sel.get('total'), cur)}</b> for <b>{html.escape(doc.get('number') or '')}</b>. The travel desk is booking it now — tickets and vouchers appear under My Trips.</p>"
    return _page("Confirmed", body + f"<a class='alt' href='{html.escape(_app(doc))}' data-testid='confirm-link-app'>Open the trip in the app</a><p class='muted' style='margin-top:12px'>Confirmed at {_hhmm(now)} GST · recorded under your name.</p>")
