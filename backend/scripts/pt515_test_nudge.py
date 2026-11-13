"""pt.515 — one-off, owner-approved: ONE sample "no reply" WhatsApp to Bushara (165) and Amina (187), marked as a test.
Run once with the backend env and SAFETY_MODE=false: `SAFETY_MODE=false python3 scripts/pt515_test_nudge.py`. WhatsApp only (no e-mail, no bell)."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"), override=False)

IDS = ("165", "187")
TEXT = ("🧪 TEST MESSAGE — no action needed · ⏰ No reply after 3 office hours · TR-QA515-01 · DUBAI → MUMBAI | "
        "Still waiting: QA515 Hotel Silent (asked 09/11 18:59); qa515-b@qa515fly.test (RFQ 09/11 18:59). "
        "A polite reminder e-mail went to each — call them or ask another hotel / agency. | "
        "This is a sample of the new no-reply reminder: from now on you get this when a hotel or agency stays silent for 3 office hours (09:00–19:00 UAE, Mon–Sat).")


async def main():
    from routes.travel_notify import people
    from routes.whatsapp_service import send_whatsapp_text
    rows = await people(list(IDS))
    assert {r["employee_id"] for r in rows} <= set(IDS)
    for p in rows:
        if not p.get("mobile"):
            print(p["employee_id"], p["name"], "→ no mobile")
            continue
        r = await send_whatsapp_text(p["mobile"], TEXT, context={"module": "routes.travel_notify", "kind": "reply_nudge_test", "employee_id": p["employee_id"]})
        print(p["employee_id"], p["name"], "…" + p["mobile"][-4:], "→", {k: r.get(k) for k in ("success", "message_id", "error", "suppressed", "reason")})


asyncio.run(main())
