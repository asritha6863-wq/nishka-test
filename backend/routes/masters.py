from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import uuid
from database import db

try:
    from helpers.permissions import SYSTEM_ROLES
except Exception:  # pragma: no cover - defensive
    SYSTEM_ROLES = []

router = APIRouter(prefix="/api", tags=["Masters"])

# Simple master types (just value)
SIMPLE_MASTER_TYPES = [
    "employment_type",
    "designation",
    "role",
    "grade",
    "section",
    "religion",
    "mother_tongue",
    "nationality",
    "blood_group",
    "employment_category",
    "payroll_group",
    "visa_type",
    "payment_mode",
    "hobbies",
    "country",
    "state_province",
    "relationship",
    "bank",
]

# Rich master types (value + metadata)
RICH_MASTER_TYPES = ["branch", "department"]

MASTER_TYPES = SIMPLE_MASTER_TYPES + RICH_MASTER_TYPES


class MasterItemCreate(BaseModel):
    master_type: str
    value: str
    metadata: Optional[Dict[str, Any]] = None


class MasterItemUpdate(BaseModel):
    value: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


@router.get("/masters")
async def list_all_masters():
    """Get all master items grouped by type"""
    items = await db.masters.find({}, {"_id": 0}).sort("value", 1).to_list(5000)
    grouped = {}
    for t in MASTER_TYPES:
        grouped[t] = []
    for item in items:
        mt = item.get("master_type", "")
        if mt not in grouped:
            grouped[mt] = []
        grouped[mt].append(item)
    return grouped


@router.get("/masters/{master_type}")
async def list_masters_by_type(master_type: str):
    """Get all values for a specific master type"""
    items = await db.masters.find({"master_type": master_type}, {"_id": 0}).sort("value", 1).to_list(500)
    return items


