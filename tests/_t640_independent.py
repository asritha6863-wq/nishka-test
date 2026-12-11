"""pt.640 — INDEPENDENT companion. OUTSIDE angle: edge cases of the pure rule, security of the public
audio link, API permissions & wording, Permission Center menu registry, _in_language safety net.
QA data only; no deletes; chatbot settings MUST end as reply_language='english', voice_reply='off'.
Run ALONE (never with t640 / t639 / t638):   python3 /app/tests/_t640_independent.py   (~2 min)."""
import asyncio
import re
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import dotenv_values
from pymongo import MongoClient

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")

env = dotenv_values("/app/backend/.env")
BASE = dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"].rstrip("/")
API = BASE + "/api"
db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
PW = env["QA_ADMIN_PASSWORD"]
FAILS = []


def ok(n, c, x=""):
    print(("PASS " if c else "FAIL ") + n + (f" | {str(x)[:400]}" if x and not c else ""), flush=True)
    if not c:
        FAILS.append(n)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def setting_doc():
    return db.settings.find_one({"setting_type": "ai_assistant"}, {"_id": 0}) or {}


# ───────── 1 · pure rule: uneven_of edge cases ─────────
def rule_part():
    from routes.ticket_workload_alert import uneven_of as U

    def P(**kw):
        return {"employee_id": kw["e"], "name": kw["e"], "open": kw["o"], "away_until": kw.get("a")}

    # 1 single person → no alert
    ok("rule · a single handler is never uneven", U([P(e="A", o=20)]) is None)

    # 2 nobody at work among 'others' (top is only non-leave) → no alert
    r = U([P(e="A", o=20), P(e="B", o=0, a="05/05/2031")])
    ok("rule · the only 'other' is on leave → no alert", r is None, r)

    # 3 exactly twice and 3 more → alert
    r = U([P(e="A", o=6), P(e="B", o=3)])
    ok("rule · 6 vs 3 (exactly 2× and gap 3) → alert", r is not None and r["top"]["employee_id"] == "A", r)

    # 4 twice but gap < 3 (4 vs 2) → no alert
    r = U([P(e="A", o=4), P(e="B", o=2)])
    ok("rule · 4 vs 2 (gap 2, less than 3) → no alert", r is None, r)

    # 5 gap >= 3 but less than twice (5 vs 3) → no alert
    r = U([P(e="A", o=5), P(e="B", o=3)])
    ok("rule · 5 vs 3 (not twice) → no alert", r is None, r)

    # 6 three handlers — 2× the HIGHEST other is enough (everyone else is smaller)
    r = U([P(e="A", o=10), P(e="B", o=4), P(e="C", o=3)])
    ok("rule · 10 vs 4 vs 3 — ≥ 2× the top other (4) and gap ≥ 3 → alert", r is not None and r["top"]["employee_id"] == "A", r)
    # 6b three handlers — 10 vs 6 vs 1: 10 < 2*6 → no alert (even though 10 >> 1)
    r = U([P(e="A", o=10), P(e="B", o=6), P(e="C", o=1)])
    ok("rule · 10 vs 6 vs 1 — not twice the top other (6) → no alert", r is None, r)
    r = U([P(e="A", o=10), P(e="B", o=5), P(e="C", o=2)])
    ok("rule · 10 vs 5 vs 2 — exactly twice the top other → alert", r is not None and r["top"]["employee_id"] == "A", r)

    # 7 tie for top — max() returns one; the other becomes 'the other' with same open → fails 2× test
    r = U([P(e="A", o=10), P(e="B", o=10)])
    ok("rule · two people tied at 10 → no alert", r is None, r)

    # 8 top person is on leave: still the top (others include the rest at work)
    r = U([P(e="A", o=10, a="05/05/2031"), P(e="B", o=1), P(e="C", o=0)])
    ok("rule · top on leave, others at work (1 and 0) → still alert (top 10 vs 1 — gap≥3, ≥2×)",
       r is not None and r["top"]["employee_id"] == "A" and r["top"].get("away_until") == "05/05/2031", r)

    # 9 top is on leave AND others are all on leave → no 'others' at work → no alert
    r = U([P(e="A", o=10, a="05/05/2031"), P(e="B", o=1, a="06/05/2031")])
    ok("rule · top and only other both on leave → no alert", r is None, r)

    # 10 zero opens all round → no alert (top.open 0; 0 >= 2*0 True but gap 0 < 3)
    r = U([P(e="A", o=0), P(e="B", o=0)])
    ok("rule · nobody has any open tickets → no alert", r is None, r)

    # 11 top has 3 and the only other has 0 → gap 3, 3 >= 2*0 True → alert
    r = U([P(e="A", o=3), P(e="B", o=0)])
    ok("rule · 3 vs 0 → alert (edge of the 3-gap)", r is not None, r)

    # 12 top 2 vs other 0 → gap 2 < 3 → no alert
    r = U([P(e="A", o=2), P(e="B", o=0)])
    ok("rule · 2 vs 0 → no alert (gap is only 2)", r is None, r)

    # 13 five handlers, one carries them all
    r = U([P(e="A", o=20), P(e="B", o=5), P(e="C", o=4), P(e="D", o=3), P(e="E", o=2)])
    ok("rule · 20 vs 5/4/3/2 → alert", r is not None and len(r["others"]) == 4, r)
    # 14 same, but B jumps to 11 → 20 < 2*11 → no alert
    r = U([P(e="A", o=20), P(e="B", o=11), P(e="C", o=4), P(e="D", o=3), P(e="E", o=2)])
    ok("rule · 20 vs 11/4/3/2 → no alert (not twice B)", r is None, r)


