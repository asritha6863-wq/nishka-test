"""pt.586 UI seed: 2 QA TEST tickets by 9001 (ids → /tmp/pt586_ui.json). `--remove` bulk-deletes them and drops their backups."""
import asyncio, json, os, sys
import requests
from dotenv import dotenv_values
env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
tok = requests.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": env["QA_ADMIN_PASSWORD"]}, timeout=60).json()["access_token"]
H = {"Authorization": f"Bearer {tok}"}
F = "/tmp/pt586_ui.json"
if "--remove" in sys.argv:
    ids = json.load(open(F)) if os.path.exists(F) else []
    live = [t for t in ids if requests.get(f"{BASE}/api/tickets/{t}", headers=H, timeout=60).status_code == 200]
    if live:
        print(requests.post(f"{BASE}/api/tickets/bulk-delete", json={"ticket_ids": live, "confirm": f"DELETE {len(live)}", "reason": "QA pt586 UI"}, headers=H, timeout=120).json())
    from motor.motor_asyncio import AsyncIOMotorClient

    async def rm():
        db = AsyncIOMotorClient(env["MONGO_URL"])[env["DB_NAME"]]
        for t in ids:
            r = await db.tickets_deleted.delete_many({"ticket_id": t, "title": {"$regex": "QA-TEST-586"}})
            print(t, "backup removed", r.deleted_count)
    asyncio.run(rm())
    sys.exit()
ids = []
for i in (1, 2):
    body = {"category": "it_hardware", "type_code": "ITH004", "title": f"QA-TEST-586 UI {i}", "description": "QA pt586 UI check - ignore", "priority": "low", "store_id": "HO", "is_test": True}
    d = requests.post(f"{BASE}/api/tickets", params={"created_by": "9001"}, json=body, headers=H, timeout=120).json()
    ids.append(d.get("ticket_id") or (d.get("ticket") or {}).get("ticket_id"))
json.dump(ids, open(F, "w"))
print(ids)
