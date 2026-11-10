"""
Branches API - Now backed by the masters collection (master_type='branch').
Keeps the same API contract for backward compatibility.
"""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, Dict, List
from datetime import datetime, timezone
import re
import uuid

from database import db

router = APIRouter(prefix="/api", tags=["Branches"])

import time as _time
# Short-TTL cache for the /branches list (masters-backed, hit on nearly every
# portal/app screen for pickers/dropdowns). Repeat/concurrent reads return from
# memory so they never queue behind CPU-bound aggregations under load. Any
# branch write calls _bump_branches_cache() so create/edit/toggle/delete show at
# once; the TTL self-heals any missed invalidation.
_BRANCHES_CACHE = {}   # include_inactive(bool) -> (ts, data)
_BRANCHES_TTL = 60.0


def _bump_branches_cache():
    _BRANCHES_CACHE.clear()
    # pt.445 — a new / renamed / re-activated store must show in Stock Turn at once (its report lists every active store)
    try:
        from routes.sales_dashboard.stock_turn import _clear_stock_turn_cache
        _clear_stock_turn_cache()
    except Exception:  # noqa: BLE001
        pass
    # pt.213 — Dynamic Branches: any branch create/edit/toggle/delete also
    # refreshes the dynamic branch-alias maps (fire-and-forget) so a new store
    # canonicalises everywhere with zero developer steps.
    try:
        import asyncio as _asyncio
        from routes.sales_dashboard import refresh_branch_aliases
        _asyncio.get_running_loop().create_task(refresh_branch_aliases())
    except Exception:
        pass


class BranchCreate(BaseModel):
    branch_id: str
    name: str
    location: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    aliases: Optional[list] = None  # pt.213 — extra spellings that map to this store


class BranchUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    manager_id: Optional[str] = None
    director_id: Optional[str] = None
    phone: Optional[str] = None  # pt.490 — store phone shown in customer WhatsApp reminders


def _master_to_branch(m: dict) -> dict:
    """Convert a masters document to legacy branch format."""
    meta = m.get("metadata") or {}
    return {
        "branch_id": str(meta.get("branch_id", "") or "").strip().upper(),
        "name": str(m.get("value", "") or "").strip().upper(),
        "location": meta.get("location", ""),
        "city": meta.get("city", ""),
        "country": meta.get("country", ""),
        "manager_id": meta.get("manager_id"),
        "director_id": meta.get("director_id"),
        "aliases": [str(a).strip().upper() for a in (meta.get("aliases") or []) if str(a).strip()],
        "phone": meta.get("phone", ""),
        "is_active": meta.get("is_active", True),
        "created_at": m.get("created_at", ""),
        "item_id": m.get("item_id", ""),
    }


@router.get("/branches")
async def get_branches(include_inactive: bool = False):
    """List branches. By DEFAULT only ACTIVE branches are returned so a branch
    switched OFF in Branch Management (metadata.is_active=False) disappears from
    every picker/dropdown across the app. Branch-management screens pass
    `?include_inactive=true` so they can still see (and re-activate) it."""
    query: Dict = {"master_type": "branch"}
    if not include_inactive:
        query["metadata.is_active"] = {"$ne": False}
    ck = bool(include_inactive)
    now = _time.time()
    hit = _BRANCHES_CACHE.get(ck)
    if hit and (now - hit[0]) < _BRANCHES_TTL:
        return hit[1]
    items = await db.masters.find(query, {"_id": 0}).sort("value", 1).to_list(1000)
    data = [_master_to_branch(m) for m in items]
    _BRANCHES_CACHE[ck] = (now, data)
    return data


@router.get("/branches/my-scope")
async def branches_my_scope(employee_id: str = Query(...)):
    """pt.487 — the stores this person may see (assigned ∪ directed ∪ station fallback); global roles get every active store."""
    from helpers.branch_scope import get_user_allowed_branches, normalize_branch
    active = [b for b in await get_branches() if b["branch_id"] and b["branch_id"] != "HO"]
    allowed = await get_user_allowed_branches(db, employee_id)
    if allowed is None:
        return {"global": True, "branches": [b["branch_id"] for b in active]}
    keys = {normalize_branch(b) for b in allowed}
    return {"global": False, "branches": [b["branch_id"] for b in active if normalize_branch(b["branch_id"]) in keys or normalize_branch(b["name"]) in keys]}



