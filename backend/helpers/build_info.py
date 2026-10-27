"""pt.367 — code stamp behind the portal's "live build is older than the saved code" banner.
pt.437 — no more manual bumping: the stamp is the procurement portal's build time (`backend/procurement_web/dist/build-stamp.json`,
written by `yarn build` and committed with every feature), and `proc_portal_build()` tells whether that bundle was built from the
source that ships with this deploy. Same hash algorithm as the Vite plugin in procurement_web/vite.config.js — keep them identical.
pt.440 — every server registers itself in `build_registry` (commit, deploy time, last heartbeat, procurement-screens state) so the
Admin Portal dashboard can show production's deployment status from anywhere (preview and production share the DB).
Importable without Mongo (build.sh uses it at deploy time) — `db` is imported lazily."""
import asyncio
import hashlib
import json
import logging
import os
import socket
import subprocess
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_DIR = os.path.dirname(BACKEND_DIR)
PROC_DIR = os.path.join(BACKEND_DIR, "procurement_web")  # pt.438 — inside the backend
STAMP_FILE = os.path.join(PROC_DIR, "dist", "build-stamp.json")
STAMP_INPUTS = ("src", "index.html", "package.json", "vite.config.js", "tailwind.config.js", "postcss.config.js")
COLL = "build_registry"
_LATEST = "_latest"
HEARTBEAT_S = 900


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


def _proc_summary() -> dict:
    stamp = _read_stamp()
    src = proc_source_hash()
    built_from = stamp.get("src_hash")
    return {"built_at": stamp.get("built_at"), "src_hash_built": built_from, "src_hash_now": src["hash"], "files": src["files"],
            "stale": bool(src["hash"] and built_from and src["hash"] != built_from),
            "has_dist": os.path.isfile(os.path.join(PROC_DIR, "dist", "index.html"))}


def proc_portal_build() -> dict:
    """Is the served procurement bundle built from the source in this deploy? (stale ⇒ somebody forgot `yarn build` before saving)."""
    return {**_proc_summary(), **running()}


def _code_stamp() -> tuple:
    s = _read_stamp()
    if s.get("built_at"):
        return f"build {str(s['built_at'])[:16].replace('T', ' ')}Z", str(s["built_at"])
    # pt.439 — no compiled procurement screens on this server: say so instead of pretending to be an old release
    return f"api {(os.environ.get('RENDER_GIT_COMMIT') or '')[:7] or 'unknown'} · procurement screens not compiled", ""


def env_name() -> str:
    return "production" if os.environ.get("RENDER") else "preview"


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", REPO_DIR, *args], capture_output=True, text=True, timeout=5, check=False).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def code_commit() -> dict:
    """Which code is this server running? Render tells us the commit; the preview asks git (HEAD = latest saved code)."""
    full = os.environ.get("RENDER_GIT_COMMIT") or ""
    when = ""
    if not full:
        head = _git("log", "-1", "--format=%H %cI")
        if " " in head:
            full, when = head.split(" ", 1)
    return {"commit": full[:7], "commit_full": full, "commit_time": when}


def running() -> dict:
    label, stamp = _code_stamp()  # read each time — the dist can be rebuilt while the server runs
    s = _proc_summary()
    return {"label": label, "stamp": stamp, "env": env_name(), **code_commit(),
            "service": os.environ.get("RENDER_SERVICE_NAME") or socket.gethostname(),
            "proc": {"has_dist": s["has_dist"], "stale": s["stale"], "built_at": s["built_at"]}}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def register_build() -> dict:
    from database import db
    r = running()
    now = _now()
    prev = await db[COLL].find_one({"env": r["env"]}, {"_id": 0}) or {}
    same_code = bool(prev.get("commit_full")) and prev.get("commit_full") == r["commit_full"] and prev.get("stamp") == r["stamp"]
    deployed_at = prev.get("deployed_at") if same_code and prev.get("deployed_at") else now  # a restart is not a deploy
    await db[COLL].update_one({"env": r["env"]}, {"$set": {**r, "started_at": now, "last_seen": now, "deployed_at": deployed_at}, "$inc": {"boots": 1}}, upsert=True)
    latest = await db[COLL].find_one({"env": _LATEST}, {"_id": 0})
    if not latest or (latest.get("stamp") or "") < r["stamp"]:
        await db[COLL].update_one({"env": _LATEST}, {"$set": {**r, "env": _LATEST, "seen_env": r["env"], "recorded_at": now}}, upsert=True)
    return r


async def heartbeat_loop() -> None:
    """pt.440 — keep this server's registry row warm (last_seen + current screens state) so the dashboard can say "alive 3 min ago"."""
    from database import db
    while True:
        await asyncio.sleep(HEARTBEAT_S)
        try:
            await db[COLL].update_one({"env": env_name()}, {"$set": {**running(), "last_seen": _now()}}, upsert=True)
        except Exception as e:  # noqa: BLE001
            logger.warning("[build] heartbeat skipped: %s", e)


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


async def deploy_status() -> dict:
    """pt.440 — the Admin Portal dashboard card: what production runs, when it was deployed, and whether it is the latest saved code."""
    from database import db
    here = env_name()
    now = _now()
    docs = {d["env"]: d async for d in db[COLL].find({"env": {"$in": ["production", "preview"]}}, {"_id": 0})}
    docs[here] = {**docs.get(here, {}), **running(), "last_seen": now}  # this server: live values
    prod = docs.get("production")
    prev = docs.get("preview")
    latest = ({"commit": prev.get("commit"), "commit_full": prev.get("commit_full"), "commit_time": prev.get("commit_time"),
               "label": prev.get("label"), "stamp": prev.get("stamp"), "seen_at": prev.get("last_seen")} if prev and prev.get("commit_full") else None)
    prod_commit = (prod or {}).get("commit_full") or (prod or {}).get("commit") or ""
    behind_by = None
    if not prod:
        verdict, hint = "unknown", "Production has not reported yet — every server registers itself when it starts; deploy this code once and the card fills in."
    elif (prod.get("proc") or {}).get("has_dist") is False:
        verdict, hint = "screens-missing", "Procurement screens are missing on production — Save to GitHub and let Render redeploy the backend (the screens ship pre-compiled with it)."
    elif latest and prod_commit and not latest["commit_full"].startswith(prod_commit):
        verdict, hint = "behind", "Production runs older code than the latest saved — Save to GitHub; Render redeploys the backend automatically (≈3–5 min), then this card turns green."
        if here == "preview":
            n = _git("rev-list", "--count", f"{prod_commit}..HEAD")
            behind_by = int(n) if n.isdigit() else None
    elif (prod.get("proc") or {}).get("stale"):
        verdict, hint = "screens-stale", "Production's procurement screens were built from older source — rebuild them (yarn build), save and redeploy."
    else:
        verdict, hint = "current", "Production runs the latest saved code."
    return {"here": here, "now": now, "production": prod, "preview": prev, "latest": latest, "verdict": verdict, "behind_by": behind_by, "hint": hint}
