"""CRM lead schema, status workflow, jewelry-qualification options and the
auto lead-scoring rubric — shared by routes/crm.py and routes/crm_meta.py.

Status workflow (single pipeline, `stage` field):
  mql  → Marketing Qualified Lead (initial; Meta leads land here)
  sql  → Sales Qualified Lead
  hot  → Hot
  cold → Cold
  converted → Converted (counts as WON in dashboards/leaderboards)
  lost → Lost
Terminal = converted | lost. Open = mql | sql | hot | cold.

After the central CRM qualifies a lead it must be TRANSFERRED to a store +
store executive; the store team then progresses `store_stage`:
  designs_sent → visit_scheduled → pricing → closing
"""

LEAD_STAGES = ["mql", "sql", "hot", "cold", "converted", "lost"]
STAGE_LABELS = {
    "mql": "Marketing Qualified Lead",
    "sql": "Sales Qualified Lead",
    "hot": "Hot",
    "cold": "Cold",
    "converted": "Converted",
    "lost": "Lost",
}
STAGE_COLORS = {
    "mql": "#6366F1", "sql": "#3B82F6", "hot": "#EF4444",
    "cold": "#0EA5E9", "converted": "#10B981", "lost": "#94A3B8",
}
WON_STAGE = "converted"
TERMINAL_STAGES = ["converted", "lost"]
OPEN_STAGES = ["mql", "sql", "hot", "cold"]

STORE_STAGES = ["designs_sent", "visit_scheduled", "pricing", "closing"]
STORE_STAGE_LABELS = {
    "designs_sent": "Designs Sent",
    "visit_scheduled": "Visit Scheduled",
    "pricing": "Pricing",
    "closing": "Closing",
}

LEAD_SOURCES = [
    "Meta Ads", "Walk-in", "Referral", "WhatsApp", "Phone", "Instagram",
    "Facebook", "Website", "Social Media", "Event", "Repeat Customer", "Other",
]

# Jewelry qualification option lists (used to render dropdowns/chips).
JEWELRY_TYPES = ["Gold", "Diamond", "Precious Stone", "Uncut Diamond", "Platinum", "Silver", "Polki", "Pearls"]
PRODUCT_CATEGORIES = ["Ring", "Necklace", "Bangle", "Bracelet", "Earrings", "Chain", "Pendant", "Set", "Coin/Bar", "Other"]
OCCASIONS = ["Wedding", "Engagement", "Anniversary", "Birthday", "Festival", "Gift", "Investment", "Daily Wear", "Other"]
METALS = ["Gold", "Rose Gold", "White Gold", "Platinum", "Silver"]
PURITIES = ["24K", "22K", "21K", "18K", "14K", "Other"]
BUDGET_RANGES = ["Under 5,000", "5,000 - 15,000", "15,000 - 30,000", "30,000 - 75,000", "75,000+"]
PURCHASE_TIMELINES = ["Immediate / This week", "This month", "1-3 months", "3-6 months", "Just exploring"]
CUSTOMER_TYPES = ["New", "Referral", "Repeat / Existing", "VIP"]
CONTACT_METHODS = ["Call", "WhatsApp", "Email", "SMS", "Store Visit"]
CONTACT_TIMES = ["Morning (9am-12pm)", "Afternoon (12pm-4pm)", "Evening (4pm-8pm)", "Night (after 8pm)", "Anytime"]
LANGUAGES = ["English", "Arabic", "Hindi", "Malayalam", "Tamil", "Urdu", "Tagalog", "Other"]
DESIGN_SHARE_METHODS = ["WhatsApp", "Email", "In-store", "None"]
YES_NO = ["Yes", "No", "Maybe"]

# Qualification field keys (string fields; list fields handled separately).
QUAL_STRING_FIELDS = [
    "occasion", "preferred_metal", "preferred_purity", "budget_range",
    "design_preference", "purchase_timeline", "has_investment_plan",
    "investment_purpose", "will_share_photos_or_designs",
    "wants_us_to_send_designs", "preferred_design_sharing_method",
    "nearest_store_location", "preferred_contact_method",
    "preferred_contact_time", "preferred_language", "customer_type",
    "has_existing_jewellery", "special_notes",
]
QUAL_LIST_FIELDS = ["jewelry_type", "product_category"]


def normalize_qualification(data: dict) -> dict:
    """Coerce an incoming qualification dict into the stored shape."""
    data = data or {}
    q = {}
    for f in QUAL_LIST_FIELDS:
        v = data.get(f)
        if isinstance(v, str):
            v = [x.strip() for x in v.split(",") if x.strip()]
        q[f] = v if isinstance(v, list) else []
    for f in QUAL_STRING_FIELDS:
        q[f] = str(data.get(f) or "").strip()
    return q


