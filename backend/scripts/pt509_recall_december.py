"""pt.509 — one-off: recall the December-2026 self-assessment form (answers kept), seal the answers for 007 only, tell staff (bell + WhatsApp).
Dry run: python3 scripts/pt509_recall_december.py · Live: SAFETY_MODE=false python3 scripts/pt509_recall_december.py --live"""
import asyncio
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"), override=False)
FORM_ID = "5981f04e-2dc5-4990-a621-9f21fa7549b1"
ACTOR = {"employee_id": "110", "name": "HR"}


async def main(live: bool):
    from database import db
    from routes.form_recall import _approvers_holding, _assignee_ids, _notify_recall
    from routes.form_private_answers import seal_form_answers
    form = await db.forms.find_one({"form_id": FORM_ID}, {"_id": 0})
    print("form", form["title"], "·", form["status"])
    responses = await db.responses.find({"form_id": FORM_ID}, {"_id": 0, "response_id": 1, "employee_id": 1, "status": 1, "pending_reviewer_ids": 1, "responder_role": 1}).to_list(20000)
    assignees = _assignee_ids(await db.form_assignments.find({"form_id": FORM_ID, "status": "active"}, {"_id": 0}).to_list(200))
    submitted = list(dict.fromkeys(str(r["employee_id"]) for r in responses if (r.get("responder_role") or "employee") == "employee"))
    not_filled = [i for i in assignees if i not in set(submitted)]
    approvers = await _approvers_holding(responses)
    print(f"assignees {len(assignees)} · submitted {len(submitted)} · not filled {len(not_filled)} · approvers holding {len(approvers)}")
    if not live:
        print("dry run — nothing changed")
        return
    assert form["status"] == "published", "already recalled"
    now = datetime.utcnow()
    await db.forms.update_one({"form_id": FORM_ID}, {"$set": {
        "status": "recalled", "recalled_at": now, "recalled_by": ACTOR["employee_id"], "recalled_by_name": ACTOR["name"], "recall_reason": None, "recall_mode": "keep", "published_at": None,
        "recall_counts": {"assignees": len(assignees), "submitted": len(submitted), "not_filled": len(not_filled), "approvers": len(approvers),
                          "deleted_responses": 0, "deleted_assignments": 0, "reopened": 0}}})
    print("recalled", await db.forms.find_one({"form_id": FORM_ID}, {"_id": 0, "status": 1}))
    print("sealed", await seal_form_answers(FORM_ID, ACTOR["employee_id"]))
    await _notify_recall(form, "keep", "", ACTOR, not_filled, submitted, approvers)
    print("notify", (await db.forms.find_one({"form_id": FORM_ID}, {"_id": 0, "recall_notify": 1})).get("recall_notify"))


if __name__ == "__main__":
    asyncio.run(main("--live" in sys.argv))
