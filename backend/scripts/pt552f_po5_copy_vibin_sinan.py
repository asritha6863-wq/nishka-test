"""pt.552f one-off (owner request): PO-2026-0005 (Uday Jewellery) was e-mailed to the supplier at 16:15 on 19/11/2026 with copies to Javeed, Dinesh and
Jeby only — send Vibin Baby Nedumala (006, head of gold & diamonds) and Ahammed Sinan (016, who raised PR-2026-0162) their copy now, with the
current PO PDF. Idempotent (skips when the copy is already in the PO history). This preview pod normally suppresses e-mail (SAFETY_MODE); this
script lifts that for this one explicitly requested send only.
Run: cd /app/backend && python3 scripts/pt552f_po5_copy_vibin_sinan.py"""
import asyncio
import os
import sys

sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv  # noqa: E402
load_dotenv("/app/backend/.env")
os.environ["SAFETY_MODE"] = "false"
from database import db  # noqa: E402
from helpers.po_pdf import build_po_pdf  # noqa: E402
from routes import procurement as P  # noqa: E402
from routes import procurement_alerts as A  # noqa: E402
from routes.email_service import send_email_with_attachments  # noqa: E402

ACTOR = {"employee_id": "system", "name": "Nishka One (owner request pt.552f)"}
PO_NO, IDS = "PO-2026-0005", ["006", "016"]


async def main():
    po = await db.proc_purchase_orders.find_one({"number": PO_NO}, {"_id": 0})
    if any(h.get("action") == "copy_emailed" for h in po.get("history") or []):
        print("copy already sent")
        return
    people = [p for p in await A._contacts({"employee_id": {"$in": IDS}}) if p.get("email")]
    assert len(people) == 2, people
    sent = next((e for e in po.get("supplier_emails") or [] if e.get("status") == "sent"), {})
    s = await P.get_settings()
    pdf = build_po_pdf(await P.po_pdf_context(po, s))
    sup = (po.get("supplier") or {}).get("name") or ""
    when = A._ddmmyyyy(sent.get("at")) if sent.get("at") else "19/11/2026"
    html = f"""<html><body style="margin:0;background:#F6F7F9;font-family:Segoe UI,Arial,sans-serif;color:#111827">
  <div style="max-width:620px;margin:24px auto;background:#fff;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB">
    <div style="background:#D83A5D;color:#fff;padding:14px 20px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;font-weight:700">Nishka One · Purchase order — your copy</div>
    <div style="padding:20px;font-size:14px;color:#374151">
      <h2 style="margin:0 0 8px;font-size:18px;color:#111827">Purchase Order {PO_NO} · {sup}</h2>
      <p style="margin:0 0 10px">Dear Vibin, dear Sinan,</p>
      <p style="margin:0 0 10px">{PO_NO} for request <b>{po.get('pr_number')}</b> was e-mailed to <b>{sup}</b> ({sent.get('to') or ''}) on {when} by {(sent.get('by') or {}).get('name') or 'Procurement'},
      copied to {', '.join(sent.get('cc_names') or [])}. You were not on that copy, so here it is.</p>
      <p style="margin:0 0 10px">Total <b>{A._money(po.get('total'), po.get('currency'))}</b> · PO date {P._fmt_date(P.po_doc_date(po))} · expected delivery {A._ddmmyyyy(po.get('expected_delivery')) if po.get('expected_delivery') else '—'}.
      The attached PDF is the PO as it stands now (version {int(po.get('version') or 0)}); the supplier received version {int(sent.get('version') or 0)}.</p>
      <p style="margin:0 0 0">From now on, PO e-mails to suppliers also copy the category head and the person who raised the request.</p>
      <p style="margin:16px 0 0;font-size:11px;color:#9CA3AF">Sent from Nishka One Procurement.</p>
    </div></div></body></html>"""
    res = await send_email_with_attachments([p["email"] for p in people], f"Copy: Purchase Order {PO_NO} — {sup}", html, [(f"{PO_NO}.pdf", pdf, "application/pdf")])
    print("send result:", res)
    if not res.get("success"):
        return
    names = ", ".join(A._first(p["name"]) for p in people)
    note = f"Copy of the supplier e-mail sent to {names} ({', '.join(p['email'] for p in people)}) on the owner's request"
    await db.proc_purchase_orders.update_one({"po_id": po["po_id"]}, {"$push": {"history": P._hist(ACTOR, "copy_emailed", note)}})
    await P._audit(ACTOR, "po_copy_emailed", "purchase_order", po["po_id"], PO_NO, note, po.get("branch") or "")
    print(note)


asyncio.run(main())
