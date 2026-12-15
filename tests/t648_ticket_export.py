"""pt.648 — the Ticketing Dashboard's list as an Excel sheet: POST /api/tickets/export.xlsx with the tickets on screen (after
the search, the filters and the period, in the order on screen). Only for whoever may open the dashboard; test tickets never
leave; text somebody typed is never run as a formula.
READ ONLY — nothing is written (real tickets are only read).  Run:  python3 /app/tests/t648_ticket_export.py   (~20 s)."""
import io
import sys
from datetime import datetime, timedelta, timezone

import requests
from openpyxl import load_workbook

sys.path.insert(0, "/app/tests")
sys.path.insert(0, "/app/backend")
import t625_approver_told as t5  # noqa: E402
import ui617_view_as as u  # noqa: E402

db, BASE, login = u.db, u.BASE, t5.login
URL = BASE + "/api/tickets/export.xlsx"
UAE = timedelta(hours=4)
FAILS = []


def ok(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" | {str(info)[:1100]}"), flush=True)
    if not cond:
        FAILS.append(name)


def J(r):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"detail": r.text[:300]}


def sheet(r, name="Tickets"):
    return [list(x) for x in load_workbook(io.BytesIO(r.content))[name].iter_rows(values_only=True)]


def ddmm(v):
    return (v + UAE).strftime("%d/%m/%Y %H:%M") if v else None


def main():
    from routes.tickets import EXPORT_HEADS, tickets_excel
    Ad = login("9001")
    real = list(db.tickets.find({"is_test": {"$ne": True}}, {"_id": 0}).sort("created_at", -1).limit(60))
    ids = [t["ticket_id"] for t in real][::-1][5:45]   # an order that is neither the newest-first nor the number order
    r = requests.post(URL, json={"ticket_ids": ids, "filters": "Created 01/11/2026 – 30/11/2026 · Store: BARSHA"}, headers=Ad, timeout=120)
    today = (datetime.now(timezone.utc) + UAE).strftime("%Y-%m-%d")
    ok("the list comes back as an Excel file named after today", r.status_code == 200 and "spreadsheetml" in r.headers.get("content-type", "")
       and r.headers.get("content-disposition") == f'attachment; filename="tickets-{today}.xlsx"' and r.content[:2] == b"PK", (r.status_code, r.headers.get("content-disposition")))
    rows = sheet(r)
    by = {t["ticket_id"]: t for t in real}
    ok("one row a ticket under the column names, in exactly the order that was asked for", rows[0] == list(EXPORT_HEADS) and [x[0] for x in rows[1:]] == ids, ([x[0] for x in rows[1:6]], ids[:5]))
    names = {x["employee_id"]: x.get("name") for x in db.users.find({"employee_id": {"$in": [str(t.get("created_by")) for t in real]}}, {"_id": 0, "employee_id": 1, "name": 1})}
    bad = []
    for x in rows[1:]:
        t = by[x[0]]
        want = [t.get("subject") or t.get("title") or None, names.get(str(t.get("created_by"))) or t.get("created_by_name"), str(t.get("created_by") or "") or None,
                str(t.get("store_name") or t.get("store_id") or "").strip().upper() or "NO STORE", str(t.get("status") or "open").replace("_", " ").capitalize(), ddmm(t.get("created_at")),
                t.get("assigned_to_name") or None, ddmm(t.get("resolved_at")), ddmm(t.get("closed_at"))]
        got = [x[1], x[3], x[4], x[5], x[8], x[9], x[12], x[13], x[14]]
        if got != want:
            bad.append((x[0], got, want))
    ok("each row carries the ticket's subject, who raised it (name and ID), store, status, the UAE date and time it was created, who it is assigned to and when it was resolved / closed", not bad, bad[:2])
    waiting = [x for x in rows[1:] if by[x[0]].get("status") == "pending_approval"]
    done = [x for x in rows[1:] if by[x[0]].get("status") in ("closed", "rejected", "cancelled")]
    ok("…and who it is with now, since when — blank once it is finished", all(x[10] and x[11] for x in waiting) and all(x[10] is None and x[11] is None for x in done), (waiting[:1], done[:1]))
    about = dict((a, b) for a, b in sheet(r, "About"))
    ok("the About sheet says how many tickets, what the list was narrowed to, when and by whom it was downloaded",
       about.get("Tickets in this file") == len(ids) and about.get("Shown on the dashboard as") == "Created 01/11/2026 – 30/11/2026 · Store: BARSHA"
       and str(about.get("Downloaded (UAE)", "")).startswith((datetime.now(timezone.utc) + UAE).strftime("%d/%m/%Y")) and about.get("Downloaded by") == "QA-ADMIN (TEST) (9001)", about)

    test = db.tickets.find_one({"is_test": True}, {"_id": 0, "ticket_id": 1})
    mix = [ids[0], "NO-SUCH-TICKET", ids[0], ids[1]] + ([test["ticket_id"]] if test else [])
    r = requests.post(URL, json={"ticket_ids": mix}, headers=Ad, timeout=60)
    ok("a test ticket, an unknown number and a number sent twice do not add rows; no words for the filters reads 'All tickets'",
       r.status_code == 200 and [x[0] for x in sheet(r)[1:]] == ids[:2] and dict((a, b) for a, b in sheet(r, "About")).get("Shown on the dashboard as") == "All tickets", [x[0] for x in sheet(r)[1:]])
    e1, e2 = requests.post(URL, json={"ticket_ids": []}, headers=Ad, timeout=60), requests.post(URL, json={"ticket_ids": ["NO-SUCH-TICKET"]}, headers=Ad, timeout=60)
    ok("nothing to download → said so (an empty list); numbers that do not exist give a sheet with the headings only",
       e1.status_code == 400 and "No tickets to download" in J(e1).get("detail", "") and e2.status_code == 200 and len(sheet(e2)) == 1, (e1.status_code, J(e1), e2.status_code))
    codes = {e: requests.post(URL, json={"ticket_ids": ids[:3]}, headers=login(e), timeout=60) for e in ("9011", "9013")}
    out = requests.post(URL, json={"ticket_ids": ids[:3]}, timeout=60)
    ok("a store manager, an employee and anyone signed out get no file", all(x.status_code == 403 and x.content[:2] != b"PK" for x in codes.values()) and out.status_code in (401, 403),
       ({k: v.status_code for k, v in codes.items()}, out.status_code))

    row = ["TKT-X", "=HYPERLINK(\"http://x\",\"click\")", "", "=1+1", "1", "S", "D", "High", "Open", "", "", "", "", "", ""]
    wb = load_workbook(io.BytesIO(tickets_excel([row], [("Shown on the dashboard as", "=2+2")])))
    c1, c2, c3 = wb["Tickets"]["B2"], wb["Tickets"]["D2"], wb["About"]["B1"]
    ok("a subject or a search that starts with '=' stays plain text in the sheet — never a formula", [c.data_type for c in (c1, c2, c3)] == ["s", "s", "s"] and c1.value == row[1] and c3.value == "=2+2"
       and wb["Tickets"].auto_filter.ref == "A1:O2" and wb["Tickets"].freeze_panes == "A2", [(c.data_type, c.value) for c in (c1, c2, c3)])
    print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED'} ({len(FAILS)} failed)", flush=True)


if __name__ == "__main__":
    main()
    sys.exit(1 if FAILS else 0)