@router.get("/branches/unassigned-counts")
async def branches_unassigned_counts():
    """Per-branch count of ACTIVE non-senior staff who have NO director assigned,
    limited to branches that HAVE a director-tier Store Director configured (so
    head-office / branches without a director don't create permanent noise).
    Powers the 'unassigned staff' badge in Branch Management so hierarchy gaps
    (a salesperson missing from a director's grid) surface before anyone
    complains. Keyed by a canonical alnum-uppercase branch code."""
    def _canon(s) -> str:
        return "".join(ch for ch in str(s or "").upper() if ch.isalnum())

    dir_tier = {"director", "cluster_director", "zonal_director"}
    # branches whose configured director is an active director-tier user
    eligible: Dict[str, bool] = {}
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = m.get("metadata") or {}
        if meta.get("is_active") is False:
            continue
        did = str(meta.get("director_id") or "").strip()
        if not did:
            continue
        d = await db.users.find_one({"employee_id": did}, {"_id": 0, "role": 1, "is_active": 1})
        if not d or (d.get("role") or "").lower() not in dir_tier or d.get("is_active") is False:
            continue
        key = _canon(meta.get("branch_id") or m.get("value"))
        if key:
            eligible[key] = True

    senior = ["director", "cluster_director", "zonal_director", "coo", "md",
              "chairman", "hr", "superadmin", "hod"]
    pipe = [
        {"$match": {"is_active": {"$ne": False}, "role": {"$nin": senior},
                    "$or": [{"director_id": {"$exists": False}}, {"director_id": None}, {"director_id": ""}]}},
        {"$group": {"_id": "$branch_id", "n": {"$sum": 1}}},
    ]
    out: Dict[str, int] = {}
    async for r in db.users.aggregate(pipe):
        key = _canon(r.get("_id"))
        if key and key in eligible:
            out[key] = out.get(key, 0) + r["n"]
    return out


