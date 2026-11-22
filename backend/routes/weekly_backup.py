"""pt.577 — automatic weekly database backup: every Sunday 02:00 UAE → Emergent Object Storage as one mongorestore-ready
.tar (<db>/<coll>.bson.gz + <coll>.metadata.json.gz, views, _manifest.json). Restore check right after: the file is
downloaded back, checksum compared, every record read and the counts matched per collection. The last 8 weekly backups
are kept (older ones are marked expired — the store has no delete). Every admin gets a WhatsApp with the result.
Runs from the server's own clock (scheduled_jobs.scheduler_loop) because the live Render server has no platform cron."""
import asyncio
import gzip
import hashlib
import io
import json
import logging
import os
import tarfile
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone

import bson
from bson import json_util
from bson.codec_options import CodecOptions
from bson.raw_bson import RawBSONDocument
from fastapi import APIRouter, HTTPException, Request
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from database import db
from helpers import object_storage
from helpers.audit import log_audit
from helpers.permissions import is_full_access
from helpers.session_auth import current_actor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/backup/weekly", tags=["Backup"])
COL = "db_backups"
KEEP = 8
UAE = timedelta(hours=4)
SUNDAY, HOUR = 6, 2
CATCH_UP_H = 6
STALE_H = 2
BUSY = ("running", "uploaded")
_BG: set = set()
_indexed = False


def _preview() -> bool:
    return os.environ.get("SAFETY_MODE", "false").strip().lower() in ("true", "1", "yes")


def _prefix() -> str:
    return f"{object_storage.APP_NAME}/backups/{'weekly-preview' if _preview() else 'weekly'}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _add(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    ti = tarfile.TarInfo(name)
    ti.size, ti.mtime = len(data), int(time.time())
    tar.addfile(ti, io.BytesIO(data))


def _meta(meta: dict) -> bytes:
    return gzip.compress(json_util.dumps(meta).encode(), compresslevel=6)


# ── blocking work (runs in a thread) ──────────────────────────────────
def dump(mongo_url: str, db_name: str, out_path: str, only: list | None = None) -> dict:
    """Every collection as raw BSON (gzip) + its indexes, and the views, into one .tar that mongorestore --gzip reads."""
    client = MongoClient(mongo_url, serverSelectionTimeoutMS=30000)
    try:
        d = client[db_name]
        raw = CodecOptions(document_class=RawBSONDocument)
        cols, views, docs = [], [], 0
        with tarfile.open(out_path, "w") as tar:
            for info in sorted(d.list_collections(), key=lambda i: i["name"]):
                name = info["name"]
                if name.startswith("system.") or (only and name not in only):
                    continue
                meta = {"options": info.get("options") or {}, "collectionName": name, "type": info.get("type") or "collection"}
                if meta["type"] == "view":
                    _add(tar, f"{db_name}/{name}.metadata.json.gz", _meta({**meta, "indexes": []}))
                    views.append({"name": name, "view_on": meta["options"].get("viewOn")})
                    continue
                n = size = 0
                with tempfile.TemporaryFile() as buf:
                    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6) as gz:
                        for doc in d.get_collection(name, codec_options=raw).find({}, batch_size=2000):
                            gz.write(doc.raw)
                            n += 1
                            size += len(doc.raw)
                    ti = tarfile.TarInfo(f"{db_name}/{name}.bson.gz")
                    ti.size, ti.mtime = buf.tell(), int(time.time())
                    buf.seek(0)
                    tar.addfile(ti, buf)
                _add(tar, f"{db_name}/{name}.metadata.json.gz", _meta({**meta, "indexes": list(d[name].list_indexes())}))
                cols.append({"name": name, "count": n, "bytes": size})
                docs += n
            manifest = {"db": db_name, "made_at": _now(), "collections": cols, "views": views, "documents": docs}
            _add(tar, "_manifest.json", json.dumps(manifest).encode())
        return manifest
    finally:
        client.close()


