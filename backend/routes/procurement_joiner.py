"""pt.329 — New Joiner Kit: one tap builds the purchase request (laptop · phone · software…) a designation needs,
from the role access profiles (Settings → Setup steps per item · role access profiles → Kit items)."""
import logging
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement/joiner-kit", tags=["Procurement"])


def _actor(request: Request) -> dict:
    from helpers.session_auth import current_actor
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    return actor


def _parse_date(s: Optional[str]) -> Optional[str]:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise HTTPException(status_code=400, detail="Start date must be DD/MM/YYYY")


async def clean_joiner(raw: dict) -> Optional[dict]:
    """Normalise {employee_id?, name, designation, start_date?}; an existing ID fills name / designation from the staff record."""
    if not isinstance(raw, dict):
        return None
    eid = str(raw.get("employee_id") or "").strip()
    name, desig = str(raw.get("name") or "").strip()[:80], str(raw.get("designation") or "").strip()[:80]
    if eid:
        u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "name": 1, "designation": 1, "branch_id": 1, "department": 1})
        if not u:
            raise HTTPException(status_code=400, detail=f"Employee {eid} not found")
        name, desig = name or (u.get("name") or ""), desig or (u.get("designation") or "")
    if not name and not eid:
        return None
    if not desig:
        raise HTTPException(status_code=400, detail="New joiner: designation is required (it picks the kit)")
    sd = _parse_date(raw.get("start_date"))
    return {"employee_id": eid or None, "name": name, "designation": desig, "start_date": sd, "start_date_ddmm": datetime.strptime(sd, "%Y-%m-%d").strftime("%d/%m/%Y") if sd else None}


def _norm(s) -> str:
    return " ".join(str(s or "").lower().replace("-", " ").replace("_", " ").split())


async def profile_for(designation: str, role: str = "") -> Optional[dict]:
    from routes.ticket_setup import match_profiles, setup_extras
    extras = await setup_extras()
    hits = match_profiles({"designation": designation, "role": role}, extras["role_profiles"])
    return hits[0] if hits else None


async def kit_lines(profile: Optional[dict]) -> list:
    kit = (profile or {}).get("kit") or []
    if not kit:
        return []
    items = {i["item_id"]: i async for i in db.proc_items.find({"item_id": {"$in": [str(k.get("item_id")) for k in kit]}}, {"_id": 0})}
    out = []
    for k in kit:
        it = items.get(str(k.get("item_id")))
        if it:
            out.append({"item_id": it["item_id"], "description": it.get("name") or "", "qty": float(k.get("qty") or 1), "unit": it.get("unit") or "pcs",
                        "est_unit_price": float(it.get("default_price") or 0), "category": it.get("category")})
    return out


@router.get("/people")
async def people(request: Request, q: str = ""):
    """Active staff matching a name / ID — to pick an existing joiner."""
    _actor(request)
    q = (q or "").strip()
    if len(q) < 2:
        return {"people": []}
    rx = {"$regex": q.replace("(", "\\(").replace(")", "\\)"), "$options": "i"}
    rows = await db.users.find({"is_active": {"$ne": False}, "$or": [{"name": rx}, {"employee_id": rx}]}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1, "branch_id": 1, "department": 1}).sort("name", 1).to_list(20)
    return {"people": rows}


