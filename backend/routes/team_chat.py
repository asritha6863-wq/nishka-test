"""pt.606 — Nishka Chat: company chat inside Nishka One (no phone numbers shared, nothing on WhatsApp).
Kinds: one-to-one (dm) · groups people create · automatic store & department groups (members follow the staff records) ·
announcement channels (HR / admins create; only posters write, everyone reads, read counts). Messages: text + emoji, replies,
read ticks, photos / documents / voice notes (Emergent Object Storage), a shared ticket / PO / customer card, 'Important'.
Told by phone notification + one app bell per chat — never WhatsApp. Owner switches (Super Admin / 007): who creates groups,
who can read chats besides the members (by kind · fully private · 007 with a logged reason · Super Admin & 007 read all)."""
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pymongo import ReturnDocument, UpdateOne
from pymongo.errors import DuplicateKeyError

from database import db
from helpers import object_storage
from helpers.module_gate import gate
from helpers.org import ROLE_RANK
from helpers.session_auth import current_actor
from routes.message_log import can_open as hr_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"], dependencies=[Depends(gate("chat", "Team Chat"))])   # pt.628 — Permission Center line 'Team Chat'
ROOMS, MSGS, READS, FILES, REVIEWS, SCHED = "chat_rooms", "chat_messages", "chat_reads", "chat_files", "chat_reviews", "chat_scheduled"
REMIND_EVERY = timedelta(hours=1)   # pt.611 — one reminder per @all / Important message per hour (owner's choice; was 30 minutes)
NUDGE_GAP = timedelta(hours=1)      # pt.611 — automatic nudges that repeat go an hour apart
REPEATS = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}   # pt.611 — UAE has no summer time, so a fixed step keeps the clock time
SETTING_KEY = "team_chat"
DEFAULTS = {"group_creators": "anyone", "access": "management_all"}
CREATORS = {"anyone": "Anyone", "managers": "Managers, HR and admins", "hr_admin": "Only HR and admins"}
ACCESS = {"by_kind": "Depends on the kind of chat", "private": "Every chat fully private", "review_reason": "007 can review any chat with a reason",
          "management_all": "Super Admin and 007 can read every chat"}
MANAGER_ROLES = {"manager", "director", "zonal_director", "coo", "md", "chairman", "superadmin", "hr"}
FILE_TYPES = {"image/jpeg": ("image", "jpg"), "image/png": ("image", "png"), "image/webp": ("image", "webp"), "image/heic": ("image", "heic"),
              "application/pdf": ("doc", "pdf"), "application/msword": ("doc", "doc"), "text/plain": ("doc", "txt"), "text/csv": ("doc", "csv"),
              "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ("doc", "docx"),
              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ("doc", "xlsx"), "application/vnd.ms-excel": ("doc", "xls"),
              "audio/webm": ("voice", "webm"), "audio/mp4": ("voice", "m4a"), "audio/m4a": ("voice", "m4a"), "audio/x-m4a": ("voice", "m4a"),
              "audio/aac": ("voice", "aac"), "audio/mpeg": ("voice", "mp3"), "audio/3gpp": ("voice", "3gp"), "audio/ogg": ("voice", "ogg"), "audio/wav": ("voice", "wav")}
MAX_FILE = 10 * 1024 * 1024
REVIEW_HOURS = 24
SHARE_KINDS = {"ticket", "po", "customer"}
_ACTIVE = {"is_active": {"$ne": False}, "is_test_account": {"$ne": True}}
_sync_at = {"t": datetime.min.replace(tzinfo=timezone.utc)}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso() -> str:
    return _now().isoformat()


def _me(request: Request) -> dict:
    a = dict(current_actor(request) or {})
    if not a.get("employee_id"):
        raise HTTPException(status_code=401, detail="Please sign in to continue")
    a["employee_id"] = str(a["employee_id"])
    return a


def _is_sa(a: dict) -> bool:
    return a.get("employee_id") == "007" or str(a.get("role") or "").lower() == "superadmin"


async def get_settings() -> dict:
    doc = await db.app_settings.find_one({"key": SETTING_KEY}, {"_id": 0}) or {}
    return {**DEFAULTS, **{k: doc[k] for k in DEFAULTS if doc.get(k)}}


def _clean(d: Optional[dict]) -> dict:
    d = dict(d or {})
    d.pop("_id", None)
    return d


async def _people(ids) -> dict:
    """pt.608 — chat shows a colleague's name and employee ID, nothing else from the staff record."""
    return {u["employee_id"]: u async for u in db.users.find({"employee_id": {"$in": list(ids)}}, {"_id": 0, "employee_id": 1, "name": 1})}


def _review_allowed(room: dict, access: str) -> bool:
    return access == "review_reason" or (access == "by_kind" and room["kind"] in ("group", "auto"))


async def _active_review(room_id: str, eid: str) -> Optional[dict]:
    return await db[REVIEWS].find_one({"room_id": room_id, "by": eid, "until": {"$gt": _iso()}}, {"_id": 0})


async def room_access(a: dict, room_id: str) -> tuple:
    """(room, mode) — mode member / management / review; anyone else is refused."""
    room = await db[ROOMS].find_one({"room_id": room_id}, {"_id": 0})
    if not room:
        raise HTTPException(status_code=404, detail="Chat not found")
    if a["employee_id"] in (room.get("members") or []):
        return room, "member"
    access = (await get_settings())["access"]
    if _is_sa(a) and (access == "management_all" or (access == "by_kind" and room["kind"] == "channel")):
        return room, "management"
    if a["employee_id"] == "007" and _review_allowed(room, access) and await _active_review(room_id, a["employee_id"]):
        return room, "review"
    raise HTTPException(status_code=403, detail="This chat is private")


def can_post(room: dict, eid: str) -> bool:
    if eid not in (room.get("members") or []):
        return False
    return room["kind"] != "channel" or eid in (room.get("posters") or [])


def _is_room_admin(room: dict, a: dict) -> bool:
    if room["kind"] == "group":
        return a["employee_id"] in (room.get("admins") or [])
    if room["kind"] == "channel":
        return a["employee_id"] in (room.get("posters") or []) or hr_admin(a)
    return False


def _is_lead(room: dict, a: dict) -> bool:
    """pt.609 — who may use @all and pin: group admins, channel posters; in store / department groups managers, directors, management, HR and admins."""
    if room["kind"] == "auto":
        return hr_admin(a) or ROLE_RANK.get(str(a.get("role") or "").lower(), 0) >= ROLE_RANK["manager"]
    return room["kind"] != "dm" and _is_room_admin(room, a)


async def _may_create_group(a: dict) -> bool:
    rule = (await get_settings())["group_creators"]
    if rule == "anyone" or hr_admin(a):
        return True
    return rule == "managers" and str(a.get("role") or "").lower() in MANAGER_ROLES


# ───────────────────────── automatic store & department groups, channel audiences ─────────────────────────
async def _audience_ids(aud: dict) -> list:
    q = dict(_ACTIVE)
    if not aud.get("all"):
        ors = ([{"branch_id": {"$in": aud.get("stores") or []}}] if aud.get("stores") else []) + ([{"department": {"$in": aud.get("departments") or []}}] if aud.get("departments") else [])
        if not ors:
            return []
        q["$or"] = ors
    return sorted({str(u["employee_id"]) async for u in db.users.find(q, {"_id": 0, "employee_id": 1})})


