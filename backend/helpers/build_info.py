"""pt.367 — code stamp behind the portal's "live build is older than the saved code" banner.
pt.437 — no more manual bumping: the stamp is the procurement portal's build time (`backend/procurement_web/dist/build-stamp.json`,
written by `yarn build` and committed with every feature), and `proc_portal_build()` tells whether that bundle was built from the
source that ships with this deploy. Same hash algorithm as the Vite plugin in procurement_web/vite.config.js — keep them identical.
Importable without Mongo (build.sh uses it at deploy time) — `db` is imported lazily."""
import hashlib
import json
import os
import socket
from datetime import datetime, timezone

PROC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "procurement_web")  # pt.438 — inside the backend
STAMP_FILE = os.path.join(PROC_DIR, "dist", "build-stamp.json")
STAMP_INPUTS = ("src", "index.html", "package.json", "vite.config.js", "tailwind.config.js", "postcss.config.js")
COLL = "build_registry"
_LATEST = "_latest"


def _read_stamp() -> dict:
    try:
        with open(STAMP_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh) or {}
    except Exception:  # noqa: BLE001
        return {}


def proc_source_hash() -> dict:
    """sha1 over the sorted source files (relative path + newline + bytes + newline) — mirrors vite.config.js `sourceHash()`."""
    files = []
    for p in STAMP_INPUTS:
        full = os.path.join(PROC_DIR, p)
        if os.path.isfile(full):
            files.append(p)
        elif os.path.isdir(full):
            for root, dirs, names in os.walk(full):
                dirs.sort()
                for n in sorted(names):
                    files.append(os.path.relpath(os.path.join(root, n), PROC_DIR).replace(os.sep, "/"))
    if not files:
        return {"hash": None, "files": 0}
    files.sort()
    h = hashlib.sha1()
    for f in files:
        h.update(f.encode("utf-8"))
        h.update(b"\n")
        with open(os.path.join(PROC_DIR, f), "rb") as fh:
            h.update(fh.read())
        h.update(b"\n")
    return {"hash": h.hexdigest(), "files": len(files)}


def proc_portal_build() -> dict:
    """Is the served procurement bundle built from the source in this deploy? (stale ⇒ somebody forgot `yarn build` before saving)."""
    stamp = _read_stamp()
    src = proc_source_hash()
    built_from = stamp.get("src_hash")
    stale = bool(src["hash"] and built_from and src["hash"] != built_from)
    return {"built_at": stamp.get("built_at"), "src_hash_built": built_from, "src_hash_now": src["hash"], "files": src["files"], "stale": stale,
            "has_dist": os.path.isfile(os.path.join(PROC_DIR, "dist", "index.html")), **running()}


def _code_stamp() -> tuple:
    s = _read_stamp()
    if s.get("built_at"):
        return f"build {str(s['built_at'])[:16].replace('T', ' ')}Z", str(s["built_at"])
    # pt.439 — no compiled procurement screens on this server: say so instead of pretending to be an old release
    return f"api {(os.environ.get('RENDER_GIT_COMMIT') or '')[:7] or 'unknown'} · procurement screens not compiled", ""


def env_name() -> str:
    return "production" if os.environ.get("RENDER") else "preview"


def running() -> dict:
    label, stamp = _code_stamp()  # read each time — the dist can be rebuilt while the server runs
    return {"label": label, "stamp": stamp, "env": env_name(),
            "commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7],
            "service": os.environ.get("RENDER_SERVICE_NAME") or socket.gethostname()}


async def register_build() -> dict:
    from database import db
    r = running()
    now = datetime.now(timezone.utc).isoformat()
    await db[COLL].update_one({"env": r["env"]}, {"$set": {**r, "started_at": now}}, upsert=True)
    latest = await db[COLL].find_one({"env": _LATEST}, {"_id": 0})
    if not latest or (latest.get("stamp") or "") < r["stamp"]:
        await db[COLL].update_one({"env": _LATEST}, {"$set": {**r, "env": _LATEST, "seen_env": r["env"], "recorded_at": now}}, upsert=True)
    return r


async def status() -> dict:
    from database import db
    from helpers.proc_web_build import STATE as self_build
    r = running()
    latest = await db[COLL].find_one({"env": _LATEST}, {"_id": 0}) or {**r, "seen_env": r["env"]}
    behind = (latest.get("stamp") or "") > r["stamp"]
    proc = proc_portal_build()
    if not proc["has_dist"]:
        hint = (f"The procurement screens are not compiled on this server (self-build: {self_build.get('status')}"
                f"{' · ' + str(self_build.get('log'))[-300:] if self_build.get('status') == 'failed' else ''}). "
                "They ship pre-compiled with the backend — Save to GitHub and redeploy the backend from the latest saved code.")
    elif behind:
        hint = ("This build is older than the latest saved code — Save to GitHub, then redeploy on Render (backend + portal). "
                "Rebuild the Expo web app too if the mobile app changed.")
    elif proc["stale"]:
        hint = "The procurement screens were not rebuilt after the last code change — rebuild (yarn build) and save, or redeploy the backend (start-up self-build)."
    else:
        hint = "Live build matches the latest saved code."
    return {"running": r, "latest": latest, "behind": behind, "procurement_portal": proc, "hint": hint}