@router.get("")
async def joiner_kit(request: Request, employee_id: str = "", designation: str = "", name: str = ""):
    """The kit for a joiner: lines (catalogue items × qty), the access steps IT will do, and which designations have kits."""
    _actor(request)
    from routes.ticket_setup import setup_extras
    extras = await setup_extras()
    joiner = await clean_joiner({"employee_id": employee_id, "designation": designation, "name": name}) if (employee_id or designation) else None
    prof = await profile_for(joiner["designation"]) if joiner else None
    lines = await kit_lines(prof)
    cats = [l["category"] for l in lines if l.get("category")]
    cat_id = max(set(cats), key=cats.count) if cats else "it"
    with_kits = sorted({d for p in extras["role_profiles"] if p.get("kit") for d in (p.get("designations") or [])})
    all_desigs = sorted({str(d).strip() for d in await db.users.distinct("designation", {"is_active": {"$ne": False}}) if d and str(d).strip()})
    return {"joiner": joiner, "profile": {"profile_id": prof["profile_id"], "name": prof["name"], "steps": prof.get("steps") or [], "kit": prof.get("kit") or []} if prof else None,
            "lines": lines, "category_id": cat_id, "est_total": round(sum(l["qty"] * l["est_unit_price"] for l in lines), 2),
            "designations_with_kits": with_kits, "designations": all_desigs,
            "title": (f"New joiner kit — {joiner['designation']} — {joiner['name']}" + (f" (starts {joiner['start_date_ddmm']})" if joiner.get("start_date_ddmm") else "")) if joiner else None}


# ───────────────────────── pt.335 — joiner automation (HR saves the employee → kit PR + IT setup ticket) ─────────────────────────
def _bucket(desig: str, role: str) -> Optional[str]:
    """Which starter kit a designation / role falls into."""
    import re
    d, r = (desig or "").upper(), (role or "").lower()
    tokens = set(re.split(r"[^A-Z]+", d)) - {""}
    if "IT" in tokens or "SYSTEM ADMINISTRATOR" in d or r == "it":
        return "it"
    if r in ("manager", "director", "cluster_director", "zonal_director", "coo", "md", "chairman") or tokens & {"DIRECTOR", "MANAGER", "COO", "CHAIRMAN", "HEAD"} and "SECRETARY" not in tokens:
        return "lead"
    if any(k in d for k in ("SALES", "GUEST RELATION", "BARCODING", "CASHIER", "DRIVER")):
        return "sales"
    if d:
        return "office"
    return None


STARTER = {
    "lead": {"name": "Store leadership kit", "items": [("Laptop", 1), ("Mobile phone", 1)],
             "steps": ["JewelStep user ID with manager rights", "Company e-mail (Microsoft 365) + Teams", "Nishka One login — default password set, WhatsApp number verified", "Add to the store & management WhatsApp groups"]},
    "sales": {"name": "Sales floor — IDs only", "items": [],
              "steps": ["JewelStep user ID (sales / billing)", "Nishka One login — default password set, WhatsApp number verified", "Add to the store WhatsApp group"]},
    "office": {"name": "HO office staff kit", "items": [("Laptop", 1), ('Monitor 24"', 1), ("Headset", 1)],
               "steps": ["Company e-mail (Microsoft 365) + Teams", "Shared drive / department folders", "Nishka One login — default password set, WhatsApp number verified", "Department software access (Tally / Zoho / design tools as applicable)"]},
    "it": {"name": "IT team kit", "items": [("Laptop", 1)],
           "steps": ["Microsoft 365 admin + e-mail", "Nishka One admin portal access", "WhatsApp console (Engati) + ConnectPanels access", "Server / network credentials (sealed hand-over)"]},
}


async def ensure_starter_role_profiles() -> None:
    """Idempotent: when no role profile has a kit yet, seed the four starter kits from the live designations + catalogue items."""
    doc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_role_profiles": 1}) or {}
    existing = doc.get("setup_role_profiles") or []
    if any(p.get("kit") for p in existing) or any(p.get("seeded") for p in existing):
        return
    desigs = sorted({str(d).strip() for d in await db.users.distinct("designation", {"is_active": {"$ne": False}}) if d and str(d).strip()})
    items = {str(i.get("name") or "").lower(): i["item_id"] async for i in db.proc_items.find({"category": "it"}, {"_id": 0, "item_id": 1, "name": 1})}
    roles = {"lead": ["manager", "director", "cluster_director", "zonal_director"], "sales": [], "office": ["hr"], "it": []}
    profiles = []
    for key, meta in STARTER.items():
        kit = [{"item_id": items[n.lower()], "qty": q} for n, q in meta["items"] if n.lower() in items]
        profiles.append({"profile_id": f"starter-{key}", "name": meta["name"], "designations": [d for d in desigs if _bucket(d, "") == key], "roles": roles[key],
                         "steps": meta["steps"], "kit": kit, "seeded": True})
    await db.proc_settings.update_one({"key": "main"}, {"$set": {"setup_role_profiles": existing + profiles, "updated_at": datetime.now().isoformat()}}, upsert=True)
    logger.info("[joiner] seeded %d starter role profiles", len(profiles))