async def sync_auto_groups(force: bool = False) -> dict:
    """Store groups (every active branch + head office) and department groups follow the staff records; channel audiences too."""
    if not force and _now() - _sync_at["t"] < timedelta(minutes=10):
        return {"skipped": True}
    _sync_at["t"] = _now()
    by_store, by_dept = {}, {}
    async for u in db.users.find(_ACTIVE, {"_id": 0, "employee_id": 1, "branch_id": 1, "department": 1}):
        if u.get("branch_id"):
            by_store.setdefault(str(u["branch_id"]).upper(), []).append(str(u["employee_id"]))
        if u.get("department"):
            by_dept.setdefault(str(u["department"]).strip().upper(), []).append(str(u["employee_id"]))
    live = {str(b["branch_id"]).upper() async for b in db.branches.find({"status": {"$ne": "inactive"}}, {"_id": 0, "branch_id": 1})} | {"HO"}
    want = {f"store:{s}": ("Head office team" if s == "HO" else f"{s.title()} store team", ids) for s, ids in by_store.items() if s in live and len(ids) > 1}
    want |= {f"dept:{d}": (f"{d.title()} team", ids) for d, ids in by_dept.items() if len(ids) > 1}
    ops = [UpdateOne({"auto_key": k}, {"$set": {"members": sorted(set(ids)), "name": name, "updated_at": _iso(), "archived": False},
                                       "$setOnInsert": {"room_id": str(uuid.uuid4()), "kind": "auto", "auto_key": k, "created_at": _iso(), "created_by": "system",
                                                        "last_message_at": _iso(), "last_message": None}}, upsert=True) for k, (name, ids) in want.items()]
    if ops:
        await db[ROOMS].bulk_write(ops, ordered=False)
    gone = await db[ROOMS].update_many({"kind": "auto", "auto_key": {"$nin": list(want)}, "archived": {"$ne": True}}, {"$set": {"archived": True, "members": []}})
    n = 0
    async for ch in db[ROOMS].find({"kind": "channel", "audience": {"$exists": True}}, {"_id": 0, "room_id": 1, "audience": 1, "extra_members": 1, "posters": 1}):
        ids = sorted(set(await _audience_ids(ch["audience"])) | set(ch.get("extra_members") or []) | set(ch.get("posters") or []))
        await db[ROOMS].update_one({"room_id": ch["room_id"]}, {"$set": {"members": ids}})
        n += 1
    return {"groups": len(want), "archived": gone.modified_count, "channels": n}


_indexed = {"done": False}


async def tick() -> None:
    if not _indexed["done"]:
        await db[ROOMS].create_index("room_id", unique=True)
        await db[ROOMS].create_index([("members", 1), ("last_message_at", -1)])
        await db[ROOMS].create_index("auto_key", sparse=True)
        await db[ROOMS].create_index("dm_key", sparse=True)
        await db[MSGS].create_index([("room_id", 1), ("created_at", -1)])
        await db[MSGS].create_index("message_id", unique=True)
        await db[MSGS].create_index([("mentions.employee_id", 1), ("created_at", -1)], sparse=True)
        await db[READS].create_index([("room_id", 1), ("employee_id", 1)], unique=True)
        await db[FILES].create_index("file_id", unique=True)
        await db[REVIEWS].create_index([("room_id", 1), ("by", 1), ("until", -1)])
        await db[SCHED].create_index("schedule_id", unique=True)
        await db[SCHED].create_index([("status", 1), ("send_at", 1)])
        await db[MSGS].create_index("auto_remind.next_at", sparse=True)
        await db["chat_templates"].create_index("template_id", unique=True)
        _indexed["done"] = True
    for job in (send_due_notices, send_auto_nudges):   # pt.610 notices written earlier · pt.611 the sender's automatic nudges
        try:
            await job()
        except Exception as e:  # noqa: BLE001
            logger.error("[chat] %s failed: %s", job.__name__, e)
    await sync_auto_groups()


# ───────────────────────── rooms ─────────────────────────
async def _unread(room_id: str, eid: str, since: Optional[str]) -> int:
    q = {"room_id": room_id, "sender_id": {"$ne": eid}, "system": {"$ne": True}}
    if since:
        q["created_at"] = {"$gt": since}
    return await db[MSGS].count_documents(q)


def _room_name(room: dict, me: str, names: dict) -> tuple:
    if room["kind"] == "dm":
        other = next((m for m in room["members"] if m != me), me)
        u = names.get(other) or {}
        return u.get("name") or other, f"#{other}", other
    sub = {"auto": "Automatic group", "group": f"{len(room.get('members') or [])} members", "channel": "Announcement channel"}[room["kind"]]
    return room.get("name") or "Group", sub, None


@router.get("/rooms")
async def my_rooms(request: Request):
    a = _me(request)
    await tick()
    me = a["employee_id"]
    rooms = [r async for r in db[ROOMS].find({"members": me, "archived": {"$ne": True}}, {"_id": 0}).sort("last_message_at", -1).limit(300)]
    reads = {r["room_id"]: r async for r in db[READS].find({"employee_id": me, "room_id": {"$in": [x["room_id"] for x in rooms]}}, {"_id": 0})}
    names = await _people({m for r in rooms if r["kind"] == "dm" for m in r["members"]})
    tagged = {d["_id"]: d["at"] async for d in db[MSGS].aggregate([{"$match": {"room_id": {"$in": [x["room_id"] for x in rooms]}, "$or": [{"mentions.employee_id": me}, {"mention_all": True, "sender_id": {"$ne": me}}]}},
                                                                    {"$group": {"_id": "$room_id", "at": {"$max": "$created_at"}}}])}
    out = []
    for r in rooms:
        rd = reads.get(r["room_id"]) or {}
        if r["kind"] == "dm" and not r.get("last_message"):
            continue
        name, sub, other = _room_name(r, me, names)
        out.append({"room_id": r["room_id"], "kind": r["kind"], "name": name, "subtitle": sub, "other_id": other, "members_count": len(r.get("members") or []),
                    "last_message": r.get("last_message"), "last_message_at": r.get("last_message_at"), "muted": bool(rd.get("muted")),
                    "unread": await _unread(r["room_id"], me, rd.get("last_read_at")), "can_post": can_post(r, me),
                    "mentioned": tagged.get(r["room_id"], "") > (rd.get("last_read_at") or "")})
    return {"rooms": out, "can_create_group": await _may_create_group(a), "can_create_channel": hr_admin(a),
            "can_admin": _is_sa(a), "can_review": me == "007"}


@router.get("/unread")
async def unread_total(request: Request):
    me = _me(request)["employee_id"]
    rooms = [r["room_id"] async for r in db[ROOMS].find({"members": me, "archived": {"$ne": True}}, {"_id": 0, "room_id": 1})]
    reads = {r["room_id"]: r async for r in db[READS].find({"employee_id": me, "room_id": {"$in": rooms}}, {"_id": 0})}
    counts = [await _unread(rid, me, (reads.get(rid) or {}).get("last_read_at")) for rid in rooms if not (reads.get(rid) or {}).get("muted")]
    return {"total": sum(counts), "chats": sum(1 for c in counts if c)}


