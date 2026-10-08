# ruff: noqa: E501
"""pt.337 — manual screenshots for the Procurement & Helpdesk chapters.
  python scripts/manual_shots_pt337.py setup    → QA485 tickets + spare assets (shared DB — always run cleanup afterwards)
  python scripts/manual_shots_pt337.py shoot    → PNGs into static/img/manual-*.png + /tmp/manual_shots_pt337.json (callout coords in %)
  python scripts/manual_shots_pt337.py cleanup  → removes every QA485 artefact and resets the counters."""
import json
import os
import sys
import time

import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
_fe = dict(l.split("=", 1) for l in open("/app/frontend/.env").read().splitlines() if "=" in l and not l.startswith("#"))
API = _fe["EXPO_PUBLIC_BACKEND_URL"].strip().strip('"')
EXPO = "http://localhost:3000"
PORTAL = "http://localhost:8001/api/portal"
IMG = "/app/backend/static/img"
EXE = "/pw-browsers/chromium_headless_shell-1208/chrome-linux/headless_shell"
QA = "QA485"
PW = {"101": "10072000", "017": "17071989", "019": "22021993", "113": "02061998", "107": "31051988", "superadmin": "25101986"}
STATE = "/tmp/manual_shots_pt337_state.json"
TOK: dict = {}


def db():
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def h(eid):
    if eid not in TOK:
        r = requests.post(f"{API}/api/login", json={"employee_id": eid, "password": PW[eid]}, timeout=60)
        assert r.status_code == 200, f"login {eid}: {r.text}"
        TOK[eid] = r.json()["access_token"]
    return {"Authorization": f"Bearer {TOK[eid]}"}


def call(method, path, eid, body=None, params=None):
    r = requests.request(method, f"{API}{path}", headers=h(eid), json=body, params=params, timeout=90)
    assert r.status_code == 200, f"{method} {path} as {eid} → {r.status_code} {r.text[:300]}"
    return r.json()


# ───────────────────────────── setup ─────────────────────────────
def setup():
    st = {"tickets": [], "assets": []}
    # 1. cashier 101 asks for a laptop → waits for manager 017 (screenshot: approval)
    t1 = call("POST", "/api/tickets?created_by=101", "101", {"title": "", "description": f"{QA} My till laptop is 6 years old and freezes during billing", "category": "it_hardware", "type_code": "ITH018", "store_id": "HAMDAN", "device_kind": "laptop"})["ticket"]
    st["tickets"].append(t1["ticket_id"])
    st["pending"] = t1["ticket_id"]
    # 2. manager 017 asks for a laptop FOR the cashier → straight to IT 019 (screenshot: spares block)
    t2 = call("POST", "/api/tickets?created_by=017", "017", {"title": "", "description": f"{QA} Replacement for the billing counter", "category": "it_hardware", "type_code": "ITH018", "store_id": "HAMDAN", "device_kind": "laptop", "for_employee": {"employee_id": "101"}})["ticket"]
    st["tickets"].append(t2["ticket_id"])
    st["assigned"] = t2["ticket_id"]
    for body in ({"type": "laptop", "brand": "Dell", "model": "Latitude 5440", "branch": "HAMDAN", "condition": "good", "serial": f"{QA}-DL5440", "notes": QA},
                 {"type": "laptop", "brand": "HP", "model": "ProBook 450 G9", "branch": "HO", "condition": "fair", "serial": f"{QA}-HP450", "notes": QA}):
        a = call("POST", "/api/assets", "113", body)
        st["assets"].append(a["asset_id"])
    json.dump(st, open(STATE, "w"))
    print(json.dumps(st, indent=1))


# ───────────────────────────── shoot ─────────────────────────────
def _pct(page, sel, dx=0.0):
    """Centre-left of the element as % of the viewport (dot position for MANUAL_CALLOUTS)."""
    el = page.locator(sel).first
    try:
        el.wait_for(state="visible", timeout=8000)
        b = el.bounding_box()
    except Exception:  # noqa: BLE001
        return None
    if not b:
        return None
    vw, vh = page.viewport_size["width"], page.viewport_size["height"]
    x = min(b["x"] + 14, b["x"] + b["width"] / 2) + dx
    return {"x": round(x / vw * 100, 1), "y": round((b["y"] + min(b["height"] / 2, 16)) / vh * 100, 1)}


