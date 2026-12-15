"""pt.425 — Approve from the alert: a per-approver, single-use, 48-hour "decide" link in the WhatsApp / e-mail approval alert.
GET renders a small page (request summary + Approve / Return / Reject with a note); POST performs the same action the app would,
recorded under the approver's name. The hashed token is bound to (request, stage, approver) and dies with the stage."""
import hashlib
import hmac
import html
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from database import db
from helpers.session_auth import get_user_cached

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["Procurement quick decide"])
TOKENS = "proc_decide_tokens"
HOURS = 48
WA_HOURS = 24  # pt.508
UAE = timedelta(hours=4)


def _hash(raw: str) -> str:
    return hmac.new((os.environ.get("JWT_SECRET") or "nishka-one").encode(), ("decide:" + raw).encode(), hashlib.sha256).hexdigest()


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


async def make_decide_link(pr: dict, stage: str, employee_id: str, channel: str = "email") -> Optional[str]:
    """pt.508 — WhatsApp links live 24 h, e-mail links 48 h; a new link retires only the older one on the same channel."""
    if not employee_id or not _base():
        return None
    now = datetime.now(timezone.utc)
    raw = secrets.token_urlsafe(24)
    hours = WA_HOURS if channel == "whatsapp" else HOURS
    await db[TOKENS].update_many({"pr_id": pr["pr_id"], "employee_id": employee_id, "used_at": None, "channel": {"$in": [channel, None]}}, {"$set": {"used_at": now, "superseded": True}})
    await db[TOKENS].insert_one({"token_hash": _hash(raw), "pr_id": pr["pr_id"], "number": pr.get("number"), "stage": stage, "employee_id": employee_id, "channel": channel,
                                 "hours": hours, "created_at": now, "expires_at": now + timedelta(hours=hours), "used_at": None})
    try:
        await db[TOKENS].create_index("expires_at", expireAfterSeconds=0)
    except Exception:  # noqa: BLE001
        pass
    return f"{_base()}/api/procurement/decide/{raw}"