@router.get("/people")
async def people(request: Request, q: str = ""):
    me = _me(request)["employee_id"]
    flt = {**_ACTIVE, "employee_id": {"$ne": me}}
    if (await db.users.find_one({"employee_id": me}, {"_id": 0, "is_test_account": 1}) or {}).get("is_test_account"):
        flt["is_test_account"] = True   # QA accounts only find QA colleagues — tests never message real staff
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [{"name": rx}, {"employee_id": rx}]   # pt.608 — found by name or ID only, so a search never reveals a store or a job title
    rows = [u async for u in db.users.find(flt, {"_id": 0, "employee_id": 1, "name": 1}).sort("name", 1).limit(40)]
    return {"people": rows}


@router.get("/audiences")
async def audiences(request: Request):
    _me(request)
    stores = sorted({str(u.get("branch_id")).upper() async for u in db.users.find(_ACTIVE, {"_id": 0, "branch_id": 1}) if u.get("branch_id")})
    depts = sorted({str(u.get("department")).strip().upper() async for u in db.users.find(_ACTIVE, {"_id": 0, "department": 1}) if u.get("department")})
    return {"stores": stores, "departments": depts}


class DmIn(BaseModel):
    colleague_id: str = Field(min_length=1, max_length=40)


@router.post("/rooms/dm")
async def open_dm(body: DmIn, request: Request):
    a = _me(request)
    other = body.colleague_id.strip()
    if other == a["employee_id"]:
        raise HTTPException(status_code=400, detail="Pick a colleague, not yourself")
    if not await db.users.find_one({"employee_id": other, "is_active": {"$ne": False}}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="This colleague is not active")
    key = "dm:" + ":".join(sorted([a["employee_id"], other]))
    await db[ROOMS].update_one({"dm_key": key}, {"$setOnInsert": {"room_id": str(uuid.uuid4()), "kind": "dm", "dm_key": key, "members": sorted([a["employee_id"], other]),
                                                                  "created_at": _iso(), "created_by": a["employee_id"], "last_message_at": _iso(), "last_message": None}}, upsert=True)
    return {"room_id": (await db[ROOMS].find_one({"dm_key": key}, {"_id": 0, "room_id": 1}))["room_id"]}


class GroupIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    member_ids: List[str] = Field(default_factory=list, max_length=255)
    description: str = Field(default="", max_length=300)


async def _valid_ids(ids) -> list:
    ids = [str(i).strip() for i in ids if str(i).strip()]
    return sorted({u["employee_id"] async for u in db.users.find({"employee_id": {"$in": ids}, "is_active": {"$ne": False}}, {"_id": 0, "employee_id": 1})})


async def _system(room_id: str, text: str) -> None:
    now = _iso()
    await db[MSGS].insert_one({"message_id": str(uuid.uuid4()), "room_id": room_id, "sender_id": "system", "sender_name": "Nishka One", "text": text, "system": True, "created_at": now})
    await db[ROOMS].update_one({"room_id": room_id}, {"$set": {"last_message_at": now, "last_message": {"text": text, "sender_name": "", "at": now, "system": True}}})


@router.post("/rooms/group")
async def create_group(body: GroupIn, request: Request):
    a = _me(request)
    if not await _may_create_group(a):
        raise HTTPException(status_code=403, detail="Only " + CREATORS[(await get_settings())["group_creators"]].lower() + " can create groups")
    members = sorted(set(await _valid_ids(body.member_ids)) | {a["employee_id"]})
    if len(members) < 2:
        raise HTTPException(status_code=400, detail="Add at least one colleague")
    rid = str(uuid.uuid4())
    await db[ROOMS].insert_one({"room_id": rid, "kind": "group", "name": body.name.strip(), "description": body.description.strip(), "members": members,
                                "admins": [a["employee_id"]], "created_by": a["employee_id"], "created_at": _iso(), "last_message_at": _iso(), "last_message": None})
    await _system(rid, f"{a.get('name') or a['employee_id']} created the group “{body.name.strip()}”")
    return {"room_id": rid}


class ChannelIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    description: str = Field(default="", max_length=300)
    everyone: bool = False
    stores: List[str] = Field(default_factory=list)
    departments: List[str] = Field(default_factory=list)
    member_ids: List[str] = Field(default_factory=list)
    poster_ids: List[str] = Field(default_factory=list)


@router.post("/rooms/channel")
async def create_channel(body: ChannelIn, request: Request):
    a = _me(request)
    if not hr_admin(a):
        raise HTTPException(status_code=403, detail="Only HR and admins can create announcement channels")
    aud = {"all": body.everyone, "stores": [s.upper() for s in body.stores], "departments": [d.upper() for d in body.departments]}
    posters = sorted(set(await _valid_ids(body.poster_ids)) | {a["employee_id"]})
    extra = await _valid_ids(body.member_ids)
    members = sorted(set(await _audience_ids(aud)) | set(extra) | set(posters))
    if len(members) < 2:
        raise HTTPException(status_code=400, detail="Choose who reads this channel")
    rid = str(uuid.uuid4())
    await db[ROOMS].insert_one({"room_id": rid, "kind": "channel", "name": body.name.strip(), "description": body.description.strip(), "audience": aud,
                                "extra_members": extra, "posters": posters, "members": members, "created_by": a["employee_id"], "created_at": _iso(),
                                "last_message_at": _iso(), "last_message": None})
    await _system(rid, f"{a.get('name') or a['employee_id']} created the announcement channel “{body.name.strip()}”")
    return {"room_id": rid}


@router.get("/rooms/{room_id}")
async def room_detail(room_id: str, request: Request):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    names = await _people(room.get("members") or [])
    rd = await db[READS].find_one({"room_id": room_id, "employee_id": a["employee_id"]}, {"_id": 0}) or {}
    name, sub, other = _room_name(room, a["employee_id"], names)
    members = [{"employee_id": m, "name": (names.get(m) or {}).get("name") or m, "admin": m in (room.get("admins") or []) or m in (room.get("posters") or [])}
               for m in room.get("members") or []]
    return {"room_id": room_id, "kind": room["kind"], "name": name, "subtitle": sub, "other_id": other, "description": room.get("description") or "",
            "members": sorted(members, key=lambda x: (not x["admin"], x["name"])), "mode": mode, "muted": bool(rd.get("muted")),
            "can_post": can_post(room, a["employee_id"]), "can_manage": _is_room_admin(room, a),
            "can_mention_all": mode == "member" and can_post(room, a["employee_id"]) and _is_lead(room, a), "can_pin": mode == "member" and _is_lead(room, a),
            "pinned": room.get("pinned"), "audience": room.get("audience"), "created_by": room.get("created_by")}


class RoomPatch(BaseModel):
    name: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=300)
    add_ids: List[str] = Field(default_factory=list)
    remove_ids: List[str] = Field(default_factory=list)
    admin_ids: List[str] = Field(default_factory=list)


