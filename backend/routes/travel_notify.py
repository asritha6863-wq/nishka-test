"""pt.353 — Travel notifications (WhatsApp + e-mail + in-app) and the hourly reminder pass
(approver SLA, travel-desk SLA, quote expiry, passport expiry for upcoming trips, trip close-out)."""
import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone, timedelta, date
from typing import Optional

from database import db
from helpers.notifications import create_bulk_notifications
from routes.procurement_alerts import _contacts, _base_url, app_url, kick  # noqa: F401 — shared contact lookup / fire-and-forget
from routes.travel import (REQ, SETTINGS_COLL, STATUSES, LIVE, APPROVAL_STAGES, CURRENCY_LABEL, CABINS, _active_lines, _now as _iso_now, _sla, ddmmyyyy, _d,
                           _r2, _hist, audit, get_settings, _dec_profile, _passport_warning, _current_step, _hours_since, NEVER)

logger = logging.getLogger(__name__)
NOTIFY_LOG = "travel_notify_log"
UAE = timedelta(hours=4)
SYSTEM = {"employee_id": "system", "name": "Nishka One"}


def app_link(trip_id: str) -> str:
    return f"{app_url()}/travel/{trip_id}"


def portal_link(trip_id: str) -> str:
    """pt.427 — alerts open the trip inside the app (Travel is a full in-app module since pt.425)."""
    return f"{app_url()}/travel/{trip_id}"


def _money(v, cur: str) -> str:
    return f"{cur} {float(v or 0):,.2f}"


def _route(doc: dict) -> str:
    r = doc.get("route") or f"{doc.get('from_city')} → {doc.get('to_city')}"
    if doc.get("travel_mode") == "ground":
        from routes.travel import GROUND_MODES
        r = f"{GROUND_MODES.get(doc.get('ground_mode'), 'Local travel')} · {r}"
    d = ddmmyyyy(doc.get("depart_date"))
    if doc.get("return_date") and doc.get("return_date") != doc.get("depart_date"):
        d += f" – {ddmmyyyy(doc.get('return_date'))}"
    return f"{r} · {d}"


def _rows(doc: dict) -> list:
    rows = [("Trip", doc.get("number", "")), ("Route", _route(doc)), ("Travelers", ", ".join(t["name"] for t in _active_lines(doc)) or "—"),
            ("Reason", f"{doc.get('reason_label') or ''} — {doc.get('reason') or ''}"[:160]), ("Requested by", (doc.get("requested_by") or {}).get("name", ""))]
    if doc.get("cost_center"):
        rows.append(("Cost center", doc["cost_center"]))
    if doc.get("purchase"):
        pu = doc["purchase"]
        rows.append(("Purchase", f"{pu.get('supplier') or ''}" + (f" · expected {_money(pu['value'], pu.get('currency') or doc.get('currency'))}" if pu.get("value") else "")))
    if (doc.get("selection") or {}).get("total"):
        rows.append(("Selected total", _money(doc["selection"]["total"], doc.get("currency"))))
    if (doc.get("bill") or {}).get("total"):
        rows.append(("Bill", f"{doc['bill'].get('bill_no')} · {_money(doc['bill']['total'], doc['bill'].get('currency'))}"))
    rows.append(("Status", STATUSES.get(doc.get("status"), doc.get("status"))))
    return rows


