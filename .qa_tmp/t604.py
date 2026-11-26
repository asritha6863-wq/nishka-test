"""pt.604 — Shared mobiles list + switch off a duplicate. Temp users QA604A/B/C (not QA test accounts so they show up), self-cleaning."""
import asyncio
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
from fastapi import HTTPException  # noqa: E402
from starlette.requests import Request  # noqa: E402

from database import db  # noqa: E402

FAILS = []
IDS = ["QA604A", "QA604B", "QA604C"]


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n, "" if c else x, flush=True)
    if not c:
        FAILS.append(n)


def req(actor):
    r = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})
    r.state.auth_user = actor
    return r


async def expect(coro, code):
    try:
        await coro
        return False
    except HTTPException as e:
        return e.status_code == code


async def main():
    from routes import shared_mobiles as sm
    await db.users.delete_many({"employee_id": {"$in": IDS}})
    base = {"is_active": True, "role": "employee", "designation": "QA", "department": "QA", "branch_id": "HO"}
    await db.users.insert_many([
        {**base, "employee_id": "QA604A", "name": "QA604 ALPHA", "official_mobile": "0500000604"},
        {**base, "employee_id": "QA604B", "name": "QA604 BRAVO", "mobile_number": "500000604"},
        {**base, "employee_id": "QA604C", "name": "QA604 CHARLIE", "official_mobile": "0500000699", "personal_mobile": "+971500000604"}])
    hr = {"employee_id": "110", "name": "JIJI", "role": "hr"}
    try:
        ok("employee 9013 is refused", await expect(sm.list_shared(req({"employee_id": "9013", "role": "employee"})), 403))
        ok("not signed in is refused", await expect(sm.list_shared(req({})), 401))
        for who in ({"employee_id": "007", "role": "coo"}, {"employee_id": "X1", "role": "manager", "is_admin": True}, hr):
            r = await sm.list_shared(req(who))
            ok(f"{who['employee_id']} can open the list", r["mode"] == "messages")
        r = await sm.list_shared(req(hr), mode="messages")
        g = next((g for g in r["groups"] if g["number"].endswith("500000604")), None)
        ok("messages mode: A + B share the number (C's messages go elsewhere)", g and {p["employee_id"] for p in g["people"]} == {"QA604A", "QA604B"}, g)
        ok("0500000604 / 500000604 normalise to one number", g and g["number"] == "+971500000604", g and g["number"])
        ok("field shown", g and {p["field"] for p in g["people"]} == {"Official mobile", "Mobile number"}, g)
        ok("real data: 002 / 007 / superadmin group is listed", any({"002", "007", "superadmin"} <= {p["employee_id"] for p in x["people"]} for x in r["groups"]))
        trio = next(x for x in r["groups"] if "007" in {p["employee_id"] for p in x["people"]})
        lk = {p["employee_id"]: p["locked"] for p in trio["people"]}
        ok("owner 007 + superadmin are locked; MD 002 locked for HR", lk["007"] == "Locked — owner login" and lk["superadmin"] and lk["002"] == "Locked — ask Super Admin", lk)
        r7 = await sm.list_shared(req({"employee_id": "007", "role": "coo"}))
        t7 = next(x for x in r7["groups"] if "007" in {p["employee_id"] for p in x["people"]})
        ok("007 may switch off MD 002 (own record locked)", {p["employee_id"]: p["locked"] for p in t7["people"]} == {"002": "", "007": "Your own record", "superadmin": "Locked — owner login"}, t7)
        ra = await sm.list_shared(req(hr), mode="all")
        ga = next((g for g in ra["groups"] if g["number"] == "+971500000604"), None)
        ok("all-fields mode adds C (personal mobile)", ga and {p["employee_id"] for p in ga["people"]} == {"QA604A", "QA604B", "QA604C"}, ga)
        ok("all-fields mode flags which number messages use", ga and {p["employee_id"]: p["used_for_messages"] for p in ga["people"]} == {"QA604A": True, "QA604B": True, "QA604C": False}, ga)
        ok("all-fields mode finds at least as many as messages mode", ra["numbers"] >= r["numbers"])
        # switch off
        ok("own record is refused", await expect(sm.switch_off(sm.SwitchOffIn(employee_id="QA604A", number="+971500000604"), req({"employee_id": "QA604A", "role": "hr"})), 400))
        ok("superadmin is refused", await expect(sm.switch_off(sm.SwitchOffIn(employee_id="superadmin", number=trio["number"]), req(hr)), 400))
        ok("a record not in that group is refused", await expect(sm.switch_off(sm.SwitchOffIn(employee_id="QA604A", number="+971500000699"), req(hr)), 400))
        ok("employee cannot switch off", await expect(sm.switch_off(sm.SwitchOffIn(employee_id="QA604B", number="+971500000604"), req({"employee_id": "9013", "role": "employee"})), 403))
        res = await sm.switch_off(sm.SwitchOffIn(employee_id="QA604B", number="+971500000604", reason="QA604 duplicate"), req(hr))
        ok("HR switches off B", res["ok"] and "switched off" in res["message"], res)
        b = await db.users.find_one({"employee_id": "QA604B"})
        ok("B is soft-off (kept, is_active false, who + why)", b and b["is_active"] is False and b["deactivated_by"]["employee_id"] == "110" and b["deactivated_reason"] == "QA604 duplicate" and b["deactivated_via"] == "shared_mobiles", b)
        aud = await db.audit_log.find_one({"action": "shared_mobile_switch_off", "details": {"$regex": "QA604B"}})
        ok("audit log entry", aud and "QA604 ALPHA" in aud["details"], aud)
        r2 = await sm.list_shared(req(hr), mode="messages")
        ok("messages mode: group gone after the switch-off", not any(g["number"] == "+971500000604" for g in r2["groups"]))
        ok("switching off again says not active", await expect(sm.switch_off(sm.SwitchOffIn(employee_id="QA604B", number="+971500000604"), req(hr)), 404))
        ok("switched-off list shows B", any(o["employee_id"] == "QA604B" and o["by"] == "JIJI" and o["reason"] == "QA604 duplicate" for o in r2["switched_off"]), r2["switched_off"])
        ok("employee cannot enable", await expect(sm.enable_again(sm.EnableIn(employee_id="QA604B"), req({"employee_id": "9013", "role": "employee"})), 403))
        ok("enable refuses a record not switched off here", await expect(sm.enable_again(sm.EnableIn(employee_id="QA604A"), req(hr)), 404))
        en = await sm.enable_again(sm.EnableIn(employee_id="QA604B"), req(hr))
        b = await db.users.find_one({"employee_id": "QA604B"})
        ok("enable again: active, switch-off marks cleared", en["ok"] and b["is_active"] is True and "deactivated_via" not in b and b["reactivated_by"]["employee_id"] == "110", b)
        r3 = await sm.list_shared(req(hr))
        ok("group is back, B no longer in switched-off list", any(g["number"] == "+971500000604" for g in r3["groups"]) and not any(o["employee_id"] == "QA604B" for o in r3["switched_off"]))
        ok("enable audited", await db.audit_log.find_one({"action": "shared_mobile_enable", "details": {"$regex": "QA604B"}}) is not None)
    finally:
        await db.users.delete_many({"employee_id": {"$in": IDS}})
        await db.audit_log.delete_many({"action": {"$in": ["shared_mobile_switch_off", "shared_mobile_enable"]}, "details": {"$regex": "QA604"}})
    print("FAILS:", FAILS)


asyncio.run(main())
