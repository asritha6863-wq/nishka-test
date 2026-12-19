"""Walk one candidate through the whole hiring flow, from the vacancy request to Joined, against a running server.

    python scripts/hr_flow_demo.py --requester 9011 --admin 9001

Steps (each prints what happened; the run stops at the first problem with the server's message):
   1 vacancy request (requester = a Department Head)      2 Internal Controller verifies (admin)
   3 HR publishes the job                                  4 a candidate applies on the careers page
   5 HR shortlists and invites                             6 candidate portal: code, form, passport + photo, send
   7 HR approves the documents                             8 interviews: HR round (admin), Department Head round (requester)
   9 HR Manager sends the offer (admin)                   10 candidate accepts      11 HR marks Joined -> employee record

Who:      --requester  heads a department (Departments master) and raises the request; also does the Department Head interview
          --admin      Super Admin / HR Manager: verifies as Internal Controller, publishes, invites, interviews, offers, joins
          The two must be different people (nobody approves their own request). No MD or Chairman round is used.
Password: env HR_DEMO_PASSWORD (same for both accounts) or typed when asked.
Code:     the candidate's one-time code is read from the answer when the server runs with HR_DEV_SHOW_CODE=1; otherwise you type
          the code from the e-mail sent to --email.
Safety:   runs only against localhost unless --allow-remote is given. It creates a real vacancy, job, candidate and employee record
          (names start with "DEMO"), so use a test database."""
import argparse
import datetime as dt
import getpass
import os
import struct
import sys
import time
import zlib
from urllib.parse import urlparse

import httpx

TODAY = dt.date.today()


def fail(step: str, r: httpx.Response):
    try:
        detail = r.json().get("detail")
    except Exception:  # noqa: BLE001
        detail = r.text[:300]
    print(f"\n  STOPPED at {step}: HTTP {r.status_code} - {detail}")
    sys.exit(1)


def ok(n: int, text: str):
    print(f"  [{n:>2}] OK  {text}")


class Api:
    def __init__(self, base: str):
        self.c = httpx.Client(base_url=base.rstrip("/"), timeout=120)

    def login(self, eid: str, password: str) -> dict:
        r = self.c.post("/api/login", json={"employee_id": eid, "password": password})
        if r.status_code != 200:
            fail(f"sign-in as {eid}", r)
        body = r.json()
        if body.get("otp_required") or body.get("challenge_id"):
            code = body.get("dev_otp") or input(f"  Sign-in code sent to {eid}: ").strip()
            r = self.c.post("/api/signin-code/verify", json={"challenge_id": body["challenge_id"], "code": code})
            if r.status_code != 200:
                fail(f"sign-in code for {eid}", r)
            body = r.json()
        token = body.get("access_token")
        if not token:
            print(f"  STOPPED: no access token in the sign-in answer for {eid}.")
            sys.exit(1)
        return {"Authorization": f"Bearer {token}"}

    def call(self, step: str, method: str, path: str, headers: dict, **kw) -> dict:
        r = self.c.request(method, path, headers=headers, **kw)
        if r.status_code >= 300:
            fail(step, r)
        return r.json() if r.content else {}