def _html(title: str, lead: str, rows: list, cta_label: str, cta_url: str, tone: str = "#1D4ED8") -> str:
    trs = "".join(f"<tr><td style='padding:6px 10px;color:#6B7280;font-size:13px;white-space:nowrap'>{k}</td><td style='padding:6px 10px;font-size:13px;font-weight:600;color:#111827'>{v}</td></tr>" for k, v in rows)
    return f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:560px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:{tone};color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka One · Travel</div>
    <div style="padding:20px">
      <h2 style="margin:0 0 6px;font-size:18px">{title}</h2>
      <p style="margin:0 0 14px;font-size:14px;color:#374151">{lead}</p>
      <table style="border-collapse:collapse;width:100%;background:#F9FAFB;border-radius:10px">{trs}</table>
      <p style="margin:18px 0 0"><a href="{cta_url}" style="display:inline-block;background:{tone};color:#fff;text-decoration:none;font-weight:700;padding:11px 18px;border-radius:999px;font-size:14px">{cta_label}</a></p>
      <p style="margin:14px 0 0;font-size:11px;color:#9CA3AF">Automated notification from Nishka One — please do not reply.</p>
    </div></div></body></html>"""


async def people(ids: list) -> list:
    ids = [str(x) for x in ids or [] if str(x)]
    return await _contacts({"employee_id": {"$in": ids}}) if ids else []


async def dispatch(*, kind: str, doc: dict, people_rows: list, head: str, lead: str, link: str, s: dict, notif_type: str,
                   exclude_id: Optional[str] = None, inapp_only: bool = False, cta: str = "Open request", tone: str = "#1D4ED8") -> list:
    wa_text = f"{head} · {_route(doc)} | {lead} | Open: {link}"
    return await send_plain(kind=kind, people_rows=people_rows, head=head, lead=lead, wa_text=wa_text, html=_html(head, lead, _rows(doc), cta, link, tone), s=s,
                            notif_type=notif_type, ref_type="travel_request", ref_id=doc.get("trip_id"), exclude_id=exclude_id, inapp_only=inapp_only,
                            log={"trip_id": doc.get("trip_id"), "number": doc.get("number")})


async def send_plain(*, kind: str, people_rows: list, head: str, lead: str, wa_text: str, html: str, s: dict, notif_type: str, ref_type: str, ref_id: Optional[str],
                     exclude_id: Optional[str] = None, inapp_only: bool = False, log: Optional[dict] = None) -> list:
    """WhatsApp + e-mail + in-app to each person (deduped), then one travel_notify_log row. `log` adds trip_id / number / trip_ids / employee_id."""
    from routes.whatsapp_service import send_whatsapp_text
    from routes.email_service import send_email
    use_wa = s.get("notify_whatsapp", True) and not inapp_only
    use_em = s.get("notify_email", True) and not inapp_only
    subject = f"[Nishka One] {head}"
    log = log or {}
    rows, seen = [], set()
    for p in people_rows:
        eid = p.get("employee_id")
        if not eid or eid in seen or eid == exclude_id:
            continue
        seen.add(eid)
        row = {"employee_id": eid, "name": p.get("name"), "whatsapp": None, "email": None}
        if use_wa:
            if p.get("mobile"):
                try:
                    r = await send_whatsapp_text(p["mobile"], wa_text, context={"module": "routes.travel_notify", "kind": kind, "employee_id": eid, "trip_id": log.get("trip_id")})
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["whatsapp"] = "no mobile"
        if use_em:
            if p.get("email"):
                try:
                    r = await send_email([p["email"]], subject, html)
                except Exception as e:  # noqa: BLE001
                    r = {"success": False, "error": str(e)}
                row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
            else:
                row["email"] = "no email"
        rows.append(row)
    if rows:
        try:
            await create_bulk_notifications([r["employee_id"] for r in rows], head[:80], lead[:240], notif_type, reference_type=ref_type, reference_id=ref_id)
        except Exception as e:  # noqa: BLE001
            logger.warning("[travel-notify] in-app notification failed: %s", e)
    await db[NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "trip_id": None, "number": None, **log, "kind": kind, "at": _iso_now(), "recipients": rows, "message": wa_text, "subject": subject})
    return rows


def _req_id(doc: dict) -> str:
    return str((doc.get("requested_by") or {}).get("employee_id") or "")


async def _requester(doc: dict) -> list:
    return await people([_req_id(doc)])


async def _travelers(doc: dict, only_unconfirmed: bool = False) -> list:
    return await people([t["employee_id"] for t in _active_lines(doc) if not only_unconfirmed or not t.get("confirmed")])


# ─────────────────────────────── events ───────────────────────────────
async def on_submitted(doc: dict, actor: dict, s: dict):
    num, aid = doc.get("number"), str(actor.get("employee_id") or "")
    n = len(_active_lines(doc))
    who = (actor.get("name") or "").split(" ")[0]
    if doc["status"] == "pending_line_manager":
        for lm in sorted({a for t in _active_lines(doc) if t["status"] == "pending" for a in (t.get("approver_ids") or [])}):
            names = ", ".join(t["name"] for t in _active_lines(doc) if t["status"] == "pending" and lm in (t.get("approver_ids") or []))
            await dispatch(kind="approval_needed", doc=doc, people_rows=await people([lm]), head=f"✈️ Travel approval needed · {num}",
                           lead=f"{who} raised a travel request for {names}. Please approve, send back or reject your team member's line.", link=app_link(doc["trip_id"]), s=s,
                           notif_type="travel_approval_needed", exclude_id=aid, cta="Decide now")
    elif doc["status"] == "pending_operations_head":
        await dispatch(kind="ops_needed", doc=doc, people_rows=await people(s["operations_head_ids"]), head=f"✈️ Travel approval needed · {num}",
                       lead=f"{n} traveler(s) · line managers approved. Operations Head approval is the last step before the travel desk.", link=app_link(doc["trip_id"]), s=s,
                       notif_type="travel_approval_needed", exclude_id=aid, cta="Decide now")
    elif doc["status"] == "with_travel_desk":
        await _to_desk(doc, actor, s, "")
    # every traveler other than the requester hears about the trip and is asked to confirm the passport block
    others = [t for t in _active_lines(doc) if t["employee_id"] != aid]
    if others:
        await dispatch(kind="added_to_trip", doc=doc, people_rows=await people([t["employee_id"] for t in others]), head=f"🧳 You are on trip {num}",
                       lead=f"{who} added you to {doc.get('from_city')} → {doc.get('to_city')} ({ddmmyyyy(doc.get('depart_date'))}). Please confirm your passport details in the app so the desk can book exactly as per passport.",
                       link=app_link(doc["trip_id"]), s=s, notif_type="travel_added", exclude_id=aid, cta="Confirm my details")


async def on_line_step(doc: dict, line: dict, nxt: dict, actor: dict, s: dict):
    """pt.362 — a line manager approved; the next approver in the chain (store director / HOD) is asked to decide."""
    num, aid = doc.get("number"), str(actor.get("employee_id") or "")
    who = (actor.get("name") or "").split(" ")[0]
    await dispatch(kind="approval_needed", doc=doc, people_rows=await people([nxt["employee_id"]]), head=f"✈️ Travel approval needed · {num}",
                   lead=f"{who} (line manager) approved {line['name']}'s travel. As {nxt['label'].lower()} you are the next step before the Operations Head — please approve, send back or reject.",
                   link=app_link(doc["trip_id"]), s=s, notif_type="travel_approval_needed", exclude_id=aid, cta="Decide now")


async def _to_desk(doc: dict, actor: Optional[dict], s: dict, note: str):
    num = doc.get("number")
    n = len(_active_lines(doc))
    await dispatch(kind="to_desk", doc=doc, people_rows=await people(s["travel_desk_ids"]), head=f"🛫 Approved · {num} is with the travel desk",
                   lead=f"{n} traveler(s) · {'flight' if (doc.get('flight') or {}).get('required') else ''}{' + hotel' if (doc.get('hotel') or {}).get('required') else ''} needed. Source options and send them to the requester." + (f" Note: {note}" if note else ""),
                   link=portal_link(doc["trip_id"]), s=s, notif_type="travel_to_desk", cta="Open travel desk", tone="#0F766E")
    await dispatch(kind="approved_requester", doc=doc, people_rows=await _requester(doc) + await _travelers(doc), head=f"✅ Travel approved · {num}",
                   lead="Fully approved — the travel desk is now sourcing flight and hotel options." + (f" Note: {note}" if note else ""), link=app_link(doc["trip_id"]), s=s,
                   notif_type="travel_approved", exclude_id=str((actor or {}).get("employee_id") or "") or None, tone="#0F766E")


async def on_status(doc: dict, actor: Optional[dict], s: dict, event: str, note: str = "", extra: Optional[dict] = None):
    num = doc.get("number")
    aid = str((actor or {}).get("employee_id") or "") or None
    who = ((actor or {}).get("name") or "").split(" ")[0]
    q = f" — {note.strip()}" if (note or "").strip() else ""
    if event == "sent_back":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc), head=f"↩️ Travel request sent back · {num}", lead=f"{who} sent it back{q}. Edit and resubmit.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_sent_back", exclude_id=aid, tone="#B45309")
    elif event == "rejected":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc) + await _travelers(doc), head=f"❌ Travel request rejected · {num}", lead=f"{who} rejected it{q}.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_rejected", exclude_id=aid, tone="#B91C1C")
    elif event == "withdrawn":
        ids = sorted({a for t in _active_lines(doc) for a in (t.get("approver_ids") or [])} | set(s["operations_head_ids"]))
        await dispatch(kind=event, doc=doc, people_rows=await people(ids), head=f"🚫 Travel request withdrawn · {num}", lead=f"The requester withdrew it{q}. No action needed.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_withdrawn", exclude_id=aid, inapp_only=True)
    elif event == "ops_needed":
        await dispatch(kind=event, doc=doc, people_rows=await people(s["operations_head_ids"]), head=f"✈️ Travel approval needed · {num}", lead=f"{len(_active_lines(doc))} traveler(s) · line managers approved. Your approval sends it to the travel desk.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_approval_needed", exclude_id=aid, cta="Decide now")
    elif event == "to_desk":
        await _to_desk(doc, actor, s, note)
    elif event == "options_sent":
        sel = doc.get("options") or {}
        if (extra or {}).get("confirm_link"):
            await _options_quick_confirm(doc, aid, s, extra["confirm_link"], q)
        else:
            await dispatch(kind=event, doc=doc, people_rows=await _requester(doc), head=f"🧾 Travel options ready · {num}",
                           lead=f"The travel desk sent {len(sel.get('flight') or [])} flight and {len(sel.get('hotel') or [])} hotel option(s). Compare and select{q}. Quotes expire — please choose soon.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_options", exclude_id=aid, cta="Choose an option")
    elif event == "selected":
        await dispatch(kind=event, doc=doc, people_rows=await people(s["travel_desk_ids"]), head=f"👍 Option selected · {num}", lead=f"{who} selected {_money((doc.get('selection') or {}).get('total'), doc.get('currency'))}{q}. Please book and upload the documents.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_selected", exclude_id=aid, cta="Book now", tone="#0F766E")
    elif event == "selected_on_behalf":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc), head=f"ℹ️ Option chosen for you · {num}", lead=f"The travel desk picked the lowest-cost option ({_money((doc.get('selection') or {}).get('total'), doc.get('currency'))}){q}. Reply in the app if you want alternatives before the quote expires.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_selected", exclude_id=aid)
    elif event == "reapproval_needed":
        await dispatch(kind=event, doc=doc, people_rows=await people(s["operations_head_ids"]), head=f"⚠️ Travel re-approval needed · {num}", lead=f"The selected option totals {_money((doc.get('selection') or {}).get('total'), doc.get('currency'))}{q}. Approve or decline the selection.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_approval_needed", exclude_id=aid, cta="Decide now", tone="#B45309")
    elif event == "selection_approved":
        await dispatch(kind=event, doc=doc, people_rows=await people(s["travel_desk_ids"]) + await _requester(doc), head=f"✅ Selection approved · {num}", lead=f"The Operations Head approved the selected option{q}. Travel desk: please book.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_selected", exclude_id=aid, tone="#0F766E")
    elif event == "selection_declined":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc) + await people(s["travel_desk_ids"]), head=f"↩️ Selection declined · {num}", lead=f"The Operations Head declined the selected option{q}. Please choose another option (or the desk sends new ones).", link=app_link(doc["trip_id"]), s=s, notif_type="travel_options", exclude_id=aid, tone="#B45309")
    elif event == "alternatives_requested":
        await dispatch(kind=event, doc=doc, people_rows=await people(s["travel_desk_ids"]), head=f"🔁 Alternatives requested · {num}", lead=f"{who} asked for other options{q}.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_to_desk", exclude_id=aid, tone="#B45309")
    elif event == "booked":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc) + await _travelers(doc), head=f"🎫 Booked · {num}", lead=f"Your trip is booked{q}. Tickets and vouchers appear under My Trips as the desk uploads them.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_booked", exclude_id=aid, tone="#0F766E")
    elif event == "cancelled":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc) + await _travelers(doc), head=f"🚫 Trip cancelled · {num}", lead=f"The travel desk cancelled this trip{q}.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_cancelled", exclude_id=aid, tone="#B91C1C")
    elif event == "bill_submitted":
        b = doc.get("bill") or {}
        await dispatch(kind=event, doc=doc, people_rows=await people(s["accounts_ids"] + s["finance_head_ids"]), head=f"🧾 Travel bill submitted · {b.get('bill_no')}", lead=f"{num} · {_money(b.get('total'), b.get('currency'))} from {b.get('vendor_name') or 'vendor'}. Verify against the booking and approvals, then clear or return it.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_bill", exclude_id=aid, cta="Open bill", tone="#7C3AED")
    elif event == "bill_paid":
        b = doc.get("bill") or {}
        await dispatch(kind=event, doc=doc, people_rows=await people(s["travel_desk_ids"]) + await _requester(doc), head=f"✅ Travel bill paid · {b.get('bill_no')}", lead=f"Accounts cleared {_money(b.get('total'), b.get('currency'))}{q}. The trip is closed.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_bill", exclude_id=aid, inapp_only=True, tone="#0F766E")
    elif event == "bill_returned":
        b = doc.get("bill") or {}
        await dispatch(kind=event, doc=doc, people_rows=await people(s["travel_desk_ids"]), head=f"↩️ Travel bill returned · {b.get('bill_no')}", lead=f"Accounts returned the bill{q}. Correct and resubmit.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_bill", exclude_id=aid, tone="#B45309")
    elif event == "change":
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc) + await _travelers(doc) + await people(s["travel_desk_ids"]), head=f"✏️ Trip change · {num}", lead=f"{who} recorded a change{q}.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_change", exclude_id=aid, inapp_only=True)
    elif event == "ground_approved":
        # pt.364 — local travel approved: the traveler pays, then claims the fares with receipts; Accounts is told to expect the claim
        await dispatch(kind=event, doc=doc, people_rows=await _requester(doc) + await _travelers(doc), head=f"✅ Local travel approved · {num}",
                       lead=f"Approved{q}. Arrange the {_ground_label(doc).lower()} yourself and claim the fare in the app with the receipts after the trip — Accounts settles the claim.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_booked", exclude_id=aid, cta="Open request", tone="#0F766E")
        await dispatch(kind="ground_approved_accounts", doc=doc, people_rows=await people(s["accounts_ids"]), head=f"🚕 Local travel approved · {num}",
                       lead=f"{', '.join(t['name'] for t in _active_lines(doc))} · estimated {_money(doc.get('budget_estimate'), doc.get('currency'))}. A fare claim with receipts will follow.", link=portal_link(doc["trip_id"]), s=s, notif_type="travel_claim", exclude_id=aid, inapp_only=True)


async def _options_quick_confirm(doc: dict, aid: Optional[str], s: dict, confirm: str, q: str):
    """pt.376 — single-quote recommendation: WhatsApp / e-mail carry a one-tap confirm link (public, single-use) next to the app link."""
    num = doc.get("number")
    cur = doc.get("currency") or "AED"
    opts = doc.get("options") or {}
    fo = (opts.get("flight") or [None])[0]
    ho = (opts.get("hotel") or [None])[0]
    parts, rows = [], []
    if fo:
        parts.append(f"{fo.get('airline')} {fo.get('flight_numbers') or ''}".strip() + f" ({_money(fo.get('fare_per_person'), cur)}/person)")
        rows.append(("Flight", f"{fo.get('airline')} {fo.get('flight_numbers') or ''} · {CABINS.get(fo.get('cabin_class'), '')} · {_money(fo.get('total'), cur)} total"))
    if ho:
        parts.append(f"{ho.get('name')} ({_money(ho.get('rate_per_night'), cur)}/night)")
        rows.append(("Hotel", f"{ho.get('name')} · {ho.get('nights') or 1} night(s) · {_money(ho.get('total'), cur)} total"))
    total = _r2((fo or {}).get("total")) + _r2((ho or {}).get("total"))
    head = f"✅ Recommended travel option · {num}"
    lead = f"The travel desk recommends {' + '.join(parts)} — total {_money(total, cur)}{q}. Confirm in one tap, or open the app if you want alternatives. Quotes expire — please decide soon."
    wa = f"{head} · {_route(doc)} | {lead} | Confirm (one tap): {confirm} | App: {app_link(doc['trip_id'])}"
    await send_plain(kind="options_sent", people_rows=await _requester(doc), head=head, lead=lead, wa_text=wa, html=_html(head, lead, _rows(doc) + rows, "Confirm this option", confirm, "#0F766E"),
                     s=s, notif_type="travel_options", ref_type="travel_request", ref_id=doc.get("trip_id"), exclude_id=aid, log={"trip_id": doc.get("trip_id"), "number": num})


def _ground_label(doc: dict) -> str:
    from routes.travel import GROUND_MODES
    return GROUND_MODES.get(doc.get("ground_mode"), "Taxi")


async def on_escalation(doc: dict, line: dict, step: dict, actor: dict, s: dict):
    """pt.364 — requester / traveler asked the Operations Head to step in on a stuck line step (after two unanswered digests)."""
    who = (actor.get("name") or "").split(" ")[0]
    stuck = await people([step["employee_id"]])
    stuck_name = (stuck[0].get("name") if stuck else step["employee_id"]) or step["employee_id"]
    waited = _hours_since(step.get("since"))
    await dispatch(kind="escalation", doc=doc, people_rows=await people(s["operations_head_ids"]), head=f"🚨 Escalation · {doc.get('number')}",
                   lead=f"{who} asked you to step in: {line['name']}'s travel has waited {waited:.0f} h with {stuck_name} ({step['label'].lower()}) despite {step.get('reminder_count')} reminders. You can approve, send back or reject this line yourself.",
                   link=app_link(doc["trip_id"]), s=s, notif_type="travel_approval_needed", cta="Decide now", tone="#B91C1C")
    await dispatch(kind="escalation_fyi", doc=doc, people_rows=stuck, head=f"🚨 Escalated to the Operations Head · {doc.get('number')}",
                   lead=f"{line['name']}'s travel waited {waited:.0f} h at your step; {who} escalated it. The Operations Head can now decide it directly.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_reminder", inapp_only=True, tone="#B45309")


async def chain_fix_request(actor: dict, u: dict, gaps: list, s: dict, trip_id: Optional[str] = None) -> list:
    """pt.364 — "Ask HR to fix": WhatsApp + e-mail + in-app to HR with a one-tap link to the employee's record in the portal."""
    from routes.travel import _hr_people
    who = (actor.get("name") or "").split(" ")[0]
    link = f"{_base_url()}/api/portal?page=users&edit={u['employee_id']}"
    head = f"🧩 Travel approval chain incomplete · {u.get('name')} ({u['employee_id']})"
    lead = f"{who} is raising a travel request for {u.get('name')} but the approval chain is incomplete: {'; '.join(gaps)}. Please set the manager / store director / HOD on the employee record."
    rows = [("Employee", f"{u.get('name')} ({u['employee_id']})"), ("Branch · department", f"{u.get('branch_id') or '—'} · {u.get('department') or '—'}"), ("Missing", "; ".join(gaps)), ("Asked by", actor.get("name") or "")]
    return await send_plain(kind="chain_fix", people_rows=await people([p["employee_id"] for p in await _hr_people()]), head=head, lead=lead, wa_text=f"{head} | {lead} | Fix: {link}",
                            html=_html(head, lead, rows, "Open the employee record", link, "#7C3AED"), s=s, notif_type="travel_chain_fix", ref_type="employee", ref_id=u["employee_id"],
                            log={"trip_id": trip_id, "employee_id": u["employee_id"], "number": None})