def expo_login(page, eid):
    page.goto(f"{EXPO}/login", wait_until="domcontentloaded", timeout=120000)
    page.wait_for_selector("input[placeholder='Your ID']", timeout=120000)
    page.fill("input[placeholder='Your ID']", eid)
    page.fill("input[placeholder='Password']", PW[eid])
    page.click("[data-testid='login-button']")
    page.wait_for_url(lambda u: "/login" not in u, timeout=60000)
    page.wait_for_timeout(2500)


def expo_logout(ctx):
    ctx.clear_cookies()
    pg = ctx.pages[0]
    pg.goto(f"{EXPO}/login", wait_until="domcontentloaded", timeout=120000)
    pg.evaluate("() => { try { localStorage.clear(); } catch (e) {} }")
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_timeout(1500)


def portal_login(page, eid):
    page.goto(PORTAL, wait_until="domcontentloaded", timeout=120000)
    page.wait_for_selector("#login-emp-id", timeout=60000)
    page.fill("#login-emp-id", eid)
    page.fill("#login-pwd", PW[eid])
    page.click("#login-btn")
    page.wait_for_selector("[data-testid='nav-manual']", timeout=60000)
    page.wait_for_timeout(1500)
    _quiet(page)


def _quiet(page):
    """Hide the screenshot-guard watermark / admin toast so the manual images stay clean."""
    page.add_style_tag(content="#ss-watermark,[data-testid='ss-admin-toast']{display:none!important}")


def portal_page(page, key, wait_sel=None, settle=2500):
    page.evaluate(f"() => navigate('{key}')")
    if wait_sel:
        page.wait_for_selector(wait_sel, timeout=60000)
    page.wait_for_timeout(settle)
    _quiet(page)


_CLEAN_JS = """() => { document.querySelectorAll('div').forEach((d) => { if (d.children.length) return; const t = (d.textContent || '').trim();
  if (/^\\w+ · .+ · \\d{2}\\/\\d{2}\\/\\d{4}/.test(t)) d.style.visibility = 'hidden';
  if (t.indexOf('PREVIEW — Read-only Safety Mode') >= 0 && d.parentElement) d.parentElement.style.display = 'none'; }); }"""