async def _it_heads() -> list:
    routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
    cat = await db.proc_categories.find_one({"category_id": "it"}, {"_id": 0, "owner_ids": 1}) or {}
    return [x for x in dict.fromkeys([(routing.get("level_2") or {}).get("employee_id"), *(cat.get("owner_ids") or [])]) if x]


async def resolve_profile(desig: str, role: str) -> Optional[dict]:
    """The role profile a joiner falls under: exact designation / role match, else the starter kit of its family."""
    profile = await profile_for(desig, role)
    if not profile and _bucket(desig, role):  # unseen designation → the starter kit of its family (HR can refine the profile later)
        extras = await __import__("routes.ticket_setup", fromlist=["setup_extras"]).setup_extras()
        profile = next((p for p in extras["role_profiles"] if p.get("profile_id") == f"starter-{_bucket(desig, role)}"), None)
    return profile


@router.get("/preview")
async def preview(request: Request, designation: str = "", role: str = "", start_date: str = "", branch: str = "", name: str = ""):
    """pt.340 — what Save will raise for this joiner: kit lines (+ estimate) in HR's name, or an IT setup ticket, or a 'pick the kit' alert."""
    _actor(request)
    desig, role = (designation or "").strip(), (role or "").strip().lower()
    if not desig and not role:
        return {"outcome": "none", "summary": "Pick a role / designation to see what will be raised.", "profile": None, "lines": [], "steps": [], "est_total": 0}
    profile = await resolve_profile(desig, role)
    if not profile:
        return {"outcome": "no_profile", "profile": None, "lines": [], "steps": [], "est_total": 0,
                "summary": f"No kit profile matches “{desig or role}” — on Save, HR and the IT head get a one-tap “pick the kit” alert. Add the designation to a kit in “New-joiner kits” to make it automatic."}
    lines = await kit_lines(profile)
    from routes.procurement import get_settings as _gs
    est = round(sum(l["qty"] * l["est_unit_price"] for l in lines) * (1 + float((await _gs()).get("vat_pct") or 0) / 100), 2)   # pt.580 — incl. VAT
    ddmm = _ddmm_from_any(start_date)
    steps = profile.get("steps") or []
    chain_hint = ""
    if lines:
        try:
            from routes.procurement import get_settings, _type_stages, STAGE_LABELS
            settings = await get_settings()
            cats = [l["category"] for l in lines if l.get("category")]
            cat_id = max(set(cats), key=cats.count) if cats else "it"
            cat = await db.proc_categories.find_one({"category_id": cat_id}, {"_id": 0, "owner_ids": 1, "tech_validator_ids": 1}) or {}
            stages = _type_stages("purchase", settings, with_category=bool(cat.get("owner_ids")), with_line_manager=False, with_validation=bool(cat.get("tech_validator_ids")), est_total=est)
            chain_hint = " → ".join(STAGE_LABELS.get(s, s).replace(" approval", "") for s in stages)
        except Exception as e:  # noqa: BLE001
            logger.warning("[joiner] chain hint failed: %s", e)
    items_txt = ", ".join(f"{l['description']} ×{int(l['qty']) if float(l['qty']).is_integer() else l['qty']}" for l in lines)
    if lines:
        summary = (f"On Save, a New-joiner kit requisition is raised in your name for {name or 'the joiner'}: {items_txt}" + (f" (≈ AED {est:,.0f})" if est else "") + (f", needed by {ddmm}" if ddmm else "")
                   + f". It goes through {chain_hint or 'the normal approval chain'}; the IT setup ticket ({len(steps)} access step{'s' if len(steps) != 1 else ''}) opens once it is approved.")
        outcome = "kit"
    else:
        summary = f"No hardware for this role — on Save, an IT setup ticket opens straight to IT in {name or 'the joiner'}'s name with {len(steps)} access step{'s' if len(steps) != 1 else ''}."
        outcome = "setup"
    return {"outcome": outcome, "profile": {"profile_id": profile.get("profile_id"), "name": profile.get("name"), "seeded": bool(profile.get("seeded"))}, "lines": lines, "steps": steps, "est_total": est,
            "needed_by_ddmm": ddmm, "chain": chain_hint, "summary": summary, "branch": (branch or "").upper() or None}


