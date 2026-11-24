"""pt.586 — every wipe handler raises 410 as its first statement (called in-process with dummy args; nothing is deleted)."""
import asyncio, sys, inspect
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from fastapi import HTTPException
import routes.reports as R, routes.excel_upload as E, routes.customers as C, routes.crm as CR, routes.scheme_targets as S
import routes.backup as B, routes.auth as A, routes.admin_test_data as AT


class Req:
    headers = {}
    cookies = {}
    state = type("s", (), {})()
    client = None


CALLS = [("reports.clear_all_forms", R.clear_all_forms, ()), ("reports.reset_database", R.reset_database, ()),
         ("excel.clear_all_sales_data", E.clear_all_sales_data, ("YES",)), ("customers.clear_all", C.clear_all_customers, ("YES-CLEAR-ALL",)),
         ("crm.clear_contacts", CR.clear_contacts, (Req(), {"confirm": "CLEAR"})), ("scheme.wipe", S.wipe_scheme_data, (Req(), S.WipeIn(employee_id="9001", confirm="WIPE"))),
         ("backup.sync_from_preview", B.sync_production_data, ("9001",)), ("auth.migrate_data", A.migrate_data, (A.EmergencyResetRequest(secret_key="x"), Req())),
         ("admin_test_data.reset", AT.reset, (AT.ResetIn(dry_run=False, confirm="RESET"), Req()))]


async def main():
    ok = 0
    for name, fn, args in CALLS:
        src = inspect.getsource(fn)
        body = [l.strip() for l in src.split('"""')[-1].splitlines() if l.strip()] if src.count('"""') >= 2 else [l.strip() for l in src.splitlines()[2:] if l.strip()]
        first = body[0] if body else ""
        try:
            await fn(*args)
            print("NOT LOCKED ✗", name)
        except HTTPException as e:
            good = e.status_code == 410 and "Switched off for good" in str(e.detail)
            ok += good
            print("410 ✓" if good else f"✗ {e.status_code}", name, "| first stmt raise:", first.startswith("raise HTTPException(status_code=410"))
    print(f"{ok}/{len(CALLS)} locked")
asyncio.run(main())
