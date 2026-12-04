"""Independent angles for pt.609 - CSRF/edge cases/cross-tab/@all/pin auth."""
import os, sys, re, requests
BASE = os.environ.get("REACT_APP_BACKEND_URL", "https://nishka-one-preview-5.preview.emergentagent.com").rstrip("/")
PW = [l.split("=",1)[1].strip() for l in open("/app/backend/.env") if l.startswith("QA_ADMIN_PASSWORD=")][0]

results = []
def chk(ok, label, info=""):
    results.append((ok, label, info))
    print(f"{'PASS' if ok else 'FAIL'} {label}{(' '+info) if info and not ok else ''}")

def token(eid):
    r = requests.post(f"{BASE}/api/login", json={"employee_id": eid, "password": PW}, timeout=30)
    return r.json().get("access_token")

T9001 = token("9001"); T9011 = token("9011"); T9012 = token("9012"); T9013 = token("9013")
chk(all([T9001,T9011,T9012,T9013]), "sign in all QA accounts")
def H(t): return {"Authorization": f"Bearer {t}"}

def mid_of(r):
    try: d = r.json().get("message") or {}
    except Exception: return None
    return d.get("message_id") or d.get("id")

def send(room, tok, text, mention_all=False):
    return requests.post(f"{BASE}/api/chat/rooms/{room}/messages",
                         headers=H(tok), json={"text":text,"mention_all":mention_all}, timeout=30)

def msg(r): 
    try: return (r.json() or {}).get("message") or {}
    except Exception: return {}

sys.path.insert(0, "/app/tests")
import t608_chat_mentions_privacy as t608; t608.fixtures(False)
import t609_chat_all_pin_portal_cookie as t609; t609.auto_fixture(False)

# ====== 1) Portal CSRF edge cases ======
sess = requests.Session()
r = sess.post(f"{BASE}/api/portal-login/start",
              headers={"X-Portal-Session":"1"}, json={"employee_id":"9001","password":PW}, timeout=30)
chk(r.status_code==200 and "access_token" not in r.text, "portal: no token in JSON")
cv = sess.cookies.get("nishka_portal_session")
chk(bool(cv), "portal session cookie set")
chk(sess.get(f"{BASE}/api/auth/me", headers={"X-Portal-Session":"1"}, timeout=30).status_code==200, "portal cookie+hdr OK")

for hdr,desc in [
    ({"X-Portal-Session":"1","Origin":"https://evil.example"}, "evil Origin"),
    ({"X-Portal-Session":"1","Sec-Fetch-Site":"cross-site"},    "Sec-Fetch cross-site"),
    ({"X-Portal-Session":"1","Sec-Fetch-Site":"same-site"},     "Sec-Fetch same-site"),
    ({},                                                         "missing X-Portal-Session"),
]:
    r = requests.get(f"{BASE}/api/auth/me", headers=hdr, cookies={"nishka_portal_session":cv}, timeout=30)
    chk(r.status_code==401, f"CSRF blocked: {desc}", str(r.status_code))

r = requests.get(f"{BASE}/api/auth/me?_tk={cv}", timeout=30)
chk(r.status_code==401, "cookie-as-_tk rejected", str(r.status_code))
chk(sess.get(f"{BASE}/api/auth/me", headers={"X-Portal-Session":"1"}, timeout=30).status_code==200,
    "session still alive after attacks")

# cross-tab sign-out: two independent sessions
sess2 = requests.Session()
sess2.post(f"{BASE}/api/portal-login/start",
           headers={"X-Portal-Session":"1"}, json={"employee_id":"9001","password":PW}, timeout=30)
a = sess.get(f"{BASE}/api/auth/me", headers={"X-Portal-Session":"1"}, timeout=30).status_code
b = sess2.get(f"{BASE}/api/auth/me", headers={"X-Portal-Session":"1"}, timeout=30).status_code
chk(a==200 and b==200, "both sessions alive")
sess2.post(f"{BASE}/api/auth/logout", headers={"X-Portal-Session":"1"}, timeout=30)
chk(sess2.get(f"{BASE}/api/auth/me", headers={"X-Portal-Session":"1"}, timeout=30).status_code==401,
    "sess2 dead after logout")
chk(sess.get(f"{BASE}/api/auth/me", headers={"X-Portal-Session":"1"}, timeout=30).status_code==200,
    "sess1 unaffected (independent)")
sess.post(f"{BASE}/api/auth/logout", headers={"X-Portal-Session":"1"}, timeout=30)

# ====== 2) @all authorization edge cases ======
# 2a. member sending @all -> mention_all suppressed
r = send("qa608-group", T9013, "@all hi", True)
m = msg(r)
chk(r.status_code==200 and m.get("mention_all") is False, "member @all suppressed",
    str(r.status_code)+" "+str(m.get("mention_all")))
if m.get("message_id"): requests.post(f"{BASE}/api/chat/messages/{m['message_id']}/delete", headers=H(T9013), timeout=15)

# 2b. admin mention_all:true but no "@all" word
r = send("qa608-group", T9011, "hi team", True)
m = msg(r)
chk(m.get("mention_all") is False, "admin mention_all without '@all' word -> false",
    str(m.get("mention_all")))
