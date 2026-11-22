"""Emergent Object Storage helper. Single session-scoped key; per-request reuse.
pt.425 — database fallback: when the external store is not configured / unreachable, files are kept in MongoDB GridFS
(bucket `file_store`, filename = the storage path) so uploads keep working on every deployment."""
import os
import time
import requests
import logging
from typing import Tuple

logger = logging.getLogger(__name__)

STORAGE_URL = ((os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com").rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "nishka-one"
_storage_key: str | None = None
_last_error: str | None = None
_fs = None


def init_storage() -> str | None:
    """Call at startup; idempotent. Returns storage key or None on failure."""
    global _storage_key, _last_error
    if _storage_key:
        return _storage_key
    emergent_key = os.environ.get("EMERGENT_LLM_KEY")
    if not emergent_key:
        _last_error = "EMERGENT_LLM_KEY is not set on this server"
        logger.warning("Storage: EMERGENT_LLM_KEY not set; external storage disabled (database fallback in use)")
        return None
    try:
        resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": emergent_key}, timeout=30)
        resp.raise_for_status()
        _storage_key = resp.json()["storage_key"]
        _last_error = None
        logger.info("Storage: initialized")
        return _storage_key
    except Exception as e:
        _last_error = f"init failed: {e}"[:300]
        logger.error(f"Storage: init failed: {e}")
        return None


def _bucket():
    """Sync GridFS bucket (the helper runs in a threadpool)."""
    global _fs
    if _fs is None:
        from pymongo import MongoClient
        import gridfs
        client = MongoClient(os.environ["MONGO_URL"])
        _fs = gridfs.GridFS(client[os.environ["DB_NAME"]], collection="file_store")
    return _fs


def _db_put(path: str, data: bytes, content_type: str) -> dict | None:
    try:
        fs = _bucket()
        for old in fs.find({"filename": path}):
            fs.delete(old._id)
        oid = fs.put(data, filename=path, content_type=content_type, metadata={"store": "db"})
        logger.info(f"Storage: {path} kept in the database ({len(data)} bytes)")
        return {"path": path, "size": len(data), "etag": str(oid), "store": "db"}
    except Exception as e:  # noqa: BLE001
        logger.error(f"Storage: database fallback put {path} failed: {e}")
        return None


def _db_get(path: str) -> Tuple[bytes, str] | None:
    try:
        f = _bucket().find_one({"filename": path})
        if not f:
            return None
        return f.read(), (f.content_type or (f.metadata or {}).get("content_type") or "application/octet-stream")
    except Exception as e:  # noqa: BLE001
        logger.error(f"Storage: database fallback get {path} failed: {e}")
        return None


def put_object(path: str, data: bytes, content_type: str, fallback: bool = True) -> dict | None:
    """Upload. Returns {path, size, etag[, store]} or None when both the external store and the database fallback fail.
    fallback=False (pt.577 database backups) → external store only, never into the database itself."""
    global _last_error
    key = init_storage()
    if key:
        for attempt in range(3):
            try:
                resp = requests.put(
                    f"{STORAGE_URL}/objects/{path}",
                    headers={"X-Storage-Key": key, "Content-Type": content_type},
                    data=data, timeout=120,
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                transient = status is None or status >= 500
                if transient and attempt < 2:
                    logger.warning(f"Storage: put {path} attempt {attempt + 1} failed ({e}); retrying")
                    time.sleep(0.6 * (attempt + 1))
                    continue
                _last_error = f"put failed: {e}"[:300]
                logger.error(f"Storage: put {path} failed: {e} — using the database fallback")
                break
    return _db_put(path, data, content_type) if fallback else None


def get_object(path: str) -> Tuple[bytes, str] | None:
    """Download. Returns (bytes, content_type) or None."""
    key = init_storage()
    if key:
        try:
            resp = requests.get(
                f"{STORAGE_URL}/objects/{path}",
                headers={"X-Storage-Key": key}, timeout=60,
            )
            resp.raise_for_status()
            return resp.content, resp.headers.get("Content-Type", "application/octet-stream")
        except Exception as e:
            logger.warning(f"Storage: get {path} from the external store failed: {e} — trying the database")
    return _db_get(path)


def storage_health() -> dict:
    """pt.425 — what the admin sees: is the external store usable, and how much sits in the database fallback."""
    key = init_storage()
    external = {"configured": bool(os.environ.get("EMERGENT_LLM_KEY")), "ok": False, "error": _last_error}
    if key:
        try:
            probe = f"{APP_NAME}/_health/probe.txt"
            r = requests.put(f"{STORAGE_URL}/objects/{probe}", headers={"X-Storage-Key": key, "Content-Type": "text/plain"}, data=b"ok", timeout=20)
            r.raise_for_status()
            external["ok"] = True
            external["error"] = None
        except Exception as e:  # noqa: BLE001
            external["error"] = f"write probe failed: {e}"[:300]
    db_part = {"ok": False, "files": 0, "bytes": 0}
    try:
        from pymongo import MongoClient
        coll = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]["file_store.files"]
        agg = list(coll.aggregate([{"$group": {"_id": None, "n": {"$sum": 1}, "b": {"$sum": "$length"}}}]))
        db_part = {"ok": True, "files": agg[0]["n"] if agg else 0, "bytes": agg[0]["b"] if agg else 0}
    except Exception as e:  # noqa: BLE001
        db_part["error"] = str(e)[:200]
    return {"external": external, "database_fallback": db_part, "active": "external" if external["ok"] else "database" if db_part["ok"] else "none"}