async def on_traveler_removed(doc: dict, line: dict, actor: dict, s: dict, comment: str):
    aid = str(actor.get("employee_id") or "")
    await dispatch(kind="traveler_removed", doc=doc, people_rows=await people([line["employee_id"], _req_id(doc)]), head=f"➖ {line['name'].split(' ')[0]} removed from trip {doc.get('number')}",
                   lead=f"{(actor.get('name') or '').split(' ')[0]} removed this traveler — {comment}. The rest of the trip continues.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_removed", exclude_id=aid, tone="#B45309")


async def on_documents(doc: dict, kind: str, employee_ids: list, actor: dict, s: dict, name: str):
    label = {"eticket": "e-ticket", "voucher": "hotel voucher"}.get(kind, "document")
    await dispatch(kind=f"doc_{kind}", doc=doc, people_rows=await people(employee_ids), head=f"📎 Your {label} is ready · {doc.get('number')}",
                   lead=f"The travel desk uploaded {name}. Open My Trips to view or download it.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_document", exclude_id=str(actor.get("employee_id") or ""), cta="View documents", tone="#0F766E")


async def on_claim(c: dict, doc: dict, actor: dict, s: dict, event: str, note: str = ""):
    """pt.355 — expense claim events: submitted → line manager · approved → Accounts (+ traveler) · returned / rejected / settled → traveler."""
    aid = str(actor.get("employee_id") or "")
    who = (actor.get("name") or "").split(" ")[0]
    q = f" — {note.strip()}" if (note or "").strip() else ""
    amt = _money(c.get("total"), c.get("currency"))
    net = _money(c.get("net_payable"), c.get("currency"))
    if event == "submitted":
        await dispatch(kind="claim_submitted", doc=doc, people_rows=await people(c.get("approver_ids") or []), head=f"🧾 Expense claim · {c['number']}",
                       lead=f"{c['name']} claimed {amt} for trip {doc.get('number')} ({doc.get('to_city')}) · advance deducted → net {net}. Please approve, return or reject.", link=app_link(doc["trip_id"]), s=s,
                       notif_type="travel_claim", exclude_id=aid, cta="Review claim", tone="#7C3AED")
    elif event == "approved":
        await dispatch(kind="claim_approved", doc=doc, people_rows=await people(s["accounts_ids"] + s["finance_head_ids"]), head=f"✅ Expense claim approved · {c['number']}",
                       lead=f"{who} approved {c['name']}'s claim of {amt} (net payable {net}){q}. Please settle and record the payment reference.", link=portal_link(doc["trip_id"]), s=s,
                       notif_type="travel_claim", exclude_id=aid, cta="Settle claim", tone="#7C3AED")
        await dispatch(kind="claim_approved_traveler", doc=doc, people_rows=await people([c["employee_id"]]), head=f"✅ Your expense claim is approved · {c['number']}",
                       lead=f"Approved by {who}{q}. Accounts will pay {net}.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_claim", exclude_id=aid, inapp_only=True, tone="#0F766E")
    elif event in ("returned", "rejected"):
        await dispatch(kind=f"claim_{event}", doc=doc, people_rows=await people([c["employee_id"]]), head=f"{'↩️' if event == 'returned' else '❌'} Expense claim {event} · {c['number']}",
                       lead=f"{who} {event} your claim of {amt}{q}." + (" Edit and resubmit." if event == "returned" else ""), link=app_link(doc["trip_id"]), s=s, notif_type="travel_claim", exclude_id=aid, tone="#B45309" if event == "returned" else "#B91C1C")
    elif event == "settled":
        await dispatch(kind="claim_settled", doc=doc, people_rows=await people([c["employee_id"]] + (c.get("approver_ids") or [])), head=f"💸 Expense claim paid · {c['number']}",
                       lead=f"Accounts settled {net} (ref {note}). Thank you.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_claim", exclude_id=aid, tone="#0F766E")


