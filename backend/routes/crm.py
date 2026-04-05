"""CRM (Customer Relationship Management) Module for Nishka One"""
from fastapi import APIRouter, HTTPException, Query
from datetime import datetime, timezone
from database import db

router = APIRouter(prefix="/api/crm", tags=["CRM"])

# Collections
CONTACTS_COL = "crm_contacts"
LEADS_COL = "crm_leads"
ACTIVITIES_COL = "crm_activities"
PIPELINES_COL = "crm_pipelines"

LEAD_STAGES = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]
LEAD_SOURCES = ["Walk-in", "Referral", "WhatsApp", "Phone", "Social Media", "Website", "Event", "Repeat Customer", "Other"]
LEAD_PRIORITIES = ["hot", "warm", "cold"]
ACTIVITY_TYPES = ["call", "meeting", "email", "whatsapp", "follow_up", "site_visit", "demo", "other"]


# ========== CONTACTS ==========

@router.get("/contacts")
async def list_contacts(
    branch: str = Query(None),
    search: str = Query(None),
    skip: int = 0,
    limit: int = 50
):
    query = {}
    if branch:
        query["branch"] = branch.upper()
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"phone": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
        ]
    total = await db[CONTACTS_COL].count_documents(query)
    contacts = await db[CONTACTS_COL].find(query, {"_id": 0}).sort("updated_at", -1).skip(skip).limit(limit).to_list(limit)
    return {"contacts": contacts, "total": total}


@router.post("/contacts")
async def create_contact(data: dict):
    required = ["name"]
    for f in required:
        if not data.get(f):
            raise HTTPException(status_code=400, detail=f"{f} is required")

    now = datetime.now(timezone.utc).isoformat()
    contact = {
        "contact_id": f"C-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "name": data["name"].upper(),
        "phone": data.get("phone", ""),
        "email": data.get("email", ""),
        "category": data.get("category", "Individual"),
        "branch": data.get("branch", "").upper(),
        "address": data.get("address", ""),
        "notes": data.get("notes", ""),
        "tags": data.get("tags", []),
        "total_purchases": 0,
        "total_value": 0,
        "last_purchase_date": None,
        "created_by": data.get("created_by", ""),
        "created_at": now,
        "updated_at": now,
    }
    await db[CONTACTS_COL].insert_one(contact)
    contact.pop("_id", None)
    return contact


