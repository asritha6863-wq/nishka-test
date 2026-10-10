"""Emergent Object Storage helper. Single session-scoped key; per-request reuse."""
import os
import time
import requests
import logging
from typing import Tuple

logger = logging.getLogger(__name__)

STORAGE_URL = ((os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com").rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "nishka-one"
_storage_key: str | None = None


def init_storage() -> str | None:
    """Call at startup; idempotent. Returns storage key or None on failure."""
    global _storage_key
    if _storage_key:
        return _storage_key
    emergent_key = os.environ.get("EMERGENT_LLM_KEY")
    if not emergent_key:
        logger.warning("Storage: EMERGENT_LLM_KEY not set; storage disabled")
        return None
    try:
        resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": emergent_key}, timeout=30)
        resp.raise_for_status()
        _storage_key = resp.json()["storage_key"]
        logger.info("Storage: initialized")
        return _storage_key
    except Exception as e:
        logger.error(f"Storage: init failed: {e}")
        return None


def put_object(path: str, data: bytes, content_type: str) -> dict | None:
    """Upload. Returns {path, size, etag} or None on failure."""
    key = init_storage()
    if not key:
        return None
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
            logger.error(f"Storage: put {path} failed: {e}")
            return None
    return None


def get_object(path: str) -> Tuple[bytes, str] | None:
    """Download. Returns (bytes, content_type) or None."""
    key = init_storage()
    if not key:
        return None
    try:
        resp = requests.get(
            f"{STORAGE_URL}/objects/{path}",
            headers={"X-Storage-Key": key}, timeout=60,
        )
        resp.raise_for_status()
        return resp.content, resp.headers.get("Content-Type", "application/octet-stream")
    except Exception as e:
        logger.error(f"Storage: get {path} failed: {e}")
        return None