# ─────────────────────────────── monthly Finance digest ───────────────────────────────
def _prev_month() -> str:
    d = (datetime.now(timezone.utc) + UAE).date().replace(day=1) - timedelta(days=1)
    return d.strftime("%Y-%m")


async def digest_data(month: str, s: dict) -> dict:
    from routes.travel_reports import _spend
    rep = await _spend(month, month, "traveler", s)
    unpaid = [d async for d in db[REQ].find({"status": "bill_submitted"}, {"_id": 0, "number": 1, "bill": 1, "to_city": 1})]
    claims = [c async for c in db.travel_claims.find({"status": "approved"}, {"_id": 0, "number": 1, "name": 1, "net_aed": 1})]
    top = sorted(rep["trips"], key=lambda t: -t["spend_aed"])[:5]
    return {"month": month, "totals": rep["totals"], "by_department": rep["by_department"][:10], "by_cost_center": rep["by_cost_center"][:10], "top_trips": top,
            "unpaid": {"n": len(unpaid), "aed": round(sum(float((d.get("bill") or {}).get("total_aed") or 0) for d in unpaid), 2)},
            "claims_pending": {"n": len(claims), "aed": round(sum(float(c.get("net_aed") or 0) for c in claims), 2)}}


def digest_text(d: dict) -> str:
    mlabel = datetime.strptime(d["month"] + "-01", "%Y-%m-%d").strftime("%B %Y")
    t = d["totals"]
    lines = [f"✈️ Travel spend · {mlabel}", f"Spend AED {t['spend_aed']:,.2f} · {t['trips']} trip(s) · {t['travelers']} traveler(s)",
             f"Booked AED {t['booked_aed']:,.2f} · Billed AED {t['billed_aed']:,.2f} · Paid AED {t['paid_aed']:,.2f} · Expense claims AED {t.get('claims_aed', 0):,.2f}"]
    if d["by_department"]:
        lines.append("By department: " + " · ".join(f"{r['department']} AED {r['spend_aed']:,.0f}" for r in d["by_department"][:5]))
    if d["by_cost_center"]:
        lines.append("By cost center: " + " · ".join(f"{r['cost_center']} AED {r['spend_aed']:,.0f}" for r in d["by_cost_center"][:5]))
    if d["top_trips"]:
        lines.append("Top trips: " + " · ".join(f"{x['number']} {x['to_city']} AED {x['spend_aed']:,.0f}" for x in d["top_trips"]))
    lines.append(f"Unpaid travel bills: {d['unpaid']['n']} (AED {d['unpaid']['aed']:,.2f}) · Approved claims awaiting settlement: {d['claims_pending']['n']} (AED {d['claims_pending']['aed']:,.2f})")
    return "\n".join(lines)