@router.patch("/rooms/{room_id}")
async def update_room(room_id: str, body: RoomPatch, request: Request):
    a = _me(request)
    room, _ = await room_access(a, room_id)
    if room["kind"] in ("dm", "auto"):
        raise HTTPException(status_code=400, detail="Automatic groups follow the staff records — they can't be edited")
    if not _is_room_admin(room, a):
        raise HTTPException(status_code=403, detail="Only the group admins can change it")
    upd, notes = {}, []
    if body.name and body.name.strip() and body.name.strip() != room.get("name"):
        upd["name"] = body.name.strip()
        notes.append(f"renamed it “{upd['name']}”")
    if body.description is not None:
        upd["description"] = body.description.strip()
    add, rem = await _valid_ids(body.add_ids), [str(x) for x in body.remove_ids]
    key = "extra_members" if room["kind"] == "channel" else "members"
    cur = set(room.get(key) or [])
    new = (cur | set(add)) - set(rem)
    if new != cur:
        upd[key] = sorted(new)
        if room["kind"] == "group":
            upd["admins"] = sorted((set(room.get("admins") or []) | set(i for i in body.admin_ids if i in new)) & new) or sorted(new)[:1]
        names = await _people(set(add) | set(rem))
        if add:
            notes.append("added " + ", ".join((names.get(i) or {}).get("name") or i for i in add if i not in cur))
        if rem:
            notes.append("removed " + ", ".join((names.get(i) or {}).get("name") or i for i in rem if i in cur))
    elif body.admin_ids and room["kind"] == "group":
        upd["admins"] = sorted(set(room.get("admins") or []) | (set(body.admin_ids) & cur))
    if room["kind"] == "channel" and "extra_members" in upd:
        upd["members"] = sorted(set(await _audience_ids(room.get("audience") or {})) | set(upd["extra_members"]) | set(room.get("posters") or []))
    if upd:
        await db[ROOMS].update_one({"room_id": room_id}, {"$set": {**upd, "updated_at": _iso()}})
    for n in notes:
        await _system(room_id, f"{a.get('name') or a['employee_id']} {n}")
    return {"ok": True}


class MuteIn(BaseModel):
    muted: bool


@router.post("/rooms/{room_id}/mute")
async def mute(room_id: str, body: MuteIn, request: Request):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    if mode != "member":
        raise HTTPException(status_code=403, detail="Only members can mute a chat")
    await db[READS].update_one({"room_id": room_id, "employee_id": a["employee_id"]}, {"$set": {"muted": body.muted}}, upsert=True)
    return {"ok": True, "muted": body.muted}


@router.post("/rooms/{room_id}/leave")
async def leave(room_id: str, request: Request):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    if room["kind"] != "group" or mode != "member":
        raise HTTPException(status_code=400, detail="You can leave groups only — mute other chats instead")
    members = [m for m in room["members"] if m != a["employee_id"]]
    admins = [x for x in room.get("admins") or [] if x != a["employee_id"]] or members[:1]
    await db[ROOMS].update_one({"room_id": room_id}, {"$set": {"members": members, "admins": admins}})
    await _system(room_id, f"{a.get('name') or a['employee_id']} left")
    return {"ok": True}


# ───────────────────────── messages ─────────────────────────
async def _mark_read(room_id: str, eid: str) -> None:
    await db[READS].update_one({"room_id": room_id, "employee_id": eid}, {"$set": {"last_read_at": _iso()}}, upsert=True)
    await db.notifications.update_many({"recipient_employee_id": eid, "reference_type": "chat", "reference_id": room_id, "is_read": False}, {"$set": {"is_read": True}})


def _tracked(m: dict) -> bool:
    """pt.611 — @all and Important messages show who has seen them and can be reminded."""
    return bool(m.get("mention_all") or m.get("important")) and not m.get("deleted") and not m.get("system")


def _view(m: dict, me: str, reads: list, total: int) -> dict:
    m = _clean(m)
    if m.get("sender_id") == me and not m.get("system"):
        n = sum(1 for r in reads if r.get("employee_id") != me and (r.get("last_read_at") or "") >= m["created_at"])
        m["read_count"], m["read_total"] = n, total
    if _tracked(m):   # pt.610 / pt.611 — everyone in the chat sees how many have seen an @all or Important message
        m["seen_count"] = sum(1 for r in reads if r.get("employee_id") != m["sender_id"] and (r.get("last_read_at") or "") >= m["created_at"])
        m["seen_total"] = total
    return m


@router.get("/rooms/{room_id}/messages")
async def messages(room_id: str, request: Request, before: str = "", after: str = "", limit: int = 40):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    q = {"room_id": room_id}
    if before:
        q["created_at"] = {"$lt": before}
    elif after:
        q["created_at"] = {"$gt": after}
    rows = [m async for m in db[MSGS].find(q, {"_id": 0}).sort("created_at", 1 if after else -1).limit(max(1, min(limit, 100)))]
    rows = rows if after else rows[::-1]
    if mode == "member" and not before:
        await _mark_read(room_id, a["employee_id"])
    reads = [r async for r in db[READS].find({"room_id": room_id, "employee_id": {"$in": room.get("members") or []}}, {"_id": 0, "employee_id": 1, "last_read_at": 1})]
    total = max(len(room.get("members") or []) - 1, 0)
    return {"messages": [_view(m, a["employee_id"], reads, total) for m in rows], "mode": mode, "me": a["employee_id"], "has_more": len(rows) >= limit and not after,
            "pinned": room.get("pinned")}


class ShareIn(BaseModel):
    kind: str
    id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=160)
    subtitle: str = Field(default="", max_length=200)


class MessageIn(BaseModel):
    text: str = Field(default="", max_length=4000)
    reply_to: Optional[str] = None
    file_ids: List[str] = Field(default_factory=list, max_length=10)
    share: Optional[ShareIn] = None
    important: bool = False
    mention_ids: List[str] = Field(default_factory=list, max_length=50)
    mention_all: bool = False
    auto_remind_hours: int = Field(default=0, ge=0, le=24)   # pt.611 — 0 = no automatic nudge
    auto_remind_times: int = Field(default=1, ge=1, le=3)    # once, or up to 3 times an hour apart


def _preview(m: dict) -> str:
    if m.get("deleted"):
        return "This message was deleted"
    if m.get("text"):
        return m["text"][:140]
    kinds = [f.get("kind") for f in m.get("attachments") or []]
    if "voice" in kinds:
        return "🎤 Voice note"
    if "image" in kinds:
        return "📷 Photo"
    if "doc" in kinds:
        return "📄 Document"
    if m.get("share"):
        return f"🔗 {m['share']['title']}"
    return ""


def _bell(i: str, rid: str, kind: str, title: str, body: str) -> UpdateOne:
    """ONE unread app bell per person, chat and kind — updated, not stacked."""
    return UpdateOne({"recipient_employee_id": i, "reference_type": "chat", "reference_id": rid, "notification_type": kind, "is_read": False},
                     {"$set": {"title": title, "message": body, "created_at": datetime.utcnow()}, "$inc": {"count": 1}, "$setOnInsert": {"notification_id": str(uuid.uuid4())}}, upsert=True)


async def _ring(ids: list, rid: str, kind: str, title: str, body: str) -> int:
    """Bell + phone alert for these people (never WhatsApp)."""
    if not ids:
        return 0
    from helpers.push import kick_push
    await db.notifications.bulk_write([_bell(i, rid, kind, title, body) for i in ids], ordered=False)
    try:
        kick_push(ids, title, body, "chat", rid, kind)
    except Exception as e:  # noqa: BLE001
        logger.warning("[chat] push failed: %s", e)
    return len(ids)


