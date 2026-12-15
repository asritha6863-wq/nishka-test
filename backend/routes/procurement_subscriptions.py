"""pt.645 — Subscriptions: an app / service paid regularly is not a supplier and not a one-off purchase. It is listed once
(what it is, the company it is paid to, the cost, the bill day) and its bill is raised for approval every month — by
itself on the bill day, or with one tap after a reminder (chosen per subscription). The bill is an ordinary Bill request under
the real seller, in the name of the person responsible, and takes the normal approval steps.
pt.646 — billed monthly, every 3 months or yearly (a renewal reminder a week before for the last two); what each subscription
cost month by month; the seller's invoice forwarded by e-mail joins the bill (routes/procurement_subscription_mail.py)."""
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import db
from helpers import proc_fx as fx
from helpers import supplier_same as same

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/procurement", tags=["procurement-subscriptions"])
COLL = "proc_subscriptions"
UAE = timedelta(hours=4)
DEAD = ("cancelled", "rejected")
MODES = {"auto": "Raised by itself", "tap": "One tap"}
FREQ = {"monthly": 1, "quarterly": 3, "yearly": 12}   # months from one bill to the next
FREQ_LABEL = {"monthly": "Monthly", "quarterly": "Every 3 months", "yearly": "Yearly"}
PER = {"monthly": "a month", "quarterly": "every 3 months", "yearly": "a year"}
ON_INVOICE = {"wait": "kept until the bill is raised", "raise": "raises the bill straight away"}   # the seller's invoice arrives by e-mail before the bill exists
RENEWAL_DAYS = 7   # quarterly / yearly: the person responsible is reminded this many days before the bill day
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SYSTEM = {"employee_id": "system", "name": "Nishka One"}
LOCK_SECONDS = 120


class SubIn(BaseModel):
    name: str
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = ""
    amount_incl_vat: float = Field(gt=0)
    vat_amount: Optional[float] = None
    currency: Optional[str] = "AED"
    category_id: Optional[str] = None
    branch: Optional[str] = None
    for_department: Optional[str] = ""
    bill_day: int = Field(ge=1, le=28)
    mode: str = "tap"
    frequency: Optional[str] = None
    on_invoice: Optional[str] = None
    first_month: Optional[str] = None
    owner_id: Optional[str] = None
    paid_by: Optional[str] = ""
    notes: Optional[str] = ""


class StateIn(BaseModel):
    action: str   # pause · resume · end · reopen


class RunIn(BaseModel):
    dry_run: Optional[bool] = False
    sub_ids: Optional[List[str]] = None   # only these (the test suites never touch a real subscription)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> date:
    return (datetime.now(timezone.utc) + UAE).date()


def _month(d: date) -> str:
    return d.strftime("%Y-%m")


def _idx(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:7]) - 1


def _ym(i: int) -> str:
    return f"{i // 12}-{i % 12 + 1:02d}"


def _after(month: str) -> str:
    return _ym(_idx(month) + 1)


def _label(month: str) -> str:
    return datetime.strptime(month + "-01", "%Y-%m-%d").strftime("%B %Y")


def _freq(sub: dict) -> str:
    return sub.get("frequency") if sub.get("frequency") in FREQ else "monthly"


def _step(sub: dict) -> int:
    return FREQ[_freq(sub)]


def _bill_month(sub: dict, month: str) -> bool:
    """Is `month` one of this subscription's bill months — every month, every 3rd or every 12th counted from its first bill?"""
    d = _idx(month) - _idx(sub["first_month"])
    return d >= 0 and d % _step(sub) == 0