def verify(path: str, manifest: dict) -> dict:
    """Read every record of every collection back from the file; counts must match what was written."""
    got, metas, problems, docs = {}, set(), [], 0
    with tarfile.open(path) as tar:
        for m in tar.getmembers():
            base = m.name.split("/", 1)[-1]
            if base.endswith(".metadata.json.gz"):
                try:
                    json_util.loads(gzip.decompress(tar.extractfile(m).read()))
                    metas.add(base[: -len(".metadata.json.gz")])
                except Exception as e:  # noqa: BLE001
                    problems.append(f"{base}: index list unreadable ({e})"[:200])
            elif base.endswith(".bson.gz"):
                name, n = base[: -len(".bson.gz")], 0
                try:
                    with gzip.GzipFile(fileobj=tar.extractfile(m)) as f:
                        for _ in bson.decode_file_iter(f):
                            n += 1
                except Exception as e:  # noqa: BLE001
                    problems.append(f"{name}: unreadable after {n:,} records ({e})"[:200])
                got[name] = n
                docs += n
    for c in manifest.get("collections") or []:
        if c["name"] not in got:
            problems.append(f"{c['name']}: missing from the file")
        elif got[c["name"]] != c["count"]:
            problems.append(f"{c['name']}: {got[c['name']]:,} records read back, {c['count']:,} written")
        if c["name"] not in metas:
            problems.append(f"{c['name']}: index list missing")
    for v in manifest.get("views") or []:
        if v["name"] not in metas:
            problems.append(f"view {v['name']}: definition missing")
    return {"ok": not problems, "collections": len(got), "documents": docs, "problem_count": len(problems), "problems": problems[:20]}


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _download_check(rec: dict) -> dict:
    """Download the file back into a temp file (not kept in memory), compare the checksum, then read every record."""
    got = object_storage.get_object(rec["path"])
    if not got:
        return {"ok": False, "problem_count": 1, "problems": ["Could not download the backup back from file storage"]}
    if hashlib.sha256(got[0]).hexdigest() != rec.get("sha256"):
        return {"ok": False, "problem_count": 1, "problems": ["The downloaded file is not the same as the one uploaded (checksum differs)"]}
    with tempfile.NamedTemporaryFile(suffix=".tar") as f:
        f.write(got[0])
        f.flush()
        del got
        return verify(f.name, {"collections": rec.get("manifest") or [], "views": rec.get("views") or []})


# ── orchestration ─────────────────────────────────────────────────────
async def _ensure_index() -> None:
    global _indexed
    if not _indexed:
        await db[COL].create_index("key", unique=True)
        await db[COL].create_index("backup_id", unique=True)
        await db[COL].create_index([("started_at", -1)])
        _indexed = True


def _spawn(coro) -> None:
    t = asyncio.get_event_loop().create_task(coro)
    _BG.add(t)
    t.add_done_callback(_BG.discard)


async def _set(bid: str, patch: dict) -> None:
    await db[COL].update_one({"backup_id": bid}, {"$set": patch})


async def restore_check(bid: str, by: str = "system") -> dict:
    rec = await db[COL].find_one({"backup_id": bid}, {"_id": 0})
    t0 = time.monotonic()
    res = await asyncio.to_thread(_download_check, rec)
    res.update({"at": _now(), "by": by, "duration_s": round(time.monotonic() - t0, 1)})
    await _set(bid, {"check": res})
    return res


async def run_backup(key: str, kind: str, by: str, notify: bool = False, only: list | None = None) -> dict:
    await _ensure_index()
    bid = uuid.uuid4().hex[:12]
    try:
        await db[COL].insert_one({"backup_id": bid, "key": key, "kind": kind, "by": by, "status": "running", "started_at": _now(), "busy_since": _now()})
    except DuplicateKeyError:
        return {"skipped": "already ran"}
    t0 = time.monotonic()
    patch: dict = {}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "backup.tar")
            manifest = await asyncio.to_thread(dump, os.environ["MONGO_URL"], os.environ["DB_NAME"], path, only)
            data = await asyncio.to_thread(_read, path)
        stamp = (datetime.now(timezone.utc) + UAE).strftime("%Y%m%d_%H%M")
        spath = f"{_prefix()}/{os.environ['DB_NAME']}_{stamp}_{bid}.tar"
        up = await asyncio.to_thread(object_storage.put_object, spath, data, "application/x-tar", False)
        if not up:
            raise RuntimeError(f"Upload to file storage failed ({object_storage._last_error or 'no answer'})")
        await _set(bid, {"status": "uploaded", "path": up.get("path") or spath, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                         "collections_count": len(manifest["collections"]), "views_count": len(manifest["views"]),
                         "documents": manifest["documents"], "manifest": manifest["collections"], "views": manifest["views"],
                         "dump_s": round(time.monotonic() - t0, 1)})
        del data
        check = await restore_check(bid)
        patch["status"] = "ok" if check["ok"] else "check_failed"
    except Exception as e:  # noqa: BLE001
        logger.exception("[weekly-backup] %s failed: %s", key, e)
        patch.update({"status": "failed", "error": str(e)[:300]})
    patch.update({"finished_at": _now(), "duration_s": round(time.monotonic() - t0, 1)})
    await _set(bid, patch)
    if patch["status"] == "ok":
        await _prune()
    doc = await db[COL].find_one({"backup_id": bid}, {"_id": 0, "manifest": 0})
    if notify:
        doc["notified"] = await _notify(doc)
        await _set(bid, {"notified": doc["notified"]})
    logger.info("[weekly-backup] %s → %s (%ss)", key, patch["status"], patch["duration_s"])
    return doc