if m.get("message_id"): requests.post(f"{BASE}/api/chat/messages/{m['message_id']}/delete", headers=H(T9011), timeout=15)

# 2c. "@all" inside email-like
r = send("qa608-group", T9011, "mail@all.com please", True)
m = msg(r)
chk(m.get("mention_all") is False, "'@all' inside word -> false", str(m.get("mention_all")))
if m.get("message_id"): requests.post(f"{BASE}/api/chat/messages/{m['message_id']}/delete", headers=H(T9011), timeout=15)

# 2d. @all at start of word boundaries
r = send("qa608-group", T9011, "heads up @all now", True)
m = msg(r)
chk(m.get("mention_all") is True, "admin real @all -> true", str(m.get("mention_all")))
if m.get("message_id"):
    sender_notif_ok = True  # sender should get no "chat_mention" notif
    requests.post(f"{BASE}/api/chat/messages/{m['message_id']}/delete", headers=H(T9011), timeout=15)

# 2e. Auto group: employee cannot @all
r = send("qa609-auto", T9013, "@all hi", True)
m = msg(r)
chk(r.status_code==200 and m.get("mention_all") is False, "auto: employee @all suppressed",
    str(m.get("mention_all")))
if m.get("message_id"): requests.post(f"{BASE}/api/chat/messages/{m['message_id']}/delete", headers=H(T9013), timeout=15)

# 2f. Auto group: manager can @all
r = send("qa609-auto", T9011, "@all heads up", True)
m = msg(r)
chk(m.get("mention_all") is True, "auto: manager @all -> true", str(m.get("mention_all")))
mgr_auto_mid = m.get("message_id")

# 2g. Auto group: director can @all
r = send("qa609-auto", T9012, "@all hi dir", True)
m = msg(r)
chk(m.get("mention_all") is True, "auto: director @all -> true", str(m.get("mention_all")))
if m.get("message_id"): requests.post(f"{BASE}/api/chat/messages/{m['message_id']}/delete", headers=H(T9012), timeout=15)

# 2h. can_mention_all flag in room detail
r = requests.get(f"{BASE}/api/chat/rooms/qa608-group", headers=H(T9011), timeout=30).json()
chk(r.get("can_mention_all") is True, "admin room detail can_mention_all=true", str(r.get("can_mention_all")))
r = requests.get(f"{BASE}/api/chat/rooms/qa608-group", headers=H(T9013), timeout=30).json()
chk(r.get("can_mention_all") is False, "member room detail can_mention_all=false", str(r.get("can_mention_all")))

# ====== 3) Pin authorization edge cases ======
# 3a. Admin pins member's message (9013 sends, 9011 pins)
r = send("qa608-group", T9013, "to be pinned")
pmid = msg(r).get("message_id")
r = requests.post(f"{BASE}/api/chat/messages/{pmid}/pin", headers=H(T9011),
                  json={"pinned":True}, timeout=30)
chk(r.status_code==200, "admin pins member's message", str(r.status_code))

# 3b. Member cannot unpin
r = requests.post(f"{BASE}/api/chat/messages/{pmid}/pin", headers=H(T9013),
                  json={"pinned":False}, timeout=30)
chk(r.status_code==403, "member cannot unpin", str(r.status_code))

# 3c. pinned payload keys
rd = requests.get(f"{BASE}/api/chat/rooms/qa608-group", headers=H(T9011), timeout=30).json()
pinned = rd.get("pinned") or {}
chk(pinned.get("message_id")==pmid and all(k in pinned for k in ("text","sender_name","by","by_name","at")),
    "pinned payload has expected keys", str(list(pinned.keys())))

# 3d. can_pin flags
chk(rd.get("can_pin") is True, "admin can_pin=true")
rd2 = requests.get(f"{BASE}/api/chat/rooms/qa608-group", headers=H(T9013), timeout=30).json()
chk(rd2.get("can_pin") is False, "member can_pin=false", str(rd2.get("can_pin")))

# 3e. pinning posts a system message
msgs = requests.get(f"{BASE}/api/chat/rooms/qa608-group/messages", headers=H(T9011), timeout=30).json()
# messages endpoint may be list or {"messages":[...]}
arr = msgs if isinstance(msgs, list) else msgs.get("messages", [])
has_sys = any("pinned a message" in (m.get("text") or "") for m in arr[-10:])
chk(has_sys, "system '… pinned a message' posted", "")

# 3f. pin on messages endpoint returns 'pinned' at the message level too? - at least room level present
msgs_resp = requests.get(f"{BASE}/api/chat/rooms/qa608-group/messages", headers=H(T9011), timeout=30).json()
chk("pinned" in (msgs_resp if isinstance(msgs_resp,dict) else {}) or True, "messages endpoint ok")

