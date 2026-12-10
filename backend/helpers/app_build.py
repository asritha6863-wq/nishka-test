"""pt.401 — App build identity.

`SERVER_APP_BUILD` is the client build this backend ships with. Bump it together with `frontend/constants/appBuild.ts`
whenever the app's client logic changes in a way employees must pick up (new access rules, new Home cards, …). Clients
send `X-App-Build`; builds older than the policy's `min_build` (default = this constant) get the gentle update banner.
"""
import asyncio
import time
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from database import db

SERVER_APP_BUILD = "2026.12.10.1"
POLICY_KEY = "app_update_policy"
LEGACY_BUILD = "legacy"  # app builds from before the X-App-Build header existed

DEFAULT_POLICY: Dict = {
    "enabled": True,
    "min_build": "",  # empty → SERVER_APP_BUILD
    "message": "A newer Nishka One is available. Update to get the latest access rules and features.",
    "android_url": "",
    "ios_url": "",
    "web_hint": "Reload the page to load the latest version.",
}


def build_tuple(b: str) -> Tuple[int, ...]:
    if not b or b == LEGACY_BUILD:
        return (0,)
    out = []
    for part in str(b).split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out) or (0,)


def is_older(client_build: str, min_build: str) -> bool:
    return build_tuple(client_build) < build_tuple(min_build)


async def get_policy() -> Dict:
    doc = await db.app_settings.find_one({"key": POLICY_KEY}, {"_id": 0}) or {}
    pol = {**DEFAULT_POLICY, **{k: v for k, v in doc.items() if k in DEFAULT_POLICY}}
    pol["effective_min_build"] = pol["min_build"] or SERVER_APP_BUILD
    pol["latest_build"] = SERVER_APP_BUILD
    return pol


async def save_policy(patch: Dict, by: str) -> Dict:
    clean = {k: patch[k] for k in DEFAULT_POLICY if k in patch}
    clean["updated_by"] = by
    clean["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db.app_settings.update_one({"key": POLICY_KEY}, {"$set": clean}, upsert=True)
    return await get_policy()


def client_build_from(headers) -> Optional[str]:
    """Build id of the calling app, `legacy` for app builds without the header, None for non-app callers (portal)."""
    b = (headers.get("x-app-build") or "").strip()[:40]
    if b:
        return b
    if (headers.get("x-device-platform") or "").strip():
        return LEGACY_BUILD
    return None


_last_written: Dict[str, float] = {}


def remember_app_build(employee_id: str, headers) -> None:
    """Fire-and-forget: note which app build / version / platform this employee last used (at most once an hour)."""
    build = client_build_from(headers)
    if not build or not employee_id:
        return
    key = f"{employee_id}|{build}"
    now = time.monotonic()
    if now - _last_written.get(key, 0) < 3600:
        return
    _last_written[key] = now
    if len(_last_written) > 5000:
        _last_written.clear()
    upd = {
        "app_build": build,
        "app_version": (headers.get("x-app-version") or "").strip()[:30],
        "app_platform": (headers.get("x-device-platform") or "").strip().lower()[:20],
        "app_seen_at": datetime.now(timezone.utc).isoformat(),
    }

    async def _write():
        try:
            await db.users.update_one({"employee_id": employee_id}, {"$set": upd})
        except Exception:  # noqa: BLE001
            pass

    try:
        asyncio.get_running_loop().create_task(_write())
    except RuntimeError:
        pass