async def notify(room: dict, msg: dict, sender: dict) -> int:
    """Phone notification + ONE app bell per chat (updated, not stacked) — never WhatsApp.
    pt.608 — someone mentioned gets their own 'mentioned you' bell + phone alert instead, even if they muted the chat."""
    rid = room["room_id"]
    muted = {r["employee_id"] async for r in db[READS].find({"room_id": rid, "muted": True}, {"_id": 0, "employee_id": 1})}
    tagged = [m["employee_id"] for m in msg.get("mentions") or []]
    if msg.get("mention_all"):   # pt.609 — @all rings everyone in the chat, muted or not
        tagged = [m for m in room.get("members") or [] if m != sender["employee_id"]]
    ids = [m for m in room.get("members") or [] if m != sender["employee_id"] and m not in muted and m not in tagged]
    if not (ids or tagged):
        return 0
    first = (sender.get("name") or sender["employee_id"]).split(" ")[0].title()
    title = {"dm": sender.get("name") or first, "channel": f"📢 {room.get('name')}"}.get(room["kind"], f"{first} · {room.get('name')}")
    called = f"{first} mentioned {'everyone' if msg.get('mention_all') else 'you'} in {room.get('name') or 'a chat'}"
    if msg.get("important"):
        title, called = "❗ Important · " + title, "❗ Important · " + called
    body = _preview(msg) or "New message"
    return await _ring(ids, rid, "chat_message", title, body) + await _ring(tagged, rid, "chat_mention", called, body)


async def _mentions(room: dict, sender_id: str, text: str, ids: List[str]) -> list:
    """Groups and channels only: the members picked from the @ list whose '@Name' is still in the text."""
    ids = [i for i in dict.fromkeys(str(x) for x in ids) if i in (room.get("members") or []) and i != sender_id]
    if room["kind"] == "dm" or not ids or "@" not in text:
        return []
    names, low = await _people(ids), text.lower()
    return [{"employee_id": i, "name": names[i]["name"]} for i in ids if (names.get(i) or {}).get("name") and "@" + names[i]["name"].lower() in low]


def _nudge(hours: int, times: int) -> dict:
    """pt.611 — the sender's automatic nudge: first after `hours`, then (if chosen) twice more an hour apart, only to those who have not seen it."""
    return {"hours": int(hours), "times": 3 if int(times) > 1 else 1, "sent": 0, "next_at": _stamp(_now() + timedelta(hours=int(hours)))}


async def _post_message(room: dict, a: dict, text: str, *, important: bool = False, mention_all: bool = False, mention_ids=(), files=(), share=None, reply=None, message_id: str = "",
                        nudge_hours: int = 0, nudge_times: int = 1) -> tuple:
    """Stores the message, moves the chat to the top and rings the members → (message, people told)."""
    now, rid = _iso(), room["room_id"]
    msg = {"message_id": message_id or str(uuid.uuid4()), "room_id": rid, "sender_id": a["employee_id"], "sender_name": a.get("name") or a["employee_id"], "text": text,
           "reply_to": reply, "attachments": [{k: f.get(k) for k in ("file_id", "kind", "name", "mime", "size")} for f in files],
           "share": share, "important": bool(important), "mentions": await _mentions(room, a["employee_id"], text, list(mention_ids)),
           "mention_all": bool(mention_all and _is_lead(room, a) and re.search(r"(^|\s)@all\b", text, re.I)), "created_at": now}
    if nudge_hours and _tracked(msg):
        msg["auto_remind"] = _nudge(nudge_hours, nudge_times)
    await db[MSGS].insert_one(dict(msg))
    await db[ROOMS].update_one({"room_id": rid}, {"$set": {"last_message_at": now, "last_message": {"text": _preview(msg), "sender_name": msg["sender_name"], "at": now, "important": msg["important"]}}})
    await _mark_read(rid, a["employee_id"])
    return msg, await notify(room, msg, a)


@router.post("/rooms/{room_id}/messages")
async def send(room_id: str, body: MessageIn, request: Request):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    if mode != "member" or not can_post(room, a["employee_id"]):
        raise HTTPException(status_code=403, detail="Only the channel's posters can write here" if room["kind"] == "channel" else "You are not in this chat")
    text = body.text.strip()
    files = [f async for f in db[FILES].find({"file_id": {"$in": body.file_ids}, "room_id": room_id, "uploaded_by": a["employee_id"]}, {"_id": 0})]
    if body.share and body.share.kind not in SHARE_KINDS:
        raise HTTPException(status_code=400, detail="Share a ticket, a PO or a customer")
    if not (text or files or body.share):
        raise HTTPException(status_code=400, detail="Write a message")
    reply = None
    if body.reply_to:
        r = await db[MSGS].find_one({"message_id": body.reply_to, "room_id": room_id}, {"_id": 0})
        if r:
            reply = {"message_id": r["message_id"], "sender_name": r.get("sender_name") or "", "text": _preview(r)}
    msg, told = await _post_message(room, a, text, important=body.important, mention_all=body.mention_all, mention_ids=body.mention_ids, files=files,
                                    share=body.share.model_dump() if body.share else None, reply=reply, nudge_hours=body.auto_remind_hours, nudge_times=body.auto_remind_times)
    total = max(len(room["members"]) - 1, 0)
    return {"message": {**_clean(msg), "read_count": 0, "read_total": total, **({"seen_count": 0, "seen_total": total} if _tracked(msg) else {})}, "told": told}


@router.post("/messages/{message_id}/delete")   # soft delete (POST — preview Safety Mode blocks DELETE)
async def delete_message(message_id: str, request: Request):
    a = _me(request)
    m = await db[MSGS].find_one({"message_id": message_id}, {"_id": 0})
    if not m or m.get("sender_id") != a["employee_id"]:
        raise HTTPException(status_code=403, detail="You can delete only your own messages")
    await db[MSGS].update_one({"message_id": message_id}, {"$set": {"deleted": True, "text": "", "attachments": [], "share": None, "mentions": [], "mention_all": False, "auto_remind": None, "deleted_at": _iso()}})
    await db[ROOMS].update_one({"room_id": m["room_id"], "pinned.message_id": message_id}, {"$set": {"pinned": None}})
    await db[FILES].update_many({"file_id": {"$in": [f["file_id"] for f in m.get("attachments") or []]}}, {"$set": {"deleted": True}})
    return {"ok": True}


class PinIn(BaseModel):
    pinned: bool = True
    alert: bool = False   # pt.610 — ring everyone in the chat about the pin


_PIN_WHO = {"group": "Only the group admins can pin a message", "channel": "Only the channel's posters can pin a message",
            "auto": "Only managers, directors, HR and admins can pin a message here", "dm": "Pinning is for groups and channels"}