def _blur(page, name, selectors):
    """Pixelate the given elements in the saved PNG (real people's data must not end up in the manual)."""
    from PIL import Image
    im = Image.open(f"{IMG}/{name}.png").convert("RGB")
    for sel in selectors:
        for el in page.locator(sel).all():
            b = el.bounding_box()
            if not b or b["width"] < 4 or b["height"] < 4:
                continue
            box = (int(b["x"]), int(b["y"]), int(b["x"] + b["width"]), int(b["y"] + b["height"]))
            box = (max(0, box[0]), max(0, box[1]), min(im.width, box[2]), min(im.height, box[3]))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            reg = im.crop(box)
            small = reg.resize((max(1, reg.width // 14), max(1, reg.height // 14)), Image.BILINEAR)
            im.paste(small.resize(reg.size, Image.NEAREST), box)
    im.save(f"{IMG}/{name}.png")


def shot(page, name, out, scroll_to=None):
    page.evaluate(_CLEAN_JS)
    if scroll_to:
        try:
            page.locator(scroll_to).first.scroll_into_view_if_needed(timeout=8000)
            page.wait_for_timeout(600)
        except Exception as e:  # noqa: BLE001
            print("  (scroll skipped)", scroll_to, str(e)[:80])
    page.screenshot(path=f"{IMG}/{name}.png", type="png")
    out[name] = {"viewport": dict(page.viewport_size), "callouts": {}}
    print("  ✓", name)


def shoot():
    from playwright.sync_api import sync_playwright
    st = json.load(open(STATE))
    out: dict = {}
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
        if os.path.exists("/tmp/manual_shots_pt337.json"):
            out.update(json.load(open("/tmp/manual_shots_pt337.json")))
        # ── Expo (app) ──
        ctx = br.new_context(viewport={"width": 1180, "height": 920}, device_scale_factor=1)
        page = ctx.new_page()
        if os.environ.get("ONLY_PORTAL"):
            ctx.close()
        else:
            _expo(ctx, page, st, out)
        # ── Portal ──
        if not os.environ.get("ONLY_EXPO"):
            _portal(br, out)
        br.close()
    json.dump(out, open("/tmp/manual_shots_pt337.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


def _expo(ctx, page, st, out):
    if True:
        # 101 — raise a device request (create form) + pending ticket as requester
        expo_login(page, "101")
        page.goto(f"{EXPO}/tickets/create", wait_until="domcontentloaded")
        page.wait_for_selector("text=IT & Hardware", timeout=90000)
        page.click("text=IT & Hardware")
        page.wait_for_timeout(800)
        page.click("text=Request new laptop / mobile / device")
        page.wait_for_selector("[data-testid='ticket-device-request']", timeout=15000)
        page.click("[data-testid='ticket-device-laptop']")
        page.wait_for_timeout(600)
        shot(page, "manual-ticket-device-request", out, "[data-testid='ticket-for-field']")
        out["manual-ticket-device-request"]["callouts"] = {"type": _pct(page, "text=Request new laptop / mobile / device"), "device": _pct(page, "[data-testid='ticket-device-request']"),
                                                           "for": _pct(page, "[data-testid='ticket-for-field']"), "hint": _pct(page, "[data-testid='ticket-device-hint']")}
        expo_logout(ctx)
        # 017 — manager approves the cashier's ticket
        expo_login(page, "017")
        page.goto(f"{EXPO}/tickets/{st['pending']}", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='approve-ticket-btn']", timeout=90000)
        shot(page, "manual-ticket-approve", out, "[data-testid='approve-ticket-btn']")
        out["manual-ticket-approve"]["callouts"] = {"for": _pct(page, "[data-testid='ticket-for-employee']"), "plan": _pct(page, "[data-testid='ticket-escalation-plan']"),
                                                    "approve": _pct(page, "[data-testid='approve-ticket-btn']")}
        page.goto(f"{EXPO}/procurement/new-requisition", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='pr-submit']", timeout=120000)
        page.wait_for_timeout(2000)
        shot(page, "manual-pr-new", out)
        out["manual-pr-new"]["callouts"] = {"chips": _pct(page, "[data-testid='pr-catalogue-chips']"), "for": _pct(page, "[data-testid='pr-for-field']"), "needed": _pct(page, "[data-testid='pr-needed-by']"),
                                            "just": _pct(page, "[data-testid='pr-justification']"), "submit": _pct(page, "[data-testid='pr-submit']"), "draft": _pct(page, "[data-testid='pr-save-draft']")}
        expo_logout(ctx)
        # 019 — IT: spares block on the manager's ticket + approver inbox on Home (PR-0088 at Tech check)
        expo_login(page, "019")
        page.wait_for_selector("[data-testid='my-requisitions-card']", timeout=90000)
        page.wait_for_timeout(2500)
        shot(page, "manual-pr-inbox", out, "[data-testid='my-pr-inbox']")
        out["manual-pr-inbox"]["callouts"] = {"inbox": _pct(page, "[data-testid='my-pr-inbox']"), "row": _pct(page, "[data-testid^='my-pr-inbox-row-']"), "approve": _pct(page, "[data-testid^='my-pr-approve-']"),
                                              "return": _pct(page, "[data-testid^='my-pr-return-']"), "new": _pct(page, "[data-testid='my-pr-new']")}
        page.goto(f"{EXPO}/tickets/{st['assigned']}", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='ticket-spares']", timeout=90000)
        page.wait_for_timeout(1000)
        shot(page, "manual-ticket-spares", out, "[data-testid='ticket-spares']")
        out["manual-ticket-spares"]["callouts"] = {"title": _pct(page, "[data-testid='ticket-spares-title']"), "row": _pct(page, "[data-testid^='ticket-spare-NJ']"), "handover": _pct(page, "[data-testid^='ticket-spare-handover-']"),
                                                   "register": _pct(page, "[data-testid='ticket-spares-register-open']"), "decision": _pct(page, "text=Repair or Buy — IT decision"), "for": _pct(page, "[data-testid='ticket-for-employee']")}
        expo_logout(ctx)
        # 107 — Finance PM register
        expo_login(page, "107")
        page.goto(f"{EXPO}/tickets/pm-register", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='pm-register']", timeout=90000)
        page.wait_for_timeout(2500)
        shot(page, "manual-pm-register", out)
        _blur(page, "manual-pm-register", ["[data-testid^='pm-row-']", "[data-testid='pm-repeat']", "[data-testid^='pm-cashier-0']", "[data-testid^='pm-cashier-1']"])
        out["manual-pm-register"]["callouts"] = {"month": _pct(page, "[data-testid='pm-month']"), "stores": _pct(page, "[data-testid='pm-stores']"), "tiles": _pct(page, "[data-testid='pm-tiles']"),
                                                 "repeat": _pct(page, "[data-testid='pm-repeat']"), "excel": _pct(page, "[data-testid='pm-excel']")}
        expo_logout(ctx)
        # 113 — WhatsApp delivery board
        expo_login(page, "113")
        page.goto(f"{EXPO}/whatsapp-delivery", wait_until="domcontentloaded")
        page.wait_for_selector("[data-testid='wa-delivery-screen']", timeout=90000)
        page.wait_for_timeout(3000)
        shot(page, "manual-wa-delivery", out)
        out["manual-wa-delivery"]["callouts"] = {"conn": _pct(page, "[data-testid='wa-connection']"), "digest": _pct(page, "[data-testid='wa-digest']"), "flagged": _pct(page, "[data-testid='wa-flagged']"),
                                                 "rows": _pct(page, "[data-testid='wa-rows']"), "search": _pct(page, "[data-testid='wa-search']")}
        ctx.close()


def _portal(br, out):
    if True:
        ctx = br.new_context(viewport={"width": 1600, "height": 940}, device_scale_factor=1)
        page = ctx.new_page()
        portal_login(page, "superadmin")
        pr88 = db().proc_requisitions.find_one({"number": "PR-2026-0088"}, {"_id": 0, "pr_id": 1})
        if pr88:
            page.goto(f"{PORTAL}?page=procurement&route=/requisitions/{pr88['pr_id']}", wait_until="domcontentloaded")
            page.frame_locator("iframe").locator("[data-testid='approval-chain']").first.wait_for(state="visible", timeout=90000)
            page.wait_for_timeout(2500)
            _quiet(page)
            fr = next((f for f in page.frames if "/requisitions/" in f.url or "erp" in f.url.lower()), None)
            shot(page, "manual-pr-chain", out)
            if fr:
                def fp(sel):
                    try:
                        b = fr.locator(sel).first.bounding_box(timeout=5000)
                    except Exception:  # noqa: BLE001
                        return None
                    if not b:
                        return None
                    fe = page.locator("iframe").first.bounding_box() or {"x": 0, "y": 0}
                    vw, vh = page.viewport_size["width"], page.viewport_size["height"]
                    return {"x": round((fe["x"] + min(b["x"] + 14, b["x"] + b["width"] / 2)) / vw * 100, 1), "y": round((fe["y"] + b["y"] + min(b["height"] / 2, 16)) / vh * 100, 1)}
                out["manual-pr-chain"]["callouts"] = {"chain": fp("[data-testid='approval-chain']"), "steps": fp("[data-testid='pr-detail-chain-steps']"), "for": fp("[data-testid='pr-detail-for-employee']"),
                                                      "po": fp("[data-testid='pr-detail-po-owners']"), "waiting": fp("[data-testid='pr-detail-waiting-on']"), "validators": fp("[data-testid='pr-detail-validators']"),
                                                      "setup": fp("[data-testid='pr-setup-title']"), "category": fp("[data-testid='pr-category-badge']")}
        portal_page(page, "ticket-routing", "[data-testid='eng-nudge-hours']")
        shot(page, "manual-helpdesk-engine", out)
        out["manual-helpdesk-engine"]["callouts"] = {"nudge": _pct(page, "[data-testid='eng-nudge-hours']"), "digest": _pct(page, "[data-testid='eng-digest-enabled']"), "qr": _pct(page, "[data-testid='eng-qr-row-0']"),
                                                     "reopen": _pct(page, "[data-testid='eng-reopen-days']"), "sla": _pct(page, "[data-testid='eng-sla-enabled']"), "score": _pct(page, "[data-testid='eng-score-enabled']"),
                                                     "save": _pct(page, "[data-testid='eng-save']"), "pm": _pct(page, "[data-testid='eng-pm-repeat-threshold']")}
        portal_page(page, "escalation-board", "[data-testid='eb-tiles']")
        shot(page, "manual-escalation-board", out)
        out["manual-escalation-board"]["callouts"] = {"tiles": _pct(page, "[data-testid='eb-tiles']"), "table": _pct(page, "[data-testid='eb-table']"), "low": _pct(page, "[data-testid='eb-low-ratings']"),
                                                      "pm": _pct(page, "[data-testid='eb-pm-month']"), "preview": _pct(page, "[data-testid='eb-preview-escalations']"), "trend": _pct(page, "[data-testid^='eb-trend-']")}
        ctx.close()
        ctx = br.new_context(viewport={"width": 1600, "height": 940}, device_scale_factor=1)
        page = ctx.new_page()
        portal_login(page, "113")
        portal_page(page, "it-assets", "[data-testid='ita-table']", 4000)
        shot(page, "manual-it-assets", out)
        out["manual-it-assets"]["callouts"] = {"add": _pct(page, "[data-testid='ita-add-btn']"), "import": _pct(page, "[data-testid='ita-import-btn']"), "chips": _pct(page, "[data-testid='ita-type-chips']"),
                                               "search": _pct(page, "[data-testid='ita-search']"), "table": _pct(page, "[data-testid='ita-table']"), "stats": _pct(page, "[data-testid='ita-stats']"),
                                               "labels": _pct(page, "[data-testid='ita-labels-btn']"), "digest": _pct(page, "[data-testid='ita-digest']"), "person": _pct(page, "[data-testid='ita-by-person']")}
        ctx.close()


# ───────────────────────────── cleanup ─────────────────────────────
def cleanup():
    d = db()
    st = json.load(open(STATE)) if os.path.exists(STATE) else {"tickets": [], "assets": []}
    ids = sorted({*st["tickets"], *[x["ticket_id"] for x in d.tickets.find({"description": {"$regex": QA}}, {"_id": 0, "ticket_id": 1})]})
    if ids:
        d.tickets.delete_many({"ticket_id": {"$in": ids}})
        for coll in ("ticket_activity", "ticket_escalation_log", "ticket_comments", "ticket_handovers"):
            d[coll].delete_many({"ticket_id": {"$in": ids}})
        d.notifications.delete_many({"reference_id": {"$in": ids}})
        d.whatsapp_send_log.delete_many({"ticket_id": {"$in": ids}})
    assets = list({*st["assets"], *[x["asset_id"] for x in d.it_assets.find({"$or": [{"notes": QA}, {"serial": {"$regex": f"^{QA}"}}]}, {"_id": 0, "asset_id": 1})]})
    d.it_assets.delete_many({"asset_id": {"$in": assets}})
    d.notifications.delete_many({"reference_id": {"$in": assets}})
    mx = max([int(x["ticket_id"].split("-")[-1]) for x in d.tickets.find({"ticket_id": {"$regex": "^TKT-2026-"}}, {"_id": 0, "ticket_id": 1})] or [0])
    d.ticket_counters.update_one({"key": "TKT-2026"}, {"$set": {"seq": mx}})
    for typ in ("laptop",):
        n = d.it_assets.count_documents({"type": typ})
        if n == 0:
            d.it_asset_counters.delete_many({"key": {"$regex": "LAP|laptop", "$options": "i"}})
    print({"tickets": ids, "assets": assets, "tkt_counter": mx, "assets_left": d.it_assets.count_documents({}), "tickets_left": d.tickets.count_documents({})})
    if os.path.exists(STATE):
        os.remove(STATE)


if __name__ == "__main__":
    {"setup": setup, "shoot": shoot, "cleanup": cleanup}[sys.argv[1]]()