async def run_finance_digest(force: bool = False, dry_run: bool = False, month: Optional[str] = None) -> dict:
    """pt.355 — on `digest_day` of each month at `digest_hour_uae`: last month's travel spend to Finance (WhatsApp + e-mail with the Excel)."""
    from routes.whatsapp_service import send_whatsapp_text
    from routes.email_service import send_email_with_attachments
    from routes.travel_reports import spend_workbook
    s = await get_settings()
    month = month or _prev_month()
    if not force:
        if not s.get("digest_enabled", True):
            return {"skipped": "disabled in travel settings"}
        now_uae = datetime.now(timezone.utc) + UAE
        if now_uae.day < int(s.get("digest_day") or 1) or now_uae.hour < int(s.get("digest_hour_uae") or 9):
            return {"skipped": f"waits for day {s.get('digest_day')} {int(s.get('digest_hour_uae') or 9):02d}:00 UAE"}
        if s.get("digest_last_month") == month:
            return {"skipped": f"already sent for {month}"}
    d = await digest_data(month, s)
    text = digest_text(d)
    if dry_run:
        return {"month": month, "text": text, "data": d, "recipients": [p.get("name") for p in await people(s.get("digest_recipient_ids") or [])]}
    rows = await people(s.get("digest_recipient_ids") or [])
    xlsx = await spend_workbook(month, month, "traveler", s)
    mlabel = datetime.strptime(month + "-01", "%Y-%m-%d").strftime("%B %Y")
    html = "<html><body style='font-family:Segoe UI,Arial,sans-serif;color:#111827'><h2 style='margin:0 0 8px'>Travel spend · " + mlabel + "</h2><pre style='font:13px/1.5 Segoe UI,Arial,sans-serif;white-space:pre-wrap'>" + text + "</pre><p style='color:#6B7280;font-size:12px'>The Excel attached has the month by department, cost center, project, destination and every trip. Open the portal → Travel → Travel spend for the live view.</p></body></html>"
    out = []
    for p in rows:
        row = {"employee_id": p["employee_id"], "name": p.get("name"), "whatsapp": None, "email": None}
        if s.get("notify_whatsapp", True) and p.get("mobile"):
            try:
                r = await send_whatsapp_text(p["mobile"], text + f"\nOpen: {app_url()}/travel/reports", context={"module": "routes.travel_notify", "kind": "finance_digest", "employee_id": p["employee_id"]})
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        if s.get("notify_email", True) and p.get("email"):
            try:
                r = await send_email_with_attachments([p["email"]], f"[Nishka One] Travel spend · {mlabel}", html, [(f"Travel_Spend_{month}.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
            except Exception as e:  # noqa: BLE001
                r = {"success": False, "error": str(e)}
            row["email"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason') or 'unknown'}"
        out.append(row)
    if rows:
        try:
            await create_bulk_notifications([p["employee_id"] for p in rows], f"✈️ Travel spend · {mlabel}", text.split("\n")[1][:240], "travel_digest", reference_type="travel_digest", reference_id=month)
        except Exception as e:  # noqa: BLE001
            logger.warning("[travel-digest] in-app notification failed: %s", e)
    await db[NOTIFY_LOG].insert_one({"log_id": str(uuid.uuid4()), "trip_id": None, "number": f"digest-{month}", "kind": "finance_digest", "at": _iso_now(), "recipients": out, "message": text, "subject": f"Travel spend · {mlabel}"})
    await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": {"digest_last_month": month, "digest_last_run": _iso_now(), "digest_last_result": out}}, upsert=True)
    return {"month": month, "sent": out, "text": text}


# ─────────────────────────────── pt.364 — 09:00 approver digest (replaces per-trip repeat reminders) ───────────────────────────────
async def digest_waiting(s: dict) -> dict:
    """Everything waiting on each approver right now: {approver_id: [{number, trip_id, traveler, step, waited_h, over_sla, requester, ...}]}."""
    sla = float(s["sla_approver_hours"])
    by_approver: dict = {}
    async for doc in db[REQ].find({"status": {"$in": list(APPROVAL_STAGES)}}, {"_id": 0, "history": 0}):
        st = doc["status"]
        if st == "pending_line_manager":
            for t in _active_lines(doc):
                if t.get("status") != "pending":
                    continue
                step = _current_step(t)
                waited = _hours_since((step or {}).get("since") or doc.get("stage_since"))
                for a in t.get("approver_ids") or []:
                    by_approver.setdefault(a, []).append({"number": doc["number"], "trip_id": doc["trip_id"], "traveler": t["name"], "traveler_id": t["employee_id"], "step": ((step or {}).get("label") or "Line manager").lower(),
                                                          "waited_h": round(waited, 1), "over_sla": waited > sla, "requester": (doc.get("requested_by") or {}).get("name"), "requester_id": _req_id(doc),
                                                          "route": _route(doc), "escalated": bool((step or {}).get("escalated_at")), "ground": doc.get("travel_mode") == "ground", "step_ref": (t["employee_id"], (step or {}).get("employee_id"))})
        else:
            waited = _hours_since(doc.get("stage_since"))
            for a in s["operations_head_ids"]:
                by_approver.setdefault(a, []).append({"number": doc["number"], "trip_id": doc["trip_id"], "traveler": ", ".join(t["name"] for t in _active_lines(doc)), "traveler_id": None, "step": STATUSES[st].lower(),
                                                      "waited_h": round(waited, 1), "over_sla": waited > sla, "requester": (doc.get("requested_by") or {}).get("name"), "requester_id": _req_id(doc),
                                                      "route": _route(doc), "escalated": False, "ground": doc.get("travel_mode") == "ground", "step_ref": None})
    return by_approver


def _digest_lines(items: list) -> str:
    items = sorted(items, key=lambda x: -x["waited_h"])
    return "\n".join(f"• {x['number']} · {x['traveler']} · {x['route']} · {x['step']} step · {x['waited_h']:.0f} h{' ⏳ over SLA' if x['over_sla'] else ''}{' · 🚨 escalated' if x['escalated'] else ''}" for x in items)


async def run_approver_digest(force: bool = False, dry_run: bool = False) -> dict:
    """pt.364 — once a day at `approver_digest_hour_uae` (09:00): ONE WhatsApp + e-mail + in-app per approver listing every travel line waiting
    on them (with hours waited); requesters whose request is over the SLA get one line-up too. Each included step counts as a reminder
    (`reminder_count`, feeds the "Ask the Operations Head to step in" button). Replaces the per-trip repeat reminders."""
    s = await get_settings()
    now_uae = datetime.now(timezone.utc) + UAE
    today = now_uae.date().isoformat()
    if not force:
        if str(os.environ.get("SAFETY_MODE", "")).lower() == "true":
            return {"skipped": "preview pod (SAFETY_MODE) — the production backend sends the digest"}  # shared DB: don't claim the day here
        if now_uae.hour < int(s.get("approver_digest_hour_uae") or 9):
            return {"skipped": f"waits for {int(s.get('approver_digest_hour_uae') or 9):02d}:00 UAE"}
        if s.get("approver_digest_last_date") == today:
            return {"skipped": f"already sent today ({today})"}
    waiting = await digest_waiting(s)
    out = {"date": today, "approvers": 0, "lines": 0, "requesters": 0, "details": []}
    if not waiting:
        if not dry_run:
            await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": {"approver_digest_last_date": today, "approver_digest_last_run": _iso_now(), "approver_digest_last_result": out}}, upsert=True)
        return out
    link = f"{app_url()}/travel"
    sla = int(s["sla_approver_hours"])
    for aid, items in waiting.items():
        rows = await people([aid])
        n_over = len([x for x in items if x["over_sla"]])
        head = f"⏳ Travel approvals waiting on you · {len(items)}" + (f" ({n_over} over the {sla} h SLA)" if n_over else "")
        body = _digest_lines(items)
        lead = f"Good morning. {len(items)} travel line(s) are waiting for your decision:\n{body}\nPlease approve, send back or reject in the app."
        out["approvers"] += 1
        out["lines"] += len(items)
        out["details"].append({"kind": "approver_digest", "to": aid, "numbers": sorted({x["number"] for x in items}), "lines": len(items), "over_sla": n_over})
        if dry_run:
            continue
        html_rows = [(x["number"], f"{x['traveler']} · {x['route']} · {x['step']} step · {x['waited_h']:.0f} h" + (" ⏳ over SLA" if x["over_sla"] else "")) for x in sorted(items, key=lambda x: -x["waited_h"])]
        await send_plain(kind="approver_digest", people_rows=rows, head=head, lead=lead, wa_text=f"{head}\n{body}\nOpen: {link}", html=_html(head, "Everything waiting for your decision this morning.", html_rows, "Open Travel", link, "#B45309"),
                         s=s, notif_type="travel_reminder", ref_type="travel_digest", ref_id=today, log={"trip_ids": sorted({x["trip_id"] for x in items}), "number": f"approver-digest-{today}", "employee_id": aid})
    # requesters: one line-up of their requests that are over the SLA
    by_req: dict = {}
    for items in waiting.values():
        for x in items:
            if x["over_sla"] and x["requester_id"] and x["requester_id"] not in waiting:
                by_req.setdefault(x["requester_id"], []).append(x)
    for rid, items in by_req.items():
        names = {}
        for x in items:
            for a, its in waiting.items():
                if x in its:
                    names.setdefault(x["number"], set()).add(a)
        people_names = {p["employee_id"]: (p.get("name") or "").split(" ")[0] for p in await people(sorted({a for v in names.values() for a in v}))}
        body = "\n".join(f"• {x['number']} · {x['traveler']} · waiting {x['waited_h']:.0f} h with {', '.join(people_names.get(a, a) for a in sorted(names.get(x['number'], [])))} ({x['step']})" for x in sorted(items, key=lambda x: -x["waited_h"]))
        head = f"⏳ Your travel request{'s are' if len(items) > 1 else ' is'} waiting · over the {sla} h SLA"
        lead = f"{body}\nThe approvers were reminded this morning. After two reminders you can ask the Operations Head to step in from the request page."
        out["requesters"] += 1
        out["details"].append({"kind": "approver_digest_requester", "to": rid, "numbers": sorted({x["number"] for x in items})})
        if dry_run:
            continue
        await send_plain(kind="approver_digest_requester", people_rows=await people([rid]), head=head, lead=lead, wa_text=f"{head}\n{body}\nOpen: {link}", html=_html(head, "Where your requests are stuck.", [(x["number"], f"{x['traveler']} · {x['step']} · {x['waited_h']:.0f} h") for x in items], "Open Travel", link, "#B45309"),
                         s=s, notif_type="travel_reminder", ref_type="travel_digest", ref_id=today, log={"trip_ids": sorted({x["trip_id"] for x in items}), "number": f"approver-digest-{today}", "employee_id": rid})
    if not dry_run:
        # every included step / stage counts as one reminder
        stamp = _iso_now()
        async for doc in db[REQ].find({"status": {"$in": list(APPROVAL_STAGES)}}, {"_id": 0, "trip_id": 1, "status": 1, "travelers": 1, "reminders": 1}):
            upd = {}
            if doc["status"] == "pending_line_manager":
                for i, t in enumerate(doc.get("travelers") or []):
                    step = _current_step(t) if t.get("status") == "pending" else None
                    if step is not None:
                        j = (t.get("chain") or []).index(step)
                        upd[f"travelers.{i}.chain.{j}.reminder_count"] = int(step.get("reminder_count") or 0) + 1
                        upd[f"travelers.{i}.chain.{j}.reminded_at"] = stamp
            else:
                upd = {"reminders.approver_at": stamp, "reminders.approver_count": int((doc.get("reminders") or {}).get("approver_count") or 0) + 1}
            if upd:
                await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": upd})
        await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": {"approver_digest_last_date": today, "approver_digest_last_run": _iso_now(), "approver_digest_last_result": {k: v for k, v in out.items() if k != "details"}}}, upsert=True)
    return out


# ─────────────────────────────── hourly reminders ───────────────────────────────
async def run_travel_reminders(force: bool = False, dry_run: bool = False) -> dict:
    s = await get_settings()
    now = datetime.now(timezone.utc)
    hour_uae = (now + UAE).hour
    if not force and not 8 <= hour_uae <= 20:
        return {"skipped": "outside 08:00–20:00 UAE"}
    out = {"approver_nudges": 0, "desk_nudges": 0, "quote_alerts": 0, "closed": 0}
    async for doc in db[REQ].find({"status": {"$in": list(LIVE) + ["paid"]}}, {"_id": 0}):
        rem = doc.get("reminders") or {}
        st = doc["status"]
        upd = {}
        waited = _hours_since(doc.get("stage_since"))
        # approvers (line steps + Operations Head) → pt.364 ONE 09:00 digest per approver, see run_approver_digest()
        # travel desk over the SLA
        if st in ("with_travel_desk", "option_selected") and waited > float(s["sla_desk_hours"]) and _hours_since(rem.get("desk_at"), NEVER) > 24:
            n = int(rem.get("desk_count") or 0) + 1
            if not dry_run:
                await dispatch(kind="desk_reminder", doc=doc, people_rows=await people(s["travel_desk_ids"] + (s["operations_head_ids"] if n >= 2 else [])),
                               head=f"⏳ Reminder #{n} · travel desk SLA · {doc['number']}", lead=f"{'Options' if st == 'with_travel_desk' else 'Booking'} pending for {waited:.0f} h (SLA {s['sla_desk_hours']} h).",
                               link=portal_link(doc["trip_id"]), s=s, notif_type="travel_reminder", cta="Open travel desk", tone="#B45309")
                upd.update({"reminders.desk_at": _iso_now(), "reminders.desk_count": n})
            out["desk_nudges"] += 1
        # quotes expiring within 24 h and nothing selected yet
        if st == "options_sent" and not rem.get("quote_alert_at"):
            vals = [_d(o.get("valid_until")) for part in ("flight", "hotel") for o in (doc.get("options") or {}).get(part, []) if o.get("valid_until")]
            soonest = min([v for v in vals if v], default=None)
            if soonest and soonest <= (now + UAE).date() + timedelta(days=1):
                if not dry_run:
                    await dispatch(kind="quote_expiry", doc=doc, people_rows=await _requester(doc), head=f"⌛ Quotes expire {ddmmyyyy(soonest.isoformat())} · {doc['number']}",
                                   lead="Select an option before the quote lapses, or ask the desk for alternatives.", link=app_link(doc["trip_id"]), s=s, notif_type="travel_reminder", cta="Choose now", tone="#B45309")
                    upd["reminders.quote_alert_at"] = _iso_now()
                out["quote_alerts"] += 1
        # passport / visa expiry → pt.354 weekly nudges handled by run_passport_nudges()
        # paid + travel dates passed → closed
        if st == "paid" and not doc.get("closed_at"):
            last = _d(doc.get("return_date")) or _d(doc.get("depart_date"))
            if last and last < date.today():
                if not dry_run:
                    upd["closed_at"] = _iso_now()
                    await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$push": {"history": _hist(None, "closed", "travel dates passed and the bill is paid")}})
                out["closed"] += 1
        if upd and not dry_run:
            await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": upd})
    try:
        from routes.travel_claims import run_bill_nudges
        out["bill_nudges"] = await run_bill_nudges(s, force=force, dry_run=dry_run)  # pt.371 — evening nudge: bills attached, claim not filed
    except Exception as e:  # noqa: BLE001
        logger.error("[travel-bill-nudge] hourly run failed: %s", e)
    if not dry_run:
        out["passport_nudges"] = await run_passport_nudges(force=force)
        try:
            out["finance_digest"] = await run_finance_digest()  # pt.355 — fires on digest_day/hour, once per month (Render has no platform cron)
        except Exception as e:  # noqa: BLE001
            logger.error("[travel-digest] hourly run failed: %s", e)
        try:
            out["approver_digest"] = await run_approver_digest()  # pt.364 — 09:00 once a day; the platform cron calls it too (idempotent per day)
        except Exception as e:  # noqa: BLE001
            logger.error("[travel-approver-digest] hourly run failed: %s", e)
        await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": {"reminders_last_run": _iso_now(), "reminders_last_result": out}}, upsert=True)
    return out


def _expiry_warning(p: dict, depart: Optional[str], s: dict) -> Optional[str]:
    """Passport warning (shared rule) + visa expiring before / within the same window of the travel date."""
    w = _passport_warning(p, depart, s)
    dep, ve = _d(depart), _d(p.get("visa_expiry"))
    if dep and ve:
        months = int(s.get("passport_warn_months") or 6)
        if ve <= dep:
            w = (w + " · " if w else "") + f"Visa expires {ve.strftime('%d/%m/%Y')} — before or on the travel date"
        elif ve < dep + timedelta(days=30 * months):
            w = (w + " · " if w else "") + f"Visa expires {ve.strftime('%d/%m/%Y')} — within {months} months of travel"
    return w


_NUDGE_LOCK = asyncio.Lock()


async def run_passport_nudges(force: bool = False, dry_run: bool = False) -> dict:
    """pt.354 — passport / visa expiring within N months of an upcoming trip: WhatsApp + e-mail + in-app to the traveler,
    their line manager and the travel desk; first when detected, then every `passport_nudge_repeat_days` until the profile is fixed."""
    async with _NUDGE_LOCK:  # concurrent cron / manual runs serialize so the cadence check never races
        return await _run_passport_nudges(force, dry_run)


async def _run_passport_nudges(force: bool, dry_run: bool) -> dict:
    s = await get_settings()
    if not s.get("passport_nudge_enabled", True):
        return {"skipped": "disabled in travel settings"}
    hour_uae = (datetime.now(timezone.utc) + UAE).hour
    if not force and not 8 <= hour_uae <= 20:
        return {"skipped": "outside 08:00–20:00 UAE"}
    repeat_h = int(s.get("passport_nudge_repeat_days") or 7) * 24
    out = {"trips": 0, "travelers": 0, "flagged": 0, "nudged": 0, "cleared": 0}
    today = date.today()
    async for doc in db[REQ].find({"status": {"$in": list(LIVE)}, "depart_date": {"$gte": today.isoformat()}}, {"_id": 0, "history": 0}):
        dep = _d(doc.get("depart_date"))
        if not dep:
            continue
        out["trips"] += 1
        rem = (doc.get("reminders") or {}).get("passport_nudges") or {}
        upd = {}
        for t in _active_lines(doc):
            out["travelers"] += 1
            eid = t["employee_id"]
            prev = rem.get(eid) or {}
            w = _expiry_warning(_dec_profile(t.get("profile") or {}), doc.get("depart_date"), s)
            if not w:
                if prev.get("at") and not prev.get("cleared"):
                    upd[f"reminders.passport_nudges.{eid}.cleared"] = _iso_now()
                    out["cleared"] += 1
                continue
            out["flagged"] += 1
            if prev.get("at") and not prev.get("cleared") and _hours_since(prev["at"]) < repeat_h:
                continue
            n = int(prev.get("count") or 0) + 1
            days = (dep - today).days
            head = f"🛂 {'Reminder #' + str(n) + ' · ' if n > 1 else ''}Passport / visa check · {doc['number']}"
            lead = f"{t['name']}: {w}. Travel on {ddmmyyyy(doc['depart_date'])} ({days} day{'s' if days != 1 else ''} away). Renew it and update the passport details in the app, or tell the travel desk."
            if not dry_run:
                ids = [eid] + [str(a) for a in (t.get("approver_ids") or [])] + list(s["travel_desk_ids"])
                await dispatch(kind="passport_nudge", doc=doc, people_rows=await people(ids), head=head, lead=lead, link=app_link(doc["trip_id"]), s=s,
                               notif_type="travel_passport", cta="Update passport details", tone="#B45309")
                upd[f"reminders.passport_nudges.{eid}"] = {"at": _iso_now(), "count": n, "warning": w}
            out["nudged"] += 1
        if upd and not dry_run:
            await db[REQ].update_one({"trip_id": doc["trip_id"]}, {"$set": upd})
    if not dry_run:
        await db[SETTINGS_COLL].update_one({"key": "main"}, {"$set": {"passport_nudges_last_run": _iso_now(), "passport_nudges_last_result": out}}, upsert=True)
    return out