@router.post("/messages/{message_id}/pin")
async def pin_message(message_id: str, body: PinIn, request: Request):
    """pt.609 — one pinned message per chat, shown at the top to everyone in it (a new pin replaces the old one)."""
    a = _me(request)
    m = await db[MSGS].find_one({"message_id": message_id}, {"_id": 0})
    if not m or m.get("system") or m.get("deleted"):
        raise HTTPException(status_code=404, detail="Message not found")
    room, mode = await room_access(a, m["room_id"])
    if mode != "member" or not _is_lead(room, a):
        raise HTTPException(status_code=403, detail=_PIN_WHO[room["kind"]])
    if not body.pinned:
        await db[ROOMS].update_one({"room_id": room["room_id"], "pinned.message_id": message_id}, {"$set": {"pinned": None}})
        return {"ok": True, "pinned": None}
    who = a.get("name") or a["employee_id"]
    pin = {"message_id": message_id, "text": (m.get("text") or _preview(m))[:600], "sender_name": m.get("sender_name") or "", "by": a["employee_id"], "by_name": who, "at": _iso()}
    await db[ROOMS].update_one({"room_id": room["room_id"]}, {"$set": {"pinned": pin}})
    await _system(room["room_id"], f"{who} pinned a message")
    told = 0
    if body.alert:   # the person pinning chose to ring everyone — muted or not, like @all
        first = who.split(" ")[0].title()
        told = await _ring([i for i in room.get("members") or [] if i != a["employee_id"]], room["room_id"], "chat_pin", f"📌 {first} pinned a message in {room.get('name') or 'a chat'}", pin["text"][:300])
    return {"ok": True, "pinned": pin, "told": told}


@router.get("/messages/{message_id}/info")
async def message_info(message_id: str, request: Request):
    a = _me(request)
    m = await db[MSGS].find_one({"message_id": message_id}, {"_id": 0})
    if not m:
        raise HTTPException(status_code=404, detail="Message not found")
    room, mode = await room_access(a, m["room_id"])
    reads = {r["employee_id"]: r.get("last_read_at") async for r in db[READS].find({"room_id": room["room_id"]}, {"_id": 0})}
    names = await _people(room.get("members") or [])
    rows = [{"employee_id": i, "name": (names.get(i) or {}).get("name") or i, "read_at": reads.get(i) if (reads.get(i) or "") >= m["created_at"] else None}
            for i in room.get("members") or [] if i != m.get("sender_id")]
    again = (datetime.fromisoformat(m["reminded_at"]) + REMIND_EVERY).isoformat() if m.get("reminded_at") else None
    mine = mode == "member" and m.get("sender_id") == a["employee_id"] and _tracked(m)
    ar = m.get("auto_remind") or {}
    return {"read": sorted([r for r in rows if r["read_at"]], key=lambda r: r["read_at"]), "not_read": [r for r in rows if not r["read_at"]],
            "mention_all": bool(m.get("mention_all")), "important": bool(m.get("important")), "tracked": _tracked(m),
            "can_remind": _may_remind(room, m, a, mode), "reminded_at": m.get("reminded_at"), "remind_again_at": again if again and again > _iso() else None,
            "can_nudge": mine, "auto_remind": {k: ar.get(k) for k in ("hours", "times", "sent", "next_at")} if mine and ar.get("next_at") and ar.get("sent", 0) < ar.get("times", 1) else None}


def _may_remind(room: dict, m: dict, a: dict, mode: str) -> bool:
    """pt.610 / pt.611 — the sender of an @all or Important message, or anyone who may use @all in that chat."""
    return mode == "member" and _tracked(m) and (m.get("sender_id") == a["employee_id"] or _is_lead(room, a))


def _not_reminded(now: datetime) -> list:
    return [{"reminded_at": {"$exists": False}}, {"reminded_at": None}, {"reminded_at": {"$lte": (now - REMIND_EVERY).isoformat()}}]


async def _unseen(room: dict, m: dict, skip: tuple) -> list:
    reads = {r["employee_id"]: r.get("last_read_at") or "" async for r in db[READS].find({"room_id": room["room_id"]}, {"_id": 0})}
    return [i for i in room.get("members") or [] if i not in skip and reads.get(i, "") < m["created_at"]]


async def _ring_unseen(room: dict, m: dict, ids: list) -> int:
    """Bell + phone alert (muted or not, never WhatsApp) for the people who have not seen the message."""
    first, body = (m.get("sender_name") or "").split(" ")[0].title(), _preview(m) or "Please read this message"
    if m.get("mention_all"):
        return await _ring(ids, room["room_id"], "chat_mention", f"⏰ Reminder · {first} mentioned everyone in {room.get('name') or 'a chat'}", body)
    where = f" in {room['name']}" if room["kind"] != "dm" and room.get("name") else ""
    return await _ring(ids, room["room_id"], "chat_reminder", f"⏰ Reminder · ❗ Important from {first}{where}", body)


@router.post("/messages/{message_id}/remind")
async def remind_unseen(message_id: str, request: Request):
    """pt.610 / pt.611 — rings only the people who have not seen an @all or Important message yet; one reminder per message per hour."""
    a = _me(request)
    m = await db[MSGS].find_one({"message_id": message_id}, {"_id": 0})
    if not m:
        raise HTTPException(status_code=404, detail="Message not found")
    room, mode = await room_access(a, m["room_id"])
    if not _may_remind(room, m, a, mode):
        raise HTTPException(status_code=403, detail="Only the sender of an @all or Important message or the chat's leaders can send a reminder")
    ids = await _unseen(room, m, (m["sender_id"], a["employee_id"]))
    if not ids:
        return {"ok": True, "reminded": 0}
    now = _now()
    got = await db[MSGS].update_one({"message_id": message_id, "$or": _not_reminded(now)}, {"$set": {"reminded_at": now.isoformat(), "reminded_by": a["employee_id"]}, "$inc": {"reminders": 1}})
    if not got.modified_count:
        raise HTTPException(status_code=429, detail="A reminder went out a short while ago — you can send the next one after one hour")
    return {"ok": True, "reminded": await _ring_unseen(room, m, ids), "reminded_at": now.isoformat()}


class NudgeIn(BaseModel):
    hours: int = Field(default=0, ge=0, le=24)   # 0 = stop the automatic nudge
    times: int = Field(default=1, ge=1, le=3)


@router.post("/messages/{message_id}/nudge")
async def set_nudge(message_id: str, body: NudgeIn, request: Request):
    """pt.611 — the sender switches the automatic nudge of an @all / Important message on, changes it or stops it."""
    a = _me(request)
    m = await db[MSGS].find_one({"message_id": message_id}, {"_id": 0})
    if not m:
        raise HTTPException(status_code=404, detail="Message not found")
    _, mode = await room_access(a, m["room_id"])
    if mode != "member" or m.get("sender_id") != a["employee_id"] or not _tracked(m):
        raise HTTPException(status_code=403, detail="Only the sender of an @all or Important message can set its automatic nudge")
    ar = _nudge(body.hours, body.times) if body.hours else None
    await db[MSGS].update_one({"message_id": message_id}, {"$set": {"auto_remind": ar}})
    return {"ok": True, "auto_remind": ar}