@router.put("/contacts/{contact_id}")
async def update_contact(contact_id: str, data: dict):
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    data.pop("_id", None)
    data.pop("contact_id", None)
    result = await db[CONTACTS_COL].update_one(
        {"contact_id": contact_id},
        {"$set": data}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    updated = await db[CONTACTS_COL].find_one({"contact_id": contact_id}, {"_id": 0})
    return updated


@router.delete("/contacts/{contact_id}")
async def delete_contact(contact_id: str):
    result = await db[CONTACTS_COL].delete_one({"contact_id": contact_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    return {"success": True}


# ========== LEADS ==========

@router.get("/leads")
async def list_leads(
    stage: str = Query(None),
    branch: str = Query(None),
    assigned_to: str = Query(None),
    priority: str = Query(None),
    search: str = Query(None),
    skip: int = 0,
    limit: int = 50
):
    query = {}
    if stage:
        query["stage"] = stage
    if branch:
        query["branch"] = branch.upper()
    if assigned_to:
        query["assigned_to"] = assigned_to
    if priority:
        query["priority"] = priority
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"contact_name": {"$regex": search, "$options": "i"}},
            {"contact_phone": {"$regex": search, "$options": "i"}},
        ]
    total = await db[LEADS_COL].count_documents(query)
    leads = await db[LEADS_COL].find(query, {"_id": 0}).sort("updated_at", -1).skip(skip).limit(limit).to_list(limit)
    return {"leads": leads, "total": total}


@router.post("/leads")
async def create_lead(data: dict):
    required = ["title", "contact_name"]
    for f in required:
        if not data.get(f):
            raise HTTPException(status_code=400, detail=f"{f} is required")

    now = datetime.now(timezone.utc).isoformat()
    lead = {
        "lead_id": f"L-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "title": data["title"],
        "contact_name": data["contact_name"].upper(),
        "contact_phone": data.get("contact_phone", ""),
        "contact_email": data.get("contact_email", ""),
        "contact_id": data.get("contact_id"),
        "source": data.get("source", "Walk-in"),
        "stage": data.get("stage", "new"),
        "priority": data.get("priority", "warm"),
        "branch": data.get("branch", "").upper(),
        "assigned_to": data.get("assigned_to", ""),
        "assigned_to_name": data.get("assigned_to_name", ""),
        "estimated_value": float(data.get("estimated_value", 0)),
        "product_interest": data.get("product_interest", ""),
        "notes": data.get("notes", ""),
        "tags": data.get("tags", []),
        "next_follow_up": data.get("next_follow_up"),
        "won_date": None,
        "lost_reason": None,
        "created_by": data.get("created_by", ""),
        "created_by_name": data.get("created_by_name", ""),
        "created_at": now,
        "updated_at": now,
    }
    await db[LEADS_COL].insert_one(lead)
    lead.pop("_id", None)
    return lead


@router.put("/leads/{lead_id}")
async def update_lead(lead_id: str, data: dict):
    now = datetime.now(timezone.utc).isoformat()
    data["updated_at"] = now
    data.pop("_id", None)
    data.pop("lead_id", None)

    # Track stage changes
    if "stage" in data:
        existing = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0, "stage": 1})
        if existing and existing.get("stage") != data["stage"]:
            if data["stage"] == "won":
                data["won_date"] = now
            # Log stage change as activity
            activity = {
                "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
                "lead_id": lead_id,
                "type": "other",
                "title": f"Stage changed: {existing.get('stage', 'unknown')} → {data['stage']}",
                "notes": "",
                "done_by": data.get("updated_by", ""),
                "created_at": now,
            }
            await db[ACTIVITIES_COL].insert_one(activity)

    result = await db[LEADS_COL].update_one({"lead_id": lead_id}, {"$set": data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Lead not found")
    updated = await db[LEADS_COL].find_one({"lead_id": lead_id}, {"_id": 0})
    return updated


@router.delete("/leads/{lead_id}")
async def delete_lead(lead_id: str):
    result = await db[LEADS_COL].delete_one({"lead_id": lead_id})
    await db[ACTIVITIES_COL].delete_many({"lead_id": lead_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Lead not found")
    return {"success": True}


# ========== ACTIVITIES ==========

@router.get("/activities/{lead_id}")
async def list_activities(lead_id: str):
    activities = await db[ACTIVITIES_COL].find({"lead_id": lead_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return {"activities": activities}


@router.post("/activities")
async def create_activity(data: dict):
    now = datetime.now(timezone.utc).isoformat()
    activity = {
        "activity_id": f"A-{int(datetime.now(timezone.utc).timestamp()*1000)}",
        "lead_id": data.get("lead_id", ""),
        "contact_id": data.get("contact_id"),
        "type": data.get("type", "other"),
        "title": data.get("title", ""),
        "notes": data.get("notes", ""),
        "outcome": data.get("outcome", ""),
        "done_by": data.get("done_by", ""),
        "done_by_name": data.get("done_by_name", ""),
        "created_at": now,
    }
    await db[ACTIVITIES_COL].insert_one(activity)
    activity.pop("_id", None)

    # Update lead's updated_at
    if data.get("lead_id"):
        await db[LEADS_COL].update_one(
            {"lead_id": data["lead_id"]},
            {"$set": {"updated_at": now}}
        )

    return activity


# ========== PIPELINE / DASHBOARD ==========

@router.get("/dashboard")
async def crm_dashboard(
    branch: str = Query(None),
    assigned_to: str = Query(None)
):
    match = {}
    if branch:
        match["branch"] = branch.upper()
    if assigned_to:
        match["assigned_to"] = assigned_to

    # Stage-wise pipeline
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$stage",
            "count": {"$sum": 1},
            "total_value": {"$sum": "$estimated_value"},
        }}
    ]
    stage_data = await db[LEADS_COL].aggregate(pipeline).to_list(None)
    stages = {s["_id"]: {"count": s["count"], "value": round(s["total_value"], 2)} for s in stage_data}

    # Priority breakdown
    priority_pipeline = [
        {"$match": {**match, "stage": {"$nin": ["won", "lost"]}}},
        {"$group": {
            "_id": "$priority",
            "count": {"$sum": 1},
        }}
    ]
    priority_data = await db[LEADS_COL].aggregate(priority_pipeline).to_list(None)
    priorities = {p["_id"]: p["count"] for p in priority_data}

    # Source breakdown
    source_pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$source",
            "count": {"$sum": 1},
        }}
    ]
    source_data = await db[LEADS_COL].aggregate(source_pipeline).to_list(None)
    sources = {s["_id"]: s["count"] for s in source_data}

    # Recent activities
    recent_activities = await db[ACTIVITIES_COL].find({}, {"_id": 0}).sort("created_at", -1).limit(10).to_list(10)

    # Totals
    total_leads = await db[LEADS_COL].count_documents(match)
    total_contacts = await db[CONTACTS_COL].count_documents({})
    open_leads = await db[LEADS_COL].count_documents({**match, "stage": {"$nin": ["won", "lost"]}})
    won_leads = stages.get("won", {}).get("count", 0)
    won_value = stages.get("won", {}).get("value", 0)

    return {
        "total_leads": total_leads,
        "total_contacts": total_contacts,
        "open_leads": open_leads,
        "won_leads": won_leads,
        "won_value": won_value,
        "stages": stages,
        "priorities": priorities,
        "sources": sources,
        "recent_activities": recent_activities,
    }


@router.get("/config")
async def crm_config():
    return {
        "lead_stages": LEAD_STAGES,
        "lead_sources": LEAD_SOURCES,
        "lead_priorities": LEAD_PRIORITIES,
        "activity_types": ACTIVITY_TYPES,
    }