def _next_bill_month(sub: dict, month: str) -> str:
    """The first bill month on or after `month`."""
    d, step = _idx(month) - _idx(sub["first_month"]), _step(sub)
    return sub["first_month"] if d <= 0 else _ym(_idx(sub["first_month"]) + -(-d // step) * step)


def _period(sub: dict, month: str) -> str:
    """What the bill of `month` pays for: 'December 2026' · 'Dec 2026 – Feb 2027' · 'Dec 2026 – Nov 2027'."""
    if _step(sub) == 1:
        return _label(month)
    short = lambda m: datetime.strptime(m + "-01", "%Y-%m-%d").strftime("%b %Y")   # noqa: E731
    return f"{short(month)} – {short(_ym(_idx(month) + _step(sub) - 1))}"


def _who(a: dict) -> dict:
    return {"employee_id": str(a.get("employee_id") or ""), "name": a.get("name") or a.get("display_name") or ""}


def _manage(caps: dict) -> bool:
    return bool(caps["admin"] or caps["procurement"] or caps["finance"])


def _mine(sub: dict, actor: dict) -> bool:
    eid = str(actor.get("employee_id") or "")
    return eid in (str((sub.get("owner") or {}).get("employee_id") or ""), str((sub.get("created_by") or {}).get("employee_id") or ""))


def _key(seller, category_id, branch) -> str:
    return f"{same.name_key(seller)}|{category_id or ''}|{str(branch or '').upper()}"


async def covered_keys() -> set:
    """Seller · category · store of every subscription still running — a bill ticked 'Repeats monthly' for the same thing is not reminded twice."""
    return {_key(s.get("supplier_name"), s.get("category_id"), s.get("branch")) async for s in
            db[COLL].find({"ended_at": None, "supplier_name": {"$nin": ["", None]}}, {"_id": 0, "supplier_name": 1, "category_id": 1, "branch": 1})}


async def _fields(body: SubIn, actor: dict, caps: dict, settings: dict, existing: Optional[dict] = None) -> dict:
    from routes import procurement_catalog as catalog
    old = existing or {}
    name = re.sub(r"\s+", " ", body.name or "").strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="What is the subscription? Type its name, e.g. Canva Pro")
    seller, seller_id = re.sub(r"\s+", " ", body.supplier_name or "").strip(), (body.supplier_id or "").strip() or None
    if seller_id:
        card = await db.proc_suppliers.find_one({"supplier_id": seller_id}, {"_id": 0, "name": 1, "is_active": 1})
        if not card or card.get("is_active") is False:
            raise HTTPException(status_code=400, detail="That supplier card is switched off — pick another or type the company's name")
        same.require_real_name(card["name"], card=True)
        seller = card["name"]
    elif seller:
        same.require_real_name(seller)   # 'Subscription' / 'Online' is not who it is paid to
        hit = await same.same_company(name=seller, sure_only=True)
        if hit and hit["active"]:
            seller_id, seller = hit["supplier_id"], hit["name"]
    cur = str(body.currency or "AED").strip().upper()
    if cur not in fx.BILL_CURRENCIES:
        raise HTTPException(status_code=400, detail="Subscriptions are billed in AED, USD or INR")
    cats = await catalog.list_categories()
    cid = (body.category_id or old.get("category_id") or "services").strip().lower()
    cat = next((c for c in cats if c["category_id"] == cid), None)
    if not cat:
        raise HTTPException(status_code=400, detail="Unknown category")
    branch = str(body.branch or old.get("branch") or settings.get("ho_branch") or "HO").strip().upper()
    if not caps["all_branches"]:
        allowed = {str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b}
        if branch not in allowed:
            raise HTTPException(status_code=403, detail=f"You can only add subscriptions for your own store ({', '.join(sorted(allowed)) or 'none'})")
    if body.mode not in MODES:
        raise HTTPException(status_code=400, detail="Choose how the bill is raised: by itself, or with one tap")
    freq = body.frequency or old.get("frequency") or "monthly"
    if freq not in FREQ:
        raise HTTPException(status_code=400, detail="Choose how often it is billed: monthly, every 3 months or yearly")
    on_invoice = body.on_invoice or old.get("on_invoice") or "wait"
    if on_invoice not in ON_INVOICE:
        raise HTTPException(status_code=400, detail="Choose what a forwarded invoice does: wait for the bill, or raise it")
    today = _today()
    first = (body.first_month or old.get("first_month") or "").strip()
    if not first:
        first = _month(today) if today.day <= body.bill_day else _after(_month(today))
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", first):
        raise HTTPException(status_code=400, detail="The first bill month must look like 2026-12")
    me = str(actor.get("employee_id") or "")
    owner_id = str(body.owner_id or old.get("owner", {}).get("employee_id") or me)
    if owner_id != me and not _manage(caps) and owner_id != str(old.get("owner", {}).get("employee_id") or ""):
        raise HTTPException(status_code=403, detail="Only Procurement, Finance or an admin can put a subscription in someone else's name")
    owner = await db.users.find_one({"employee_id": owner_id, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1})
    if not owner:
        raise HTTPException(status_code=400, detail="The person responsible is not an active employee")
    from helpers.permissions import verify_permission
    if owner_id != me and not await verify_permission(owner_id, "procurement", "view"):   # they get the reminder and follow the bill
        raise HTTPException(status_code=400, detail=f"{owner.get('name') or owner_id} does not have Procurement in Nishka One — pick someone who does, or ask an admin to switch it on for them")
    vat = None if body.vat_amount is None else fx.r2(body.vat_amount)
    if vat is not None and not 0 <= vat < body.amount_incl_vat:
        raise HTTPException(status_code=400, detail="The VAT amount must be less than the amount")
    return {"name": name, "name_lc": name.lower(), "supplier_id": seller_id, "supplier_name": seller, "amount_incl_vat": fx.r2(body.amount_incl_vat), "vat_amount": vat, "currency": cur,
            "category_id": cid, "category_name": cat.get("name") or "", "branch": branch, "for_department": (body.for_department or "").strip().upper(), "bill_day": int(body.bill_day),
            "mode": body.mode, "frequency": freq, "on_invoice": on_invoice, "first_month": first, "owner": _who(owner), "paid_by": (body.paid_by or "").strip()[:120],
            "notes": (body.notes or "").strip()[:500]}


async def _twin(f: dict, exclude: Optional[str] = None) -> None:
    q = {"name_lc": f["name_lc"], "ended_at": None, "branch": f["branch"]}
    if exclude:
        q["sub_id"] = {"$ne": exclude}
    async for s in db[COLL].find(q, {"_id": 0, "number": 1, "supplier_name": 1, "name": 1}):
        if not f["supplier_name"] or not s.get("supplier_name") or same.name_key(s["supplier_name"]) == same.name_key(f["supplier_name"]):
            raise HTTPException(status_code=400, detail=f"“{s['name']}” is already on the Subscriptions list as {s['number']} — edit that one instead of adding it again")


def _view(sub: dict, bills: list, today: date, actor: dict, manage: bool, rates: dict, waiting: int = 0) -> dict:
    month, step = _month(today), _step(sub)
    bill_month = _bill_month(sub, month)   # a bill belongs to this calendar month
    this = [b for b in bills if b.get("sub_month") == month] if bill_month else []
    live = next((b for b in this if b["status"] not in DEAD), None)
    if sub.get("ended_at"):
        state = "ended"
    elif not sub.get("supplier_name"):
        state = "seller_missing"
    elif sub.get("is_active") is False:
        state = "paused"
    elif live:
        state = "raised"
    elif month < sub["first_month"]:
        state = "starts_later"
    elif not bill_month:
        state = "upcoming"
    elif this:
        state = "retry"
    else:
        state = "due" if today.day >= sub["bill_day"] else "upcoming"
    if month < sub["first_month"]:
        nxt = sub["first_month"]
    elif bill_month and not live and today.day <= sub["bill_day"]:
        nxt = month
    else:
        nxt = _next_bill_month(sub, _after(month))
    mine = manage or _mine(sub, actor)
    amount_aed = fx.to_aed(sub.get("amount_incl_vat"), sub.get("currency"), rates.get(sub.get("currency")))
    return {**{k: sub.get(k) for k in ("sub_id", "number", "name", "supplier_id", "supplier_name", "amount_incl_vat", "vat_amount", "currency", "category_id", "category_name", "branch",
                                       "for_department", "bill_day", "mode", "first_month", "owner", "paid_by", "notes", "created_at", "created_by", "ended_at")},
            "is_active": sub.get("is_active") is not False, "mode_label": MODES.get(sub.get("mode"), ""), "first_month_label": _label(sub["first_month"]),
            "frequency": _freq(sub), "frequency_label": FREQ_LABEL[_freq(sub)], "per": PER[_freq(sub)], "on_invoice": sub.get("on_invoice") or "wait", "invoices_waiting": waiting,
            "amount_aed": amount_aed, "monthly_aed": fx.r2(amount_aed / step), "state": state, "month_label": _label(month), "period_label": _period(sub, month if bill_month else nxt),
            "bill": live or (this[0] if this else None), "due_date": f"{month}-{sub['bill_day']:02d}", "next_date": f"{nxt}-{sub['bill_day']:02d}", "bills": bills[:6],
            "can_edit": mine, "can_raise": mine and (state in ("due", "retry") or (state == "upcoming" and bill_month))}


async def _bills(sub_ids: list) -> dict:
    out: dict = {}
    proj = {"_id": 0, "pr_id": 1, "number": 1, "status": 1, "sub_month": 1, "subscription_id": 1, "created_at": 1, "currency": 1, "bill.amount_incl_vat": 1}
    async for p in db.proc_requisitions.find({"subscription_id": {"$in": sub_ids}}, proj).sort("created_at", -1):
        out.setdefault(p["subscription_id"], []).append({"pr_id": p["pr_id"], "number": p.get("number"), "status": p.get("status"), "sub_month": p.get("sub_month"),
                                                         "month_label": _label(p["sub_month"]) if p.get("sub_month") else "", "amount": (p.get("bill") or {}).get("amount_incl_vat"),
                                                         "currency": p.get("currency") or "AED", "created_at": p.get("created_at")})
    return out


async def _waiting(sub_ids: list) -> dict:
    """How many forwarded invoices wait on each subscription for its next bill."""
    out: dict = {}
    async for f in db.proc_files.find({"subscription_id": {"$in": sub_ids}, "waiting_for_bill": True, "deleted": {"$ne": True}}, {"_id": 0, "subscription_id": 1}):
        out[f["subscription_id"]] = out.get(f["subscription_id"], 0) + 1
    return out


async def _one(sub_id: str, actor: dict, caps: dict) -> dict:
    sub = await db[COLL].find_one({"sub_id": sub_id}, {"_id": 0})
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found")
    if not (_manage(caps) or _mine(sub, actor)):
        raise HTTPException(status_code=403, detail="Only the person responsible, Procurement, Finance or an admin can change this subscription")
    return sub


async def _row(sub_id: str, actor: dict, caps: dict, settings: dict) -> dict:
    sub = await db[COLL].find_one({"sub_id": sub_id}, {"_id": 0})
    return _view(sub, (await _bills([sub_id])).get(sub_id, []), _today(), actor, _manage(caps), await fx.default_rates(settings), (await _waiting([sub_id])).get(sub_id, 0))


def _hist(by: dict, action: str, note: str = "") -> dict:
    return {"$push": {"history": {"$each": [{"at": _now(), "by": _who(by), "action": action, "note": note}], "$slice": -60}}}


def _terms(f: dict) -> str:
    return (f"{f['name']} · {f['supplier_name'] or 'seller not added yet'} · {fx.money(f['amount_incl_vat'], f['currency'])} {PER[_freq(f)]} · bill day {f['bill_day']} · "
            f"{MODES.get(f.get('mode'), 'one tap').lower()}")


# ─────────────────────────────── the list ───────────────────────────────
@router.get("/subscriptions")
async def list_subscriptions(request: Request, include_ended: bool = False):
    from routes.procurement import _ctx
    from routes.procurement_recurring import templates_for
    from routes.travel_hotel_inbox import _mailbox, configured
    actor, settings, caps = await _ctx(request)
    manage, eid = _manage(caps), str(actor.get("employee_id") or "")
    q: dict = {} if manage else {"$or": [{"owner.employee_id": eid}, {"created_by.employee_id": eid}]}
    if not include_ended:
        q["ended_at"] = None
    subs = await db[COLL].find(q, {"_id": 0}).sort("name_lc", 1).to_list(1000)
    ids = [s["sub_id"] for s in subs]
    bills, waiting, rates, today = await _bills(ids), await _waiting(ids), await fx.default_rates(settings), _today()
    rows = [_view(s, bills.get(s["sub_id"], []), today, actor, manage, rates, waiting.get(s["sub_id"], 0)) for s in subs]
    running = [r for r in rows if r["state"] not in ("ended", "paused")]
    monthly = fx.r2(sum(r["monthly_aed"] for r in running))
    repeating = [{k: t.get(k) for k in ("template_id", "number", "supplier_id", "supplier_name", "amount_incl_vat", "currency", "category_id", "category_name", "branch", "for_department", "description", "requested_by")}
                 for t in await templates_for(None if manage else eid)]
    return {"month": _month(today), "month_label": _label(_month(today)), "today": today.isoformat(), "subscriptions": rows, "can_manage_all": manage, "modes": MODES,
            "frequencies": FREQ_LABEL, "invoice_mailbox": (await _mailbox()) if configured() else "",
            "totals": {"running": len(running), "monthly_aed": monthly, "yearly_aed": fx.r2(monthly * 12), "due": sum(1 for r in rows if r["state"] in ("due", "retry")),
                       "seller_missing": sum(1 for r in rows if r["state"] == "seller_missing")},
            "repeating": repeating}


@router.get("/subscriptions/spend")
async def subscription_spend(request: Request, year: Optional[int] = None):
    """What each subscription cost, month by month: its bills that were not cancelled or rejected, in AED, in the month they were billed."""
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    eid, y = str(actor.get("employee_id") or ""), int(year or _today().year)
    q: dict = {} if _manage(caps) else {"$or": [{"owner.employee_id": eid}, {"created_by.employee_id": eid}]}
    subs = {s["sub_id"]: s async for s in db[COLL].find(q, {"_id": 0, "sub_id": 1, "number": 1, "name": 1, "supplier_name": 1, "frequency": 1, "ended_at": 1})}
    cells, years = {}, {_today().year}
    async for p in db.proc_requisitions.find({"subscription_id": {"$in": list(subs)}, "status": {"$nin": list(DEAD)}, "sub_month": {"$regex": r"^20\d\d-\d\d$"}},
                                             {"_id": 0, "subscription_id": 1, "sub_month": 1, "est_total": 1}):
        years.add(int(p["sub_month"][:4]))
        if int(p["sub_month"][:4]) == y:
            row = cells.setdefault(p["subscription_id"], [0.0] * 12)
            row[int(p["sub_month"][5:7]) - 1] += float(p.get("est_total") or 0)
    rows = [{"sub_id": sid, "number": subs[sid]["number"], "name": subs[sid]["name"], "supplier_name": subs[sid].get("supplier_name") or "", "frequency_label": FREQ_LABEL[_freq(subs[sid])],
             "ended": bool(subs[sid].get("ended_at")), "months": [fx.r2(v) for v in m], "total": fx.r2(sum(m))} for sid, m in cells.items()]
    rows.sort(key=lambda r: (-r["total"], r["name"].lower()))
    month_totals = [fx.r2(sum(r["months"][i] for r in rows)) for i in range(12)]
    return {"year": y, "years": sorted(years, reverse=True), "months": list(MONTHS), "rows": rows, "month_totals": month_totals, "total": fx.r2(sum(month_totals)),
            "note": "Bills raised and not cancelled or rejected — in AED incl. VAT, in the month they were billed"}


@router.post("/subscriptions")
async def add_subscription(body: SubIn, request: Request):
    from routes.procurement import _audit, _ctx, next_number
    actor, settings, caps = await _ctx(request)
    f = await _fields(body, actor, caps, settings)
    await _twin(f)
    doc = {"sub_id": str(uuid.uuid4()), "number": await next_number("SUB"), **f, "is_active": True, "ended_at": None, "reminded_months": [], "renewal_reminded": [], "raise_lock": None,
           "created_at": _now(), "created_by": _who(actor), "updated_at": _now(), "history": [{"at": _now(), "by": _who(actor), "action": "added", "note": _terms(f)}]}
    await db[COLL].insert_one(dict(doc))
    await _audit(actor, "subscription_added", "subscription", doc["sub_id"], doc["number"], _terms(f), f["branch"])
    return await _row(doc["sub_id"], actor, caps, settings)


@router.put("/subscriptions/{sub_id}")
async def edit_subscription(sub_id: str, body: SubIn, request: Request):
    from routes.procurement import _audit, _ctx
    actor, settings, caps = await _ctx(request)
    sub = await _one(sub_id, actor, caps)
    if sub.get("ended_at"):
        raise HTTPException(status_code=400, detail="This subscription has ended — re-open it first")
    f = await _fields(body, actor, caps, settings, existing=sub)
    await _twin(f, exclude=sub_id)
    was, now = _terms(sub), _terms(f)
    await db[COLL].update_one({"sub_id": sub_id}, {"$set": {**f, "updated_at": _now()}, **_hist(actor, "edited", now if now != was else "")})
    await _audit(actor, "subscription_edited", "subscription", sub_id, sub["number"], now, f["branch"])
    return await _row(sub_id, actor, caps, settings)


@router.post("/subscriptions/{sub_id}/state")
async def set_state(sub_id: str, body: StateIn, request: Request):
    from routes.procurement import _audit, _ctx
    actor, settings, caps = await _ctx(request)
    sub = await _one(sub_id, actor, caps)
    upd = {"pause": {"is_active": False}, "resume": {"is_active": True}, "end": {"ended_at": _now(), "ended_by": _who(actor)}, "reopen": {"ended_at": None, "ended_by": None}}.get(body.action)
    if upd is None:
        raise HTTPException(status_code=400, detail="Unknown action")
    if body.action == "reopen":
        await _twin(sub, exclude=sub_id)
    word = {"pause": "paused", "resume": "resumed", "end": "ended", "reopen": "re-opened"}[body.action]
    await db[COLL].update_one({"sub_id": sub_id}, {"$set": {**upd, "updated_at": _now()}, **_hist(actor, word)})
    await _audit(actor, f"subscription_{word.replace('-', '')}", "subscription", sub_id, sub["number"], sub["name"], sub.get("branch"))
    return await _row(sub_id, actor, caps, settings)


# ─────────────────────────────── the bill ───────────────────────────────
async def attach_files(pr: dict, files: list, by: dict, note: str) -> None:
    """Stored procurement files (proc_files rows) onto a subscription's bill, as its invoice."""
    from routes.procurement import _hist as pr_hist
    from routes.procurement_catalog import FILES, public_file
    await db[FILES].update_many({"file_id": {"$in": [f["file_id"] for f in files]}}, {"$set": {"pr_id": pr["pr_id"], "waiting_for_bill": False}})
    await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$push": {"attachments": {"$each": [{**public_file(f), "kind": "invoice"} for f in files]},
                                                                           "history": pr_hist(by, "attachment_added", note)}})


