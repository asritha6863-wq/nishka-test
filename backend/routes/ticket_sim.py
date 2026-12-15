"""pt.560 — SIM cost check. On a SIM request (ITH018 · SIM card) IT picks the network and the package with its monthly cost; above the
monthly limit (settings 'sim_cost', default AED 150, editable by admins and the IT head) the ticket is flagged and the IT team
(helpdesk IT levels 1 + 2, except whoever saved it) gets an in-app + WhatsApp alert. QA tickets never reach real people."""
from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import db
from helpers.sim_request import NETWORKS

router = APIRouter(prefix="/api/ticket-sim", tags=["ticket-sim"])
SETTING = "sim_cost"
DEFAULT_LIMIT = 150.0


class LimitIn(BaseModel):
    monthly_limit: float


class PackageIn(BaseModel):
    network: str
    package: str
    monthly_cost: float
    note: Optional[str] = ""


async def monthly_limit() -> float:
    s = await db.settings.find_one({"setting_type": SETTING}, {"_id": 0, "monthly_limit": 1}) or {}
    return float(s.get("monthly_limit") or DEFAULT_LIMIT)


async def _can_edit_limit(request: Request) -> bool:
    from helpers.session_auth import actor_rank, current_actor
    from routes.ticket_setup import is_it_head
    actor = dict(current_actor(request) or {})
    return bool(actor) and (actor_rank(actor) >= 1000 or await is_it_head(str(actor.get("employee_id") or "")))


@router.get("/settings")
async def get_settings(request: Request):
    return {"monthly_limit": await monthly_limit(), "currency": "AED", "can_edit": await _can_edit_limit(request)}


@router.put("/settings")
async def put_settings(body: LimitIn, request: Request):
    from helpers.session_auth import current_actor
    if not await _can_edit_limit(request):
        raise HTTPException(status_code=403, detail="Only an admin or the IT head can change the SIM monthly limit")
    if not 1 <= body.monthly_limit <= 10000:
        raise HTTPException(status_code=400, detail="The monthly limit must be between AED 1 and AED 10,000")
    eid = str((current_actor(request) or {}).get("employee_id") or "")
    await db.settings.update_one({"setting_type": SETTING}, {"$set": {"setting_type": SETTING, "monthly_limit": round(body.monthly_limit, 2), "updated_by": eid,
                                                                    "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)
    return {"success": True, "monthly_limit": await monthly_limit()}


async def _it_team(ticket: dict, exclude: str) -> list:
    from routes.procurement_alerts import _contacts
    from routes.ticket_type_route import level_1_ids
    r = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0, "level_1": 1, "level_1_more": 1, "level_2": 1}) or {}
    ids = ({str((r.get(k) or {}).get("employee_id") or "") for k in ("level_1", "level_2")} | level_1_ids(r)) - {"", exclude}
    creator = await db.users.find_one({"employee_id": ticket.get("created_by")}, {"_id": 0, "is_test_account": 1}) or {}
    q = {"employee_id": {"$in": list(ids)}, **({"is_test_account": True} if creator.get("is_test_account") else {})}
    return await _contacts(q) if ids else []


async def _alert(ticket: dict, it: dict, actor: dict) -> list:
    from routes import procurement_alerts as alerts
    from routes.procurement import get_settings as proc_settings
    people = await _it_team(ticket, str(actor.get("employee_id") or ""))
    if not people:
        return []
    num, who = ticket.get("ticket_number") or ticket["ticket_id"], (ticket.get("for_employee") or {}).get("name") or ticket.get("created_by_name") or ""
    head = f"📶 SIM above the monthly limit · {num}"
    body = (f"{actor.get('name') or actor.get('employee_id')} picked {it['network_label']} · {it['package']} at AED {it['monthly_cost']:,.2f} / month for {who or 'the SIM request'} "
            f"— above the AED {it['limit']:,.0f} limit. Please check the package before ordering.")
    link = f"{alerts.app_url()}/tickets/{ticket['ticket_id']}"
    html = alerts._html("SIM above the monthly limit", body, [("Ticket", num), ("Network", it["network_label"]), ("Package", it["package"]),
                                                             ("Monthly cost", f"AED {it['monthly_cost']:,.2f}"), ("Limit", f"AED {it['limit']:,.2f}")], "Open the ticket", link, "#B45309")
    return await alerts._dispatch(kind="sim_cost_over_limit", pr={"pr_id": None, "number": num, "branch": ticket.get("store_id") or ""}, people=people, wa_text=f"{head}\n{body}\n{link}",
                                  subject=f"[Nishka One] {head}", html=html, settings=await proc_settings(), notif_title=head, notif_type="ticket_update",
                                  ref=("ticket", ticket["ticket_id"]), notif_message=body, email=False)


@router.post("/{ticket_id}/package")
async def set_package(ticket_id: str, body: PackageIn, request: Request):
    from routes.tickets import _it_side
    ticket = await db.tickets.find_one({"ticket_id": ticket_id}, {"_id": 0})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    from routes.tickets import ticket_has_sim
    if not ticket_has_sim(ticket):   # pt.573 — also a SIM on a several-device ticket
        raise HTTPException(status_code=400, detail="This ticket is not a SIM card request")
    actor = await _it_side(ticket, request)
    net = (body.network or "").strip().lower()
    if net not in NETWORKS:
        raise HTTPException(status_code=400, detail="Pick the network — e&, du or Virgin Mobile")
    pkg = (body.package or "").strip()
    if not 2 <= len(pkg) <= 80:
        raise HTTPException(status_code=400, detail="Type the package name, e.g. 'Business Freedom 150'")
    if not 0 < body.monthly_cost <= 10000:
        raise HTTPException(status_code=400, detail="The monthly cost must be more than AED 0 and up to AED 10,000")
    limit, cost = await monthly_limit(), round(body.monthly_cost, 2)
    prev = (ticket.get("sim_details") or {}).get("it") or {}
    now = datetime.now(timezone.utc)
    it = {"network": net, "network_label": NETWORKS[net], "package": pkg, "monthly_cost": cost, "limit": limit, "over_limit": cost > limit, "note": (body.note or "").strip()[:200],
          "by": str(actor.get("employee_id") or ""), "by_name": actor.get("name") or "", "at": now.isoformat()}
    it["text"] = f"IT picked {it['network_label']} · {pkg} · AED {cost:,.2f} / month" + (f" — above the AED {limit:,.0f} limit" if it["over_limit"] else "")
    await db.tickets.update_one({"ticket_id": ticket_id}, {"$set": {"sim_details.it": it, "sim_over_limit": it["over_limit"], "updated_at": now}})
    await db.ticket_activity.insert_one({"log_id": str(uuid.uuid4()), "ticket_id": ticket_id, "action": "sim_package", "old_value": prev.get("text") or "", "new_value": it["text"],
                                         "performed_by": it["by"], "performed_by_name": it["by_name"], "details": it["text"], "created_at": now})
    alerted = []
    if it["over_limit"] and not (prev.get("over_limit") and prev.get("monthly_cost") == cost and prev.get("network") == net):
        alerted = await _alert(ticket, it, actor)
    return {"success": True, "it": it, "alerted": [a.get("employee_id") for a in alerted]}
