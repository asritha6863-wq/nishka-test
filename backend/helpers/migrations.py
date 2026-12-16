"""Database migrations: small ordered steps that run once at start-up and are remembered in `schema_migrations`.
Add a new step at the END of MIGRATIONS (never edit or reorder old ones). A step must be safe to run twice.
A failing step is logged and retried at the next start; the server keeps running."""
import importlib
import logging
from datetime import datetime, timezone
from database import db
logger = logging.getLogger(__name__)
async def _m001_hr_indexes():
    """Create the HR collections' indexes at start-up instead of on the first request."""
    for mod in ("hr_people", "hr_onboarding", "hr_assets", "hr_complaints", "hr_exits"):
        await importlib.import_module(f"routes.{mod}")._ensure()
MIGRATIONS = [("001_hr_indexes", _m001_hr_indexes)]
async def run_migrations() -> list:
    done = []
    for name, fn in MIGRATIONS:
        if await db.schema_migrations.find_one({"name": name}, {"_id": 1}):
            continue
        try:
            await fn()
            await db.schema_migrations.insert_one({"name": name, "applied_at": datetime.now(timezone.utc).isoformat()})
            done.append(name)
            logger.info("[migrations] applied %s", name)
        except Exception as e:                       # noqa: BLE001
            logger.error("[migrations] %s failed: %s", name, e)
            break                                    # later steps may depend on this one
    return done