async def send_auto_nudges() -> int:
    """pt.611 — every due automatic nudge, each exactly once (atomic claim): rings whoever has still not seen the message; stops when all have
    seen it or the chosen number went out. Waits out the one-hour gap after a reminder somebody sent by hand."""
    rung = 0
    while True:
        now = _now()
        m = await db[MSGS].find_one_and_update(
            {"auto_remind.next_at": {"$lte": _stamp(now)}, "deleted": {"$ne": True}, "$expr": {"$lt": ["$auto_remind.sent", "$auto_remind.times"]}, "$or": _not_reminded(now)},
            {"$set": {"auto_remind.next_at": _stamp(now + NUDGE_GAP), "reminded_at": now.isoformat(), "reminded_by": "auto"}, "$inc": {"auto_remind.sent": 1}},
            projection={"_id": 0}, return_document=ReturnDocument.AFTER)
        if not m:
            return rung
        room = await db[ROOMS].find_one({"room_id": m["room_id"]}, {"_id": 0})
        ids = await _unseen(room, m, (m["sender_id"],)) if room and not room.get("archived") else []
        if not ids:   # everyone has seen it — nothing went out
            await db[MSGS].update_one({"message_id": m["message_id"]}, {"$set": {"auto_remind.next_at": None, "reminded_at": None}, "$inc": {"auto_remind.sent": -1}})
            continue
        last = m["auto_remind"]["sent"] >= m["auto_remind"]["times"]
        await db[MSGS].update_one({"message_id": m["message_id"]}, {"$inc": {"reminders": 1}, **({"$set": {"auto_remind.next_at": None}} if last else {})})
        rung += await _ring_unseen(room, m, ids)


# ───────────────────────── pt.610 — channel notices written now, sent at a chosen time ─────────────────────────
class NoticeIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    send_at: str   # any ISO time with its offset (the app sends UAE time, +04:00)
    important: bool = False
    mention_all: bool = False
    repeat: str = ""   # pt.611 — "" once · daily · weekly (the same UAE clock time, weekly on the weekday of send_at)
    auto_remind_hours: int = Field(default=0, ge=0, le=24)
    auto_remind_times: int = Field(default=1, ge=1, le=3)


def _stamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _send_time(raw: str) -> str:
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        dt = None
    if not dt or dt.tzinfo is None:
        raise HTTPException(status_code=400, detail="Choose the date and time to send the notice")
    if dt <= _now() + timedelta(seconds=30):
        raise HTTPException(status_code=400, detail="Choose a time that is still to come")
    if dt > _now() + timedelta(days=366):
        raise HTTPException(status_code=400, detail="Choose a time within the next 12 months")
    return _stamp(dt.replace(second=0, microsecond=0))


def _notice(d: dict) -> dict:
    return {k: d.get(k) for k in ("schedule_id", "room_id", "text", "send_at", "important", "mention_all", "created_at", "repeat", "runs", "auto_remind_hours", "auto_remind_times")}


def _notice_fields(body: NoticeIn) -> dict:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Write the notice")
    if body.repeat not in ("", *REPEATS):
        raise HTTPException(status_code=400, detail="Choose: does not repeat, every day or every week")
    return {"text": text, "send_at": _send_time(body.send_at), "important": bool(body.important), "mention_all": bool(body.mention_all), "repeat": body.repeat,
            "auto_remind_hours": body.auto_remind_hours, "auto_remind_times": 3 if body.auto_remind_times > 1 else 1}


@router.post("/rooms/{room_id}/scheduled")
async def schedule_notice(room_id: str, body: NoticeIn, request: Request):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    if mode != "member" or room["kind"] != "channel" or not can_post(room, a["employee_id"]):
        raise HTTPException(status_code=403, detail="Only the channel's posters can schedule a notice")
    doc = {"schedule_id": str(uuid.uuid4()), "room_id": room_id, "by": a["employee_id"], **_notice_fields(body), "status": "waiting", "created_at": _iso()}
    await db[SCHED].insert_one(dict(doc))
    return {"notice": _notice(doc)}


@router.get("/rooms/{room_id}/scheduled")
async def my_scheduled(room_id: str, request: Request):
    """The caller's OWN waiting notices in this channel — nobody else sees a notice before it is sent."""
    a = _me(request)
    await room_access(a, room_id)
    try:
        await send_due_notices()
    except Exception as e:  # noqa: BLE001
        logger.error("[chat] scheduled notices failed: %s", e)
    rows = [_notice(d) async for d in db[SCHED].find({"room_id": room_id, "by": a["employee_id"], "status": "waiting"}, {"_id": 0}).sort("send_at", 1)]
    return {"scheduled": rows}