# ───────── 2 · chatbot settings · permissions & wording ─────────
def settings_part():
    Ad = login("9001")
    before = {k: v for k, v in setting_doc().items() if k not in ("updated_at", "updated_by", "reply_language", "voice_reply")}

    # must start english / off per house rule
    a = requests.get(f"{API}/ai/assistant/access", headers=Ad, timeout=60).json()
    ok("settings · start as reply_language='english' and voice_reply='off'",
       a.get("reply_language") == "english" and a.get("voice_reply") == "off", a)

    # three non-SuperAdmins all refused
    said = {}
    for e in ("9011", "9012", "9013"):
        r = requests.put(f"{API}/ai/assistant/access", headers=login(e), json={"reply_language": "same"}, timeout=60)
        said[e] = r.status_code
    ok("settings · 9011/9012/9013 all refused (403)", said == {"9011": 403, "9012": 403, "9013": 403}, said)

    # unknown values — clear message mentioning the three choices
    r1 = requests.put(f"{API}/ai/assistant/access", headers=Ad, json={"reply_language": "spanish"}, timeout=60)
    r2 = requests.put(f"{API}/ai/assistant/access", headers=Ad, json={"voice_reply": "video"}, timeout=60)
    msg1 = r1.json().get("detail", "")
    msg2 = r2.json().get("detail", "")
    ok("settings · unknown reply_language refused 400 and lists english/same/both",
       r1.status_code == 400 and all(w in msg1 for w in ("english", "same", "both")), (r1.status_code, msg1))
    ok("settings · unknown voice_reply refused 400 and lists off/voice_note/listen_link",
       r2.status_code == 400 and all(w in msg2 for w in ("off", "voice_note", "listen_link")), (r2.status_code, msg2))

    # empty PUT (nothing to change) → 400
    r = requests.put(f"{API}/ai/assistant/access", headers=Ad, json={}, timeout=60)
    ok("settings · empty body 400 'Nothing to change'", r.status_code == 400, (r.status_code, r.text[:200]))

    # mixed valid + invalid → 400 and nothing saved
    r = requests.put(f"{API}/ai/assistant/access", headers=Ad, json={"reply_language": "both", "voice_reply": "xx"}, timeout=60)
    ok("settings · valid + invalid in one body → 400, not applied",
       r.status_code == 400 and setting_doc().get("reply_language") in (None, "english"), (r.status_code, setting_doc().get("reply_language")))

    # single-field update does NOT touch other assistant settings
    r = requests.put(f"{API}/ai/assistant/access", headers=Ad, json={"reply_language": "same"}, timeout=60)
    after = {k: v for k, v in setting_doc().items() if k not in ("updated_at", "updated_by", "reply_language", "voice_reply")}
    ok("settings · one field alone, other assistant settings untouched",
       r.status_code == 200 and after == before and setting_doc().get("reply_language") == "same", (r.status_code, before, after))

    # put back
    r = requests.put(f"{API}/ai/assistant/access", headers=Ad, json={"reply_language": "english", "voice_reply": "off"}, timeout=60)
    ok("settings · put back to english / off", r.status_code == 200 and setting_doc()["reply_language"] == "english" and setting_doc()["voice_reply"] == "off")