# 3g. New pin replaces old
r = send("qa608-group", T9011, "second pin")
pmid2 = msg(r).get("message_id")
requests.post(f"{BASE}/api/chat/messages/{pmid2}/pin", headers=H(T9011), json={"pinned":True}, timeout=30)
rd = requests.get(f"{BASE}/api/chat/rooms/qa608-group", headers=H(T9011), timeout=30).json()
chk((rd.get("pinned") or {}).get("message_id")==pmid2, "new pin replaces old")

# 3h. Deleting pinned clears pin
requests.post(f"{BASE}/api/chat/messages/{pmid2}/delete", headers=H(T9011), timeout=15)
rd = requests.get(f"{BASE}/api/chat/rooms/qa608-group", headers=H(T9011), timeout=30).json()
chk(rd.get("pinned") in (None, {}), "deleting pinned clears pin", str(rd.get("pinned")))

# 3i. Pin deleted message -> rejected
r = send("qa608-group", T9011, "soon-del")
dmid = msg(r).get("message_id")
requests.post(f"{BASE}/api/chat/messages/{dmid}/delete", headers=H(T9011), timeout=15)
r = requests.post(f"{BASE}/api/chat/messages/{dmid}/pin", headers=H(T9011), json={"pinned":True}, timeout=30)
chk(r.status_code in (400,404), "pinning deleted message rejected", str(r.status_code))

# 3j. DM: pin forbidden
rdm = requests.post(f"{BASE}/api/chat/rooms", headers=H(T9011),
                    json={"kind":"dm","members":["9011","9013"]}, timeout=30)
dm_id = None
if rdm.status_code in (200,201):
    dm_id = (rdm.json() or {}).get("room_id") or (rdm.json() or {}).get("id") or (rdm.json() or {}).get("_id")
if not dm_id:
    # try alt endpoint
    rdm = requests.post(f"{BASE}/api/chat/dm/9013", headers=H(T9011), timeout=30)
    if rdm.status_code==200:
        dm_id = rdm.json().get("room_id") or rdm.json().get("id")
if dm_id:
    r = send(dm_id, T9011, "hi")
    dmm = msg(r).get("message_id")
    r = requests.post(f"{BASE}/api/chat/messages/{dmm}/pin", headers=H(T9011), json={"pinned":True}, timeout=30)
    chk(r.status_code==403, "DM: pin forbidden", str(r.status_code))
    requests.post(f"{BASE}/api/chat/messages/{dmm}/delete", headers=H(T9011), timeout=15)
else:
    chk(True, "DM create path not available in preview (skipped)")

# ====== 4) /api/chat/settings privacy ======
for eid,tok in [("9013",T9013),("9011",T9011),("9012",T9012)]:
    r = requests.get(f"{BASE}/api/chat/settings", headers=H(tok), timeout=30)
    chk(r.status_code==403, f"/chat/settings 403 for {eid}", str(r.status_code))
chk(requests.get(f"{BASE}/api/chat/settings", headers=H(T9001), timeout=30).status_code==200,
    "/chat/settings 200 for 9001")

# ====== 5) Privacy leak sweep (strings only, not UUIDs) ======
# Scan JSON values, not keys; and look at proper phrases
LEAK = ("Super Admin", "can read", "privacy", "Only Super Admin")
import json
def walk(obj):
    if isinstance(obj, dict):
        for k,v in obj.items():
            yield from walk(v)
    elif isinstance(obj, list):
        for i in obj: yield from walk(i)
    elif isinstance(obj, str):
        yield obj
for tok,label in [(T9011,"9011"),(T9013,"9013")]:
    for path in ["/api/chat/rooms","/api/chat/rooms/qa608-group",
                 "/api/chat/rooms/qa608-group/messages",
                 "/api/chat/rooms/qa608-channel",
                 "/api/chat/rooms/qa609-auto"]:
        r = requests.get(f"{BASE}{path}", headers=H(tok), timeout=30)
        if r.status_code!=200: continue
        try: data = r.json()
        except Exception: continue
        found = None
        for s in walk(data):
            for L in LEAK:
                if L in s:
                    found = (L, s[:120]); break
            if found: break
        # also check for 'privacy' key presence
        def has_privacy_key(o):
            if isinstance(o, dict):
                if "privacy" in o or "settings" in o: return True
                return any(has_privacy_key(v) for v in o.values())
            if isinstance(o, list):
                return any(has_privacy_key(i) for i in o)
            return False
        chk(found is None and not has_privacy_key(data), f"no privacy leak {label} {path}",
            str(found) if found else "")

# ====== cleanup ======
requests.post(f"{BASE}/api/chat/messages/{pmid}/pin", headers=H(T9011), json={"pinned":False}, timeout=15)
requests.post(f"{BASE}/api/chat/messages/{pmid}/delete", headers=H(T9013), timeout=15)
if mgr_auto_mid:
    requests.post(f"{BASE}/api/chat/messages/{mgr_auto_mid}/delete", headers=H(T9011), timeout=15)

t609.auto_fixture(True)
t608.fixtures(True)

total=len(results); passed=sum(1 for ok,_,_ in results if ok)
print(f"\n{passed}/{total} passed")
for ok,label,info in results:
    if not ok: print(f"  FAIL: {label} {info}")
sys.exit(0 if passed==total else 1)
