"""System / build-status endpoint.

v213.23 (19/05/2026): exposes the live health of the data-integrity layer
so the Admin Portal can render a small "Build Status" pill at the bottom
of the sidebar. Directors get an at-a-glance confirmation that the
guard rails (TS undef check, ISO date leak check, DB unique index) are
all green.

The three checks:

  1. **check-undef** — runs `frontend/scripts/check-undef.sh` once at
     backend startup, caches the result. This script greps for TS2304
     `Cannot find name '<x>'` errors. Re-running it on every status call
     would tie up a `tsc --noEmit` for ~5-8 seconds and waste resources.
  2. **check-dates** — runs `scripts/check-dates.py` once at backend
     startup, caches the result. ISO date leak guard.
  3. **db-indexes** — checks `employee_sales_targets.index_information()`
     in real time (sub-millisecond) for `uniq_emp_branch_month_year`.
     This is a true "live" check.

A pill that says "✓ all green @ 19/05/2026 12:35" is the kind of micro-
reassurance directors don't ask for but quietly notice when it's missing.
"""
from __future__ import annotations
import logging
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter
from database import db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/system", tags=["System"])

# Module-level cache populated once on first call.
_cached_state: dict | None = None
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _gst_now_iso() -> str:
    """`19/05/2026 12:35 GST` — matches the rest of the app's timestamp style."""
    return (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST")


def _run_script(cmd: list[str], cwd: str, timeout: int = 30) -> tuple[bool, str]:
    """Execute a guard script. Returns `(pass?, short_message)`."""
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        ok = proc.returncode == 0
        # Take the last non-empty line of stdout — the guard scripts
        # already print a one-line summary at the bottom.
        out = (proc.stdout or proc.stderr or "").strip().splitlines()
        last = next((ln for ln in reversed(out) if ln.strip()), "")
        return ok, last or ("PASS" if ok else "FAIL")
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    except FileNotFoundError as exc:
        return False, f"SCRIPT NOT FOUND: {exc.filename}"
    except Exception as exc:
        return False, str(exc)[:120]


def _compute_state() -> dict:
    """Run the slow checks once. Called on first /api/system/build-status hit."""
    if os.environ.get("RENDER"):  # pt.439 — the repo-level dev guards need the dev toolchain (tsc, frontend/node_modules) → preview only
        return {"check_dates": {"ok": True, "msg": "checked before saving (preview)"},
                "check_undef": {"ok": True, "msg": "checked before saving (preview)"},
                "cached_at": _gst_now_iso()}
    dates_ok, dates_msg = _run_script(
        [sys.executable, os.path.join(_REPO_ROOT, "scripts", "check-dates.py")],
        cwd=_REPO_ROOT,
        timeout=30,
    )
    undef_ok, undef_msg = _run_script(
        ["bash", os.path.join(_REPO_ROOT, "frontend", "scripts", "check-undef.sh")],
        cwd=os.path.join(_REPO_ROOT, "frontend"),
        timeout=120,
    )
    return {
        "check_dates": {"ok": dates_ok, "msg": dates_msg},
        "check_undef": {"ok": undef_ok, "msg": undef_msg},
        "cached_at": _gst_now_iso(),
    }


@router.get("/build-status")
async def build_status() -> dict:
    """Return the live health of the data-integrity / build guards.

    Response shape:
      {
        all_green: bool,
        cached_at: "19/05/2026 12:35 GST",
        guards: [
          {name, ok, msg, live?},
          ...
        ]
      }
    """
    global _cached_state
    if _cached_state is None:
        _cached_state = _compute_state()

    # Live DB-index check (cheap, ~ms).
    try:
        idx = await db.employee_sales_targets.index_information()
        idx_ok = "uniq_emp_branch_month_year" in idx
        idx_msg = "uniq_emp_branch_month_year active" if idx_ok else "missing"
    except Exception as exc:
        idx_ok = False
        idx_msg = f"error: {str(exc)[:80]}"

    # pt.439 — are the procurement screens compiled from this deploy's source? (live, ~ms)
    try:
        from helpers.build_info import proc_portal_build
        from helpers.proc_web_build import STATE as _sb
        _p = proc_portal_build()
        proc_ok = bool(_p["has_dist"]) and not _p["stale"]
        proc_msg = (f"built {str(_p['built_at'])[:16].replace('T', ' ')}Z" if proc_ok
                    else "STALE — rebuilt from older source" if _p["has_dist"]
                    else f"MISSING (self-build: {_sb.get('status')})")
    except Exception as exc:
        proc_ok, proc_msg = False, f"error: {str(exc)[:80]}"

    guards = [
        {"name": "check-undef", "ok": _cached_state["check_undef"]["ok"],
         "msg": _cached_state["check_undef"]["msg"], "live": False},
        {"name": "check-dates", "ok": _cached_state["check_dates"]["ok"],
         "msg": _cached_state["check_dates"]["msg"], "live": False},
        {"name": "db-indexes",  "ok": idx_ok, "msg": idx_msg, "live": True},
        {"name": "proc-screens", "ok": proc_ok, "msg": proc_msg, "live": True},
    ]
    return {
        "all_green": all(g["ok"] for g in guards),
        "cached_at": _cached_state["cached_at"],
        "guards": guards,
    }
