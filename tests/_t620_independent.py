"""pt.620 — independent angles (not covered or lightly covered by t620_head_left_reasons.py).
QA only. Uses QA fixtures QA620H/QA620S/'QA620 STORE' from the author suite (helpers switch them on/off; nothing deleted).
Run ONE AT A TIME with the author suites.
Run:  python3 /app/tests/_t620_independent.py
"""
import asyncio
import sys
import time
from datetime import datetime, timezone

import requests

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t620_head_left_reasons as t  # noqa: E402

db, BASE = t.db, t.BASE
HEAD, STAFF, STORE = t.HEAD, t.STAFF, t.STORE
KEY = t.KEY
STD = t.STD
OK = []


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  → {str(extra)[:500]}"), flush=True)


def put(path, h, body=None):
    return requests.put(BASE + path, headers=h, json=body or {}, timeout=60)


def save(h, items):
    return requests.put(BASE + "/view-as/reasons", headers=h, json={"reasons": items}, timeout=60)


def js(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"_text": r.text[:200]}


# ── Reason List Editor edge cases ─────────────────────────────────────
def reasons_edges(A):
    # restore standard so we have known baseline
    save(A, STD)

    # 1) exact boundaries: 3-char and 80-char accepted
    r = save(A, ["abc", "x" * 80, "Mid reason"])
    check("boundary: a reason of exactly 3 and one of exactly 80 letters is accepted", r.status_code == 200 and js(r)["reasons"] == ["abc", "x" * 80, "Mid reason"], js(r))

    # 2) exactly 12 reasons accepted (upper bound)
    r = save(A, [f"Reason number {i+1}" for i in range(12)])
    check("boundary: exactly 12 reasons accepted", r.status_code == 200 and len(js(r)["reasons"]) == 12, (r.status_code, len(js(r).get("reasons") or [])))

    # 3) missing 'reasons' key in body → 422
    r = requests.put(BASE + "/view-as/reasons", headers=A, json={}, timeout=30)
    check("PUT without a 'reasons' key is refused by the model", r.status_code in (400, 422), (r.status_code, js(r)))

    # 4) 'reasons' set to null → 422
    r = requests.put(BASE + "/view-as/reasons", headers=A, json={"reasons": None}, timeout=30)
    check("PUT with reasons=null is refused by the model", r.status_code in (400, 422), (r.status_code, js(r)))

    # 5) 'reasons' with wrong type (string instead of list) → 422
    r = requests.put(BASE + "/view-as/reasons", headers=A, json={"reasons": "a string"}, timeout=30)
    check("PUT with reasons as a string (not a list) is refused", r.status_code in (400, 422), (r.status_code, js(r)))

    # 6) 'reasons' with non-string items → 422 or 400
    r = requests.put(BASE + "/view-as/reasons", headers=A, json={"reasons": [1, 2, 3]}, timeout=30)
    check("PUT with number items is refused", r.status_code in (400, 422), (r.status_code, js(r)))

    # 7) only-whitespace reasons dropped (same as blank rows)
    r = save(A, ["Valid one", "   ", "\t  ", "Valid two"])
    check("only-whitespace rows are dropped like blank rows", r.status_code == 200 and js(r)["reasons"] == ["Valid one", "Valid two"], js(r))

    # 8) case is kept exactly (not uppercased)
    r = save(A, ["Mixed CaSe reason here", "lowercase reason please"])
    check("the saved text keeps its capitals / lower-case exactly", js(r)["reasons"] == ["Mixed CaSe reason here", "lowercase reason please"], js(r))

    # 9) unicode / arabic / emoji preserved (as long as length counts match)
    unicode_reason = "تدقيق المخزن — عربي"
    r = save(A, [unicode_reason, "With emoji 🔍 check"])
    check("unicode and emoji are kept exactly", r.status_code == 200 and js(r)["reasons"] == [unicode_reason, "With emoji 🔍 check"], js(r))

    # 10) duplicates differing only by trailing whitespace / case
    r = save(A, ["Audit check", "AUDIT CHECK"])
    check("same reason twice (case-insensitive) is refused", r.status_code == 400 and "twice" in js(r).get("detail", ""), js(r))
    r = save(A, ["Audit check", "  Audit check  "])
    check("same reason twice (whitespace-equivalent) is refused", r.status_code == 400 and "twice" in js(r).get("detail", ""), js(r))

    # 11) 2-char after trim is still refused
    r = save(A, ["   ok   "])
    check("a trimmed 2-letter reason is still refused", r.status_code == 400 and "3 to 80" in js(r).get("detail", ""), js(r))

    # 12) Only allowed method; POST / DELETE should be 405
    rp = requests.post(BASE + "/view-as/reasons", headers=A, json={"reasons": ["Not allowed"]}, timeout=30)
    rd = requests.delete(BASE + "/view-as/reasons", headers=A, timeout=30)
    check("POST / DELETE /view-as/reasons are not allowed (405 / 403 / 404)", rp.status_code in (400, 404, 405) and rd.status_code in (400, 403, 404, 405), (rp.status_code, rd.status_code))

    # 13) GET /view-as/access includes 'reasons' key for a viewer
    save(A, STD)
    d = js(requests.get(BASE + "/view-as/access", headers=A, timeout=30))
    check("GET /view-as/access includes the current ready reasons", d.get("reasons") == STD, d.get("reasons"))