def tiny_pdf(lines) -> bytes:
    """A one-page PDF with plain text (enough for the CV reader and the 'checked by content' rule)."""
    text = "BT /F1 12 Tf 50 780 Td 16 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            f"<< /Length {len(text)} >>\nstream\n{text}\nendstream"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def tiny_png() -> bytes:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xc0\x43\x65" * 8 for _ in range(8))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://127.0.0.1:8001", help="server address (default the local backend)")
    ap.add_argument("--requester", default="9011", help="Department Head who raises the request (default 9011)")
    ap.add_argument("--admin", default="9001", help="Super Admin / HR Manager (default 9001)")
    ap.add_argument("--department", help="department to use (default: the first one the requester heads)")
    ap.add_argument("--email", help="candidate e-mail (default demo.<time>@example.com, which receives nothing)")
    ap.add_argument("--allow-remote", action="store_true", help="allow a server that is not on this computer")
    a = ap.parse_args()

    host = urlparse(a.base).hostname or ""
    if host not in ("127.0.0.1", "localhost") and not a.allow_remote:
        print(f"{a.base} is not on this computer. This script creates real records; add --allow-remote only for a test server.")
        sys.exit(2)
    if a.requester == a.admin:
        print("--requester and --admin must be different people (nobody may approve their own request).")
        sys.exit(2)
    password = os.environ.get("HR_DEMO_PASSWORD") or getpass.getpass("Password for both accounts: ")
    stamp = time.strftime("%H%M%S")
    email = (a.email or f"demo.{stamp}@example.com").strip().lower()
    api = Api(a.base)
    print(f"Server {a.base} - requester {a.requester}, admin {a.admin}, candidate {email}\n")

    req = api.login(a.requester, password)
    adm = api.login(a.admin, password)

    # 1 vacancy request
    depts = api.call("my departments", "GET", "/api/hr/vacancies/my-departments", req).get("departments") or []
    dept = a.department or (depts[0] if depts else None)
    if not dept or dept not in depts:
        print(f"  STOPPED: {a.requester} heads no department{' called ' + a.department if a.department else ''}. "
              f"Set them as head in the Departments master first. Departments they head: {depts or 'none'}")
        sys.exit(1)
    v = api.call("create the vacancy request", "POST", "/api/hr/vacancies", req, json={
        "department": dept, "title": f"DEMO Sales Associate {stamp}", "headcount": 1, "reason": "new",
        "needed_by": (TODAY + dt.timedelta(days=45)).isoformat(), "manager_level": False,
        "job_description": "Serve customers in the store, explain gold and diamond jewellery, reach monthly sales targets.",
        "requirements": {"education": "Graduate", "experience": "Retail sales", "technical_skills": ["Jewellery sales"],
                         "soft_skills": ["Communication"], "languages": ["English"], "min_years": 1}})
    vid = v["vacancy_id"]
    v = api.call("submit the request", "POST", f"/api/hr/vacancies/{vid}/submit", req)
    ok(1, f"vacancy {v['job_code']} raised by {a.requester} in {dept} -> {v['status']}")

    # 2 Internal Controller verifies (no Chairman interview: approved at once, the job is created)
    v = api.call("verify the request", "POST", f"/api/hr/vacancies/{vid}/ic/verify", adm,
                 json={"salary_min": 4000, "salary_max": 6000, "location": "Dubai", "chairman_interview": False, "note": "demo"})
    job = v.get("job") or {}
    if v.get("status") != "approved" or not job.get("job_id"):
        print(f"  STOPPED: after verify the status is {v.get('status')} and no job was created.")
        sys.exit(1)
    ok(2, f"verified by {a.admin} -> approved, job {job['job_id']}")

    # 3 publish
    j = api.call("publish the job", "POST", f"/api/hr/jobs/{job['job_id']}/publish", adm)
    ok(3, f"published -> {j['status']} (apply page /apply/{j['apply_slug']})")

    # 4 apply on the careers page (public, no sign-in)
    cv = tiny_pdf([f"DEMO Candidate {stamp}", email, "+971500000000", "Sales Associate, 3 years of jewellery retail sales",
                   "Bachelor of Commerce", "English, Hindi"])
    r = api.c.post(f"/api/public/careers/apply/{j['apply_slug']}",
                   data={"full_name": f"DEMO Candidate {stamp}", "email": email, "consent": "yes", "phone": "+971500000000",
                         "city": "Dubai", "experience": "3", "notice_period": "1 month"},
                   files={"cv": ("demo_cv.pdf", cv, "application/pdf")})
    if r.status_code >= 300:
        fail("apply on the careers page", r)
    lst = api.call("find the candidate", "GET", "/api/hr/candidates", adm, params={"job_id": job["job_id"], "q": email})
    cand = next((x for x in lst.get("items", []) if x.get("email") == email), None)
    if not cand:
        print("  STOPPED: the application was accepted but the candidate is not in the HR list.")
        sys.exit(1)
    cid = cand["candidate_id"]
    ok(4, f"applied as {email} -> candidate {cid}, stage {cand['stage']}, CV score {(cand.get('score') or {}).get('total')}")

    # 5 shortlist + invite
    api.call("shortlist", "POST", f"/api/hr/candidates/{cid}/stage", adm, json={"stage": "shortlisted", "note": "demo"})
    inv = api.call("send the invitation", "POST", f"/api/hr/candidates/{cid}/invite", adm, json={"note": "demo"})
    link = inv["link"]
    if "/candidate/" not in link:
        print(f"  STOPPED: the invitation points to the company careers site ({link}); this script needs the app's own candidate page.")
        sys.exit(1)
    token = link.rsplit("/candidate/", 1)[1].split("?")[0]
    ok(5, f"shortlisted and invited -> {link}")

    # 6 candidate portal
    pc = f"/api/public/candidate/{token}"
    sent = api.call("ask for the portal code", "POST", f"{pc}/send-code", {})
    code = sent.get("dev_code") or input(f"  Code e-mailed to {sent.get('email_hint')}: ").strip()
    sess = {"X-Portal-Session": api.call("enter the code", "POST", f"{pc}/verify", {}, json={"code": code})["session"]}
    api.call("save the application form", "PUT", f"{pc}/application", sess, json={
        "phone": "+971500000000", "nationality": "Indian", "date_of_birth": "1995-04-12", "current_location": "Dubai",
        "notice_period": "1 month", "expected_salary": 5000, "visa_status": "visit", "education": "Bachelor of Commerce, 2016",
        "work_experience": "Jewellery sales associate, 3 years", "languages": ["English", "Hindi"]})
    for kind, name, data, mime in (("passport", "passport.pdf", tiny_pdf(["DEMO passport"]), "application/pdf"),
                                   ("photo", "photo.png", tiny_png(), "image/png")):
        api.call(f"upload the {kind}", "POST", f"{pc}/documents", sess, data={"doc_type": kind}, files={"file": (name, data, mime)})
    api.call("send the application form", "POST", f"{pc}/application/submit", sess)
    ok(6, "candidate signed in with the code, filled the form, uploaded passport + photo and sent it")

    # 7 HR approves the documents
    portal = api.call("read the candidate's portal", "GET", f"/api/hr/candidates/{cid}/portal", adm)
    for d in portal.get("documents", []):
        api.call(f"approve the {d['type']}", "POST", f"/api/hr/candidates/{cid}/documents/{d['doc_id']}/review", adm, json={"decision": "approve"})
    ok(7, f"{len(portal.get('documents', []))} documents approved")

    # 8 interviews, round by round
    api.call("start the interviews", "POST", f"/api/hr/candidates/{cid}/interviews/start", adm)
    who = {"hr": (adm, a.admin), "department_head": (req, a.requester)}
    when = (dt.datetime.now() + dt.timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0).isoformat()
    for _ in range(6):
        rounds = api.call("read the rounds", "GET", f"/api/hr/candidates/{cid}/interviews", adm)
        active = next((x for x in rounds if x.get("status") == "active"), None)
        if not active:
            break
        if active["level"] not in who:
            print(f"  STOPPED: the next round is '{active['level']}' (MD / Chairman); sign in as that person to finish it.")
            sys.exit(1)
        hdr, eid = who[active["level"]]
        api.call(f"schedule the {active['level']} round", "PUT", f"/api/hr/interviews/{active['interview_id']}/schedule", adm,
                 json={"at": when, "mode": "in_person", "place": "Head office"})
        api.call(f"submit the {active['level']} evaluation", "POST", f"/api/hr/interviews/{active['interview_id']}/submit", hdr, json={
            "communication": 8, "knowledge": 7, "experience": 7, "attitude": 9, "recommendation": "proceed", "comments": "Good fit for the store (demo)."})
        ok(8, f"{active.get('label') or active['level']} round: scheduled for {when[:16]}, {eid} recommends proceed")

    # 9 offer (the HR Manager's own offer goes out at once)
    start = (TODAY + dt.timedelta(days=30)).isoformat()
    off = api.call("send the offer", "POST", f"/api/hr/candidates/{cid}/offer", adm, json={
        "salary_monthly": 5000, "allowances": "Housing and transport as per policy", "start_date": start, "probation_months": 6,
        "valid_until": (TODAY + dt.timedelta(days=7)).isoformat()})
    if off.get("draft"):
        api.call("approve the offer", "POST", f"/api/hr/candidates/{cid}/offer/approve", adm)
    ok(9, f"offer sent: AED 5,000 a month, start {start}")

    # 10 candidate accepts
    api.call("accept the offer", "POST", f"{pc}/offer/accept", sess)
    ok(10, "candidate accepted the offer on the portal")

    # 11 joined
    jn = api.call("mark as joined", "POST", f"/api/hr/candidates/{cid}/join", adm,
                  json={"joining_date": start, "kind": "employee", "designation": "Sales Associate"})
    emp = jn.get("employee") or {}
    ok(11, f"joined -> employee {emp.get('employee_code') or emp.get('code') or jn}")
    print("\nDone. Open HR -> Candidates and HR -> Employees in the app to see the records.")


if __name__ == "__main__":
    main()
