"""pt.597 checks — module tutorials: who sees which guide · open / progress / finished · images need sign-in · PDF / PowerPoint only for
HR / admins (all 4 languages) · send (QA sender reaches QA accounts only) · who opened · remind · notifications · the old open manual link.
QA data only; cleans up its own views / sends / downloads / notifications."""
import asyncio
import io
import re
import sys

import httpx

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from database import db  # noqa: E402

BASE = re.search(r"REACT_APP_BACKEND_URL=(\S+)", open("/app/frontend/.env").read()).group(1)
PWD = re.search(r"QA_ADMIN_PASSWORD=(\S+)", open("/app/backend/.env").read()).group(1).strip('"')
QA = ["9001", "9011", "9012", "9013"]
FAILS, SENDS = [], []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


async def login(c, eid):
    return {"Authorization": "Bearer " + (await c.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PWD})).json()["access_token"]}


async def clean():
    await db.tutorial_views.delete_many({"employee_id": {"$in": QA}})
    if SENDS:
        await db.tutorial_sends.delete_many({"send_id": {"$in": SENDS}})
    await db.tutorial_downloads.delete_many({"employee_id": "9001"})
    await db.notifications.delete_many({"reference_type": "tutorial", "recipient_employee_id": {"$in": QA}})


async def main():
    from helpers.tutorial_content import TUTORIALS
    await clean()
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            A, M, S = await login(c, "9001"), await login(c, "9011"), await login(c, "9013")
            r = await c.get(f"{BASE}/api/tutorials", headers=S)
            keys = [t["key"] for t in r.json()["tutorials"]]
            ok("staff sees only their modules (no procurement)", r.status_code == 200 and "tickets" in keys and "procurement" not in keys and r.json()["can_manage"] is False, keys)
            r = await c.get(f"{BASE}/api/tutorials", headers=M)
            ok("manager sees procurement too, cannot manage", "procurement" in [t["key"] for t in r.json()["tutorials"]] and r.json()["can_manage"] is False)
            r = await c.get(f"{BASE}/api/tutorials?lang=ml", headers=A)
            ok("admin sees all 5 + can manage, titles in Malayalam", len(r.json()["tutorials"]) == 5 and r.json()["can_manage"] and any(re.search("[\u0d00-\u0d7f]", t["title"]) for t in r.json()["tutorials"]))
            r = await c.get(f"{BASE}/api/tutorials/procurement", headers=S)
            ok("staff cannot open the procurement guide", r.status_code == 403, r.status_code)
            r = await c.get(f"{BASE}/api/tutorials/tickets?lang=tl", headers=S)
            d = r.json()
            ok("open in Tagalog (ready, labels kept)", r.status_code == 200 and d["lang"] == "tl" and not d["translating"] and "[[Submit Ticket]]" in d["steps"][5]["body"], (d.get("lang"), d["steps"][5]["body"][:120]))
            ok("steps carry images + manager tags", d["steps"][0]["image_url"] == "/api/tutorials/img/t1-home.jpg" and d["steps"][7]["who"] == "managers")
            r = await c.get(f"{BASE}/api/tutorials/img/t1-home.jpg")
            ok("image needs sign-in", r.status_code == 401, r.status_code)
            r = await c.get(f"{BASE}/api/tutorials/img/t1-home.jpg", headers=S)
            ok("image for a signed-in person", r.status_code == 200 and r.headers["content-type"] == "image/jpeg")
            r = await c.get(f"{BASE}/api/tutorials/img/..%2F..%2Fserver.py", headers=S)
            ok("no path tricks", r.status_code == 404, r.status_code)
            for st in (3, 99):
                r = await c.post(f"{BASE}/api/tutorials/tickets/progress", json={"step": st, "lang": "tl"}, headers=S)
            v = await db.tutorial_views.find_one({"employee_id": "9013", "key": "tickets"}, {"_id": 0})
            ok("progress → finished at the last step", r.json()["finished"] and v["max_step"] == 10 and v.get("finished_at") and v["lang"] == "tl", v)
            r = await c.get(f"{BASE}/api/tutorials", headers=S)
            t = next(x for x in r.json()["tutorials"] if x["key"] == "tickets")
            ok("list shows finished", t["finished"] and t["opened"])
            for h, who in ((S, "staff"), (M, "manager")):
                r = await c.get(f"{BASE}/api/tutorials/tickets/download?fmt=pdf&lang=en", headers=h)
                ok(f"{who} cannot download", r.status_code == 403, r.status_code)
            import fitz
            from pptx import Presentation
            for lang in ("en", "ml", "tl", "hi"):
                r = await c.get(f"{BASE}/api/tutorials/attendance/download?fmt=pdf&lang={lang}", headers=A)
                pages = fitz.open(stream=r.content, filetype="pdf").page_count if r.status_code == 200 else 0
                txt = fitz.open(stream=r.content, filetype="pdf")[1].get_text() if pages else ""
                ok(f"PDF {lang}: cover + 8 steps, confidential", r.status_code == 200 and pages == 9 and "Confidential" in txt and "QA-ADMIN" in txt, (r.status_code, pages))
                r = await c.get(f"{BASE}/api/tutorials/attendance/download?fmt=pptx&lang={lang}", headers=A)
                n = len(Presentation(io.BytesIO(r.content)).slides) if r.status_code == 200 else 0
                ok(f"PowerPoint {lang}: 9 slides", r.status_code == 200 and n == 9 and "attachment" in r.headers.get("content-disposition", ""), (r.status_code, n))
            ok("downloads are logged", await db.tutorial_downloads.count_documents({"employee_id": "9001"}) == 8)
            r = await c.post(f"{BASE}/api/tutorials/tickets/send", json={}, headers=A)
            ok("send needs an audience", r.status_code == 400)
            r = await c.post(f"{BASE}/api/tutorials/tickets/send", json={"everyone": True}, headers=S)
            ok("staff cannot send", r.status_code == 403)
            r = await c.post(f"{BASE}/api/tutorials/tickets/send", json={"stores": ["AL QUOZ", "HAMDAN"], "dry_run": True}, headers=A)
            ids = sorted(p["employee_id"] for p in r.json()["people"])
            ok("QA sender reaches QA accounts only", ids == ["9011", "9012", "9013"], ids)
            r = await c.post(f"{BASE}/api/tutorials/procurement/send", json={"everyone": True, "dry_run": True}, headers=A)
            ok("only people who can open the module (procurement: no staff)", "9013" not in [p["employee_id"] for p in r.json()["people"]], r.json())
            r = await c.post(f"{BASE}/api/tutorials/tickets/send", json={"everyone": True, "note": "Please read before Monday"}, headers=A)
            sid = r.json().get("send_id")
            SENDS.append(sid)
            ok("sent to 3", r.status_code == 200 and r.json()["count"] == 3, r.text[:200])
            n = await db.notifications.count_documents({"reference_type": "tutorial", "reference_id": "tickets", "recipient_employee_id": {"$in": ["9011", "9012", "9013"]}})
            ok("app alerts created (open the guide)", n == 3, n)
            r = await c.get(f"{BASE}/api/tutorials/tickets?lang=en&send_id={sid}", headers=M)
            r = await c.get(f"{BASE}/api/tutorials/admin/sends?key=tickets", headers=A)
            s = next(x for x in r.json()["sends"] if x["send_id"] == sid)
            ok("who opened: 2 of 3 (9013 earlier + 9011 now), 1 finished", (s["count"], s["opened"], s["finished"]) == (3, 2, 1), s)
            r = await c.get(f"{BASE}/api/tutorials/admin/sends/{sid}", headers=A)
            ppl = {p["employee_id"]: p for p in r.json()["people"]}
            ok("person list: 9012 not opened, 9013 finished", not ppl["9012"]["opened_at"] and ppl["9013"]["finished_at"] and r.json()["people"][0]["employee_id"] == "9012", r.json()["people"])
            r = await c.post(f"{BASE}/api/tutorials/admin/sends/{sid}/remind", headers=A)
            ok("remind the one who did not open", r.status_code == 200 and r.json()["count"] == 1, r.text[:200])
            r = await c.get(f"{BASE}/api/tutorials/admin/status", headers=A)
            d = r.json()
            ok("status: every language ready", all(all(v == "ready" for v in t["langs"].values()) for t in d["tutorials"]) and "AL QUOZ" in d["stores"], [t["langs"] for t in d["tutorials"]])
            r = await c.get(f"{BASE}/api/tutorials/admin/status", headers=M)
            ok("manager cannot see the admin status", r.status_code == 403)
            r = await c.get(f"{BASE}/api/manual")
            ok("old open manual link only says it moved into the app", r.status_code == 200 and "inside the app" in r.text and "Stock Turn" not in r.text)
            ok("every tutorial image exists", all((s.get("image") == "" or __import__("os").path.exists(f"/app/backend/tutorial_assets/{s['image']}")) for t in TUTORIALS for s in t["steps"]))
    finally:
        await clean()
    print("FAILS:", FAILS)


asyncio.run(main())