async def raise_bill(sub: dict, by: dict, settings: dict, how: str) -> dict:
    """The bill of this bill month → an ordinary Bill request, submitted into its approval chain in the name of the person
    responsible. One live bill a period: a second tap / a second worker is refused. how = auto · tap · invoice."""
    from routes.procurement import BillIn, RequisitionIn, _audit, create_pr, scoped_actor
    from routes.procurement_catalog import FILES
    month = _month(_today())
    label, sid, freq = _label(month), sub["sub_id"], _freq(sub)
    if sub.get("ended_at"):
        raise HTTPException(status_code=400, detail="This subscription has ended")
    if sub.get("is_active") is False:
        raise HTTPException(status_code=400, detail="This subscription is paused — resume it first")
    if not sub.get("supplier_name"):
        raise HTTPException(status_code=400, detail="Add the company this subscription is paid to first — a bill is never raised without the real seller")
    if month < sub["first_month"]:
        raise HTTPException(status_code=400, detail=f"This subscription starts in {_label(sub['first_month'])}")
    if not _bill_month(sub, month):
        raise HTTPException(status_code=400, detail=f"This subscription is billed {FREQ_LABEL[freq].lower()} — its next bill is in {_label(_next_bill_month(sub, month))}")
    stale = (datetime.now(timezone.utc) - timedelta(seconds=LOCK_SECONDS)).isoformat()
    got = await db[COLL].update_one({"sub_id": sid, "$or": [{"raise_lock": None}, {"raise_lock": {"$lt": stale}}]}, {"$set": {"raise_lock": _now()}})
    if not got.modified_count:
        raise HTTPException(status_code=409, detail=f"{label}'s bill is being raised right now — refresh in a moment")
    try:
        live = await db.proc_requisitions.find_one({"subscription_id": sid, "sub_month": month, "status": {"$nin": list(DEAD)}}, {"_id": 0, "number": 1})
        if live:
            raise HTTPException(status_code=409, detail=f"{label}'s bill is already raised — {live['number']}")
        u = await db.users.find_one({"employee_id": sub["owner"]["employee_id"], "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "is_admin": 1})
        if not u:
            raise HTTPException(status_code=400, detail=f"{sub['owner'].get('name') or 'The person responsible'} is no longer active — put the subscription in someone else's name")
        owner, _s, _c = await scoped_actor(dict(u))
        who = by.get("name") or by.get("employee_id")
        way = {"auto": "raised by itself on the bill day", "invoice": f"raised when {who} forwarded the seller's invoice by e-mail"}.get(how, f"raised with one tap by {who}")
        note = f"{label} bill of subscription {sub['number']} ({sub['name']}) — {way}"
        why = " · ".join(x for x in (f"{freq.capitalize()} subscription {sub['number']} — {sub['name']}", f"paid by {sub['paid_by']}" if sub.get("paid_by") else "",
                                     sub.get("notes") or "") if x)
        what = f"{sub['name']} — {label} subscription" if freq == "monthly" else f"{sub['name']} — {freq} subscription, {_period(sub, month)}"
        body = RequisitionIn(branch=sub["branch"], request_type="bill", category_id=sub["category_id"], for_department=sub.get("for_department") or "", justification=why[:600],
                             currency=sub["currency"], submit=True,
                             bill=BillIn(supplier_id=sub.get("supplier_id"), supplier_name=sub["supplier_name"], bill_no=f"{sub['number']}/{month}", bill_date=f"{month}-{sub['bill_day']:02d}",
                                         amount_incl_vat=sub["amount_incl_vat"], vat_amount=sub.get("vat_amount"), description=what))
        pr = await create_pr(body, owner, settings, by=by, note=note,
                             extra={"subscription_id": sid, "subscription_number": sub["number"], "subscription_name": sub["name"], "sub_month": month, "sub_raised": how})
        await db[COLL].update_one({"sub_id": sid}, {"$set": {"last_raised": {"month": month, "pr_id": pr["pr_id"], "number": pr["number"], "at": _now(), "how": how}},
                                                    **_hist(by, "bill_raised", f"{label} · {pr['number']} · {fx.money(sub['amount_incl_vat'], sub['currency'])} · {way}")})
        await _audit(by, "subscription_bill_raised", "subscription", sid, sub["number"], f"{sub['name']} · {label} · {pr['number']} · {way}", sub.get("branch"))
        kept = await db[FILES].find({"subscription_id": sid, "waiting_for_bill": True, "pr_id": None, "deleted": {"$ne": True}}, {"_id": 0}).to_list(20)
        if kept:   # the seller's invoice came by e-mail before this bill existed
            await attach_files(pr, kept, SYSTEM, f"Seller's invoice received by e-mail before this bill was raised: {', '.join(f['name'] for f in kept)}")
    finally:
        await db[COLL].update_one({"sub_id": sid}, {"$set": {"raise_lock": None}})
    if str(by.get("employee_id") or "") != sub["owner"]["employee_id"]:
        from routes import procurement_alerts as alerts
        alerts.kick(_tell_owner(sub, settings, month, pr=pr, way=way))
    return pr


def _page_link() -> str:
    from routes import procurement_alerts as alerts
    return f"{alerts._base_url()}/api/portal?page=procurement&route=/subscriptions"


async def _tell_owner(sub: dict, settings: dict, month: str, pr: Optional[dict] = None, way: str = "", renewal: Optional[date] = None) -> list:
    """The person responsible hears: the bill was raised for them (pr) · it renews in a week (renewal) · it is due and waits for
    their tap / for the seller's name."""
    from routes import procurement_alerts as alerts
    people = await alerts._contacts({"employee_id": sub["owner"]["employee_id"]}, active_only=False)
    if not people:
        return []
    amount, label, first = alerts._money(sub["amount_incl_vat"], sub.get("currency")), _label(month), alerts._first(sub["owner"].get("name"))
    facts = [("Subscription", f"{sub['name']} ({sub['number']})"), ("Paid to", sub.get("supplier_name") or "— not added yet —"), ("Billed", f"{FREQ_LABEL[_freq(sub)]} · {amount}"),
             ("Bill day", str(sub["bill_day"])), ("Store", sub.get("branch") or "—")]
    if pr:
        kind, link = "subscription_raised", alerts.pr_link(pr["pr_id"])
        head = f"Subscription bill raised · {sub['name']}"
        wa = f"🔁 {head} · {sub['supplier_name']} · {amount} | {label}: {pr['number']} was {way} and is with the approvers. Attach the invoice or correct the amount here: {link}"
        lead = f"Hi {first}, {label}'s bill for {sub['name']} ({pr['number']}) was {way} and is now with the approvers. Open it to attach the invoice or correct the amount."
        cta, ref = "Open the bill", None
    elif renewal:
        kind, link, on = "subscription_renewal", _page_link(), renewal.strftime("%d/%m/%Y")
        days = (renewal - _today()).days
        then = ("add the company it is paid to before then, or no bill is raised" if not sub.get("supplier_name") else
                "its bill is raised by itself on that day" if sub.get("mode") == "auto" else "you raise its bill with one tap on that day")
        head = f"Subscription renews in {days} day{'' if days == 1 else 's'} · {sub['name']}"
        wa = (f"🔁 {head} · {sub.get('supplier_name') or 'seller not added yet'} · {amount} {PER[_freq(sub)]} | Renews on {on} for {_period(sub, month)} — {then}. "
              f"No longer needed? Pause or end it before then: {link}")
        lead = (f"Hi {first}, {sub['name']} renews on {on} for {_period(sub, month)} — {then}. If it is no longer needed, pause or end it on the Subscriptions page before that day.")
        facts.insert(3, ("Renews on", on))
        cta, ref = "Open Subscriptions", ("procurement", "subscriptions")
    elif not sub.get("supplier_name"):
        kind, link = "subscription_due", _page_link()
        head = f"Subscription needs its seller · {sub['name']}"
        wa = f"🔁 {head} · {amount} | {label}'s bill cannot be raised: the company it is paid to is not on the subscription yet. Add it here: {link}"
        lead = f"Hi {first}, {label}'s bill for {sub['name']} cannot be raised — the company it is paid to has not been added yet. Add the seller and its bills start."
        cta, ref = "Add the seller", ("procurement", "subscriptions")
    else:
        kind, link = "subscription_due", _page_link()
        head = f"Subscription bill due · {sub['name']}"
        wa = f"🔁 {head} · {sub['supplier_name']} · {amount} | {label}'s bill is due (bill day {sub['bill_day']}). Raise it with one tap: {link}"
        lead = f"Hi {first}, {label}'s bill for {sub['name']} is due. One tap on the Subscriptions page raises it for approval with everything filled in."
        cta, ref = f"Raise {label}'s bill", ("procurement", "subscriptions")
    target = pr or {"pr_id": sub["sub_id"], "number": sub["number"], "branch": sub.get("branch"), "status": "subscription", "requested_by": sub["owner"]}
    return await alerts._dispatch(kind=kind, pr=target, people=people, wa_text=wa, subject=f"[Nishka One] {head}", html=alerts._html(head, lead, facts, cta, link, "#0F6E9E"), settings=settings,
                                  notif_title=head[:80], notif_type="procurement", stage="subscription", ref=ref)


@router.post("/subscriptions/{sub_id}/raise")
async def raise_now(sub_id: str, request: Request):
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    sub = await _one(sub_id, actor, caps)
    pr = await raise_bill(sub, by=actor, settings=settings, how="tap")
    return {"pr_id": pr["pr_id"], "number": pr["number"], "status": pr["status"], "subscription": await _row(sub_id, actor, caps, settings)}


# ─────────────────────────────── the daily check (hourly loop, 08:00–20:00 UAE) ───────────────────────────────
async def run_subscriptions(dry_run: bool = False, only: Optional[List[str]] = None, today: Optional[date] = None) -> dict:
    """Every running subscription. Quarterly / yearly: one renewal reminder a week before the bill day. Bill day reached in a
    bill month with no bill yet: 'by itself' ones are raised, the others get one reminder (so does one whose seller is still
    missing). A bill that was rejected / cancelled is never raised again by itself — that is a person's decision, on the page.
    `today` is for the dry run only (the bill itself is always raised for the real month)."""
    from routes.procurement import get_settings
    today, settings, results = today or _today(), await get_settings(), []
    month = _month(today)
    q: dict = {"ended_at": None, "is_active": {"$ne": False}}
    if only is not None:
        q["sub_id"] = {"$in": only}
    async for sub in db[COLL].find(q, {"_id": 0}):
        base = {"sub_id": sub["sub_id"], "number": sub["number"], "name": sub["name"], "mode": sub.get("mode")}
        try:
            for m in ((month, _after(month)) if _step(sub) > 1 else ()):   # the renewal a week ahead
                on = date(int(m[:4]), int(m[5:7]), sub["bill_day"])
                if not _bill_month(sub, m) or not 1 <= (on - today).days <= RENEWAL_DAYS or m in (sub.get("renewal_reminded") or []):
                    continue
                if dry_run:
                    results.append({**base, "would_remind_renewal": on.isoformat()})
                    continue
                got = await db[COLL].update_one({"sub_id": sub["sub_id"], "renewal_reminded": {"$ne": m}}, {"$addToSet": {"renewal_reminded": m}})
                if got.modified_count:   # another worker has not sent it
                    results.append({**base, "renewal_reminded": on.isoformat(), "sent": await _tell_owner(sub, settings, m, renewal=on)})
            if not (_bill_month(sub, month) and sub["bill_day"] <= today.day):
                continue
            if await db.proc_requisitions.find_one({"subscription_id": sub["sub_id"], "sub_month": month}, {"_id": 1}):
                continue
            if sub.get("mode") == "auto" and sub.get("supplier_name"):
                if dry_run:
                    results.append({**base, "would_raise": True})
                    continue
                pr = await raise_bill(sub, by=SYSTEM, settings=settings, how="auto")
                results.append({**base, "raised": pr["number"]})
                continue
            if month in (sub.get("reminded_months") or []):
                continue
            if dry_run:
                results.append({**base, "would_remind": sub["owner"]})
                continue
            got = await db[COLL].update_one({"sub_id": sub["sub_id"], "reminded_months": {"$ne": month}}, {"$addToSet": {"reminded_months": month}})
            if got.modified_count:   # another worker has not sent it
                results.append({**base, "reminded": await _tell_owner(sub, settings, month)})
        except HTTPException as e:
            results.append({**base, "skipped": e.detail})
        except Exception as e:  # noqa: BLE001 — one odd subscription never stops the rest
            logger.warning("[proc-subscriptions] %s skipped: %s", sub.get("number"), e)
            results.append({**base, "skipped": str(e)})
    return {"month": month, "today": today.isoformat(), "dry_run": dry_run, "raised": sum(1 for r in results if r.get("raised")), "reminded": sum(1 for r in results if "reminded" in r),
            "renewals": sum(1 for r in results if "renewal_reminded" in r), "results": results}


@router.post("/subscriptions/run-now")
async def run_now(body: RunIn, request: Request):
    from routes.procurement import _ctx
    actor, settings, caps = await _ctx(request)
    if not _manage(caps):
        raise HTTPException(status_code=403, detail="Only Procurement, Finance or an admin can run the subscription check")
    return await run_subscriptions(dry_run=bool(body.dry_run), only=body.sub_ids)
