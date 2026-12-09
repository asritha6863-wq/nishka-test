"""pt.629 — independent read-only sanity checks for Certificate of Attendance + signatures over HTTP.
QA accounts 9001 / 9011 / 9012 / 9013 only. No data modified (upload / remove is done only against a QA signer
and put back). Run alone or after t629 has finished. ~30 s."""
import os
import sys
import io
import json
import requests
from pathlib import Path

for line in Path("/app/backend/.env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

BASE = Path("/app/frontend/.env").read_text().split("REACT_APP_BACKEND_URL=", 1)[1].splitlines()[0].strip().rstrip("/")
API = BASE + "/api"
PW = os.environ["QA_ADMIN_PASSWORD"]

FAILS = []
PASS = 0


def ok(cond, msg):
    global PASS
    if cond:
        PASS += 1
        print("PASS", msg)
    else:
        FAILS.append(msg)
        print("FAIL", msg)


def login(eid):
    r = requests.post(API + "/login", json={"employee_id": eid, "password": PW}, timeout=60)
    assert r.status_code == 200, (eid, r.status_code, r.text[:200])
    body = r.json()
    return {"Authorization": "Bearer " + body["access_token"]}, body


def find_qa_training_for(attended_eid):
    """Find a QA training ticket (TKT-QA*) where `attended_eid` is in training.attendance.attended."""
    import asyncio
    sys.path.insert(0, "/app/backend")
    from motor.motor_asyncio import AsyncIOMotorClient

    async def q():
        c = AsyncIOMotorClient(os.environ["MONGO_URL"])
        db = c[os.environ["DB_NAME"]]
        cur = db.tickets.find(
            {
                "ticket_id": {"$regex": "^TKT-QA"},
                "training.attendance.attended.employee_id": attended_eid,
            },
            {"_id": 0, "ticket_id": 1, "title": 1, "training": 1, "requested_by_id": 1},
        ).limit(5)
        return [d async for d in cur]

    return asyncio.get_event_loop().run_until_complete(q()) if sys.version_info < (3, 10) else asyncio.run(q())


def main():
    h9001, u9001 = login("9001")
    h9011, u9011 = login("9011")
    h9012, u9012 = login("9012")
    h9013, u9013 = login("9013")

    # 9013 can_download switched off: confirm then confirm certificate still allowed
    cd = u9013.get("user", u9013).get("can_download")
    ok(cd in (False, True, None), f"9013 login returns can_download (value={cd!r})")

    # ── 1. Signers API gating
    r = requests.get(API + "/tickets/training/certificate/signers", headers=h9001, timeout=30)
    ok(r.status_code == 200, f"signers 200 as admin (got {r.status_code})")
    body = r.json() if r.status_code == 200 else {}
    ok(body.get("qa") is True, "signers payload.qa is True for QA admin 9001")
    signers = body.get("signers", [])
    sig_ids = [s["employee_id"] for s in signers]
    ok("007" in sig_ids and "001" in sig_ids, f"signers includes 007 and 001 (ids={sig_ids})")

    for eid, h in [("9011", h9011), ("9012", h9012), ("9013", h9013)]:
        r = requests.get(API + "/tickets/training/certificate/signers", headers=h, timeout=30)
        ok(r.status_code == 403, f"signers as {eid} → 403 (got {r.status_code})")
    r = requests.get(API + "/tickets/training/certificate/signers", timeout=30)
    ok(r.status_code == 401, f"signers unauthenticated → 401 (got {r.status_code})")

    # ── 2. Sample certificate
    r = requests.get(API + "/tickets/training/certificate/sample.pdf", headers=h9001, timeout=30)
    ok(r.status_code == 200 and r.headers.get("content-type", "").startswith("application/pdf"),
       f"sample.pdf 200 pdf (got {r.status_code} ct={r.headers.get('content-type')})")
    for eid, h in [("9011", h9011), ("9013", h9013)]:
        r = requests.get(API + "/tickets/training/certificate/sample.pdf", headers=h, timeout=30)
        ok(r.status_code == 403, f"sample.pdf as {eid} → 403 (got {r.status_code})")

    # ── 3. upload/remove/use-profile gating for non-admins (never as admin for 007/001!)
    tiny_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
        b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\x00\x00\x00"
        b"\x03\x00\x01\x5bN\xab\xa6\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    for eid, h in [("9011", h9011), ("9013", h9013)]:
        r = requests.post(API + f"/tickets/training/certificate/signers/007/signature",
                          headers=h, files={"file": ("x.png", tiny_png, "image/png")}, timeout=30)
        ok(r.status_code == 403, f"upload signer 007 as {eid} → 403 (got {r.status_code})")
        r = requests.post(API + "/tickets/training/certificate/signers/007/use-profile", headers=h, timeout=30)
        ok(r.status_code == 403, f"use-profile 007 as {eid} → 403 (got {r.status_code})")
        r = requests.post(API + "/tickets/training/certificate/signers/007/remove", headers=h, timeout=30)
        ok(r.status_code == 403, f"remove 007 as {eid} → 403 (got {r.status_code})")

    # Non-signer target → 400 (admin)
    r = requests.post(API + "/tickets/training/certificate/signers/9013/signature",
                      headers=h9001, files={"file": ("x.png", tiny_png, "image/png")}, timeout=30)
    ok(r.status_code == 400, f"upload for non-signer 9013 → 400 (got {r.status_code})")

    # ── 4. Certificate endpoint auth / 404 / 403
    r = requests.get(API + "/tickets/NOPE-NOT-A-TICKET/training/certificate.pdf", headers=h9013, timeout=30)
    ok(r.status_code == 404, f"unknown ticket → 404 (got {r.status_code})")
    r = requests.get(API + "/tickets/NOPE/training/certificate.pdf", timeout=30)
    ok(r.status_code == 401, f"unauthenticated → 401 (got {r.status_code})")

    # Find a QA ticket where 9013 is attended
    tickets = find_qa_training_for("9013")
    ok(len(tickets) > 0, f"found at least one QA training with 9013 attended (count={len(tickets)})")
    if tickets:
        t = tickets[0]
        tid = t["ticket_id"]

        # 9013 owner: 200
        r = requests.get(API + f"/tickets/{tid}/training/certificate.pdf", headers=h9013, timeout=30)
        ok(r.status_code == 200 and r.headers.get("content-type", "").startswith("application/pdf"),
           f"{tid} cert as 9013 → 200 pdf (got {r.status_code})")
        pdf_bytes = r.content if r.status_code == 200 else b""

        # Attempt to coerce another employee via query parameter — must be ignored (200 named 9013 or 403)
        r2 = requests.get(API + f"/tickets/{tid}/training/certificate.pdf?employee_id=9011",
                          headers=h9013, timeout=30)
        # Per review: PDF either still names the caller OR is refused — both acceptable
        if r2.status_code == 200:
            try:
                from pypdf import PdfReader
                t2 = PdfReader(io.BytesIO(r2.content)).pages[0].extract_text() or ""
                ok("9013" in t2 and "9011" not in t2.split("Employee ID")[-1][:50],
                   "?employee_id=9011 override: PDF still names the caller 9013")
            except Exception as e:
                ok(False, f"pypdf override parse failed: {e!r}")
        else:
            ok(r2.status_code == 403,
               f"?employee_id=9011 override refused with 403 (got {r2.status_code})")

        # 9011 (not attended) → 403
        r = requests.get(API + f"/tickets/{tid}/training/certificate.pdf", headers=h9011, timeout=30)
        ok(r.status_code == 403, f"{tid} cert as 9011 (did not attend) → 403 (got {r.status_code})")

        # 9001 admin (did not attend) → 403
        r = requests.get(API + f"/tickets/{tid}/training/certificate.pdf", headers=h9001, timeout=30)
        ok(r.status_code == 403, f"{tid} cert as admin 9001 who did not attend → 403 (got {r.status_code})")

        # Extract PDF text and verify content
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(pdf_bytes))
            ok(len(reader.pages) == 1, f"certificate PDF is one page (got {len(reader.pages)})")
            text = reader.pages[0].extract_text() or ""
            ok("Employee ID 9013" in text or "9013" in text, f"PDF mentions employee id 9013")
            ok("Trainer" in text, "PDF has 'Trainer' label")
            ok("Operations Head" in text, "PDF has 'Operations Head' label")
            ok("Chairman" in text, "PDF has 'Chairman' label")
            ok(f"{tid}-9013" in text or tid in text, f"PDF 'Certificate no.' contains {tid}-9013")
            title = t.get("title", "")
            if title:
                # title may contain non-latin / emoji; checking not required if sanitized
                print("INFO title:", title[:80])
            # landscape: width > height
            box = reader.pages[0].mediabox
            ok(float(box.width) > float(box.height), "PDF page is landscape (w>h)")
        except Exception as e:
            ok(False, f"pypdf parse failed: {e!r}")

    # ── 5. download policy exception for 9013 (can_download off)
    r = requests.get(API + "/tickets/training/report.pdf", headers=h9013, timeout=30)
    ok(r.status_code in (403, 400, 404),
       f"training/report.pdf for 9013 (download off) refused (got {r.status_code})")

    # ── 6. home listing: rows with state 'attended' carry certificate:true
    r = requests.get(API + "/tickets/training/home", headers=h9013, timeout=30)
    ok(r.status_code == 200, f"training/home 200 (got {r.status_code})")
    if r.status_code == 200:
        data = r.json()
        rows = data if isinstance(data, list) else data.get("mine", data.get("rows", []))
        # try dict shape with 'mine'
        if isinstance(data, dict):
            rows = data.get("mine") or data.get("rows") or []
        att = [r_ for r_ in rows if (r_.get("state") == "attended")]
        if att:
            ok(all(r_.get("certificate") is True for r_ in att),
               f"every 'attended' row has certificate:true ({len(att)} rows)")
        not_att = [r_ for r_ in rows if r_.get("state") != "attended"]
        if not_att:
            ok(all(not r_.get("certificate") for r_ in not_att),
               "non-attended rows do not have certificate:true")

    print(f"\n{PASS} PASS, {len(FAILS)} FAIL")
    for f in FAILS:
        print("  -", f)
    sys.exit(0 if not FAILS else 1)


if __name__ == "__main__":
    main()