async def _can_edit_kits(request: Request) -> dict:
    """HR (role hr / the HR allow-list), the IT head(s), procurement admins and SuperAdmin."""
    from routes.ticket_setup import _can_edit_templates
    actor = _actor(request)
    eid, role = str(actor.get("employee_id") or ""), str(actor.get("role") or "").lower()
    if role == "hr" or eid in ("110", "007"):
        return actor
    return await _can_edit_templates(request)


@router.get("/profiles")
async def kit_profiles(request: Request):
    """pt.338 — the New-joiner kits editor (HR / IT): every role profile with its kit, the IT catalogue, live designations + roles."""
    from routes.ticket_setup import setup_extras
    _actor(request)
    can = True
    try:
        await _can_edit_kits(request)
    except HTTPException:
        can = False
    extras = await setup_extras()
    items = await db.proc_items.find({"is_active": {"$ne": False}}, {"_id": 0, "item_id": 1, "name": 1, "category": 1, "unit": 1, "default_price": 1}).sort([("category", 1), ("name", 1)]).to_list(500)
    by_id = {i["item_id"]: i for i in items}
    profiles = []
    for p in extras["role_profiles"]:
        kit = [{**k, "name": (by_id.get(str(k.get("item_id"))) or {}).get("name") or k.get("item_id"), "price": float((by_id.get(str(k.get("item_id"))) or {}).get("default_price") or 0)} for k in (p.get("kit") or [])]
        profiles.append({**p, "kit": kit, "est_total": round(sum(float(k.get("qty") or 1) * k["price"] for k in kit), 2)})
    designations = sorted({str(d).strip() for d in await db.users.distinct("designation", {"is_active": {"$ne": False}}) if d and str(d).strip()})
    covered = {d for p in extras["role_profiles"] for d in (p.get("designations") or [])}
    doc = await db.proc_settings.find_one({"key": "main"}, {"_id": 0, "setup_checklists_updated": 1}) or {}
    return {"profiles": profiles, "items": items, "designations": designations, "uncovered": [d for d in designations if d not in covered],
            "roles": sorted({str(r) for r in await db.users.distinct("role", {"is_active": {"$ne": False}}) if r}), "can_edit": can, "updated": doc.get("setup_checklists_updated")}


@router.put("/profiles")
async def put_kit_profiles(body: dict, request: Request):
    """Replace the role profile list (same validation as Procurement → Settings)."""
    from routes.ticket_setup import clean_role_profiles
    actor = await _can_edit_kits(request)
    raw = body.get("role_profiles")
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail="role_profiles must be a list")
    profiles = await clean_role_profiles(raw)
    await db.proc_settings.update_one({"key": "main"}, {"$set": {"setup_role_profiles": profiles, "setup_checklists_updated": {"at": datetime.now().isoformat(), "by": str(actor.get("employee_id")), "name": actor.get("name") or ""}}}, upsert=True)
    return await kit_profiles(request)