async def _prune() -> int:
    """Keep the newest KEEP weekly backups (and any manual one made since the oldest of them); mark the rest expired."""
    kept = [r async for r in db[COL].find({"kind": "scheduled", "status": "ok", "expired": {"$ne": True}}, {"_id": 0, "started_at": 1})
            .sort("started_at", -1).limit(KEEP)]
    if len(kept) < KEEP:
        return 0
    r = await db[COL].update_many({"status": {"$in": ["ok", "check_failed"]}, "expired": {"$ne": True}, "started_at": {"$lt": kept[-1]["started_at"]}},
                                  {"$set": {"expired": True, "expired_at": _now()}})
    return r.modified_count


async def admins() -> list:
    from routes.procurement_alerts import _contacts
    qa = os.environ.get("QA_ADMIN_ID") or "9001"
    return await _contacts({"$or": [{"is_admin": True}, {"role": "superadmin"}], "is_test_account": {"$ne": True},
                            "employee_id": {"$nin": [qa, "superadmin"]}})


def message(doc: dict) -> str:
    when = (datetime.fromisoformat(doc["started_at"]) + UAE).strftime("%a %d/%m/%Y %H:%M")
    if doc.get("status") == "ok":
        return (f"✅ Nishka weekly database backup — {when} UAE\n"
                f"{doc.get('collections_count', 0)} collections · {doc.get('documents', 0):,} records · {(doc.get('size') or 0) / 1048576:.1f} MB\n"
                f"Restore check: OK — every collection read back, record counts match.\n"
                f"File storage keeps the last {KEEP} weekly backups.\nDetails: Desk Portal → Database Backup")
    reason = doc.get("error") or "; ".join((doc.get("check") or {}).get("problems") or []) or "unknown"
    head = "backup FAILED" if doc.get("status") != "check_failed" else "backup was saved but the restore check FAILED"
    return (f"⚠️ Nishka weekly database {head} — {when} UAE\nReason: {reason[:300]}\n"
            f"Please open Desk Portal → Database Backup and tap 'Back up now'.")


async def _notify(doc: dict) -> list:
    from routes.whatsapp_service import send_whatsapp_text
    text, out = message(doc), []
    for p in await admins():
        row = {"employee_id": p["employee_id"], "name": p.get("name"), "whatsapp": "no mobile"}
        if p.get("mobile"):
            try:
                r = await send_whatsapp_text(p["mobile"], text, context={"module": "routes.weekly_backup", "kind": "weekly_backup", "employee_id": p["employee_id"]})
                row["whatsapp"] = "sent" if r.get("success") else "suppressed" if r.get("suppressed") else f"failed: {r.get('error') or r.get('reason')}"[:120]
            except Exception as e:  # noqa: BLE001
                row["whatsapp"] = f"failed: {e}"[:120]
        out.append(row)
    return out


async def _fail_stale() -> None:
    cut = (datetime.now(timezone.utc) - timedelta(hours=STALE_H)).isoformat()
    async for r in db[COL].find({"status": {"$in": list(BUSY)}, "busy_since": {"$lt": cut}}, {"_id": 0, "backup_id": 1, "kind": 1, "finished_at": 1}):
        if r.get("finished_at"):   # a 'Check again' cut off by a restart — the backup itself had finished
            await _set(r["backup_id"], {"status": "check_failed", "check": {"ok": False, "problem_count": 1, "at": _now(),
                                                                          "problems": ["The server restarted during the restore check — tap Check again"]}})
            continue
        await _set(r["backup_id"], {"status": "failed", "error": "The server restarted while the backup was running", "finished_at": _now()})
        if r.get("kind") == "scheduled":
            doc = await db[COL].find_one({"backup_id": r["backup_id"]}, {"_id": 0, "manifest": 0})
            await _set(r["backup_id"], {"notified": await _notify(doc)})


