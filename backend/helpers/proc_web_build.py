"""pt.438 — the procurement web screens (backend/procurement_web, Vite) are part of the backend and compiled BY the backend:
`build.sh` does it at deploy; this module is the safety net at start-up — if dist is missing or older than the source
(see build_info.proc_portal_build) and Node is available, it compiles in a background thread while the server serves."""
import logging
import os
import shutil
import subprocess
import threading
import time

from helpers.build_info import PROC_DIR, proc_portal_build

logger = logging.getLogger(__name__)
STATE = {"status": "idle", "started_at": None, "finished_at": None, "log": "", "reason": ""}
_lock = threading.Lock()


def _run(cmd: list, timeout: int) -> str:
    r = subprocess.run(cmd, cwd=PROC_DIR, capture_output=True, text=True, timeout=timeout, env={**os.environ, "CI": "1", "NODE_ENV": "production"})
    out = (r.stdout or "")[-4000:] + (r.stderr or "")[-4000:]
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed ({r.returncode}): {out[-1500:]}")
    return out


def _build() -> None:
    yarn = shutil.which("yarn")
    npm = shutil.which("npm")
    if not os.path.isdir(os.path.join(PROC_DIR, "node_modules")):
        STATE["status"] = "installing"
        if yarn:
            try:
                _run([yarn, "install", "--frozen-lockfile", "--non-interactive"], 900)
            except Exception:  # noqa: BLE001
                _run([yarn, "install", "--non-interactive"], 900)
        elif npm:
            _run([npm, "install", "--no-audit", "--no-fund"], 900)
        else:
            raise RuntimeError("neither yarn nor npm found")
    STATE["status"] = "building"
    if yarn:
        STATE["log"] = _run([yarn, "-s", "build"], 600)
    else:
        STATE["log"] = _run([npm, "run", "-s", "build"], 600)


def _worker(reason: str) -> None:
    STATE.update({"status": "starting", "started_at": time.time(), "finished_at": None, "reason": reason, "log": ""})
    try:
        _build()
        info = proc_portal_build()
        STATE["status"] = "done" if not info["stale"] and info["has_dist"] else "done-but-stale"
        logger.info("[proc-web] built procurement screens (%s) → %s", reason, info.get("built_at"))
    except Exception as e:  # noqa: BLE001
        STATE["status"] = "failed"
        STATE["log"] = str(e)[-3000:]
        logger.error("[proc-web] build failed: %s", e)
    finally:
        STATE["finished_at"] = time.time()
        _lock.release()


def ensure_built(force: bool = False) -> dict:
    """Kick a background compile when dist is missing / stale (or forced). Returns the current state immediately."""
    if not os.path.isdir(os.path.join(PROC_DIR, "src")):
        return {**STATE, "status": "no-source"}
    if not (shutil.which("node") or shutil.which("yarn") or shutil.which("npm")):
        return {**STATE, "status": "no-node"}
    info = proc_portal_build()
    reason = "forced" if force else "missing" if not info["has_dist"] else "stale" if info["stale"] else ""
    if not reason:
        return {**STATE, "status": STATE["status"] if STATE["status"] in ("installing", "building", "starting") else "fresh"}
    if not _lock.acquire(blocking=False):
        return {**STATE}
    threading.Thread(target=_worker, args=(reason,), name="proc-web-build", daemon=True).start()
    return {**STATE, "status": "starting", "reason": reason}