# ───────── 3 · public audio endpoint security ─────────
def audio_security_part():
    # unknown 48-hex code → 404
    code = "0" * 48
    r = requests.get(f"{API}/ai/voice/wa/{code}.mp3", timeout=60)
    ok("audio · unknown 48-hex code → 404", r.status_code == 404, r.status_code)

    # wrong extension → 404
    r = requests.get(f"{API}/ai/voice/wa/{code}.wav", timeout=60)
    ok("audio · wrong extension (.wav) → 404", r.status_code == 404, r.status_code)

    # too short (not 48 hex) → 404
    r = requests.get(f"{API}/ai/voice/wa/abc.mp3", timeout=60)
    ok("audio · short name → 404", r.status_code == 404, r.status_code)

    # upper-case / non-hex → 404
    r = requests.get(f"{API}/ai/voice/wa/{'G' * 48}.mp3", timeout=60)
    ok("audio · non-hex (G×48) → 404", r.status_code == 404, r.status_code)

    # path traversal rejected by the regex
    r = requests.get(f"{API}/ai/voice/wa/..%2fetc%2fpasswd.mp3", timeout=60, allow_redirects=False)
    ok("audio · '../etc/passwd' in name → 404 (never 200 / 500)", r.status_code == 404, r.status_code)

    # public prefix – no cookie, no bearer
    r = requests.get(f"{API}/ai/voice/wa/{code}.mp3", timeout=60, headers={"Cookie": ""})
    ok("audio · public prefix (no cookie) still answers (404 here, never 401)", r.status_code == 404, r.status_code)

    # other /api/ai/voice/* endpoints need sign-in
    r = requests.get(f"{API}/ai/voice/audio/{'0' * 64}.mp3", timeout=60)
    ok("audio · /api/ai/voice/audio/... refused without sign-in (401)", r.status_code in (401, 403), r.status_code)

    r = requests.post(f"{API}/ai/voice/speak", json={"text": "hello"}, timeout=60)
    ok("audio · POST /api/ai/voice/speak refused without sign-in (401)", r.status_code in (401, 403), r.status_code)

    # the code cannot be guessed: a different random 48-hex is 404
    import secrets
    r = requests.get(f"{API}/ai/voice/wa/{secrets.token_hex(24)}.ogg", timeout=60)
    ok("audio · a random 48-hex .ogg → 404 (not guessable)", r.status_code == 404, r.status_code)


# ───────── 4 · Permission Center registry ─────────
def perm_center_part():
    Ad = login("9001")
    r = requests.get(f"{API}/portal-access/bundles?requester_id=9001", headers=Ad, timeout=60)
    ok("permission center · bundles 200", r.status_code == 200, r.status_code)
    j = r.json()
    mods = j.get("all_modules") or []
    meta = j.get("all_modules_meta") or {}
    labels = set()
    if isinstance(meta, dict):
        for v in meta.values():
            if isinstance(v, dict):
                labels.add(str(v.get("label", "")))
            else:
                labels.add(str(v))
    elif isinstance(meta, list):
        for v in meta:
            if isinstance(v, dict):
                labels.add(str(v.get("label", "")))
    ok("permission center · 'permission-center' is in all_modules", "permission-center" in mods, [m for m in mods if "permission" in str(m) or m in ("rbac", "module-perms", "user-perms")])
    ok("permission center · old keys rbac / module-perms / user-perms are gone",
       not any(k in mods for k in ("rbac", "module-perms", "user-perms")),
       [k for k in ("rbac", "module-perms", "user-perms") if k in mods])
    # Label meta: Permission Center present, old names gone
    pc_label = ""
    if isinstance(meta, dict):
        if isinstance(meta.get("permission-center"), dict):
            pc_label = meta["permission-center"].get("label", "")
    ok("permission center · label 'Permission Center' on the one key", "Permission Center" in pc_label or "Permission Center" in labels, pc_label or sorted(labels)[:10])
    for old in ("Roles & Permissions", "Module Permissions", "User Permission Control"):
        ok(f"permission center · label '{old}' is gone", old not in labels, [L for L in labels if old in L])