@router.post("/branches/{branch_id}/assign-unassigned")
async def assign_unassigned_branch_staff(branch_id: str, employee_id: Optional[str] = Query(None)):
    """One-tap: assign every ACTIVE non-senior staff member in this branch who has
    NO director to the branch's configured Store Director. Powers the click action
    on the 'N unassigned' badge in Branch Management."""
    def _canon(s) -> str:
        return "".join(ch for ch in str(s or "").upper() if ch.isalnum())

    want = _canon(branch_id)
    director_id = None
    async for m in db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata": 1}):
        meta = m.get("metadata") or {}
        if _canon(meta.get("branch_id") or m.get("value")) == want:
            director_id = str(meta.get("director_id") or "").strip()
            break
    if not director_id:
        raise HTTPException(status_code=400, detail="Set a Store Director for this branch first — then its staff can be assigned automatically.")
    d = await db.users.find_one({"employee_id": director_id}, {"_id": 0, "role": 1, "is_active": 1, "name": 1})
    if not d or (d.get("role") or "").lower() not in {"director", "cluster_director", "zonal_director"} or d.get("is_active") is False:
        raise HTTPException(status_code=400, detail="This branch's Store Director isn't an active director. Fix the branch's director first.")

    senior = ["director", "cluster_director", "zonal_director", "coo", "md", "chairman", "hr", "superadmin", "hod"]
    cands = []
    async for u in db.users.find(
        {"is_active": {"$ne": False}, "role": {"$nin": senior},
         "$or": [{"director_id": {"$exists": False}}, {"director_id": None}, {"director_id": ""}]},
        {"_id": 0, "employee_id": 1, "branch_id": 1},
    ):
        if _canon(u.get("branch_id")) == want and u.get("employee_id") != director_id:
            cands.append(u["employee_id"])
    if not cands:
        return {"assigned": 0, "director_id": director_id, "director_name": d.get("name")}
    r = await db.users.update_many(
        {"employee_id": {"$in": cands}},
        {"$set": {"director_id": director_id, "director_updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return {"assigned": r.modified_count, "director_id": director_id, "director_name": d.get("name")}


@router.post("/branches")
async def create_branch(branch_data: BranchCreate):
    return await create_branch_master(branch_data.branch_id, branch_data.name, branch_data.location,
                                      branch_data.manager_id, branch_data.director_id, branch_data.aliases)


async def create_branch_master(branch_id: str, name: str, location: Optional[str] = None, manager_id: Optional[str] = None,
                               director_id: Optional[str] = None, aliases: Optional[List[str]] = None) -> dict:
    """pt.451 — THE one way a store is created (Branch Management, Master Settings, the app and imports all
    land here): UPPER-CASE name/code, auto aliases, and a spelling that already belongs to a store — same
    letters in any case/spacing, an alias, or a canonical-map variant — is refused instead of becoming a twin."""
    from helpers.branch_sync import find_branch_master
    upper_name = (name or "").strip().upper()
    branch_id_upper = (branch_id or "").strip().upper() or upper_name
    if not upper_name:
        raise HTTPException(status_code=400, detail="Branch name is required")
    for probe in (upper_name, branch_id_upper):
        twin = await find_branch_master(probe)
        if twin:
            tmeta = twin.get("metadata") or {}
            state = "inactive" if tmeta.get("is_active") is False else "active"
            raise HTTPException(status_code=400, detail=(
                f"'{probe}' is the same store as {twin.get('value')} ({state}). "
                + ("Re-activate it in Branch Management instead of adding a second one." if state == "inactive"
                   else "Edit that store (or add this spelling as one of its aliases) instead of adding a second one.")))

    doc = {
        "item_id": str(uuid.uuid4()),
        "master_type": "branch",
        "value": upper_name,
        "metadata": {
            "branch_id": branch_id_upper,
            "location": (location or "").strip().upper(),
            "city": "",
            "country": "",
            "manager_id": manager_id or "",
            "director_id": director_id or "",
            "aliases": _auto_aliases(upper_name, branch_id_upper, aliases),
            "is_active": True,
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.masters.insert_one(doc)
    _bump_branches_cache()
    doc.pop("_id", None)
    return _master_to_branch(doc)


def _auto_aliases(name: str, code: str, given: Optional[List[str]]) -> List[str]:
    """pt.445 — spellings a new store is likely to be typed as: without the 'AL ' prefix, without spaces/hyphens, the code."""
    out: List[str] = [str(a).strip().upper() for a in (given or []) if str(a).strip()]
    for cand in (re.sub(r"^AL[\s-]+", "", name), name.replace(" ", ""), name.replace(" ", "-"), code):
        c = (cand or "").strip().upper()
        if c and c != name and c not in out:
            out.append(c)
    return out


_SPELLING_TARGETS = [  # pt.445 — every place a branch name is stored as a scalar
    ("users", "branch_id"), ("users", "branch"), ("sales_invoices", "branch"), ("employee_sales_targets", "branch"),
    ("attendance", "branch"), ("attendance_logs", "branch"), ("walk_ins", "branch"), ("walk_in_live_entries", "branch"),
    ("rush_alerts", "branch"), ("scheme_incentives", "store_branch"), ("duty_rosters", "branch"), ("duty_roster_weekly_off", "branch"),
    ("duty_roster_history", "branch"), ("duty_roster_changes", "branch"), ("duty_roster_swaps", "branch"), ("branch_locations", "branch_name"),
    ("stock_daily_snapshots", "branch"), ("stock_scrap_snapshots", "branch"), ("stock_turn_inventory", "branch"), ("face_registrations", "branch"),
]
_SPELLING_ARRAY_TARGETS = [("users", "assigned_branches"), ("users", "portal_branches")]


@router.get("/branches/unmatched-spellings")
async def unmatched_spellings():
    """pt.445 — branch spellings on active staff records that do not resolve to an ACTIVE store in Branch Management."""
    from routes.sales_dashboard import normalize_branch as _nb
    masters = await db.masters.find({"master_type": "branch"}, {"_id": 0, "value": 1, "metadata.is_active": 1}).to_list(500)
    active = {(m.get("value") or "").strip().upper() for m in masters if (m.get("metadata") or {}).get("is_active") is not False}
    rows = await db.users.aggregate([
        {"$match": {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}, "branch_id": {"$nin": [None, ""]}}},
        {"$group": {"_id": "$branch_id", "n": {"$sum": 1}}},
    ]).to_list(200)
    out = []
    for r in rows:
        raw = str(r["_id"]).strip()
        canon = _nb(raw)
        if canon.upper() in active and canon.upper() == raw.upper():
            continue
        out.append({"spelling": raw, "staff": r["n"], "resolves_to": canon if canon.upper() in active else None})
    out.sort(key=lambda x: (-x["staff"], x["spelling"]))
    return {"spellings": out, "active_branches": sorted(active), "duplicates": await branch_duplicates()}


async def branch_duplicates() -> list:
    """pt.451 — pairs of masters that are really ONE store: same letters ignoring case/spacing/punctuation,
    one's name/code/alias equals the other's, or both canonicalise to the same name. The newer one is the
    'duplicate' (the one to merge away)."""
    from routes.sales_dashboard import normalize_branch as _nb

    def ak(s):
        return "".join(ch for ch in str(s or "").upper() if ch.isalnum())

    masters = await db.masters.find({"master_type": "branch"}, {"_id": 0}).to_list(500)
    masters.sort(key=lambda m: str(m.get("created_at") or ""))
    seen: list = []
    dups = []
    for m in masters:
        meta = m.get("metadata") or {}
        keys = {ak(m.get("value")), ak(meta.get("branch_id")), ak(_nb(m.get("value") or ""))} | {ak(a) for a in (meta.get("aliases") or [])}
        keys.discard("")
        hit = next((s for s in seen if s["keys"] & keys), None)
        if hit:
            dups.append({"branch_id": str(meta.get("branch_id") or "").upper(), "name": str(m.get("value") or "").upper(),
                         "is_active": meta.get("is_active") is not False,
                         "same_as": hit["name"], "same_as_branch_id": hit["branch_id"], "same_as_active": hit["active"]})
            continue
        seen.append({"keys": keys, "name": str(m.get("value") or "").upper(), "branch_id": str(meta.get("branch_id") or "").upper(),
                     "active": meta.get("is_active") is not False})
    return dups


class MergeIn(BaseModel):
    into: str
    commit: bool = True


@router.post("/branches/{branch_id}/merge")
async def merge_branch(branch_id: str, body: MergeIn):
    """pt.451 — fold a duplicate store INTO another one everywhere: every record carrying the duplicate's
    name / code / aliases is rewritten to the target's name, those spellings become aliases of the target
    (so future uploads fold too), the target is re-activated if needed, the duplicate master is removed and
    kept in `branch_trash`. Dry-run with commit=false."""
    from helpers.branch_sync import find_branch_master, sync_branches_from_masters
    src = await find_branch_master(branch_id)
    dst = await find_branch_master(body.into)
    if not src or not dst:
        raise HTTPException(404, "Branch not found")
    if src["item_id"] == dst["item_id"]:
        raise HTTPException(400, "Pick a different store to merge into")
    smeta, dmeta = src.get("metadata") or {}, dst.get("metadata") or {}
    target = str(dst.get("value") or "").strip().upper()
    spellings = {str(src.get("value") or "").strip().upper(), str(smeta.get("branch_id") or "").strip().upper()}
    spellings |= {str(a).strip().upper() for a in (smeta.get("aliases") or [])}
    spellings.discard("")
    spellings.discard(target)
    changes: dict = {}
    for sp in sorted(spellings):
        rx = {"$regex": f"^{re.escape(sp)}$", "$options": "i"}
        for col, field in _SPELLING_TARGETS:
            try:
                n = await db[col].count_documents({field: rx})
            except Exception:  # noqa: BLE001
                continue
            if not n:
                continue
            if body.commit:
                await db[col].update_many({field: rx}, {"$set": {field: target}})
            changes[f"{col}.{field}"] = changes.get(f"{col}.{field}", 0) + n
        for col, field in _SPELLING_ARRAY_TARGETS:
            n = await db[col].count_documents({field: rx})
            if not n:
                continue
            if body.commit:
                async for u in db[col].find({field: rx}, {"_id": 1, field: 1}):
                    arr = [target if str(x).strip().upper() == sp else x for x in (u.get(field) or [])]
                    await db[col].update_one({"_id": u["_id"]}, {"$set": {field: list(dict.fromkeys(arr))}})
            changes[f"{col}.{field}"] = changes.get(f"{col}.{field}", 0) + n
    if body.commit:
        aliases = [str(a).strip().upper() for a in (dmeta.get("aliases") or [])]
        for sp in sorted(spellings):
            if sp not in aliases:
                aliases.append(sp)
        upd = {"metadata.aliases": aliases, "metadata.is_active": True}
        for k in ("manager_id", "director_id"):
            if not dmeta.get(k) and smeta.get(k):
                upd[f"metadata.{k}"] = smeta.get(k)
        await db.masters.update_one({"item_id": dst["item_id"]}, {"$set": upd})
        src_doc = dict(src)
        src_doc.pop("_id", None)
        await db.branch_trash.insert_one({"doc": src_doc, "merged_into": target, "changes": changes,
                                          "at": datetime.now(timezone.utc).isoformat()})
        await db.masters.delete_one({"item_id": src["item_id"]})
        from routes.sales_dashboard import refresh_branch_aliases
        await refresh_branch_aliases()
        _bump_branches_cache()
        try:
            await sync_branches_from_masters()
            from routes.users import _bump_users_cache
            _bump_users_cache()
        except Exception:  # noqa: BLE001
            pass
    return {"merged": str(src.get("value") or "").upper(), "into": target, "spellings": sorted(spellings),
            "committed": body.commit, "rows": sum(changes.values()), "changes": changes,
            "reactivated": body.commit and dmeta.get("is_active") is False}


class AbsorbIn(BaseModel):
    spelling: str
    commit: bool = True


@router.post("/branches/{branch_id}/absorb-spelling")
async def absorb_spelling(branch_id: str, body: AbsorbIn):
    """pt.445 — fold one stray spelling (e.g. staff typed as 'QUOZ') into this store everywhere: rewrite every record that
    carries it, remember it as an alias so future uploads fold too, and refresh the caches. Dry-run with commit=false."""
    canon_key = "".join(ch for ch in (branch_id or "").upper() if ch.isalnum())
    master = None
    for b in await db.masters.find({"master_type": "branch"}, {"_id": 0}).to_list(500):
        meta = b.get("metadata") or {}
        if canon_key in ("".join(ch for ch in str(meta.get("branch_id", "")).upper() if ch.isalnum()), "".join(ch for ch in str(b.get("value", "")).upper() if ch.isalnum())):
            master = b
            break
    if not master:
        raise HTTPException(404, "Branch not found")
    canonical = (master.get("value") or "").strip().upper()
    spelling = (body.spelling or "").strip()
    if not spelling or spelling.upper() == canonical:
        raise HTTPException(400, "Give the other spelling (not the branch's own name)")
    other = await db.masters.find_one({"master_type": "branch", "value": spelling.upper(), "item_id": {"$ne": master["item_id"]}})
    if other:
        raise HTTPException(400, f"'{spelling.upper()}' is another branch — use Merge on its card to fold it into this store")
    rx = {"$regex": f"^{re.escape(spelling)}$", "$options": "i"}
    changes: dict = {}
    for col, field in _SPELLING_TARGETS:
        try:
            n = await db[col].count_documents({field: rx})
        except Exception:  # noqa: BLE001
            continue
        if not n:
            continue
        if body.commit:
            await db[col].update_many({field: rx}, {"$set": {field: canonical}})
        changes[f"{col}.{field}"] = n
    for col, field in _SPELLING_ARRAY_TARGETS:
        n = await db[col].count_documents({field: rx})
        if not n:
            continue
        if body.commit:
            async for u in db[col].find({field: rx}, {"_id": 1, field: 1}):
                arr = [canonical if str(x).strip().upper() == spelling.upper() else x for x in (u.get(field) or [])]
                await db[col].update_one({"_id": u["_id"]}, {"$set": {field: list(dict.fromkeys(arr))}})
        changes[f"{col}.{field}"] = n
    if body.commit:
        aliases = [str(a).strip().upper() for a in ((master.get("metadata") or {}).get("aliases") or [])]
        if spelling.upper() not in aliases:
            aliases.append(spelling.upper())
        await db.masters.update_one({"item_id": master["item_id"]}, {"$set": {"metadata.aliases": aliases}})
        from routes.sales_dashboard import refresh_branch_aliases
        await refresh_branch_aliases()
        _bump_branches_cache()
        try:
            from routes.users import _bump_users_cache
            _bump_users_cache()
        except Exception:  # noqa: BLE001
            pass
    return {"branch": canonical, "spelling": spelling.upper(), "committed": body.commit, "rows": sum(changes.values()), "changes": changes}


@router.put("/branches/{branch_id}")
async def update_branch(branch_id: str, update_data: Dict, cascade: bool = True):
    """Update a branch master record. When `manager_id` or `director_id`
    is supplied, the new value is cascaded to every active staff member
    whose `branch_id` matches — so admins do not need to also run Bulk
    Branch Assignment for the routine "I set the branch approvers"
    flow. Pass `?cascade=false` to skip the cascade.
    """
    # v213.68 — Tolerate any case/whitespace/alias spelling for the URL
    # branch_id ("KARAMA" / "AL Karama" / "al-karama" all find the same
    # masters doc).
    canon_key = "".join(ch for ch in (branch_id or "").upper() if ch.isalnum())
    existing = await db.masters.find_one({"master_type": "branch", "metadata.branch_id": branch_id})
    if not existing:
        all_branches = await db.masters.find({"master_type": "branch"}, {"_id": 0}).to_list(200)
        for b in all_branches:
            meta = b.get("metadata") or {}
            stored = meta.get("branch_id", "")
            stored_canon = "".join(ch for ch in str(stored).upper() if ch.isalnum())
            value_canon = "".join(ch for ch in str(b.get("value", "")).upper() if ch.isalnum())
            if stored_canon == canon_key or value_canon == canon_key:
                existing = b
                break
    if not existing:
        raise HTTPException(status_code=404, detail="Branch not found")

    old_code = (existing.get("metadata") or {}).get("branch_id", "") or ""

    set_fields = {}
    if "name" in update_data and update_data["name"]:
        set_fields["value"] = update_data["name"].strip().upper()
    if "location" in update_data:
        set_fields["metadata.location"] = (update_data["location"] or "").strip().upper()
    if "manager_id" in update_data:
        set_fields["metadata.manager_id"] = update_data["manager_id"] or ""
    if "director_id" in update_data:
        set_fields["metadata.director_id"] = update_data["director_id"] or ""
    if "is_active" in update_data:
        set_fields["metadata.is_active"] = update_data["is_active"]
    if "phone" in update_data:  # pt.490
        set_fields["metadata.phone"] = re.sub(r"[^\d+ ]", "", str(update_data["phone"] or "")).strip()[:20]
    if "aliases" in update_data:
        set_fields["metadata.aliases"] = [str(a).strip().upper() for a in (update_data["aliases"] or []) if str(a).strip()]

    # v213.137 — Allow renaming the internal Branch CODE (metadata.branch_id).
    # The code (e.g. the legacy "BR005") is a separate concept from the
    # display Name (value). Renaming it is unique-checked and cascaded to any
    # collection that stores the OLD code in a branch field.
    new_code = None
    if "branch_id" in update_data and update_data["branch_id"] is not None:
        candidate = str(update_data["branch_id"]).strip().upper()
        if candidate and candidate != old_code:
            clash = await db.masters.find_one({
                "master_type": "branch",
                "item_id": {"$ne": existing["item_id"]},
                "metadata.branch_id": candidate,
            })
            if clash:
                raise HTTPException(
                    status_code=400,
                    detail=f"Branch code '{candidate}' is already used by another branch",
                )
            set_fields["metadata.branch_id"] = candidate
            new_code = candidate

    if set_fields:
        await db.masters.update_one({"item_id": existing["item_id"]}, {"$set": set_fields})

    # Cascade a CODE rename to every collection that references the old code.
    code_cascade = {}
    if new_code and old_code:
        scalar_targets = [
            ("users", "branch_id"),
            ("users", "branch"),
            ("sales_invoices", "branch"),
            ("employee_sales_targets", "branch"),
            ("attendance_logs", "branch"),
            ("walk_ins", "branch"),
            ("walk_in_live_entries", "branch"),
            ("rush_alerts", "branch"),
            ("scheme_incentives", "store_branch"),
        ]
        for col_name, field in scalar_targets:
            try:
                r = await db[col_name].update_many(
                    {field: old_code}, {"$set": {field: new_code}}
                )
                if r.modified_count:
                    code_cascade[f"{col_name}.{field}"] = r.modified_count
            except Exception:
                pass
        # users.assigned_branches is an array of branch names/codes.
        try:
            r = await db.users.update_many(
                {"assigned_branches": old_code},
                {"$set": {"assigned_branches.$[el]": new_code}},
                array_filters=[{"el": old_code}],
            )
            if r.modified_count:
                code_cascade["users.assigned_branches"] = r.modified_count
        except Exception:
            pass

    # v213.70 — Invalidate the inactive-branch cache so the new is_active
    # flip takes effect on the very next dashboard read (instead of waiting
    # up to 60 s for the TTL to expire).
    try:
        from routes.sales_dashboard import _INACTIVE_CACHE
        _INACTIVE_CACHE["expires"] = 0.0
    except Exception:
        pass

    # v213.68 — Cascade Manager/Director assignments to all active staff
    # of this branch. This is what users expect when they fill the Branch
    # Management approver fields: "I set Sunil Kumar as Barsha manager,
    # therefore every Barsha staff should report to Sunil Kumar."
    cascade_summary = {"director_modified": 0, "manager_modified": 0, "skipped_senior": 0}
    if cascade and ("manager_id" in update_data or "director_id" in update_data):
        SENIOR_ROLES = {
            "director", "cluster_director", "zonal_director",
            "coo", "md", "chairman", "hr", "superadmin", "hod",
        }
        # Build the full set of branch_id variants this branch is known by
        # so the cascade catches every active staff member regardless of
        # legacy spelling stored on their user document.
        existing_meta = existing.get("metadata") or {}
        stored_branch_id = existing_meta.get("branch_id", "")
        canonical_value = existing.get("value", "")
        branch_aliases = {branch_id, stored_branch_id, canonical_value}
        branch_aliases.discard("")

        from routes.sales_dashboard import BRANCH_CANONICAL_MAP
        target_canon_key = "".join(ch for ch in canonical_value.upper() if ch.isalnum())
        for alias, target in BRANCH_CANONICAL_MAP.items():
            if "".join(ch for ch in target.upper() if ch.isalnum()) == target_canon_key:
                branch_aliases.add(alias)
                branch_aliases.add(alias.title())

        staff_query = {
            "$and": [
                {"$or": [
                    {"branch_id": {"$in": list(branch_aliases)}},
                    {"branch": {"$in": list(branch_aliases)}},
                ]},
                {"$or": [
                    {"status": {"$exists": False}},
                    {"status": {"$ne": "inactive"}},
                ]},
                {"role": {"$nin": list(SENIOR_ROLES)}},
            ]
        }

        now_iso = datetime.now(timezone.utc).isoformat()

        if "manager_id" in update_data:
            new_mgr = (update_data.get("manager_id") or "").strip()
            if new_mgr:
                # Don't make someone their own manager.
                self_excluded = {**staff_query, "employee_id": {"$ne": new_mgr}}
                r = await db.users.update_many(
                    self_excluded,
                    {"$set": {"manager_id": new_mgr, "updated_at": now_iso}},
                )
                cascade_summary["manager_modified"] = r.modified_count

        if "director_id" in update_data:
            new_dir = (update_data.get("director_id") or "").strip()
            if new_dir:
                self_excluded = {**staff_query, "employee_id": {"$ne": new_dir}}
                r = await db.users.update_many(
                    self_excluded,
                    {"$set": {"director_id": new_dir, "updated_at": now_iso}},
                )
                cascade_summary["director_modified"] = r.modified_count

    updated = await db.masters.find_one({"item_id": existing["item_id"]}, {"_id": 0})
    out = _master_to_branch(updated)
    _bump_branches_cache()
    # An update can rename the branch code / cascade manager+director onto staff,
    # so the /users list may have changed too.
    try:
        from routes.users import _bump_users_cache
        _bump_users_cache()
    except Exception:
        pass
    if cascade:
        out["cascade"] = cascade_summary
    if new_code:
        out["code_renamed_from"] = old_code
        out["code_cascade"] = code_cascade
    return out


@router.delete("/branches/{branch_id}")
async def delete_branch(branch_id: str):
    result = await db.masters.delete_one({"master_type": "branch", "metadata.branch_id": branch_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Branch not found")
    _bump_branches_cache()
    return {"message": "Branch deleted successfully"}


@router.post("/branches/relearn-aliases")
async def relearn_branch_aliases():
    """pt.213 — rebuild the dynamic branch-alias maps from the master + learned
    store, and return the effective maps (verification / self-heal trigger)."""
    from routes.sales_dashboard import refresh_branch_aliases, _DYN_BRANCH_ALIASES
    counts = await refresh_branch_aliases()
    return {
        "counts": counts,
        "learned": _DYN_BRANCH_ALIASES.get("learned", {}),
        "active_alnum": _DYN_BRANCH_ALIASES.get("alnum", {}),
    }


# v213.68 — Canonical-branch-name migration.
#
# The PROD DB accumulated multiple spellings of the same branch across the
# years ("Al Barsha", "ALBARSHA", "Al-Karama", "MUSSAFAH ", etc.). Even with
# the v213.67 robust matcher in front of every read query, the underlying
# data is still messy — which inflates aggregations, prevents simple SQL
# joins, and makes "Top branches" reports unreliable.
#
# This endpoint scans every collection that stores a branch name and
# rewrites every non-canonical value to its canonical form:
#
#   BARSHA, HAMDAN, KARAMA, MUSAFFAH, HO, MEENA BAZAR, SAFARI MALL-SHARJAH
#
# Use `?commit=false` (default) to preview what would change; pass
# `?commit=true` to apply the rewrite.

# Branches we KEEP as-is — they're either canonical already or we want to
# leave them untouched (e.g. third-party stores).
_KEEP_CANONICAL = {"BARSHA", "HAMDAN", "KARAMA", "MUSAFFAH", "HO", "MEENA BAZAR", "SAFARI MALL"}


def _canon_branch(raw: str) -> str:
    """Best-effort canonicalisation of a stored branch string."""
    from routes.sales_dashboard import BRANCH_CANONICAL_MAP

    s = (raw or "").strip().upper()
    if not s:
        return s
    # Direct alias hit ("AL BARSHA" -> "BARSHA").
    if s in BRANCH_CANONICAL_MAP:
        return BRANCH_CANONICAL_MAP[s]
    # Strip non-alphanumerics + match against canonical buckets.
    canon_key = "".join(ch for ch in s if ch.isalnum())
    for alias, target in BRANCH_CANONICAL_MAP.items():
        if "".join(ch for ch in alias if ch.isalnum()) == canon_key:
            return target
    # "ALKARAMA" (no space) -> strip leading AL -> KARAMA
    if canon_key.startswith("AL") and len(canon_key) > 2:
        stripped = canon_key[2:]
        if stripped in _KEEP_CANONICAL:
            return stripped
    # Already canonical?
    if s in _KEEP_CANONICAL:
        return s
    if canon_key in {"".join(ch for ch in c if ch.isalnum()) for c in _KEEP_CANONICAL}:
        # e.g. "MEENABAZAR" matches "MEENA BAZAR"
        for c in _KEEP_CANONICAL:
            if "".join(ch for ch in c if ch.isalnum()) == canon_key:
                return c
    # Unknown branch — leave the original value untouched.
    return s


@router.post("/branches/canonicalize-migration")
async def canonicalize_branch_names(commit: bool = False):
    """Scan every collection that stores a branch name and rewrite all
    non-canonical spellings to the canonical form. Dry-run by default."""
    targets = [
        # (collection, field-name, optional-extra-match)
        ("sales_invoices", "branch", None),
        ("scheme_incentives", "store_branch", None),
        ("users", "branch_id", None),
        ("users", "branch", None),
        ("employee_sales_targets", "branch", None),
        # v213.69 — Actually target the branches collection too. The
        # earlier version filtered on master_type=department by mistake,
        # so the leftover "Al Barsha" / "AL Karama" labels remained in
        # the Branch Management subtitle line. Cover both the canonical
        # value (display title) and the legacy metadata.branch_id (subtitle).
        ("masters", "value", {"master_type": "branch"}),
        ("masters", "metadata.branch_id", {"master_type": "branch"}),
        ("attendance_logs", "branch", None),
    ]

    per_collection_summary: list = []
    total_would_change = 0
    total_committed = 0

    for collection_name, field, extra_match in targets:
        col = db[collection_name]
        try:
            distinct_values = await col.distinct(field, extra_match or {})
        except Exception:
            distinct_values = []

        per_value_plan: dict = {}
        for v in distinct_values:
            if not isinstance(v, str) or not v:
                continue
            canon = _canon_branch(v)
            if canon != v:
                # Count how many rows would be touched in this collection.
                count_q = {**(extra_match or {}), field: v}
                count = await col.count_documents(count_q)
                per_value_plan[v] = {"to": canon, "rows": count}
                total_would_change += count

        # Apply (when commit=true)
        if commit and per_value_plan:
            for original, plan in per_value_plan.items():
                update_q = {**(extra_match or {}), field: original}
                r = await col.update_many(update_q, {"$set": {field: plan["to"]}})
                plan["modified"] = r.modified_count
                total_committed += r.modified_count

        per_collection_summary.append({
            "collection": collection_name,
            "field": field,
            "non_canonical_values_found": len(per_value_plan),
            "rewrite_plan": per_value_plan,
        })

    return {
        "committed": commit,
        "total_rows_would_change": total_would_change,
        "total_rows_committed": total_committed,
        "details": per_collection_summary,
    }


HEAD_OFFICE_BRANCH_ID = "HEADOFFICE"
RETAIL_DEPARTMENT_NAME = "Retail Sales"
