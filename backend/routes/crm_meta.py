"""Meta (Facebook/Instagram) Lead Ads → Nishka CRM webhook.

Flow: Meta GET-verifies the callback (hub.challenge) → sends a signed POST with
a `leadgen_id` → we validate X-Hub-Signature-256 with the App Secret → fetch the
full lead via the Graph API (Page Access Token) → map fields → upsert a CRM lead
(stage=mql, source='Meta Ads'). Idempotent on `meta_lead_id`.

Credentials live in backend/.env (META_APP_ID/SECRET/PAGE_ID/PAGE_ACCESS_TOKEN/
VERIFY_TOKEN/GRAPH_API_VERSION). While they're blank the webhook is inert but
never crashes the app; the /simulate endpoint lets us test the mapping without
a live Meta connection.
"""
import os
import hmac
import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Request, Query, HTTPException
from fastapi.responses import PlainTextResponse

from database import db
from helpers.crm_schema import compute_lead_score, normalize_qualification, LEAD_STAGES

router = APIRouter(prefix="/api/crm/webhooks", tags=["CRM-Meta"])

LEADS_COL = "crm_leads"
ACTIVITIES_COL = "crm_activities"


def _cfg():
    return {
        "app_id": os.environ.get("META_APP_ID", "").strip(),
        "app_secret": os.environ.get("META_APP_SECRET", "").strip(),
        "page_id": os.environ.get("META_PAGE_ID", "").strip(),
        "page_token": os.environ.get("META_PAGE_ACCESS_TOKEN", "").strip(),
        "verify_token": os.environ.get("META_VERIFY_TOKEN", "").strip(),
        "version": os.environ.get("META_GRAPH_API_VERSION", "v21.0").strip() or "v21.0",
    }


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


# Map common Meta form question keys → our qualification fields.
_QUAL_ALIASES = {
    "budget": "budget_range", "budget_range": "budget_range",
    "occasion": "occasion",
    "timeline": "purchase_timeline", "purchase_timeline": "purchase_timeline",
    "metal": "preferred_metal", "preferred_metal": "preferred_metal",
    "purity": "preferred_purity", "preferred_purity": "preferred_purity",
    "customer_type": "customer_type",
    "language": "preferred_language", "preferred_language": "preferred_language",
    "contact_time": "preferred_contact_time", "preferred_contact_time": "preferred_contact_time",
    "contact_method": "preferred_contact_method", "preferred_contact_method": "preferred_contact_method",
    "store": "nearest_store_location", "nearest_store": "nearest_store_location",
}
_LIST_QUAL = {"jewelry_type": "jewelry_type", "jewellery_type": "jewelry_type",
              "product_category": "product_category", "category": "product_category"}


def _field_map(field_data):
    out = {}
    for item in field_data or []:
        name = (item.get("name") or "").strip().lower()
        vals = item.get("values") or []
        if not name:
            continue
        out[name] = vals[0] if len(vals) == 1 else vals
    return out


def _first(fields, *names):
    for n in names:
        v = fields.get(n)
        if v not in (None, "", []):
            return v
    return None


def _build_lead_from_fields(fields, meta_lead_id, extra=None):
    extra = extra or {}
    name = str(_first(fields, "full_name", "name", "first_name") or "").strip() or "Meta Lead"
    phone = str(_first(fields, "phone_number", "phone", "mobile") or "").strip()
    email = str(_first(fields, "email") or "").strip()
    city = str(_first(fields, "city") or "").strip()

    qual = {"jewelry_type": [], "product_category": []}
    leftover = []
    for k, v in fields.items():
        if k in ("full_name", "name", "first_name", "last_name", "phone_number", "phone", "mobile", "email", "city"):
            continue
        val = ", ".join(v) if isinstance(v, list) else str(v)
        if k in _LIST_QUAL:
            qual[_LIST_QUAL[k]] = [x.strip() for x in val.split(",") if x.strip()]
        elif k in _QUAL_ALIASES:
            qual[_QUAL_ALIASES[k]] = val
        else:
            leftover.append(f"{k}: {val}")
    if leftover:
        qual["special_notes"] = " | ".join(leftover)
    qualification = normalize_qualification(qual)

    now = _now_iso()
    title = "Meta Ads Lead"
    if qualification.get("jewelry_type"):
        title = f"{', '.join(qualification['jewelry_type'])} enquiry (Meta)"
    elif qualification.get("occasion"):
        title = f"{qualification['occasion']} enquiry (Meta)"

    lead = {
        "lead_id": f"L-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "title": title,
        "contact_name": name.upper(),
        "contact_phone": phone,
        "whatsapp_number": phone,
        "contact_email": email,
        "contact_id": None,
        "source": "Meta Ads",
        "stage": "mql",
        "priority": "warm",
        "branch": "",
        "assigned_to": "",
        "assigned_to_name": "",
        "estimated_value": 0,
        "product_interest": ", ".join(qualification.get("jewelry_type") or []) or ", ".join(qualification.get("product_category") or []),
        "notes": (f"City: {city}\n" if city else "") + f"Imported from Meta Lead Ads (lead {meta_lead_id}).",
        "tags": ["meta"],
        "meta_lead_id": str(meta_lead_id),
        "meta_form_id": extra.get("form_id"),
        "meta_ad_id": extra.get("ad_id"),
        "qualification": qualification,
        "design_links": [],
        "attachments": [],
        "store_stage": "",
        "transfer": {"transferred": False},
        "status_history": [{
            "from_stage": None, "to_stage": "mql", "from_label": None,
            "to_label": "Marketing Qualified Lead", "changed_by": "meta",
            "changed_by_name": "Meta Lead Ads", "changed_at": now,
            "reason": "Received from Meta Lead Ads",
        }],
        "won_date": None, "lost_reason": None,
        "created_by": "meta", "created_by_name": "Meta Lead Ads",
        "created_at": now, "updated_at": now,
    }
    lead["lead_score"] = compute_lead_score(lead)
    lead["lead_score_override"] = False
    return lead


