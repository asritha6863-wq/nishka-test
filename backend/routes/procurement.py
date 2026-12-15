# ruff: noqa: E501
"""ERP Procurement module (pt.273).

Standalone procurement workflow — Requisition → approvals → Purchase Order →
GRN → Supplier Invoice (3-way match) → Inventory — sharing Nishka One's JWT
sessions. All collections are prefixed `proc_`.

Approval chain (Settings, editable): requester → Procurement review →
Finance HOD approval → COO approval only when est_total > coo_threshold.
"""
from helpers.resp_cache import cached, memo  # pt.571
import asyncio
from fastapi import APIRouter, HTTPException, Request, Query
from fastapi.responses import JSONResponse, Response, PlainTextResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, date, timedelta
import os
import re
import uuid
import json

from database import db
from helpers.session_auth import current_actor, actor_rank
from helpers.org import ACTIVE_FILTER  # pt.305 — line-manager lookup
import logging
logger = logging.getLogger(__name__)
from routes import procurement_alerts as alerts  # pt.276 — approval notifications + aging
from routes import procurement_catalog as catalog  # pt.283 — categories, catalogue chips, attachments
from routes import procurement_budget as budget  # pt.285 — monthly budgets per category + over-budget check
from routes import procurement_setup as setup  # pt.316 — IT setup tickets raised from approved IT purchases
from routes import procurement_po_docs as po_docs  # pt.343 — logo on the PDF, signature readiness, e-mail PO to supplier
from helpers import proc_fx as fx  # pt.544 — AED / USD / INR requests → quotes → POs → invoices → payments
from helpers import import_po  # pt.553 — jewellery import POs (own PDF layout)
from helpers import bank_check  # pt.556 — bank on a bill vs the supplier card
from helpers import supplier_same  # pt.643 — one company, one supplier card; 'Subscription' is not a supplier
from routes import procurement_pages as page_rules  # pt.564 — page access per job / per person
from routes.procurement_import_dash import can_see as import_dash_ok, jewellery_owner_cats as import_dash_cats  # pt.556

router = APIRouter(prefix="/api/procurement", tags=["Procurement"])

SETTINGS_KEY = "main"
PO_TERMS_DEFAULT = [  # pt.342 — printed under "Payment terms & other remarks" on the PO PDF (editable in Settings)
    "Goods once sold are not returnable or refundable unless covered under the return policy.",
    "Warranty is provided by the respective manufacturer/service provider. The seller is not responsible for warranty claims.",
    "All disputes are subject to the jurisdiction of the United Arab Emirates.",
    "Payments must be made on or before the due date.",
]
DEFAULT_SETTINGS = {
    "key": SETTINGS_KEY,
    "procurement_ids": [],
    "quote_scanner_ids": [],  # pt.441 — may scan quotations → purchase request (normal approvals), no PO powers
    "finance_ids": [],
    "pay_approver_ids": ["107"],  # pt.517 — approves every supplier payment request (Finance head Tharique)
    "payer_ids": ["081"],  # pt.517 — pays an approved request and records the bank reference (Accounts, Bimal)
    "late_pay_ids": ["007"],  # pt.568 — every working morning while any supplier payment waits 5+ working days
    "unasked_digest_ids": ["107", "007", "081"],  # pt.567 — Monday 'issued POs, nobody asked for payment' (Tharique, Javeed, Bimal)
    "pay_fyi_ids": [],  # pt.566 — told the moment a payment is asked ([] = everyone in FINANCE & ACCOUNTS)
    "budget_ids": [],
    "operations_ids": [],
    "coo_threshold": 50000.0,
    # pt.630 — owner 09/12/2026: the Budget Controller is asked only for a request ABOVE this amount (AED incl. VAT) that also takes
    # the month over its budget; up to it, or within budget, the step is skipped (0 = no amount limit: only 'within budget' skips it)
    "budget_free_upto": 50000.0,
    "vat_pct": 5.0,
    "currency": "AED",
    "price_tolerance_pct": 2.0,
    "company_name": "Nishka Jewellery LLC",
    "company_address": "#227, Al Garhoud Business Center, (Al Majid Property LLC), Al Garhoud, Dubai, Post Box No: 125659",
    "company_trn": "104111705000003",
    "company_trade_licence": "1155846",   # pt.553 — printed with the TRN on POs, statements and goods receipts
    "import_buyer": dict(import_po.BUYER_DEFAULT),
    "own_requests_only_ids": [],
    "bank_alert_emails": ["nishkaone@nishkajewellery.com"],   # pt.556 — e-mailed when a bill's bank differs from the supplier card   # pt.555 — people who see only the requests / POs they raised (no category / department view), e.g. Fathima   # pt.554 — Buyer / importer block of the import PO (address, contact, phone, e-mail)
    "company_phone": "",  # pt.342 — PO PDF Delivery-to / Invoice-to blocks (pt.350: company landline from Settings — never a personal mobile)
    "po_valid_days": 30,
    "po_terms": None,  # None → PO_TERMS_DEFAULT
    # pt.276 — notifications + aging
    "notify_whatsapp": True,
    "notify_email": True,
    "aging_enabled": True,
    "aging_working_days": 2.0,
    "aging_cc_ids": ["007"],  # pt.328 — copied on reminder #3+
    # pt.277 — PO delivery reminders (T-N due + overdue nudge)
    "delivery_reminders_enabled": True,
    "delivery_lead_days": 2,
    # pt.436 — supplier confirmation chase (WhatsApp + e-mail re-send every 2 working days) · proof of delivery to the supplier
    "ack_chase_mode": "three",       # once | three | forever
    "ack_chase_whatsapp": True,
    "ack_chase_email": True,
    "grn_proof_to_supplier": True,
    # pt.280 — Monday overstock digest (WhatsApp + in-app) to the named recipients
    "overstock_digest_enabled": True,
    "digest_ids": ["114"],
    "digest_top_n": 5,
    "digest_hour_uae": 10,
    # pt.283 — request types: who issues from the HO store, which store IS the HO store, bill chain
    "issue_ids": [],
    "ho_branch": "HO",
    "bills_skip_operations": False,
    # pt.307 — order of the money stages after Budget: Operations→Finance (default) or Finance→Operations
    "stage_order": "budget_operations_finance",
    # pt.313 — chain per user spec: HOD → Technical validation (per-category validators) → Category Head → Budget → Operations
    #   → Managing Director above md_threshold → Approved. Purchases skip the separate Finance approval unless enabled;
    #   HO requests skip the Store Head (HOD covers the need); admins see only their own steps in the inbox.
    "md_ids": ["002"],
    "md_threshold": 25000.0,
    "senior_approval_paused": True,   # pt.591 — owner 24/11/2026: thresholds stay saved, but nothing goes to the MD / Chairman; Javeed gives the final approval
    "final_approver_id": "007",
    # pt.561 — the Chairman / MD sign + approve POs only above md_threshold (0 = never: requests skip the MD step and POs skip them)
    "senior_signer_ids": ["001", "002"],
    "purchase_finance_stage": False,
    "skip_store_head_ho": True,
    "admin_inbox_own_only": True,
    # pt.316 — an approved IT & Electronics purchase opens a Helpdesk setup ticket for IT (user IDs / device setup)
    "auto_setup_tickets": True,
    # pt.532 — department-wise visibility: who follows EVERY request of a category (on top of the people named on it).
    # IT → Shanbacker + Mansur · Product (gold / diamond stock, packaging & display) → Vibin, Jeby, Dinesh. 007 + Finance see all.
    "request_viewers": {"it": ["113", "019"], "gold_stock": ["006", "114", "058"], "diamond_stock": ["006", "114", "058"],
                        "packaging": ["006", "114", "058"], "jewellery": ["006", "114", "058"]},
    # pt.544 — procurement's own USD / INR rates (None → the Travel module's rates); each request freezes its own copy
    "fx_per_aed": None,
    "payment_conditions": None,  # None → proc_fx.PAYMENT_CONDITIONS_DEFAULT (quick picks on the request form)
    # pt.545 — add / edit suppliers only (no PO or quote powers): Jeby, Sinan, Sujosh. The Procurement team can always.
    "supplier_editor_ids": ["114", "016", "033"],
    # pt.545 — may set a back-dated PO date on a draft PO (supplier asks for it): Vibin, Javeed (007), Tharique. SuperAdmins always.
    "po_date_editor_ids": ["006", "007", "107"],
    # pt.549 — how far back a PO may be dated (applies to everyone); only SuperAdmin / 007 change it.
    # "created": counted from the day the PO was created · "today": counted from today
    "po_backdate_max_days": 10,
    "po_backdate_from": "created",
}
STAGE_ORDERS = ("budget_operations_finance", "budget_finance_operations")
COO_ROLES = {"coo", "chairman", "md"}
# pt.277 — approval chain (user spec): Requester → Store Head → Budget Controller → Operations Head → Finance → Procurement raises the PO.
# pt.283 — per-PR chain (`pr["stages"]`) built at submit time by request type + category:
#   purchase : Store Head → [Category Head] → Budget → Operations → Finance → approved → PO
#   bill     : Store Head → [Category Head] → Budget → [Operations] → Finance → approved → invoice_created (lands in Invoices)
#   issue    : Store Head → [Category Head] → HO store issues (pending_issue) → issued
# pt.305 — "pending_line_manager": the requester's own manager / HOD approves the NEED first (plain employees only;
#   skipped when the requester is management or when that manager IS the Store Head of the request's store).
PR_STAGES = ("pending_line_manager", "pending_store_head", "pending_cluster_head", "pending_tech_validation", "pending_category_head", "pending_budget", "pending_operations", "pending_finance", "pending_md", "pending_chairman", "pending_issue")
# pt.313 — the request keeps moving in the SAME record after approval: PO → goods → invoice → bill cleared → closed
POST_APPROVAL = ("approved", "po_created", "goods_received", "invoice_submitted", "bill_cleared")
PO_PHASE = (*POST_APPROVAL, "invoice_created", "closed")  # pt.532 — from final approval on (the PO team's part)
DEFAULT_PURCHASE_STAGES = ("pending_store_head", "pending_budget", "pending_operations", "pending_finance")
REQUEST_TYPES = ("purchase", "issue", "bill")
TYPE_LABELS = {"purchase": "Purchase", "issue": "Issue from HO store", "bill": "Bill / expense approval"}
LEGACY_STAGE_MAP = {"pending_procurement": "pending_store_head", "pending_coo": "pending_operations"}
STAGE_LABELS = {"pending_line_manager": "Line Manager / HOD approval", "pending_store_head": "Store Head approval", "pending_cluster_head": "Cluster Head approval", "pending_tech_validation": "Technical validation", "pending_category_head": "Category Head approval", "pending_budget": "Budget Controller approval",
                "pending_operations": "Operations Head approval", "pending_finance": "Finance approval", "pending_md": "Managing Director approval", "pending_chairman": "Chairman approval (over department budget)", "pending_issue": "HO store issue",
                "pending_procurement": "Procurement review", "pending_coo": "COO approval"}
PR_OPEN = ("draft", *PR_STAGES, *POST_APPROVAL, "invoice_created", "issued")
DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _r2(v) -> float:
    try:
        return round(float(v or 0), 2)
    except Exception:
        return 0.0


def _who(actor: dict) -> dict:
    return {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or actor.get("display_name") or ""}


@memo("proc", 10)   # pt.571 — read on almost every procurement call; any procurement write clears it
async def get_settings() -> dict:
    doc = await db.proc_settings.find_one({"key": SETTINGS_KEY}, {"_id": 0})
    merged = dict(DEFAULT_SETTINGS)
    if doc:
        merged.update({k: v for k, v in doc.items() if v is not None})
    return merged


async def next_number(prefix: str) -> str:
    year = datetime.now(timezone.utc).year
    key = f"{prefix}-{year}"
    doc = await db.proc_counters.find_one_and_update(
        {"key": key}, {"$inc": {"seq": 1}}, upsert=True, return_document=True
    )
    return f"{prefix}-{year}-{int(doc['seq']):04d}"


def _money_stages(request_type: str, settings: dict, est_total: float = 0.0) -> list:
    """pt.307/313 — Budget, then Operations (and Finance when enabled for the type) in the configured order,
    then the Managing Director when the total is above md_threshold."""
    skip_ops = request_type == "bill" and settings.get("bills_skip_operations")
    with_finance = request_type != "purchase" or bool(settings.get("purchase_finance_stage"))
    if skip_ops:
        tail = ["pending_finance"]
    elif not with_finance:
        tail = ["pending_operations"]
    else:
        tail = ["pending_finance", "pending_operations"] if settings.get("stage_order") == "budget_finance_operations" else ["pending_operations", "pending_finance"]
    md_ids = [str(x) for x in (settings.get("md_ids") or []) if str(x)]
    threshold = _r2(settings.get("md_threshold") or 0)
    if md_ids and threshold > 0 and _r2(est_total) > threshold and not settings.get("senior_approval_paused"):   # pt.591 — paused: no MD step at any amount
        tail.append("pending_md")
    return ["pending_budget"] + tail


def _type_stages(request_type: str, settings: dict, with_category: bool, with_line_manager: bool = False, with_validation: bool = False, est_total: float = 0.0) -> list:
    """Nominal stage list for a request type (Store Head presence is decided per branch at submit)."""
    st = (["pending_line_manager"] if with_line_manager else []) + ["pending_store_head", "pending_cluster_head"]
    if with_validation:
        st.append("pending_tech_validation")
    if with_category:
        st.append("pending_category_head")
    if request_type == "issue":
        return st + ["pending_issue"]
    return st + _money_stages(request_type, settings, est_total)


def _caps(actor: dict, settings: dict) -> dict:
    """Capabilities of the signed-in user inside the procurement portal."""
    eid = str(actor.get("employee_id") or "")
    role = (actor.get("role") or "employee").lower()
    dept = (actor.get("department") or "").upper()
    admin = actor_rank(actor) >= 1000
    coo = admin or role in COO_ROLES
    proc_ids, fin_ids = settings.get("procurement_ids") or [], settings.get("finance_ids") or []
    budget_ids, ops_ids = settings.get("budget_ids") or [], settings.get("operations_ids") or []
    procurement = admin or eid in proc_ids or "PROCUREMENT" in dept or "PURCHAS" in dept or (not proc_ids and role in COO_ROLES)
    quote_scanner = procurement or eid in [str(x) for x in (settings.get("quote_scanner_ids") or [])]  # pt.441
    supplier_editor = procurement or eid in [str(x) for x in (settings.get("supplier_editor_ids") or [])]  # pt.545
    po_date_editor = admin or eid in [str(x) for x in (settings.get("po_date_editor_ids") or [])]  # pt.545
    finance = admin or eid in fin_ids or (role == "hod" and ("FINANCE" in dept or "ACCOUNT" in dept)) or (not fin_ids and role in COO_ROLES)
    # pt.532 — with no Budget list the step falls back to the Operations approver(s) (as the alerts do), never to every COO
    budget_fallback = (eid in ops_ids) if ops_ids else role in COO_ROLES
    budget = admin or eid in budget_ids or (not budget_ids and budget_fallback)
    operations = admin or eid in ops_ids or (not ops_ids and role in COO_ROLES)
    issuer = admin or procurement or role == "hr" or eid in [str(x) for x in (settings.get("issue_ids") or [])]
    md_ids = [str(x) for x in (settings.get("md_ids") or [])]
    md = admin or eid in md_ids or (not md_ids and role == "md")
    manager = role in ("manager", "director", "cluster_director", "zonal_director", "hod", "hr") or coo
    # pt.313 — what this person holds in their OWN right (no admin override) — drives the inbox for admins
    own = {"finance": eid in fin_ids or (role == "hod" and ("FINANCE" in dept or "ACCOUNT" in dept)) or (not fin_ids and role in COO_ROLES),
           "procurement": eid in proc_ids or "PROCUREMENT" in dept or "PURCHAS" in dept or (not proc_ids and role in COO_ROLES),
           "budget": eid in budget_ids or (not budget_ids and budget_fallback), "operations": eid in ops_ids or (not ops_ids and role in COO_ROLES),
           "md": eid in md_ids or (not md_ids and role == "md"), "issuer": role == "hr" or eid in [str(x) for x in (settings.get("issue_ids") or [])]}
    own["issuer"] = own["issuer"] or own["procurement"]
    own["quote_scanner"] = own["procurement"] or eid in [str(x) for x in (settings.get("quote_scanner_ids") or [])]
    # pt.532 — only 007 / SuperAdmins and the Finance team see every request; everyone else (COOs, Chairman, MD, the procurement
    # team, category heads) sees department-wise: their own / named requests, the categories they head / check / raise POs for,
    # the departments they head and — for the procurement team — the categories nobody owns.
    fin_dept = "FINANCE" in dept or "ACCOUNT" in dept
    # pt.555 — a payer OUTSIDE Finance (e.g. Fathima, Marketing) is not the Finance team: no 'see every request', pays her own categories only
    fin_team = eid in fin_ids or eid in [str(x) for x in (settings.get("pay_approver_ids") or [])] or (fin_dept and eid in [str(x) for x in (settings.get("payer_ids") or [])]) \
        or (fin_dept and (eid in proc_ids or role in ("hod", "director")))
    payer = admin or finance or eid in [str(x) for x in (settings.get("payer_ids") or fin_ids or [])]   # pt.552 — pays every supplier payment (POs, invoices, bills)
    return {
        "admin": admin, "coo": coo, "finance": finance, "procurement": procurement, "budget": budget, "operations": operations, "issuer": issuer, "md": md,
        "quote_scanner": quote_scanner, "supplier_editor": supplier_editor, "po_date_editor": po_date_editor, "payer": payer,
        "store_head": bool(actor.get("headed_branches")),
        "manager": manager, "requester": True, "own": own, "inbox_own_only": bool(settings.get("admin_inbox_own_only", True)),
        "all_branches": admin or finance or procurement or budget or operations or payer or role in ("cluster_director", "zonal_director", "hr"),
        "sees_all": admin or fin_team,
        "pay_limited": bool(payer and not (admin or finance or fin_team or procurement)),   # pt.555
    }


async def _ctx(request: Request, watcher_of: Optional[str] = None) -> tuple:
    actor = dict(current_actor(request) or {})
    if not actor:
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    # pt.400 — the Permission Center decides who has Procurement (role matrix → built-in team rules → per-user override /
    # lock). A revoked user gets 403 here, so even an older app build hides the "My requisitions" card and every screen.
    # pt.427 — exception: someone @mentioned on a request (a watcher) may read and comment on THAT request only.
    from helpers.permissions import verify_permission as _rbac_ok
    if not await _rbac_ok(str(actor.get("employee_id") or ""), "procurement", "view"):
        is_watcher = bool(watcher_of) and await db.proc_requisitions.count_documents({"pr_id": watcher_of, "watchers": str(actor.get("employee_id") or "")}) > 0
        # pt.557 — the e-mail / WhatsApp decide link is bound to (request, stage, approver) — it works without the Procurement tile
        via_link = (getattr(getattr(request, "state", None), "auth_claims", None) or {}).get("via") == "quick_decide"
        if not (is_watcher or via_link):
            raise HTTPException(status_code=403, detail="Procurement is not enabled for you — ask your admin (Permission Center → Employee Overrides)")
        actor["_watcher_only"] = is_watcher
    return await scoped_actor(actor)


async def scoped_actor(actor: dict) -> tuple:
    """(actor + org fields + headed / assigned stores, settings, caps) — also used by the WhatsApp assistant (pt.530)."""
    # the session cache keeps a slim user projection — pull the org fields this module scopes on
    # Store scope = explicit assigned_branches ∪ every ACTIVE branch this person manages or directs
    # (Branch Management → manager_id / director_id) — e.g. 018 runs MUSAFFAH + SILVER-MUSSAFAH. pt.573 — the three reads run together.
    eid = actor.get("employee_id")
    extra, heads_rows, settings = await asyncio.gather(
        db.users.find_one({"employee_id": eid}, {"_id": 0, "branch_id": 1, "assigned_branches": 1, "department": 1, "display_name": 1}),
        db.branches.find({"$or": [{"manager_id": eid}, {"director_id": eid}], "status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1, "name": 1}).to_list(None),
        get_settings())
    actor.update({k: v for k, v in (extra or {}).items() if v is not None})
    managed = [b.get("branch_id") or b.get("name") for b in heads_rows]
    actor["headed_branches"] = list(dict.fromkeys(str(b).upper() for b in managed if b))
    actor["assigned_branches"] = list(dict.fromkeys(str(b).upper() for b in list(actor.get("assigned_branches") or []) + managed if b))
    caps = _caps(actor, settings)
    if not caps["sees_all"]:
        actor["_vis"] = await _dept_vis(actor, caps, settings)
    return actor, settings, caps


async def _dept_vis(actor: dict, caps: dict, settings: dict) -> dict:
    """pt.532 — department-wise visibility: categories this person heads / checks / raises POs for or follows (Settings
    request_viewers), departments they head and, for the procurement team, the categories nobody owns — only once approved
    (they raise those POs)."""
    from helpers.org import build_department_head_map
    eid = str(actor.get("employee_id") or "")
    viewers = settings.get("request_viewers") or {}
    if eid in [str(x) for x in (settings.get("own_requests_only_ids") or [])]:   # pt.555 — own requests / POs only (+ the ones they must approve)
        return {"cats": [], "depts": [], "unowned": [], "md": bool(caps["own"]["md"]), "grouped": sorted(viewers), "own_only": True}
    cats, unowned = [], []
    async for c in db.proc_categories.find({}, {"_id": 0, "category_id": 1, "owner_ids": 1, "validator_ids": 1, "po_issuer_ids": 1}):
        people = {str(x) for k in ("owner_ids", "validator_ids", "po_issuer_ids") for x in (c.get(k) or [])}
        people |= {str(x) for x in viewers.get(c["category_id"]) or []}
        if eid in people:
            cats.append(c["category_id"])
        elif not (c.get("owner_ids") or c.get("po_issuer_ids") or viewers.get(c["category_id"])):
            unowned.append(c["category_id"])
    depts = [d for d, h in ((await build_department_head_map()) or {}).items() if str(h) == eid]
    return {"cats": cats, "depts": sorted({v for d in depts for v in (d, d.upper())}), "unowned": unowned if caps["own"]["procurement"] else [], "md": bool(caps["own"]["md"]),
            "grouped": sorted(viewers)}  # IT / Product requests: dept & store heads see them only when named on the request


def _can_act(pr: dict, caps: dict, actor: dict, heads: dict, own: bool = False) -> bool:
    """Can this actor decide the PR at its CURRENT stage? Store Head is per-branch
    (Branch Management director → manager, never the requester); the rest are caps.
    own=True ignores the admin override and answers 'is this step really theirs?'."""
    st = pr.get("status")
    if st not in PR_STAGES:
        return False
    if caps["admin"] and not own:
        return True
    c = caps["own"] if own else caps
    eid = str(actor.get("employee_id"))
    if st == "pending_line_manager":
        return eid in [str(x) for x in (pr.get("line_manager_ids") or [])]
    if st == "pending_store_head":
        return eid in alerts.store_head_ids(pr, heads)
    if st == "pending_cluster_head":
        return eid in [str(x) for x in (pr.get("cluster_head_ids") or [])]
    if st == "pending_tech_validation":
        return eid in [str(x) for x in (pr.get("tech_validator_ids") or [])]
    if st == "pending_category_head":
        return eid in [str(x) for x in (pr.get("category_owner_ids") or [])]
    if st == "pending_issue":
        return c["issuer"] or eid in [str(x) for x in (pr.get("issuer_ids") or [])]
    if st == "pending_chairman":   # over the department budget: the Chairman (the Admin only "on behalf", above)
        return str(actor.get("role") or "").strip().lower() == "chairman"
    if st == "pending_budget" and pr.get("budget_approver_ids"):  # pt.499 — the requester's department head only
        return eid in [str(x) for x in pr["budget_approver_ids"]]
    return bool({"pending_budget": c["budget"], "pending_operations": c["operations"], "pending_finance": c["finance"], "pending_md": c["md"]}.get(st))


def _inbox_filter(caps: dict, actor: dict) -> Optional[dict]:
    """Mongo filter for PRs that MAY be waiting on this actor (refine with _can_act).
    pt.313 — admins see only the steps that are really theirs (Settings admin_inbox_own_only); the override
    'Approve on behalf' stays available on the request itself."""
    if caps["admin"] and not caps.get("inbox_own_only", True):
        return {"status": {"$in": list(PR_STAGES)}}
    c = caps["own"] if caps["admin"] else caps
    eid = str(actor.get("employee_id") or "")
    ors = []
    stages = [s for s, ok in (("pending_budget", c["budget"]), ("pending_operations", c["operations"]), ("pending_finance", c["finance"]), ("pending_md", c["md"]), ("pending_issue", c["issuer"])) if ok]
    if stages:
        ors.append({"status": {"$in": stages}})
    if actor.get("headed_branches"):
        ors.append({"status": "pending_store_head", "branch": {"$in": list(actor["headed_branches"])}})
    ors.append({"status": "pending_line_manager", "line_manager_ids": eid})
    ors.append({"status": "pending_cluster_head", "cluster_head_ids": eid})
    ors.append({"status": "pending_tech_validation", "tech_validator_ids": eid})
    ors.append({"status": "pending_category_head", "category_owner_ids": eid})
    ors.append({"status": "pending_issue", "issuer_ids": eid})
    ors.append({"status": "pending_budget", "budget_approver_ids": eid})  # pt.499
    if str(actor.get("role") or "").strip().lower() == "chairman":
        ors.append({"status": "pending_chairman"})   # over the department budget
    return {"$or": ors} if ors else None


def _can_source(pr: dict, caps: dict, actor: dict) -> bool:
    """pt.305 — who may record quotations / raise the PO for a request: the procurement team, the request's
    Category Head(s) (e.g. the IT head for IT & Electronics) or — pt.320 — the category's named PO owners."""
    eid = str(actor.get("employee_id"))
    return bool(caps["procurement"] or eid in [str(x) for x in (pr.get("category_owner_ids") or [])] or eid in [str(x) for x in (pr.get("po_issuer_ids") or [])])


async def po_handler_ids(pr: dict, settings: Optional[dict] = None) -> list:
    """Who is expected to raise the PO for this request: the category's PO owners (else the Procurement team) and its Category Head(s)."""
    people = await alerts.po_team(pr, settings or await get_settings())
    return list(dict.fromkeys([str(p["employee_id"]) for p in people if p.get("employee_id")] + [str(x) for x in (pr.get("category_owner_ids") or []) if str(x)]))


def quote_variance(pr: dict, q: dict) -> Optional[dict]:
    """A quotation against the amount the chain approved (AED, incl. VAT). A higher quotation is allowed — the difference is shown."""
    approved = pr.get("approved_est_total")
    if approved is None:
        return None
    approved = _r2(approved)
    q_aed = _r2(q.get("total_aed") if q.get("total_aed") is not None else fx.to_aed(q.get("total"), q.get("currency"), q.get("fx_per_aed")))
    diff = _r2(q_aed - approved)
    pct = round(diff / approved * 100, 1) if approved else None
    state = "over" if diff > 1.0 else "under" if diff < -1.0 else "same"
    how = f"AED {abs(diff):,.2f}" + (f" ({abs(pct):g}%)" if pct is not None else "")
    text = {"over": f"{how} above the approved AED {approved:,.2f}", "under": f"{how} below the approved AED {approved:,.2f}", "same": f"Same as the approved AED {approved:,.2f}"}[state]
    return {"approved": approved, "quote_aed": q_aed, "diff": diff, "pct": pct, "state": state, "text": text}


async def _po_category_ids(eid: str) -> list:
    """pt.320 — categories whose 'raises the PO' list names this person."""
    return [c["category_id"] async for c in db.proc_categories.find({"po_issuer_ids": eid}, {"_id": 0, "category_id": 1})]


async def _po_scope(eid: str, caps: dict) -> dict:
    """Approved requests THIS person should convert into a PO: admins / procurement see every category that has no named PO owner
    (plus the ones naming them); Category Heads and named PO owners see their own categories only."""
    mine = await _po_category_ids(eid)
    if caps["admin"]:
        return {"status": "approved"}
    if caps["procurement"]:
        named = [c["category_id"] async for c in db.proc_categories.find({"po_issuer_ids.0": {"$exists": True}}, {"_id": 0, "category_id": 1}) if c["category_id"] not in mine]
        return {"status": "approved", "category_id": {"$nin": named}} if named else {"status": "approved"}
    return {"status": "approved", "$or": [{"category_owner_ids": eid}, {"category_id": {"$in": mine}}]}


async def _line_manager_ids(requester_id: str) -> list:
    """pt.305 — the requester's Line Manager / HOD (manager_id → hod_id → director_id; active, not the requester).
    [] for management (manager / director / HOD / HR / COO) — they don't approve their own need."""
    u = await db.users.find_one({"employee_id": str(requester_id)}, {"_id": 0, "role": 1, "manager_id": 1, "hod_id": 1, "director_id": 1, "department": 1})
    if not u:
        return []
    role = (u.get("role") or "employee").lower()
    if role in ("manager", "director", "cluster_director", "zonal_director", "hod", "hr", "superadmin") or role in COO_ROLES:
        return []
    for key in ("manager_id", "hod_id", "director_id"):
        mid = str(u.get(key) or "").strip()
        if mid and mid != str(requester_id) and await db.users.find_one({"employee_id": mid, **ACTIVE_FILTER}, {"_id": 1}):
            return [mid]
    # pt.306 — no manager on the record → the Department Head rule (e.g. Marketing staff → Nithin Das)
    from helpers.org import get_department_head
    head = await get_department_head(u.get("department") or "")
    return [str(head)] if head and str(head) != str(requester_id) else []


async def _cluster_head_ids(pr: dict, heads: dict, settings: dict) -> list:
    """Store requests: the Store Head's own manager (e.g. Shinoj → Sameer) approves after him, before the Operations Head. None at HO."""
    if str(pr.get("branch") or "").upper() == str(settings.get("ho_branch") or "HO").upper():
        return []
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    base = (alerts.store_head_ids(pr, heads) or [None])[0] or (requester if alerts.store_head_self_raised(pr, heads) else None)
    if not base:
        return []
    mid = str(((await db.users.find_one({"employee_id": base}, {"_id": 0, "manager_id": 1})) or {}).get("manager_id") or "").strip()
    ops = {str(x) for x in (settings.get("operations_ids") or [])}
    m = await db.users.find_one({"employee_id": mid, **ACTIVE_FILTER}, {"_id": 0, "role": 1}) if mid and mid not in ({base, requester} | ops) else None
    if not m or (not ops and (m.get("role") or "").lower() in COO_ROLES):
        return []
    return [mid]


async def _sync_linked_ticket(pr: dict, event: str, actor: dict, note: str = "") -> None:
    """pt.305 — mirror the request's progress onto the Helpdesk ticket it was raised from
    (ticket.linked_pr + activity row; delivered → ticket closed; rejected/cancelled → back to IT)."""
    await setup.mirror(pr, event, actor, note)  # pt.316 — setup tickets raised FROM this request follow it too
    tid = pr.get("ticket_id")
    if not tid:
        return
    t = await db.tickets.find_one({"ticket_id": tid}, {"_id": 0, "ticket_id": 1, "created_by": 1, "ticket_number": 1, "assigned_to": 1, "for_employee": 1, "store_id": 1, "store_name": 1, "type_name": 1, "title": 1, "priority": 1, "purchase_gate": 1})
    if not t:
        return
    now = datetime.now(timezone.utc)
    label = _pr_status_label(pr)
    if event == "delivered":
        label = f"Delivered — {pr.get('po_number') or 'PO'} received"
    elif event == "ready":
        label = "Delivered — collect it from IT"
    elif event == "handed_back":
        label = "Handed back to IT"
    elif event == "goods_received":
        label = f"Goods received — {pr.get('po_number') or 'PO'}"
    elif event == "invoice_submitted":
        label = f"Invoice {((pr.get('supplier_invoice') or {}).get('no') or '')} with Accounts".replace("  ", " ")
    elif event in ("bill_cleared", "closed"):
        label = "Bill cleared by Accounts — closed"
    needs_po = pr.get("status") == "approved" and not pr.get("po_id") and (pr.get("request_type") or "purchase") == "purchase"   # approved, waiting for its PO → shown as work to do to the PO handler
    upd = {"linked_pr": {"pr_id": pr["pr_id"], "number": pr["number"], "status": pr["status"], "status_label": label, "est_total": _r2(pr.get("est_total")),
                         "po_number": pr.get("po_number"), "note": (note or "").strip() if event in ("handed_back", "rejected", "cancelled") else "", "updated_at": _now(),
                         "needs_po": needs_po, "po_handler_ids": await po_handler_ids(pr) if needs_po else []}, "updated_at": now}
    if event == "delivered":
        upd.update({"status": "closed", "closed_at": now, "resolved_at": now, "resolved_by": str(actor.get("employee_id") or ""),
                    "resolution_notes": f"Purchased via {pr['number']} / {pr.get('po_number') or 'PO'} — delivered"})
    elif event == "ready":  # pt.308 — asset in IT stock: requester collects, confirms receipt in My Assets, then the ticket closes
        upd.update({"status": "ready_for_collection", "ready_at": now})
    elif event in ("rejected", "cancelled", "handed_back"):
        upd["status"] = "assigned" if t.get("assigned_to") else "approved"  # back to IT (assignable when nobody holds it)
        if (t.get("purchase_gate") or {}).get("approved"):   # pt.650 — a Supply Chain purchase stays with Procurement: the person who has it raises the request again
            upd["status"] = "pending_procurement"
    elif event == "created":
        upd["status"] = "pending_procurement"
    await db.tickets.update_one({"ticket_id": tid}, {"$set": upd})
    await db.ticket_activity.insert_one({
        "log_id": str(uuid.uuid4()), "ticket_id": tid, "action": f"procurement_{event}", "old_value": "", "new_value": pr.get("status"),
        "performed_by": str(actor.get("employee_id") or ""), "performed_by_name": actor.get("name") or actor.get("display_name") or "",
        "details": f"{pr['number']}: {label}" + (f' — "{note.strip()}"' if (note or "").strip() else ""), "created_at": now})
    if event == "handed_back" and (note or "").strip():
        # the reason lands on the ticket as a comment the requester can read
        await db.ticket_comments.insert_one({"comment_id": str(uuid.uuid4()), "ticket_id": tid, "comment": f"Handed back from Procurement ({pr['number']}): {note.strip()}",
                                             "comment_type": "procurement", "created_by": str(actor.get("employee_id") or ""), "created_by_name": actor.get("name") or actor.get("display_name") or "",
                                             "created_by_role": "procurement", "is_internal": False, "attachments": [], "created_at": now})
    from helpers.notifications import create_notification
    if event in ("ready", "delivered"):  # pt.336 — arrival is a big moment: WhatsApp to the requester (+ in-app to the person it is for)
        try:
            from routes.ticket_escalation import tracker
            item = ((pr.get("lines") or [{}])[0].get("description") or "item").split("—")[0].strip()
            await tracker(t, f"📦 Your {item.lower()} has arrived · {t.get('ticket_number')}",
                          (f"Collect it from IT ({pr.get('branch') or 'HO'}) and tap Received under My Assets — that closes the request." if event == "ready"
                           else f"{pr['number']} / {pr.get('po_number') or 'PO'} was delivered — IT will hand it over to you."), "ticket_procurement", whatsapp=True)
        except Exception as _e:  # noqa: BLE001
            logger.warning(f"[procurement] arrival tracker failed: {_e}")
        return
    recipients = [t.get("created_by")] if event != "created" else []
    if event == "handed_back" and t.get("assigned_to"):
        recipients.append(t["assigned_to"])
    for rid in dict.fromkeys(r for r in recipients if r):
        try:
            item = ((pr.get("lines") or [{}])[0].get("description") or "item").split("—")[0].strip()
            msg = (f"Your {item} has arrived — collect it from IT ({pr.get('branch') or 'HO'}) and confirm receipt under My Assets." if event == "ready"
                   else f"{pr['number']} ({pr.get('category_name') or 'purchase'}) — {label}" + (f': "{note.strip()}"' if (note or "").strip() else ""))
            await create_notification(
                title=f"{t.get('ticket_number') or 'Your request'} · {label}", message=msg,
                notification_type="ticket_procurement", recipient_employee_id=rid, reference_type="ticket", reference_id=tid)
        except Exception as _e:  # noqa: BLE001
            logger.warning(f"[procurement] ticket notification failed: {_e}")


def _branch_filter(actor: dict, caps: dict, extra: Optional[dict] = None) -> dict:
    q = dict(extra or {})
    if not caps["all_branches"]:
        branches = [b for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b]
        q["branch"] = {"$in": [str(b).upper() for b in branches]} if branches else "__none__"
    return q


PR_PEOPLE_KEYS = ("line_manager_ids", "category_owner_ids", "tech_validator_ids", "budget_approver_ids", "issuer_ids", "watchers")


async def _visible_scope(actor: dict, caps: dict) -> Optional[dict]:
    """pt.514 — which requests a person sees (owner: "requester, his approvers and the PO team"). None = all — pt.532: only
    007 / SuperAdmins and the Finance team. Everyone else: requests they raised / are for / approved / are named on, the categories
    they head / check / raise POs for, the departments they head, every request of a store they head, the MD's own step and — for
    the procurement team — the categories nobody owns (an IT laptop stays with IT, Shanbacker, 007 and Finance)."""
    if caps["sees_all"]:
        return None
    eid = str(actor.get("employee_id") or "")
    ors = [{"requested_by.employee_id": eid}, {"created_by.employee_id": eid}, {"for_employee.employee_id": eid}, {"approvals.by.employee_id": eid}]
    ors += [{k: eid} for k in PR_PEOPLE_KEYS]
    v = actor.get("_vis") or {}
    cats = list(dict.fromkeys([*(v.get("cats") or []), *([] if v.get("own_only") else await _po_category_ids(eid))]))
    if cats:
        ors.append({"category_id": {"$in": cats}})
    other = {"category_id": {"$nin": v.get("grouped") or []}}
    if v.get("depts"):
        ors += [{**other, "department": {"$in": v["depts"]}}, {**other, "for_department": {"$in": v["depts"]}}]
    if v.get("unowned"):  # pt.532 — procurement team: unowned categories only from approval on (they raise the PO)
        ors.append({"category_id": {"$in": [*v["unowned"], None, ""]}, "status": {"$in": list(PO_PHASE)}})
    if v.get("md"):
        ors.append({"stages": "pending_md"})
    if str(actor.get("role") or "").strip().lower() == "chairman":
        ors.append({"stages": "pending_chairman"})   # over the department budget
    if actor.get("headed_branches") and not v.get("own_only"):
        ors.append({**other, "branch": {"$in": list(actor["headed_branches"])}})
    if caps["issuer"]:
        ors.append({"request_type": "issue"})
    return {"$or": ors}


def _sees_pr(pr: dict, actor: dict, caps: dict, po_issuers: list, cats: Optional[list] = None) -> bool:
    if caps["sees_all"]:
        return True
    eid = str(actor.get("employee_id") or "")
    v = actor.get("_vis") or {}
    cat = pr.get("category_id") or ""
    other = cat not in (v.get("grouped") or [])
    if cat in (v.get("cats") or []) or (v.get("unowned") and (not cat or cat in v["unowned"]) and pr.get("status") in PO_PHASE) \
            or (other and v.get("depts") and (pr.get("department") in v["depts"] or pr.get("for_department") in v["depts"])) or (v.get("md") and "pending_md" in (pr.get("stages") or [])) \
            or (str(actor.get("role") or "").strip().lower() == "chairman" and "pending_chairman" in (pr.get("stages") or [])):   # over the department budget
        return True
    named = {str(x) for k in PR_PEOPLE_KEYS for x in (pr.get(k) or [])} | {str(x) for x in po_issuers}
    who = {str((pr.get(k) or {}).get("employee_id") or "") for k in ("requested_by", "created_by", "for_employee")}
    who |= {str((a.get("by") or {}).get("employee_id") or "") for a in pr.get("approvals") or []}
    return bool(eid in named or eid in who or (other and str(pr.get("branch") or "").upper() in set(actor.get("headed_branches") or []))
                or (caps["issuer"] and pr.get("request_type") == "issue") or (cats and pr.get("category_id") in cats))


PAY_PHASE = ("po_created", "goods_received", "invoice_submitted", "invoice_created", "bill_cleared", "closed")


async def pay_scope(actor: dict, caps: dict) -> Optional[dict]:
    """pt.555 — a supplier payer outside Finance (e.g. Fathima, Marketing) pays only the POs and bills of the categories she heads / raises
    POs for (else her department's requests). None = every payment (Finance, procurement, admins)."""
    if not caps.get("pay_limited"):
        return None
    eid = str(actor.get("employee_id") or "")
    cats = [c["category_id"] async for c in db.proc_categories.find({"$or": [{k: eid} for k in ("owner_ids", "po_issuer_ids", "validator_ids")]}, {"_id": 0, "category_id": 1})]
    pr_ids = await db.proc_requisitions.distinct("pr_id", {"category_id": {"$in": cats}} if cats else {"for_department": (actor.get("department") or "—").upper()})
    po_ids = await db.proc_purchase_orders.distinct("po_id", {"pr_id": {"$in": pr_ids}})
    return {"cats": cats, "pr_ids": pr_ids, "po_ids": po_ids}


def in_pay_scope(ps: Optional[dict], po_id: Optional[str] = None, pr_id: Optional[str] = None) -> bool:
    return ps is None or (po_id in ps["po_ids"] if po_id else False) or (pr_id in ps["pr_ids"] if pr_id else False)


async def can_manage_po(po: dict, actor: dict, caps: dict) -> bool:
    """pt.514 — who edits / issues / e-mails a PO: procurement & admins, the person who raised it or its request, and the
    category's named PO owners (e.g. Sinan for Packaging & Display)."""
    eid = str(actor.get("employee_id") or "")
    if caps["procurement"] or caps["admin"] or eid in {str((po.get(k) or {}).get("employee_id") or "") for k in ("created_by", "requested_by")}:
        return True
    pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1}) or {}
    return eid in await alerts.po_issuer_ids_for(pr.get("category_id"))


async def _audit(actor: dict, action: str, entity_type: str, entity_id: str, number: str = "", note: str = "", branch: str = ""):
    await db.proc_audit.insert_one({
        "audit_id": str(uuid.uuid4()), "at": _now(), "by": _who(actor), "action": action,
        "entity_type": entity_type, "entity_id": entity_id, "number": number, "note": note or "", "branch": branch or "",
    })


def _hist(actor: dict, action: str, note: str = "", **extra) -> dict:
    return {"at": _now(), "by": _who(actor), "action": action, "note": note or "", **extra}


def _clean(doc):
    if isinstance(doc, list):
        return [_clean(d) for d in doc]
    if isinstance(doc, dict):
        doc.pop("_id", None)
    return doc


# ─────────────────────────────── models ───────────────────────────────
class SettingsUpdate(BaseModel):
    company_phone: Optional[str] = None  # pt.342
    po_valid_days: Optional[int] = None
    po_terms: Optional[List[str]] = None
    procurement_ids: Optional[List[str]] = None
    quote_scanner_ids: Optional[List[str]] = None  # pt.441
    supplier_editor_ids: Optional[List[str]] = None  # pt.545
    po_date_editor_ids: Optional[List[str]] = None  # pt.545
    po_backdate_max_days: Optional[int] = None  # pt.549 — SuperAdmin / 007 only
    po_backdate_from: Optional[str] = None
    finance_ids: Optional[List[str]] = None
    pay_approver_ids: Optional[List[str]] = None  # pt.517
    payer_ids: Optional[List[str]] = None  # pt.517
    pay_fyi_ids: Optional[List[str]] = None  # pt.566
    unasked_digest_ids: Optional[List[str]] = None  # pt.567
    late_pay_ids: Optional[List[str]] = None  # pt.568
    budget_ids: Optional[List[str]] = None
    operations_ids: Optional[List[str]] = None
    coo_threshold: Optional[float] = None
    budget_free_upto: Optional[float] = None   # pt.630
    vat_pct: Optional[float] = None
    price_tolerance_pct: Optional[float] = None
    company_name: Optional[str] = None
    company_address: Optional[str] = None
    company_trn: Optional[str] = None
    company_import_code: Optional[str] = None   # pt.552 — Nishka's Dubai Customs import code, printed on POs to suppliers outside the UAE
    company_trade_licence: Optional[str] = None   # pt.553
    import_buyer: Optional[Dict[str, str]] = None   # pt.554 — {address, contact, phone, email} on import POs
    own_requests_only_ids: Optional[List[str]] = None   # pt.555
    bank_alert_emails: Optional[List[str]] = None   # pt.556
    notify_whatsapp: Optional[bool] = None
    notify_email: Optional[bool] = None
    aging_enabled: Optional[bool] = None
    aging_working_days: Optional[float] = None
    aging_cc_ids: Optional[List[str]] = None  # pt.328
    delivery_reminders_enabled: Optional[bool] = None
    delivery_lead_days: Optional[int] = None
    ack_chase_mode: Optional[str] = None  # pt.436
    ack_chase_whatsapp: Optional[bool] = None
    ack_chase_email: Optional[bool] = None
    grn_proof_to_supplier: Optional[bool] = None
    overstock_digest_enabled: Optional[bool] = None
    digest_ids: Optional[List[str]] = None
    digest_top_n: Optional[int] = None
    digest_hour_uae: Optional[int] = None
    issue_ids: Optional[List[str]] = None
    ho_branch: Optional[str] = None
    bills_skip_operations: Optional[bool] = None
    recurring_reminders_enabled: Optional[bool] = None  # pt.285
    stage_order: Optional[str] = None  # pt.307
    md_ids: Optional[List[str]] = None  # pt.313
    md_threshold: Optional[float] = None
    senior_approval_paused: Optional[bool] = None   # pt.591
    final_approver_id: Optional[str] = None
    senior_signer_ids: Optional[List[str]] = None  # pt.561
    purchase_finance_stage: Optional[bool] = None
    skip_store_head_ho: Optional[bool] = None
    admin_inbox_own_only: Optional[bool] = None
    auto_setup_tickets: Optional[bool] = None  # pt.316
    request_viewers: Optional[Dict[str, List[str]]] = None  # pt.532 — {category_id: [employee ids]}
    fx_per_aed: Optional[Dict[str, float]] = None  # pt.544 — {USD} units per 1 AED
    payment_conditions: Optional[List[str]] = None  # pt.544


class SupplierIn(BaseModel):
    name: str
    contact_person: Optional[str] = ""
    phone: Optional[str] = ""
    whatsapp: Optional[str] = ""   # pt.598 — a PO is not issued without e-mail, mobile and WhatsApp
    email: Optional[str] = ""
    address: Optional[str] = ""
    address2: Optional[str] = ""  # pt.350 — second address line (area · city · country) printed under line 1 on the PO
    website: Optional[str] = ""  # pt.342 — printed on the PO
    trn: Optional[str] = ""   # tax number: UAE TRN (15 digits) · Indian GSTIN (15 characters) · other
    iec_code: Optional[str] = ""   # pt.552 — Indian exporter's IEC (10 letters / numbers), required for India; printed on the PO
    country: Optional[str] = ""   # pt.545 — UAE (local, AED) · India / Other (import, USD)
    pan: Optional[str] = ""   # pt.553 — import PO 'Supplier / exporter' block + bank table
    rcmc: Optional[str] = ""   # GJEPC registration-cum-membership certificate
    bank_beneficiary: Optional[str] = ""
    bank_name: Optional[str] = ""
    bank_account: Optional[str] = ""
    bank_swift: Optional[str] = ""
    bank_ifsc: Optional[str] = ""   # pt.555 — Indian bank IFSC + branch, UAE IBAN (read off a scanned bill)
    bank_branch: Optional[str] = ""
    bank_iban: Optional[str] = ""
    bank_intermediaries: Optional[List[Dict[str, str]]] = []   # [{bank, swift, routing, account}] — USD correspondent banks
    payment_terms: Optional[str] = "30 days"
    lead_time_days: Optional[int] = 7
    categories: Optional[List[str]] = []
    rating: Optional[int] = 0
    notes: Optional[str] = ""
    is_active: Optional[bool] = True


class ItemIn(BaseModel):
    name: str
    code: Optional[str] = ""
    category: Optional[str] = "General"
    unit: Optional[str] = "pcs"
    default_price: Optional[float] = 0
    reorder_level: Optional[float] = 0
    is_active: Optional[bool] = True


class PRLine(BaseModel):
    line_id: Optional[str] = None
    item_id: Optional[str] = None
    description: str
    brand: Optional[str] = ""   # pt.350 — brand asked for (printed in the PO "Brand name" column)
    model: Optional[str] = ""   # pt.350 — model number (printed under the item on the PO)
    qty: float = Field(gt=0)
    unit: Optional[str] = "pcs"
    est_unit_price: Optional[float] = 0
    # pt.544 — jewellery lines: weights in grams (gold / diamond stock only) · price for the WHOLE line instead of one piece
    gross_weight: Optional[float] = None
    net_weight: Optional[float] = None
    price_is_total: Optional[bool] = False
    line_total: Optional[float] = None
    ornament_type: Optional[str] = None   # pt.552 — gold / studded / silver / platinum / other on Diamond Ornaments requests
    ornament_other: Optional[str] = None   # pt.552 — the requester's words when the type is 'other'
    list_price: Optional[float] = Field(default=None, ge=0)   # pt.580 — supplier's price per unit BEFORE discount (est_unit_price is the net price)
    discount: Optional[float] = Field(default=None, ge=0)     # pt.580 — total discount on this line


def _line_discount(d: dict, label: str) -> None:
    """pt.580 — keep 'price × qty − discount = line amount' on a line; no discount → both fields cleared."""
    lp, disc = d.get("list_price"), d.get("discount")
    if lp is None or not disc or float(disc) <= 0:
        d["list_price"] = d["discount"] = None
        return
    lp, disc = round(float(lp), 4), _r2(disc)
    gross = _r2(lp * float(d["qty"]))
    if abs(gross - disc - float(d["est_total"])) > 0.05:
        raise HTTPException(status_code=400, detail=f"{label}: price {lp:,.2f} × {float(d['qty']):g} less discount {disc:,.2f} is {gross - disc:,.2f}, but the line amount is {float(d['est_total']):,.2f}")
    d["list_price"], d["discount"] = lp, disc


class BillIn(BaseModel):
    """pt.283 — a bill already received (advertising agency, courier, printer…) that needs approval before Finance pays it."""
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = ""
    bill_no: str
    bill_date: Optional[str] = None
    amount_incl_vat: float = Field(gt=0)
    vat_amount: Optional[float] = None
    description: Optional[str] = ""
    bank: Optional[Dict[str, str]] = None   # pt.556 — bank printed on the (scanned) bill: name, account, IFSC, IBAN, SWIFT, branch, beneficiary


class RequisitionIn(BaseModel):
    branch: str
    department: Optional[str] = ""
    needed_by: Optional[str] = None
    priority: Optional[str] = "normal"
    justification: Optional[str] = ""
    lines: List[PRLine] = []
    submit: Optional[bool] = False
    stock_review: Optional[dict] = None  # pt.279 — {category, turn, goal, avg_stock, proposal, unit, from, to} when raised from Stock Turn
    # pt.283 — what kind of request, which category (drives the Category Head step), for whom, bill details, attachments
    request_type: Optional[str] = "purchase"
    category_id: Optional[str] = None
    for_department: Optional[str] = ""
    bill: Optional[BillIn] = None
    attachment_ids: Optional[List[str]] = None
    recurring: Optional[str] = None  # pt.285 — "monthly" marks a bill that repeats every month (one-tap repeat + reminder on the 1st)
    new_joiner: Optional[dict] = None  # pt.329 — {employee_id?, name, designation, start_date?} when the request is a new-joiner kit
    for_employee: Optional[dict] = None  # pt.333 — {employee_id} the item is for (an existing colleague); pre-fills the IT setup ticket
    # pt.544 — purchase requests only: currency + the rate frozen on this request, VAT on / off, payment condition for the PO
    currency: Optional[str] = None
    fx_per_aed: Optional[float] = None
    vat_applies: Optional[bool] = None
    payment_condition: Optional[str] = None
    over_budget_reason: Optional[str] = None   # why a purchase over the department budget is needed (the Chairman reads it)
    company_seal: Optional[bool] = None   # pt.552 — stamp the company seal on the PO (default yes)
    supply_kind: Optional[str] = None     # pt.590 — purchases: "goods" or "service" (the requester picks it every time)


SUPPLY_KINDS = {"goods": "Goods", "service": "Service"}


def is_service(pr: Optional[dict]) -> bool:
    return (pr or {}).get("supply_kind") == "service"


class IssueIn(BaseModel):
    note: Optional[str] = ""
    post_stock: Optional[bool] = True


class HoldIn(BaseModel):
    branch: str
    category: str
    note: Optional[str] = ""
    until: Optional[str] = None  # pt.280 — YYYY-MM-DD; the hold lifts itself the day after


class ActionIn(BaseModel):
    note: Optional[str] = ""
    payment_due_date: Optional[str] = None   # pt.568 — asked when a PO is issued (YYYY-MM-DD)
    no_due_date: Optional[bool] = False      # pt.568 — the issuer deliberately skips it


class QuoteLine(BaseModel):
    line_id: str
    unit_price: Optional[float] = Field(default=0, ge=0)
    qty: Optional[float] = None
    line_total: Optional[float] = Field(default=None, ge=0)  # pt.544 — lines priced for the whole line
    list_price: Optional[float] = Field(default=None, ge=0)  # pt.580 — price before the supplier's discount (unit_price is net)
    discount: Optional[float] = Field(default=None, ge=0)


class QuotationIn(BaseModel):
    supplier_id: str
    quote_ref: Optional[str] = ""
    quote_date: Optional[str] = None
    valid_until: Optional[str] = None
    delivery_days: Optional[int] = None
    payment_terms: Optional[str] = ""
    notes: Optional[str] = ""
    lines: List[QuoteLine]


class ConvertIn(BaseModel):
    supplier_id: Optional[str] = None
    quote_id: Optional[str] = None
    expected_delivery: Optional[str] = None
    payment_terms: Optional[str] = None
    notes: Optional[str] = ""
    po_date: Optional[str] = None          # pt.548 — back-dated PO date picked on 'Create PO' (PO-date editors only)
    po_date_reason: Optional[str] = ""


class GRNLine(BaseModel):
    line_id: str
    received_qty: float = Field(ge=0)
    rejected_qty: Optional[float] = 0
    remarks: Optional[str] = ""


class GRNIn(BaseModel):
    delivery_note_no: Optional[str] = ""
    received_at: Optional[str] = None
    notes: Optional[str] = ""
    lines: List[GRNLine]
    file_id: Optional[str] = None  # pt.435 — the scanned delivery note (photo / PDF) behind this receipt
    allow_duplicate_note: bool = False  # pt.435 — confirm a second receipt against an already-received note number
    signature: Optional[dict] = None  # pt.436 — {strokes, width, height} from the signature pad (optional)
    signer_name: Optional[str] = ""
    send_proof: Optional[bool] = None  # pt.436 — send the signed note to the supplier (None → settings default)


class InvLine(BaseModel):
    line_id: str
    qty: float = Field(gt=0)
    unit_price: float = Field(ge=0)


class InvoiceIn(BaseModel):
    supplier_invoice_no: str
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    vat_amount: Optional[float] = None
    notes: Optional[str] = ""
    lines: List[InvLine]


class PayIn(BaseModel):
    payment_ref: Optional[str] = ""
    paid_at: Optional[str] = None
    note: Optional[str] = ""


class MovementIn(BaseModel):
    type: str  # IN | OUT | ADJUST | TRANSFER
    item_id: str
    branch: str
    to_branch: Optional[str] = None
    qty: float = Field(gt=0)
    unit_cost: Optional[float] = 0
    reason: Optional[str] = ""


# ─────────────────────────────── me / settings ───────────────────────────────
async def _it_head(eid: str) -> bool:
    from routes.ticket_setup import is_it_head
    return await is_it_head(eid)


def _board_ok(actor: dict, caps: dict, settings: dict) -> bool:
    from routes.procurement_payments_board import can_board
    return can_board(actor, caps, settings)


@router.get("/me")
async def me(request: Request):
    actor, settings, caps = await _ctx(request)
    return {
        "employee_id": actor.get("employee_id"), "name": actor.get("name"), "role": actor.get("role"),
        "branch_id": actor.get("branch_id"), "department": actor.get("department"),
        "assigned_branches": actor.get("assigned_branches") or [], "headed_branches": actor.get("headed_branches") or [], "caps": caps,
        # pt.318 — IT head(s) may open Settings just for the setup-checklist templates
        "can_edit_setup_templates": bool(caps["admin"] or await _it_head(str(actor.get("employee_id") or ""))),
        "can_payments_board": _board_ok(actor, caps, settings),  # pt.518 — Paid vs unpaid board
        "can_import_dash": import_dash_ok(caps, await import_dash_cats(str(actor.get("employee_id") or ""))),  # pt.556 — Import PO dashboard
        # pt.322 — categories whose PO this person raises → "Reorder stock" shortcut
        "po_categories": [{"category_id": c["category_id"], "name": c["name"], "color": c.get("color")} async for c in
                          db.proc_categories.find({"po_issuer_ids": str(actor.get("employee_id") or ""), "is_active": {"$ne": False}}, {"_id": 0, "category_id": 1, "name": 1, "color": 1})],
        "settings": {k: settings[k] for k in ("coo_threshold", "budget_free_upto", "vat_pct", "currency", "price_tolerance_pct", "aging_working_days", "ho_branch", "bills_skip_operations", "stage_order", "md_threshold", "purchase_finance_stage", "skip_store_head_ho", "admin_inbox_own_only", "auto_setup_tickets")},
        "chain": [{"key": s, "label": STAGE_LABELS[s]} for s in _type_stages("purchase", settings, with_category=False)],
        # pt.283/313 — chain preview per request type (optional steps appear only when the category has a validator / owner, the total is above the MD threshold…)
        "chains": {t: [{"key": s, "label": STAGE_LABELS[s], "optional": s in ("pending_category_head", "pending_line_manager", "pending_tech_validation", "pending_md", "pending_store_head", "pending_cluster_head", "pending_budget")} for s in _type_stages(t, settings, with_category=True, with_line_manager=True, with_validation=True, est_total=(_r2(settings.get("md_threshold")) or 0) + 1)] for t in REQUEST_TYPES},
        "request_types": [{"key": t, "label": TYPE_LABELS[t]} for t in REQUEST_TYPES],
        # pt.305 — who approves MY need first (empty for management)
        "line_manager": await _line_manager_people(str(actor.get("employee_id") or "")),
        "po_date_limit": po_date_limit(settings),   # pt.549 — 'Create PO' back-date picker
        "can_back_date_report": can_back_date_report(actor, caps),   # pt.550 — SuperAdmin, 007, Finance, PO-date editors
        "can_edit_backdate_limit": backdate_limit_admin(actor),
        "pages": await page_rules.allowed_pages(actor, caps, settings),   # pt.564 — Procurement pages this person sees
        **await _download_flags(actor),   # pt.576
    }


async def _download_flags(actor: dict) -> dict:
    """pt.576 — managers / employees download nothing; the Procurement team keeps PO + supplier-statement PDFs."""
    from helpers.download_policy import is_procurement_team
    from helpers.permissions import can_download
    dl = can_download(actor)
    return {"can_download": dl, "can_po_docs": dl or await is_procurement_team(actor)}


async def _line_manager_people(eid: str) -> list:
    ids = await _line_manager_ids(eid)
    return await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "designation": 1}).to_list(5) if ids else []


@router.get("/settings")
async def read_settings(request: Request):
    actor, settings, caps = await _ctx(request)
    await page_rules.require_page(actor, caps, settings, "/settings")   # pt.564 — admins by default, or ticked per person
    ids = list({*(settings.get("procurement_ids") or []), *(settings.get("quote_scanner_ids") or []), *(settings.get("finance_ids") or []), *(settings.get("budget_ids") or []), *(settings.get("operations_ids") or []), *(settings.get("issue_ids") or []), *(settings.get("md_ids") or []), *(settings.get("aging_cc_ids") or []),
                *(settings.get("senior_signer_ids") or []), *(settings.get("supplier_editor_ids") or []), *(settings.get("po_date_editor_ids") or []), *(settings.get("own_requests_only_ids") or [])})
    users = await db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}).to_list(200) if ids else []
    settings["people"] = {u["employee_id"]: u for u in users}
    settings["po_terms"] = list(settings.get("po_terms") or PO_TERMS_DEFAULT)  # pt.342
    settings["fx_effective"] = await fx.default_rates(settings)  # pt.544 — what a new request starts with
    settings["fx_from_travel"] = not settings.get("fx_per_aed")
    from routes.travel import get_settings as travel_settings
    tr = (await travel_settings()).get("fx_per_aed") or {}
    settings["fx_travel"] = {c: float(tr.get(c) or 0) for c in fx.RATE_CURRENCIES}
    settings["fx_text"] = {c: fx.rate_text(c, settings["fx_effective"].get(c)) for c in fx.RATE_CURRENCIES}
    settings["payment_conditions"] = list(settings.get("payment_conditions") or fx.PAYMENT_CONDITIONS_DEFAULT)
    return settings


@router.put("/settings")
async def update_settings(body: SettingsUpdate, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only SuperAdmin can change procurement settings")
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if any(k in upd and upd[k] != settings.get(k) for k in ("po_backdate_max_days", "po_backdate_from")) and not backdate_limit_admin(actor):
        raise HTTPException(status_code=403, detail="Only SuperAdmin or 007 can change how far back a PO can be dated")
    if "po_backdate_max_days" in upd and not (0 <= upd["po_backdate_max_days"] <= 365):
        raise HTTPException(status_code=400, detail="Back-date limit must be 0–365 days (0 = no back-dating)")
    if "po_backdate_from" in upd and upd["po_backdate_from"] not in ("created", "today"):
        raise HTTPException(status_code=400, detail="Back-date limit must count from 'created' (the day the PO was created) or 'today'")
    if "coo_threshold" in upd and upd["coo_threshold"] < 0:
        raise HTTPException(status_code=400, detail="Threshold must be ≥ 0")
    if "budget_free_upto" in upd and upd["budget_free_upto"] < 0:
        raise HTTPException(status_code=400, detail="The Budget Controller limit must be 0 or more (0 = no amount limit)")
    if "aging_working_days" in upd and not (0.5 <= upd["aging_working_days"] <= 30):
        raise HTTPException(status_code=400, detail="Aging limit must be between 0.5 and 30 working days")
    if "delivery_lead_days" in upd and not (0 <= upd["delivery_lead_days"] <= 14):
        raise HTTPException(status_code=400, detail="Delivery reminder lead time must be between 0 and 14 days")
    if "ack_chase_mode" in upd and upd["ack_chase_mode"] not in ("once", "three", "forever"):
        raise HTTPException(status_code=400, detail="Confirmation chase must be once, three or forever")
    if "digest_top_n" in upd and not (1 <= upd["digest_top_n"] <= 20):
        raise HTTPException(status_code=400, detail="Digest size must be between 1 and 20 categories")
    if "bank_alert_emails" in upd:   # pt.556
        upd["bank_alert_emails"] = [e.strip() for e in upd["bank_alert_emails"] if str(e).strip()][:5]
        bad = [e for e in upd["bank_alert_emails"] if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e)]
        if bad:
            raise HTTPException(status_code=400, detail=f"Not an e-mail address: {bad[0]}")
    if "import_buyer" in upd:   # pt.554
        upd["import_buyer"] = {k: str(upd["import_buyer"].get(k) or "").strip()[:160] for k in ("address", "contact", "phone", "email")}
        if upd["import_buyer"]["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", upd["import_buyer"]["email"]):
            raise HTTPException(status_code=400, detail="Import PO e-mail is not a valid e-mail address")
    if "po_valid_days" in upd and not (0 <= upd["po_valid_days"] <= 365):
        raise HTTPException(status_code=400, detail="PO validity must be 0–365 days")
    if "po_terms" in upd:
        upd["po_terms"] = [str(x).strip()[:300] for x in upd["po_terms"] if str(x).strip()][:12]
    if "digest_hour_uae" in upd and not (6 <= upd["digest_hour_uae"] <= 20):
        raise HTTPException(status_code=400, detail="Digest hour must be between 06:00 and 20:00 UAE")
    if "ho_branch" in upd:
        upd["ho_branch"] = (upd["ho_branch"] or "HO").strip().upper()
    if "request_viewers" in upd:
        upd["request_viewers"] = {str(c).strip().lower(): list(dict.fromkeys(str(i).strip() for i in ids if str(i).strip()))
                                  for c, ids in upd["request_viewers"].items() if str(c).strip()}
    if "stage_order" in upd and upd["stage_order"] not in STAGE_ORDERS:
        raise HTTPException(status_code=400, detail=f"stage_order must be one of {', '.join(STAGE_ORDERS)}")
    if "md_threshold" in upd and (upd["md_threshold"] is None or upd["md_threshold"] < 0):
        raise HTTPException(status_code=400, detail="The Managing Director threshold must be 0 or more (0 = never)")
    if "fx_per_aed" in upd:
        rates = {str(k).upper(): float(v or 0) for k, v in upd["fx_per_aed"].items()}
        if set(rates) - set(fx.RATE_CURRENCIES) or any(v <= 0 for v in rates.values()):
            raise HTTPException(status_code=400, detail="Exchange rate: give the USD rate as a positive number (purchases are in AED or USD only)")
        upd["fx_per_aed"] = {**(settings.get("fx_per_aed") or {}), **rates}
    if "payment_conditions" in upd:
        upd["payment_conditions"] = list(dict.fromkeys(str(x).strip()[:120] for x in upd["payment_conditions"] if str(x).strip()))[:12]
    upd.update({"key": SETTINGS_KEY, "updated_at": _now(), "updated_by": actor.get("employee_id")})
    await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": upd}, upsert=True)
    _access_cache["sets"] = None  # pt.441 — team lists changed → module access re-derives at once (not after the 60 s cache)
    await _audit(actor, "settings_updated", "settings", SETTINGS_KEY, note=", ".join(sorted(k for k in upd if k not in ("key", "updated_at", "updated_by"))))
    return await get_settings()


class FxSettingsIn(BaseModel):
    fx_per_aed: Optional[Dict[str, float]] = None   # {USD} units per 1 AED
    use_travel: Optional[bool] = None               # True → drop Procurement's own rates, follow the Travel module again
    payment_conditions: Optional[List[str]] = None


@router.put("/settings/fx")
async def update_fx_settings(body: FxSettingsIn, request: Request):
    """pt.544 — company USD rate + payment-condition quick picks: SuperAdmin (Procurement Settings) or the Finance team."""
    actor, settings, caps = await _ctx(request)
    if not (caps["admin"] or caps["finance"]):
        raise HTTPException(status_code=403, detail="Only SuperAdmin or the Finance team can change the company exchange rates")
    upd, notes = {}, []
    if body.use_travel:
        upd["fx_per_aed"] = None
        notes.append("rates follow Travel")
    elif body.fx_per_aed is not None:
        rates = {str(k).upper(): float(v or 0) for k, v in body.fx_per_aed.items()}
        if set(rates) - set(fx.RATE_CURRENCIES) or any(v <= 0 for v in rates.values()):
            raise HTTPException(status_code=400, detail="Exchange rate: give the USD rate as a positive number (purchases are in AED or USD only)")
        upd["fx_per_aed"] = {**(await fx.default_rates(settings)), **rates}
        notes.extend(fx.rate_text(c, r) for c, r in upd["fx_per_aed"].items())
    if body.payment_conditions is not None:
        upd["payment_conditions"] = list(dict.fromkeys(str(x).strip()[:120] for x in body.payment_conditions if str(x).strip()))[:12]
        notes.append(f"{len(upd['payment_conditions'])} payment condition(s)")
    if not upd:
        raise HTTPException(status_code=400, detail="Nothing to save")
    upd.update({"key": SETTINGS_KEY, "updated_at": _now(), "updated_by": actor.get("employee_id")})
    await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": upd}, upsert=True)
    await _audit(actor, "fx_settings_updated", "settings", SETTINGS_KEY, note=" · ".join(notes))
    return await read_settings(request)


@router.get("/lookups")
async def lookups(request: Request):
    """Branches + light user list for pickers (any signed-in user)."""
    await _ctx(request)
    branches = await db.branches.find({}, {"_id": 0, "branch_id": 1, "name": 1, "is_active": 1}).to_list(100)
    names = sorted({str(b.get("name") or b.get("branch_id") or "").upper() for b in branches if (b.get("name") or b.get("branch_id")) and b.get("is_active", True)})
    users = await db.users.find({"is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "branch_id": 1, "department": 1}).sort("name", 1).to_list(1000)
    # pt.283 — categories (with owners), departments people can request FOR, the HO store
    settings = await get_settings()
    departments = sorted({str(u.get("department") or "").strip().upper() for u in users if (u.get("department") or "").strip()}
                         | {str(d.get("name") or "").strip().upper() async for d in db.departments.find({"is_active": {"$ne": False}}, {"_id": 0, "name": 1}) if (d.get("name") or "").strip()})
    # pt.284 — who heads each department (explicit HOD on the master, else senior-most member) → Department Head rule
    from helpers.org import build_department_head_map
    head_map = await build_department_head_map()
    by_id = {u["employee_id"]: u for u in users}
    department_heads = {str(d).strip().upper(): {"employee_id": h, "name": by_id.get(h, {}).get("name") or h} for d, h in (head_map or {}).items() if h and str(d).strip().upper() in departments}
    rates = await fx.default_rates(settings)  # pt.544
    return {"branches": names, "users": users, "categories": await catalog.list_categories(), "departments": departments, "department_heads": department_heads,
            "ho_branch": settings.get("ho_branch") or "HO", "request_types": [{"key": t, "label": TYPE_LABELS[t]} for t in REQUEST_TYPES],
            "currencies": list(fx.CURRENCIES), "bill_currencies": list(fx.BILL_CURRENCIES), "fx_per_aed": rates, "fx_text": {c: fx.rate_text(c, rates.get(c)) for c in fx.RATE_CURRENCIES}, "supplier_countries": list(fx.SUPPLIER_COUNTRIES),
            "weight_categories": list(fx.WEIGHT_CATEGORIES), "ornament_categories": list(fx.ORNAMENT_CATEGORIES),
            "ornament_types": [{"key": k, "label": n, "words": list(w)} for k, n, w in fx.ORNAMENT_TYPES], "payment_conditions": list(settings.get("payment_conditions") or fx.PAYMENT_CONDITIONS_DEFAULT),
            "vat_pct": float(settings.get("vat_pct") or 0)}


# ───────────────────── pt.533 — category followers (who follows EVERY request of a category) ─────────────────────
class FollowersIn(BaseModel):
    employee_ids: List[str] = []


def _can_set_followers(actor: dict) -> bool:
    return str(actor.get("employee_id") or "") == "007" or str(actor.get("role") or "").lower() == "superadmin"


async def _followers_rows(settings: dict) -> list:
    viewers = settings.get("request_viewers") or {}
    cats = await catalog.list_categories(include_inactive=True)
    ids = sorted({str(i) for v in viewers.values() for i in v or []})
    people = {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": ids}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "department": 1, "is_active": 1})} if ids else {}
    rows = []
    for c in cats:
        fol = [str(i) for i in viewers.get(c["category_id"]) or []]
        named = [{**p, "as": label} for label, key in (("Category Head", "owners"), ("Technical Validator", "validators"), ("Raises the PO", "po_issuers")) for p in c.get(key) or []]
        rows.append({"category_id": c["category_id"], "name": c.get("name") or c["category_id"], "is_active": c.get("is_active") is not False,
                     "followers": [people.get(i, {"employee_id": i, "name": i, "missing": True}) for i in fol], "named": named})
    return rows


@router.get("/category-followers")
async def category_followers(request: Request):
    """Every category with its followers (see every request of the category) and the people named on it. Anyone with
    Procurement can read; only 007 / SuperAdmin can change. Categories with no followers fall back to: 007, Finance, the
    requester's store head and department head (+ whoever is named on the request)."""
    actor, settings, _c = await _ctx(request)
    return {"categories": await _followers_rows(settings), "can_edit": _can_set_followers(actor),
            "always_all": "007 and the Finance team always see every request.",
            "no_followers": "No followers → only 007, Finance, the requester's store head and department head (and anyone named on the request)."}


@router.put("/category-followers/{category_id}")
async def set_category_followers(category_id: str, body: FollowersIn, request: Request):
    actor, settings, _c = await _ctx(request)
    if not _can_set_followers(actor):
        raise HTTPException(status_code=403, detail="Only 007 and Super Admin can change category followers")
    cat = await catalog.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    ids = list(dict.fromkeys(str(i).strip() for i in body.employee_ids if str(i).strip()))
    if len(ids) > 20:
        raise HTTPException(status_code=400, detail="At most 20 followers per category")
    found = {u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})}
    if set(ids) - found:
        raise HTTPException(status_code=400, detail=f"Not an active employee: {', '.join(sorted(set(ids) - found))}")
    viewers = {k: list(v or []) for k, v in (settings.get("request_viewers") or {}).items()}
    before = viewers.get(category_id) or []
    if ids:
        viewers[category_id] = ids
    else:
        viewers.pop(category_id, None)
    await db.proc_settings.update_one({"key": SETTINGS_KEY}, {"$set": {"key": SETTINGS_KEY, "request_viewers": viewers, "updated_at": _now(),
                                                                      "updated_by": actor.get("employee_id")}}, upsert=True)
    await _audit(actor, "followers_updated", "settings", SETTINGS_KEY, note=f"{cat.get('name') or category_id}: {', '.join(before) or 'none'} → {', '.join(ids) or 'none'}")
    rows = await _followers_rows(await get_settings())
    return {"category": next(r for r in rows if r["category_id"] == category_id), "can_edit": True}



# ─────────────────────────────── suppliers ───────────────────────────────
def _to_date(s) -> Optional[date]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).date()
    except Exception:
        try:
            return date.fromisoformat(str(s)[:10])
        except Exception:
            return None


def _grade(on_time_pct, variance_pct, tol: float) -> Optional[str]:
    """A = ≥90% on time & price within tolerance · B = ≥70% & within 2× tolerance · C otherwise."""
    if on_time_pct is None and variance_pct is None:
        return None
    ot = 100.0 if on_time_pct is None else float(on_time_pct)
    var = 0.0 if variance_pct is None else abs(float(variance_pct))
    if ot >= 90 and var <= tol:
        return "A"
    if ot >= 70 and var <= 2 * tol:
        return "B"
    return "C"


async def _supplier_scorecard(scope: dict, settings: dict) -> dict:
    """pt.276 — per-supplier on-time delivery (GRN vs PO expected date), days late,
    invoice-vs-PO price variance and an A/B/C grade. Open POs already past their
    expected date count as late so the score can't be gamed by never receiving."""
    tol = float(settings.get("price_tolerance_pct") or 0)
    today = datetime.now(timezone.utc).date()
    pos = await db.proc_purchase_orders.find({**scope, "status": {"$nin": ["draft", "cancelled"]}, "is_bill": {"$ne": True}}, {"_id": 0, "po_id": 1, "supplier_id": 1, "supplier.name": 1, "status": 1, "expected_delivery": 1, "total": 1, "total_aed": 1}).to_list(5000)
    po_ids = [p["po_id"] for p in pos]
    grn_last = {g["_id"]: g["last"] for g in await db.proc_grns.aggregate([{"$match": {"po_id": {"$in": po_ids}}}, {"$group": {"_id": "$po_id", "last": {"$max": "$received_at"}}}]).to_list(5000)} if po_ids else {}
    per: Dict[str, dict] = {}
    for po in pos:
        a = per.setdefault(po.get("supplier_id"), {"supplier_id": po.get("supplier_id"), "name": (po.get("supplier") or {}).get("name", ""), "po_count": 0, "spend": 0.0, "rated": 0, "on_time": 0,
                                                "late_days": [], "overdue_open": 0, "po_base": 0.0, "inv_amount": 0.0, "invoice_count": 0, "mismatch_count": 0})
        a["po_count"] += 1
        a["spend"] += float(po["total_aed"] if po.get("total_aed") is not None else po.get("total") or 0)   # pt.545 — AED (USD imports converted)
        exp = _to_date(po.get("expected_delivery"))
        if not exp:
            continue
        if po["status"] in ("received", "closed") and grn_last.get(po["po_id"]):
            delivered = _to_date(grn_last[po["po_id"]])
            a["rated"] += 1
            if delivered and delivered <= exp:
                a["on_time"] += 1
            elif delivered:
                a["late_days"].append((delivered - exp).days)
        elif po["status"] in ("issued", "partially_received") and exp < today:
            a["rated"] += 1
            a["overdue_open"] += 1
            a["late_days"].append((today - exp).days)
    if po_ids:
        async for inv in db.proc_invoices.find({"po_id": {"$in": po_ids}, "status": {"$ne": "rejected"}}, {"_id": 0, "supplier_id": 1, "status": 1, "lines": 1, "match.ok": 1}):
            a = per.get(inv.get("supplier_id"))
            if not a:
                continue
            a["invoice_count"] += 1
            if inv.get("status") == "mismatch" or not (inv.get("match") or {}).get("ok", True):
                a["mismatch_count"] += 1
            for l in inv.get("lines") or []:
                a["po_base"] += float(l.get("po_unit_price") or 0) * float(l.get("qty") or 0)
                a["inv_amount"] += float(l.get("total") or 0)
    rows = []
    for a in per.values():
        on_time_pct = round(a["on_time"] / a["rated"] * 100, 1) if a["rated"] else None
        variance = round((a["inv_amount"] - a["po_base"]) / a["po_base"] * 100, 2) if a["po_base"] > 0 else None
        rows.append({"supplier_id": a["supplier_id"], "name": a["name"], "po_count": a["po_count"], "spend": _r2(a["spend"]),
                     "rated_deliveries": a["rated"], "on_time": a["on_time"], "late": len(a["late_days"]), "overdue_open": a["overdue_open"],
                     "on_time_pct": on_time_pct, "avg_days_late": round(sum(a["late_days"]) / len(a["late_days"]), 1) if a["late_days"] else 0.0,
                     "invoice_count": a["invoice_count"], "mismatch_count": a["mismatch_count"], "price_variance_pct": variance,
                     "invoiced": _r2(a["inv_amount"]), "po_value_invoiced": _r2(a["po_base"]), "grade": _grade(on_time_pct, variance, tol)})
    rows.sort(key=lambda r: -r["spend"])
    return {"suppliers": rows, "tolerance_pct": tol, "generated_at": _now(),
            "legend": {"A": f"≥90% on time & price within ±{tol:g}%", "B": f"≥70% on time & within ±{2 * tol:g}%", "C": "below B", "unrated": "no delivery or invoice history yet"}}


@router.get("/suppliers/scorecard")
async def supplier_scorecard(request: Request):
    actor, settings, caps = await _ctx(request)
    return await _supplier_scorecard(_branch_filter(actor, caps), settings)


@router.get("/suppliers")
async def list_suppliers(request: Request, q: Optional[str] = None, include_inactive: bool = False):
    actor, settings, caps = await _ctx(request)
    filt: dict = {} if include_inactive else {"is_active": {"$ne": False}}
    if q:
        filt["$or"] = [{"name": {"$regex": q, "$options": "i"}}, {"code": {"$regex": q, "$options": "i"}}, {"categories": {"$regex": q, "$options": "i"}}]
    rows = await db.proc_suppliers.find(filt, {"_id": 0}).sort("name", 1).to_list(500)
    # spend + open PO counts per supplier (all stores) + pt.276 scorecard (caller's scope)
    agg = await db.proc_purchase_orders.aggregate([
        {"$match": {"status": {"$nin": ["cancelled", "draft"]}}},
        {"$group": {"_id": "$supplier_id", "spend": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}, "po_count": {"$sum": 1}}},   # pt.545 — AED
    ]).to_list(1000)
    stats = {a["_id"]: a for a in agg}
    card = await _supplier_scorecard(_branch_filter(actor, caps), settings)
    score = {s["supplier_id"]: s for s in card["suppliers"]}
    for r in rows:
        s = stats.get(r["supplier_id"], {})
        r["spend"] = _r2(s.get("spend", 0))
        r["po_count"] = int(s.get("po_count", 0))
        sc = score.get(r["supplier_id"]) or {}
        r["scorecard"] = {k: sc.get(k) for k in ("on_time_pct", "avg_days_late", "price_variance_pct", "grade", "rated_deliveries", "invoice_count", "mismatch_count", "overdue_open")}
    return {"suppliers": rows, "tolerance_pct": card["tolerance_pct"]}


def _supplier_tax(body: SupplierIn) -> dict:
    """pt.545 — country picks the tax number type (UAE TRN / Indian GSTIN) and the only currency the supplier is ordered in."""
    country = fx.supplier_country({"country": body.country})
    if (body.country or "").strip() and not country:
        raise HTTPException(status_code=400, detail="Country must be UAE, India or Other")
    try:
        trn = fx.clean_tax_no(country, body.trn)
        iec = fx.clean_iec(body.iec_code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if country == "India" and not iec:
        raise HTTPException(status_code=400, detail="Indian suppliers need their export IEC code (10 letters / numbers, from the supplier's DGFT certificate)")
    inter = [{k: str(x.get(k) or "").strip()[:80] for k in ("bank", "swift", "routing", "account")} for x in (body.bank_intermediaries or [])[:4]]
    return {"country": country, "trn": trn, "iec_code": iec, "tax_label": fx.tax_label(country) if country else "TRN", "currency": fx.supplier_currency({"country": country}),
            "pan": re.sub(r"\s", "", str(body.pan or "")).upper()[:12], "bank_swift": re.sub(r"\s", "", str(body.bank_swift or "")).upper()[:11],
            "bank_ifsc": re.sub(r"\s", "", str(body.bank_ifsc or "")).upper()[:11], "bank_iban": re.sub(r"\s", "", str(body.bank_iban or "")).upper()[:34],
            "bank_intermediaries": [x for x in inter if any(x.values())]}


class SupplierCountryRow(BaseModel):
    supplier_id: str
    country: str
    trn: Optional[str] = ""


class SupplierCountriesIn(BaseModel):
    rows: List[SupplierCountryRow]


@router.put("/suppliers/countries")
async def tag_supplier_countries(body: SupplierCountriesIn, request: Request):
    """pt.546 — 'Suppliers without a country' clean-up: country + TRN / GSTIN for many suppliers in one go. Each row is checked on its own;
    the bad ones come back with the reason, the good ones are saved."""
    actor, settings, caps = await _ctx(request)
    if not caps["supplier_editor"]:
        raise HTTPException(status_code=403, detail="Only procurement (or the people named under 'Can add / edit suppliers') can edit suppliers")
    out = []
    for r in body.rows[:200]:
        sup = await db.proc_suppliers.find_one({"supplier_id": r.supplier_id}, {"_id": 0, "supplier_id": 1, "name": 1, "country": 1})
        country = fx.supplier_country({"country": r.country})
        try:
            if not sup:
                raise ValueError("Supplier not found")
            if not country:
                raise ValueError("Pick UAE, India or Other")
            trn = fx.clean_tax_no(country, r.trn)
        except ValueError as e:
            out.append({"supplier_id": r.supplier_id, "ok": False, "error": str(e)})
            continue
        upd = {"country": country, "trn": trn, "tax_label": fx.tax_label(country), "currency": fx.supplier_currency({"country": country}), "updated_at": _now(), "updated_by": _who(actor)}
        await db.proc_suppliers.update_one({"supplier_id": r.supplier_id}, {"$set": upd})
        await _audit(actor, "supplier_country_tagged", "supplier", r.supplier_id, note=f"{sup['name']} → {country}" + (f" · {upd['tax_label']} {trn}" if trn else ""))
        out.append({"supplier_id": r.supplier_id, "ok": True, "country": country, "trn": trn, "tax_label": upd["tax_label"], "currency": upd["currency"]})
    return {"saved": sum(1 for x in out if x["ok"]), "failed": sum(1 for x in out if not x["ok"]), "rows": out}


def _supplier_email(raw: str) -> str:
    """pt.568 — one or more addresses ('a@x.com, b@y.com'); every PO e-mail goes to all of them and any of them can confirm."""
    tos = po_docs.split_emails(raw)
    bad = po_docs.bad_emails(tos)
    if bad:
        raise HTTPException(status_code=400, detail=f"“{bad[0]}” is not a valid e-mail address — separate several addresses with a comma")
    return ", ".join(tos)


@router.post("/suppliers")
async def create_supplier(body: SupplierIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["supplier_editor"]:
        raise HTTPException(status_code=403, detail="Only procurement (or the people named under 'Can add / edit suppliers') can add suppliers")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Supplier name is required")
    supplier_same.require_real_name(name)
    if await db.proc_suppliers.find_one({"name_lc": name.lower(), "merged_into": {"$in": [None, ""]}}):
        raise HTTPException(status_code=409, detail=f"Supplier '{name}' already exists")
    # pt.643 — the same company is never added twice: same name / TRN stops here; same phone / company e-mail asks 'a different company?'
    hit = await supplier_same.same_company(name, body.trn, f"{body.phone or ''},{body.whatsapp or ''}", body.email)
    different = request.query_params.get("different_company") == "1"
    if hit and (hit["sure"] or not different):
        return JSONResponse(status_code=409, content={"detail": supplier_same.taken_message(name, hit), "code": "same_supplier" if hit["sure"] else "likely_same_supplier", "supplier": hit})
    doc = {**body.model_dump(), **_supplier_tax(body), "email": _supplier_email(body.email)}
    doc.update({"supplier_id": str(uuid.uuid4()), "code": await next_number("SUP"), "name": name, "name_lc": name.lower(),
                "created_at": _now(), "created_by": _who(actor)})
    if hit:
        doc["not_same_as"] = [hit["supplier_id"]]
        await db.proc_suppliers.update_one({"supplier_id": hit["supplier_id"]}, {"$addToSet": {"not_same_as": doc["supplier_id"]}})
    await db.proc_suppliers.insert_one(doc)
    await _audit(actor, "supplier_created", "supplier", doc["supplier_id"], doc["code"], name + (f" (a different company from {hit['name']} — {hit['why']})" if hit else ""))
    return _clean(doc)


@router.put("/suppliers/{supplier_id}")
async def update_supplier(supplier_id: str, body: SupplierIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["supplier_editor"]:
        raise HTTPException(status_code=403, detail="Only procurement (or the people named under 'Can add / edit suppliers') can edit suppliers")
    existing = await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Supplier not found")
    if existing.get("merged_into"):   # pt.643
        kept = await db.proc_suppliers.find_one({"supplier_id": existing["merged_into"]}, {"_id": 0, "name": 1, "code": 1}) or {}
        raise HTTPException(status_code=400, detail=f"This card was merged into {kept.get('name') or 'another supplier'} ({kept.get('code') or '—'}) — open that supplier instead")
    name = body.name.strip()
    if body.is_active is not False:   # pt.643 — a card called 'Subscription' can only be renamed or switched off
        supplier_same.require_real_name(name)
    clash = await db.proc_suppliers.find_one({"name_lc": name.lower(), "supplier_id": {"$ne": supplier_id}, "merged_into": {"$in": [None, ""]}})
    if clash:
        raise HTTPException(status_code=409, detail=f"Another supplier is already named '{name}'")
    renamed = name != (existing.get("name") or "")
    if renamed and supplier_same.name_key(name) != supplier_same.name_key(existing.get("name")):
        hit = await supplier_same.same_company(name, exclude_id=supplier_id, sure_only=True)
        if hit:
            raise HTTPException(status_code=409, detail=supplier_same.taken_message(name, hit))
    if body.is_active is False and existing.get("is_active") is not False and not caps["procurement"]:
        raise HTTPException(status_code=403, detail="Only the Procurement team can deactivate a supplier")
    tax = _supplier_tax(body)
    if fx.supplier_currency(existing) and tax["currency"] != fx.supplier_currency(existing):   # pt.545 — country switch flips the order currency
        open_po = await db.proc_purchase_orders.find_one({"supplier_id": supplier_id, "status": {"$nin": ["cancelled", "closed", "billed"]}, "currency": {"$ne": tax["currency"]}}, {"_id": 0, "number": 1, "currency": 1})
        if open_po:
            raise HTTPException(status_code=400, detail=f"{open_po['number']} for this supplier is in {open_po.get('currency') or 'AED'} and still open — close or cancel it before changing the country")
    upd = {**body.model_dump(), **tax, "email": _supplier_email(body.email)}
    upd.update({"name": name, "name_lc": name.lower(), "updated_at": _now(), "updated_by": _who(actor)})
    await db.proc_suppliers.update_one({"supplier_id": supplier_id}, {"$set": upd})
    if (existing.get("email") or "") != upd["email"]:   # pt.568 — open POs pick up the new address (it was copied onto them at the scan)
        await db.proc_purchase_orders.update_many({"supplier_id": supplier_id, "status": {"$nin": ["cancelled", "closed"]}, "supplier.email": {"$ne": upd["email"]}},
                                                  {"$set": {"supplier.email": upd["email"], "updated_at": _now()},
                                                   "$push": {"history": _hist(actor, "supplier_email_updated", f"Supplier e-mail on the card changed: {existing.get('email') or '—'} → {upd['email'] or '—'}")}})
    if renamed:   # pt.643 — a renamed card ('Subscription' → the real seller): drafts not yet sent, its quotations and the requests that chose it show the new name
        await db.proc_purchase_orders.update_many({"supplier_id": supplier_id, "status": "draft"}, {"$set": {"supplier.name": name, "updated_at": _now()},
                                                  "$push": {"history": _hist(actor, "supplier_renamed", f"Supplier card renamed: {existing.get('name') or '—'} → {name}")}})
        await db.proc_quotations.update_many({"supplier_id": supplier_id}, {"$set": {"supplier_name": name}})
        await db.proc_requisitions.update_many({"selected_supplier_id": supplier_id}, {"$set": {"selected_supplier_name": name}})
    await _audit(actor, "supplier_updated" if body.is_active else "supplier_deactivated", "supplier", supplier_id, existing.get("code", ""), name + (f" (renamed from {existing.get('name')})" if renamed else ""))
    return await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})


# ─────────────────────────────── items master ───────────────────────────────
@router.get("/items")
async def list_items(request: Request, q: Optional[str] = None, include_inactive: bool = False):
    await _ctx(request)
    filt: dict = {} if include_inactive else {"is_active": {"$ne": False}}
    if q:
        filt["$or"] = [{"name": {"$regex": q, "$options": "i"}}, {"code": {"$regex": q, "$options": "i"}}, {"category": {"$regex": q, "$options": "i"}}]
    rows = await db.proc_items.find(filt, {"_id": 0}).sort("name", 1).to_list(1000)
    return {"items": rows}


@router.post("/items")
async def create_item(body: ItemIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["procurement"]:
        raise HTTPException(status_code=403, detail="Only procurement can add items")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Item name is required")
    if await db.proc_items.find_one({"name_lc": name.lower()}):
        raise HTTPException(status_code=409, detail=f"Item '{name}' already exists")
    doc = body.model_dump()
    doc.update({"item_id": str(uuid.uuid4()), "code": (body.code or "").strip() or await next_number("ITM"), "name": name,
                "name_lc": name.lower(), "created_at": _now(), "created_by": _who(actor)})
    await db.proc_items.insert_one(doc)
    await _audit(actor, "item_created", "item", doc["item_id"], doc["code"], name)
    return _clean(doc)


@router.put("/items/{item_id}")
async def update_item(item_id: str, body: ItemIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["procurement"]:
        raise HTTPException(status_code=403, detail="Only procurement can edit items")
    if not await db.proc_items.find_one({"item_id": item_id}):
        raise HTTPException(status_code=404, detail="Item not found")
    upd = body.model_dump()
    upd.update({"name": body.name.strip(), "name_lc": body.name.strip().lower(), "updated_at": _now()})
    if not upd.get("code"):
        upd.pop("code")
    await db.proc_items.update_one({"item_id": item_id}, {"$set": upd})
    await _audit(actor, "item_updated", "item", item_id, upd.get("code", ""), upd["name"])
    return await db.proc_items.find_one({"item_id": item_id}, {"_id": 0})


# ─────────────────────────────── requisitions ───────────────────────────────
def _pr_lines(lines: List[PRLine], bill: Optional[dict] = None) -> tuple:
    out, total = [], 0.0
    for ln in lines:
        d = ln.model_dump()
        d["line_id"] = d.get("line_id") or str(uuid.uuid4())[:8]
        d["description"] = (d.get("description") or "").strip()
        if not d["description"]:
            raise HTTPException(status_code=400, detail="Every line needs a description")
        d["brand"] = (d.get("brand") or "").strip()[:60]
        d["model"] = (d.get("model") or "").strip()[:80]
        try:  # pt.544 — grams; net can never be more than gross
            d["gross_weight"], d["net_weight"] = fx.clean_weight(d.get("gross_weight"), "Gross weight"), fx.clean_weight(d.get("net_weight"), "Net weight")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"{d['description']}: {e}")
        if d["gross_weight"] is not None and d["net_weight"] is not None and d["net_weight"] > d["gross_weight"] + 1e-9:
            raise HTTPException(status_code=400, detail=f"{d['description']}: net weight ({d['net_weight']:g} g) cannot be more than gross weight ({d['gross_weight']:g} g)")
        d["price_is_total"] = bool(d.get("price_is_total"))
        if d["price_is_total"]:   # pt.544 — the price typed is for the whole line (e.g. USD 245,000 for 2,230 g of 22K jewellery)
            d["est_total"] = _r2(d.get("line_total") if d.get("line_total") is not None else float(d.get("est_unit_price") or 0) * d["qty"])
            d["est_unit_price"] = round(d["est_total"] / d["qty"], 4)
        else:
            d["est_unit_price"] = _r2(d.get("est_unit_price"))
            d["est_total"] = _r2(d["qty"] * d["est_unit_price"])
        d.pop("line_total", None)
        _line_discount(d, d["description"])
        total += d["est_total"]
        out.append(d)
    if bill:
        # pt.283 — a bill request is priced by the bill itself; lines are optional detail
        if not out:
            out.append({"line_id": str(uuid.uuid4())[:8], "item_id": None, "description": (bill.get("description") or f"Bill {bill['bill_no']} — {bill.get('supplier_name') or 'supplier'}")[:200],
                        "qty": 1.0, "unit": "bill", "est_unit_price": _r2(bill["amount_incl_vat"]), "est_total": _r2(bill["amount_incl_vat"])})
        return out, _r2(bill["amount_incl_vat"])
    if not out:
        raise HTTPException(status_code=400, detail="Add at least one line")
    return out, _r2(total)


async def _request_fields(body: "RequisitionIn", actor: dict, settings: dict, existing: Optional[dict] = None) -> dict:
    """pt.283 — request type, category (+ owners → Category Head step), for-department and bill block shared by create/update."""
    rtype = (body.request_type or (existing or {}).get("request_type") or "purchase").lower()
    if rtype not in REQUEST_TYPES:
        raise HTTPException(status_code=400, detail=f"request_type must be one of {', '.join(REQUEST_TYPES)}")
    bill = None
    if rtype == "bill":
        if not body.bill:
            raise HTTPException(status_code=400, detail="Bill details (supplier, bill number, amount) are required for a bill approval request")
        bill = body.bill.model_dump()
        bill["bill_no"] = (bill.get("bill_no") or "").strip()
        if not bill["bill_no"]:
            raise HTTPException(status_code=400, detail="Bill number is required")
        bill["supplier_name"] = (bill.get("supplier_name") or "").strip()
        if bill.get("supplier_id"):
            sup = await db.proc_suppliers.find_one({"supplier_id": bill["supplier_id"]}, {"_id": 0, "name": 1})
            if sup:
                bill["supplier_name"] = sup["name"]
        if not bill["supplier_name"]:
            raise HTTPException(status_code=400, detail="Who is the bill from? Pick a supplier or type the name")
        supplier_same.require_real_name(bill["supplier_name"])   # pt.643 — 'Subscription' / 'Online' is not who the bill is from
        bill["amount_incl_vat"] = _r2(bill["amount_incl_vat"])
        bill["bank"] = bank_check.clean(bill.get("bank") if bill.get("bank") is not None else ((existing or {}).get("bill") or {}).get("bank"))   # pt.556
        vat_pct = float(settings.get("vat_pct") or 0) if fx.norm(body.currency or (existing or {}).get("currency")) == "AED" else 0.0   # pt.555 — a USD (foreign) bill carries no UAE VAT unless typed
        bill["vat_amount"] = _r2(bill["vat_amount"]) if bill.get("vat_amount") is not None else _r2(bill["amount_incl_vat"] - bill["amount_incl_vat"] / (1 + vat_pct / 100)) if vat_pct else 0.0
    lines, total = _pr_lines(body.lines, bill)
    cats = await catalog.list_categories()
    cid = (body.category_id or "").strip().lower() or None
    if cid and not any(c["category_id"] == cid for c in cats):
        raise HTTPException(status_code=400, detail="Unknown category")
    if not cid:
        cid = catalog.suggest_category(" ".join([l["description"] for l in lines] + [body.justification or "", (bill or {}).get("description") or ""]), cats) or "other"
    cat = next((c for c in cats if c["category_id"] == cid), None) or {}
    # pt.544 — currency (purchases; pt.555 bills too — a foreign bill is approved in AED value but paid in its own currency), the rate frozen on THIS request
    allowed = fx.BILL_CURRENCIES if rtype == "bill" else fx.CURRENCIES   # pt.556 — bills in INR too
    if rtype in ("purchase", "bill") and body.currency and str(body.currency).strip().upper() not in allowed:
        raise HTTPException(status_code=400, detail="Bills are in AED, USD or INR only" if rtype == "bill" else "Purchases are in AED or USD only")
    cur = fx.norm(body.currency or (existing or {}).get("currency")) if rtype in ("purchase", "bill") else "AED"
    rate = 1.0
    if cur != "AED":
        rate = float(body.fx_per_aed or 0) or (float((existing or {}).get("fx_per_aed") or 0) if (existing or {}).get("currency") == cur else 0) or float((await fx.default_rates(settings)).get(cur) or 0)
        if rate <= 0:
            raise HTTPException(status_code=400, detail=f"No exchange rate for {cur} — set it on the request or in Procurement Settings")
    if body.vat_applies is not None:
        vat_applies = bool(body.vat_applies)
    elif existing and existing.get("vat_applies") is not None and fx.norm(existing.get("currency")) == cur:
        vat_applies = bool(existing["vat_applies"])
    else:
        vat_applies = cur == "AED"   # USD imports: no VAT unless the buyer switches it on
    with_weights = cid in fx.WEIGHT_CATEGORIES and rtype == "purchase"
    ornaments = cid in fx.ORNAMENT_CATEGORIES and rtype == "purchase"
    for ln in lines:
        if not with_weights:
            ln["gross_weight"] = ln["net_weight"] = None
        if not ornaments:
            ln["ornament_type"] = ln["ornament_other"] = None
            continue
        ot = str(ln.get("ornament_type") or "").strip().lower() or fx.guess_ornament(f"{ln['description']} {ln.get('brand') or ''} {ln.get('model') or ''}") or "other"
        if ot not in fx.ORNAMENT_NAMES:
            raise HTTPException(status_code=400, detail=f"{ln['description']}: the ornament type must be gold, studded / diamond, silver, platinum or other")
        ln["ornament_type"] = ot
        ln["ornament_other"] = ((str(ln.get("ornament_other") or "").strip() or ln["description"])[:60]) if ot == "other" else None
    seal = body.company_seal if body.company_seal is not None else (existing or {}).get("company_seal", True)
    out = {"request_type": rtype, "type_label": TYPE_LABELS[rtype], "category_id": cid,
           "category_name": cat.get("name") or "Other", "company_seal": bool(seal),
           "category_owner_ids": [str(x) for x in (cat.get("owner_ids") or [])], "category_auto": not (body.category_id or "").strip(),
           "for_department": (body.for_department or "").strip().upper(), "bill": bill, "lines": lines,
           "recurring": "monthly" if (body.recurring or "").lower() == "monthly" else None,
           "currency": cur, "fx_per_aed": round(rate, 6), "fx_text": fx.rate_text(cur, rate), "vat_applies": vat_applies,
           "payment_condition": (body.payment_condition if body.payment_condition is not None else (existing or {}).get("payment_condition") or "").strip()[:200],
           "with_weights": with_weights,
           "over_budget_reason": (getattr(body, "over_budget_reason", None) if getattr(body, "over_budget_reason", None) is not None else (existing or {}).get("over_budget_reason") or "").strip()[:500]}
    sk = (body.supply_kind or "").strip().lower() or ((existing or {}).get("supply_kind") if rtype == "purchase" else None)
    if rtype == "purchase":   # pt.590 — goods get a goods receipt (stock), services a 'service received / done' confirmation
        if sk and sk not in SUPPLY_KINDS:
            raise HTTPException(status_code=400, detail="Pick Goods or Service")
        if body.submit and not sk:
            raise HTTPException(status_code=400, detail="Is this goods or a service? Pick one on the request")
    out["supply_kind"] = sk if rtype == "purchase" else None
    out.update(fx.request_totals(out, settings))   # pt.580 — est_total / est_total_fc INCLUDE VAT
    if body.new_joiner is not None:  # pt.329 — new-joiner kit: who the kit is for (ID may not exist yet)
        from routes.procurement_joiner import clean_joiner
        out["new_joiner"] = await clean_joiner(body.new_joiner)
        if out["new_joiner"]:
            out["for_department"] = ""
    if body.for_employee is not None:  # pt.333 — for whom (existing colleague); {} clears it
        from routes.tickets import resolve_for_employee
        out["for_employee"] = await resolve_for_employee(body.for_employee)
    return out


def _first_stage(pr: dict, heads: dict) -> tuple:
    """Stage a freshly submitted PR enters — Store Head unless nobody heads that store."""
    if alerts.store_head_ids(pr, heads):
        return "pending_store_head", []
    return "pending_budget", ["pending_store_head"]


def _budget_free(pr: dict, settings: dict) -> str:
    """pt.630 — owner's rule: the Budget Controller is asked only for a request above the limit that ALSO takes the month over its
    budget (or has no budget to be measured against). → why the step is not needed ('' = it is needed)."""
    free, snap = _r2(settings.get("budget_free_upto")), pr.get("budget")
    if free > 0 and _r2(pr.get("est_total")) <= free:
        return f"Budget Controller step skipped — requests up to AED {free:,.0f} do not need it"
    if snap and not snap.get("over"):
        return f"Budget Controller step skipped — {snap['headline'][:1].lower()}{snap['headline'][1:]}"
    return ""


async def _budget_people(pr: dict, settings: dict) -> list:
    """pt.630 — who gives the Budget Controller approval, any one of them: the head(s) of the budget that pays (that category's
    heads), the head of the requester's department and the Finance head(s). Never the requester."""
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    cat = await catalog.get_category(budget.paying(pr)) or {}
    ids = [str(x) for x in cat.get("owner_ids") or []] + [str(await alerts.requester_dept_head(pr, settings) or "")] + [str(x) for x in settings.get("finance_ids") or []]
    return [x for x in dict.fromkeys(ids) if x and x != requester]


async def rebudget(pr: dict, settings: dict) -> tuple:
    """pt.630 — the budget of a WAITING request was changed (pr already carries the new one and its snapshot): who gives the Budget
    Controller approval now, and is that step still needed? → ($set fields, history rows, True when people must be told: the
    request moved on to the next step, or other people give the Budget Controller approval it waits for)."""
    stages, status = list(pr.get("stages") or []), pr["status"]
    has = "pending_budget" in stages
    if status not in stages or (has and stages.index("pending_budget") < stages.index(status)):
        return {}, [], False   # that step is behind it already
    people, free, i = await _budget_people(pr, settings), _budget_free(pr, settings), stages.index(status)
    upd, skipped = {"budget_approver_ids": people}, list(pr.get("skipped_stages") or [])
    note = lambda text: {"at": _now(), "by": {"employee_id": "system", "name": "Nishka One"}, "action": "stage_skipped", "note": text}   # noqa: E731
    if has and free and stages[-1] != "pending_budget":
        stages.remove("pending_budget")
        upd.update({"stages": stages, "skipped_stages": list(dict.fromkeys([*skipped, "pending_budget"]))})
        if status == "pending_budget":
            upd.update({"status": stages[i], "stage_entered_at": _now()})   # the step after it — Operations or Finance
        return upd, [note(free)], status == "pending_budget"
    if has:
        return upd, [], status == "pending_budget" and set(people) != {str(x) for x in pr.get("budget_approver_ids") or []}
    money = [k for k, s in enumerate(stages) if s in ("pending_operations", "pending_finance", "pending_md")]
    if not free and money and money[0] > i:   # needed now, and the money steps are still ahead → it goes in front of them
        stages.insert(money[0], "pending_budget")
        upd.update({"stages": stages, "skipped_stages": [s for s in skipped if s != "pending_budget"]})
        why = (pr.get("budget") or {}).get("headline") or "no monthly budget is set for it"
        return upd, [{**note(f"Budget Controller step added — above AED {_r2(settings.get('budget_free_upto')):,.0f} and {why[:1].lower()}{why[1:]}"), "action": "stage_added"}], False
    return upd, [], False


def _build_stages(pr: dict, settings: dict, heads: dict) -> tuple:
    """pt.283 — (stages, skipped, notes) for THIS requisition from its type + category + branch.
    Category Head only when the category has owners other than the requester."""
    rtype = pr.get("request_type") or "purchase"
    requester = str((pr.get("requested_by") or {}).get("employee_id") or "")
    owners = [str(x) for x in (pr.get("category_owner_ids") or []) if str(x) and str(x) != requester]
    stages, skipped, notes = [], [], []
    store_heads = alerts.store_head_ids(pr, heads)
    ho = str(settings.get("ho_branch") or "HO").upper()
    need = pr.get("need_approved_by") or {}   # pt.568 — Helpdesk-born: whoever approved the ticket is not asked again here
    pre = str(need.get("employee_id") or "")
    pre_note = f"{need.get('name') or pre} already approved the need on Helpdesk {need.get('ticket') or ''}".strip()
    if store_heads and settings.get("skip_store_head_ho", True) and str(pr.get("branch") or "").upper() == ho:
        store_heads = []  # pt.313 — HO is not a store: the HOD step covers the need
        skipped.append("pending_store_head")
        notes.append("HO request — Store Head step skipped (the HOD approval covers the need)")
    lm = [str(x) for x in (pr.get("line_manager_ids") or []) if str(x) and str(x) != requester]
    if lm and pre and set(lm) <= {pre}:
        skipped.append("pending_line_manager")
        notes.append(f"Line Manager step skipped — {pre_note}")
    elif lm and not (store_heads and set(lm) & set(store_heads)):
        stages.append("pending_line_manager")
    elif lm:
        skipped.append("pending_line_manager")
        notes.append("Line Manager is also the Store Head — one approval covers both")
    if store_heads:
        stages.append("pending_store_head")
    elif "pending_store_head" not in skipped:
        skipped.append("pending_store_head")
        if alerts.store_head_self_raised(pr, heads):
            notes.append("Store Head raised this request — Store Head step skipped (never routed down to the store manager); goes straight to the next approver")
        else:
            notes.append(f"No Store Head configured for {pr.get('branch')} — Store Head step skipped")
    cluster = [str(x) for x in (pr.get("cluster_head_ids") or []) if str(x) and str(x) != requester and str(x) != pre and str(x) not in store_heads and str(x) not in lm and str(x) not in owners]
    if cluster:
        stages.append("pending_cluster_head")  # the Store Head's own manager (cluster head) before the money steps
    elif str(pr.get("branch") or "").upper() != ho and ("pending_store_head" in stages or alerts.store_head_self_raised(pr, heads)):
        notes.append("Cluster Head step skipped — the Store Head's manager is not on record, is the Operations Head, or already approves another step")
    validators = [str(x) for x in (pr.get("tech_validator_ids") or []) if str(x) and str(x) != requester]
    tech = pr.get("tech_checked_by") or {}   # pt.591 — the IT validator who sent the Helpdesk ticket to Procurement already checked it
    if validators and str(tech.get("employee_id") or "") in validators:
        skipped.append("pending_tech_validation")
        notes.append(f"Technical validation skipped — {tech.get('name') or tech.get('employee_id')} checked it on Helpdesk {tech.get('ticket') or ''} and sent it to Procurement".strip())
        validators = []
    if validators:
        stages.append("pending_tech_validation")  # pt.313 — e.g. IT assistant checks specs / stock, records a recommendation
    gate = pr.get("purchase_approved_by") or {}   # pt.650 — the SCM head approved the purchase on the ticket: not asked again as Category Head
    if owners and pre and set(owners) <= {pre}:
        skipped.append("pending_category_head")
        notes.append(f"Category Head step skipped — {pre_note}")
    elif owners and gate.get("employee_id") and set(owners) <= {str(gate["employee_id"])}:
        skipped.append("pending_category_head")
        notes.append(f"Category Head step skipped — {gate.get('name') or gate['employee_id']} already approved this purchase on Helpdesk {gate.get('ticket') or ''}".strip())
    elif owners and "pending_line_manager" in stages and not validators and set(owners) <= set(lm):
        skipped.append("pending_category_head")   # pt.514 — e.g. Vibin is Sinan's manager AND the Packaging head: he approves once
        notes.append("Line Manager is also the Category Head — one approval covers both")
    elif owners:
        stages.append("pending_category_head")
    elif pr.get("category_owner_ids"):
        skipped.append("pending_category_head")
        notes.append("Category Head is the requester — step skipped")
    if rtype == "issue":
        stages.append("pending_issue")
        return stages, skipped, notes
    if rtype == "bill" and settings.get("bills_skip_operations"):
        skipped.append("pending_operations")
    money = _money_stages(rtype, settings, _r2(pr.get("est_total")))
    # pt.499 / 630 — Budget: see _budget_people; when everyone who could give it already approves an earlier step, one approval covers both
    budget_by = {str(x) for x in (pr.get("budget_approver_ids") or []) if str(x)}
    earlier = set(lm if "pending_line_manager" in stages else []) | set(store_heads) | set(cluster) | set(validators) | set(owners)
    free = _budget_free(pr, settings)
    if "pending_budget" in money and free:
        money = [s for s in money if s != "pending_budget"]
        skipped.append("pending_budget")
        notes.append(free)
    elif "pending_budget" in money and budget_by and pre and budget_by <= {pre}:
        money = [s for s in money if s != "pending_budget"]
        skipped.append("pending_budget")
        notes.append(f"Budget step skipped — {pre_note}")
    elif "pending_budget" in money and budget_by and budget_by <= earlier:
        money = [s for s in money if s != "pending_budget"]
        skipped.append("pending_budget")
        notes.append("The Budget Controller approvers already approve an earlier step — one approval covers both")
    if "pending_md" in money:
        notes.append(f"Total above AED {_r2(settings.get('md_threshold')):,.0f} — Managing Director approval added after Operations")
    stages.extend(money)
    return stages, skipped, notes


def _final_status(pr: dict) -> str:
    """Where a fully approved request lands: purchase → PO to raise; bill → Finance invoice; issue → issued by the HO store."""
    return {"bill": "invoice_created", "issue": "issued"}.get(pr.get("request_type") or "purchase", "approved")


def _next_stage(pr: dict, settings: dict, after: str) -> str:
    after = LEGACY_STAGE_MAP.get(after, after)
    stages = [s for s in (pr.get("stages") or DEFAULT_PURCHASE_STAGES)]
    if after in stages:
        i = stages.index(after)
        return stages[i + 1] if i + 1 < len(stages) else _final_status(pr)
    if after in PR_STAGES:  # legacy PR without a stored chain
        i = DEFAULT_PURCHASE_STAGES.index(after) if after in DEFAULT_PURCHASE_STAGES else len(DEFAULT_PURCHASE_STAGES)
        return DEFAULT_PURCHASE_STAGES[i + 1] if i + 1 < len(DEFAULT_PURCHASE_STAGES) else "approved"
    return "approved"


def _stage_label(stage: str) -> str:
    return STAGE_LABELS.get(stage, stage)


async def _after_submit(pr: dict, actor: dict, settings: dict, reason: str = "submitted") -> None:
    """Approvers of the first stage are told; pt.332 — when the Store Head raised it himself (step skipped) the person above him gets an FYI."""
    await alerts.notify_stage(pr, pr["status"], actor, settings, reason=reason)
    if pr["status"] in PR_STAGES and "pending_cluster_head" not in (pr.get("stages") or []) and alerts.store_head_self_raised(pr, await alerts.branch_heads()):
        await alerts.notify_store_head_fyi(pr, actor, settings)


async def _submit_fields(pr: dict, actor: dict, settings: Optional[dict] = None, again: bool = False, strict_reason: bool = False) -> tuple:
    """($set fields, extra history rows) for moving a draft into the chain. again=True (pt.644): the same for a request that is
    already waiting — the Line Manager(s) fixed when it was submitted stay.
    Department budget (Internal Control): over the approved yearly budget -> a reason is required (strict_reason: the person submitting)
    and the Chairman approves last."""
    heads = await alerts.branch_heads()
    settings = settings or await get_settings()
    # pt.283 — Category Head owners are read fresh from the category at submit time
    cat = await catalog.get_category(pr.get("category_id")) if pr.get("category_id") else None
    owners = [str(x) for x in ((cat or {}).get("owner_ids") or [])]
    validators = [str(x) for x in ((cat or {}).get("validator_ids") or []) if str(x) not in owners]  # pt.313 — technical validation before the Category Head
    # pt.305 — Line Manager / HOD approves the requester's NEED first (plain employees only)
    requester_id = str((pr.get("requested_by") or {}).get("employee_id") or "")
    lm_ids = [str(x) for x in pr["line_manager_ids"]] if again and pr.get("line_manager_ids") is not None else await _line_manager_ids(requester_id)
    # pt.284 — Department Head rule: a request tagged "for department X" is also approved by X's HOD
    dept_head = None
    extra_notes = []
    if pr.get("for_department"):
        from helpers.org import get_department_head
        dept_head = await get_department_head(pr["for_department"])
        if dept_head and str(dept_head) in lm_ids:
            extra_notes.append(f"{pr['for_department'].title()} Dept Head is the requester's Line Manager — approves once, at the Line Manager step")
            dept_head = None
        if dept_head and str(dept_head) != requester_id and str(dept_head) not in owners:
            owners.append(str(dept_head))
    head_label = "Category Head" if not dept_head else (f"{pr['for_department'].title()} Dept Head" if not (cat or {}).get("owner_ids") else "Category & Dept Heads")
    budget_ids = await _budget_people(pr, settings)   # pt.630 — head of the budget that pays · the requester's department head · the Finance head
    cluster_ids = await _cluster_head_ids(pr, heads, settings)
    snap = await budget.snapshot(pr, settings)  # pt.285 — over-budget flag travels with the request
    pr = {**pr, "category_owner_ids": owners, "line_manager_ids": lm_ids, "tech_validator_ids": validators, "budget_approver_ids": budget_ids, "cluster_head_ids": cluster_ids, "budget": snap}
    stages, skipped, notes = _build_stages(pr, settings, heads)
    notes = extra_notes + notes
    dept_chk, over_note = None, None
    if (pr.get("request_type") or "purchase") in ("purchase", "bill"):
        from routes.ic_budget import budget_check
        dept_chk = await budget_check(pr)
        if dept_chk.get("over"):
            why = (pr.get("over_budget_reason") or "").strip()
            if strict_reason and len(why) < 10:
                raise HTTPException(status_code=400, detail=f"{dept_chk['headline']}. Write why it is needed in \"Why over budget\" (10 characters at least): the Chairman approves it.")
            stages = [*stages, "pending_chairman"]
            over_note = f"{dept_chk['headline']} — Chairman approval added" + (f". Reason: {why}" if why else " (no reason given: raised by the system)")
    ts = _now()
    upd = {"status": stages[0], "stages": stages, "submitted_at": ts, "stage_entered_at": ts, "updated_at": ts, "skipped_stages": skipped,
           "category_owner_ids": owners, "line_manager_ids": lm_ids, "tech_validator_ids": [v for v in validators if v != requester_id], "dept_head_id": str(dept_head) if dept_head else None, "category_head_label": head_label,
           "budget_approver_ids": budget_ids, "cluster_head_ids": cluster_ids if "pending_cluster_head" in stages else [],
           "budget": snap, "dept_budget": dept_chk, "budget_department": (dept_chk or {}).get("department"),
           "issuer_ids": sorted({*owners, *[str(x) for x in (settings.get("issue_ids") or [])]}) if pr.get("request_type") == "issue" else []}
    hist = [_hist(actor, "submitted")]
    if over_note:
        hist.append({"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "over_department_budget", "note": over_note})
    if (upd["budget"] or {}).get("over"):
        hist.append({"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "over_budget", "note": upd["budget"]["headline"]})
    for n in notes:
        hist.append({"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "stage_skipped", "note": n})
    return upd, hist


ROUTE_KEYS = ("request_type", "category_id", "for_department", "branch", "est_total")   # what decides who approves and which steps a request takes
_SYSTEM = {"employee_id": "system", "name": "Nishka One"}


def _route_changed(pr: dict, upd: dict) -> bool:
    norm = lambda k, v: _r2(v) if k == "est_total" else (v or "purchase") if k == "request_type" else str(v or "").strip().upper() if k in ("for_department", "branch") else (v or "")   # noqa: E731
    return any(k in upd and norm(k, upd[k]) != norm(k, pr.get(k)) for k in ROUTE_KEYS)


def _pr_stage_label(pr: dict, stage: Optional[str] = None) -> str:
    """pt.644 — the Category Head step by its own name on this request ('Administration Dept Head approval')."""
    st = stage or pr.get("status")
    if st == "pending_category_head" and pr.get("category_head_label"):
        return f"{pr['category_head_label']} approval"
    return _stage_label(st)


async def _reroute(pr: dict, was: dict, actor: dict, settings: dict, why: str = "Changed while it waits for approval") -> tuple:
    """pt.644 — a WAITING request was changed (pr = as it is now, was = as it was): who approves it and which steps it takes are
    worked out again for what it is now — a store issue turned into a bill no longer goes to the HO store, and the department head
    stays on the Category Head step. Steps approved since it was submitted stay approved; it waits at the first step still to
    be given. → ($set fields, history rows, True when the people of the step it now waits at must be told)."""
    s_upd, _ = await _submit_fields(pr, actor, settings, again=True)
    stages = s_upd["stages"]
    since = str(was.get("submitted_at") or "")
    done = {LEGACY_STAGE_MAP.get(a.get("stage"), a.get("stage")) for a in was.get("approvals") or [] if a.get("action") == "approved" and str(a.get("at") or "") >= since}
    status = next((s for s in stages if s not in done), stages[-1])
    upd = {k: v for k, v in s_upd.items() if k not in ("status", "submitted_at", "stage_entered_at", "updated_at")}
    now = {**pr, **upd, "status": status}
    ids = lambda people: {str(x.get("employee_id")) for x in people if x.get("employee_id")}   # noqa: E731
    before, after = await asyncio.gather(alerts.stage_approvers(was.get("status"), settings, was), alerts.stage_approvers(status, settings, now))
    moved = status != was.get("status")
    if moved:
        upd.update({"status": status, "stage_entered_at": _now()})
    if not (moved or stages != list(was.get("stages") or []) or ids(before) != ids(after)):
        return upd, [], False
    names = ", ".join(p.get("name") or str(p.get("employee_id")) for p in after[:4])
    steps = " → ".join(_pr_stage_label(now, s).replace(" approval", "").replace(" / HOD", "") for s in stages)
    note = f"{why} — approval steps now: {steps}. Waiting at {_pr_stage_label(now).replace(' approval', '')}" + (f" ({names})" if names else "")
    return upd, [{"at": _now(), "by": _SYSTEM, "action": "approval_steps_updated", "note": note}], bool(moved or ids(after) - ids(before))


async def repair_routes() -> list:
    """pt.644 — requests changed while they waited, before the route was re-built on every such change: a bill / purchase still on
    the store-issue chain (or the other way round), or waiting at the Category Head step with nobody on it. Each is put right
    once (nothing matches afterwards) and the people of the step it waits at are told. → the request numbers put right."""
    settings, fixed = await get_settings(), []
    stuck = {"status": {"$in": list(PR_STAGES)}, "stages.0": {"$exists": True}, "$or": [
        {"request_type": "issue", "stages": {"$ne": "pending_issue"}}, {"request_type": {"$ne": "issue"}, "stages": "pending_issue"},
        {"status": "pending_category_head", "category_owner_ids.0": {"$exists": False}}]}
    async for pr in db.proc_requisitions.find(stuck, {"_id": 0}):
        try:
            upd, rows, _ = await _reroute(pr, pr, _SYSTEM, settings, why="This request was changed while it waited")
            res = await db.proc_requisitions.update_one({"pr_id": pr["pr_id"], "status": pr["status"], "stages": pr["stages"]}, {"$set": {**upd, "updated_at": _now()}, "$push": {"history": {"$each": rows}}})
            if not res.modified_count:
                continue   # another worker did it
            fresh = await db.proc_requisitions.find_one({"pr_id": pr["pr_id"]}, {"_id": 0})
            await _audit(_SYSTEM, "pr_rerouted", "requisition", pr["pr_id"], pr.get("number"), (rows[0]["note"] if rows else "")[:300], pr.get("branch"))
            alerts.kick(alerts.notify_stage(fresh, fresh["status"], None, settings, reason="resubmitted"))
            fixed.append(pr.get("number"))
        except Exception as e:  # noqa: BLE001 — one odd request never stops the rest
            logger.warning(f"[procurement] route repair skipped {pr.get('number')}: {e}")
    if fixed:
        logger.info(f"[procurement] approval route re-built for {', '.join(str(n) for n in fixed)}")
    return fixed


async def _head_step(pr: dict) -> Optional[dict]:
    """pt.644 — the Category Head step of THIS request in plain words: who it is, and where each of them is set."""
    cat = (await catalog.get_category(pr.get("category_id")) if pr.get("category_id") else None) or {}
    dept, head_id = str(pr.get("for_department") or "").strip().upper(), str(pr.get("dept_head_id") or "")
    ids = [str(x) for x in cat.get("owner_ids") or []]
    by = {u["employee_id"]: u.get("name") or u["employee_id"] async for u in db.users.find({"employee_id": {"$in": [*ids, head_id]}}, {"_id": 0, "employee_id": 1, "name": 1})} if (ids or head_id) else {}
    who = lambda i: {"employee_id": i, "name": by.get(i) or i}   # noqa: E731
    cname = cat.get("name") or pr.get("category_name") or "this category"
    text = []
    if dept and head_id:
        text.append(f"{who(head_id)['name']} ({head_id}) is the head of {dept} — this request is for that department. Change it in the portal: Masters → Departments → {dept} → HOD.")
    elif dept:
        text.append(f"{dept} has no separate head on this request (none is set, or the head is the requester or already approved as Line Manager). Set it in the portal: Masters → Departments → {dept} → HOD.")
    text.append((f"Category Head of {cname}: " + ", ".join(f"{who(i)['name']} ({i})" for i in ids) + "." if ids else f"{cname} has no Category Head.")
                + f" Change it in Procurement → Settings → Request categories → {cname}.")
    return {"label": pr.get("category_head_label") or "Category Head", "department": dept or None, "dept_head": who(head_id) if head_id else None, "category": cname,
            "category_heads": [who(i) for i in ids], "text": text, "where": " ".join(text)}


@router.get("/requisitions")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def list_requisitions(request: Request, status: Optional[str] = None, branch: Optional[str] = None, mine: bool = False, q: Optional[str] = None, limit: int = 200,
                            category_id: Optional[str] = None, department: Optional[str] = None, approved_month: Optional[str] = None, request_type: Optional[str] = None):
    actor, settings, caps = await _ctx(request)
    filt = {}
    scope = await _visible_scope(actor, caps)   # pt.514 — requester, approvers, PO team, store heads
    if status:
        filt["status"] = {"$in": status.split(",")}
    if branch:
        filt["branch"] = branch.upper()
    if mine:
        filt["requested_by.employee_id"] = str(actor.get("employee_id"))
    # pt.284 — drill-down filters from the spend card
    if category_id:
        filt["category_id"] = category_id.lower()
    if request_type:
        filt["request_type"] = {"$in": request_type.split(",")}
    if department:
        d = department.upper()
        filt.setdefault("$and", []).append({"$or": [{"for_department": d}, {"for_department": {"$in": ["", None]}, "department": d}]} if d != "UNASSIGNED" else {"for_department": {"$in": ["", None]}, "department": {"$in": ["", None]}})
    if approved_month and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", approved_month):
        filt["approved_at"] = {"$regex": f"^{approved_month}"}
    if q:
        filt["$or"] = [{"number": {"$regex": q, "$options": "i"}}, {"lines.description": {"$regex": q, "$options": "i"}}, {"requested_by.name": {"$regex": q, "$options": "i"}}]
    if category_id and approved_month and scope is not None and not branch and not (actor.get("_vis") or {}).get("own_only"):  # pt.500 — spend drill-down: a category viewer sees it in every store
        vis = _spend_scope(actor, caps, await catalog.list_categories(include_inactive=True), settings)
        if vis is None or category_id.lower() in vis["categories"]:
            scope = None
    if scope is not None:
        filt.setdefault("$and", []).append(scope)
    rows = await db.proc_requisitions.find(filt, {"_id": 0, "history": 0}).sort("created_at", -1).to_list(max(1, min(limit, 1000)))
    heads = await alerts.branch_heads()
    me = str(actor.get("employee_id") or "")
    po_ids = [r["po_id"] for r in rows if r.get("po_id")]   # pt.570 — the PO's supplier, so search finds a request by supplier
    po_sup = {p["po_id"]: (p.get("supplier") or {}).get("name") or "" async for p in db.proc_purchase_orders.find({"po_id": {"$in": po_ids}}, {"_id": 0, "po_id": 1, "supplier.name": 1})} if po_ids else {}
    for r in rows:
        r["po_supplier"] = po_sup.get(r.get("po_id") or "", "")
        r["can_act"] = _can_act(r, caps, actor, heads)
        r["acting_on_behalf"] = bool(r["can_act"] and caps["admin"] and not _can_act(r, caps, actor, heads, own=True))  # pt.314
        r["stage_label"] = _pr_stage_label(r)
        r["type_label"] = TYPE_LABELS.get(r.get("request_type") or "purchase", "Purchase")
        r.update(alerts.aging_info(r, settings))
        # pt.424 — in-app Requests list: status wording, chain dots, one-line summary, mine flag
        r["status_label"] = _pr_status_label(r)
        r["steps"] = _pr_steps(r, settings)
        r["lines_brief"] = " · ".join(f"{l.get('description') or ''}{' ×' + str(int(l['qty'])) if l.get('qty') and float(l['qty']) != 1 else ''}" for l in (r.get("lines") or [])[:3]) or r.get("justification") or ""
        r["is_mine"] = (r.get("requested_by") or {}).get("employee_id") == me
    return {"requisitions": rows}


_SIMILAR_STOP = {"for", "the", "and", "with", "pcs", "nos", "new", "item", "items", "per", "each", "from", "store", "please"}


@router.get("/requisitions/similar")
async def similar_requisitions(request: Request, q: str = "", exclude: str = ""):
    """pt.502 — warn while a new request is filled in: open requests (any store) already carrying the same items.
    q = item descriptions separated by '|'. A line matches when most of its words (3+ letters) appear in an open request's line."""
    actor, _settings, caps = await _ctx(request)
    me = str(actor.get("employee_id") or "")
    scope = _branch_filter(actor, caps)  # the stores this person can already see requests for (procurement / admins: all)
    out, seen = [], set()
    for text in [t.strip() for t in (q or "").split("|") if t.strip()][:10]:
        words = list(dict.fromkeys(w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3 and w not in _SIMILAR_STOP))[:6]
        if not words:
            continue
        need = len(words) if len(words) <= 2 else max(2, -(-len(words) * 3 // 5))
        filt = {"pr_id": {"$ne": exclude}, "lines.description": {"$regex": "|".join(re.escape(w) for w in words), "$options": "i"},
                "$or": [{"status": {"$in": [*PR_STAGES, "approved", "po_created"]}}, {"status": "draft", "requested_by.employee_id": me}]}
        if "branch" in scope:
            filt["$and"] = [{"$or": [{"branch": scope["branch"]}, {"requested_by.employee_id": me}]}]
        async for pr in db.proc_requisitions.find(filt, {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "status": 1, "lines.description": 1, "lines.qty": 1, "requested_by.name": 1, "created_at": 1, "po_number": 1}).sort("created_at", -1).limit(40):
            if pr["pr_id"] in seen:
                continue
            for ln in pr.get("lines") or []:
                desc = str(ln.get("description") or "")
                if sum(1 for w in words if w in desc.lower()) >= need:
                    seen.add(pr["pr_id"])
                    out.append({"pr_id": pr["pr_id"], "number": pr["number"], "branch": pr.get("branch"), "status": pr["status"],
                                "status_label": _stage_label(pr["status"]) if pr["status"] in PR_STAGES else {"approved": "Approved — PO pending", "po_created": f"PO {pr.get('po_number') or ''} raised", "draft": "Your draft"}.get(pr["status"], pr["status"]),
                                "item": desc, "qty": ln.get("qty"), "you_typed": text, "requested_by": ((pr.get("requested_by") or {}).get("name") or "").split(" ")[0].title(),
                                "created_at": pr.get("created_at")})
                    break
    return {"matches": out[:8]}



# ─────────────────────────────── pt.279 — "Hold reorders" notes from Stock Turn ───────────────────────────────
HOLDS = "proc_reorder_holds"


def _hold_key(branch: str, category: str) -> dict:
    return {"branch": (branch or "").strip().upper(), "category": (category or "").strip().upper(), "active": True}


async def _active_holds(branch: Optional[str] = None) -> list:
    q = {"active": True, **({"branch": branch.strip().upper()} if branch else {})}
    return await db[HOLDS].find(q, {"_id": 0}).sort([("branch", 1), ("category", 1)]).to_list(500)


async def _hold_warnings(branch: str, lines: list, stock_category: Optional[str] = None) -> list:
    """Active holds for `branch` whose category appears in a line description (or is the PR's stock-review category)."""
    holds = await _active_holds(branch)
    if not holds:
        return []
    texts = [str(l.get("description") or "").upper() for l in lines]
    out = []
    for h in holds:
        cat = h["category"]
        words = [w for w in cat.replace("-", " ").split() if len(w) > 2]
        hit = (stock_category or "").upper() == cat or any(cat in t or (words and all(w in t for w in words)) for t in texts)
        if hit:
            out.append({"hold_id": h["hold_id"], "category": cat, "note": h.get("note") or "", "by_name": h.get("by_name") or h.get("by"), "at": h.get("at")})
    return out


@router.get("/reorder-holds")
async def list_reorder_holds(request: Request, branch: Optional[str] = None):
    """Active 'Hold reorders' notes (store-scoped for store users, chain-wide for procurement/leadership)."""
    actor, settings, caps = await _ctx(request)
    scope = _branch_filter(actor, caps)
    rows = await _active_holds(branch)
    if scope:
        b = scope["branch"]
        allowed = {str(x).upper() for x in b["$in"]} if isinstance(b, dict) else set()
        rows = [r for r in rows if r["branch"] in allowed]
    return {"holds": rows, "can_manage": bool(caps["procurement"] or caps["admin"])}


@router.post("/reorder-holds")
async def put_reorder_hold(body: HoldIn, request: Request):
    """Create/replace the hold for branch+category (procurement team & admins)."""
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the procurement team can put reorders on hold")
    key = _hold_key(body.branch, body.category)
    if not key["branch"] or not key["category"]:
        raise HTTPException(status_code=400, detail="Branch and category are required")
    until = (body.until or "").strip() or None
    if until:
        try:
            u_d = datetime.strptime(until, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Hold-until date must be YYYY-MM-DD")
        if u_d < (datetime.now(timezone.utc) + timedelta(hours=4)).date():
            raise HTTPException(status_code=400, detail="Hold-until date cannot be in the past")
        until = u_d.isoformat()
    now = _now()
    await db[HOLDS].update_many({**key}, {"$set": {"active": False, "released_at": now, "released_by": _who(actor), "release_reason": "replaced"}})
    doc = {"hold_id": str(uuid.uuid4()), **key, "note": (body.note or "").strip()[:300], "until": until, "by": str(actor.get("employee_id")), "by_name": actor.get("name"), "at": now}
    await db[HOLDS].insert_one(doc)
    await _audit(actor, "reorder_hold_set", "reorder_hold", doc["hold_id"], f"{key['branch']} · {key['category']}", doc["note"], key["branch"])
    return _clean(doc)


@router.delete("/reorder-holds/{hold_id}")
async def release_reorder_hold(hold_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the procurement team can release a hold")
    h = await db[HOLDS].find_one({"hold_id": hold_id, "active": True}, {"_id": 0})
    if not h:
        raise HTTPException(status_code=404, detail="Hold not found or already released")
    await db[HOLDS].update_one({"hold_id": hold_id}, {"$set": {"active": False, "released_at": _now(), "released_by": _who(actor), "release_reason": "released"}})
    await _audit(actor, "reorder_hold_released", "reorder_hold", hold_id, f"{h['branch']} · {h['category']}", h.get("note") or "", h["branch"])
    return {"ok": True, "hold_id": hold_id}


@router.get("/reorder-holds/report")
async def reorder_holds_report(request: Request):
    """pt.280 — every active hold with age, until/days-left and the requisitions that hit it; plus recent releases."""
    actor, settings, caps = await _ctx(request)
    await page_rules.require_page(actor, caps, settings, "/holds")   # pt.564 — default: procurement, finance, admins
    today = (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    hits: dict = {}
    async for pr in db.proc_requisitions.find({"reorder_hold_warnings.0": {"$exists": True}}, {"_id": 0, "pr_id": 1, "number": 1, "status": 1, "created_at": 1, "requested_by": 1, "reorder_hold_warnings": 1, "est_total": 1}):
        for w in pr.get("reorder_hold_warnings") or []:
            hits.setdefault(w.get("hold_id"), []).append({"pr_id": pr["pr_id"], "number": pr.get("number"), "status": pr.get("status"), "created_at": pr.get("created_at"),
                                                          "requested_by": (pr.get("requested_by") or {}).get("name"), "est_total": pr.get("est_total")})
    rows = []
    for h in await _active_holds():
        at = h.get("at") or ""
        try:
            age = (today - datetime.fromisoformat(str(at).replace("Z", "+00:00")).date()).days
        except ValueError:
            age = None
        until = h.get("until")
        rows.append({**h, "age_days": age, "days_left": (datetime.strptime(until, "%Y-%m-%d").date() - today).days if until else None,
                     "prs": sorted(hits.get(h["hold_id"], []), key=lambda x: x.get("created_at") or "", reverse=True)})
    rows.sort(key=lambda r: (r.get("days_left") if r.get("days_left") is not None else 9999, -(r.get("age_days") or 0)))
    released = await db[HOLDS].find({"active": False}, {"_id": 0}).sort("released_at", -1).to_list(20)
    for r in released:
        r["prs"] = hits.get(r["hold_id"], [])
    return {"holds": rows, "released": released, "today": today.isoformat(), "can_manage": bool(caps["procurement"] or caps["admin"])}


@router.post("/notify-test")
async def notify_test(request: Request):
    """pt.280 — one-off 'approval alerts are live' WhatsApp + in-app to every named approver and the procurement team (admin only)."""
    actor, settings, caps = await _ctx(request)
    if not caps["admin"]:
        raise HTTPException(status_code=403, detail="Only an admin can send the approver test alert")
    return await alerts.send_approver_test(settings, actor)


@router.post("/requisitions")
async def create_requisition(body: RequisitionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    branch = (body.branch or "").strip().upper()
    if not branch:
        raise HTTPException(status_code=400, detail="Branch is required")
    if not caps["all_branches"]:
        allowed = {str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b}
        if branch not in allowed:
            raise HTTPException(status_code=403, detail=f"You can only raise requisitions for your own store ({', '.join(sorted(allowed)) or 'none'})")
    return await create_pr(body, actor, settings)


async def create_pr(body: RequisitionIn, actor: dict, settings: dict, by: Optional[dict] = None, extra: Optional[dict] = None, note: str = "") -> dict:
    """The request itself: numbered, saved and — with submit — sent into its approval chain. actor = the requester; by = who made
    it when that is not the requester (pt.645 — a subscription's monthly bill, raised by itself or with one tap)."""
    branch = (body.branch or "").strip().upper()
    req = await _request_fields(body, actor, settings)
    lines, total = req["lines"], req["est_total"]
    doc = {
        "pr_id": str(uuid.uuid4()), "number": await next_number("PR"), "branch": branch,
        "department": (body.department or actor.get("department") or "").upper(),
        "requested_by": _who(actor), "needed_by": body.needed_by, "priority": (body.priority or "normal").lower(),
        "justification": body.justification or "", "lines": lines, "est_total": total,
        "status": "draft", "approvals": [], "selected_quotation_id": None, "po_id": None, "po_number": None,
        "created_at": _now(), "updated_at": _now(), "history": [_hist(by or actor, "created", note)],
        **{k: v for k, v in req.items() if k not in ("lines", "est_total")}, **(extra or {}),
    }
    doc["attachments"] = await catalog.claim_attachments(body.attachment_ids or [], doc["pr_id"], actor)
    if doc["attachments"]:
        doc["history"].append(_hist(actor, "attachment_added", ", ".join(a["name"] for a in doc["attachments"])))
    if body.stock_review and isinstance(body.stock_review, dict):
        doc["stock_review"] = {k: body.stock_review.get(k) for k in ("category", "turn", "goal", "avg_stock", "proposal", "unit", "from", "to", "status") if body.stock_review.get(k) is not None}
    # pt.279 — flag lines that hit an active "Hold reorders" note for this store (approvers see it on the PR)
    doc["reorder_hold_warnings"] = await _hold_warnings(branch, lines, (doc.get("stock_review") or {}).get("category"))
    if doc["reorder_hold_warnings"]:
        doc["history"].append(_hist({"employee_id": "system", "name": "Nishka One"}, "reorder_hold_flagged", "; ".join(f"{w['category']} on hold — {w['note'] or 'no note'} ({w['by_name']})" for w in doc["reorder_hold_warnings"])))
    if body.submit:
        upd, hist = await _submit_fields(doc, by or actor, settings, strict_reason=True)
        doc.update(upd)
        doc["history"].extend(hist)
    await db.proc_requisitions.insert_one(doc)
    await _audit(by or actor, "pr_submitted" if body.submit else "pr_created", "requisition", doc["pr_id"], doc["number"], f"{doc['type_label']} · {branch} · {fx.pr_money(doc)}" + (f" · {note}" if note else ""), branch)
    doc = _clean(doc)
    if body.submit:
        alerts.kick(_after_submit(doc, by or actor, settings))
    return doc


async def _get_pr(pr_id: str, actor: dict, caps: dict) -> dict:
    pr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    if not pr:
        raise HTTPException(status_code=404, detail="Requisition not found")
    pr["po_issuer_ids"] = await alerts.po_issuer_ids_for(pr.get("category_id"))   # pt.320 — category's named PO owners (live, not snapshotted)
    own_only = (actor.get("_vis") or {}).get("own_only")
    if not _sees_pr(pr, actor, caps, [] if own_only else pr["po_issuer_ids"], await _po_category_ids(str(actor.get("employee_id") or "")) if not (caps["sees_all"] or own_only) else None):
        ps = await pay_scope(actor, caps)   # pt.555 — a payer opens the bill / request behind a payment she makes (only once it is payable)
        if not (ps and pr_id in ps["pr_ids"] and pr.get("status") in PAY_PHASE):
            raise HTTPException(status_code=403, detail="Only the requester, the approvers and the PO team can open this request")
    return pr


@router.get("/requisitions/{pr_id}")
async def get_requisition(pr_id: str, request: Request):
    actor, settings, caps = await _ctx(request, watcher_of=pr_id)
    pr = await _get_pr(pr_id, actor, caps)
    quotes = await db.proc_quotations.find({"pr_id": pr_id}, {"_id": 0}).sort("total", 1).to_list(50)
    for q in quotes:
        q["vs_approved"] = quote_variance(pr, q)   # quotation vs the approved amount — shown, never blocked
    pr["quotations"] = quotes
    heads = await alerts.branch_heads()
    pr["can_act"] = _can_act(pr, caps, actor, heads)
    pr["acting_on_behalf"] = bool(pr["can_act"] and caps["admin"] and not _can_act(pr, caps, actor, heads, own=True))  # pt.313 — admin override, labelled as such
    pr["can_source"] = _can_source(pr, caps, actor)  # pt.307 — procurement team or this category's head (quotes / PO / estimate edits)
    _buy = (pr.get("request_type") or "purchase") == "purchase" and not pr.get("po_id") and not (pr.get("external_po") or {}).get("po_number")
    pr["can_scan_quote"] = bool(pr["can_source"] and _buy and pr["status"] in (*PR_STAGES, "approved"))   # scan the supplier's quotation onto THIS request
    pr["po_ready"] = bool(pr["can_source"] and _buy and pr["status"] == "approved")                        # approved → this person raises the PO
    if (pr.get("bill") or {}).get("bank") and (pr.get("bill") or {}).get("supplier_id"):   # pt.556 — bank on the bill vs the supplier card
        from routes.procurement_bankcheck import state as bank_state
        pr["bank_check"] = await bank_state(pr["bill"]["supplier_id"], pr["bill"]["bank"])
    if pr["status"] in ("draft", *PR_STAGES):
        pr["budget"] = await budget.snapshot(pr, settings)  # live while the request is open; frozen once decided
    pr["budget_name"] = budget.paying_name(pr)   # pt.630 — the budget it is paid from; its approvers / Procurement may move it
    pr["can_move_budget"] = budget.can_move(pr, actor, caps, heads)
    pr["budget_choices"] = [{"category_id": c["category_id"], "name": c["name"]} for c in await catalog.list_categories() if c["category_id"] != budget.paying(pr)] if pr["can_move_budget"] else []
    from routes import procurement_topups as topups   # pt.556 — budget top-up requests
    pr["budget_topups"], pr["can_request_topup"] = await topups.for_pr(pr, actor, caps, settings)
    from routes import procurement_payreq as payreq
    pr["po_pay"] = await payreq.pr_hint(pr, actor, caps, settings)   # pt.566 — PO issued → ask Accounts for the payment on the PO
    pr["post_approval"] = _post_approval_caps(pr, caps, actor)  # pt.313 — PO / goods / invoice / bill steps in the same request
    pr["can_set_supply_kind"] = await _can_set_supply_kind(pr, actor, caps)   # pt.590
    pr["stage_label"] = _pr_stage_label(pr)
    pr["head_step"] = await _head_step(pr) if pr["status"] == "pending_category_head" else None   # pt.644 — who that step is, and where it is set
    pr["status_label"] = _pr_status_label(pr)  # pt.424 — in-app detail
    pr["is_owner"] = pr["requested_by"]["employee_id"] == str(actor.get("employee_id"))
    from routes.procurement_handover import can_hand_over   # pt.624 — the person it is under, or an admin
    pr["can_hand_over"] = can_hand_over(pr, actor, caps)
    pr["steps"] = _pr_steps(pr, settings)
    pr["chain"] = _pr_chain(pr, settings)
    pr["type_label"] = TYPE_LABELS.get(pr.get("request_type") or "purchase", "Purchase")
    pr["category_owners"] = await db.users.find({"employee_id": {"$in": pr.get("category_owner_ids") or []}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}).to_list(10) if pr.get("category_owner_ids") else []
    # pt.320 — who raises the PO for this request (category's named PO owners, else the Procurement team)
    pr["po_issuers"] = [{"employee_id": p["employee_id"], "name": p["name"]} for p in await alerts.po_team(pr, settings)]
    pr["po_by_category"] = bool(pr["po_issuer_ids"])
    pr["tech_validators"] = await db.users.find({"employee_id": {"$in": pr.get("tech_validator_ids") or []}}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1}).to_list(10) if pr.get("tech_validator_ids") else []
    # pt.314 — who the current step is waiting on (shown on the request; admins see it next to 'Approve on behalf')
    pr["waiting_on"] = [{"employee_id": x.get("employee_id"), "name": x.get("name")} for x in await alerts.stage_approvers(pr["status"], settings, pr)][:6] if pr["status"] in PR_STAGES else []
    pr["can_resend_approval"] = bool(pr["waiting_on"] and (caps["admin"] or caps["procurement"] or pr["is_owner"]))   # pt.572
    await setup.enrich(pr, actor, caps)  # pt.316 — setup tickets (live status) + can_raise
    pr.update(alerts.aging_info(pr, settings))
    try:   # pt.626 — what the approvers of the present step were sent, and did it go
        from routes.procurement_approver_told import told as _approver_told
        pr["approver_told"] = await _approver_told(pr, pr["waiting_on"])
    except Exception as e:  # noqa: BLE001
        logger.warning("[proc] approver alerts failed for %s: %s", pr_id, e)
        pr["approver_told"] = None
    pr["notifications"] = await db[alerts.NOTIFY_LOG].find({"pr_id": pr_id}, {"_id": 0, "message": 0}).sort("at", -1).to_list(12)
    # pt.317 — WhatsApp delivery ticks per recipient (send log paired with provider receipts), matched to the alert by time
    try:
        from routes.whatsapp_delivery import ticks_by_employee, receipts_connected, can_see_delivery
        ticks = await ticks_by_employee(pr_id) if can_see_delivery(actor) else {}  # pt.516 — 007 + SuperAdmin only
        if ticks:
            for n in pr["notifications"]:
                for rc in n.get("recipients") or []:
                    cands = [x for x in ticks.get(rc.get("employee_id"), []) if abs((datetime.fromisoformat(x["sent_at"]) - datetime.fromisoformat(n["at"])).total_seconds()) < 180]
                    if cands:
                        rc["wa_delivery"] = cands[0]
        pr["wa_receipts_connected"] = (await receipts_connected())["connected"]
    except Exception as e:  # noqa: BLE001
        logger.warning("[proc] wa ticks failed: %s", e)
    if pr.get("po_id"):
        pr["po"] = await db.proc_purchase_orders.find_one({"po_id": pr["po_id"]}, {"_id": 0, "history": 0})
        if pr["po"]:  # pt.435 — the app offers "Receive by photo" to the store manager / procurement on an issued PO
            pr["po"]["can_receive"] = pr["po"]["status"] in ("issued", "partially_received") and bool(caps["procurement"] or caps["manager"] or caps["admin"])
            pr["po"]["can_set_po_date"] = pr["po"]["status"] in PO_DATE_STATUSES and bool(caps["po_date_editor"])   # pt.546 / pt.548 — phone app
            pr["po"]["po_date_resend"] = po_date_resend(pr["po"])
            pr["po"]["po_date_limit"] = po_date_limit(settings, str(pr["po"].get("created_at") or ""))   # pt.549
            from routes.procurement_po_approval import current_step as _po_step   # pt.572 — PO waiting for an approver → "Resend approval link"
            _cur = _po_step(pr["po"]) if pr["po"]["status"] == "draft" else None
            _ar, _ap = pr["po"].get("approval_resent") or {}, pr["po"].get("approval") or {}
            pr["po"]["approval_wait"] = {"name": _cur["name"], "label": _cur["label"], "can_resend": await can_manage_po(pr["po"], actor, caps),
                                         "resent": _ar if (_ar.get("step"), _ar.get("round")) == (_ap.get("current"), _ap.get("round")) else None} if _cur and _cur.get("employee_id") else None
    if pr.get("inv_id"):
        pr["invoice"] = await db.proc_invoices.find_one({"inv_id": pr["inv_id"]}, {"_id": 0, "history": 0, "lines": 0})
    pr["company_seal"] = pr.get("company_seal") is not False   # pt.552 — older requests: seal on
    for ln in pr.get("lines") or []:
        ln["ornament_text"] = fx.ornament_text(ln)
    return pr


@router.put("/requisitions/{pr_id}")
async def update_requisition(pr_id: str, body: RequisitionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    owner = pr["requested_by"]["employee_id"] == str(actor.get("employee_id"))
    if pr["status"] == "draft" and not (owner or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the requester can edit a draft")
    if pr["status"] in PR_STAGES and not (caps["procurement"] or caps["admin"] or _can_source(pr, caps, actor)):
        raise HTTPException(status_code=403, detail="Only procurement or the Category Head can edit a requisition that is in the approval chain")
    if pr["status"] not in ("draft", *PR_STAGES):
        raise HTTPException(status_code=400, detail=f"A requisition in status '{pr['status']}' can no longer be edited")
    req = await _request_fields(body, actor, settings, existing=pr)
    lines, total = req["lines"], req["est_total"]
    upd = {"lines": lines, "est_total": total, "needed_by": body.needed_by, "priority": (body.priority or "normal").lower(),
           "justification": body.justification or "", "department": (body.department or pr.get("department") or "").upper(), "updated_at": _now(),
           **{k: v for k, v in req.items() if k not in ("lines", "est_total")}}
    if caps["all_branches"]:
        upd["branch"] = (body.branch or pr["branch"]).upper()
    hist = [_hist(actor, "edited")]
    new_files = await catalog.claim_attachments(body.attachment_ids or [], pr_id, actor)
    if new_files:
        upd["attachments"] = [*(pr.get("attachments") or []), *new_files]
        hist.append(_hist(actor, "attachment_added", ", ".join(a["name"] for a in new_files)))
    waiting, tell = pr["status"] in PR_STAGES, False
    if body.submit and pr["status"] == "draft":
        s_upd, s_hist = await _submit_fields({**pr, **upd}, actor, strict_reason=True)
        upd.update(s_upd)
        hist.extend(s_hist)
    elif waiting and _route_changed(pr, upd):   # pt.644 — type / category / department / store / amount changed while it waits: its route is built again
        r_upd, r_hist, tell = await _reroute({**pr, **upd}, pr, actor, settings)
        upd.update(r_upd)
        hist.extend(r_hist)
    elif waiting:
        upd.pop("category_owner_ids", None)   # pt.644 — the people of the step stay as fixed at submit (the department head is one of them)
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": upd, "$push": {"history": {"$each": hist}}})
    await _audit(actor, "pr_submitted" if upd.get("status") and not waiting else "pr_edited", "requisition", pr_id, pr["number"], fx.pr_money({**pr, **upd}), pr["branch"])
    if upd.get("status") and not waiting:
        fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
        alerts.kick(_after_submit(fresh, actor, settings, reason="resubmitted" if any(a.get("action") == "returned" for a in pr.get("approvals") or []) else "submitted"))
    elif tell:   # it moved to another step, or other people give the step it waits at
        fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
        await _sync_linked_ticket(fresh, "stage", actor, "")
        alerts.kick(alerts.notify_stage(fresh, fresh["status"], actor, settings, reason="forwarded"))
    return await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/submit")
async def submit_requisition(pr_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if pr["status"] != "draft":
        raise HTTPException(status_code=400, detail="Only drafts can be submitted")
    if not (pr["requested_by"]["employee_id"] == str(actor.get("employee_id")) or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the requester can submit this draft")
    upd, hist = await _submit_fields(pr, actor, strict_reason=True)
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": upd, "$push": {"history": {"$each": hist}}})
    await _audit(actor, "pr_submitted", "requisition", pr_id, pr["number"], "", pr["branch"])
    fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    alerts.kick(_after_submit(fresh, actor, settings, reason="resubmitted" if any(a.get("action") == "returned" for a in pr.get("approvals") or []) else "submitted"))
    return await get_requisition(pr_id, request)


async def _finalize_bill(pr: dict, actor: dict, settings: dict) -> dict:
    """pt.283 — Finance's final approval of a bill request lands it in Invoices as APPROVED (ready to Mark paid)."""
    bill = pr.get("bill") or {}
    cur = fx.norm(pr.get("currency"))   # pt.555 — the invoice is paid in the bill's currency (USD bill → USD invoice, AED value kept)
    total = _r2(bill.get("amount_incl_vat") or (pr.get("est_total_fc") if cur != "AED" else pr.get("est_total")) or 0)
    vat = _r2(bill.get("vat_amount") or 0)
    ts = _now()
    line = (pr.get("lines") or [{}])[0]
    inv = {"inv_id": str(uuid.uuid4()), "number": await next_number("SINV"), "supplier_invoice_no": bill.get("bill_no") or pr["number"], "supplier_invoice_no_lc": str(bill.get("bill_no") or pr["number"]).lower(),
           "invoice_date": bill.get("bill_date"), "due_date": None, "po_id": None, "po_number": None, "pr_id": pr["pr_id"], "pr_number": pr["number"],
           "supplier_id": bill.get("supplier_id"), "supplier_name": bill.get("supplier_name") or "—", "branch": pr["branch"],
           "lines": [{"line_id": line.get("line_id") or str(uuid.uuid4())[:8], "description": line.get("description") or bill.get("description") or f"Bill {bill.get('bill_no')}", "qty": 1.0, "unit": "bill",
                      "unit_price": _r2(total - vat), "total": _r2(total - vat), "po_unit_price": None}],
           "subtotal": _r2(total - vat), "vat_amount": vat, "total": total, "currency": cur, "fx_per_aed": float(pr.get("fx_per_aed") or 1.0) if cur != "AED" else 1.0,
           "total_aed": fx.to_aed(total, cur, pr.get("fx_per_aed")), "notes": pr.get("justification") or "",
           "status": "approved", "approved_at": ts, "approved_by": _who(actor), "override_note": "",
           "match": {"ok": True, "issues": [], "tolerance_pct": float(settings.get("price_tolerance_pct") or 0), "source": "bill_request"},
           "source": "bill_request", "request_type": "bill", "category_id": pr.get("category_id"), "category_name": pr.get("category_name"), "for_department": pr.get("for_department"),
           "attachments": pr.get("attachments") or [], "requested_by": pr.get("requested_by"), "bank_on_bill": bank_check.clean(bill.get("bank")),   # pt.556
           "created_at": ts, "created_by": _who(actor), "history": [_hist(actor, "approved_via_requisition", f"{pr['number']} · approved through the requisition chain")]}
    from routes import procurement_bill_po as bill_po   # pt.560 — the approved bill also gets a PO record · pt.563 — e-mailed to the supplier for acceptance
    po = await bill_po.make(pr, inv, actor, settings)
    inv.update({"po_id": po["po_id"], "po_number": po["number"]})
    await db.proc_invoices.insert_one(inv)
    if inv["bank_on_bill"] and inv.get("supplier_id"):   # pt.556 — bank on the bill differs from the card → e-mail the alert address
        from routes.procurement_bankcheck import alert_mismatch
        alerts.kick(alert_mismatch(dict(inv), settings))
    await _audit(actor, "invoice_recorded", "invoice", inv["inv_id"], inv["number"], f"{inv['supplier_invoice_no']} · {inv['supplier_name']} · bill request {pr['number']}", pr["branch"])
    return _clean(inv)


async def _issue_stock(pr: dict, actor: dict, settings: dict) -> list:
    """Stock movement HO store → requesting store for catalogue lines (lines without an item_id are skipped)."""
    ho = str(settings.get("ho_branch") or "HO").upper()
    docs = []
    for ln in pr.get("lines") or []:
        if not ln.get("item_id"):
            continue
        item = await db.proc_items.find_one({"item_id": ln["item_id"]}, {"_id": 0})
        if not item:
            continue
        tid = str(uuid.uuid4())
        base = {"item_id": item["item_id"], "item_name": item["name"], "unit": item.get("unit"), "unit_cost": _r2(ln.get("est_unit_price") or item.get("default_price") or 0),
                "ref_type": "REQUISITION", "ref_id": pr["pr_id"], "ref_number": pr["number"], "at": _now(), "by": _who(actor), "reason": f"Issued against {pr['number']}", "transfer_id": tid}
        docs.append({**base, "mv_id": str(uuid.uuid4()), "type": "TRANSFER_OUT", "branch": ho, "to_branch": pr["branch"], "qty": float(ln.get("qty") or 0)})
        docs.append({**base, "mv_id": str(uuid.uuid4()), "type": "TRANSFER_IN", "branch": pr["branch"], "from_branch": ho, "qty": float(ln.get("qty") or 0)})
    if docs:
        await db.proc_stock_movements.insert_many(docs)
    return _clean(docs)


async def _finish_stage(pr_id: str, pr: dict, stage: str, actor: dict, settings: dict, note: str, post_stock: bool = True, caps: Optional[dict] = None, on_behalf: bool = False,
                        snap: Any = ..., heads: Optional[dict] = None) -> dict:
    """Shared by approve/issue: advance the chain, finalise by request type, notify → the request as saved."""
    if snap is ...:
        snap = await budget.snapshot(pr, settings)
    nxt = _next_stage(pr, settings, stage)
    # pt.306 — one person holding CONSECUTIVE stages (e.g. Line Manager + Budget + Finance) approves once
    cleared = [stage]
    if caps and stage != "pending_issue":
        heads = heads or await alerts.branch_heads()
        own = bool(caps.get("admin"))   # pt.514 — an admin's approval also clears the next steps that are really HIS (e.g. Javeed: Budget → Operations)
        while nxt in PR_STAGES and nxt != "pending_issue" and _can_act({**pr, "status": nxt}, caps, actor, heads, own=own):
            if nxt == "pending_finance" and snap and snap.get("over") and not (note or "").strip():
                break  # over budget: Finance must write the override note explicitly
            cleared.append(nxt)
            nxt = _next_stage(pr, settings, nxt)
    ts = _now()
    named = [{"employee_id": str(p.get("employee_id")), "name": p.get("name") or ""} for p in await alerts.stage_approvers(stage, settings, pr)
             if p.get("employee_id") and str(p.get("employee_id")) != str(actor.get("employee_id"))] if on_behalf else []   # pt.561 — PDFs show them, not the admin
    approvals = [{"stage": s, "stage_label": _stage_label(s), "action": "issued" if s == "pending_issue" else "approved", "by": _who(actor), "at": ts, "on_behalf": bool(on_behalf and i == 0),
                  **({"on_behalf_of": named[:3]} if on_behalf and i == 0 else {}),
                  "note": (note or "") if i == 0 else f"Also holds this stage — cleared with the {_stage_label(stage)}"} for i, s in enumerate(cleared)]
    upd = {"status": nxt, "updated_at": ts, "stage_entered_at": ts}
    hist = [_hist(actor, ("issued" if stage == "pending_issue" else f"approved:{stage}"), (f"Approved on behalf of the named approver (admin override). {note or ''}".strip() if on_behalf else note or ""))]
    for s in cleared[1:]:
        hist.append({"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "stage_auto_cleared", "note": f"{_who(actor)['name'] or 'Approver'} also holds {_stage_label(s)} — cleared with the same approval"})
    # pt.285 — refresh the budget flag as the request moves; Finance approving over budget records the override
    upd["budget"] = snap
    if snap and snap.get("over") and "pending_finance" in cleared:
        upd["budget_override"] = {"note": note or "", "by": _who(actor), "at": ts, "headline": snap["headline"], "over_by": max(l["over_by"] for l in snap["lines"])}
        hist.append(_hist(actor, "budget_override", f"{snap['headline']} — override: {note}"))
    if nxt == "approved":
        upd["approved_at"] = _now()
        upd["approved_est_total"] = _r2(pr.get("est_total"))  # pt.352 — the estimate the chain approved; the PO audit compares against it
    elif nxt == "invoice_created":
        upd["approved_at"] = _now()
        inv = await _finalize_bill(pr, actor, settings)
        upd.update({"inv_id": inv["inv_id"], "inv_number": inv["number"], "po_id": inv.get("po_id"), "po_number": inv.get("po_number")})
        hist.append(_hist({"employee_id": "system", "name": "Nishka One"}, "invoice_created", f"{inv['number']} created in Invoices — approved, ready for payment · bill PO {inv.get('po_number')}"))
    elif nxt == "issued":
        upd["issued_at"] = _now()
        upd["issued_by"] = _who(actor)
        moves = await _issue_stock(pr, actor, settings) if post_stock else []
        upd["stock_movements"] = [m["mv_id"] for m in moves]
        if moves:
            hist.append(_hist({"employee_id": "system", "name": "Nishka One"}, "stock_transferred", f"{len(moves) // 2} catalogue item(s) moved {settings.get('ho_branch') or 'HO'} → {pr['branch']}"))
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": upd, "$push": {"approvals": {"$each": approvals}, "history": {"$each": hist}}})
    _, fresh = await asyncio.gather(
        _audit(actor, "pr_issued" if stage == "pending_issue" else "pr_approved", "requisition", pr_id, pr["number"], " → ".join([_stage_label(s) for s in cleared] + [nxt.replace('_', ' ')]), pr["branch"]),
        db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0}))
    await _sync_linked_ticket(fresh, "stage", actor, note or "")
    if nxt == "invoice_created" and fresh.get("po_id"):   # pt.563 — the bill's PO goes to the supplier for acceptance at once
        alerts.kick(po_docs.auto_send_bill_po(fresh["po_id"]))
    if nxt in PR_STAGES:
        alerts.kick(alerts.notify_stage(fresh, nxt, actor, settings, reason="forwarded"))
        last = (pr.get("approvals") or [{}])[-1]   # pt.514 — the same approver clicking several steps in a row → the requester hears once
        same_run = (last.get("action") == "approved" and str((last.get("by") or {}).get("employee_id")) == str(actor.get("employee_id"))
                    and (datetime.now(timezone.utc) - datetime.fromisoformat(str(last.get("at")).replace("Z", "+00:00"))).total_seconds() < 600) if last.get("at") else False
        if not same_run:
            alerts.kick(alerts.notify_requester(fresh, "approved_stage", actor, settings, note or ""))
    elif nxt == "invoice_created":
        alerts.kick(alerts.notify_requester(fresh, "bill_approved", actor, settings, note or ""))
    elif nxt == "issued":
        alerts.kick(alerts.notify_requester(fresh, "issued", actor, settings, note or ""))
    else:
        await setup.auto_on_approved(fresh, actor, settings)  # pt.316 — IT purchase approved → Helpdesk setup ticket for IT
        alerts.kick(alerts.notify_requester(fresh, "approved_final", actor, settings, note or ""))
        if fresh.get("auto_po") and not fresh.get("po_id"):  # pt.434 — scanned quotation: the PO is raised the moment the chain approves
            from routes.procurement_quotescan import auto_po_on_approval
            await auto_po_on_approval(fresh, actor, settings)
        else:
            alerts.kick(alerts.notify_ready_for_po(fresh, actor, settings))
    return fresh


def _brief(pr: dict) -> dict:
    """pt.573 — `?brief=1`: what the phone cards show after an action (the full detail costs ~20 more database trips)."""
    return {"pr_id": pr["pr_id"], "number": pr.get("number"), "status": pr.get("status"), "status_label": _pr_status_label(pr),
            "stage_label": _pr_stage_label(pr), "inv_number": pr.get("inv_number"), "brief": True}


@router.post("/requisitions/{pr_id}/add-cluster-step")
async def add_cluster_step(pr_id: str, request: Request, note: str = ""):
    """pt.521 — a request raised before the Cluster Head step: put the Store Head's manager back into its chain (SuperAdmin / 007).
    If the request is already past that point it goes back to him; he gets the usual WhatsApp + e-mail with one-tap links."""
    actor, settings, caps = await _ctx(request)
    if not (str(actor.get("employee_id")) == "007" or str(actor.get("role") or "").lower() == "superadmin"):
        raise HTTPException(status_code=403, detail="Only SuperAdmin or 007 can change an approval chain")
    pr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    if not pr:
        raise HTTPException(status_code=404, detail="Requisition not found")
    if pr.get("status") not in PR_STAGES:
        raise HTTPException(status_code=400, detail="This requisition is not awaiting approval")
    stages = list(pr.get("stages") or [])
    if "pending_cluster_head" in stages:
        raise HTTPException(status_code=400, detail="This request already has a Cluster Head step")
    ids = await _cluster_head_ids(pr, await alerts.branch_heads(), settings)
    if not ids:
        raise HTTPException(status_code=400, detail="No Cluster Head for this request — the Store Head's manager is not on record, or is the Operations Head")
    at = stages.index("pending_store_head") + 1 if "pending_store_head" in stages else 0
    stages.insert(at, "pending_cluster_head")
    back = pr["status"] in stages and stages.index(pr["status"]) > at
    who = await db.users.find_one({"employee_id": ids[0]}, {"_id": 0, "name": 1}) or {}
    ts = _now()
    upd = {"stages": stages, "cluster_head_ids": ids, "updated_at": ts, **({"status": "pending_cluster_head", "stage_entered_at": ts} if back else {})}
    msg = f"Cluster Head step added — {who.get('name') or ids[0]} ({ids[0]}) approves after the Store Head" + (f", sent back from {_stage_label(pr['status'])}" if back else "") + (f". {note.strip()}" if note.strip() else "")
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": upd, "$push": {"history": _hist(actor, "chain_changed", msg)}})
    await _audit(actor, "pr_chain_changed", "requisition", pr_id, pr.get("number") or "", msg, pr.get("branch") or "")
    notified = []
    if back:
        fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
        last = next((a for a in reversed(pr.get("approvals") or []) if a.get("action") == "approved"), None)
        fwd = (last or {}).get("by") or None
        notified = await alerts.notify_stage(fresh, "pending_cluster_head", fwd, settings, reason="forwarded" if fwd else "submitted")
    return {"number": pr.get("number"), "status": upd.get("status", pr["status"]), "stages": stages, "cluster_head_ids": ids, "note": msg, "notified": notified}


@router.post("/requisitions/{pr_id}/approve")
async def approve_requisition(pr_id: str, body: ActionIn, request: Request, brief: bool = False):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    stage = pr["status"]
    if stage not in PR_STAGES:
        raise HTTPException(status_code=400, detail="This requisition is not awaiting approval")
    heads, snap = await asyncio.gather(alerts.branch_heads(), budget.snapshot(pr, settings))
    if not _can_act(pr, caps, actor, heads):
        raise HTTPException(status_code=403, detail=f"You are not an approver for the '{_stage_label(stage)}' stage")
    on_behalf = bool(caps["admin"] and not _can_act(pr, caps, actor, heads, own=True))  # pt.314 — admin override, recorded as such
    if stage == "pending_finance" and not (body.note or "").strip() and snap and snap.get("over"):
        raise HTTPException(status_code=400, detail=f"{snap['headline']}. Finance must add an override note to approve over budget.")
    if stage == "pending_tech_validation" and len((body.note or "").strip()) < 5:
        raise HTTPException(status_code=400, detail="Technical validation needs your recommendation (specs checked, stock availability, estimate) in the note")
    fresh = await _finish_stage(pr_id, pr, stage, actor, settings, body.note or "", caps=caps, on_behalf=on_behalf, snap=snap, heads=heads)
    return _brief(fresh) if brief else await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/issue")
async def issue_requisition(pr_id: str, body: IssueIn, request: Request):
    """pt.283 — HO store / HR / procurement marks an 'Issue from HO' request as handed over (optionally posting the stock transfer)."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if pr["status"] != "pending_issue":
        raise HTTPException(status_code=400, detail="This request is not waiting to be issued")
    if not _can_act(pr, caps, actor, await alerts.branch_heads()):
        raise HTTPException(status_code=403, detail="Only the HO store team, HR or procurement can issue this request")
    await _finish_stage(pr_id, pr, "pending_issue", actor, settings, body.note or "", post_stock=bool(body.post_stock))
    return await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/reject")
async def reject_requisition(pr_id: str, body: ActionIn, request: Request, brief: bool = False):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    stage = pr["status"]
    if stage not in PR_STAGES:
        raise HTTPException(status_code=400, detail="This requisition is not awaiting approval")
    if not _can_act(pr, caps, actor, await alerts.branch_heads()):
        raise HTTPException(status_code=403, detail=f"You are not an approver for the '{_stage_label(stage)}' stage")
    if not (body.note or "").strip():
        raise HTTPException(status_code=400, detail="A reason is required to reject")
    approval = {"stage": stage, "stage_label": _stage_label(stage), "action": "rejected", "by": _who(actor), "at": _now(), "note": body.note}
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"status": "rejected", "rejected_at": _now(), "updated_at": _now()}, "$push": {"approvals": approval, "history": _hist(actor, f"rejected:{stage}", body.note)}})
    await _audit(actor, "pr_rejected", "requisition", pr_id, pr["number"], body.note, pr["branch"])
    _fr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    await _sync_linked_ticket(_fr, "rejected", actor, body.note)
    alerts.kick(alerts.notify_requester(_fr, "rejected", actor, settings, body.note))
    return _brief(_fr) if brief else await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/return")
async def return_requisition(pr_id: str, body: ActionIn, request: Request, brief: bool = False):
    """Send back to the requester as a draft for changes."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    stage = pr["status"]
    if stage not in PR_STAGES or not _can_act(pr, caps, actor, await alerts.branch_heads()):
        raise HTTPException(status_code=403, detail="You cannot return this requisition")
    if not (body.note or "").strip():
        raise HTTPException(status_code=400, detail="Tell the requester what to change")
    approval = {"stage": stage, "stage_label": _stage_label(stage), "action": "returned", "by": _who(actor), "at": _now(), "note": body.note}
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"status": "draft", "updated_at": _now(), "stage_entered_at": _now()}, "$push": {"approvals": approval, "history": _hist(actor, f"returned:{stage}", body.note)}})
    await _audit(actor, "pr_returned", "requisition", pr_id, pr["number"], body.note, pr["branch"])
    _fr = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    alerts.kick(alerts.notify_requester(_fr, "returned", actor, settings, body.note))
    return _brief(_fr) if brief else await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/cancel")
async def cancel_requisition(pr_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if pr["status"] not in ("draft", *PR_STAGES, "approved"):
        raise HTTPException(status_code=400, detail="Only open requisitions (before a PO exists) can be cancelled")
    if not (pr["requested_by"]["employee_id"] == str(actor.get("employee_id")) or caps["procurement"]):
        raise HTTPException(status_code=403, detail="Only the requester or procurement can cancel")
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"status": "cancelled", "updated_at": _now()}, "$push": {"history": _hist(actor, "cancelled", body.note or "")}})
    await _audit(actor, "pr_cancelled", "requisition", pr_id, pr["number"], body.note or "", pr["branch"])
    await _sync_linked_ticket({**pr, "status": "cancelled"}, "cancelled", actor, body.note or "")
    return await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/hand-back")
async def hand_back_requisition(pr_id: str, body: ActionIn, request: Request, brief: bool = False):
    """pt.307 — a request that came from a Helpdesk ticket goes back to IT (repair / reuse is the better answer):
    procurement team, the Category Head or the current-stage approver; note required. The PR closes as handed back,
    the ticket returns to its IT assignee with the note as a comment; IT may send it to Procurement again later."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if not pr.get("ticket_id"):
        raise HTTPException(status_code=400, detail="Only requests raised from a Helpdesk ticket can be handed back to IT")
    if pr["status"] not in ("draft", *PR_STAGES, "approved"):
        raise HTTPException(status_code=400, detail="Only open requests (before a PO exists) can be handed back")
    if not (caps["admin"] or _can_source(pr, caps, actor) or _can_act(pr, caps, actor, await alerts.branch_heads())):
        raise HTTPException(status_code=403, detail="Only the procurement team, the Category Head or the current approver can hand this back to IT")
    note = (body.note or "").strip()
    if not note:
        raise HTTPException(status_code=400, detail="Tell IT why this goes back (e.g. repair instead of purchase)")
    ts = _now()
    hb = {"note": note, "by": _who(actor), "at": ts, "from_stage": pr["status"]}
    approval = {"stage": pr["status"], "stage_label": _stage_label(pr["status"]), "action": "handed_back", "by": _who(actor), "at": ts, "note": note}
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"status": "cancelled", "handed_back": hb, "updated_at": ts},
                                                            "$push": {"approvals": approval, "history": _hist(actor, "handed_back", note)}})
    await _audit(actor, "pr_handed_back", "requisition", pr_id, pr["number"], f"→ {pr.get('ticket_number') or 'Helpdesk'}: {note}", pr["branch"])
    fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    await _sync_linked_ticket(fresh, "handed_back", actor, note)
    return _brief(fresh) if brief else await get_requisition(pr_id, request)


# ─────────────────────────────── pt.313 — post-approval steps in the SAME request ───────────────────────────────
# Approved → PO created (internal PO or an external ERP PO number + copy) → Goods received (delivery note) →
# Invoice submitted (supplier invoice) → Bill cleared by Accounts (payment proof) → Closed.
def _post_approval_caps(pr: dict, caps: dict, actor: dict) -> dict:
    eid = str(actor.get("employee_id") or "")
    owner = str((pr.get("requested_by") or {}).get("employee_id") or "") == eid
    sourcing = _can_source(pr, caps, actor)
    store_head = str(pr.get("branch") or "").upper() in [str(b).upper() for b in (actor.get("headed_branches") or [])]
    st = pr.get("status")
    purchase = (pr.get("request_type") or "purchase") == "purchase"
    return {
        "external_po": purchase and st == "approved" and (sourcing or caps["admin"]),
        "goods_received": purchase and st == "po_created" and (owner or store_head or sourcing or caps["procurement"] or caps["admin"]),
        "invoice_submitted": purchase and st in ("po_created", "goods_received") and (owner or sourcing or caps["procurement"] or caps["finance"] or caps["admin"]),
        "bill_cleared": purchase and st == "invoice_submitted" and (caps["finance"] or caps["admin"] or caps["payer"]),
        "attach": st in ("draft", *PR_STAGES, *POST_APPROVAL) and (owner or sourcing or caps["procurement"] or caps["finance"] or caps["admin"]),
    }


async def _post_step(pr_id: str, pr: dict, actor: dict, new_status: str, action: str, fields: dict, note: str, file, kind: str, settings: dict) -> dict:
    """Shared body of the four post-approval endpoints: optional file (tagged by kind), status + history, ticket mirror."""
    ts = _now()
    att = None
    if file is not None and file.filename:
        doc = await catalog._store(file, actor, pr_id)
        att = {**catalog.public_file(doc), "kind": kind}
    upd = {"status": new_status, "updated_at": ts, **fields}
    push = {"history": _hist(actor, action, note or "")}
    if att:
        push["attachments"] = att
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": upd, "$push": push})
    await _audit(actor, f"pr_{action}", "requisition", pr_id, pr["number"], note or "", pr["branch"])
    fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    await _sync_linked_ticket(fresh, action, actor, note or "")
    return fresh


@router.post("/requisitions/{pr_id}/external-po")
async def record_external_po(pr_id: str, request: Request):
    """PO raised in the accounting / ERP system: PO number (mandatory) + PO copy → status PO created. Procurement / Category Head."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    form = await request.form()
    if not _post_approval_caps(pr, caps, actor)["external_po"]:
        raise HTTPException(status_code=403 if pr["status"] == "approved" else 400, detail="Only procurement or this request's Category Head can record the PO" if pr["status"] == "approved" else f"A PO can be recorded only for an approved request (status: {pr['status']})")
    po_number = str(form.get("po_number") or "").strip().upper()
    if not po_number:
        raise HTTPException(status_code=400, detail="PO number is required")
    if not re.search(r"\d", po_number):  # pt.500 — 'PO' alone was saved once (PR-2026-0087)
        raise HTTPException(status_code=400, detail="Enter the full PO number from the accounts system (e.g. 26PO00024)")
    other = await db.proc_requisitions.find_one({"pr_id": {"$ne": pr_id}, "external_po.po_number": po_number, "status": {"$nin": ["cancelled", "rejected"]}}, {"_id": 0, "number": 1})
    if other:
        raise HTTPException(status_code=409, detail=f"PO {po_number} is already recorded on {other['number']} — open that request instead")
    supplier_name = str(form.get("supplier_name") or "").strip()
    supplier_id = str(form.get("supplier_id") or "").strip() or None
    quote_id = str(form.get("quote_id") or "").strip() or None
    # pt.643 — never a PO without a real supplier
    if not (supplier_id or supplier_name or quote_id):
        raise HTTPException(status_code=400, detail="Which supplier is this PO for? Pick the supplier or type the company's name")
    if supplier_name and not supplier_id:
        supplier_same.require_real_name(supplier_name)
    file = form.get("file")
    if hasattr(file, "filename") and file.filename:
        await catalog.precheck(file)   # fail on a bad PO copy before any supplier / quotation is written
    # pt.378 — quick quote capture: the PO went to a supplier who never quoted → create the quotation here (new supplier allowed), then select it
    raw_nq = str(form.get("new_quote") or "").strip()
    if raw_nq and not pr.get("po_id"):
        try:
            nq = json.loads(raw_nq)
            lines = [QuoteLine(line_id=str(x["line_id"]), unit_price=float(x["unit_price"])) for x in nq.get("lines") or [] if x.get("unit_price") not in (None, "")]
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(status_code=400, detail=f"Quotation lines are not valid: {e}") from e
        if not lines:
            raise HTTPException(status_code=400, detail="Enter at least one unit price for the quotation")
        sid = str(nq.get("supplier_id") or supplier_id or "").strip()
        sname = str(nq.get("supplier_name") or supplier_name or "").strip()
        sup = await db.proc_suppliers.find_one({"supplier_id": sid}, {"_id": 0}) if sid else None
        if not sup and sname:   # pt.643 — the same company spelt another way is the card already on the list
            hit = await supplier_same.same_company(sname, sure_only=True)
            sup = await db.proc_suppliers.find_one({"supplier_id": hit["supplier_id"]}, {"_id": 0}) if hit else None
        if not sup:
            if not sname:
                raise HTTPException(status_code=400, detail="Name the supplier to record its quotation")
            supplier_same.require_real_name(sname)
            sup = {**SupplierIn(name=sname).model_dump(), "supplier_id": str(uuid.uuid4()), "code": await next_number("SUP"), "name": sname, "name_lc": sname.lower(),
                   "created_at": _now(), "created_by": _who(actor), "source": "record_po"}
            await db.proc_suppliers.insert_one(sup)
            await _audit(actor, "supplier_created", "supplier", sup["supplier_id"], sup["code"], f"{sname} (added while recording PO {po_number})")
        q = await _create_quotation(pr, sup, QuotationIn(supplier_id=sup["supplier_id"], quote_ref=str(nq.get("quote_ref") or po_number), payment_terms=str(nq.get("payment_terms") or ""), notes=f"Captured while recording PO {po_number}", lines=lines), actor, settings)
        pr = await _get_pr(pr_id, actor, caps)
        quote_id, supplier_id, supplier_name = q["quote_id"], sup["supplier_id"], sup["name"]
    # pt.377 — the PO went to this quotation's supplier → make it the winner (also switches a previously selected quote; re-prices the lines)
    if quote_id and pr.get("selected_quotation_id") != quote_id:
        q = await db.proc_quotations.find_one({"quote_id": quote_id, "pr_id": pr_id}, {"_id": 0})
        if q and not pr.get("po_id"):
            pr = await _apply_quote_selection(pr, q, actor, f"on recording PO {po_number}")
            supplier_id, supplier_name = supplier_id or q["supplier_id"], supplier_name or q["supplier_name"]
    if supplier_id or supplier_name:
        hit = None if supplier_id else await supplier_same.same_company(supplier_name, sure_only=True)
        sup = await db.proc_suppliers.find_one({"supplier_id": supplier_id or (hit or {}).get("supplier_id") or ""}, {"_id": 0, "supplier_id": 1, "name": 1, "country": 1})
        if sup:
            supplier_id, supplier_name = sup["supplier_id"], supplier_name or sup["name"]
            if fx.currency_clash(pr.get("currency"), sup):   # pt.545
                raise HTTPException(status_code=400, detail=fx.currency_clash(pr.get("currency"), sup))
    cur = fx.norm(pr.get("currency"))   # pt.544 — the PO recorded on a USD request is in that currency
    total = _r2(form.get("total") or (pr.get("est_total_fc") if cur != "AED" else None) or pr.get("est_total"))
    note = str(form.get("note") or "").strip()
    ext = {"po_number": po_number, "supplier_name": supplier_name, "supplier_id": supplier_id, "quote_id": quote_id if quote_id and pr.get("selected_quotation_id") == quote_id else None,
           "total": total, "currency": cur, "expected_delivery": str(form.get("expected_delivery") or "") or None, "by": _who(actor), "at": _now(), "source": "external"}
    fresh = await _post_step(pr_id, pr, actor, "po_created", "po_created", {"po_number": po_number, "external_po": ext, "po_created_at": _now()}, f"{po_number}" + (f" · {supplier_name}" if supplier_name else "") + (f" · {fx.money(total, cur)}" if total else "") + (f" — {note}" if note else ""), file if hasattr(file, "filename") else None, "po", settings)
    alerts.kick(alerts.notify_requester(fresh, "po_issued", actor, settings, supplier_name or po_number))
    return await get_requisition(pr_id, request)


async def _can_set_supply_kind(pr: dict, actor: dict, caps: dict) -> bool:
    """pt.590 — the requester, procurement / the PO people or an admin can switch Goods ↔ Service until something is received."""
    if (pr.get("request_type") or "purchase") != "purchase" or pr.get("goods_received") or pr.get("status") in ("closed", "cancelled", "rejected", "bill_cleared"):
        return False
    if pr.get("po_id") and await db.proc_grns.count_documents({"po_id": pr["po_id"]}):
        return False
    eid = str(actor.get("employee_id") or "")
    return bool(str((pr.get("requested_by") or {}).get("employee_id") or "") == eid or caps["procurement"] or caps["admin"] or caps.get("coo") or _can_source(pr, caps, actor))


class SupplyKindIn(BaseModel):
    kind: str


@router.post("/requisitions/{pr_id}/supply-kind")
async def set_supply_kind(pr_id: str, body: SupplyKindIn, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    kind = (body.kind or "").strip().lower()
    if kind not in SUPPLY_KINDS:
        raise HTTPException(status_code=400, detail="Pick Goods or Service")
    if not await _can_set_supply_kind(pr, actor, caps):
        raise HTTPException(status_code=403, detail="Goods / Service can be changed by the requester or procurement until something is received")
    if pr.get("supply_kind") == kind:
        raise HTTPException(status_code=400, detail=f"It is already marked {SUPPLY_KINDS[kind]}")
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"supply_kind": kind, "updated_at": _now()}, "$push": {"history": _hist(actor, "supply_kind", f"Marked as {SUPPLY_KINDS[kind]}")}})
    if pr.get("po_id"):
        await db.proc_purchase_orders.update_one({"po_id": pr["po_id"]}, {"$push": {"history": _hist(actor, "supply_kind", f"Request marked as {SUPPLY_KINDS[kind]}")}})
    return await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/goods-received")
async def mark_goods_received(pr_id: str, request: Request):
    """Requester / store head / procurement confirms the goods (or service) arrived; delivery note optional."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    form = await request.form()
    if not _post_approval_caps(pr, caps, actor)["goods_received"]:
        raise HTTPException(status_code=400 if pr["status"] != "po_created" else 403, detail="Goods can be received once the PO is created" if pr["status"] != "po_created" else "Only the requester, the store head, procurement or the Category Head can confirm receipt")
    note = str(form.get("note") or "").strip()
    received_on = str(form.get("received_on") or "").strip() or None
    file = form.get("file")
    fields = {"goods_received": {"by": _who(actor), "at": _now(), "received_on": received_on, "note": note}}
    fresh = await _post_step(pr_id, pr, actor, "goods_received", "goods_received", fields, note or ("Service received / done" if is_service(pr) else "Goods received"), file if hasattr(file, "filename") else None, "delivery_note", settings)
    # mirror on the internal PO when one exists and nothing was posted against it yet
    if pr.get("po_id"):
        await db.proc_purchase_orders.update_one({"po_id": pr["po_id"], "status": {"$in": ("draft", "issued")}}, {"$set": {"status": "received", "updated_at": _now()}, "$push": {"history": _hist(actor, "received", f"Marked received on the request{' — ' + note if note else ''}")}})
    alerts.kick(alerts.notify_requester(fresh, "goods_received", actor, settings, note))
    alerts.kick(alerts.notify_people(fresh, "goods_received_finance", await alerts.stage_approvers("pending_finance", settings, fresh), actor, settings, note))
    return await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/invoice-submitted")
async def submit_supplier_invoice(pr_id: str, request: Request):
    """Supplier invoice handed to Accounts for the three-way check (request · PO · GRN / delivery note)."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    form = await request.form()
    if not _post_approval_caps(pr, caps, actor)["invoice_submitted"]:
        raise HTTPException(status_code=400 if pr["status"] not in ("po_created", "goods_received") else 403, detail="An invoice can be submitted once the PO exists" if pr["status"] not in ("po_created", "goods_received") else "Only the requester, procurement, the Category Head or Finance can submit the invoice")
    inv_no = str(form.get("invoice_no") or "").strip()
    if not inv_no:
        raise HTTPException(status_code=400, detail="Supplier invoice number is required")
    amount = _r2(form.get("amount") or 0)
    note = str(form.get("note") or "").strip()
    file = form.get("file")
    # pt.379 — three-way match for ERP-recorded POs: invoice amount vs the recorded PO total (tolerance = settings.price_tolerance_pct, default 2 %)
    match = _external_match(pr, amount, settings)
    fields = {"supplier_invoice": {"no": inv_no, "amount": amount, "invoice_date": str(form.get("invoice_date") or "") or None, "by": _who(actor), "at": _now(), "note": note, **match}}
    cur = fx.norm(pr.get("currency"))   # pt.544 — invoice + recorded PO are in the request currency
    hist = f"{inv_no}" + (f" · {fx.money(amount, cur)}" if amount else "") + (f" · ⚠ {match['variance_pct']:+.1f}% vs PO {fx.money(match['po_total'], cur)}" if match.get("match") == "mismatch" else "") + (f" — {note}" if note else "")
    fresh = await _post_step(pr_id, pr, actor, "invoice_submitted", "invoice_submitted", fields, hist, file if hasattr(file, "filename") else None, "invoice", settings)
    finance = await alerts.stage_approvers("pending_finance", settings, fresh)
    if match.get("match") == "mismatch":
        alerts.kick(alerts.notify_people(fresh, "invoice_variance", finance, actor, settings,
                                         f"{inv_no} {fx.money(amount, cur)} vs PO {(pr.get('external_po') or {}).get('po_number') or ''} {fx.money(match['po_total'], cur)} ({match['variance_pct']:+.1f}%, tolerance {match['tolerance_pct']:g}%)"))
    else:
        alerts.kick(alerts.notify_people(fresh, "invoice_for_accounts", finance, actor, settings, f"{inv_no} · {fx.money(amount, cur)}" if amount else inv_no))
    return await get_requisition(pr_id, request)


def _money(v) -> str:
    return f"AED {float(v or 0):,.2f}"


def _external_match(pr: dict, amount: float, settings: dict) -> dict:
    """Invoice vs the PO recorded on the request (external_po.total). 'matched' within tolerance, 'mismatch' beyond it, 'unchecked' when either amount is missing."""
    po_total = _r2((pr.get("external_po") or {}).get("total"))
    tol = float(settings.get("price_tolerance_pct") or 0)
    if not amount or not po_total:
        return {"match": "unchecked", "po_total": po_total or None, "tolerance_pct": tol}
    var_aed = _r2(amount - po_total)
    var_pct = round(var_aed / po_total * 100, 2)
    return {"match": "mismatch" if abs(var_pct) > tol else "matched", "po_total": po_total, "variance_aed": var_aed, "variance_pct": var_pct, "tolerance_pct": tol}


@router.post("/requisitions/{pr_id}/bill-cleared")
async def clear_bill(pr_id: str, request: Request):
    """Accounts clears the bill (payment made) — payment reference mandatory, proof optional → Bill cleared → Closed."""
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    form = await request.form()
    if not _post_approval_caps(pr, caps, actor)["bill_cleared"]:
        raise HTTPException(status_code=400 if pr["status"] != "invoice_submitted" else 403, detail="No payment without a submitted invoice linked to the PO" if pr["status"] != "invoice_submitted" else "Only Finance / Accounts can clear the bill")
    payment_ref = str(form.get("payment_ref") or "").strip()
    if not payment_ref:
        raise HTTPException(status_code=400, detail="Payment reference (voucher / transfer no.) is required")
    if pr.get("po_id"):   # pt.590 — no payment before the supplier accepted (or the goods / service were received)
        from routes import procurement_payreq as payreq
        lock = await payreq.payment_lock(await db.proc_purchase_orders.find_one({"po_id": pr["po_id"]}, {"_id": 0, "history": 0}) or {})
        if lock:
            raise HTTPException(status_code=400, detail=f"{lock} Only {', '.join(await payreq._names(payreq.release_ids(settings)))} can open it earlier.")
    amount = _r2(form.get("amount") or (pr.get("supplier_invoice") or {}).get("amount") or 0)
    note = str(form.get("note") or "").strip()
    file = form.get("file")
    ts = _now()
    fields = {"bill_cleared": {"payment_ref": payment_ref, "amount": amount, "paid_on": str(form.get("paid_on") or "") or None, "by": _who(actor), "at": ts, "note": note}, "closed_at": ts}
    fresh = await _post_step(pr_id, pr, actor, "closed", "bill_cleared", fields, f"{payment_ref}" + (f" · AED {amount:,.2f}" if amount else "") + (f" — {note}" if note else ""), file if hasattr(file, "filename") else None, "payment_proof", settings)
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$push": {"history": {"at": ts, "by": {"employee_id": "system", "name": "Nishka One"}, "action": "closed", "note": "Bill cleared by Accounts — request closed"}}})
    if pr.get("inv_id"):
        await db.proc_invoices.update_one({"inv_id": pr["inv_id"], "status": {"$ne": "paid"}}, {"$set": {"status": "paid", "paid_at": ts, "paid_by": _who(actor), "payment_ref": payment_ref, "updated_at": ts}, "$push": {"history": _hist(actor, "paid", payment_ref)}})
    if pr.get("po_id"):
        await db.proc_purchase_orders.update_one({"po_id": pr["po_id"], "status": {"$in": ("received", "partially_received")}}, {"$set": {"status": "closed", "closed_at": ts, "updated_at": ts}, "$push": {"history": _hist(actor, "closed", f"Bill cleared · {payment_ref}")}})
    fresh = await db.proc_requisitions.find_one({"pr_id": pr_id}, {"_id": 0})
    await _sync_linked_ticket(fresh, "closed", actor, payment_ref)
    alerts.kick(alerts.notify_requester(fresh, "bill_cleared", actor, settings, payment_ref))
    alerts.kick(alerts.notify_people(fresh, "bill_cleared_procurement", await alerts.po_team(fresh, settings), actor, settings, payment_ref))
    return await get_requisition(pr_id, request)


@router.post("/requisitions/{pr_id}/quotations")
async def add_quotation(pr_id: str, body: QuotationIn, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if not _can_source(pr, caps, actor):
        raise HTTPException(status_code=403, detail="Only procurement or this request's Category Head can record quotations")
    if pr["status"] not in (*PR_STAGES, "approved"):
        raise HTTPException(status_code=400, detail="Quotations can only be added to a submitted, open requisition")
    sup = await db.proc_suppliers.find_one({"supplier_id": body.supplier_id}, {"_id": 0})
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return _clean(await _create_quotation(pr, sup, body, actor, settings))


async def _create_quotation(pr: dict, sup: dict, body: QuotationIn, actor: dict, settings: dict) -> dict:
    """Shared by Record quotation and pt.378 quick-quote-from-Record-PO."""
    clash = fx.currency_clash(pr.get("currency"), sup)   # pt.545 — Indian / import suppliers in USD only, UAE suppliers in AED only
    if clash:
        raise HTTPException(status_code=400, detail=clash)
    pr_id = pr["pr_id"]
    pr_lines = {ln["line_id"]: ln for ln in pr["lines"]}
    lines, subtotal = [], 0.0
    for ql in body.lines:
        base = pr_lines.get(ql.line_id)
        if not base:
            raise HTTPException(status_code=400, detail=f"Unknown requisition line {ql.line_id}")
        qty = float(ql.qty if ql.qty is not None else base["qty"])
        if base.get("price_is_total") and ql.line_total is not None:   # pt.544 — supplier priced the whole line
            total = _r2(ql.line_total)
            unit = round(total / qty, 4) if qty else 0.0
        else:
            unit = _r2(ql.unit_price)
            total = _r2(qty * unit)
        subtotal += total
        qd = {"qty": qty, "est_total": total, "list_price": ql.list_price, "discount": ql.discount}
        _line_discount(qd, base["description"])   # pt.580 — the supplier's discount stays visible on the quote and the PO
        lines.append({"line_id": ql.line_id, "description": base["description"], "qty": qty, "unit": base.get("unit"), "unit_price": unit, "total": total,
                      "list_price": qd["list_price"], "discount": qd["discount"],
                      "price_is_total": bool(base.get("price_is_total")), "gross_weight": base.get("gross_weight"), "net_weight": base.get("net_weight"),
                      "ornament_type": base.get("ornament_type"), "ornament_other": base.get("ornament_other")})
    if not lines:
        raise HTTPException(status_code=400, detail="Quote at least one line")
    vat_pct = fx.vat_pct_for(pr, settings)   # pt.544 — 0 when VAT is off on the request (USD / INR imports by default)
    vat = _r2(subtotal * vat_pct / 100)
    cur, rate = fx.norm(pr.get("currency")), float(pr.get("fx_per_aed") or 1)
    doc = {
        "quote_id": str(uuid.uuid4()), "pr_id": pr_id, "pr_number": pr["number"], "supplier_id": sup["supplier_id"], "supplier_name": sup["name"],
        "quote_ref": body.quote_ref or "", "quote_date": body.quote_date, "valid_until": body.valid_until,
        "delivery_days": body.delivery_days if body.delivery_days is not None else sup.get("lead_time_days"),
        "payment_terms": body.payment_terms or pr.get("payment_condition") or sup.get("payment_terms") or "", "notes": body.notes or "",
        "lines": lines, "subtotal": _r2(subtotal), "vat_pct": vat_pct, "vat_amount": vat, "total": _r2(subtotal + vat),
        "discount_total": _r2(sum(float(ln.get("discount") or 0) for ln in lines)),
        "currency": cur, "fx_per_aed": rate, "total_aed": fx.to_aed(subtotal + vat, cur, rate),
        "is_selected": False, "created_at": _now(), "created_by": _who(actor),
    }
    await db.proc_quotations.insert_one(doc)
    var = quote_variance(pr, doc)
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"quotations_required": True, "updated_at": _now()},
                                                             "$push": {"history": _hist(actor, "quotation_added", f"{sup['name']} · {fx.doc_money(doc)}" + (f" · {var['text']}" if var and var["state"] != "same" else ""))}})
    await _audit(actor, "quotation_added", "quotation", doc["quote_id"], pr["number"], f"{sup['name']} · {fx.doc_money(doc)}", pr["branch"])
    return doc


@router.get("/requisitions/{pr_id}/quotations/compare")
async def compare_quotations(pr_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    quotes = await db.proc_quotations.find({"pr_id": pr_id}, {"_id": 0}).to_list(50)
    for q in quotes:
        q["vs_approved"] = quote_variance(pr, q)
    matrix = []
    for ln in pr["lines"]:
        cells, prices = [], []
        for q in quotes:
            ql = next((x for x in q["lines"] if x["line_id"] == ln["line_id"]), None)
            price = ql["unit_price"] if ql else None
            cells.append({"quote_id": q["quote_id"], "supplier_name": q["supplier_name"], "unit_price": price, "total": ql["total"] if ql else None})
            if price is not None:
                prices.append(price)
        lowest = min(prices) if prices else None
        for c in cells:
            c["is_lowest"] = lowest is not None and c["unit_price"] == lowest
        matrix.append({"line_id": ln["line_id"], "description": ln["description"], "qty": ln["qty"], "unit": ln.get("unit"), "est_unit_price": ln.get("est_unit_price"), "cells": cells, "lowest": lowest,
                       "price_is_total": bool(ln.get("price_is_total")), "est_total": ln.get("est_total")})
    totals = sorted(({"quote_id": q["quote_id"], "supplier_name": q["supplier_name"], "total": q["total"], "delivery_days": q.get("delivery_days"), "payment_terms": q.get("payment_terms"), "is_selected": q.get("is_selected")} for q in quotes), key=lambda x: x["total"])
    for i, t in enumerate(totals):
        t["rank"] = i + 1
        t["is_cheapest"] = i == 0
    return {"pr_number": pr["number"], "quotes": quotes, "matrix": matrix, "totals": totals, "selected_quotation_id": pr.get("selected_quotation_id"),
            "currency": fx.norm(pr.get("currency")), "vat_pct": fx.vat_pct_for(pr, settings)}


async def _apply_quote_selection(pr: dict, q: dict, actor: dict, note: str = "") -> dict:
    """Mark q as the winning quotation and re-price the requisition from it (shared by Select and pt.377 Record-PO-from-quote)."""
    await db.proc_quotations.update_many({"pr_id": q["pr_id"]}, {"$set": {"is_selected": False}})
    await db.proc_quotations.update_one({"quote_id": q["quote_id"]}, {"$set": {"is_selected": True, "selected_at": _now(), "selected_by": _who(actor)}})
    qlines = {ln["line_id"]: ln for ln in q["lines"]}
    lines = []
    for ln in pr["lines"]:
        ql = qlines.get(ln["line_id"])
        if ql:
            ln["est_unit_price"] = ql["unit_price"]
            ln["est_total"] = _r2(ql["total"]) if ln.get("price_is_total") else _r2(ln["qty"] * ln["est_unit_price"])
            ln["list_price"], ln["discount"] = ql.get("list_price"), ql.get("discount")   # pt.580
        lines.append(ln)
    upd = {"selected_quotation_id": q["quote_id"], "selected_supplier_id": q["supplier_id"], "selected_supplier_name": q["supplier_name"], "lines": lines, "updated_at": _now(),
           **fx.request_totals({**pr, "lines": lines}, await get_settings())}   # pt.580 — incl. VAT
    await db.proc_requisitions.update_one({"pr_id": q["pr_id"]}, {"$set": upd, "$push": {"history": _hist(actor, "quotation_selected", f"{q['supplier_name']} · {fx.doc_money(q)}" + (f" — {note}" if note else ""))}})
    await _audit(actor, "quotation_selected", "quotation", q["quote_id"], pr["number"], q["supplier_name"], pr["branch"])
    return {**pr, **upd}


@router.post("/quotations/{quote_id}/select")
async def select_quotation(quote_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    q = await db.proc_quotations.find_one({"quote_id": quote_id}, {"_id": 0})
    if not q:
        raise HTTPException(status_code=404, detail="Quotation not found")
    pr = await _get_pr(q["pr_id"], actor, caps)
    if not _can_source(pr, caps, actor):
        raise HTTPException(status_code=403, detail="Only procurement, this request's Category Head or its PO owner can select a quotation")
    if pr["status"] not in (*PR_STAGES, "pending_procurement", "pending_coo", "approved"):
        raise HTTPException(status_code=400, detail="The requisition is no longer open")
    if pr.get("po_id"):
        raise HTTPException(status_code=400, detail="A purchase order already exists for this requisition")
    await _apply_quote_selection(pr, q, actor, body.note or "")
    return await get_requisition(q["pr_id"], request)


# ─────────────────────────────── purchase orders ───────────────────────────────
def _po_status_from_lines(po: dict) -> str:
    ordered = sum(float(ln["qty"]) for ln in po["lines"])
    received = sum(float(ln.get("received_qty") or 0) for ln in po["lines"])
    if received <= 0:
        return "issued"
    return "received" if received >= ordered - 1e-9 else "partially_received"


@router.get("/purchase-orders")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def list_pos(request: Request, status: Optional[str] = None, supplier_id: Optional[str] = None, branch: Optional[str] = None, q: Optional[str] = None, limit: int = 200):
    actor, settings, caps = await _ctx(request)
    filt = {}
    scope = await _po_scope_filter(actor, caps)   # pt.514
    if scope is not None:
        filt["$and"] = [scope]
    if status:
        filt["status"] = {"$in": status.split(",")}
    if supplier_id:
        filt["supplier_id"] = supplier_id
    if branch:
        filt["branch"] = branch.upper()
    if q:
        filt["$or"] = [{"number": {"$regex": q, "$options": "i"}}, {"supplier.name": {"$regex": q, "$options": "i"}}, {"pr_number": {"$regex": q, "$options": "i"}}]
    rows = await db.proc_purchase_orders.find(filt, {"_id": 0, "history": 0}).sort("created_at", -1).to_list(max(1, min(limit, 1000)))
    for r in rows:
        r["received_pct"] = _receive_pct(r)
    # pt.500 — POs raised in the accounts / ERP system and recorded on a request show here too (they never had a PO page)
    st_map = {"po_created": "issued", "goods_received": "received", "invoice_submitted": "received", "closed": "closed", "cancelled": "cancelled", "rejected": "cancelled"}
    efilt = {**_branch_filter(actor, caps), "external_po.po_number": {"$nin": [None, ""]}, "po_id": None}
    if branch:
        efilt["branch"] = branch.upper()
    for p in await db.proc_requisitions.find(efilt, {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "status": 1, "external_po": 1, "requested_by": 1}).to_list(1000):
        e = p["external_po"]
        r = {"po_id": f"ext-{p['pr_id']}", "external": True, "number": e.get("po_number"), "pr_id": p["pr_id"], "pr_number": p["number"], "branch": p["branch"],
             "supplier_id": e.get("supplier_id"), "supplier": {"name": e.get("supplier_name") or ""}, "expected_delivery": e.get("expected_delivery"), "total": _r2(e.get("total")),
             "status": st_map.get(p["status"], "issued"), "created_at": e.get("at") or "", "created_by": e.get("by") or {}, "requested_by": p.get("requested_by") or {}}
        r["received_pct"] = 100.0 if r["status"] in ("received", "closed") else 0.0
        if status and r["status"] not in status.split(","):
            continue
        if supplier_id and r["supplier_id"] != supplier_id:
            continue
        if q and not any(q.lower() in str(x or "").lower() for x in (r["number"], r["supplier"]["name"], r["pr_number"])):
            continue
        rows.append(r)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return {"purchase_orders": rows[:max(1, min(limit, 1000))]}


def _receive_pct(po: dict) -> float:
    ordered = sum(float(ln["qty"]) for ln in po.get("lines", [])) or 0
    received = sum(float(ln.get("received_qty") or 0) for ln in po.get("lines", []))
    return round(received / ordered * 100, 1) if ordered else 0.0


@router.post("/requisitions/{pr_id}/convert-to-po")
async def convert_to_po(pr_id: str, body: ConvertIn, request: Request):
    actor, settings, caps = await _ctx(request)
    pr = await _get_pr(pr_id, actor, caps)
    if not _can_source(pr, caps, actor):
        raise HTTPException(status_code=403, detail="Only procurement or this request's Category Head can create purchase orders")
    if pr["status"] != "approved":
        raise HTTPException(status_code=400, detail="Only an approved requisition can become a purchase order")
    if pr.get("po_id"):
        raise HTTPException(status_code=400, detail=f"Purchase order {pr.get('po_number')} already exists")
    qid = body.quote_id or pr.get("selected_quotation_id")
    if pr.get("quotations_required", False) and not qid:
        raise HTTPException(status_code=400, detail="Select the winning quotation before creating the purchase order")
    if (body.po_date or "").strip():
        if not caps["po_date_editor"]:
            raise HTTPException(status_code=403, detail="Only SuperAdmin or the people named under 'Can set a back-dated PO date' can back-date a PO")
        po_date_fields(body.po_date, body.po_date_reason, actor, settings)   # validate before the PO number is taken
    if body.quote_id and body.quote_id != pr.get("selected_quotation_id"):   # the quotation picked on 'Create PO' becomes the selected one (request re-priced from it)
        q = await db.proc_quotations.find_one({"quote_id": body.quote_id, "pr_id": pr_id}, {"_id": 0})
        if not q:
            raise HTTPException(status_code=404, detail="That quotation is not on this request")
        pr = await _apply_quote_selection(pr, q, actor, "chosen for the purchase order")
    return _clean(await _make_po(pr, body, actor, settings, qid))


async def _make_po(pr: dict, body: ConvertIn, actor: dict, settings: dict, qid: Optional[str] = None) -> dict:
    """Build + save the PO from an approved requisition (shared by Convert-to-PO and the pt.434 scan → auto-PO on final approval)."""
    pr_id = pr["pr_id"]
    quote = None
    qid = qid or body.quote_id or pr.get("selected_quotation_id")
    if qid:
        quote = await db.proc_quotations.find_one({"quote_id": qid, "pr_id": pr_id}, {"_id": 0})
    supplier_id = body.supplier_id or (quote or {}).get("supplier_id") or pr.get("selected_supplier_id")
    if not supplier_id:
        raise HTTPException(status_code=400, detail="Choose a supplier (or select a quotation) first")
    sup = await db.proc_suppliers.find_one({"supplier_id": supplier_id}, {"_id": 0})
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")
    supplier_same.require_real_name(sup.get("name") or "", card=True)   # pt.643 — never a PO to 'Subscription'
    clash = fx.currency_clash(pr.get("currency"), sup)   # pt.545
    if clash:
        raise HTTPException(status_code=400, detail=clash)
    dup = await _live_po_for_quote(pr_id, sup["supplier_id"], (quote or {}).get("quote_ref") or "")
    if dup:  # pt.500 — one supplier quotation, one live PO (VBS quote → PO-0001/0002/0003)
        raise HTTPException(status_code=409, detail=f"Purchase order {dup['number']} (from {dup.get('pr_number')}) already uses this quotation ({dup.get('ref_no')}) — cancel that PO first if a second order is really needed")
    # pt.500 — claim the request first so a double tap / the auto-PO racing a manual one can never raise two POs
    stale = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    claim = await db.proc_requisitions.update_one({"pr_id": pr_id, "status": "approved", "po_id": None, "$or": [{"po_claim_at": None}, {"po_claim_at": {"$lt": stale}}]},
                                                  {"$set": {"po_claim_at": _now()}})
    if not claim.modified_count:
        raise HTTPException(status_code=409, detail="A purchase order already exists or is being created for this request — refresh in a moment")
    try:
        return await _insert_po(pr, body, actor, settings, quote, sup)
    except Exception:
        await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$unset": {"po_claim_at": ""}})
        raise


async def _live_po_for_quote(pr_id: str, supplier_id: str, ref: str) -> Optional[dict]:
    chars = re.sub(r"[^a-z0-9]", "", (ref or "").lower())
    if len(chars) < 3:
        return None
    async for po in db.proc_purchase_orders.find({"supplier_id": supplier_id, "status": {"$ne": "cancelled"}, "pr_id": {"$ne": pr_id}}, {"_id": 0, "number": 1, "pr_number": 1, "ref_no": 1}):
        if re.sub(r"[^a-z0-9]", "", (po.get("ref_no") or "").lower()) == chars:
            return po
    return None


async def _insert_po(pr: dict, body: ConvertIn, actor: dict, settings: dict, quote: Optional[dict], sup: dict) -> dict:
    pr_id = pr["pr_id"]
    qprice = {ln["line_id"]: ln for ln in (quote or {}).get("lines", [])}
    lines, subtotal = [], 0.0
    for ln in pr["lines"]:
        ql = qprice.get(ln["line_id"])
        qty = float(ql["qty"] if ql else ln["qty"])
        if ln.get("price_is_total"):   # pt.544 — the line total is what was agreed; the unit price is only derived from it
            total = _r2(ql["total"] if ql else ln.get("est_total"))
            unit_price = round(total / qty, 4) if qty else 0.0
        else:
            unit_price = _r2(ql["unit_price"] if ql else ln.get("est_unit_price"))
            total = _r2(qty * unit_price)
        subtotal += total
        src = ql or ln   # pt.580 — the supplier's price before discount + the discount travel to the PO
        lines.append({"line_id": ln["line_id"], "item_id": ln.get("item_id"), "description": ln["description"], "brand": ln.get("brand") or "", "model": ln.get("model") or "",
                      "qty": qty, "unit": ln.get("unit") or "pcs", "unit_price": unit_price, "total": total, "received_qty": 0.0, "rejected_qty": 0.0, "invoiced_qty": 0.0,
                      "list_price": src.get("list_price"), "discount": src.get("discount"),
                      "price_is_total": bool(ln.get("price_is_total")), "gross_weight": ln.get("gross_weight"), "net_weight": ln.get("net_weight"),
                      "ornament_type": ln.get("ornament_type"), "ornament_other": ln.get("ornament_other")})
    vat_pct = fx.vat_pct_for(pr, settings)
    vat = _r2(subtotal * vat_pct / 100)
    cur, rate = fx.norm(pr.get("currency") or settings.get("currency")), float(pr.get("fx_per_aed") or 1)
    terms = body.payment_terms or pr.get("payment_condition") or (quote or {}).get("payment_terms") or sup.get("payment_terms") or ""
    cat = await db.proc_categories.find_one({"category_id": pr.get("category_id") or ""}, {"_id": 0, "category_id": 1, "po_ops_chain": 1, "po_four_signers": 1}) or {}
    po = {
        "signer_rule": "ops_chain" if ops_chain_on(cat) else None,   # IT POs: prepared by who raises the PO → Category Head checks → Operations Head approves
        "po_id": str(uuid.uuid4()), "number": await next_number("PO-IMP" if import_po.applies({"with_weights": pr.get("with_weights")}, pr.get("category_id"), sup) else "PO"),   # pt.554 — import POs: PO-IMP-YYYY-NNNN
        "pr_id": pr_id, "pr_number": pr["number"],
        "quote_id": (quote or {}).get("quote_id"), "supplier_id": sup["supplier_id"],
        "supplier": {k: sup.get(k, "") for k in ("name", "code", "contact_person", "phone", "whatsapp", "email", "address", "address2", "website", "trn", "iec_code", "payment_terms", "country", "tax_label")},
        "branch": pr["branch"], "requested_by": pr["requested_by"], "lines": lines, "subtotal": _r2(subtotal), "vat_pct": vat_pct, "vat_amount": vat,
        "discount_total": _r2(sum(float(x.get("discount") or 0) for x in lines)),
        "total": _r2(subtotal + vat), "currency": cur, "fx_per_aed": rate, "total_aed": fx.to_aed(subtotal + vat, cur, rate),
        "payment_terms": terms, "payment_condition": pr.get("payment_condition") or "", "with_weights": bool(pr.get("with_weights")),
        "company_seal": bool(pr.get("company_seal", True)), "category_name": pr.get("category_name") or "",
        "expected_delivery": body.expected_delivery, "notes": body.notes or "", "status": "draft",
        "created_at": _now(), "created_by": _who(actor), "history": [_hist(actor, "created", f"from {pr['number']}")],
        # pt.342 — print details for the PO PDF (editable via /print-details)
        "valid_till": (datetime.now(timezone.utc) + timedelta(days=int(settings.get("po_valid_days") or 30))).date().isoformat(),
        "credit_days": _credit_days(terms),
        "ref_no": (quote or {}).get("quote_ref") or "", "ref_date": (quote or {}).get("quote_date") or None, "version": 0,
    }
    if (getattr(body, "po_date", None) or "").strip():   # pt.548 — back-dated on 'Create PO'
        sets, note = po_date_fields(body.po_date, body.po_date_reason, actor, settings, po["created_at"])
        po.update(sets)
        po["history"].append(_hist(actor, "po_date_set", note, **po_date_hist(sets, po["created_at"], "create")))
    elif (pr.get("po_date_preset") or {}).get("po_date"):   # pt.552 — PO date fixed in advance on the owner's request (e.g. Uday Jewellery → 10/11/2026)
        pre = pr["po_date_preset"]
        sets = {"po_date": pre["po_date"], "po_date_reason": pre.get("reason") or "", "po_date_set_by": pre.get("by"), "po_date_set_at": po["created_at"]}
        po.update(sets)
        po["history"].append(_hist(pre.get("by") or actor, "po_date_set", f"PO date set to {datetime.strptime(pre['po_date'], '%Y-%m-%d').strftime('%d/%m/%Y')} (fixed in advance on the request) — {sets['po_date_reason']}",
                                   **po_date_hist(sets, po["created_at"], "preset")))
    await db.proc_purchase_orders.insert_one(po)
    await db.proc_requisitions.update_one({"pr_id": pr_id}, {"$set": {"status": "po_created", "po_id": po["po_id"], "po_number": po["number"], "updated_at": _now()}, "$unset": {"po_claim_at": ""}, "$push": {"history": _hist(actor, "po_created", po["number"])}})
    await _audit(actor, "po_created", "purchase_order", po["po_id"], po["number"], f"{sup['name']} · {fx.doc_money(po)}", pr["branch"])
    await _sync_linked_ticket({**pr, "status": "po_created", "po_id": po["po_id"], "po_number": po["number"]}, "po_created", actor, f"{sup['name']} · {fx.doc_money(po)}")
    alerts.kick(po_docs.check_and_nudge(po, settings, actor))  # pt.343 — signers without an uploaded signature are nudged right away
    from routes import procurement_po_approval as po_approval
    alerts.kick(po_approval.start(po, actor, settings))  # pt.516 — straight to the first approver (Checked and Verified by)
    return po


async def _po_scope_filter(actor: dict, caps: dict) -> Optional[dict]:
    """pt.514 — POs follow their request's visibility (+ the PO's creator / issuer and the heads of its cost-centre store)."""
    scope = await _visible_scope(actor, caps)
    if scope is None:
        return None
    eid = str(actor.get("employee_id") or "")
    pr_ids = await db.proc_requisitions.distinct("pr_id", scope)
    ors = [{"pr_id": {"$in": pr_ids}}, {"requested_by.employee_id": eid}, {"created_by.employee_id": eid}, {"issued_by.employee_id": eid}]
    if actor.get("headed_branches"):  # pt.532 — not the IT / Product POs of the store (those stay with their team)
        grouped = (actor.get("_vis") or {}).get("grouped") or []
        hidden = await db.proc_requisitions.distinct("pr_id", {"category_id": {"$in": grouped}}) if grouped else []
        ors.append({"branch": {"$in": list(actor["headed_branches"])}, "pr_id": {"$nin": hidden}})
    return {"$or": ors}


async def _get_po(po_id: str, actor: dict, caps: dict) -> dict:
    po = await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0})
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    scope = await _po_scope_filter(actor, caps)
    in_chain = str(actor.get("employee_id") or "") in {str(s.get("employee_id") or "") for s in (po.get("approval") or {}).get("steps") or []}  # pt.516 — PO approvers
    if scope is not None and not in_chain and not await db.proc_purchase_orders.find_one({"po_id": po_id, **scope}, {"_id": 1}):
        ps = await pay_scope(actor, caps)   # pt.555 — a Marketing payer opens the Marketing POs she pays (not listed under her POs)
        if not (ps and po_id in ps["po_ids"]):
            raise HTTPException(status_code=403, detail="Only the requester, the approvers and the PO team can open this purchase order")
    return po


PO_AUDIT_TOLERANCE = 1.0   # AED — rounding only


async def po_amount_audit(po: dict, pr: Optional[dict] = None) -> dict:
    """pt.352 — warn (never block) when a PO drifts from the selected quotation (total · line prices · supplier) or exceeds the approved estimate."""
    pr = pr if pr is not None else (await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "selected_quotation_id": 1, "est_total": 1, "approved_est_total": 1, "quotations_required": 1}) or {})
    qid = po.get("quote_id") or pr.get("selected_quotation_id")
    quote = await db.proc_quotations.find_one({"quote_id": qid}, {"_id": 0}) if qid else None
    cur = fx.norm(po.get("currency"))   # pt.544 — quote + PO share the request currency; the approved estimate is in AED
    m = lambda v: fx.money(v, cur)  # noqa: E731
    out: dict = {"tolerance": PO_AUDIT_TOLERANCE, "flags": [], "quote": None, "lines": [], "po_total": _r2(po.get("total")), "po_subtotal": _r2(po.get("subtotal")), "currency": cur}
    if quote:
        q_total = _r2(quote.get("total"))
        diff = _r2(out["po_total"] - q_total)
        out["quote"] = {"quote_id": quote["quote_id"], "supplier_name": quote.get("supplier_name"), "total": q_total, "subtotal": _r2(quote.get("subtotal")), "quote_ref": quote.get("quote_ref"),
                        "is_selected": bool(quote.get("is_selected")), "supplier_matches": quote.get("supplier_id") == po.get("supplier_id")}
        out["diff"], out["diff_pct"] = diff, (round(diff / q_total * 100, 2) if q_total else None)
        qlines = {l.get("line_id"): l for l in quote.get("lines") or []}
        for ln in po.get("lines") or []:
            ql = qlines.get(ln.get("line_id"))
            row = {"line_id": ln.get("line_id"), "description": ln.get("description"), "po_price": _r2(ln.get("unit_price")), "po_qty": float(ln.get("qty") or 0),
                   "quote_price": _r2(ql.get("unit_price")) if ql else None, "quote_qty": float(ql.get("qty") or 0) if ql else None}
            row["price_diff"] = _r2(row["po_price"] - row["quote_price"]) if ql else None
            row["flag"] = ql is None or abs(row["price_diff"]) >= 0.01 or abs(row["po_qty"] - row["quote_qty"]) > 1e-9
            out["lines"].append(row)
        if abs(diff) > PO_AUDIT_TOLERANCE:
            out["flags"].append({"key": "total_vs_quote", "text": f"PO total {m(out['po_total'])} differs from the selected quotation ({quote.get('supplier_name')} · {m(q_total)}) by {cur} {diff:+,.2f}"})
        bad = [r for r in out["lines"] if r["flag"]]
        if bad:
            out["flags"].append({"key": "line_prices", "text": f"{len(bad)} line(s) priced or quantified differently from the quotation: " + "; ".join(f"{r['description']} (PO {r['po_price']:,.2f} vs quote {r['quote_price']:,.2f})" if r["quote_price"] is not None else f"{r['description']} (not on the quotation)" for r in bad[:4])})
        if not out["quote"]["supplier_matches"]:
            out["flags"].append({"key": "supplier", "text": f"The PO supplier is not the quotation's supplier ({quote.get('supplier_name')})"})
    elif pr.get("quotations_required"):
        out["flags"].append({"key": "no_quote", "text": "No quotation is linked to this PO although quotations were required"})
    approved = pr.get("approved_est_total")
    if approved is None:
        approved = pr.get("est_total")
    if approved is not None:   # pt.580 — the approved amount includes VAT, so it is compared with the PO total incl. VAT
        tot_aed = fx.to_aed(out["po_total"], cur, po.get("fx_per_aed"))
        over = _r2(tot_aed - _r2(approved))
        out["approved_estimate"], out["over_estimate"] = _r2(approved), over
        if over > PO_AUDIT_TOLERANCE:
            out["flags"].append({"key": "over_estimate", "text": f"PO total {fx.doc_money(po)} exceeds the approved amount AED {_r2(approved):,.2f} (incl. VAT) by AED {over:,.2f}"})
    out["checked"] = bool(quote) or approved is not None
    out["ok"] = not out["flags"]
    return out


@router.get("/purchase-orders/draft-dates")
async def draft_po_dates(request: Request, q: Optional[str] = None):
    """pt.546 — phone app: the draft POs a PO-date editor (Vibin, 007, Tharique, SuperAdmins) can back-date. Other Procurement users get
    can_set False; people without the Procurement module get the usual 403 from _ctx (the phone card hides itself)."""
    actor, settings, caps = await _ctx(request)
    if not caps["po_date_editor"]:
        return {"can_set": False, "rows": []}
    filt = {"status": {"$in": list(PO_DATE_STATUSES)}}   # pt.548 — issued POs too (a new PDF version is re-sent)
    if (q or "").strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt["$or"] = [{"number": rx}, {"pr_number": rx}, {"supplier.name": rx}]
    proj = {"_id": 0, "po_id": 1, "number": 1, "pr_id": 1, "pr_number": 1, "branch": 1, "supplier.name": 1, "total": 1, "currency": 1, "created_at": 1, "created_by": 1,
            "po_date": 1, "po_date_reason": 1, "po_date_set_by": 1, "status": 1, "version": 1, "issued_at": 1}
    rows = await db.proc_purchase_orders.find(filt, proj).sort("created_at", -1).to_list(100)
    for r in rows:   # pt.549 — the earliest date each PO may carry
        r["po_date_limit"] = po_date_limit(settings, str(r.get("created_at") or ""))
    return {"can_set": True, "rows": rows}


@router.get("/purchase-orders/{po_id}")
async def get_po(po_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    from routes import procurement_payreq as payreq  # pt.443 — payment requests to Accounts
    # pt.516 — the independent lookups run together (each is a round trip to the database)
    po["grns"], po["invoices"], po["notifications"], po["signatures"], po["can_manage"], pr_cat, po["audit"], po["payments"] = await asyncio.gather(
        db.proc_grns.find({"po_id": po_id}, {"_id": 0}).sort("created_at", -1).to_list(100),
        db.proc_invoices.find({"po_id": po_id}, {"_id": 0}).sort("created_at", -1).to_list(100),
        db[alerts.NOTIFY_LOG].find({"po_id": po_id}, {"_id": 0, "message": 0}).sort("at", -1).to_list(12),  # pt.277 — the reminders actually sent for this PO
        po_docs.signature_status(po),  # pt.343 — who signs + whether every box has an uploaded signature
        can_manage_po(po, actor, caps),  # pt.514 — edit / cost center / issue (category PO owner too)
        db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1, "supply_kind": 1}),
        po_amount_audit(po),  # pt.352 — amounts vs the selected quotation / approved estimate (warning only)
        payreq.for_po(po, settings))
    po["received_pct"] = _receive_pct(po)
    po["supply_kind"] = (pr_cat or {}).get("supply_kind") or "goods"   # pt.590 — a service PO confirms 'service received', no stock
    po["payment_lock"] = await payreq.lock_state(po, actor, settings)   # pt.590 — no payment before the supplier accepts / receipt
    po["can_receive"] = po["status"] in ("issued", "partially_received") and (caps["procurement"] or caps["manager"] or caps["admin"])
    po["can_invoice"] = po["status"] in ("issued", "partially_received", "received") and (caps["procurement"] or caps["finance"])
    # pt.277 — delivery reminder state + the reminders actually sent for this PO
    po["delivery"] = alerts.delivery_state(po, lead=alerts.lead_days(settings))
    po["asset_kind"] = asset_kind(pr_cat or {})   # pt.515
    for ln in po.get("lines") or []:
        ln["asset"] = line_is_asset(ln, po["asset_kind"])
    po["can_email"] = po["status"] in po_docs.EMAILABLE and po["can_manage"]
    po["supplier_contacts"] = await po_docs.supplier_contacts(po)   # pt.598
    po["can_send_supplier"] = po["status"] in po_docs.EMAILABLE and (po["can_manage"] or caps["coo"])  # pt.516 — WhatsApp / share: + Vibin, 007
    from routes import procurement_po_approval as po_approval
    po["approval_state"] = await po_approval.state_for(po, actor, po["can_manage"])  # pt.516 — Checked → Approved boxes approve before Issue
    po["supplier_ack_state"] = po_docs.ack_state(po, settings=settings)  # pt.352 — confirmation request · reminders · next auto reminder (pt.436 chase mode)
    po["can_remind_supplier"] = po["supplier_ack_state"]["status"] == "awaiting" and po["supplier_ack_state"]["can_remind"] and po["can_email"]
    po["can_record_reply"] = po["status"] in ("issued", "partially_received", "billed") and bool(po["can_manage"] or caps["coo"])   # pt.582
    po["deliver_to"] = await branch_profile(po.get("deliver_branch") or po["branch"])   # pt.582 — address · trade licence from Branch Management
    from routes.procurement_po_signed import can_upload_signed   # pt.554 — supplier's signed & stamped PO copy
    po["can_upload_signed"] = await can_upload_signed(po, actor, caps, po["can_manage"])
    po["can_request_payment"] = po["status"] in payreq.PAYABLE_PO and (caps["procurement"] or caps["admin"] or po["can_manage"]) and po["payments"]["remaining"] > 0 \
        and not (po.get("is_bill") and any(i.get("status") == "paid" for i in po["invoices"]))   # pt.560 — a bill already paid on its invoice
    from routes import procurement_paydue as paydue   # pt.567 — payment due date + reminders
    po["payment_due"] = paydue.due_state(po)
    po["due_suggestion"] = paydue.suggest_due(po) if po.get("status") == "draft" else None
    po["can_set_pay_due"] = await paydue.can_set_due(po, actor, caps, settings)
    po["can_approve_payment"] = payreq.can_approve(actor, caps, settings)  # pt.517 — Finance head (or admin on behalf)
    po["can_mark_paid"] = payreq.can_pay(actor, caps, settings) and in_pay_scope(await pay_scope(actor, caps), po_id=po["po_id"])  # pt.517 / pt.555
    po["can_send_statement"] = bool(po["can_manage"] or caps["procurement"] or caps["admin"] or po["can_mark_paid"]) and po["payments"]["paid"] > 0  # pt.518
    po["currency"] = fx.norm(po.get("currency"))   # pt.544
    po["fx_text"] = fx.rate_text(po["currency"], po.get("fx_per_aed"))
    if po["currency"] != "AED" and po.get("total_aed") is None:
        po["total_aed"] = fx.to_aed(po.get("total"), po["currency"], po.get("fx_per_aed"))
    po["can_set_po_date"] = bool(caps["po_date_editor"]) and po["status"] in PO_DATE_STATUSES   # pt.545 / pt.548 — issued POs too
    po["po_date_resend"] = po_date_resend(po)
    po["supplier_copy"] = supplier_copy(po)   # pt.552 — re-send banner
    po["po_date_limit"] = po_date_limit(settings, str(po.get("created_at") or ""))   # pt.549
    po["company_seal"] = seal_on(po)   # pt.552
    po["seal_locked"] = seal_locked(po)
    po["can_set_seal"] = not po["seal_locked"] and (po["can_manage"] or caps["admin"] or str(actor.get("employee_id") or "") in seal_approver_ids(po))
    po["import_layout"] = import_po.applies(po, (pr_cat or {}).get("category_id"))   # pt.553 — jewellery import PO → its own PDF layout
    if po["import_layout"]:
        po["import_info"] = import_po.info(po)
    for ln in po.get("lines") or []:
        ln["ornament_text"] = fx.ornament_text(ln)
        if po["import_layout"]:
            ln["import"] = import_po.line_fields(ln)
    return po


def po_date_resend(po: dict) -> bool:
    """pt.548 — the PO date was changed after issue and the new PDF has not been e-mailed / WhatsApped to the supplier since."""
    revised = po.get("po_date_revised_at")
    sent = [r.get("at") for r in (po.get("supplier_emails") or []) + (po.get("supplier_whatsapps") or []) if r.get("at")]
    return bool(revised) and po.get("status") != "cancelled" and not any(a > revised for a in sent)


def supplier_copy(po: dict) -> dict:
    """pt.552 — the newest PO version the supplier actually got (PDF e-mailed, or shared / opened in WhatsApp from a phone) + the channel used last;
    resend = the PO moved on since. A company-WhatsApp note carries no PDF (it points to the e-mail), so it never counts as a version."""
    mails = [{**r, "channel": "email"} for r in po.get("supplier_emails") or [] if r.get("status") in ("sent", "suppressed")]
    was = [{**r, "channel": "whatsapp"} for r in po.get("supplier_whatsapps") or [] if r.get("mode") in ("share", "link") or str(r.get("status") or "").startswith(("sent", "suppressed"))]
    got_pdf = mails + [r for r in was if r.get("mode") in ("share", "link")]
    if not got_pdf:
        return {"version": None, "resend": False}
    last = max(mails + was, key=lambda r: str(r.get("at") or ""))
    got = max(int(r.get("version") or 0) for r in got_pdf)
    return {"version": got, "at": last.get("at"), "channel": last["channel"],
            "resend": got < int(po.get("version") or 0) and po.get("status") not in ("cancelled", "closed")}


def po_doc_date(po: dict):
    """pt.545 — the date printed on the PO (a back-dated PO date when one was set), else when it was issued / created."""
    return po.get("po_date") or po.get("issued_at") or po.get("created_at")


PO_DATE_STATUSES = ("draft", "issued", "partially_received", "received")   # pt.548 — not once closed / cancelled


def _uae_day(iso: str = ""):
    if not iso:
        return (datetime.now(timezone.utc) + timedelta(hours=4)).date()
    t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    return ((t if t.tzinfo else t.replace(tzinfo=timezone.utc)) + timedelta(hours=4)).date() if "T" in str(iso) else t.date()


def can_back_date_report(actor: dict, caps: dict) -> bool:
    """pt.550 — monthly Back-Date Report: SuperAdmin, 007, Finance and the people allowed to back-date."""
    return bool(caps["admin"] or caps["finance"] or caps["po_date_editor"] or str(actor.get("employee_id") or "") == "007")


def backdate_limit_admin(actor: dict) -> bool:
    """pt.549 — only SuperAdmin and 007 set how far back a PO can be dated."""
    return str(actor.get("role") or "").lower() == "superadmin" or str(actor.get("employee_id") or "") == "007"


def po_date_limit(settings: dict, created: str = "") -> dict:
    """pt.549 — earliest PO date allowed: N days before the day the PO was created (or before today, per Settings). A new PO = today."""
    days = int(settings.get("po_backdate_max_days") if settings.get("po_backdate_max_days") is not None else 10)
    frm = settings.get("po_backdate_from") or "created"
    base = _uae_day(created if frm == "created" else "")
    earliest = base - timedelta(days=days)
    if not days:
        note = "Back-dating is switched off (limit 0 days)"
    else:
        note = f"Up to {days} days back from " + (f"the day the PO was created ({base.strftime('%d/%m/%Y')})" if frm == "created" and created else "today") + \
            f" — earliest {earliest.strftime('%d/%m/%Y')}"
    return {"days": days, "from": frm, "earliest": earliest.isoformat(), "note": note}


def po_date_fields(raw: Optional[str], reason: Optional[str], actor: dict, settings: dict, created: str = "") -> tuple:
    """pt.548 — validated back-dated PO date → (fields to $set, history note). Blank date = back to the real date.
    pt.549 — never earlier than the back-date limit (Settings, SuperAdmin / 007)."""
    raw, reason = (raw or "").strip()[:10], (reason or "").strip()[:300]
    if not raw:
        return {"po_date": None, "po_date_reason": "", "po_date_set_by": None, "po_date_set_at": None}, "PO date back to the real date"
    try:
        d = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="PO date must be a valid date")
    if d > (datetime.now(timezone.utc) + timedelta(hours=4)).date():
        raise HTTPException(status_code=400, detail="The PO date cannot be in the future")
    lim = po_date_limit(settings, created)
    if d.isoformat() < lim["earliest"]:
        raise HTTPException(status_code=400, detail=f"{d.strftime('%d/%m/%Y')} is too far back. {lim['note']}. "
                                                    "Only SuperAdmin or 007 can change this limit (Procurement → Settings).")
    if not reason:
        raise HTTPException(status_code=400, detail="Give a reason for the PO date (e.g. supplier asked for a PO dated before shipment)")
    note = f"PO date set to {d.strftime('%d/%m/%Y')}" + (f" (created {datetime.strptime(created[:10], '%Y-%m-%d').strftime('%d/%m/%Y')})" if created else "") + f" — {reason}"
    return {"po_date": d.isoformat(), "po_date_reason": reason, "po_date_set_by": _who(actor), "po_date_set_at": _now()}, note


def po_date_hist(sets: dict, created: str, stage: str, version: Optional[int] = None, prev: Optional[str] = None) -> dict:
    """pt.550 — structured fields on the 'po_date_set' history line (Back-Date Report): new / previous date, days before the real date."""
    d = sets.get("po_date")
    days = (_uae_day(created) - datetime.strptime(d, "%Y-%m-%d").date()).days if d and created else None
    return {"po_date": d, "prev_po_date": prev, "reason": sets.get("po_date_reason") or "", "days_back": days, "stage": stage,
            **({"version": version} if version is not None else {})}


class PoDateIn(BaseModel):
    po_date: Optional[str] = None   # YYYY-MM-DD; blank → back to the real date
    reason: Optional[str] = ""


@router.put("/purchase-orders/{po_id}/po-date")
async def set_po_date(po_id: str, body: PoDateIn, request: Request):
    """pt.545 — back-dated PO date (the supplier asks for one, e.g. imports from India): only the people under 'Can set a back-dated PO date'
    (Vibin, 007, Tharique) or a SuperAdmin. pt.548 — also after issue: the PO gets a new version and the PDF has to be re-sent.
    The real created / issued times never change."""
    actor, settings, caps = await _ctx(request)
    if not caps["po_date_editor"]:
        raise HTTPException(status_code=403, detail="Only SuperAdmin or the people named under 'Can set a back-dated PO date' can change the PO date")
    po = await _get_po(po_id, actor, caps)
    if po["status"] not in PO_DATE_STATUSES:
        raise HTTPException(status_code=400, detail=f"The PO date cannot be changed on a {po['status']} PO")
    sets, note = po_date_fields(body.po_date, body.reason, actor, settings, str(po.get("created_at") or ""))
    if sets["po_date"] == po.get("po_date") and sets["po_date_reason"] == (po.get("po_date_reason") or ""):
        return await get_po(po_id, request)   # pt.548 — nothing changed: no new version, no alert
    if po["status"] != "draft":
        sets.update(version=int(po.get("version") or 0) + 1, po_date_revised_at=_now())
        note += f" — after issue → version {sets['version']}, re-send the PDF to the supplier"
    stage = "draft" if po["status"] == "draft" else "after_issue"
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {**sets, "updated_at": _now()}, "$push": {"history": _hist(
        actor, "po_date_set", note, **po_date_hist(sets, str(po.get("created_at") or ""), stage, sets.get("version"), po.get("po_date")))}})
    await _audit(actor, "po_date_set", "po", po_id, po["number"], note, po.get("branch") or "")
    alerts.kick(alerts.notify_po_date({**po, **sets}, actor, settings))   # pt.546 — creator: "PO dated …, please issue it"
    return await get_po(po_id, request)


@router.post("/purchase-orders/{po_id}/issue")
async def issue_po(po_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not await can_manage_po(po, actor, caps):
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can issue it")
    await issue_core(po, actor, settings, body)
    return await get_po(po_id, request)


async def issue_core(po: dict, actor: dict, settings: dict, body: ActionIn) -> None:
    """pt.590 — the issue itself (also used by the automatic send once every sign-off is in)."""
    po_id = po["po_id"]
    if po["status"] != "draft":
        raise HTTPException(status_code=400, detail="Only draft purchase orders can be issued")
    supplier_same.require_real_name((po.get("supplier") or {}).get("name") or "", card=True)   # pt.643 — never a PO to 'Subscription'
    from routes import procurement_po_approval as po_approval
    po_approval.require_approved(po)  # pt.516 — every approver in the chain first
    po_docs.require_signatures(await po_docs.signature_status(po), "issued")  # pt.343 — no blank signature boxes on an issued PO
    po_docs.require_contacts(await po_docs.supplier_contacts(po))   # pt.598 — no PO goes out without the supplier's e-mail, mobile and WhatsApp
    from routes import procurement_paydue as paydue
    due_sets, due_note = paydue.issue_due(po, body.payment_due_date, bool(body.no_due_date))   # pt.568 — payment due date asked on issue
    audit = await po_amount_audit(po)  # pt.352 — deviation from the quotation / approved estimate is recorded, never blocks
    sets = {"status": "issued", "issued_at": _now(), "issued_by": _who(actor), "updated_at": _now(), **due_sets}
    hist = [_hist(actor, "issued", body.note or "")] + ([_hist(actor, "payment_due_set", due_note)] if due_note else [])
    if audit["flags"]:
        sets["amount_audit"] = {"at": _now(), "by": _who(actor), "flags": audit["flags"], "diff": audit.get("diff"), "over_estimate": audit.get("over_estimate"), "quote_total": (audit.get("quote") or {}).get("total"), "po_total": audit["po_total"]}
        hist.append(_hist(actor, "amount_audit", "Issued with an amount deviation — " + " · ".join(f["text"] for f in audit["flags"])))
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": sets, "$push": {"history": {"$each": hist}}})
    await _audit(actor, "po_issued", "purchase_order", po_id, po["number"], po["supplier"]["name"], po["branch"])
    if audit["flags"]:
        await _audit(actor, "po_amount_deviation", "purchase_order", po_id, po["number"], " · ".join(f["text"] for f in audit["flags"]), po["branch"])
    pr = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0})
    from routes import procurement_payreq as payreq
    alerts.kick(payreq.after_issue({**po, **sets}, pr, actor, settings))   # pt.566 — requester: 'PO issued — ask Accounts for the payment' (WhatsApp + e-mail)


@router.post("/purchase-orders/{po_id}/cancel")
async def cancel_po(po_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["procurement"]:
        raise HTTPException(status_code=403, detail="Only procurement can cancel purchase orders")
    po = await _get_po(po_id, actor, caps)
    if po["status"] not in ("draft", "issued"):
        raise HTTPException(status_code=400, detail="Goods have already been received against this PO")
    if not (body.note or "").strip():
        raise HTTPException(status_code=400, detail="A reason is required")
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {"status": "cancelled", "updated_at": _now()}, "$push": {"history": _hist(actor, "cancelled", body.note)}})
    await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$set": {"status": "approved", "po_id": None, "po_number": None, "updated_at": _now()}, "$push": {"history": _hist(actor, "po_cancelled", po["number"])}})
    await _audit(actor, "po_cancelled", "purchase_order", po_id, po["number"], body.note, po["branch"])
    alerts.kick(alerts.notify_po_cancelled(po, actor, settings, body.note or ""))  # pt.499 — 'cancelled — ignore the earlier message'
    return await get_po(po_id, request)


@router.post("/purchase-orders/{po_id}/close")
async def close_po(po_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["procurement"]:
        raise HTTPException(status_code=403, detail="Only procurement can close purchase orders")
    po = await _get_po(po_id, actor, caps)
    if po["status"] not in ("received", "partially_received"):
        raise HTTPException(status_code=400, detail="Only received (or partially received) POs can be closed")
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {"status": "closed", "closed_at": _now(), "updated_at": _now()}, "$push": {"history": _hist(actor, "closed", body.note or "")}})
    await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$set": {"status": "closed", "updated_at": _now()}, "$push": {"history": _hist(actor, "closed", po["number"])}})
    await _audit(actor, "po_closed", "purchase_order", po_id, po["number"], body.note or "", po["branch"])
    _pr_c = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0})
    if _pr_c and _pr_c.get("ticket_id") and not _pr_c.get("ticket_closed_at"):
        has_assets = await db.it_assets.count_documents({"ticket_id": _pr_c["ticket_id"], "status": "in_stock", "type": {"$ne": "furniture"}}) > 0
        await _sync_linked_ticket(_pr_c, "ready" if has_assets else "delivered", actor, body.note or "")
        await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$set": {"ticket_closed_at": _now()}})
    return await get_po(po_id, request)


def _fmt_date(s: Optional[str]) -> str:
    if not s:
        return "—"
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).strftime("%d/%m/%Y")
    except Exception:
        try:
            return date.fromisoformat(str(s)[:10]).strftime("%d/%m/%Y")
        except Exception:
            return str(s)


def _credit_days(terms: str) -> int:
    """'30 days' / 'Net 45' / 'COD' → 30 / 45 / 0. pt.434 — free-text terms from scanned quotations: '50% advance' is not 50 days."""
    t = str(terms or "")
    m = re.search(r"\bnet\s*(\d{1,3})\b", t, re.I) or re.search(r"(\d{1,3})\s*(?:days?|d)\b", t, re.I)
    if m:
        return int(m.group(1))
    m = re.search(r"(?<![\d.])(\d{1,3})(?![\d.]*\s*%)", t)
    return int(m.group(1)) if m and "%" not in t else 0


class PrintLine(BaseModel):
    line_id: str
    brand: Optional[str] = ""
    model: Optional[str] = None   # pt.350
    description: Optional[str] = None
    is_asset: Optional[bool] = None   # pt.515 — company asset (IT / furniture POs only)
    gross_weight: Optional[float] = None   # pt.544 — final weights on a gold / diamond PO (grams)
    net_weight: Optional[float] = None
    metal: Optional[str] = None   # pt.553 — import PO columns (blank = worked out)
    purity: Optional[str] = None
    stone_weight: Optional[float] = None
    pure_weight: Optional[float] = None
    hs_code: Optional[str] = None


ASSET_KINDS = {"it": "IT & electronics", "furniture": "Furniture & fixtures"}


def asset_kind(pr: dict) -> Optional[str]:
    """pt.515 — only IT goods and furniture can be company assets; display props, packaging, services… never."""
    cid = str((pr or {}).get("category_id") or "").lower()
    return cid if cid in ASSET_KINDS else None


def line_is_asset(ln: dict, kind: Optional[str]) -> bool:
    if not kind:
        return False
    return bool(ln["is_asset"]) if ln.get("is_asset") is not None else kind == "it"   # IT lines default to assets (pt.308)


class PrintDetailsIn(BaseModel):
    lines: Optional[List[PrintLine]] = None
    valid_till: Optional[str] = None
    credit_days: Optional[int] = None
    ref_no: Optional[str] = None
    ref_date: Optional[str] = None
    branch: Optional[str] = None   # pt.514 — cost center: HO can order for any store
    deliver_branch: Optional[str] = None   # pt.582 — deliver to another store than the cost center ('' = the cost center)
    payment_condition: Optional[str] = None   # pt.544 — e.g. "Advance payment prior to delivery" (printed on the PO)
    dispatch_by: Optional[str] = None   # pt.553 — import PO header (YYYY-MM-DD, '' = expected delivery)
    gold_rate: Optional[float] = None   # pt.553 — fixed gold rate per ounce in the PO currency (0 = not printed)


class SealIn(BaseModel):
    company_seal: bool


@router.put("/purchase-orders/{po_id}/print-details")
async def po_print_details(po_id: str, body: PrintDetailsIn, request: Request):
    """pt.342 — brand per line, valid-till, credit period, quotation reference for the PDF. Editing an ISSUED PO bumps the version number."""
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not await can_manage_po(po, actor, caps):
        raise HTTPException(status_code=403, detail="Only procurement, the person who raised this PO or the category's PO owner can edit it")
    if po["status"] in ("cancelled", "closed"):
        raise HTTPException(status_code=400, detail=f"A {po['status']} purchase order cannot be edited")
    upd = {"updated_at": _now()}
    notes = []
    if body.branch is not None and body.branch.strip().upper() != str(po.get("branch") or "").upper():
        b = await db.branches.find_one({"$or": [{"branch_id": body.branch.strip().upper()}, {"name": body.branch.strip().upper()}]}, {"_id": 0, "branch_id": 1, "name": 1})
        if not b:
            raise HTTPException(status_code=400, detail=f"Unknown store / cost center '{body.branch}'")
        upd["branch"] = str(b.get("name") or b.get("branch_id")).upper()
        notes.append(f"cost center {po.get('branch')} → {upd['branch']}")
    if body.deliver_branch is not None:
        want = body.deliver_branch.strip().upper()
        if want:
            b = await db.branches.find_one({"$or": [{"branch_id": want}, {"name": want}]}, {"_id": 0, "branch_id": 1, "name": 1})
            if not b:
                raise HTTPException(status_code=400, detail=f"Unknown store '{body.deliver_branch}' to deliver to")
            want = str(b.get("name") or b.get("branch_id")).upper()
        if want == str(upd.get("branch") or po.get("branch") or "").upper():
            want = ""
        if want != str(po.get("deliver_branch") or ""):
            upd["deliver_branch"] = want or None
            notes.append(f"deliver to {want or 'the cost center'}")
    if body.lines is not None:
        by_id = {l.line_id: l for l in body.lines}
        kind = asset_kind(await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "category_id": 1}) or {})
        if not kind and any(e.is_asset for e in body.lines):
            raise HTTPException(status_code=400, detail="Only IT or furniture items can be marked as company assets — display items, packaging and services are not assets")
        lines = []
        for ln in po["lines"]:
            e = by_id.get(ln["line_id"])
            if e:
                ln = {**ln, "brand": (e.brand or "").strip()[:60], **({"model": (e.model or "").strip()[:80]} if e.model is not None else {}),
                      **({"description": e.description.strip()[:200]} if e.description and e.description.strip() else {})}
                if po.get("with_weights") and (e.gross_weight is not None or e.net_weight is not None):   # pt.544
                    try:
                        g = fx.clean_weight(e.gross_weight, "Gross weight") if e.gross_weight is not None else ln.get("gross_weight")
                        n = fx.clean_weight(e.net_weight, "Net weight") if e.net_weight is not None else ln.get("net_weight")
                    except ValueError as ex:
                        raise HTTPException(status_code=400, detail=f"{ln.get('description')}: {ex}")
                    if g is not None and n is not None and n > g + 1e-9:
                        raise HTTPException(status_code=400, detail=f"{ln.get('description')}: net weight cannot be more than gross weight")
                    if (g, n) != (ln.get("gross_weight"), ln.get("net_weight")):
                        notes.append(f"{ln.get('description')}: gross {g or 0:g} g · net {n or 0:g} g")
                    ln["gross_weight"], ln["net_weight"] = g, n
                for k in ("metal", "purity", "hs_code"):   # pt.553 — import PO columns
                    v = getattr(e, k)
                    if v is not None and v.strip()[:40] != (ln.get(k) or ""):
                        ln[k] = v.strip()[:40]
                        notes.append(f"{ln.get('description')}: {k.replace('_', ' ')} {ln[k] or '—'}")
                for k, label in (("stone_weight", "Stone weight"), ("pure_weight", "Pure weight")):
                    v = getattr(e, k)
                    if v is not None:
                        try:
                            w = fx.clean_weight(v, label) if v else None
                        except ValueError as ex:
                            raise HTTPException(status_code=400, detail=f"{ln.get('description')}: {ex}")
                        if w != ln.get(k):
                            ln[k] = w
                            notes.append(f"{ln.get('description')}: {label.lower()} {w or 0:g} g")
                if kind and e.is_asset is not None and bool(e.is_asset) != line_is_asset(ln, kind):
                    if ln.get("asset_tags"):
                        raise HTTPException(status_code=400, detail=f"'{ln.get('description')}' already has asset tags — change it in the asset register")
                    ln["is_asset"] = bool(e.is_asset)
                    notes.append(f"{ln.get('description')}: {'company asset' if e.is_asset else 'not an asset'}")
            lines.append(ln)
        upd["lines"] = lines
    if body.payment_condition is not None and body.payment_condition.strip() != (po.get("payment_condition") or ""):
        upd["payment_condition"] = upd["payment_terms"] = body.payment_condition.strip()[:200]
        notes.append(f"payment condition: {upd['payment_condition'] or '—'}")
    imp = dict(po.get("import_details") or {})
    if body.dispatch_by is not None and body.dispatch_by.strip()[:10] != (imp.get("dispatch_by") or ""):
        imp["dispatch_by"] = body.dispatch_by.strip()[:10]
        notes.append(f"dispatch by {imp['dispatch_by'] or 'expected delivery'}")
    if body.gold_rate is not None and float(body.gold_rate or 0) != float(imp.get("gold_rate") or 0):
        if not (0 <= body.gold_rate <= 1_000_000):
            raise HTTPException(status_code=400, detail="Gold rate must be a price per ounce")
        imp["gold_rate"] = round(float(body.gold_rate), 2) or None
        notes.append(f"gold rate {imp['gold_rate'] or '—'} per ounce")
    if imp != (po.get("import_details") or {}):
        upd["import_details"] = imp
    for k in ("valid_till", "ref_no", "ref_date"):
        v = getattr(body, k)
        if v is not None:
            upd[k] = v.strip()[:60] if isinstance(v, str) else v
    if body.credit_days is not None:
        if not (0 <= body.credit_days <= 365):
            raise HTTPException(status_code=400, detail="Credit period must be 0–365 days")
        upd["credit_days"] = body.credit_days
    if po["status"] != "draft":
        upd["version"] = int(po.get("version") or 0) + 1
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": upd, "$push": {"history": _hist(actor, "print_details", "PO print details updated" + (f" ({'; '.join(notes)})" if notes else "") + (f" → version {upd['version']}" if "version" in upd else ""))}})
    if po["status"] == "draft" and (po.get("approval") or {}).get("status") in ("pending", "approved"):  # pt.516 — an edited PO is approved again from the first box
        sig = lambda ls: [(l.get("description") or "", l.get("brand") or "", l.get("model") or "", bool(l.get("is_asset")), l.get("gross_weight"), l.get("net_weight"),
                             *(l.get(k) for k in ("metal", "purity", "stone_weight", "pure_weight", "hs_code"))) for l in ls]  # noqa: E731 — pt.553 import fields too
        if any((sig(v) != sig(po.get("lines") or [])) if k == "lines" else (v or None) != (po.get(k) or None) for k, v in upd.items() if k not in ("updated_at", "version")):
            from routes import procurement_po_approval as po_approval
            await po_approval.start(await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0, "history": 0}), actor, settings)
    return _clean(await db.proc_purchase_orders.find_one({"po_id": po_id}, {"_id": 0}))


def seal_on(po: dict) -> bool:
    """pt.552 — the company seal is printed unless it was switched off on the request / PO."""
    return bool(po.get("company_seal", True))


def seal_locked(po: dict) -> bool:
    """pt.552 — the seal choice is fixed once the PO went to the supplier (e-mail / WhatsApp) or is closed / cancelled."""
    return bool(po.get("supplier_emails") or po.get("supplier_whatsapps")) or po.get("status") in ("cancelled", "closed")


def seal_approver_ids(po: dict) -> list:
    return [str(s.get("employee_id")) for s in ((po.get("approval") or {}).get("steps") or []) if s.get("employee_id")]


@router.put("/purchase-orders/{po_id}/company-seal")
async def set_company_seal(po_id: str, body: SealIn, request: Request):
    """pt.552 — seal on / off on the PO until it is sent to the supplier: the PO's buyer / PO owner, its approvers, or an admin."""
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    if not (await can_manage_po(po, actor, caps) or caps["admin"] or str(actor.get("employee_id") or "") in seal_approver_ids(po)):
        raise HTTPException(status_code=403, detail="Only the person who raised this PO, its approvers, procurement or an admin can change the company seal")
    if seal_locked(po):
        raise HTTPException(status_code=400, detail="This PO has already gone to the supplier — the company seal can only be changed before it is sent")
    if bool(body.company_seal) == seal_on(po):
        return await get_po(po_id, request)
    upd = {"company_seal": bool(body.company_seal), "updated_at": _now()}
    note = "Company seal " + ("switched on" if body.company_seal else "switched off")
    if po["status"] != "draft":
        upd["version"] = int(po.get("version") or 0) + 1
        note += f" → version {upd['version']}"
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": upd, "$push": {"history": _hist(actor, "company_seal", note)}})
    await _audit(actor, "po_company_seal", "po", po_id, po["number"], note, po.get("branch") or "")
    return await get_po(po_id, request)


def _addr_lines(addr: str) -> list:
    """Split a one-line address at the first comma after ~40 chars so the header reads like the sample (or on explicit newlines)."""
    a = str(addr or "").strip()
    if not a:
        return []
    if "\n" in a:
        return [x.strip() for x in a.split("\n") if x.strip()]
    if len(a) <= 55:
        return [a]
    cut = a.find(",", 40)
    return [a[: cut + 1].strip(), a[cut + 1:].strip()] if 0 < cut < len(a) - 5 else [a]


def _short_name(name: str) -> str:
    parts = [p for p in str(name or "").split() if p]
    return " ".join(parts[:2]).upper() if parts else ""


FOUR_SIGN_FIELDS = ("po_line_manager_id", "po_director_id", "po_owner_id")
FOUR_SIGN_DEFAULT_OWNER = "007"


def four_signers_on(cat: dict) -> bool:
    """pt.519 — Marketing POs carry 4 signatures (Prepared → Line Manager → Director → Owner) unless SuperAdmin / 007 switch it off."""
    v = cat.get("po_four_signers")
    return bool(v) if v is not None else cat.get("category_id") == "marketing"


def ops_chain_on(cat: dict) -> bool:
    """IT & Electronics POs: Prepared by = whoever raises the PO · Checked and Verified by = the Category Head (IT Head) ·
    Approved by = the Operations Head (Settings → Operations). Stamped on the PO when it is created (`signer_rule`), so older POs keep their boxes."""
    v = cat.get("po_ops_chain")
    return (bool(v) if v is not None else cat.get("category_id") == "it") and not four_signers_on(cat)


def po_preparer(po: dict) -> dict:
    """Box 1 'Prepared by': the PO's creator on `ops_chain` POs, else the person who raised the request (pt.514)."""
    cb, rq = po.get("created_by") or {}, po.get("requested_by") or {}
    if po.get("signer_rule") == "ops_chain" and cb.get("employee_id") and str(cb["employee_id"]) != "system":
        return cb
    return rq if rq.get("employee_id") and str(rq.get("employee_id")) != "system" else cb


async def _signers_for(po: dict, pr: dict, settings: Optional[dict] = None) -> list:
    """Prepared by = who created the PO · Checked = category override → Category Head approval → Tech validator ·
    Approved = category override → MD → Operations → the last approval in the chain.
    pt.519 — 4-signature categories: Prepared by · Line Manager (creator's manager) · Director (creator's director) · Owner (007); each box can be fixed per category.
    pt.561 — an approval given on someone's behalf shows that person (and their signature), not the admin who pressed it; the Chairman / MD
    (settings.senior_signer_ids) sign only POs above md_threshold (0 = never)."""
    settings = settings or await get_settings()
    cat = await db.proc_categories.find_one({"category_id": pr.get("category_id") or ""}, {"_id": 0, "category_id": 1, "owner_ids": 1, "po_checked_by_id": 1, "po_approved_by_id": 1, "po_four_signers": 1, **{k: 1 for k in FOUR_SIGN_FIELDS}}) or {}
    approvals = [a for a in (pr.get("approvals") or []) if (a.get("action") or "approved") in ("approved", "approve")]
    by_stage = {a.get("stage"): a for a in approvals}
    paused = bool(settings.get("senior_approval_paused"))   # pt.591 — no MD / Chairman box at any amount; the final box is Javeed
    seniors = {str(x) for x in settings.get("senior_signer_ids") or []} | ({str(x) for x in settings.get("md_ids") or []} if paused else set())
    limit = _r2(settings.get("md_threshold") or 0)
    seniors_sign = not paused and limit > 0 and _r2(po.get("total_aed") if po.get("total_aed") is not None else fx.to_aed(po.get("total"), po.get("currency"), po.get("fx_per_aed"))) > limit
    full_pr: dict = {}

    def _skip(who):
        return bool(who and who.get("employee_id") and not seniors_sign and str(who["employee_id"]) in seniors)

    async def _user(eid):
        if not eid:
            return None
        u = await db.users.find_one({"employee_id": str(eid)}, {"_id": 0, "employee_id": 1, "name": 1, "signature": 1})
        return {"employee_id": u["employee_id"], "name": u.get("name") or "", "signature": u.get("signature")} if u else None

    async def _ok_user(eid):
        u = await _user(eid)
        return None if _skip(u) else u

    async def _from(a):
        if not a:
            return None
        who = {"employee_id": str((a.get("by") or {}).get("employee_id") or ""), "name": (a.get("by") or {}).get("name") or ""}
        if a.get("on_behalf"):
            named = a.get("on_behalf_of")
            if named is None:   # approved on behalf before pt.561 — the stage's named approver today
                if not full_pr:
                    full_pr.update(await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0}) or pr)
                named = [{"employee_id": str(p.get("employee_id")), "name": p.get("name") or ""} for p in await alerts.stage_approvers(a.get("stage"), settings, full_pr) if p.get("employee_id")]
            named = [n for n in named if str(n.get("employee_id")) != who["employee_id"]]
            if named:
                who = {"employee_id": str(named[0]["employee_id"]), "name": named[0].get("name") or ""}
        return None if _skip(who) else who

    prep = po_preparer(po)   # pt.514 — the person who raised the request; on IT ('ops_chain') POs the person who raised the PO
    ops_chain = po.get("signer_rule") == "ops_chain"
    prepared = {"employee_id": str(prep.get("employee_id") or ""), "name": prep.get("name") or ""}
    if four_signers_on(cat):
        creator = await db.users.find_one({"employee_id": prepared["employee_id"]}, {"_id": 0, "manager_id": 1, "director_id": 1}) or {}
        boxes = [("Prepared by", prepared)] + [(label, who) for label, who in (
                 ("Checked by (Manager)", await _user(cat.get("po_line_manager_id") or creator.get("manager_id"))),
                 ("Verified by (Director)", await _user(cat.get("po_director_id") or creator.get("director_id"))),
                 ("Approved by (Owner)", await _user(cat.get("po_owner_id") or FOUR_SIGN_DEFAULT_OWNER))) if not _skip(who)]
    else:
        checked = await _ok_user(cat.get("po_checked_by_id")) or await _from(by_stage.get("pending_category_head")) or await _from(by_stage.get("pending_validation")) \
            or await _from(by_stage.get("admin_direct")) or await _ok_user((cat.get("owner_ids") or [None])[0])  # pt.566 — no category head / checker → left blank for the admin to set (no department-head fallback) · pt.435 — direct POs: the admin checks too · pt.552 — head approved as line manager → the category head checks
        approved = await _ok_user(cat.get("po_approved_by_id")) or await _from(by_stage.get("pending_md")) or await _from(by_stage.get("pending_operations")) or await _from(approvals[-1] if approvals else None)
        if ops_chain:   # the IT Head checks, the Operations Head approves — never whoever happened to approve the request last (e.g. another department's head)
            checked = await _ok_user(cat.get("po_checked_by_id")) or await _ok_user((cat.get("owner_ids") or [None])[0]) or checked
            approved = await _ok_user(cat.get("po_approved_by_id")) or await _ok_user((settings.get("operations_ids") or [None])[0]) or approved
        if paused and settings.get("final_approver_id"):
            approved = await _user(settings["final_approver_id"]) or approved
        boxes = [("Prepared by", prepared), ("Checked and Verified by", checked), ("Approved by", approved)]
    fixed = {str(b.get("label")): str(b.get("employee_id") or "") for b in po.get("signers_set") or []}   # pt.591 — boxes fixed on this PO by the owner
    if fixed:
        boxes = [(label, (await _user(fixed[label]) if fixed.get(label) else None) or who) for label, who in boxes]
    out = []
    for label, who in boxes:
        who = dict(who or {})
        if who.get("employee_id") and "signature" not in who:
            who["signature"] = ((await _user(who["employee_id"])) or {}).get("signature")
        out.append({"label": label, "employee_id": who.get("employee_id") or "", "name": _short_name(who.get("name") or ""), "signature": who.get("signature")})
    return out


def _merge_boxes(signers: list) -> list:
    """pt.561 — on the PDF one person shows once: 'Prepared by' + 'Approved by' (same person) → one 'Prepared & Approved by' box."""
    out: list = []
    for sg in signers:
        same = next((x for x in out if sg.get("employee_id") and x.get("employee_id") == sg["employee_id"]), None)
        if not same:
            out.append(dict(sg, _labels=[sg.get("label") or ""]))
            continue
        same["_labels"].append(sg.get("label") or "")
        if not same.get("image") and sg.get("image"):
            same["image"] = sg["image"]
    for x in out:
        labels = x.pop("_labels")
        if len(labels) > 1:
            parts = [re.sub(r"\s*\(.*?\)", "", lb).replace(" by", "").strip() for lb in labels]
            x["label"] = (", ".join(parts[:-1]) + " & " + parts[-1] + " by").replace("Checked and Verified", "Checked")
    return out


def _flat_branch(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


async def store_names() -> dict:
    """pt.582 — every spelling of a store (MEENABAZAR, Meena Bazar…) → the store's name in Branch Management."""
    out = {}
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata.branch_id": 1, "metadata.is_active": 1}):
        name = str((m.get("metadata") or {}).get("branch_id") or m.get("value") or "").upper()
        for k in (m.get("value"), (m.get("metadata") or {}).get("branch_id")):
            if _flat_branch(k) and (_flat_branch(k) not in out or (m.get("metadata") or {}).get("is_active") is not False):
                out[_flat_branch(k)] = name
    return out


async def branch_profile(name: str) -> dict:
    """pt.582 — a store's address · phone · e-mail · trade licence as kept in Branch Management / Licence Calendar (the TRN is the company's)."""
    from helpers.branch_scope import normalize_branch
    raw = str(name or "").strip().upper()
    names = await store_names()
    key = names.get(_flat_branch(raw)) or names.get(_flat_branch(normalize_branch(raw))) or raw
    m = await db.masters.find_one({"master_type": "branch", "$or": [{"metadata.branch_id": key}, {"value": key}]}, {"_id": 0, "metadata": 1}) or {}
    md = m.get("metadata") or {}
    return {"branch": key, "address": md.get("address") or "", "phone": md.get("phone") or "", "email": md.get("email") or "",
            "trade_licence": str((((md.get("docs") or {}).get("trade_licence") or {}).get("number")) or "")}


async def po_pdf_context(po: dict, settings: dict, with_images: bool = True) -> dict:
    """Everything the PDF needs (also served by GET /purchase-orders/{id}/print-preview for the portal)."""
    from fastapi.concurrency import run_in_threadpool
    from helpers import object_storage
    from helpers.po_pdf import amount_in_words
    pr = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0, "approvals": 1, "category_id": 1, "number": 1, "category_name": 1}) or {}
    co_name = settings.get("company_name") or "Nishka Jewellery LLC"
    co_addr = settings.get("company_address") or ""
    co = {"name": co_name, "address_lines": _addr_lines(co_addr), "phone": settings.get("company_phone") or "", "trn": settings.get("company_trn") or ""}
    ho = str(settings.get("ho_branch") or "HO").upper()
    # pt.582 — owner: HO raises and pays every PO (Invoice to = HO), the goods go to the store picked on the PO (Deliver to = that
    # store's address · trade licence · phone · e-mail from Branch Management / Licence Calendar; one company TRN)
    prof, ho_prof = await asyncio.gather(branch_profile(po.get("deliver_branch") or po["branch"]), branch_profile(ho))
    full_addr = co_addr + (", UAE" if co_addr and "UAE" not in co_addr.upper() and "EMIRATES" not in co_addr.upper() else "")
    invoice_to = {"name": co_name, "address": full_addr or ho_prof["address"], "phone": co["phone"] or ho_prof["phone"], "email": ho_prof["email"], "trn": co["trn"]}
    is_ho = prof["branch"] == ho
    deliver_to = {"name": co_name if is_ho else f"{co_name} — {prof['branch']}", "address": prof["address"] or invoice_to["address"],
                  "phone": prof["phone"] or (invoice_to["phone"] if is_ho else ""), "email": prof["email"], "trn": co["trn"],
                  "trade_licence": prof["trade_licence"] or (str(settings.get("company_trade_licence") or "").strip() if is_ho else "")}
    sup = po.get("supplier") or {}
    live_sup = await db.proc_suppliers.find_one({"supplier_id": po.get("supplier_id")}, {"_id": 0, "iec_code": 1, "country": 1, "address2": 1, "pan": 1, "rcmc": 1, "bank_beneficiary": 1, "bank_name": 1, "bank_ifsc": 1, "bank_branch": 1,
                                                                                         "bank_account": 1, "bank_swift": 1, "bank_intermediaries": 1}) or {}
    if str(settings.get("company_trade_licence") or "").strip():   # pt.553 — trade licence beside the TRN
        invoice_to = {**invoice_to, "trade_licence": str(settings["company_trade_licence"]).strip()}
        co["trade_licence"] = invoice_to["trade_licence"]
    if fx.is_import(live_sup or sup) and str(settings.get("company_import_code") or "").strip():   # pt.552 — import PO: Nishka's import code under Invoice to
        invoice_to = {**invoice_to, "import_code": str(settings["company_import_code"]).strip()}
    phones = [x.strip() for x in re.split(r"[,/|;]| {2,}", str(sup.get("phone") or "")) if x.strip()]
    signers = await _signers_for(po, pr, settings)
    sigs = [sg.pop("signature", None) or {} for sg in signers]

    async def _img(path):
        res = await run_in_threadpool(object_storage.get_object, path)
        return res[0] if res else None
    if with_images:   # pt.552 — signatures + logo fetched in parallel (was one after another, ~5 s per PDF)
        *imgs, logo = await asyncio.gather(*[_img(sg["path"]) for sg in sigs if sg.get("path")], po_docs.logo_for_pdf(settings))
    else:
        imgs, logo = [], {"bytes": None, "custom": bool((settings.get("company_logo") or {}).get("path"))}  # pt.343
    it = iter(imgs)
    for sg, sig in zip(signers, sigs):
        sg["has_signature"] = bool(sig.get("path"))
        if with_images and sig.get("path"):
            sg["image"] = next(it)
    signers = _merge_boxes(signers)
    ack = po.get("supplier_ack") or {}
    po_date = po_doc_date(po)   # pt.545 — a back-dated PO date when one was set
    credit = po.get("credit_days") if po.get("credit_days") is not None else _credit_days(po.get("payment_terms") or "")
    ctx = {
        "print_date": _fmt_date(po["po_date"] if po.get("po_date") else datetime.now(timezone.utc).isoformat()), "company": co, "deliver_to": deliver_to, "invoice_to": invoice_to, "logo": logo["bytes"], "logo_custom": logo["custom"],
        "po": {"number": po["number"], "date": _fmt_date(po_date), "valid_till": _fmt_date(po.get("valid_till")) if po.get("valid_till") else "", "version": int(po.get("version") or 0),
               "credit_days": int(credit or 0), "currency": po.get("currency") or settings.get("currency") or "AED"},
        "supplier": {"name": sup.get("name") or "", "address_lines": [x for x in [str(sup.get("address") or "").strip(), str(sup.get("address2") or live_sup.get("address2") or "").strip()] if x] or _addr_lines(sup.get("address") or ""),
                     "contact_person": sup.get("contact_person") or "", "email": sup.get("email") or "", "phones": phones, "trn": sup.get("trn") or "", "website": sup.get("website") or "",
                     "iec_code": live_sup.get("iec_code") or sup.get("iec_code") or "",
                     **{k: live_sup.get(k) or ([] if k == "bank_intermediaries" else "") for k in ("pan", "rcmc", "bank_beneficiary", "bank_name", "bank_account", "bank_swift", "bank_intermediaries")},
                     "tax_label": fx.tax_label(fx.supplier_country(sup)) if fx.supplier_country(sup) else "TRN"},
        "lines": [{"item": ln.get("description") or "", "model": ln.get("model") or "", "brand": ln.get("brand") or "", "unit_price": ln.get("unit_price"), "qty": ln.get("qty"), "amount": ln.get("total"),
                   "list_price": ln.get("list_price"), "discount": ln.get("discount"),   # pt.580 — price, discount and net amount
                   "asset": line_is_asset(ln, asset_kind(pr)), "asset_tags": ln.get("asset_tags") or [],
                   "gross_weight": ln.get("gross_weight"), "net_weight": ln.get("net_weight"), "price_is_total": bool(ln.get("price_is_total")),
                   "ornament": fx.ornament_text(ln)} for ln in po.get("lines") or []],
        "subtotal": po.get("subtotal"), "vat_pct": po.get("vat_pct"), "vat": po.get("vat_amount"), "total": po.get("total"), "words": amount_in_words(po.get("total") or 0, po.get("currency") or "AED"),
        # pt.544 — gold / diamond POs: gross + net weight columns · payment condition · AED equivalent of a USD / INR PO
        "weights": bool(po.get("with_weights") or any(ln.get("gross_weight") is not None or ln.get("net_weight") is not None for ln in po.get("lines") or [])),
        "payment_condition": po.get("payment_condition") or "",
        "aed_equivalent": {"amount": po.get("total_aed") if po.get("total_aed") is not None else fx.to_aed(po.get("total"), po.get("currency"), po.get("fx_per_aed")),
                           "rate_text": fx.rate_text(po.get("currency"), po.get("fx_per_aed"))} if fx.norm(po.get("currency")) != "AED" else None,
        "terms": list(settings.get("po_terms") or PO_TERMS_DEFAULT), "ref_no": po.get("ref_no") or "", "ref_date": _fmt_date(po.get("ref_date")) if po.get("ref_date") else "",
        "signers": signers, "pr_number": pr.get("number") or po.get("pr_number"),
        # pt.561 — supplier acceptance box on every PO: filled once the supplier confirmed by the e-mail link / reply
        "acceptance": {"name": ack.get("name") or "", "date": _fmt_date(ack.get("at")), "via": {"email": "e-mail reply", "email_recorded": "e-mail reply", "signed_copy": "signed copy"}.get(ack.get("source"), "e-mail link")} if ack.get("status") == "confirmed" else None,
        "company_seal": seal_on(po), "seal": po_docs.company_seal() if with_images and seal_on(po) else None,
    }
    if po.get("is_bill"):   # pt.560 — bill PO: 'not sent' line, approvals instead of signatures
        from routes import procurement_bill_po as bill_po
        ctx.update(bill_po.pdf_extras(po, pr))
    elif import_po.applies(po, pr.get("category_id"), live_sup if live_sup.get("country") else sup):   # pt.553 — jewellery import → helpers/import_po_pdf.py
        ctx.update(import_po.context(po, settings, live_sup, ctx["lines"], int(credit or 0)))
    return ctx


@router.get("/purchase-orders/{po_id}/print-preview")
async def po_print_preview(po_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    return await po_pdf_context(po, settings, with_images=False)


@router.get("/purchase-orders/{po_id}/pdf")
async def po_pdf(po_id: str, request: Request):
    """pt.342 — the Nishka PO layout (sample NJLLC-PO-1002): pink band, Delivery-to / Invoice-to / Supplier blocks, item table, VAT, words, terms, signatures."""
    from helpers.po_pdf import build_po_pdf
    actor, settings, caps = await _ctx(request)
    po = await _get_po(po_id, actor, caps)
    pdf = build_po_pdf(await po_pdf_context(po, settings))
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{po["number"]}.pdf"'})


# ─────────────────────────────── GRN ───────────────────────────────
@router.get("/grns")
async def list_grns(request: Request, po_id: Optional[str] = None, branch: Optional[str] = None, limit: int = 200):
    actor, settings, caps = await _ctx(request)
    filt = _branch_filter(actor, caps)
    if po_id:
        filt["po_id"] = po_id
    if branch:
        filt["branch"] = branch.upper()
    rows = await db.proc_grns.find(filt, {"_id": 0}).sort("received_at", -1).to_list(max(1, min(limit, 1000)))
    return {"grns": rows}


@router.post("/purchase-orders/{po_id}/grn")
async def create_grn(po_id: str, body: GRNIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["manager"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only the store manager or procurement can receive goods")
    po = await _get_po(po_id, actor, caps)
    if po["status"] not in ("issued", "partially_received"):
        raise HTTPException(status_code=400, detail="Goods can only be received against an issued purchase order")
    service = is_service(await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "supply_kind": 1}))   # pt.590 — no stock for a service
    po_lines = {ln["line_id"]: ln for ln in po["lines"]}
    grn_lines, any_qty = [], False
    for gl in body.lines:
        ln = po_lines.get(gl.line_id)
        if not ln:
            raise HTTPException(status_code=400, detail=f"Unknown PO line {gl.line_id}")
        remaining = float(ln["qty"]) - float(ln.get("received_qty") or 0)
        if gl.received_qty > remaining + 1e-9:
            raise HTTPException(status_code=400, detail=f"'{ln['description']}': receiving {gl.received_qty:g} exceeds the remaining {remaining:g}")
        if gl.received_qty <= 0 and not gl.rejected_qty:
            continue
        any_qty = True
        grn_lines.append({"line_id": gl.line_id, "item_id": ln.get("item_id"), "description": ln["description"], "unit": ln.get("unit"), "ordered_qty": ln["qty"],
                          "previously_received": _r2(ln.get("received_qty") or 0), "received_qty": float(gl.received_qty), "rejected_qty": float(gl.rejected_qty or 0),
                          "unit_price": ln["unit_price"], "remarks": gl.remarks or ""})
    if not any_qty:
        raise HTTPException(status_code=400, detail="Enter a received quantity on at least one line")
    dn_no = (body.delivery_note_no or "").strip()
    if dn_no and not body.allow_duplicate_note:  # pt.435 — guard against receiving the same delivery note twice
        dup = await db.proc_grns.find_one({"po_id": po_id, "delivery_note_no": {"$regex": f"^{re.escape(dn_no)}$", "$options": "i"}}, {"_id": 0, "number": 1})
        if dup:
            raise HTTPException(status_code=409, detail=f"Delivery note {dn_no} was already received on {dup['number']} — check the note number, or confirm this is a second receipt against the same note")
    received_at = body.received_at or _now()
    grn = {"grn_id": str(uuid.uuid4()), "number": await next_number("GRN"), "po_id": po_id, "po_number": po["number"], "supplier_id": po["supplier_id"],
           "supplier_name": po["supplier"]["name"], "branch": po["branch"], "delivery_note_no": dn_no, "received_at": received_at,
           "received_by": _who(actor), "notes": body.notes or "", "lines": grn_lines, "status": "posted", "created_at": _now(),
           "total_value": _r2(sum(l["received_qty"] * l["unit_price"] for l in grn_lines)), "service": service}
    if body.file_id:
        fdoc = await db[catalog.FILES].find_one({"file_id": body.file_id, "deleted": {"$ne": True}, "$or": [{"pr_id": po.get("pr_id")}, {"uploaded_by.employee_id": str(actor.get("employee_id"))}]}, {"_id": 0})
        if fdoc:
            grn["delivery_note_file"] = catalog.public_file(fdoc)
            if po.get("pr_id") and not await db.proc_requisitions.find_one({"pr_id": po["pr_id"], "attachments.file_id": body.file_id}, {"_id": 1}):
                att = {**catalog.public_file(fdoc), "kind": "delivery_note", "by": _who(actor), "at": _now(), "source": "grn", "grn_number": grn["number"]}
                await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$push": {"attachments": att, "history": _hist(actor, "attachment_added", f"Delivery note {dn_no or ''} · {grn['number']}".strip())}, "$set": {"updated_at": _now()}})
    await db.proc_grns.insert_one(grn)
    for gl in grn_lines:
        ln = po_lines[gl["line_id"]]
        ln["received_qty"] = _r2(float(ln.get("received_qty") or 0) + gl["received_qty"])
        ln["rejected_qty"] = _r2(float(ln.get("rejected_qty") or 0) + gl["rejected_qty"])
        if gl["received_qty"] > 0 and not service:
            await db.proc_stock_movements.insert_one({
                "mv_id": str(uuid.uuid4()), "type": "IN", "item_id": gl.get("item_id"), "item_name": gl["description"], "branch": po["branch"], "qty": gl["received_qty"],
                "unit": gl.get("unit"), "unit_cost": gl["unit_price"], "ref_type": "GRN", "ref_id": grn["grn_id"], "ref_number": grn["number"], "at": received_at, "by": _who(actor), "reason": f"Goods receipt against {po['number']}",
            })
    po["lines"] = list(po_lines.values())
    new_status = _po_status_from_lines(po)
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {"lines": po["lines"], "status": new_status, "updated_at": _now()}, "$push": {"history": _hist(actor, "grn_posted", f"{grn['number']} · " + ("service received / done" if service else f"{sum(l['received_qty'] for l in grn_lines):g} units"))}})
    await _audit(actor, "grn_posted", "grn", grn["grn_id"], grn["number"], f"{po['number']} · {po['supplier']['name']}", po["branch"])
    _pr_g = await db.proc_requisitions.find_one({"pr_id": po["pr_id"]}, {"_id": 0})
    # pt.308/515 — IT goods and furniture lines marked as company assets become assets in stock (one per unit) carrying PR / PO / supplier / cost
    kind = asset_kind(_pr_g or {})
    asset_lines = set() if service else {ln["line_id"] for ln in po["lines"] if line_is_asset(ln, kind)}
    if _pr_g and asset_lines:
        from routes.assets import create_assets_from_grn
        made = await create_assets_from_grn(_pr_g, po, {**grn, "lines": [gl for gl in grn_lines if gl["line_id"] in asset_lines]}, actor, asset_type="furniture" if kind == "furniture" else None)
        if made:
            await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$push": {"history": _hist(actor, "assets_created", ", ".join(m["tag"] for m in made)), "assets": {"$each": made}}})
            for lid in {m["line_id"] for m in made}:
                await db.proc_purchase_orders.update_one({"po_id": po_id, "lines.line_id": lid}, {"$push": {"lines.$.asset_tags": {"$each": [m["tag"] for m in made if m["line_id"] == lid]}}})
    if new_status == "received" and _pr_g and _pr_g.get("status") == "po_created":
        await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$set": {"status": "goods_received", "goods_received": {"by": _who(actor), "at": _now(), "grn": grn["number"], "note": body.notes or ""}, "updated_at": _now()},
                                                                        "$push": {"history": _hist(actor, "goods_received", f"{grn['number']} — " + ("service received / done" if service else "fully received"))}})
        _pr_g = {**_pr_g, "status": "goods_received"}
    if new_status == "received" and _pr_g and _pr_g.get("ticket_id") and not _pr_g.get("ticket_closed_at"):
        # pt.305/308 — fully delivered → asset-backed tickets wait for collection + receipt confirmation; others close
        has_assets = await db.it_assets.count_documents({"ticket_id": _pr_g["ticket_id"], "status": "in_stock", "type": {"$ne": "furniture"}}) > 0
        await _sync_linked_ticket(_pr_g, "ready" if has_assets else "delivered", actor, grn["number"])
        await db.proc_requisitions.update_one({"pr_id": po["pr_id"]}, {"$set": {"ticket_closed_at": _now()}})
    if body.signature:  # pt.436 — the receiver signed on the pad: stamped proof PDF + (optionally) proof of delivery to the supplier
        from routes import procurement_grnproof as grnproof
        sig = grnproof.SignIn(strokes=body.signature.get("strokes") or [], width=float(body.signature.get("width") or 0), height=float(body.signature.get("height") or 0),
                              signer_name=body.signer_name or "", send_proof=body.send_proof)
        grn = await grnproof.sign_grn(_clean(grn), po, actor, sig, settings)
    return _clean(grn)


# ─────────────────────────────── invoices + 3-way match ───────────────────────────────
def _three_way_match(po: dict, inv_lines: List[dict], vat_amount: float, tolerance_pct: float, other_invoiced: Dict[str, float]) -> dict:
    issues = []
    po_lines = {ln["line_id"]: ln for ln in po["lines"]}
    for il in inv_lines:
        ln = po_lines.get(il["line_id"])
        if not ln:
            issues.append({"line_id": il["line_id"], "type": "unknown_line", "detail": "Line is not on the purchase order"})
            continue
        received = float(ln.get("received_qty") or 0)
        already = float(other_invoiced.get(il["line_id"], 0))
        if il["qty"] > received - already + 1e-9:
            issues.append({"line_id": il["line_id"], "type": "qty_over_grn", "detail": f"Invoiced {il['qty']:g} but only {max(received - already, 0):g} received & un-invoiced (GRN)"})
        if il["qty"] > float(ln["qty"]) + 1e-9:
            issues.append({"line_id": il["line_id"], "type": "qty_over_po", "detail": f"Invoiced {il['qty']:g} exceeds ordered {float(ln['qty']):g}"})
        po_price = float(ln["unit_price"])
        if po_price > 0:
            var = (il["unit_price"] - po_price) / po_price * 100
            if abs(var) > tolerance_pct + 1e-9:
                issues.append({"line_id": il["line_id"], "type": "price_variance", "detail": f"Unit price {fx.money(il['unit_price'], po.get('currency'))} vs PO {fx.money(po_price, po.get('currency'))} ({var:+.1f}%, tolerance ±{tolerance_pct:g}%)"})
        elif il["unit_price"] > 0:
            issues.append({"line_id": il["line_id"], "type": "price_variance", "detail": f"PO price is 0 but invoiced {fx.money(il['unit_price'], po.get('currency'))}"})
    subtotal = _r2(sum(l["total"] for l in inv_lines))
    expected_vat = _r2(subtotal * float(po.get("vat_pct") or 0) / 100)
    if abs(vat_amount - expected_vat) > max(1.0, expected_vat * 0.01):
        issues.append({"line_id": None, "type": "vat_variance", "detail": f"VAT {fx.money(vat_amount, po.get('currency'))} vs expected {fx.money(expected_vat, po.get('currency'))}"})
    return {"ok": not issues, "issues": issues, "tolerance_pct": tolerance_pct, "checked_at": _now(),
            "po_total": po["total"], "grn_received_units": _r2(sum(float(l.get("received_qty") or 0) for l in po["lines"]))}


@router.get("/invoices")
async def list_invoices(request: Request, status: Optional[str] = None, po_id: Optional[str] = None, supplier_id: Optional[str] = None, limit: int = 200):
    actor, settings, caps = await _ctx(request)
    filt = _branch_filter(actor, caps)
    ps = await pay_scope(actor, caps)
    if ps is not None:   # pt.555 — Marketing payer: Marketing bills / invoices only
        filt["$or"] = [{"pr_id": {"$in": ps["pr_ids"]}}, {"po_id": {"$in": ps["po_ids"]}}]
    if status:
        filt["status"] = {"$in": status.split(",")}
    if po_id:
        filt["po_id"] = po_id
    if supplier_id:
        filt["supplier_id"] = supplier_id
    rows = await db.proc_invoices.find(filt, {"_id": 0}).sort("created_at", -1).to_list(max(1, min(limit, 1000)))
    for r in rows:
        r["can_approve"] = r["status"] in ("matched", "mismatch") and caps["finance"]
        r["can_pay"] = r["status"] == "approved" and caps["payer"]
    return {"invoices": rows}


@router.post("/purchase-orders/{po_id}/invoices")
async def create_invoice(po_id: str, body: InvoiceIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["finance"]):
        raise HTTPException(status_code=403, detail="Only procurement or finance can record supplier invoices")
    po = await _get_po(po_id, actor, caps)
    if po["status"] not in ("issued", "partially_received", "received", "closed"):
        raise HTTPException(status_code=400, detail="Invoices can only be recorded against an issued purchase order")
    sinv = (body.supplier_invoice_no or "").strip()
    if not sinv:
        raise HTTPException(status_code=400, detail="Supplier invoice number is required")
    if await db.proc_invoices.find_one({"supplier_id": po["supplier_id"], "supplier_invoice_no_lc": sinv.lower(), "status": {"$ne": "rejected"}}):
        raise HTTPException(status_code=409, detail=f"Invoice {sinv} from this supplier is already recorded")
    po_lines = {ln["line_id"]: ln for ln in po["lines"]}
    inv_lines = []
    for il in body.lines:
        ln = po_lines.get(il.line_id)
        if not ln:
            raise HTTPException(status_code=400, detail=f"Unknown PO line {il.line_id}")
        inv_lines.append({"line_id": il.line_id, "description": ln["description"], "qty": float(il.qty), "unit": ln.get("unit"), "unit_price": round(float(il.unit_price), 4),
                          "total": _r2(ln["total"]) if ln.get("price_is_total") and abs(float(il.qty) - float(ln["qty"])) < 1e-9 and abs(float(il.unit_price) - float(ln["unit_price"])) < 0.005 else _r2(il.qty * il.unit_price),
                          "po_unit_price": ln["unit_price"]})
    if not inv_lines:
        raise HTTPException(status_code=400, detail="Add at least one invoice line")
    subtotal = _r2(sum(l["total"] for l in inv_lines))
    vat = _r2(body.vat_amount) if body.vat_amount is not None else _r2(subtotal * float(po.get("vat_pct") or 0) / 100)
    # quantities already invoiced on other live invoices for this PO
    other = {}
    async for inv in db.proc_invoices.find({"po_id": po_id, "status": {"$ne": "rejected"}}, {"_id": 0, "lines": 1}):
        for l in inv.get("lines", []):
            other[l["line_id"]] = other.get(l["line_id"], 0) + float(l["qty"])
    match = _three_way_match(po, inv_lines, vat, float(settings.get("price_tolerance_pct") or 0), other)
    inv = {"inv_id": str(uuid.uuid4()), "number": await next_number("SINV"), "supplier_invoice_no": sinv, "supplier_invoice_no_lc": sinv.lower(),
           "invoice_date": body.invoice_date, "due_date": body.due_date, "po_id": po_id, "po_number": po["number"], "pr_number": po.get("pr_number"),
           "supplier_id": po["supplier_id"], "supplier_name": po["supplier"]["name"], "branch": po["branch"], "lines": inv_lines, "subtotal": subtotal,
           "vat_amount": vat, "total": _r2(subtotal + vat), "currency": po.get("currency", "AED"), "fx_per_aed": po.get("fx_per_aed") or 1.0,
           "total_aed": fx.to_aed(subtotal + vat, po.get("currency"), po.get("fx_per_aed")), "notes": body.notes or "",
           "status": "matched" if match["ok"] else "mismatch", "match": match, "created_at": _now(), "created_by": _who(actor), "history": [_hist(actor, "recorded")]}
    await db.proc_invoices.insert_one(inv)
    # pt.313 — the request record follows: PO created / goods received → invoice submitted (Accounts has it)
    if po.get("pr_id"):
        await db.proc_requisitions.update_one({"pr_id": po["pr_id"], "status": {"$in": ("po_created", "goods_received")}},
                                              {"$set": {"status": "invoice_submitted", "inv_id": inv["inv_id"], "inv_number": inv["number"], "supplier_invoice": {"no": sinv, "amount": inv["total"], "invoice_date": body.invoice_date, "by": _who(actor), "at": _now(), "note": body.notes or "", "match": "matched" if match["ok"] else "mismatch"}, "updated_at": _now()},
                                               "$push": {"history": _hist(actor, "invoice_submitted", f"{inv['number']} · {sinv} · {'matched' if match['ok'] else str(len(match['issues'])) + ' issue(s)'}")}})
    for il in inv_lines:
        po_lines[il["line_id"]]["invoiced_qty"] = _r2(float(po_lines[il["line_id"]].get("invoiced_qty") or 0) + il["qty"])
    await db.proc_purchase_orders.update_one({"po_id": po_id}, {"$set": {"lines": list(po_lines.values()), "updated_at": _now()}, "$push": {"history": _hist(actor, "invoice_recorded", f"{inv['number']} · {sinv} · {'matched' if match['ok'] else str(len(match['issues'])) + ' issue(s)'}")}})
    await _audit(actor, "invoice_recorded", "invoice", inv["inv_id"], inv["number"], f"{sinv} · {po['supplier']['name']} · {'MATCHED' if match['ok'] else 'MISMATCH'}", po["branch"])
    return _clean(inv)


async def _get_inv(inv_id: str, actor: dict, caps: dict) -> dict:
    inv = await db.proc_invoices.find_one({"inv_id": inv_id}, {"_id": 0})
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if not caps["all_branches"]:
        allowed = {str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b}
        if inv["branch"] not in allowed:
            raise HTTPException(status_code=403, detail="This invoice belongs to another store")
    ps = await pay_scope(actor, caps)
    if not in_pay_scope(ps, po_id=inv.get("po_id"), pr_id=inv.get("pr_id")):   # pt.555
        raise HTTPException(status_code=403, detail="You see and pay only the invoices of your own categories")
    return inv


@router.get("/invoices/{inv_id}")
async def get_invoice(inv_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    inv = await _get_inv(inv_id, actor, caps)
    inv["can_approve"] = inv["status"] in ("matched", "mismatch") and caps["finance"]
    inv["can_pay"] = inv["status"] == "approved" and caps["payer"]
    from routes.procurement_bankcheck import state as bank_state   # pt.556 — bank on the bill vs the supplier card
    inv["bank_check"] = await bank_state(inv.get("supplier_id"), inv.get("bank_on_bill"), inv.get("bank_verified")) if inv.get("bank_on_bill") else None
    inv["po"] = await db.proc_purchase_orders.find_one({"po_id": inv["po_id"]}, {"_id": 0, "history": 0}) if inv.get("po_id") else None
    inv["grns"] = await db.proc_grns.find({"po_id": inv["po_id"]}, {"_id": 0}).sort("received_at", -1).to_list(50) if inv.get("po_id") else []
    return inv


@router.post("/invoices/{inv_id}/rematch")
async def rematch_invoice(inv_id: str, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["finance"]):
        raise HTTPException(status_code=403, detail="Only procurement or finance can re-run matching")
    inv = await _get_inv(inv_id, actor, caps)
    if inv["status"] not in ("matched", "mismatch"):
        raise HTTPException(status_code=400, detail="Only un-approved invoices can be re-matched")
    po = await db.proc_purchase_orders.find_one({"po_id": inv["po_id"]}, {"_id": 0})
    other = {}
    async for o in db.proc_invoices.find({"po_id": inv["po_id"], "inv_id": {"$ne": inv_id}, "status": {"$ne": "rejected"}}, {"_id": 0, "lines": 1}):
        for l in o.get("lines", []):
            other[l["line_id"]] = other.get(l["line_id"], 0) + float(l["qty"])
    match = _three_way_match(po, inv["lines"], float(inv["vat_amount"]), float(settings.get("price_tolerance_pct") or 0), other)
    await db.proc_invoices.update_one({"inv_id": inv_id}, {"$set": {"match": match, "status": "matched" if match["ok"] else "mismatch", "updated_at": _now()}, "$push": {"history": _hist(actor, "rematched", "matched" if match["ok"] else f"{len(match['issues'])} issue(s)")}})
    return await get_invoice(inv_id, request)


@router.post("/invoices/{inv_id}/approve")
async def approve_invoice(inv_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["finance"]:
        raise HTTPException(status_code=403, detail="Only Finance can approve supplier invoices")
    inv = await _get_inv(inv_id, actor, caps)
    if inv["status"] not in ("matched", "mismatch"):
        raise HTTPException(status_code=400, detail=f"Invoice is already {inv['status']}")
    if inv["status"] == "mismatch" and not (body.note or "").strip():
        raise HTTPException(status_code=400, detail="This invoice has matching issues — add an override note to approve it")
    await db.proc_invoices.update_one({"inv_id": inv_id}, {"$set": {"status": "approved", "approved_at": _now(), "approved_by": _who(actor), "override_note": body.note or "", "updated_at": _now()}, "$push": {"history": _hist(actor, "approved" + (":override" if inv["status"] == "mismatch" else ""), body.note or "")}})
    await _audit(actor, "invoice_approved", "invoice", inv_id, inv["number"], (("OVERRIDE: " + body.note) if inv["status"] == "mismatch" else "3-way matched"), inv["branch"])
    return await get_invoice(inv_id, request)


@router.post("/invoices/{inv_id}/reject")
async def reject_invoice(inv_id: str, body: ActionIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["finance"] or caps["procurement"]):
        raise HTTPException(status_code=403, detail="Only Finance or procurement can reject invoices")
    inv = await _get_inv(inv_id, actor, caps)
    if inv["status"] in ("paid", "rejected"):
        raise HTTPException(status_code=400, detail=f"Invoice is already {inv['status']}")
    if not (body.note or "").strip():
        raise HTTPException(status_code=400, detail="A reason is required")
    await db.proc_invoices.update_one({"inv_id": inv_id}, {"$set": {"status": "rejected", "rejected_at": _now(), "updated_at": _now()}, "$push": {"history": _hist(actor, "rejected", body.note)}})
    po = await db.proc_purchase_orders.find_one({"po_id": inv["po_id"]}, {"_id": 0, "lines": 1}) if inv.get("po_id") else None
    if po:
        for il in inv["lines"]:
            for ln in po["lines"]:
                if ln["line_id"] == il["line_id"]:
                    ln["invoiced_qty"] = _r2(max(0.0, float(ln.get("invoiced_qty") or 0) - float(il["qty"])))
        await db.proc_purchase_orders.update_one({"po_id": inv["po_id"]}, {"$set": {"lines": po["lines"]}})
    await _audit(actor, "invoice_rejected", "invoice", inv_id, inv["number"], body.note, inv["branch"])
    return await get_invoice(inv_id, request)


@router.post("/invoices/{inv_id}/mark-paid")
async def pay_invoice(inv_id: str, body: PayIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not caps["payer"]:
        raise HTTPException(status_code=403, detail="Only Finance or Accounts (the payers in Procurement Settings) can mark invoices as paid")
    inv = await _get_inv(inv_id, actor, caps)
    if inv["status"] != "approved":
        raise HTTPException(status_code=400, detail="Only approved invoices can be paid")
    if inv.get("bank_on_bill"):   # pt.556
        from routes.procurement_bankcheck import state as bank_state
        if (await bank_state(inv.get("supplier_id"), inv["bank_on_bill"], inv.get("bank_verified")))["needs_check"]:
            raise HTTPException(status_code=400, detail="The bank on this bill differs from the supplier's card — confirm the new details with the supplier by phone first")
    await settle_invoice(inv, actor, settings, body.payment_ref or "", body.paid_at or _now(), body.note or "")
    return await get_invoice(inv_id, request)


async def settle_invoice(inv: dict, actor: dict, settings: dict, payment_ref: str, paid_at: str, note: str = "") -> None:
    """Invoice → paid; pt.313 bill cleared → the purchase request closes. Also used when a PO's last payment request is paid (pt.517)."""
    inv_id = inv["inv_id"]
    await db.proc_invoices.update_one({"inv_id": inv_id}, {"$set": {"status": "paid", "paid_at": paid_at, "paid_by": _who(actor), "payment_ref": payment_ref, "updated_at": _now()}, "$push": {"history": _hist(actor, "paid", payment_ref or note)}})
    # pt.313 — bill cleared → the purchase request closes; a bill-type request is marked cleared
    pr_q = {"$or": [{"inv_id": inv_id}, {"po_id": inv.get("po_id")}]} if inv.get("po_id") else {"inv_id": inv_id}
    pr_b = await db.proc_requisitions.find_one({**pr_q, "status": {"$in": ("po_created", "goods_received", "invoice_submitted", "invoice_created")}}, {"_id": 0, "pr_id": 1, "status": 1, "request_type": 1})
    if pr_b:
        done = "bill_cleared" if pr_b.get("request_type") == "bill" else "closed"
        hist = [_hist(actor, "bill_cleared", f"{inv['number']} paid · {payment_ref}".strip())]
        if done == "closed":
            hist.append({"at": _now(), "by": {"employee_id": "system", "name": "Nishka One"}, "action": "closed", "note": "Bill cleared by Accounts — request closed"})
        await db.proc_requisitions.update_one({"pr_id": pr_b["pr_id"]}, {"$set": {"status": done, "bill_cleared": {"payment_ref": payment_ref, "amount": inv["total"], "paid_on": paid_at, "by": _who(actor), "at": _now(), "note": note}, "closed_at": _now() if done == "closed" else None, "updated_at": _now()}, "$push": {"history": {"$each": hist}}})
        fresh_b = await db.proc_requisitions.find_one({"pr_id": pr_b["pr_id"]}, {"_id": 0})
        await _sync_linked_ticket(fresh_b, "closed", actor, payment_ref)
        alerts.kick(alerts.notify_requester(fresh_b, "bill_cleared", actor, settings, payment_ref))
    await _audit(actor, "invoice_paid", "invoice", inv_id, inv["number"], f"AED {inv['total']:,.2f} · {payment_ref}", inv["branch"])


# ─────────────────────────────── inventory ───────────────────────────────
@router.get("/inventory/stock")
async def stock_levels(request: Request, branch: Optional[str] = None, q: Optional[str] = None):
    actor, settings, caps = await _ctx(request)
    await page_rules.require_page(actor, caps, settings, "/inventory")   # pt.564
    filt = _branch_filter(actor, caps)
    if branch:
        filt["branch"] = branch.upper()
    pipeline = [
        {"$match": filt},
        {"$group": {"_id": {"item_id": "$item_id", "item_name": "$item_name", "branch": "$branch"},
                    "qty": {"$sum": {"$cond": [{"$in": ["$type", ["IN", "TRANSFER_IN"]]}, "$qty", {"$cond": [{"$in": ["$type", ["OUT", "TRANSFER_OUT"]]}, {"$multiply": ["$qty", -1]}, "$qty"]}]}},
                    "value": {"$sum": {"$cond": [{"$in": ["$type", ["IN", "TRANSFER_IN"]]}, {"$multiply": ["$qty", {"$ifNull": ["$unit_cost", 0]}]}, {"$cond": [{"$in": ["$type", ["OUT", "TRANSFER_OUT"]]}, {"$multiply": ["$qty", {"$ifNull": ["$unit_cost", 0]}, -1]}, {"$multiply": ["$qty", {"$ifNull": ["$unit_cost", 0]}]}]}]}},
                    "last_movement": {"$max": "$at"}, "unit": {"$last": "$unit"}}},
        {"$sort": {"_id.item_name": 1, "_id.branch": 1}},
    ]
    rows = []
    items = {i["item_id"]: i for i in await db.proc_items.find({}, {"_id": 0, "item_id": 1, "code": 1, "reorder_level": 1, "category": 1}).to_list(2000)}
    async for r in db.proc_stock_movements.aggregate(pipeline):
        k = r["_id"]
        it = items.get(k.get("item_id"), {})
        row = {"item_id": k.get("item_id"), "item_name": k.get("item_name"), "item_code": it.get("code", ""), "category": it.get("category", ""), "branch": k.get("branch"),
               "qty": round(r["qty"], 3), "value": _r2(r["value"]), "unit": r.get("unit") or "pcs", "last_movement": r.get("last_movement"),
               "reorder_level": it.get("reorder_level", 0), "below_reorder": bool(it.get("reorder_level")) and r["qty"] < float(it.get("reorder_level") or 0)}
        if q and q.lower() not in (row["item_name"] or "").lower() and q.lower() not in (row["item_code"] or "").lower():
            continue
        rows.append(row)
    return {"stock": rows}


@router.get("/inventory/movements")
async def list_movements(request: Request, item_id: Optional[str] = None, branch: Optional[str] = None, limit: int = 200):
    actor, settings, caps = await _ctx(request)
    await page_rules.require_page(actor, caps, settings, "/inventory")   # pt.564
    filt = _branch_filter(actor, caps)
    if item_id:
        filt["item_id"] = item_id
    if branch:
        filt["branch"] = branch.upper()
    rows = await db.proc_stock_movements.find(filt, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 1000)))
    return {"movements": rows}


@router.post("/inventory/movements")
async def add_movement(body: MovementIn, request: Request):
    actor, settings, caps = await _ctx(request)
    if not (caps["procurement"] or caps["manager"] or caps["admin"]):
        raise HTTPException(status_code=403, detail="Only store managers or procurement can post stock movements")
    await page_rules.require_page(actor, caps, settings, "/inventory")   # pt.564
    mtype = (body.type or "").upper()
    if mtype not in ("IN", "OUT", "ADJUST", "TRANSFER"):
        raise HTTPException(status_code=400, detail="type must be IN, OUT, ADJUST or TRANSFER")
    item = await db.proc_items.find_one({"item_id": body.item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    branch = body.branch.upper()
    if not caps["all_branches"]:
        allowed = {str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b}
        if branch not in allowed:
            raise HTTPException(status_code=403, detail="You can only move stock in your own store")
    base = {"item_id": item["item_id"], "item_name": item["name"], "unit": item.get("unit"), "unit_cost": _r2(body.unit_cost or item.get("default_price") or 0),
            "ref_type": "MANUAL", "ref_id": None, "ref_number": "", "at": _now(), "by": _who(actor), "reason": body.reason or ""}
    docs = []
    if mtype == "TRANSFER":
        to_branch = (body.to_branch or "").upper()
        if not to_branch or to_branch == branch:
            raise HTTPException(status_code=400, detail="Choose a different destination store")
        tid = str(uuid.uuid4())
        docs.append({**base, "mv_id": str(uuid.uuid4()), "type": "TRANSFER_OUT", "branch": branch, "to_branch": to_branch, "qty": float(body.qty), "transfer_id": tid})
        docs.append({**base, "mv_id": str(uuid.uuid4()), "type": "TRANSFER_IN", "branch": to_branch, "from_branch": branch, "qty": float(body.qty), "transfer_id": tid})
    elif mtype == "ADJUST":
        # ADJUST stores a signed delta so a negative correction is possible
        docs.append({**base, "mv_id": str(uuid.uuid4()), "type": "ADJUST", "branch": branch, "qty": float(body.qty) * (-1 if (body.reason or "").strip().startswith("-") else 1)})
    else:
        docs.append({**base, "mv_id": str(uuid.uuid4()), "type": mtype, "branch": branch, "qty": float(body.qty)})
    await db.proc_stock_movements.insert_many(docs)
    await _audit(actor, f"stock_{mtype.lower()}", "movement", docs[0]["mv_id"], item.get("code", ""), f"{item['name']} · {body.qty:g} {item.get('unit') or ''} @ {branch}" + (f" → {body.to_branch.upper()}" if mtype == "TRANSFER" else ""), branch)
    return {"movements": _clean(docs)}


# ─────────────────────────────── pt.306 — Helpdesk → Procurement bridge + module gate ───────────────────────────────
TICKET_PRIORITY_MAP = {"critical": "urgent", "high": "high", "low": "low"}


async def backfill_vat_totals() -> int:
    """pt.580 — one-off (idempotent): requests saved before amounts included VAT get est_total / approved_est_total incl. VAT."""
    settings = await get_settings()
    n = 0
    async for pr in db.proc_requisitions.find({"vat_model": {"$ne": 2}}, {"_id": 0, "history": 0, "approvals": 0}):
        t = fx.request_totals(pr, settings)
        if pr.get("approved_est_total") is not None and pr.get("request_type", "purchase") == "purchase":
            t["approved_est_total"] = _r2(float(pr["approved_est_total"]) * (1 + t["est_vat_pct"] / 100))
        await db.proc_requisitions.update_one({"pr_id": pr["pr_id"], "vat_model": {"$ne": 2}}, {"$set": t})
        n += 1
    return n


# pt.580 — owner: "Fix AFRA and all affected POs". Lines by description: (price before discount, discount, net amount before VAT).
VAT_FIXES_580 = {
    "PO-2026-0018": {"before": 45508.0, "vat": True, "why": "AFRA quotation: AED 45,508.00 less the special discount AED 6,508.00 = AED 39,000.00 + 5% VAT (charged extra) = AED 40,950.00",
                     "lines": {"EDXRF spectrum analyzer": (45508.0, 6508.0, 39000.0)}},
    "PO-2026-0004": {"before": 13333.33, "vat": False, "why": "Voshka is not VAT registered (no VAT on the quotation): AED 16,855.00 less discount AED 2,855.00 = AED 14,000.00, no VAT",
                     "lines": {"GOLD WINDOW DISPLAY SET 1": (3150.0, 105.0, 3045.0), "GOLD WINDOW DISPLAY SET 2": (2945.0, 5.0, 2940.0),
                               "DIAMOND WINDOW DISPLAY SET 1": (6000.0, 1975.0, 4025.0), "DIAMOND WINDOW DISPLAY SET 2": (4760.0, 770.0, 3990.0)}},
}


def _fixed_lines(lines: list, spec: dict) -> list:
    out = []
    for ln in lines:
        lp, disc, net = spec[ln["description"].strip()]
        out.append({**ln, "list_price": lp, "discount": disc, "unit_price": _r2(net / float(ln["qty"])), "total": net})
    return out


async def fix_vat_pos_580() -> list:
    """pt.580 — one-off (idempotent, guarded by the PO's old subtotal): the POs whose VAT / discount was wrong get the corrected
    lines, VAT and total; the request, its approved amount and the selected quotation follow."""
    settings, done, sys_actor = await get_settings(), [], {"employee_id": "system", "name": "Nishka One"}
    for number, fix in VAT_FIXES_580.items():
        po = await db.proc_purchase_orders.find_one({"number": number, "vat_fix_580": {"$exists": False}, "status": {"$ne": "cancelled"}}, {"_id": 0, "history": 0})
        if not po or abs(_r2(po.get("subtotal")) - fix["before"]) > 0.01 or any(ln["description"].strip() not in fix["lines"] for ln in po.get("lines") or []):
            continue
        lines = _fixed_lines(po["lines"], fix["lines"])
        sub = _r2(sum(ln["total"] for ln in lines))
        pct = float(settings.get("vat_pct") or 0) if fix["vat"] else 0.0
        vat = _r2(sub * pct / 100)
        tot = _r2(sub + vat)
        disc = _r2(sum(ln["discount"] for ln in lines))
        money = {"subtotal": sub, "vat_pct": pct, "vat_amount": vat, "total": tot, "total_aed": fx.to_aed(tot, po.get("currency"), po.get("fx_per_aed")), "discount_total": disc}
        note = f"VAT / discount corrected — {fix['why']} (was {fx.money(po.get('total'))} with VAT {fx.money(po.get('vat_amount'))})"
        await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$set": {"lines": lines, **money, "updated_at": _now(),
                                                                                  "vat_fix_580": {"at": _now(), "before": {k: po.get(k) for k in ("subtotal", "vat_pct", "vat_amount", "total")}}},
                                                                         "$push": {"history": _hist(sys_actor, "vat_corrected", note)}})
        if po.get("quote_id"):
            q = await db.proc_quotations.find_one({"quote_id": po["quote_id"]}, {"_id": 0, "lines": 1})
            if q and all(ln.get("description", "").strip() in fix["lines"] for ln in q.get("lines") or []):
                await db.proc_quotations.update_one({"quote_id": po["quote_id"]}, {"$set": {"lines": _fixed_lines(q["lines"], fix["lines"]), **money}})
        pr = await db.proc_requisitions.find_one({"pr_id": po.get("pr_id")}, {"_id": 0, "history": 0, "approvals": 0})
        if pr and all(ln.get("description", "").strip() in fix["lines"] for ln in pr.get("lines") or []):
            pls = []
            for ln in pr["lines"]:
                lp, d, net = fix["lines"][ln["description"].strip()]
                pls.append({**ln, "list_price": lp, "discount": d, "est_unit_price": _r2(net / float(ln["qty"])), "est_total": net})
            upd = {"lines": pls, "vat_applies": bool(fix["vat"]), "updated_at": _now()}
            upd.update(fx.request_totals({**pr, **upd}, settings))
            upd["approved_est_total"] = upd["est_total"]
            await db.proc_requisitions.update_one({"pr_id": pr["pr_id"]}, {"$set": upd, "$push": {"history": _hist(sys_actor, "vat_corrected", f"{number}: {note}")}})
        await _audit(sys_actor, "po_vat_corrected", "purchase_order", po["po_id"], number, note, po.get("branch") or "")
        done.append(number)
    return done


async def create_pr_auto(*, requester_id: str, actor: dict, branch: str, lines_in: list, category_id: str, justification: str, priority: str = "normal",
                         needed_by: Optional[str] = None, new_joiner: Optional[dict] = None, for_employee: Optional[dict] = None, source: str = "auto") -> dict:
    """pt.335 — a SUBMITTED purchase request raised by the system on someone's behalf (new-joiner kit when HR creates the employee)."""
    settings = await get_settings()
    requester = await db.users.find_one({"employee_id": str(requester_id)}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "branch_id": 1})
    if not requester:
        raise HTTPException(status_code=404, detail="Requester not found")
    cats = await catalog.list_categories()
    cat = next((c for c in cats if c["category_id"] == category_id), None) or {}
    lines, total = _pr_lines([PRLine(**{k: l.get(k) for k in ("item_id", "description", "brand", "model", "qty", "unit", "est_unit_price") if k in l}) for l in lines_in], None)
    ts = _now()
    doc = {
        "pr_id": str(uuid.uuid4()), "number": await next_number("PR"), "branch": str(branch or settings.get("ho_branch") or "HO").upper(), "department": str(requester.get("department") or "").upper(),
        "requested_by": {"employee_id": requester["employee_id"], "name": requester.get("name") or requester["employee_id"]},
        "needed_by": needed_by or None, "priority": priority if priority in ("low", "normal", "high", "urgent") else "normal", "justification": (justification or "")[:1000],
        "lines": lines, "est_total": total, "status": "draft", "approvals": [], "selected_quotation_id": None, "po_id": None, "po_number": None,
        "created_at": ts, "updated_at": ts, "history": [_hist(actor, "created", f"Raised automatically ({source}) on behalf of {requester.get('name')}")],
        "request_type": "purchase", "type_label": TYPE_LABELS["purchase"], "category_id": cat.get("category_id") or "other", "category_name": cat.get("name") or "Other", "supply_kind": "goods",   # pt.590 — joiner kits are goods
        "category_owner_ids": [str(x) for x in (cat.get("owner_ids") or [])], "category_auto": False, "for_department": "", "bill": None, "recurring": None,
        "attachments": [], "reorder_hold_warnings": [], "source": source, "new_joiner": new_joiner, "for_employee": for_employee,
    }
    doc.update(fx.request_totals(doc, settings))   # pt.580 — incl. VAT
    upd, hist = await _submit_fields(doc, actor, settings)
    doc.update(upd)
    doc["history"].extend(hist)
    await db.proc_requisitions.insert_one(doc)
    await _audit(actor, "pr_submitted", "requisition", doc["pr_id"], doc["number"], f"Auto ({source}) · {doc['branch']} · AED {doc['est_total']:,.2f}", doc["branch"])
    doc = _clean(doc)
    alerts.kick(_after_submit(doc, actor, settings))
    return doc


TICKET_CATEGORY = {"inventory_gold": "gold_stock", "inventory_diamond": "diamond_stock", "marketing": "marketing", "maintenance": "maintenance"}   # pt.626 — a gold / diamond / marketing ticket


async def create_pr_from_ticket(ticket: dict, actor: dict, *, description: str = "", qty: float = 1, est_unit_price: float = 0,
                                justification: str = "", category_id: Optional[str] = None, needed_by: Optional[str] = None, lines: Optional[list] = None) -> dict:
    """A Helpdesk hardware/software ticket becomes a SUBMITTED Purchase Request on behalf of the ticket's creator
    (their Line Manager approves the need first); the ticket and the PR link both ways."""
    settings = await get_settings()
    requester = await db.users.find_one({"employee_id": str(ticket.get("created_by") or "")}, {"_id": 0, "employee_id": 1, "name": 1, "department": 1, "branch_id": 1})
    if not requester:
        raise HTTPException(status_code=404, detail="The ticket's creator was not found")
    branch = str(ticket.get("store_id") or requester.get("branch_id") or settings.get("ho_branch") or "HO").upper()
    cats = await catalog.list_categories()
    cid = (category_id or "").strip().lower() or ("it" if str(ticket.get("category") or "").startswith("it_") else TICKET_CATEGORY.get(str(ticket.get("category") or ""), ""))
    if not cid or not any(c["category_id"] == cid for c in cats):
        cid = catalog.suggest_category(" ".join(str(ticket.get(k) or "") for k in ("title", "description", "device_name")), cats) or "other"
    cat = next((c for c in cats if c["category_id"] == cid), None) or {}
    q = float(qty or 1)
    if q <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero")
    sim = ticket.get("sim_details") or {}   # pt.560 — IT's network + package first, then what the requester asked for
    sim_txt = " · ".join(x for x in [((sim.get("it") or {}).get("text") or "").replace("IT picked ", ""), sim.get("text") or ""] if x)
    desc = (description or "").strip() or (f"SIM card — {sim_txt}" if sim_txt else "") \
        or str(ticket.get("device_name") or ticket.get("type_name") or ticket.get("title") or "Hardware").strip().title()
    pr_lines = [{"line_id": str(uuid.uuid4())[:8], "item_id": None, "description": str(x["description"])[:200], "qty": float(x["qty"]), "unit": "pcs",
                 "est_unit_price": _r2(x["est_unit_price"]), "est_total": _r2(float(x["qty"]) * _r2(x["est_unit_price"]))}
                for x in (lines or [{"description": desc, "qty": q, "est_unit_price": est_unit_price}])]   # pt.573 — one line per device
    ts = _now()
    doc = {
        "pr_id": str(uuid.uuid4()), "number": await next_number("PR"), "branch": branch, "department": str(requester.get("department") or "").upper(),
        "requested_by": {"employee_id": requester["employee_id"], "name": requester.get("name") or requester["employee_id"]},
        "needed_by": needed_by or None, "priority": TICKET_PRIORITY_MAP.get(str(ticket.get("priority") or "").lower(), "normal"),
        "justification": ((justification or "").strip() or f"Helpdesk {ticket.get('ticket_number')}: {str(ticket.get('description') or ticket.get('title') or '').strip()}")[:1000],
        "lines": pr_lines, "est_total": _r2(sum(x["est_total"] for x in pr_lines)), "status": "draft", "approvals": [], "selected_quotation_id": None, "po_id": None, "po_number": None,
        "created_at": ts, "updated_at": ts, "history": [_hist(actor, "created", f"From Helpdesk ticket {ticket.get('ticket_number')} on behalf of {requester.get('name')}")],
        "request_type": "purchase", "type_label": TYPE_LABELS["purchase"], "category_id": cid, "category_name": cat.get("name") or "Other",
        "supply_kind": "service" if list(ticket.get("device_kinds") or [ticket.get("device_kind")]) == ["software"] else "goods",   # pt.590
        "category_owner_ids": [str(x) for x in (cat.get("owner_ids") or [])], "category_auto": not (category_id or "").strip(), "for_department": "", "bill": None, "recurring": None,
        "attachments": [], "reorder_hold_warnings": [], "ticket_id": ticket["ticket_id"], "ticket_number": ticket.get("ticket_number"), "source": "helpdesk",
        "need_approved_by": ({"employee_id": str(ticket["approved_by"]), "name": ticket.get("approved_by_name") or str(ticket["approved_by"]), "ticket": ticket.get("ticket_number") or ticket["ticket_id"]}
                             if ticket.get("approved_by") and ticket.get("approved_at") and ticket.get("status") != "rejected" and str(ticket.get("approved_by")) != str(ticket.get("created_by")) else None),
        "for_employee": ticket.get("for_employee") or {"employee_id": requester["employee_id"], "name": requester.get("name") or requester["employee_id"], "designation": "", "store_id": str(requester.get("branch_id") or "").upper(), "department": requester.get("department") or ""},  # pt.333
        "tech_checked_by": {"employee_id": str(actor.get("employee_id") or ""), "name": actor.get("name") or "", "ticket": ticket.get("ticket_number") or ticket["ticket_id"]} if actor.get("employee_id") else None,   # pt.591
    }
    _ga = (ticket.get("purchase_gate") or {}).get("approved")   # pt.650 — Supply Chain: the SCM head approved this purchase on the ticket
    if _ga:
        doc["purchase_approved_by"] = {"employee_id": str(_ga.get("by") or ""), "name": _ga.get("by_name") or "", "ticket": ticket.get("ticket_number") or ticket["ticket_id"]}
        doc["history"].append(_hist(actor, "note", f"{_ga.get('by_name')} approved this purchase on Helpdesk {ticket.get('ticket_number') or ticket['ticket_id']}" + (f" — “{_ga.get('note')}”" if _ga.get("note") else "")))
    doc.update(fx.request_totals(doc, settings))   # pt.580 — incl. VAT
    upd, hist = await _submit_fields(doc, actor, settings)
    doc.update(upd)
    doc["history"].extend(hist)
    await db.proc_requisitions.insert_one(doc)
    await _audit(actor, "pr_submitted", "requisition", doc["pr_id"], doc["number"], f"From Helpdesk {ticket.get('ticket_number')} · {branch} · AED {doc['est_total']:,.2f}", branch)
    doc = _clean(doc)
    await _sync_linked_ticket(doc, "created", actor)
    alerts.kick(_after_submit(doc, actor, settings))
    return doc


async def has_module_access(user: dict) -> bool:
    """Who sees the Procurement tile in the app: management roles, the procurement / finance / budget / operations / issue
    teams, Category Heads and Store Heads — not every employee (their needs come through Helpdesk)."""
    eid = str(user.get("employee_id") or "")
    role = (user.get("role") or "employee").lower()
    if role in ("manager", "director", "cluster_director", "zonal_director", "hod", "hr", "superadmin") or role in COO_ROLES:
        return True
    dept = (user.get("department") or "").upper()
    if "PROCUREMENT" in dept or "PURCHAS" in dept:
        return True
    sets = await _access_sets()
    return eid in sets["team"] or eid in sets["owners"] or eid in sets["heads"] or eid in sets["approvers"]


_access_cache: dict = {"t": 0.0, "sets": None}
APPROVER_KEYS = ("line_manager_ids", "cluster_head_ids", "tech_validator_ids", "category_owner_ids", "budget_approver_ids")


async def _access_sets() -> dict:
    """pt.402 — team / category-owner / store-head id sets, cached 60 s (this runs on every Home load and in bulk audits)."""
    import time as _time
    now = _time.monotonic()
    if _access_cache["sets"] is not None and now - _access_cache["t"] < 60:
        return _access_cache["sets"]
    from helpers.org import build_department_head_map
    s, cats, brs, mgrs, hods, *named = await asyncio.gather(
        get_settings(),
        db.proc_categories.find({}, {"_id": 0, "owner_ids": 1}).to_list(500),
        db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "manager_id": 1, "director_id": 1}).to_list(200),
        db.users.distinct("manager_id", {"is_active": {"$ne": False}}),   # pt.557 — line managers approve their team's requests
        build_department_head_map(auto_infer=False),   # pt.559 — Departments-master HODs approve the Budget step
        *[db.proc_requisitions.distinct(k) for k in APPROVER_KEYS],   # pt.557 — anyone ever named to approve a request
    )
    sets = {
        "team": {str(x) for k in ("procurement_ids", "quote_scanner_ids", "finance_ids", "budget_ids", "operations_ids", "issue_ids", "supplier_editor_ids", "po_date_editor_ids") for x in (s.get(k) or [])},
        "owners": {str(o) for c in cats for o in (c.get("owner_ids") or [])},
        "heads": {str(b.get(k)) for b in brs for k in ("manager_id", "director_id") if b.get(k)},
        "approvers": {str(x) for x in [*mgrs, *(hods or {}).values(), *[i for ids in named for i in ids]] if x},
    }
    _access_cache.update({"t": now, "sets": sets})
    return sets


# ─────────────────────────────── approvals inbox / dashboard / audit ───────────────────────────────
_STEP_LABELS = {"draft": "Submitted", "pending_line_manager": "Line Manager", "pending_store_head": "Store Head", "pending_cluster_head": "Cluster Head", "pending_tech_validation": "Tech check", "pending_category_head": "Category Head", "pending_budget": "Budget", "pending_chairman": "Chairman", "pending_operations": "Operations",
                "pending_finance": "Finance", "pending_md": "MD", "pending_issue": "HO store", "approved": "Approved", "po_created": "PO created", "goods_received": "Goods received", "invoice_submitted": "Invoice", "bill_cleared": "Bill cleared", "closed": "Closed",
                "invoice_created": "Bill approved", "issued": "Issued", "pending_procurement": "Procurement", "pending_coo": "COO"}
_TERMINAL = {"purchase": ["approved", "po_created", "goods_received", "invoice_submitted", "bill_cleared", "closed"], "bill": ["invoice_created", "bill_cleared"], "issue": ["issued"]}


def _pr_chain(pr: dict, settings: dict) -> list:
    skipped = set(pr.get("skipped_stages") or [])
    rtype = pr.get("request_type") or "purchase"
    stages = pr.get("stages") or _type_stages(rtype, settings, with_category=bool(pr.get("category_owner_ids")))
    return ["draft"] + [s for s in stages if s not in skipped] + _TERMINAL.get(rtype, _TERMINAL["purchase"])


def _pr_steps(pr: dict, settings: dict) -> list:
    """Approval chain for the mobile card: done / current / todo / failed per step."""
    chain = _pr_chain(pr, settings)
    st = LEGACY_STAGE_MAP.get(pr.get("status"), pr.get("status"))
    if st in ("rejected", "cancelled"):
        last = (pr.get("approvals") or [{}])[-1]
        last_stage = LEGACY_STAGE_MAP.get(last.get("stage"), last.get("stage"))
        stop = last_stage if st == "rejected" and last_stage in chain else "draft"
        idx = chain.index(stop)
        return [{"key": k, "label": "Service received" if k == "goods_received" and is_service(pr) else _STEP_LABELS[k], "state": "done" if i < idx else "failed" if i == idx else "todo"} for i, k in enumerate(chain)]
    idx = chain.index(st) if st in chain else 0
    if st in ("closed", "issued") or (st == "bill_cleared" and chain[-1] == "bill_cleared"):
        idx = len(chain)
    elif st == "invoice_created" and (pr.get("invoice") or {}).get("status") == "paid":
        idx = len(chain)
    lbl = lambda k: pr.get("category_head_label") if k == "pending_category_head" and pr.get("category_head_label") else "Service received" if k == "goods_received" and is_service(pr) else _STEP_LABELS[k]  # noqa: E731 — pt.590
    return [{"key": k, "label": lbl(k), "state": "done" if i < idx else "current" if i == idx else "todo"} for i, k in enumerate(chain)]


def _pr_status_label(pr: dict) -> str:
    st = pr.get("status")
    last = (pr.get("approvals") or [{}])[-1]
    if st == "draft":
        return "Returned for changes" if last.get("action") == "returned" else "Draft — not submitted"
    if st in PR_STAGES:
        return f"Awaiting {_pr_stage_label(pr)}"
    if st == "cancelled" and pr.get("handed_back"):
        return "Handed back to IT"
    return {"approved": "Approved — ready for PO", "po_created": f"PO {pr.get('po_number') or ''} created".strip(), "goods_received": "Service received" if is_service(pr) else "Goods received", "invoice_submitted": f"Invoice {((pr.get('supplier_invoice') or {}).get('no') or '')} submitted — with Accounts".replace("  ", " "),
            "bill_cleared": "Bill cleared by Accounts", "closed": "Closed",
            "invoice_created": f"Bill approved — {pr.get('inv_number') or 'invoice'} ready for payment", "issued": "Issued by HO store",
            "rejected": "Rejected", "cancelled": "Cancelled"}.get(st, st)


@router.get("/my-summary")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def my_summary(request: Request, limit: int = Query(6, ge=1, le=20)):
    """pt.275 — mobile Home card: my (or my stores') requisitions + where each sits in the approval chain."""
    actor, settings, caps = await _ctx(request)
    eid = str(actor.get("employee_id"))
    mine = {"requested_by.employee_id": eid}
    scope = mine
    # Store scope only for people who RUN stores (manager/director caps); plain staff see just their own PRs.
    if caps["manager"] and not caps["all_branches"]:
        bf = _branch_filter(actor, caps)
        if bf.get("branch") != "__none__":
            scope = {"$or": [bf, mine]}
    proj = {"_id": 0, "history": 0, "lines": 0, "justification": 0}
    since = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    from routes import procurement_po_approval as po_approval
    from routes import procurement_payreq as payreq
    from routes.procurement_pages import page_ok   # pt.568 — the phone Payment board (same rule as the desk page)

    async def _inbox():
        return await _inbox_rows(actor, caps, await alerts.branch_heads(), settings)
    # pt.573 — every read of the Home card runs at the same time (one database trip instead of ten in a row)
    open_rows, recent, count_rows, inbox_rows, pos_mine, pay, can_payment_board, owns_cat = await asyncio.gather(
        db.proc_requisitions.find({**scope, "status": {"$in": list(PR_OPEN)}}, proj).sort("updated_at", -1).to_list(limit),
        db.proc_requisitions.find({**scope, "status": {"$in": ["rejected", "cancelled"]}, "updated_at": {"$gte": since}}, proj).sort("updated_at", -1).to_list(limit),
        db.proc_requisitions.aggregate([{"$match": scope}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(None),
        _inbox(), po_approval.mine(eid), payreq.mine(actor, caps, settings), page_ok(actor, caps, settings, "/payment-board"),
        db.proc_categories.find_one({"owner_ids": eid}, {"_id": 1}) if not (caps["manager"] or caps["procurement"] or caps["store_head"]) else asyncio.sleep(0, None))
    counts = {r["_id"]: r["n"] for r in count_rows}

    def _row(pr: dict) -> dict:
        last = (pr.get("approvals") or [{}])[-1]
        ag = alerts.aging_info(pr, settings)
        return {"pr_id": pr["pr_id"], "number": pr.get("number"), "branch": pr.get("branch"), "status": pr.get("status"),
                "request_type": pr.get("request_type") or "purchase", "type_label": TYPE_LABELS.get(pr.get("request_type") or "purchase", "Purchase"), "category_name": pr.get("category_name"),
                "attachments_count": len(pr.get("attachments") or []), "over_budget": bool((pr.get("budget") or {}).get("over")),
                "status_label": _pr_status_label(pr), "stage_label": _pr_stage_label(pr), "est_total": _r2(pr.get("est_total")),
                "priority": pr.get("priority"), "needed_by": pr.get("needed_by"), "updated_at": pr.get("updated_at"),
                "requested_by": (pr.get("requested_by") or {}).get("name"), "is_mine": (pr.get("requested_by") or {}).get("employee_id") == eid,
                "for_employee": (pr.get("for_employee") or {}).get("name") or ((pr.get("new_joiner") or {}).get("name") if (pr.get("new_joiner") or {}).get("designation") else None),  # pt.333
                "last_note": last.get("note") if last.get("action") in ("returned", "rejected") else "",
                "ticket_number": pr.get("ticket_number"), "ticket_id": pr.get("ticket_id"),  # pt.307 — raised from Helpdesk → "Hand back to IT"
                "setup_tickets": [{k: r.get(k) for k in ("ticket_id", "ticket_number", "kind_label")} for r in (pr.get("setup_tickets") or [])],  # pt.316
                "steps": _pr_steps(pr, settings), "is_aging": ag["is_aging"], "aging_days": ag["aging_days"]}
    # pt.276 — store managers & procurement … pt.306 — plus store heads and Category Heads (e.g. the IT head). Plain staff
    # don't raise requests here: their hardware/software needs come through Helpdesk and IT hands them over.
    can_raise = bool(caps["manager"] or caps["procurement"] or caps["store_head"] or owns_cat)
    branches = sorted({str(b).upper() for b in [actor.get("branch_id")] + list(actor.get("assigned_branches") or []) if b})
    # pt.277 — approver quick actions: what is waiting on ME (lines brief + justification for the card)
    await _attach_suppliers(inbox_rows[:limit])   # pt.583
    inbox = [{**_row(p), "supplier_name": p.get("supplier_name"), "supplier_quotes": p.get("supplier_quotes"), "lines_brief": "; ".join(f"{l.get('description')} × {float(l.get('qty') or 0):g}{(' ' + l['unit']) if l.get('unit') else ''}" for l in (p.get("lines") or [])[:4])
              + (f" (+{len(p['lines']) - 4} more)" if len(p.get("lines") or []) > 4 else ""), "justification": p.get("justification") or "",
              "requested_by_id": (p.get("requested_by") or {}).get("employee_id")} for p in inbox_rows[:limit]]
    pos_mine = pos_mine + pay["to_approve"] + pay["to_pay"] + pay["to_proof"]   # pt.516 / pt.517 — PO boxes + payments waiting on me count in the Approvals badge
    return {
        "has_data": bool(open_rows or recent or inbox_rows or counts or pos_mine),
        "can_raise": can_raise, "can_scan_quote": bool(caps["quote_scanner"]), "scan_direct_po": bool(caps["admin"]), "can_payments_board": _board_ok(actor, caps, settings), "can_payment_board": can_payment_board, "can_back_date_report": can_back_date_report(actor, caps), "branches": branches, "all_branches": caps["all_branches"],
        "open": [_row(p) for p in open_rows], "recent": [_row(p) for p in recent],
        "counts": {"draft": counts.get("draft", 0), "pending": sum(counts.get(s, 0) for s in PR_STAGES), "approved": counts.get("approved", 0),
                   "po_created": counts.get("po_created", 0) + counts.get("invoice_created", 0) + counts.get("issued", 0), "rejected": counts.get("rejected", 0), "total_open": sum(counts.get(s, 0) for s in PR_OPEN)},
        "inbox_count": len(inbox_rows) + len(pos_mine), "inbox": inbox, "can_approve": bool(_inbox_filter(caps, actor)) or bool(pos_mine), "scope": "stores" if scope is not mine else "mine",
        "pos_to_approve_count": len(pos_mine),  # pt.516
        "portal_route": "/api/portal?page=procurement&route=/requisitions",
    }


async def _inbox_rows(actor: dict, caps: dict, heads: dict, settings: dict) -> list:
    """PRs waiting on THIS actor at their current stage — aging first, then oldest submitted."""
    filt = _inbox_filter(caps, actor)
    if not filt:
        return []
    rows = await db.proc_requisitions.find(filt, {"_id": 0, "history": 0}).sort("submitted_at", 1).to_list(500)
    out = []
    for p in rows:
        if not _can_act(p, caps, actor, heads):
            continue
        p["can_act"] = True
        p["stage_label"] = _pr_stage_label(p)
        p.update(alerts.aging_info(p, settings))
        out.append(p)
    out.sort(key=lambda p: (not p["is_aging"], -p["aging_days"]))
    return out


def _my_steps(pr: dict, caps: dict, actor: dict, heads: dict, settings: dict) -> list:
    """pt.565 — the steps ONE approval by this person clears (same walk as _finish_stage), e.g. Budget Controller + Operations Head."""
    out, st = [pr["status"]], pr["status"]
    if st == "pending_issue":
        return out
    nxt = _next_stage(pr, settings, st)
    while nxt in PR_STAGES and nxt != "pending_issue" and _can_act({**pr, "status": nxt}, caps, actor, heads, own=bool(caps.get("admin"))):
        if nxt == "pending_finance" and (pr.get("budget") or {}).get("over"):
            break
        out.append(nxt)
        nxt = _next_stage(pr, settings, nxt)
    return out


async def _attach_suppliers(rows: list) -> list:
    """pt.583 — approvers see who the money goes to: bill supplier · PO supplier · chosen quote · else the quotes on the request."""
    ids = list({r["pr_id"] for r in rows if r.get("pr_id")})
    if not ids:
        return rows
    pos, quotes, scans = await asyncio.gather(
        db.proc_purchase_orders.find({"pr_id": {"$in": ids}, "status": {"$ne": "cancelled"}}, {"_id": 0, "pr_id": 1, "supplier.name": 1}).to_list(3000),
        db.proc_quotations.find({"pr_id": {"$in": ids}}, {"_id": 0, "pr_id": 1, "supplier_name": 1, "total": 1, "is_selected": 1}).sort("total", 1).to_list(5000),
        db.proc_quote_scans.find({"pr_id": {"$in": ids}, "status": {"$ne": "discarded"}}, {"_id": 0, "pr_id": 1, "supplier.name": 1}).to_list(3000))
    po_sup = {p["pr_id"]: (p.get("supplier") or {}).get("name") for p in pos}
    po_sup.update({sc["pr_id"]: (sc.get("supplier") or {}).get("name") for sc in scans if sc["pr_id"] not in po_sup and (sc.get("supplier") or {}).get("name")})   # quote-scan requests
    by_pr: dict = {}
    for q in quotes:
        by_pr.setdefault(q["pr_id"], []).append(q)
    for r in rows:
        qs = by_pr.get(r.get("pr_id"), [])
        names = list(dict.fromkeys(q["supplier_name"] for q in qs if q.get("supplier_name")))   # cheapest quote first
        chosen = ((r.get("bill") or {}).get("supplier_name") or po_sup.get(r.get("pr_id")) or r.get("selected_supplier_name")
                  or next((q.get("supplier_name") for q in qs if q.get("is_selected")), None))
        if not chosen and names:
            chosen = names[0] if len(names) == 1 else " / ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")
        r["supplier_name"] = chosen or None
        r["supplier_quotes"] = len(names)
    return rows


@router.get("/approvals/inbox")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def approvals_inbox(request: Request):
    actor, settings, caps = await _ctx(request)
    heads = await alerts.branch_heads()
    from routes import procurement_po_approval as po_approval
    from routes import procurement_payreq as payreq

    async def _none():
        return []

    async def _to_convert():
        # pt.306 — Category Heads (e.g. the IT head) see THEIR approved requests ready for a PO
        conv_q = await _po_scope(str(actor.get("employee_id") or ""), caps)   # pt.320 — per-category PO owners
        return await db.proc_requisitions.find(conv_q, {"_id": 0, "history": 0}).sort("approved_at", 1).to_list(200)

    # pt.571 — independent reads run side by side
    prs, invoices, pos_to_issue, to_convert, life_rows, pos_to_approve, pay = await asyncio.gather(
        _inbox_rows(actor, caps, heads, settings),
        db.proc_invoices.find({"status": {"$in": ["matched", "mismatch"]}}, {"_id": 0, "history": 0}).sort("created_at", 1).to_list(500) if caps["finance"] else _none(),
        db.proc_purchase_orders.find({"status": "draft"}, {"_id": 0, "history": 0}).sort("created_at", 1).to_list(200) if caps["procurement"] else _none(),
        _to_convert(),
        db.proc_requisitions.find({"request_type": {"$in": [None, "purchase"]}, "status": {"$in": ["po_created", "goods_received", "invoice_submitted"]}}, {"_id": 0, "history": 0}).sort("updated_at", 1).to_list(500),
        po_approval.mine(str(actor.get("employee_id") or "")),  # pt.516 — POs whose approval box is this person's turn
        payreq.mine(actor, caps, settings),  # pt.517 — supplier payments waiting for my approval / for me to pay
    )
    for p in prs:
        p["my_steps"] = [_pr_stage_label(p, s).replace(" approval", "") for s in _my_steps(p, caps, actor, heads, settings)]
    # pt.314 — post-approval steps waiting on THIS actor in the same request (goods received → invoice → bill cleared);
    # admins see only the steps they hold in their own right (Settings admin_inbox_own_only)
    own_caps = {**caps, "admin": False, **{k: caps["own"][k] for k in ("finance", "procurement")}} if caps["admin"] and caps.get("inbox_own_only", True) else caps
    lifecycle = []
    for p in life_rows:
        pa = _post_approval_caps(p, own_caps, actor)
        nxt = next((k for k in ("goods_received", "invoice_submitted", "bill_cleared") if pa[k]), None)
        if nxt:
            lifecycle.append({**p, "next_action": nxt, "status_label": _pr_status_label(p)})
    # pt.314 — admins: requests waiting on SOMEONE ELSE, with the override 'Approve on behalf' available on the request
    on_behalf = []
    if caps["admin"]:
        seen = {p["pr_id"] for p in prs}
        others = await db.proc_requisitions.find({"status": {"$in": list(PR_STAGES)}, "pr_id": {"$nin": list(seen)}}, {"_id": 0, "history": 0}).sort("submitted_at", 1).to_list(300)
        for p, people in zip(others, await asyncio.gather(*(alerts.stage_approvers(p["status"], settings, p) for p in others))):
            p.update({"stage_label": _pr_stage_label(p), "waiting_on": [{"employee_id": x.get("employee_id"), "name": x.get("name")} for x in people][:4], **alerts.aging_info(p, settings)})
            on_behalf.append(p)
        on_behalf.sort(key=lambda p: (not p["is_aging"], -p["aging_days"]))
    await _attach_suppliers(prs + to_convert + lifecycle + on_behalf)
    return {"requisitions": prs, "invoices": invoices, "pos_to_issue": pos_to_issue, "to_convert": to_convert, "lifecycle": lifecycle, "on_behalf": on_behalf, "pos_to_approve": pos_to_approve,
            "payments_to_approve": pay["to_approve"], "payments_to_pay": pay["to_pay"], "payments_to_proof": pay["to_proof"], **await _download_flags(actor),
            "count": len(prs) + len(invoices) + len(pos_to_issue) + len(to_convert) + len(lifecycle) + len(pos_to_approve) + len(pay["to_approve"]) + len(pay["to_pay"]) + len(pay["to_proof"])}


SPEND_VIEWERS_DEFAULT = {"marketing": {"departments": ["MARKETING"]}}  # pt.500 — extra viewers per category (Settings spend_viewers)


def _spend_scope(actor: dict, caps: dict, cats: list, settings: Optional[dict] = None) -> Optional[dict]:
    """pt.500 — company-wide spend / budgets: SuperAdmin (incl. 007), the Finance & Accounts department / Finance team, Chairman, MD.
    Everyone else sees only the categories they head, raise POs for or validate, plus the named viewers of a category
    (Settings spend_viewers: {category_id: {ids, departments}} — default Marketing → MARKETING department)."""
    dept = (actor.get("department") or "").upper()
    role = (actor.get("role") or "").lower()
    if caps["admin"] or caps["own"]["finance"] or caps["own"]["md"] or role in ("chairman", "md") or "FINANCE" in dept or "ACCOUNT" in dept:
        return None
    eid = str(actor.get("employee_id") or "")
    viewers = (settings or {}).get("spend_viewers") or SPEND_VIEWERS_DEFAULT
    mine = []
    for c in cats:
        v = viewers.get(c["category_id"]) or {}
        people = [str(x) for x in (c.get("owner_ids") or []) + (c.get("validator_ids") or []) + (c.get("po_issuer_ids") or []) + (v.get("ids") or [])]
        if eid in people or any(str(d).upper() in dept for d in v.get("departments") or [] if str(d).strip() and dept):
            mine.append(c)
    return {"department": None, "limited": True, "categories": sorted(c["category_id"] for c in mine), "category_names": [c["name"] for c in mine]}


def _cat_in(categories: list) -> dict:
    return {"$expr": {"$in": [budget.PAYS, categories]}}   # pt.630 — spend is shown under the budget that pays


@router.get("/spend")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def spend_by_category(request: Request, month: Optional[str] = None):
    """pt.284 — approved spend (purchase + bill requests that passed final approval in `month`) by category × department.
    pt.500 — Finance / Chairman / MD / SuperAdmin see everything; others only the categories they look after (see _spend_scope)."""
    actor, settings, caps = await _ctx(request)
    cats = await catalog.list_categories(include_inactive=True)
    vis = _spend_scope(actor, caps, cats, settings)
    if vis and not vis["categories"]:
        raise HTTPException(status_code=403, detail="Spend is shown to Finance, the Chairman, the MD and the heads of each category")
    today = datetime.now(timezone.utc)
    if not (month and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", month)):
        month = today.strftime("%Y-%m")
    y, m = int(month[:4]), int(month[5:7])
    prev = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    # a category viewer sees that category across every store
    scope = _cat_in(vis["categories"]) if vis else _branch_filter(actor, caps)
    dept_expr = {"$let": {"vars": {"fd": {"$ifNull": ["$for_department", ""]}, "rd": {"$ifNull": ["$department", ""]}},
                          "in": {"$cond": [{"$ne": ["$$fd", ""]}, "$$fd", {"$cond": [{"$ne": ["$$rd", ""]}, "$$rd", "UNASSIGNED"]}]}}}
    base = {**scope, "request_type": {"$in": ["purchase", "bill"]}, "status": {"$in": ["approved", "po_created", "invoice_created", "closed"]}}
    rows = await db.proc_requisitions.aggregate([
        {"$match": {**base, "approved_at": {"$regex": f"^{month}"}}},
        {"$group": {"_id": {"c": budget.PAYS, "cn": {"$ifNull": ["$budget_category_name", {"$ifNull": ["$category_name", "Other"]}]}, "d": dept_expr}, "value": {"$sum": "$est_total"}, "n": {"$sum": 1},
                    "bills": {"$sum": {"$cond": [{"$eq": ["$request_type", "bill"]}, "$est_total", 0]}}}},
    ]).to_list(500)
    prev_total = await db.proc_requisitions.aggregate([{"$match": {**base, "approved_at": {"$regex": f"^{prev}"}}}, {"$group": {"_id": None, "value": {"$sum": "$est_total"}, "n": {"$sum": 1}}}]).to_list(1)
    # pt.582 — owner: HO pays, but each category's spend is also split by store — the PO's cost center when there is one, else the request's store
    store_rows = await db.proc_requisitions.aggregate([
        {"$match": {**base, "approved_at": {"$regex": f"^{month}"}}},
        {"$lookup": {"from": "proc_purchase_orders", "let": {"p": "$pr_id"}, "pipeline": [{"$match": {"$expr": {"$eq": ["$pr_id", "$$p"]}, "status": {"$ne": "cancelled"}}}, {"$project": {"_id": 0, "branch": 1}}, {"$limit": 1}], "as": "po"}},
        {"$group": {"_id": {"c": budget.PAYS, "b": {"$ifNull": [{"$first": "$po.branch"}, "$branch"]}}, "value": {"$sum": "$est_total"}, "n": {"$sum": 1}}},
    ]).to_list(500)
    names = await store_names()
    stores: dict = {}
    for r in store_rows:
        b = names.get(_flat_branch(r["_id"]["b"])) or str(r["_id"]["b"] or "—").upper()
        s = stores.setdefault(r["_id"]["c"], {}).setdefault(b, {"branch": b, "value": 0.0, "n": 0})
        s["value"] += r["value"] or 0
        s["n"] += r["n"]
    color = {c["category_id"]: c["color"] for c in cats}
    cat_names = {c["category_id"]: c["name"] for c in cats}   # pt.552 — ornament requests carry a per-request label; spend groups by the category
    budgets = await budget.budgets_for(settings, month)   # pt.556 — incl. approved one-month top-ups
    if vis:  # budgets are company-wide — a department user only sees the ones for categories they own / validate
        budgets = {cid: b for cid, b in budgets.items() if cid in vis["categories"]}
    by_cat: dict = {}
    by_dept: dict = {}
    for r in rows:
        cid, cname, dept = r["_id"]["c"], r["_id"]["cn"], r["_id"]["d"]
        c = by_cat.setdefault(cid, {"category_id": cid, "name": cat_names.get(cid, cname), "color": color.get(cid, "#64748B"), "value": 0.0, "n": 0, "bills": 0.0, "departments": []})
        c["value"] += r["value"]; c["n"] += r["n"]; c["bills"] += r["bills"]
        c["departments"].append({"department": dept, "value": _r2(r["value"]), "n": r["n"]})
        d = by_dept.setdefault(dept, {"department": dept, "value": 0.0, "n": 0})
        d["value"] += r["value"]; d["n"] += r["n"]
    # pt.285 — categories with a budget but no spend still show (so Finance sees the headroom)
    for cid, b in budgets.items():
        if b.get("amount") and cid not in by_cat:
            cinfo = next((c for c in cats if c["category_id"] == cid), {})
            by_cat[cid] = {"category_id": cid, "name": cinfo.get("name") or cid, "color": color.get(cid, "#64748B"), "value": 0.0, "n": 0, "bills": 0.0, "departments": []}
    for c in by_cat.values():
        c["value"], c["bills"] = _r2(c["value"]), _r2(c["bills"])
        c["departments"].sort(key=lambda x: -x["value"])
        c["branches"] = sorted([{**s, "value": _r2(s["value"])} for s in stores.get(c["category_id"], {}).values()], key=lambda x: -x["value"])
        amt = (budgets.get(c["category_id"]) or {}).get("amount")
        c["budget"] = amt
        c["remaining"] = _r2(amt - c["value"]) if amt else None
        c["pct"] = round(c["value"] / amt * 100) if amt else None
        c["over"] = bool(amt and c["value"] > amt + 0.005)
    total = _r2(sum(c["value"] for c in by_cat.values()))
    total_budget = _r2(sum(b["amount"] or 0 for b in budgets.values()))
    pipeline_open = await db.proc_requisitions.aggregate([{"$match": {**scope, "request_type": {"$in": ["purchase", "bill"]}, "status": {"$in": list(PR_STAGES)}}}, {"$group": {"_id": None, "value": {"$sum": "$est_total"}, "n": {"$sum": 1}}}]).to_list(1)
    return {"month": month, "prev_month": prev, "total": total, "count": sum(c["n"] for c in by_cat.values()),
            "scope": vis or {"department": None, "limited": False, "categories": None},
            "total_budget": total_budget, "budget_pct": round(total / total_budget * 100) if total_budget else None, "over_count": sum(1 for c in by_cat.values() if c["over"]),
            "prev_total": _r2(prev_total[0]["value"]) if prev_total else 0.0, "prev_count": prev_total[0]["n"] if prev_total else 0,
            "in_approval": {"value": _r2(pipeline_open[0]["value"]) if pipeline_open else 0.0, "n": pipeline_open[0]["n"] if pipeline_open else 0},
            "by_category": sorted(by_cat.values(), key=lambda c: (-c["value"], -(c["budget"] or 0))),
            "by_department": sorted([{**d, "value": _r2(d["value"])} for d in by_dept.values()], key=lambda d: -d["value"]),
            "by_branch": sorted([{"branch": b, "value": _r2(sum(st[b]["value"] for st in stores.values() if b in st)), "n": sum(st[b]["n"] for st in stores.values() if b in st)}
                                 for b in {b for st in stores.values() for b in st}], key=lambda x: -x["value"]),
            "basis": "Estimated total of purchase & bill requests whose final approval fell in the month (bill amount for bills)."}


async def _audit_scope(actor: dict, caps: dict, scope: dict, pr_scope: dict, po_scope: dict) -> dict:
    """pt.532 — activity rows: 007 / Finance everything; others only the requests / POs they can see (+ their own actions)."""
    if caps["sees_all"]:
        return {} if caps["all_branches"] else {"$or": [scope, {"branch": ""}]}
    ids = await db.proc_requisitions.distinct("pr_id", pr_scope) + await db.proc_purchase_orders.distinct("po_id", po_scope)
    return {"$or": [{"entity_id": {"$in": ids}}, {"by.employee_id": str(actor.get("employee_id") or "")}]}


@router.get("/dashboard")
@cached("proc", 15)   # pt.571 — short-lived answer (see helpers/resp_cache.py)
async def dashboard(request: Request):
    actor, settings, caps = await _ctx(request)
    scope = _branch_filter(actor, caps)
    # pt.532 — counts, aging, deliveries and activity follow the request visibility (007 / Finance: everything)
    vis_pr, vis_po = await _visible_scope(actor, caps), await _po_scope_filter(actor, caps)
    pr_scope = {"$and": [scope, vis_pr]} if vis_pr else scope
    po_scope = {"$and": [scope, vis_po]} if vis_po else scope
    today = datetime.now(timezone.utc).date().isoformat()

    async def _pr_counts():
        return {r["_id"]: r["n"] async for r in db.proc_requisitions.aggregate([{"$match": pr_scope}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}])}

    async def _recent():
        return await db.proc_audit.find(await _audit_scope(actor, caps, scope, pr_scope, po_scope), {"_id": 0}).sort("at", -1).to_list(12)

    # pt.571 — independent reads run side by side (was ~60 queries one after another)
    pr_counts, po_agg, ps, cats, overdue, recent, inbox, pending_rows, scorecard, deliveries = await asyncio.gather(
        _pr_counts(),
        db.proc_purchase_orders.aggregate([{"$match": {**po_scope, "status": {"$in": ["issued", "partially_received"]}}}, {"$group": {"_id": None, "n": {"$sum": 1}, "value": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}}}]).to_list(1),
        pay_scope(actor, caps),   # pt.555
        catalog.list_categories(include_inactive=True),
        db.proc_purchase_orders.count_documents({**po_scope, "status": {"$in": ["issued", "partially_received"]}, "expected_delivery": {"$lt": today, "$ne": None}}),
        _recent(),
        approvals_inbox(request),
        # pt.276 — aging + supplier scorecard
        db.proc_requisitions.find({**pr_scope, "status": {"$in": list(PR_STAGES)}}, {"_id": 0, "pr_id": 1, "number": 1, "branch": 1, "status": 1, "est_total": 1, "stage_entered_at": 1, "submitted_at": 1, "approvals": 1, "updated_at": 1, "created_at": 1, "aging_alert": 1}).to_list(2000),
        _supplier_scorecard(po_scope, settings),
        alerts.deliveries_overview(po_scope, settings),
    )
    inv_scope = {**scope, "$or": [{"pr_id": {"$in": ps["pr_ids"]}}, {"po_id": {"$in": ps["po_ids"]}}]} if ps is not None else scope
    # pt.500 — company-wide spend charts only for the full-view people; a category viewer sees their categories only
    vis = _spend_scope(actor, caps, cats, settings)
    pr_spend_scope, po_spend_scope = pr_scope, po_scope
    if vis and caps["all_branches"]:
        pr_spend_scope = {**scope, **_cat_in(vis["categories"])}
        po_spend_scope = {**scope, "pr_id": {"$in": [p["pr_id"] async for p in db.proc_requisitions.find(_cat_in(vis["categories"]), {"_id": 0, "pr_id": 1})]}}
    from routes import procurement_dash_extra as dash_x   # pt.560 — bills + HO issues + spend split
    inv_pending, inv_unpaid, spend, spend_split, bills_x, issues_x, top_suppliers, by_branch = await asyncio.gather(
        db.proc_invoices.aggregate([{"$match": {**inv_scope, "status": {"$in": ["matched", "mismatch"]}}}, {"$group": {"_id": "$status", "n": {"$sum": 1}, "value": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}}}]).to_list(5),
        db.proc_invoices.aggregate([{"$match": {**inv_scope, "status": "approved"}}, {"$group": {"_id": None, "n": {"$sum": 1}, "value": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}}}]).to_list(1),
        db.proc_purchase_orders.aggregate([
            {"$match": {**po_spend_scope, "status": {"$nin": ["draft", "cancelled"]}}},
            {"$group": {"_id": {"$substr": ["$created_at", 0, 7]}, "value": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}, "n": {"$sum": 1}}}, {"$sort": {"_id": -1}}, {"$limit": 6},
        ]).to_list(6),
        dash_x.spend_split(po_spend_scope, pr_spend_scope),
        dash_x.bills(pr_scope, inv_scope, PR_STAGES), dash_x.issues(pr_scope, PR_STAGES),
        db.proc_purchase_orders.aggregate([
            {"$match": {**po_spend_scope, "status": {"$nin": ["draft", "cancelled"]}}},
            {"$group": {"_id": "$supplier.name", "value": {"$sum": {"$ifNull": ["$total_aed", "$total"]}}, "n": {"$sum": 1}}}, {"$sort": {"value": -1}}, {"$limit": 5},
        ]).to_list(5),
        db.proc_requisitions.aggregate([
            {"$match": {**pr_spend_scope, "status": {"$nin": ["cancelled", "rejected"]}}},
            {"$group": {"_id": "$branch", "value": {"$sum": "$est_total"}, "n": {"$sum": 1}}}, {"$sort": {"value": -1}},
        ]).to_list(20),
    )
    aging = sorted([{"pr_id": p["pr_id"], "number": p["number"], "branch": p["branch"], "status": p["status"], "stage_label": _pr_stage_label(p), "est_total": _r2(p.get("est_total")), **alerts.aging_info(p, settings)} for p in pending_rows], key=lambda r: -r["aging_days"])
    aging = [a for a in aging if a["is_aging"]]
    return {
        "pr_counts": pr_counts, "open_prs": sum(v for k, v in pr_counts.items() if k in PR_OPEN),
        "pending_approval": sum(pr_counts.get(s, 0) for s in PR_STAGES),
        "aging_count": len(aging), "aging": aging[:6], "aging_limit_days": float(settings.get("aging_working_days") or 2),
        "supplier_scorecard": scorecard["suppliers"][:6], "scorecard_legend": scorecard["legend"], "scorecard_tolerance_pct": scorecard["tolerance_pct"],
        "deliveries": {**deliveries, "rows": deliveries["rows"][:8]},
        "open_pos": {"n": po_agg[0]["n"] if po_agg else 0, "value": _r2(po_agg[0]["value"]) if po_agg else 0},
        "overdue_deliveries": deliveries["overdue"] or overdue,
        "invoices_pending": {"n": sum(i["n"] for i in inv_pending), "value": _r2(sum(i["value"] for i in inv_pending)), "mismatch": next((i["n"] for i in inv_pending if i["_id"] == "mismatch"), 0)},
        "invoices_unpaid": {"n": inv_unpaid[0]["n"] if inv_unpaid else 0, "value": _r2(inv_unpaid[0]["value"]) if inv_unpaid else 0},
        "spend_by_month": spend_split or [{"month": s["_id"], "value": _r2(s["value"]), "n": s["n"], "po": _r2(s["value"]), "bill": 0.0, "issue": 0.0} for s in reversed(spend)],
        "bills": bills_x, "issues": issues_x,
        "top_suppliers": [{"name": s["_id"], "value": _r2(s["value"]), "n": s["n"]} for s in top_suppliers],
        "by_branch": [{"branch": b["_id"], "value": _r2(b["value"]), "n": b["n"]} for b in by_branch],
        "recent": recent, "inbox_count": inbox["count"], "caps": caps,
        "spend_view": vis is None or bool(vis["categories"]), "spend_scope": vis or {"department": None, "limited": False, "categories": None},
    }


@router.get("/audit")
async def audit_trail(request: Request, entity_type: Optional[str] = None, q: Optional[str] = None, limit: int = 200):
    actor, settings, caps = await _ctx(request)
    await page_rules.require_page(actor, caps, settings, "/audit")   # pt.564
    scope = _branch_filter(actor, caps)
    vis_pr, vis_po = await _visible_scope(actor, caps), await _po_scope_filter(actor, caps)
    filt: dict = dict(await _audit_scope(actor, caps, scope, {"$and": [scope, vis_pr]} if vis_pr else scope, {"$and": [scope, vis_po]} if vis_po else scope))
    if entity_type:
        filt["entity_type"] = entity_type
    if q:
        filt["$and"] = [{"$or": [{"number": {"$regex": q, "$options": "i"}}, {"note": {"$regex": q, "$options": "i"}}, {"by.name": {"$regex": q, "$options": "i"}}, {"action": {"$regex": q, "$options": "i"}}]}]
    rows = await db.proc_audit.find(filt, {"_id": 0}).sort("at", -1).to_list(max(1, min(limit, 2000)))
    return {"audit": rows}


# ─────────────────────────────── JewelStep sales API guide ───────────────────────────────
@router.get("/erp-guide", response_class=PlainTextResponse)
async def erp_guide(request: Request, download: bool = False):
    actor, settings, caps = await _ctx(request)
    await page_rules.require_page(actor, caps, settings, "/erp-guide")   # pt.564
    path = os.path.join(DOCS_DIR, "JEWELSTEP_SALES_API_SPEC.md")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Guide not found")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    headers = {"Content-Disposition": 'attachment; filename="Nishka-One-JewelStep-Sales-API-Spec.md"'} if download else {}
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8", headers=headers)


# ─────────────────────────────── pt.425 — comments on a request ───────────────────────────────
class CommentIn(BaseModel):
    text: str
    mentions: List[str] = []  # pt.427 — employee IDs picked with @


@router.get("/people")
async def people_search(request: Request, q: str = ""):
    """pt.427 — @mention picker: active colleagues by name / ID (anyone signed in to Procurement)."""
    await _ctx(request)
    q = (q or "").strip()
    if len(q) < 2:
        return {"people": []}
    rx = {"$regex": re.escape(q), "$options": "i"}
    rows = await db.users.find({"is_active": {"$ne": False}, "$or": [{"name": rx}, {"employee_id": rx}, {"display_name": rx}]},
                               {"_id": 0, "employee_id": 1, "name": 1, "display_name": 1, "designation": 1, "branch_id": 1, "department": 1}).sort("name", 1).to_list(8)
    return {"people": [{"employee_id": str(u["employee_id"]), "name": u.get("display_name") or u.get("name") or str(u["employee_id"]),
                        "sub": " · ".join(x for x in (u.get("designation"), u.get("branch_id") or u.get("department")) if x)} for u in rows]}


@router.get("/requisitions/{pr_id}/comments")
async def list_comments(pr_id: str, request: Request):
    actor, settings, caps = await _ctx(request, watcher_of=pr_id)
    await _get_pr(pr_id, actor, caps)
    rows = await db.proc_comments.find({"pr_id": pr_id}, {"_id": 0}).sort("at", 1).to_list(500)
    return {"comments": rows, "me": str(actor.get("employee_id") or "")}


@router.post("/requisitions/{pr_id}/comments")
async def add_comment(pr_id: str, body: CommentIn, request: Request):
    """Anyone who can see the request may ask / answer. The requester, the person it is for, the current-step approvers and
    earlier commenters hear about it (in-app + WhatsApp, no e-mail) — questions get answered without a Return."""
    actor, settings, caps = await _ctx(request, watcher_of=pr_id)
    pr = await _get_pr(pr_id, actor, caps)
    text = (body.text or "").strip()[:2000]
    if len(text) < 2:
        raise HTTPException(status_code=400, detail="Write a comment first")
    me = str(actor.get("employee_id") or "")
    mention_ids = [str(m) for m in dict.fromkeys(body.mentions or []) if str(m) and str(m) != me][:10]
    mentioned = await db.users.find({"employee_id": {"$in": mention_ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1, "name": 1, "display_name": 1}).to_list(10) if mention_ids else []
    mentions = [{"employee_id": str(u["employee_id"]), "name": u.get("display_name") or u.get("name") or str(u["employee_id"])} for u in mentioned]
    doc = {"comment_id": str(uuid.uuid4()), "pr_id": pr_id, "number": pr.get("number"), "text": text, "by": _who(actor), "at": _now(), "mentions": mentions}
    await db.proc_comments.insert_one(dict(doc))
    upd = {"$set": {"updated_at": _now(), "last_comment_at": _now()}, "$inc": {"comment_count": 1}}
    if mentions:
        upd["$addToSet"] = {"watchers": {"$each": [m["employee_id"] for m in mentions]}}  # pt.427 — mention = read access + part of the thread
    await db.proc_requisitions.update_one({"pr_id": pr_id}, upd)
    ids = [str((pr.get("requested_by") or {}).get("employee_id") or ""), str((pr.get("for_employee") or {}).get("employee_id") or "")] + list(pr.get("watchers") or [])
    ids += [str((c.get("by") or {}).get("employee_id") or "") async for c in db.proc_comments.find({"pr_id": pr_id}, {"_id": 0, "by": 1})]
    ids = [i for i in dict.fromkeys(ids) if i and i != me and i not in [m["employee_id"] for m in mentions]]
    people = await alerts._contacts({"employee_id": {"$in": ids}}) if ids else []
    if pr.get("status") in PR_STAGES:
        people += await alerts.stage_approvers(pr["status"], settings, pr)
    first = (actor.get("name") or actor.get("display_name") or "Someone").split()[0].title()
    head = f"💬 {first} commented on {pr.get('number')}"
    wa = f"{head} · {pr.get('branch')} | “{text[:300]}” | Reply in the app: {alerts.pr_link(pr_id)}"
    alerts.kick(alerts._dispatch(kind="comment", pr=pr, people=[p for p in people if p.get("employee_id") not in [m["employee_id"] for m in mentions]], wa_text=wa, subject=f"[Nishka One] Comment on {pr.get('number')}",
                                 html=alerts._html(head, text[:600], alerts._pr_rows(pr), "Open & reply", alerts.pr_link(pr_id), "#0F6E9E"), settings=settings,
                                 notif_title=head[:80], notif_type="proc_comment", exclude_id=me, notif_message=text[:300], email=False))
    if mentions:
        m_people = await alerts._contacts({"employee_id": {"$in": [m["employee_id"] for m in mentions]}})
        m_head = f"💬 {first} mentioned you on {pr.get('number')}"
        alerts.kick(alerts._dispatch(kind="mention", pr=pr, people=m_people, wa_text=f"{m_head} · {pr.get('branch')} | “{text[:300]}” | You can now open and reply: {alerts.pr_link(pr_id)}",
                                     subject=f"[Nishka One] You were mentioned on {pr.get('number')}", html=alerts._html(m_head, text[:600], alerts._pr_rows(pr), "Open & reply", alerts.pr_link(pr_id), "#0F6E9E"),
                                     settings=settings, notif_title=m_head[:80], notif_type="proc_mention", exclude_id=me, notif_message=text[:300], email=False))
    return doc