# ── Head Left Alert — extra angles ────────────────────────────────────
def head_left_edges(A, M):
    # 1) PUT /users/{id} with is_active:false has NO is_active field in model → cannot switch off → no alert.
    # (briefing: 'PUT /api/users/{id} can never switch anybody off')
    t.back_on()
    time.sleep(1)
    before = len(t.alerts())
    r = put(f"/users/{HEAD}", A, {"is_active": False})
    time.sleep(3)
    still_active = (db.users.find_one({"employee_id": HEAD}, {"_id": 0, "is_active": 1}) or {}).get("is_active")
    check("PUT /api/users/{id} with is_active:false does NOT switch off and raises no alert",
          still_active is True and len(t.alerts()) == before, (r.status_code, still_active, before, len(t.alerts())))

    # 2) Re-enable then disable again → NEW alert row (each switch-off is a fresh event)
    t.back_on()
    time.sleep(1)
    before = len(t.alerts())
    r = put(f"/employees/{HEAD}/full", A, {"is_active": False})
    for _ in range(40):
        if len(t.alerts()) > before:
            break
        time.sleep(0.5)
    after_first = len(t.alerts())
    check("re-enabling then disabling again creates a new alert", r.status_code == 200 and after_first == before + 1, (r.status_code, before, after_first))
    r2 = put(f"/employees/{HEAD}/full", A, {"is_active": False})
    time.sleep(3)
    check("…saving an already-off record again adds nothing", r2.status_code == 200 and len(t.alerts()) == after_first, (r2.status_code, after_first, len(t.alerts())))

    # 3) alert record has an `id`, `at`, `name`, `by_name`, `title`, `message`
    a = t.alerts()[-1]
    required = {"id", "at", "employee_id", "name", "posts", "title", "message", "by", "by_name", "qa", "rows"}
    check("alert row carries every needed field", required <= set(a.keys()), sorted(set(a.keys())))

    # 4) GET /branches/head-check: only Director/Manager slots, each with why='left'
    hc = [(x["branch"], x["slot"], x["employee_id"], x["why"]) for x in js(requests.get(BASE + "/branches/head-check", headers=A, timeout=30)).get("issues") or [] if x.get("branch") == STORE]
    check("Branch head-check: both posts of QA620 STORE show 'left'", sorted(hc) == [(STORE, "Director", HEAD, "left"), (STORE, "Manager", HEAD, "left")], hc)

    # 5) manager (9011) is refused by every switch-off endpoint
    t.back_on()
    time.sleep(1)
    r = put(f"/employees/{HEAD}/full", M, {"is_active": False})
    check("manager cannot switch off via employees/{id}/full", r.status_code == 403, (r.status_code, js(r)))
    still = (db.users.find_one({"employee_id": HEAD}, {"_id": 0, "is_active": 1}) or {}).get("is_active")
    check("…and the head is still active", still is True, still)