async def tick(now: datetime | None = None) -> str | None:
    """Called every minute by scheduled_jobs.scheduler_loop: start the Sunday backup once (up to CATCH_UP_H late)."""
    await _ensure_index()
    await _fail_stale()
    uae = (now or datetime.now(timezone.utc)) + UAE
    slot = uae.replace(hour=HOUR, minute=0, second=0, microsecond=0)
    if uae.weekday() != SUNDAY or not slot <= uae < slot + timedelta(hours=CATCH_UP_H):
        return None
    key = f"weekly:{uae.date().isoformat()}"
    if await db[COL].find_one({"key": key}, {"_id": 1}):
        return None
    _spawn(run_backup(key, "scheduled", "scheduler", notify=True))
    return key


def next_run(now: datetime | None = None) -> str:
    uae = (now or datetime.now(timezone.utc)) + UAE
    slot = (uae + timedelta(days=(SUNDAY - uae.weekday()) % 7)).replace(hour=HOUR, minute=0, second=0, microsecond=0)
    if slot <= uae:
        slot += timedelta(days=7)
    return (slot - UAE).isoformat()


# ── routes (admins) ───────────────────────────────────────────────────
async def _admin(request: Request) -> dict:
    a = current_actor(request)
    if not a:
        raise HTTPException(401, "Please sign in to continue")
    eid = str(a.get("employee_id") or "")
    if is_full_access(eid, str(a.get("role") or "")):
        return a
    u = await db.users.find_one({"employee_id": eid}, {"_id": 0, "is_admin": 1})
    if not (u or {}).get("is_admin"):
        raise HTTPException(403, "Only admins can see the database backups")
    return a


async def _busy() -> bool:
    cut = (datetime.now(timezone.utc) - timedelta(hours=STALE_H)).isoformat()
    return bool(await db[COL].find_one({"status": {"$in": list(BUSY)}, "busy_since": {"$gte": cut}}, {"_id": 1}))


@router.get("")
async def status(request: Request):
    await _admin(request)
    await _ensure_index()
    rows = [r async for r in db[COL].find({"expired": {"$ne": True}}, {"_id": 0, "manifest": 0, "views": 0}).sort("started_at", -1).limit(20)]
    last_ok = next((r for r in rows if r.get("status") == "ok"), None)
    return {"schedule": f"Every Sunday {HOUR:02d}:00 UAE", "keep": KEEP, "next_run_at": next_run(), "running": await _busy(),
            "preview": _preview(), "latest": rows[0] if rows else None, "last_ok": last_ok, "backups": rows,
            "kept_count": sum(1 for r in rows if r.get("status") == "ok"),
            "expired_count": await db[COL].count_documents({"expired": True}), "recipients": [{"employee_id": p["employee_id"], "name": p.get("name"),
                                                                                              "has_mobile": bool(p.get("mobile"))} for p in await admins()]}


@router.post("/run")
async def run_now(request: Request):
    a = await _admin(request)
    if await _busy():
        raise HTTPException(409, "A backup is already running — please wait for it to finish")
    key = f"manual:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
    _spawn(run_backup(key, "manual", str(a.get("employee_id") or "")))
    await log_audit(employee_id=str(a.get("employee_id") or ""), action="db_backup_run_now", details="Weekly backup started by hand")
    return {"accepted": True, "key": key}


async def _recheck(bid: str, by: str) -> None:
    try:
        res = await restore_check(bid, by)
        await _set(bid, {"status": "ok" if res["ok"] else "check_failed"})
    except Exception as e:  # noqa: BLE001
        logger.exception("[weekly-backup] re-check %s failed: %s", bid, e)
        await _set(bid, {"status": "check_failed", "check": {"ok": False, "problem_count": 1, "problems": [str(e)[:200]], "at": _now(), "by": by}})


@router.post("/{backup_id}/check")
async def check_again(backup_id: str, request: Request):
    a = await _admin(request)
    rec = await db[COL].find_one({"backup_id": backup_id}, {"_id": 0, "path": 1, "status": 1, "expired": 1})
    if not rec or not rec.get("path"):
        raise HTTPException(404, "Backup file not found")
    if rec.get("expired"):
        raise HTTPException(400, "This backup is older than the last 8 weeks and is no longer kept")
    if await _busy():
        raise HTTPException(409, "A backup is running — check again when it has finished")
    claimed = await db[COL].update_one({"backup_id": backup_id, "status": {"$nin": list(BUSY)}},
                                       {"$set": {"status": "uploaded", "busy_since": _now(), "check": {"running": True, "at": _now(), "by": a.get("employee_id")}}})
    if not claimed.modified_count:
        raise HTTPException(409, "A check of this backup is already running")
    _spawn(_recheck(backup_id, str(a.get("employee_id") or "")))
    await log_audit(employee_id=str(a.get("employee_id") or ""), action="db_backup_check", details=f"Restore check again on {backup_id}")
    return {"accepted": True}