async def _ingest(meta_lead_id, fields, extra=None):
    """Idempotent upsert of a Meta lead into crm_leads (by meta_lead_id)."""
    existing = await db[LEADS_COL].find_one({"meta_lead_id": str(meta_lead_id)}, {"_id": 0, "lead_id": 1})
    if existing:
        return {"lead_id": existing["lead_id"], "created": False}
    lead = _build_lead_from_fields(fields, meta_lead_id, extra)
    await db[LEADS_COL].insert_one(lead)
    return {"lead_id": lead["lead_id"], "created": True}


async def _fetch_meta_lead(leadgen_id, cfg):
    import httpx
    url = f"https://graph.facebook.com/{cfg['version']}/{leadgen_id}"
    params = {"fields": "id,created_time,ad_id,form_id,field_data", "access_token": cfg["page_token"]}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(url, params=params)
    if r.is_error:
        raise HTTPException(status_code=502, detail="Meta lead retrieval failed")
    return r.json()


@router.get("/meta/status")
async def meta_status():
    cfg = _cfg()
    configured = bool(cfg["app_secret"] and cfg["page_token"] and cfg["verify_token"])
    meta_count = await db[LEADS_COL].count_documents({"source": "Meta Ads"})
    return {
        "configured": configured,
        "has_app_id": bool(cfg["app_id"]),
        "has_app_secret": bool(cfg["app_secret"]),
        "has_page_token": bool(cfg["page_token"]),
        "has_verify_token": bool(cfg["verify_token"]),
        "page_id": cfg["page_id"] or None,
        "graph_version": cfg["version"],
        "meta_leads_count": meta_count,
        "callback_url": (os.environ.get("PUBLIC_BASE_URL", "").rstrip("/") + "/api/crm/webhooks/meta") if os.environ.get("PUBLIC_BASE_URL") else "/api/crm/webhooks/meta",
    }


@router.get("/meta", response_class=PlainTextResponse)
async def verify_meta_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
):
    cfg = _cfg()
    if not cfg["verify_token"]:
        raise HTTPException(status_code=503, detail="Meta webhook not configured (missing verify token)")
    if hub_mode == "subscribe" and hmac.compare_digest(hub_verify_token or "", cfg["verify_token"]):
        return hub_challenge or ""
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@router.post("/meta")
async def receive_meta_webhook(request: Request):
    cfg = _cfg()
    raw = await request.body()
    if not cfg["app_secret"]:
        raise HTTPException(status_code=503, detail="Meta webhook not configured (missing app secret)")
    # Validate the signature against the exact raw bytes.
    sig = request.headers.get("x-hub-signature-256", "")
    expected = "sha256=" + hmac.new(cfg["app_secret"].encode(), raw, hashlib.sha256).hexdigest()
    if not (sig and hmac.compare_digest(sig, expected)):
        raise HTTPException(status_code=403, detail="Invalid signature")

    payload = await request.json()
    if payload.get("object") != "page":
        return {"ok": True}
    ingested = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "leadgen":
                continue
            note = change.get("value", {})
            leadgen_id = note.get("leadgen_id")
            if not leadgen_id:
                continue
            try:
                meta_lead = await _fetch_meta_lead(leadgen_id, cfg)
                fields = _field_map(meta_lead.get("field_data", []))
                res = await _ingest(leadgen_id, fields, {"form_id": meta_lead.get("form_id") or note.get("form_id"), "ad_id": meta_lead.get("ad_id") or note.get("ad_id")})
                ingested.append(res)
            except HTTPException:
                raise
            except Exception:
                continue
    return {"ok": True, "ingested": ingested}


@router.post("/meta/simulate")
async def simulate_meta_lead(data: dict):
    """Test the Meta → CRM mapping WITHOUT a live Meta connection. Accepts either
    a Graph-style `{field_data:[{name,values}]}` or a flat `{fields:{k:v}}` dict.
    Creates a real MQL lead (source='Meta Ads') so the flow can be verified in preview."""
    meta_lead_id = str(data.get("leadgen_id") or data.get("meta_lead_id") or f"SIM-{int(datetime.now(timezone.utc).timestamp()*1000)}")
    if isinstance(data.get("field_data"), list):
        fields = _field_map(data["field_data"])
    elif isinstance(data.get("fields"), dict):
        fields = {str(k).strip().lower(): v for k, v in data["fields"].items()}
    else:
        fields = {str(k).strip().lower(): v for k, v in data.items()
                  if k not in ("leadgen_id", "meta_lead_id", "field_data", "fields")}
    res = await _ingest(meta_lead_id, fields, {"form_id": data.get("form_id"), "ad_id": data.get("ad_id")})
    lead = await db[LEADS_COL].find_one({"lead_id": res["lead_id"]}, {"_id": 0})
    return {"ok": True, **res, "lead": lead}