async def _change_notice(schedule_id: str, a: dict, change: dict) -> dict:
    doc = await db[SCHED].find_one_and_update({"schedule_id": schedule_id, "by": a["employee_id"], "status": "waiting"}, {"$set": {**change, "updated_at": _iso()}},
                                              projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if not doc:
        raise HTTPException(status_code=404, detail="This notice is not waiting any more (already sent or cancelled)")
    return doc


@router.post("/scheduled/{schedule_id}")
async def edit_notice(schedule_id: str, body: NoticeIn, request: Request):
    return {"notice": _notice(await _change_notice(schedule_id, _me(request), _notice_fields(body)))}


@router.post("/scheduled/{schedule_id}/cancel")   # kept as 'cancelled' — nothing is erased
async def cancel_notice(schedule_id: str, request: Request):
    await _change_notice(schedule_id, _me(request), {"status": "cancelled", "cancelled_at": _iso()})
    return {"ok": True}


async def send_due_notices() -> int:
    """Sends every waiting notice whose time has come — each exactly once, even with several servers or a restart in between."""
    sent = 0
    while True:
        now = _now()
        job = await db[SCHED].find_one_and_update(
            {"send_at": {"$lte": _stamp(now)}, "$or": [{"status": "waiting"}, {"status": "sending", "claimed_at": {"$lt": (now - timedelta(minutes=5)).isoformat()}}]},
            {"$set": {"status": "sending", "claimed_at": now.isoformat()}}, sort=[("send_at", 1)])
        if not job:
            return sent
        sid, rid, by = job["schedule_id"], job["room_id"], job["by"]
        step = REPEATS.get(job.get("repeat") or "")   # pt.611 — a repeating notice: one message per occurrence, then it waits for the next
        mid = f"notice-{sid}" + (f"-{re.sub(r'[^0-9T]', '', job['send_at'][:16])}" if step else "")
        done = {"status": "sent", "sent_at": _iso(), "message_id": mid}
        try:
            room = await db[ROOMS].find_one({"room_id": rid}, {"_id": 0})
            user = await db.users.find_one({"employee_id": by}, {"_id": 0, "employee_id": 1, "name": 1, "role": 1, "is_admin": 1, "is_active": 1})
            if not room or room.get("archived") or not user or user.get("is_active") is False or not can_post(room, by):
                raise ValueError("you are no longer a poster of this channel")
            await _post_message(room, user, job["text"], important=job.get("important"), mention_all=job.get("mention_all"), message_id=mid,
                                nudge_hours=job.get("auto_remind_hours") or 0, nudge_times=job.get("auto_remind_times") or 1)
            sent += 1
        except DuplicateKeyError:   # it went out just before a restart
            pass
        except Exception as e:  # noqa: BLE001
            done = {"status": "failed", "failed_at": _iso(), "error": str(e)[:200]}
            logger.warning("[chat] scheduled notice %s not sent: %s", sid, e)
            await _ring([by], rid, "chat_notice_failed", "Your scheduled notice was not sent", f"{str(e)[:120]} — “{job['text'][:80]}”")
        if step and done["status"] == "sent":   # skip the times missed while the server was away — never a burst of old notices
            nxt = datetime.fromisoformat(job["send_at"]) + step
            while nxt <= now:
                nxt += step
            done = {"status": "waiting", "send_at": _stamp(nxt), "last_sent_at": done["sent_at"], "last_message_id": mid}
        await db[SCHED].update_one({"schedule_id": sid}, {"$set": done, **({"$inc": {"runs": 1}} if step else {})})


# ───────────────────────── files (photos, documents, voice notes) ─────────────────────────
@router.post("/files")
async def upload(request: Request, room_id: str = Form(...), file: UploadFile = File(...)):
    a = _me(request)
    room, mode = await room_access(a, room_id)
    if mode != "member" or not can_post(room, a["employee_id"]):
        raise HTTPException(status_code=403, detail="You can't send files here")
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if ctype not in FILE_TYPES:
        raise HTTPException(status_code=400, detail="Send a photo, a PDF / Word / Excel document or a voice note")
    data = await file.read()
    if not data or len(data) > MAX_FILE:
        raise HTTPException(status_code=400, detail="The file must be under 10 MB")
    kind, ext = FILE_TYPES[ctype]
    fid = uuid.uuid4().hex
    path = f"{object_storage.APP_NAME}/chat/{_now():%Y-%m}/{fid}.{ext}"
    if not await run_in_threadpool(object_storage.put_object, path, data, ctype):
        raise HTTPException(status_code=502, detail="Could not store the file — please try again")
    doc = {"file_id": fid, "room_id": room_id, "path": path, "kind": kind, "mime": ctype, "size": len(data), "name": (file.filename or f"{kind}.{ext}")[:120],
           "uploaded_by": a["employee_id"], "uploaded_at": _iso()}
    await db[FILES].insert_one(dict(doc))
    return {k: doc[k] for k in ("file_id", "kind", "name", "mime", "size")}


@router.get("/files/{file_id}")
async def get_file(file_id: str, request: Request):
    a = _me(request)
    f = await db[FILES].find_one({"file_id": file_id, "deleted": {"$ne": True}}, {"_id": 0})
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    await room_access(a, f["room_id"])
    res = await run_in_threadpool(object_storage.get_object, f["path"])
    if not res:
        raise HTTPException(status_code=404, detail="File not found")
    data, ctype = res
    disp = "inline" if f["kind"] in ("image", "voice") or f["mime"] == "application/pdf" else "attachment"
    return Response(content=data, media_type=f["mime"] or ctype, headers={"Content-Disposition": f'{disp}; filename="{re.sub(r"[^A-Za-z0-9._ -]", "_", f["name"])}"',
                                                                         "Cache-Control": "private, max-age=3600"})


# ───────────────────────── owner switches + 007 review ─────────────────────────
@router.get("/settings")
async def read_settings(request: Request):
    a = _me(request)
    if not _is_sa(a):   # pt.609 — the chat rules (who creates groups, who else can read) are shown to Super Admin / 007 only
        raise HTTPException(status_code=403, detail="Only Super Admin / 007")
    return {"settings": await get_settings(), "creators": CREATORS, "access": ACCESS, "can_edit": True}


class SettingsIn(BaseModel):
    group_creators: Optional[str] = None
    access: Optional[str] = None


@router.put("/settings")
async def save_settings(body: SettingsIn, request: Request):
    from helpers.audit import log_audit
    a = _me(request)
    if not _is_sa(a):
        raise HTTPException(status_code=403, detail="Only Super Admin / 007 can change the chat rules")
    upd = {}
    if body.group_creators is not None:
        if body.group_creators not in CREATORS:
            raise HTTPException(status_code=400, detail="Unknown choice")
        upd["group_creators"] = body.group_creators
    if body.access is not None:
        if body.access not in ACCESS:
            raise HTTPException(status_code=400, detail="Unknown choice")
        upd["access"] = body.access
    if upd:
        await db.app_settings.update_one({"key": SETTING_KEY}, {"$set": {**upd, "updated_at": _iso(), "updated_by": a["employee_id"]}}, upsert=True)
        await log_audit(a["employee_id"], "chat_settings", f"Chat rules changed: {upd}")
    return {"ok": True, "settings": await get_settings()}


@router.get("/admin/rooms")
async def all_rooms(request: Request, q: str = ""):
    """Super Admin / 007: every chat's name, kind, members count and last activity — never the messages."""
    a = _me(request)
    if not _is_sa(a):
        raise HTTPException(status_code=403, detail="Only Super Admin / 007")
    s = await get_settings()
    flt = {"archived": {"$ne": True}, "last_message": {"$ne": None}}
    rooms = [r async for r in db[ROOMS].find(flt, {"_id": 0, "room_id": 1, "kind": 1, "name": 1, "members": 1, "last_message_at": 1}).sort("last_message_at", -1).limit(300)]
    names = await _people({m for r in rooms if r["kind"] == "dm" for m in r["members"]})
    out = []
    for r in rooms:
        nm = " & ".join((names.get(m) or {}).get("name") or m for m in r["members"]) if r["kind"] == "dm" else r.get("name") or ""
        if q and q.lower() not in nm.lower():
            continue
        member = a["employee_id"] in r["members"]
        readable = member or (s["access"] == "management_all") or (s["access"] == "by_kind" and r["kind"] == "channel")
        out.append({"room_id": r["room_id"], "kind": r["kind"], "name": nm, "members_count": len(r["members"]), "last_message_at": r.get("last_message_at"),
                    "readable": readable, "reviewable": not readable and a["employee_id"] == "007" and _review_allowed(r, s["access"]),
                    "review_active": bool(await _active_review(r["room_id"], a["employee_id"]))})
    return {"rooms": out, "access": s["access"], "access_label": ACCESS[s["access"]]}


class ReviewIn(BaseModel):
    reason: str = Field(min_length=10, max_length=300)


@router.post("/rooms/{room_id}/review")
async def review(room_id: str, body: ReviewIn, request: Request):
    from helpers.audit import log_audit
    a = _me(request)
    room = await db[ROOMS].find_one({"room_id": room_id}, {"_id": 0})
    if not room:
        raise HTTPException(status_code=404, detail="Chat not found")
    s = await get_settings()
    if a["employee_id"] != "007" or not _review_allowed(room, s["access"]):
        raise HTTPException(status_code=403, detail="This chat can't be opened for review under the current chat rules")
    until = (_now() + timedelta(hours=REVIEW_HOURS)).isoformat()
    await db[REVIEWS].insert_one({"review_id": str(uuid.uuid4()), "room_id": room_id, "by": a["employee_id"], "by_name": a.get("name") or "", "reason": body.reason.strip(),
                                  "at": _iso(), "until": until})
    await _system(room_id, f"{a.get('name') or '007'} (007) opened this chat for review — reason: {body.reason.strip()}")
    await log_audit(a["employee_id"], "chat_review", f"Opened chat {room_id} ({room.get('name') or room['kind']}) for review: {body.reason.strip()}")
    return {"ok": True, "until": until}
