"""pt.594 UI seed — QA tickets for the portal desk + the app's Finish (before/after) flow + a temp leaderboard row.
python3 seed594.py   → seed      python3 seed594.py --remove   → clean (ALWAYS run after UI tests)."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

TIDS = ["TKT-QA594-UI-01", "TKT-QA594-UI-02", "TKT-QA594-UI-03", "TKT-QA594-UI-04"]
LB_T, LB_U = "TKT-QA594-UI-LB", "QA594UI"


async def remove():
    for t in TIDS + [LB_T]:
        for col in ("tickets", "ticket_activity", "ticket_comments", "ticket_confirm_tokens"):
            await db[col].delete_many({"ticket_id": t})
        await db.notifications.delete_many({"reference_id": t})
    await db.users.delete_many({"employee_id": LB_U})
    print("removed", TIDS + [LB_T])


async def seed():
    await remove()
    now = datetime.now(timezone.utc)
    base = {"description": "QA test ticket for pt.594 UI.", "category": "it_hardware", "type_code": "ITH001", "type_name": "PRINTER ISSUE", "priority": "medium", "is_test": True,
            "created_by": "9013", "created_by_name": "QA-STAFF (TEST)", "routed_to_department": "IT", "department": "IT", "store_id": "BARSHA", "store_name": "BARSHA",
            "created_at": now - timedelta(hours=30), "updated_at": now, "attachments": [], "escalation_level": 1}
    await db.tickets.insert_one({**base, "ticket_id": TIDS[0], "title": "QA594 UI finish with before/after", "status": "in_progress", "assigned_to": "9001",
                                 "assigned_to_name": "QA-ADMIN (TEST)", "assigned_at": now - timedelta(hours=29), "started_at": now - timedelta(hours=2), "started_by": "9001"})
    await db.tickets.insert_one({**base, "ticket_id": TIDS[1], "title": "QA594 UI desk remind / escalate / reassign", "status": "assigned", "assigned_to": "9001",
                                 "assigned_to_name": "QA-ADMIN (TEST)", "assigned_at": now - timedelta(hours=26)})
    await db.tickets.insert_one({**base, "ticket_id": TIDS[2], "title": "QA594 UI approve on behalf", "status": "pending_approval", "pending_approval_by": "9011",
                                 "pending_approval_by_name": "QA-MANAGER (TEST)"})
    await db.users.insert_one({"employee_id": LB_U, "name": "QA594 UI TEMP IT", "role": "it_engineer", "is_active": True})
    await db.tickets.insert_one({"ticket_id": LB_T, "title": "QA594 leaderboard row", "status": "closed", "store_rating": 5, "rated_at": now, "store_confirmed_at": now,
                                 "resolved_by": LB_U, "resolved_by_name": "QA594 UI TEMP IT", "assigned_to": LB_U, "created_at": now, "store_id": "BARSHA"})
    # UI-04: finished with real BEFORE / AFTER pictures (uploaded through the API) → shows in the gallery
    import base64, io, re, httpx
    from PIL import Image
    BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
    PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
    await db.tickets.insert_one({**base, "ticket_id": TIDS[3], "title": "QA594 UI gallery fix", "status": "in_progress", "assigned_to": "9001", "assigned_to_name": "QA-ADMIN (TEST)",
                                 "assigned_at": now, "started_at": now, "started_by": "9001"})
    async with httpx.AsyncClient(timeout=120) as c:
        A = {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": "9001", "password": PWD})).json()["access_token"]}
        ids = []
        for n, col in ((1, (220, 38, 38)), (2, (5, 150, 105))):
            b = io.BytesIO()
            Image.new("RGB", (120, 90), col).save(b, "PNG")
            r = await c.post(f"{BASE}/api/tickets/{TIDS[3]}/attachments/base64?uploaded_by=9001", json={"filename": f"shot{n}.png", "content_type": "image/png", "base64_data": base64.b64encode(b.getvalue()).decode()}, headers=A)
            ids.append(r.json()["attachment"]["attachment_id"])
        r = await c.post(f"{BASE}/api/tickets/{TIDS[3]}/resolve?resolved_by=9001&resolution_notes=Printer%20driver%20reinstalled&before_photo={ids[0]}&after_photo={ids[1]}", headers=A)
        print("UI-04 finished:", r.status_code)
    print("seeded", TIDS + [LB_T])


if __name__ == "__main__":
    asyncio.run(remove() if "--remove" in sys.argv else seed())
