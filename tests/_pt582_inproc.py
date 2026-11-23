# pt.582 — in-process checks: supplier e-mail HTML (big ACCEPT button ×2), WhatsApp text, PO e-mail + WhatsApp nudge on the QA PO
# (signature check patched — QA PO only), public ack page button, ack_people includes the PO e-mail sender.
# Run: python3 /app/tests/_pt582_inproc.py <qa_po_id>   (QA PO from test_pt582_po_api.py; cleanup removes its ack tokens)
import asyncio, os, sys, json, requests
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv; load_dotenv("/app/backend/.env")
from database import db
from routes import procurement_po_docs as d
from routes import procurement as P

QA = sys.argv[1]
B = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
res = []


def ok(name, cond, info=""):
    res.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, ("" if cond else str(info)[:400]))


async def main():
    settings = await P.get_settings()
    po = await db.proc_purchase_orders.find_one({"po_id": QA, "supplier.name": {"$regex": "^QA-TEST-582"}}, {"_id": 0})
    assert po and po["status"] == "issued", "QA PO missing / not issued"
    actor = {"employee_id": "9001", "name": "QA-ADMIN (TEST)"}
    # 1 — HTML
    po_k = {**po, "deliver_branch": "KARAMA"}
    html = d._supplier_html(po_k, settings, actor, "", [], ack_link="https://x/api/procurement/po-ack/abc")
    ok("html button twice", html.count("CLICK HERE TO ACCEPT THIS PO") == 2, html.count("CLICK HERE TO ACCEPT THIS PO"))
    i_btn1, i_tbl, i_btn2 = html.find("CLICK HERE TO ACCEPT THIS PO"), html.find("<th"), html.rfind("CLICK HERE TO ACCEPT THIS PO")
    ok("buttons above + below items", i_btn1 < i_tbl < i_btn2, (i_btn1, i_tbl, i_btn2))
    ok("bold line before replying", "Please click the green button below to accept this purchase order — before replying" in html and "font-weight:800" in html)
    ok("deliver to KARAMA", "Deliver to: <b>KARAMA</b>" in html)
    ok("deliver to cost center", "Deliver to: <b>HO</b>" in d._supplier_html(po, settings, actor, "", [], ack_link="https://x/a"))
    ok("no button without link", "CLICK HERE" not in d._supplier_html(po, settings, actor, "", []))
    wa = d._wa_supplier_text(po, settings, actor, "qa582@example.com", True)
    ok("wa text mentions button", "CLICK HERE TO ACCEPT THIS PO" in wa, wa)
    # 2 — e-mail + WhatsApp nudge (signature check patched for the QA PO only)
    async def _sig(p): return {"complete": True, "signers": [], "missing": []}
    d.signature_status = _sig
    n0 = len(po.get("supplier_whatsapps") or [])
    rec = await d.send_po_email(po, actor, settings)
    w = rec.get("whatsapp")
    print("email", rec["status"], "wa", w)
    ok("wa record auto/skipped", w and w["mode"] == "auto" and w["status"] in ("skipped (QA PO)", "suppressed"), w)
    po2 = await db.proc_purchase_orders.find_one({"po_id": QA}, {"_id": 0})
    ok("supplier_whatsapps pushed", len(po2.get("supplier_whatsapps") or []) == n0 + 1)
    ok("history asks to click ACCEPT", any("asked to click ACCEPT in the e-mail" in json.dumps(h) for h in po2["history"]))
    rec2 = await d.send_po_email(po2, actor, settings, wa_nudge=False)
    po3 = await db.proc_purchase_orders.find_one({"po_id": QA}, {"_id": 0})
    ok("wa_nudge False → no record", not rec2.get("whatsapp") and len(po3.get("supplier_whatsapps") or []) == n0 + 1)
    # 3 — public ack page
    link = await d.mint_ack_link(po3, "qa582@example.com")
    r = requests.get(link.replace(link.split("/api/")[0], B), timeout=120)
    ok("ack page 200", r.status_code == 200, r.status_code)
    ok("ack page button", "✓ ACCEPT THIS PO" in r.text or "✓ Update my acceptance" in r.text, r.text[:300])
    print("ack page shows:", "ACCEPT THIS PO" if "✓ ACCEPT THIS PO" in r.text else "Update my acceptance (already confirmed)")
    # 4 — ack_people includes the e-mail sender (ids captured before the QA filter)
    seen = {}
    orig = d.alerts._contacts
    async def cap(q, *a, **k):
        seen.setdefault("q", q); return await orig(q, *a, **k)
    d.alerts._contacts = cap
    fake = {"po_id": "x", "pr_id": "none", "created_by": {"employee_id": "113"}, "requested_by": {"employee_id": "114"},
            "supplier_emails": [{"by": {"employee_id": "JIJI1"}}, {"by": {"employee_id": "system"}}]}
    await d.ack_people(fake, settings)
    d.alerts._contacts = orig
    ids = seen["q"]["employee_id"]["$in"]
    print("ack ids", ids)
    ok("ack ids include e-mail sender", "JIJI1" in ids and "113" in ids and "114" in ids and "006" in [str(x) for x in ids] + [str(x) for x in (settings.get('po_ack_notify_ids') or ['006'])] and "system" not in ids, ids)
    print(f"\n{sum(1 for _, c in res if c)}/{len(res)} passed")

asyncio.run(main())
