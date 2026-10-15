"""pt.367 — code stamp behind the portal's "live build is older than the saved code" banner.
BUMP `CODE_STAMP` (UTC ISO) and `CODE_LABEL` on EVERY code change; identical code ⇒ identical stamp ⇒ no banner."""
import os
import socket
from datetime import datetime, timezone

from database import db

CODE_LABEL = "pt.373"
CODE_STAMP = "2026-10-15T07:00:00+00:00"
COLL = "build_registry"
_LATEST = "_latest"


def env_name() -> str:
    return "production" if os.environ.get("RENDER") else "preview"


def running() -> dict:
    return {"label": CODE_LABEL, "stamp": CODE_STAMP, "env": env_name(),
            "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7],
            "service": os.environ.get("RENDER_SERVICE_NAME") or socket.gethostname()}


async def register_build() -> dict:
    r = running()
    now = datetime.now(timezone.utc).isoformat()
    await db[COLL].update_one({"env": r["env"]}, {"$set": {**r, "started_at": now}}, upsert=True)
    latest = await db[COLL].find_one({"env": _LATEST}, {"_id": 0})
    if not latest or (latest.get("stamp") or "") < r["stamp"]:
        await db[COLL].update_one({"env": _LATEST}, {"$set": {**r, "env": _LATEST, "seen_env": r["env"], "recorded_at": now}}, upsert=True)
    return r


async def status() -> dict:
    r = running()
    latest = await db[COLL].find_one({"env": _LATEST}, {"_id": 0}) or {**r, "seen_env": r["env"]}
    behind = (latest.get("stamp") or "") > r["stamp"]
    return {"running": r, "latest": latest, "behind": behind,
            "hint": ("This build is older than the latest saved code — Save to GitHub, then redeploy on Render (backend + portal). "
                     "Rebuild the Expo web app too if the mobile app changed.") if behind else "Live build matches the latest saved code."}