async def inproc_edges():
    from helpers import head_left

    # posts_of: if the store's metadata.is_active == False, posts are not reported
    saved = db.masters.find_one({"item_id": "qa620-store"}, {"_id": 0})
    try:
        db.masters.update_one({"item_id": "qa620-store"}, {"$set": {"metadata.is_active": False, "master_type": "branch"}})
        p = await head_left.posts_of(HEAD)
        check("posts_of: an inactive store does not report its posts", p == [], p)
    finally:
        if saved:
            db.masters.replace_one({"item_id": "qa620-store"}, saved)

    # texts: one post, one store, no actor → no 'by', singular grammar
    tx = head_left.texts({"employee_id": "777", "name": "SAMPLE"}, [{"slot": "Director", "store": "ALPHA"}])
    msg = tx["message"]
    check("texts (single store, no actor): no 'by' clause, singular slot",
          tx["title"] == "Store head has left — ALPHA" and "Director of ALPHA" in msg and " by " not in msg.split("UAE", 1)[1], tx)

    # texts: two stores, same slot — 'and' between
    tx2 = head_left.texts({"employee_id": "777", "name": "SAMPLE"}, [{"slot": "Director", "store": "ALPHA"}, {"slot": "Director", "store": "BETA"}])
    check("texts (two stores, one slot): 'ALPHA and BETA' / one slot heading", "Store head has left — ALPHA and BETA" == tx2["title"] and "Director of ALPHA and BETA" in tx2["message"], tx2)

    # texts: WhatsApp payload ends with the link; HTML has a 'Open Branch Management' button
    check("texts: WhatsApp text has the branches link, HTML has the Open Branch Management button",
          tx["wa"].endswith("/api/portal?page=branches") and "Open Branch Management" in tx["html"], tx["wa"][-80:])

    # people(True) returns the QA admin only (id==9001 per helpers.admin_alerts.qa_admin_id)
    qa_ppl = await head_left.people(True)
    check("people(True) → QA admin only", [p["employee_id"] for p in qa_ppl] == ["9001"], qa_ppl)

    # people(False) excludes test accounts and includes 007
    rpl = await head_left.people(False)
    ids = {p["employee_id"] for p in rpl}
    check("people(False) excludes test accounts and includes 007", "007" in ids and not any(((db.users.find_one({'employee_id': i}, {'_id': 0, 'is_test_account': 1}) or {}).get('is_test_account')) is True for i in ids), sorted(ids))


def main():
    orig = db.settings.find_one({"setting_type": KEY})
    try:
        A, M = t.login("9001"), t.login("9011")
        if orig and orig.get("reasons") != STD:
            db.settings.update_one({"setting_type": KEY}, {"$unset": {"reasons": ""}})
        reasons_edges(A)
        t.fixtures(True)
        head_left_edges(A, M)
        asyncio.run(inproc_edges())
    finally:
        # ALWAYS restore the standard list and switch fixtures off
        try:
            A
        except NameError:
            A = t.login("9001")
        save(A, STD)
        t.fixtures(False)
        if orig:
            db.settings.replace_one({"setting_type": KEY}, orig)
        else:
            db.settings.update_one({"setting_type": KEY}, {"$unset": {"reasons": "", "changed_by": "", "changed_by_name": "", "changed_at": ""}})
    print(f"\n{sum(OK)}/{len(OK)} passed")
    sys.exit(0 if all(OK) and OK else 1)


if __name__ == "__main__":
    main()