async def auto_raise_for_new_employee(user: dict, actor: dict, raise_kit: bool = True) -> dict:
    """HR saved a new employee: raise the kit requisition (hardware) and / or the IT user-ID setup ticket from the designation's role
    profile — nobody has to open Procurement. No matching profile → HR + the IT head get a one-tap 'pick the kit' alert instead.
    raise_kit=False (pt.340 — HR unticked it, e.g. a re-hire who keeps their device) → nothing is raised, just logged."""
    from routes import procurement_alerts as alerts
    from routes.ticket_escalation import _ping
    from helpers.notifications import create_notification
    eid, name = str(user.get("employee_id") or ""), str(user.get("name") or "")
    desig, role = str(user.get("designation") or "").strip(), str(user.get("role") or "").strip().lower()
    hr_id = str(actor.get("employee_id") or "")
    branch = str(user.get("branch_id") or "").upper() or None
    start = user.get("date_of_joining") or user.get("joining_date")
    log = {"log_id": str(uuid.uuid4()), "employee_id": eid, "name": name, "designation": desig, "branch": branch, "by": hr_id, "at": datetime.now().isoformat(), "pr_id": None, "ticket_id": None}
    if not raise_kit:
        await db.proc_joiner_log.insert_one({**log, "outcome": "skipped_by_hr"})
        return {"raised": False, "reason": "skipped_by_hr"}
    profile = await resolve_profile(desig, role)
    if not profile:
        link = f"{alerts._base_url()}/api/portal?page=procurement&route=/requisitions/new%3Fjoiner%3D1%26employee_id%3D{eid}"
        lead = f"{name} ({eid}, {desig or 'no designation'}) was added, but no kit profile matches that designation. Tap to pick the joiner kit, or add the designation to a role profile in Procurement → Settings."
        wa = f"🧰 New joiner — kit needed · {name} | {lead} | Pick kit: {link}"
        rows = [await _ping(x, f"🧰 Kit needed · {name}", lead, wa, "joiner_kit_needed", eid, reference_type="employee") for x in dict.fromkeys([hr_id, *await _it_heads()]) if x]
        await db.proc_joiner_log.insert_one({**log, "outcome": "no_profile", "notified": rows})
        return {"raised": False, "reason": "no_profile", "notified": rows}
    lines = await kit_lines(profile)
    joiner = await clean_joiner({"employee_id": eid, "start_date": _ddmm_from_any(start)})
    fe = {"employee_id": eid, "name": name, "designation": desig, "store_id": branch or "", "department": user.get("department") or ""}
    out: dict = {"raised": True, "profile": profile.get("name")}
    if lines:
        from routes.procurement import create_pr_auto
        cats = [l["category"] for l in lines if l.get("category")]
        cat_id = max(set(cats), key=cats.count) if cats else "it"
        title = f"New joiner kit — {desig} — {name}" + (f" (starts {joiner['start_date_ddmm']})" if joiner and joiner.get("start_date_ddmm") else "")
        pr = await create_pr_auto(requester_id=hr_id, actor=actor, branch=branch or "HO", lines_in=lines, category_id=cat_id, justification=f"{title}. Raised automatically when HR created the employee record ({profile.get('name')}).",
                                  priority="normal", needed_by=joiner.get("start_date") if joiner else None, new_joiner=joiner, for_employee=fe, source="new_joiner")
        out["pr"] = {k: pr.get(k) for k in ("pr_id", "number", "status", "est_total", "stage_label")}
        log["pr_id"] = pr["pr_id"]
        brief = alerts._lines_brief(pr)
        lead = f"Kit requisition {pr['number']} ({brief}) was raised for {name} ({desig}) — now waiting for {alerts.STAGE_LABEL.get(pr['status'], pr['status'])}. The IT user-ID / device setup ticket opens automatically once it is approved."
        await _ping(hr_id, f"🧰 Kit raised · {pr['number']} · {name}", lead, f"🧰 New joiner kit raised · {name} | {lead} | Open: {alerts.pr_link(pr['pr_id'])}", "joiner_kit_raised", pr["pr_id"], reference_type="requisition")
    else:
        from routes.tickets import create_ticket, TicketCreate
        from routes.ticket_setup import build_checklist
        steps = profile.get("steps") or []
        title = f"New joiner — user IDs / access for {name} ({desig})"
        desc = "\n".join(x for x in [f"HR ({actor.get('name') or hr_id}) added {name} ({eid}) as {desig}" + (f" at {branch}" if branch else "") + (f", starting {joiner['start_date_ddmm']}" if joiner and joiner.get("start_date_ddmm") else "") + ".",
                                     f"Role profile: {profile.get('name')} — no hardware; set up the access below and hand the details over sealed.", "", *[f"• {s}" for s in steps], "", "Raised automatically when the employee record was created."] if x is not None)
        store_id = branch if branch and await db.branches.find_one({"branch_id": branch}, {"_id": 1}) else "HO"
        res = await create_ticket(TicketCreate(title=title[:160], description=desc, category="it_hardware", type_code="ITH014", store_id=store_id, for_employee={"employee_id": eid}), created_by=hr_id)
        t = res["ticket"]
        routing = await db.ticket_routing_settings.find_one({"category": "it_hardware"}, {"_id": 0}) or {}
        from routes.ticket_type_route import level_1_person   # pt.639 — several Level 1 people share the new tickets
        l1 = await level_1_person(routing, t)
        now = datetime.now()
        upd = {"tags": ["setup", "software", "joiner"], "setup_checklist": await build_checklist("software", {"new_joiner": joiner or {}}, {"employee_id": eid, "designation": desig, "role": role}),
               "joiner": {"employee_id": eid, "name": name, "designation": desig, "profile": profile.get("name")}}
        if t.get("status") in ("pending_approval", "open"):
            upd.update({"status": "assigned" if l1.get("employee_id") else "open", "pending_approval_by": None, "pending_approval_by_name": None, "approved_at": now, "approved_by": "system"})
            if l1.get("employee_id"):
                upd.update({"assigned_to": l1["employee_id"], "assigned_to_name": l1.get("employee_name") or "", "assigned_at": now, "assigned_by": "system", "escalation_level": 1})
        await db.tickets.update_one({"ticket_id": t["ticket_id"]}, {"$set": upd})
        t.update(upd)
        if t.get("assigned_to"):
            from routes.ticket_escalation import notify_assigned
            await notify_assigned(t, t["assigned_to"], approved_by_name="HR (new joiner)")
        out["ticket"] = {"ticket_id": t["ticket_id"], "ticket_number": t.get("ticket_number"), "assigned_to_name": t.get("assigned_to_name")}
        log["ticket_id"] = t["ticket_id"]
        lead = f"IT setup ticket {t['ticket_id']} was raised for {name} ({desig}) — {len(steps)} access step{'s' if len(steps) != 1 else ''}" + (f", with {t['assigned_to_name']}" if t.get("assigned_to_name") else "") + ". No hardware in this role's kit."
        try:
            await create_notification(title=f"🧰 IT setup raised · {t['ticket_id']} · {name}", message=lead, notification_type="joiner_setup_raised", recipient_employee_id=hr_id, reference_type="ticket", reference_id=t["ticket_id"])
        except Exception as e:  # noqa: BLE001
            logger.warning("[joiner] HR note failed: %s", e)
    await db.proc_joiner_log.insert_one({**log, "outcome": "raised", "profile": profile.get("name")})
    return out


def _ddmm_from_any(v) -> Optional[str]:
    """HR stores dates in several shapes — return DD/MM/YYYY for clean_joiner, or None."""
    s = str(v or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19] if "T" in s else s[:10], fmt).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return None