def _page(title: str, body: str, status: int = 200, head: str = "Nishka One · Procurement") -> HTMLResponse:
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>{html.escape(title)} · Nishka One</title>
<style>body{{margin:0;background:#FBF4F6;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1F2937}}.box{{max-width:460px;margin:28px auto;background:#fff;border-radius:16px;box-shadow:0 10px 30px rgba(192,67,101,.12);overflow:hidden}}
.hd{{background:#C04365;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700}}.bd{{padding:22px 20px}}h1{{font-size:20px;margin:0 0 10px}}p{{margin:0 0 10px;font-size:14px;line-height:1.5}}
dl{{margin:12px 0;font-size:13px;display:grid;grid-template-columns:auto 1fr;gap:4px 12px}}dt{{color:#6B7280}}dd{{margin:0;font-weight:600}}
.note{{border-left:3px solid #C04365;background:#FDF2F5;padding:8px 12px;font-size:13px;margin:10px 0;border-radius:0 8px 8px 0}}.amber{{border-left-color:#B45309;background:#FFFBEB}}
textarea{{width:100%;box-sizing:border-box;border:1px solid #E5E7EB;border-radius:10px;padding:10px;font:inherit;font-size:14px;min-height:72px;margin:6px 0 10px}}
button{{width:100%;border:0;border-radius:999px;color:#fff;font-weight:800;font-size:15px;padding:13px;cursor:pointer;margin-top:8px}}.ok{{background:#0F766E}}.ok:hover{{background:#0B5E58}}.ret{{background:#B45309}}.rej{{background:#B91C1C}}
.row{{display:flex;gap:8px}}.row button{{flex:1;font-size:14px;padding:11px}}
a.alt{{display:block;text-align:center;margin-top:14px;font-size:13.5px;color:#C04365;font-weight:700;text-decoration:none}}.good{{color:#0F766E}}.bad{{color:#B91C1C}}.muted{{color:#6B7280;font-size:12px}}.lbl{{font-size:12px;color:#6B7280;font-weight:700;margin-top:8px}}</style></head>
<body><div class="box"><div class="hd">{html.escape(head)}</div><div class="bd">{body}</div></div></body></html>"""
    return HTMLResponse(doc, status_code=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"})


def _app(pr_id: str) -> str:
    from routes.procurement_alerts import pr_link
    return pr_link(pr_id)


def _state(rec: dict, pr: Optional[dict]) -> str:
    if not pr:
        return "gone"
    if rec.get("used_at"):
        return "superseded" if rec.get("superseded") else "used"
    if datetime.now(timezone.utc) > _utc(rec["expires_at"]):
        return "expired"
    if pr.get("status") != rec.get("stage"):
        return "moved"
    return "ok"


def _closed(state: str, rec: dict, pr: Optional[dict]) -> HTMLResponse:
    from routes.procurement import _stage_label, PR_STAGES
    num = html.escape(rec.get("number") or "")
    app = f"<a class='alt' href='{html.escape(_app(pr['pr_id']))}' data-testid='decide-link-app'>Open the request in the app</a>" if pr else ""
    if state == "used":
        return _page("Already decided", f"<h1 class='good'>✓ Already recorded</h1><p>You already decided on <b>{num}</b> from this link{' at ' + _hhmm(rec['used_at']) + ' GST' if rec.get('used_at') else ''}.</p>{app}", 410)
    if state == "superseded":
        return _page("Newer link sent", f"<h1 class='bad'>This link was replaced</h1><p>A newer alert for <b>{num}</b> carries a fresh link — please use the latest message or open the app.</p>{app}", 410)
    if state == "expired":
        return _page("Link expired", f"<h1 class='bad'>This link has expired</h1><p>One-tap links last {rec.get('hours') or HOURS} hours. Open the request in the app to decide.</p>{app}", 410)
    if state == "moved":
        st = pr.get("status") or ""
        label = _stage_label(st) if st in PR_STAGES else {"approved": "fully approved", "rejected": "rejected", "draft": "back with the requester", "cancelled": "cancelled"}.get(st, st.replace("_", " "))
        return _page("Nothing to decide", f"<h1>Nothing to decide</h1><p><b>{num}</b> has moved on — it is now <b>{html.escape(str(label))}</b>.</p>{app}", 410)
    return _page("Link not valid", "<h1 class='bad'>This link is not valid</h1><p>It may have expired. Open <b>Procurement → Approvals</b> in the Nishka One app.</p>", 404)


def _summary(pr: dict, rec: dict, stage_label: str) -> str:
    from routes.procurement_alerts import _pr_rows
    rows = "".join(f"<dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd>" for k, v in _pr_rows(pr))
    just = f"<div class='note'>“{html.escape(pr['justification'])}”</div>" if pr.get("justification") else ""
    over = f"<div class='note amber'>⚠ Over budget — {html.escape(pr['budget']['headline'])}. A note is required to approve.</div>" if (pr.get("budget") or {}).get("over") else ""
    tech = "<div class='note amber'>Technical validation — record your recommendation (specs / stock check) in the note before approving.</div>" if pr.get("status") == "pending_tech_validation" else ""
    return f"<h1>{html.escape(pr.get('number') or '')} · your {html.escape(stage_label)}</h1><dl>{rows}</dl>{just}{over}{tech}"


_NEED_NOTE_JS = ("<script>document.querySelectorAll('button[data-need-note]').forEach(function(b){b.addEventListener('click',function(e){"
                 "var t=document.querySelector('textarea[name=note]');if(t&&!t.value.trim()){e.preventDefault();t.focus();t.style.borderColor='#B91C1C';"
                 "var m=document.getElementById('decide-need-note');if(m)m.style.display='block';}});});</script>")


async def _form(token: str, rec: dict, pr: dict, mode: str = "", error: str = "", note: str = "") -> HTMLResponse:
    """pt.502 — the decide page. mode 'reject' (the e-mail / WhatsApp Reject link) opens straight on the short-reason box."""
    from routes.procurement import _pr_stage_label
    user = await get_user_cached(rec["employee_id"]) or {}
    who = html.escape(user.get("name") or user.get("display_name") or rec["employee_id"])
    err = f"<div class='note' style='border-left-color:#B91C1C;background:#FEF2F2' data-testid='decide-error'>{html.escape(error)}</div>" if error else ""
    need = "<p id='decide-need-note' class='bad' style='display:none;font-size:13px;font-weight:700' data-testid='decide-need-note'>Please type a short reason first.</p>"
    head = _summary(pr, rec, _pr_stage_label(pr, rec["stage"])) + f"<p class='muted'>Deciding as <b>{who}</b> · this link works once and expires {_hhmm(rec['expires_at'])} GST.</p>" + err
    app = f"<a class='alt' href='{html.escape(_app(pr['pr_id']))}' data-testid='decide-link-app'>Open the full request in the app</a>"
    if mode == "reject":
        other = html.escape(f"{_base()}/api/procurement/decide/{token}?a=approve")
        form = (f"<form method='post' action='{html.escape(f'{_base()}/api/procurement/decide/{token}')}' data-testid='decide-form'><div class='lbl'>Reason for rejecting (required — the requester sees it)</div>"
                f"<textarea name='note' autofocus placeholder='e.g. Already ordered on PR-2026-0101 / over budget / not needed this month' data-testid='decide-note'>{html.escape(note)}</textarea>{need}"
                f"<button class='rej' name='action' value='reject' data-need-note='1' data-testid='decide-reject'>✕ Reject with this reason</button>"
                f"<button class='ret' name='action' value='return' data-need-note='1' data-testid='decide-return'>↩ Return for changes instead</button></form>"
                f"<a class='alt' href='{other}' data-testid='decide-switch-approve'>Approve instead</a>")
        return _page(f"Reject · {pr.get('number')}", head + form + app + _NEED_NOTE_JS, 400 if error else 200)
    form = (f"<form method='post' action='{html.escape(f'{_base()}/api/procurement/decide/{token}')}' data-testid='decide-form'>"
            f"<div class='lbl'>Note (optional to approve · required to return or reject)</div><textarea name='note' placeholder='Your note or reason…' data-testid='decide-note'>{html.escape(note)}</textarea>{need}"
            f"<button class='ok' name='action' value='approve' data-testid='decide-approve'>✓ Approve</button>"
            f"<div class='row'><button class='ret' name='action' value='return' data-need-note='1' data-testid='decide-return'>↩ Return for changes</button><button class='rej' name='action' value='reject' data-need-note='1' data-testid='decide-reject'>✕ Reject</button></div></form>")
    return _page(f"Decide · {pr.get('number')}", head + form + app + _NEED_NOTE_JS, 400 if error else 200)


def _fail(token: str, rec: Optional[dict], pr: Optional[dict], state: str, detail: str = "") -> None:
    """pt.560 — failed link → Javeed + admins (helpers/link_alerts). Re-opening a link already decided from is not a failure."""
    if state == "used" and (rec or {}).get("action"):
        return
    from helpers import link_alerts
    link_alerts.report(token_hash=_hash(token), area="Procurement approval", title=(rec or {}).get("number") or "", state=state, detail=detail,
                       employee_id=(rec or {}).get("employee_id") or "", channel=(rec or {}).get("channel") or "", link=_app(pr["pr_id"]) if pr else "")


@router.get("/decide/{token}", response_class=HTMLResponse)
async def decide_page(token: str, a: str = ""):
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        _fail(token, None, None, "gone")
        return _closed("gone", {}, None)
    pr = await db.proc_requisitions.find_one({"pr_id": rec["pr_id"]}, {"_id": 0, "history": 0})
    state = _state(rec, pr)
    if state != "ok":
        _fail(token, rec, pr, state)
        return _closed(state, rec, pr)
    return await _form(token, rec, pr, "reject" if a == "reject" else "")


@router.post("/decide/{token}", response_class=HTMLResponse)
async def decide_consume(token: str, request: Request, action: str = Form(...), note: str = Form("")):
    from fastapi import HTTPException
    from routes.procurement import approve_requisition, reject_requisition, return_requisition, ActionIn, _stage_label
    rec = await db[TOKENS].find_one({"token_hash": _hash(token)})
    if not rec:
        _fail(token, None, None, "gone")
        return _closed("gone", {}, None)
    pr = await db.proc_requisitions.find_one({"pr_id": rec["pr_id"]}, {"_id": 0, "history": 0})
    state = _state(rec, pr)
    if state != "ok":
        _fail(token, rec, pr, state)
        return _closed(state, rec, pr)
    if action not in ("approve", "return", "reject"):
        return _page("Not allowed", "<h1 class='bad'>Unknown action</h1>", 400)
    if action in ("return", "reject") and not (note or "").strip():  # pt.502 — ask for the short reason; the link stays usable
        return await _form(token, rec, pr, "reject" if action == "reject" else "", f"A reason is required to {action} {pr.get('number') or 'this request'} — please add a short one.")
    now = datetime.now(timezone.utc)
    got = await db[TOKENS].find_one_and_update({"_id": rec["_id"], "used_at": None}, {"$set": {"used_at": now, "used_ip": _ip(request), "action": action}})
    if not got:
        return _closed("used", {**rec, "used_at": now}, pr)
    user = await get_user_cached(rec["employee_id"])
    if not user or user.get("is_active") is False:
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None}})
        _fail(token, rec, pr, "inactive")
        return _page("Not allowed", "<h1 class='bad'>This account is not active</h1><p>Please contact your administrator.</p>", 403)
    request.state.auth_user = dict(user)
    request.state.auth_claims = {"sub": rec["employee_id"], "via": "quick_decide"}
    fn = {"approve": approve_requisition, "return": return_requisition, "reject": reject_requisition}[action]
    try:
        res = await fn(rec["pr_id"], ActionIn(note=(note or "").strip()[:1000]), request)
    except HTTPException as e:
        await db[TOKENS].update_one({"_id": rec["_id"]}, {"$set": {"used_at": None, "last_error": str(e.detail)[:200]}})   # give the link back — nothing changed
        _fail(token, rec, pr, "error", str(e.detail)[:200])
        back = f"<a class='alt' href='{html.escape(f'{_base()}/api/procurement/decide/{token}')}' data-testid='decide-link-retry'>← Back and try again</a>"
        return _page("Could not record", f"<h1 class='bad'>Could not record your decision</h1><p data-testid='decide-error'>{html.escape(str(e.detail))}</p>{back}<a class='alt' href='{html.escape(_app(pr['pr_id']))}' data-testid='decide-link-app'>Open the request in the app</a>", 400)
    num = html.escape(pr.get("number") or "")
    st = (res or {}).get("status") if isinstance(res, dict) else None
    if action == "approve":
        nxt = "fully approved — Procurement will raise the purchase order" if st == "approved" else f"now waiting for {_stage_label(st)}" if str(st or "").startswith("pending_") else "recorded"
        head, lead = "✓ Approved", f"You approved <b>{num}</b> — {html.escape(nxt)}."
    elif action == "return":
        head, lead = "↩ Returned for changes", f"<b>{num}</b> went back to the requester with your note."
    else:
        head, lead = "✕ Rejected", f"<b>{num}</b> was rejected with your reason."
    return _page(head, f"<h1 class='good'>{head}</h1><p data-testid='decide-done'>{lead}</p><a class='alt' href='{html.escape(_app(pr['pr_id']))}' data-testid='decide-link-app'>Open the request in the app</a><p class='muted' style='margin-top:12px'>Recorded at {_hhmm(now)} GST under {html.escape(user.get('name') or rec['employee_id'])}.</p>")