DEFAULT_SCORE_WEIGHTS = {"budget": 35, "timeline": 25, "customer_type": 15, "investment_occasion": 15, "contactability": 10}
DEFAULT_SCORE_CUTOFFS = {"hot": 70, "warm": 40}  # >=hot green · >=warm amber · else red
# Per store-step idle thresholds (days) — a transferred lead stuck at this step longer is nudged.
DEFAULT_STORE_IDLE_DAYS = {"designs_sent": 2, "visit_scheduled": 3, "pricing": 1, "closing": 2}

# Fraction (0-1) of each category's weight earned by the chosen option.
_BUDGET_FRAC = {"Under 5,000": 0.15, "5,000 - 15,000": 0.34, "15,000 - 30,000": 0.57, "30,000 - 75,000": 0.8, "75,000+": 1.0}
_TIMELINE_FRAC = {"Immediate / This week": 1.0, "This month": 0.8, "1-3 months": 0.56, "3-6 months": 0.32, "Just exploring": 0.12}
_CUSTOMER_FRAC = {"VIP": 1.0, "Repeat / Existing": 0.8, "Referral": 0.67, "New": 0.4}


def compute_lead_score(lead: dict, weights: dict = None) -> int:
    """Auto lead score 0-100 from qualification + contactability, using
    admin-configurable category weights (defaults: Budget 35 · Timeline 25 ·
    Customer 15 · Investment/Occasion 15 · Contactability 10)."""
    lead = lead or {}
    w = {**DEFAULT_SCORE_WEIGHTS, **(weights or {})}
    q = lead.get("qualification") or {}
    score = 0.0
    score += w.get("budget", 0) * _BUDGET_FRAC.get(str(q.get("budget_range") or "").strip(), 0)
    score += w.get("timeline", 0) * _TIMELINE_FRAC.get(str(q.get("purchase_timeline") or "").strip(), 0)
    score += w.get("customer_type", 0) * _CUSTOMER_FRAC.get(str(q.get("customer_type") or "").strip(), 0)

    invocc = 0.0
    if str(q.get("has_investment_plan") or "").strip().lower() in ("yes", "true", "1"):
        invocc += 0.53
    occ = str(q.get("occasion") or "").strip().lower()
    if occ and occ not in ("none", "other", "daily wear"):
        invocc += 0.47
    score += w.get("investment_occasion", 0) * min(invocc, 1.0)

    contact = 0.0
    if str(lead.get("contact_phone") or "").strip():
        contact += 0.4
    if str(lead.get("whatsapp_number") or lead.get("contact_phone") or "").strip():
        contact += 0.3
    if str(q.get("preferred_contact_time") or "").strip():
        contact += 0.3
    score += w.get("contactability", 0) * min(contact, 1.0)

    return max(0, min(100, int(round(score))))


def crm_config_payload(settings: dict = None) -> dict:
    """Everything the frontends need to render lead forms/pipelines."""
    settings = settings or {}
    return {
        "lead_stages": LEAD_STAGES,
        "stage_labels": STAGE_LABELS,
        "stage_colors": STAGE_COLORS,
        "open_stages": OPEN_STAGES,
        "terminal_stages": TERMINAL_STAGES,
        "won_stage": WON_STAGE,
        "store_stages": STORE_STAGES,
        "store_stage_labels": STORE_STAGE_LABELS,
        "lead_sources": LEAD_SOURCES,
        "score_weights": {**DEFAULT_SCORE_WEIGHTS, **(settings.get("score_weights") or {})},
        "score_cutoffs": {**DEFAULT_SCORE_CUTOFFS, **(settings.get("score_cutoffs") or {})},
        "store_idle_days": {**DEFAULT_STORE_IDLE_DAYS, **(settings.get("store_idle_days") or {})},
        "options": {
            "jewelry_type": JEWELRY_TYPES,
            "product_category": PRODUCT_CATEGORIES,
            "occasion": OCCASIONS,
            "preferred_metal": METALS,
            "preferred_purity": PURITIES,
            "budget_range": BUDGET_RANGES,
            "purchase_timeline": PURCHASE_TIMELINES,
            "customer_type": CUSTOMER_TYPES,
            "preferred_contact_method": CONTACT_METHODS,
            "preferred_contact_time": CONTACT_TIMES,
            "preferred_language": LANGUAGES,
            "preferred_design_sharing_method": DESIGN_SHARE_METHODS,
            "has_investment_plan": YES_NO,
            "wants_us_to_send_designs": YES_NO,
            "will_share_photos_or_designs": YES_NO,
            "has_existing_jewellery": YES_NO,
        },
    }