# ───────── 5 · in-process · _in_language safety net ─────────
async def language_safety_part():
    from routes import ai_assistant as AA

    # Case A: english rule, answer has Malayalam → rewrite fails → original kept
    class BadChat:
        def __init__(self, *a, **k):
            pass

        async def send_message(self, msg):
            raise RuntimeError("boom")

    real = AA.text_chat
    AA.text_chat = BadChat
    try:
        out = await AA._in_language("Reply has മലയാളം letters", "english", "sid-x")
        ok("safety · english rule + rewrite crash → the original is kept (not cleared)", out == "Reply has മലയാളം letters", out)
    finally:
        AA.text_chat = real

    # Case B: english rule, rewrite returns Malayalam again → keep original
    class StillMLChat:
        def __init__(self, *a, **k):
            pass

        async def send_message(self, msg):
            return "ഇംഗ്ലീഷിൽ അല്ല"
    AA.text_chat = StillMLChat
    try:
        out = await AA._in_language("Please കുറച്ച് time", "english", "sid-y")
        ok("safety · english rule + rewrite still returns Malayalam → the original is kept",
           out == "Please കുറച്ച് time", out)
    finally:
        AA.text_chat = real

    # Case C: both rule, English only → rewrite returns Malayalam → appended with ———
    class MLChat:
        def __init__(self, *a, **k):
            pass

        async def send_message(self, msg):
            return "മലയാളം ടെക്സ്റ്റ്"
    AA.text_chat = MLChat
    try:
        out = await AA._in_language("English only answer", "both", "sid-z")
        ok("safety · both rule + English only → Malayalam appended after ———",
           "———" in out and "മലയാളം" in out and out.startswith("English only answer"), out)
    finally:
        AA.text_chat = real

    # Case D: both rule, rewrite returns NO Malayalam → keep original
    class NoMLChat:
        def __init__(self, *a, **k):
            pass

        async def send_message(self, msg):
            return "Still english"
    AA.text_chat = NoMLChat
    try:
        out = await AA._in_language("English only answer", "both", "sid-w")
        ok("safety · both rule + rewrite returned no Malayalam → the original is kept",
           out == "English only answer", out)
    finally:
        AA.text_chat = real

    # Case E: english rule, answer already English → no call made (short-circuit)
    called = []

    class CountChat:
        def __init__(self, *a, **k):
            pass

        async def send_message(self, msg):
            called.append(1)
            return "x"
    AA.text_chat = CountChat
    try:
        out = await AA._in_language("Clean english answer", "english", "sid-q")
        ok("safety · english answer already english → no extra call made",
           out == "Clean english answer" and not called, (out, called))
    finally:
        AA.text_chat = real

    # Case F: empty answer → returned unchanged, no call
    called.clear()
    AA.text_chat = CountChat
    try:
        out = await AA._in_language("", "both", "sid-e")
        ok("safety · empty answer short-circuits (no call)", out == "" and not called, (out, called))
    finally:
        AA.text_chat = real


# ───────── 6 · portal-access/bundles · a non-superadmin is refused the bundles ─────────
def bundles_authz_part():
    r = requests.get(f"{API}/portal-access/bundles?requester_id=9013", headers=login("9013"), timeout=60)
    ok("permission center · bundles for a staff member is refused (403)", r.status_code in (403, 401), (r.status_code, r.text[:200]))


# ───────── 7 · scheduler due() ─────────
def due_part():
    from routes.ticket_workload_alert import due
    base = datetime(2031, 5, 10, tzinfo=timezone.utc)
    # 10:00 UAE, 10:59 UAE, 12:59 UAE → due; 09:59 and 13:00 → not
    def t(h, m):
        return base.replace(hour=h, minute=m)
    ok("due · 10:00 UAE → due", due(t(10, 0)))
    ok("due · 10:59 UAE → due", due(t(10, 59)))
    ok("due · 12:59 UAE → due", due(t(12, 59)))
    ok("due · 13:00 UAE → not due", not due(t(13, 0)))
    ok("due · 09:59 UAE → not due", not due(t(9, 59)))


def main():
    print("---- rule")
    rule_part()
    print("---- settings")
    settings_part()
    print("---- audio security")
    audio_security_part()
    print("---- permission center")
    perm_center_part()
    print("---- bundles authz")
    bundles_authz_part()
    print("---- due")
    due_part()
    print("---- in-process safety")
    asyncio.run(language_safety_part())

    # Final guarantee
    s = setting_doc()
    ok("END · chatbot settings are english / off", s.get("reply_language") in (None, "english") and s.get("voice_reply") in (None, "off"), s)

    print()
    print(f"RESULT: {('ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED')}")
    for f in FAILS:
        print("  -", f)


if __name__ == "__main__":
    main()