@router.post("/masters")
async def create_master_item(item: MasterItemCreate):
    """Add a new master item (supports metadata for rich types like branch/department)"""
    if item.master_type not in MASTER_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid master type. Valid types: {', '.join(MASTER_TYPES)}")
    if item.master_type == "branch":
        # pt.451 — one way to create a store (UPPER-CASE, twin-proof): Master Settings and Branch Management are the same list
        from routes.branches import create_branch_master
        meta = item.metadata or {}
        return await create_branch_master(meta.get("branch_id") or item.value, item.value, meta.get("location"),
                                          meta.get("manager_id"), meta.get("director_id"), meta.get("aliases"))
    # Role values stay lowercase with underscores; state_province keeps pipe format
    if item.master_type == "role":
        processed_value = item.value.strip().lower().replace(" ", "_")
    else:
        processed_value = item.value.strip().upper()
    existing = await db.masters.find_one({"master_type": item.master_type, "value": processed_value})
    if existing:
        raise HTTPException(status_code=400, detail=f"'{processed_value}' already exists in {item.master_type}")
    doc = {
        "item_id": str(uuid.uuid4()),
        "master_type": item.master_type,
        "value": processed_value,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if item.metadata:
        doc["metadata"] = item.metadata
    await db.masters.insert_one(doc)
    doc.pop("_id", None)

    # Adding a role here must also create the RBAC role so the role list stays
    # in sync everywhere (Master Settings <-> Roles & Permissions <-> dropdowns).
    if item.master_type == "role" and processed_value not in SYSTEM_ROLES:
        if not await db.custom_roles.find_one({"role_id": processed_value}):
            await db.custom_roles.insert_one({
                "role_id": processed_value,
                "name": processed_value.replace("_", " ").title(),
                "description": "",
                "is_system": False,
                "is_active": True,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
        await db.rbac_permissions.update_one(
            {"role": processed_value},
            {"$setOnInsert": {"role": processed_value, "permissions": {},
                              "updated_at": datetime.now(timezone.utc).isoformat()}},
            upsert=True,
        )

    # Keep legacy db.branches mirrored from the single source of truth.
    if item.master_type == "branch":
        try:
            from helpers.branch_sync import sync_branches_from_masters
            await sync_branches_from_masters()
        except Exception:
            pass
    return doc


@router.put("/masters/{item_id}")
async def update_master_item(item_id: str, update: MasterItemUpdate):
    """Update a master item's value and/or metadata"""
    existing = await db.masters.find_one({"item_id": item_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Master item not found")
    set_fields = {}
    if update.value is not None:
        master_type = existing.get("master_type", "")
        if master_type == "role":
            set_fields["value"] = update.value.strip().lower().replace(" ", "_")
        else:
            set_fields["value"] = update.value.strip().upper()
    if update.metadata is not None:
        set_fields["metadata"] = update.metadata
    if not set_fields:
        raise HTTPException(status_code=400, detail="No changes provided")
    await db.masters.update_one({"item_id": item_id}, {"$set": set_fields})
    updated = await db.masters.find_one({"item_id": item_id}, {"_id": 0})
    if existing.get("master_type") == "branch":
        try:
            from helpers.branch_sync import sync_branches_from_masters
            await sync_branches_from_masters()
        except Exception:
            pass
    return updated


@router.delete("/masters/{item_id}")
async def delete_master_item(item_id: str):
    """Delete a master item"""
    doc = await db.masters.find_one({"item_id": item_id})
    result = await db.masters.delete_one({"item_id": item_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Master item not found")
    # Deleting a (non-system) role here must also remove its RBAC role, to stay in sync.
    if doc and doc.get("master_type") == "role":
        val = doc.get("value")
        if val and val not in SYSTEM_ROLES:
            await db.custom_roles.delete_one({"role_id": val})
            await db.rbac_permissions.delete_one({"role": val})
    if doc and doc.get("master_type") == "branch":
        try:
            from helpers.branch_sync import sync_branches_from_masters
            await sync_branches_from_masters()
        except Exception:
            pass
    return {"success": True, "message": "Master item deleted"}


@router.post("/masters/migrate")
async def migrate_branches_departments_to_masters():
    """Migrate existing branches and departments from their separate collections into masters."""
    count = 0

    # Migrate branches
    branches = await db.branches.find({}, {"_id": 0}).to_list(1000)
    for b in branches:
        branch_id = b.get("branch_id", "")
        name = (b.get("name", "") or "").strip().upper()
        if not name:
            continue
        existing = await db.masters.find_one({"master_type": "branch", "value": name})
        if existing:
            # Update metadata if it already exists
            await db.masters.update_one(
                {"item_id": existing["item_id"]},
                {"$set": {"metadata": {
                    "branch_id": branch_id,
                    "location": b.get("location", ""),
                    "city": b.get("city", ""),
                    "country": b.get("country", ""),
                    "manager_id": b.get("manager_id", ""),
                    "director_id": b.get("director_id", ""),
                    "is_active": b.get("is_active", True),
                }}}
            )
        else:
            doc = {
                "item_id": str(uuid.uuid4()),
                "master_type": "branch",
                "value": name,
                "metadata": {
                    "branch_id": branch_id,
                    "location": b.get("location", ""),
                    "city": b.get("city", ""),
                    "country": b.get("country", ""),
                    "manager_id": b.get("manager_id", ""),
                    "director_id": b.get("director_id", ""),
                    "is_active": b.get("is_active", True),
                },
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            await db.masters.insert_one(doc)
            count += 1

    # Migrate departments
    departments = await db.departments.find({}, {"_id": 0}).to_list(2000)
    for d in departments:
        name = (d.get("name", "") or "").strip().upper()
        if not name:
            continue
        existing = await db.masters.find_one({"master_type": "department", "value": name})
        if existing:
            await db.masters.update_one(
                {"item_id": existing["item_id"]},
                {"$set": {"metadata": {
                    "department_id": d.get("department_id", ""),
                    "hod_id": d.get("hod_id", ""),
                    "is_active": d.get("is_active", True),
                    "created_by": d.get("created_by", "system"),
                }}}
            )
        else:
            doc = {
                "item_id": str(uuid.uuid4()),
                "master_type": "department",
                "value": name,
                "metadata": {
                    "department_id": d.get("department_id", ""),
                    "hod_id": d.get("hod_id", ""),
                    "is_active": d.get("is_active", True),
                    "created_by": d.get("created_by", "system"),
                },
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            await db.masters.insert_one(doc)
            count += 1

    return {"success": True, "message": f"Migrated {count} new items to masters", "branches": len(branches), "departments": len(departments)}


@router.post("/masters/seed")
async def seed_masters():
    """Seed default master data (only adds items that don't exist)"""
    defaults = {
        "employment_type": ["Full-time", "Part-time", "Contract", "Temporary", "Intern",
                            "EMPLOYMENT VISA", "VISIT VISA", "DEPENDENT VISA", "GOLDEN VISA", "PARTNER VISA", "RESIDENT"],  # pt.260
        "designation": ["Chairman", "COO", "Director", "Manager", "Team Lead", "Senior Executive", "Executive", "Trainee"],
        "role": ["employee", "manager", "director", "cluster_director", "zonal_director", "hod", "hr", "coo", "chairman", "md", "superadmin"],
        "grade": ["A", "B", "C", "D", "E"],
        "section": ["Administration", "Sales", "Operations", "Accounts", "Workshop", "Marketing"],
        "religion": ["Islam", "Christianity", "Hinduism", "Buddhism", "Sikhism", "Judaism", "Zoroastrianism", "Jainism", "Bahai", "Other", "Prefer not to say"],
        "mother_tongue": ["Arabic", "Hindi", "Malayalam", "Tamil", "Urdu", "Tagalog", "Bengali", "Telugu", "Kannada", "Marathi", "Gujarati", "Punjabi", "Nepali", "Sinhala", "English", "French", "Spanish", "Portuguese", "Other"],
        "nationality": ["Afghan", "Albanian", "Algerian", "American", "Argentinian", "Australian", "Bahraini", "Bangladeshi", "Belgian", "Brazilian", "British", "Canadian", "Chinese", "Colombian", "Dutch", "Egyptian", "Emirati", "Ethiopian", "Filipino", "French", "German", "Ghanaian", "Greek", "Indian", "Indonesian", "Iranian", "Iraqi", "Irish", "Italian", "Japanese", "Jordanian", "Kenyan", "Korean", "Kuwaiti", "Lebanese", "Malaysian", "Mexican", "Moroccan", "Nepalese", "New Zealander", "Nigerian", "Norwegian", "Omani", "Pakistani", "Palestinian", "Peruvian", "Polish", "Portuguese", "Qatari", "Romanian", "Russian", "Saudi", "Singaporean", "Somali", "South African", "Spanish", "Sri Lankan", "Sudanese", "Swedish", "Swiss", "Syrian", "Thai", "Tunisian", "Turkish", "Ugandan", "Ukrainian", "Vietnamese", "Yemeni", "Zimbabwean"],
        "blood_group": ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
        "employment_category": ["Confirmed", "Probation", "Notice Period", "Terminated", "Resigned", "VISIT VISA"],  # pt.260
        "payroll_group": ["General", "Management", "Sales Staff", "Support Staff"],
        "visa_type": ["Employment Visa", "Visit Visa", "Residence Visa", "Mission Visa", "Transit Visa", "Student Visa"],
        "payment_mode": ["Bank Transfer", "Cash", "WPS", "Cheque"],
        "hobbies": ["Reading", "Sports", "Music", "Travel", "Cooking", "Photography", "Painting", "Gaming", "Gardening", "Fitness"],
        "country": ["INDIA", "UAE", "PAKISTAN", "BANGLADESH", "NEPAL", "SRI LANKA", "PHILIPPINES", "EGYPT", "JORDAN", "LEBANON", "IRAQ", "IRAN", "SYRIA", "YEMEN", "OMAN", "SAUDI ARABIA", "QATAR", "BAHRAIN", "KUWAIT", "ETHIOPIA", "KENYA", "NIGERIA", "SOUTH AFRICA", "UGANDA", "GHANA"],
        "state_province": [
            "KARNATAKA|INDIA", "KERALA|INDIA", "ANDHRA PRADESH|INDIA", "TAMIL NADU|INDIA", "TELANGANA|INDIA", "MAHARASHTRA|INDIA", "GUJARAT|INDIA", "RAJASTHAN|INDIA", "UTTAR PRADESH|INDIA", "MADHYA PRADESH|INDIA", "WEST BENGAL|INDIA", "BIHAR|INDIA", "PUNJAB|INDIA", "HARYANA|INDIA", "ODISHA|INDIA", "ASSAM|INDIA", "JHARKHAND|INDIA", "CHHATTISGARH|INDIA", "UTTARAKHAND|INDIA", "GOA|INDIA", "HIMACHAL PRADESH|INDIA", "JAMMU AND KASHMIR|INDIA", "DELHI|INDIA", "MANIPUR|INDIA", "MEGHALAYA|INDIA", "MIZORAM|INDIA", "NAGALAND|INDIA", "TRIPURA|INDIA", "SIKKIM|INDIA", "ARUNACHAL PRADESH|INDIA",
            "ABU DHABI|UAE", "DUBAI|UAE", "SHARJAH|UAE", "AJMAN|UAE", "UMM AL QUWAIN|UAE", "RAS AL KHAIMAH|UAE", "FUJAIRAH|UAE",
            "PUNJAB|PAKISTAN", "SINDH|PAKISTAN", "KHYBER PAKHTUNKHWA|PAKISTAN", "BALOCHISTAN|PAKISTAN",
            "DHAKA|BANGLADESH", "CHITTAGONG|BANGLADESH", "RAJSHAHI|BANGLADESH", "KHULNA|BANGLADESH", "SYLHET|BANGLADESH",
            "PROVINCE 1|NEPAL", "MADHESH|NEPAL", "BAGMATI|NEPAL", "GANDAKI|NEPAL", "LUMBINI|NEPAL",
            "WESTERN|SRI LANKA", "CENTRAL|SRI LANKA", "SOUTHERN|SRI LANKA", "NORTH WESTERN|SRI LANKA",
            "LUZON|PHILIPPINES", "VISAYAS|PHILIPPINES", "MINDANAO|PHILIPPINES",
            "CAIRO|EGYPT", "ALEXANDRIA|EGYPT", "GIZA|EGYPT",
            "AMMAN|JORDAN", "IRBID|JORDAN", "ZARQA|JORDAN",
            "RIYADH|SAUDI ARABIA", "JEDDAH|SAUDI ARABIA", "MECCA|SAUDI ARABIA", "MEDINA|SAUDI ARABIA", "DAMMAM|SAUDI ARABIA"
        ],
        "relationship": ["FATHER", "MOTHER", "SPOUSE", "BROTHER", "SISTER", "SON", "DAUGHTER", "UNCLE", "AUNT", "COUSIN", "FRIEND", "GUARDIAN", "OTHER"],
        "bank": ["EMIRATES NBD", "ABU DHABI COMMERCIAL BANK", "FIRST ABU DHABI BANK", "DUBAI ISLAMIC BANK", "MASHREQ BANK", "COMMERCIAL BANK OF DUBAI", "RAK BANK", "SHARJAH ISLAMIC BANK", "AJMAN BANK", "AL HILAL BANK", "NATIONAL BANK OF FUJAIRAH", "UNITED ARAB BANK", "AL MASRAF", "INVEST BANK", "NOOR BANK"],
        "gender": ["MALE", "FEMALE", "OTHER"],
        "marital_status": ["SINGLE", "MARRIED", "DIVORCED", "WIDOWED"],
        "emirate": ["ABU DHABI", "DUBAI", "SHARJAH", "AJMAN", "UMM AL QUWAIN", "RAS AL KHAIMAH", "FUJAIRAH"],
        "uniform_size": ["XS", "S", "M", "L", "XL", "XXL", "XXXL"],
        "work_schedule": ["5-day", "6-day", "rotational", "flexible"],
        "pay_frequency": ["monthly", "weekly", "bi-weekly"],
    }
    count = 0
    # pt.263 — one read instead of ~300 sequential regex lookups (was ~45s per boot on Atlas)
    existing_pairs = set()
    async for m in db.masters.find({}, {"_id": 0, "master_type": 1, "value": 1}):
        existing_pairs.add((m.get("master_type"), str(m.get("value") or "").strip().lower()))
    to_insert = []
    for master_type, values in defaults.items():
        for val in values:
            if (master_type, val.strip().lower()) in existing_pairs:
                continue
            to_insert.append({
                "item_id": str(uuid.uuid4()),
                "master_type": master_type,
                "value": val,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
            existing_pairs.add((master_type, val.strip().lower()))
    if to_insert:
        await db.masters.insert_many(to_insert)
        count = len(to_insert)
    return {"success": True, "message": f"Seeded {count} new master items"}
