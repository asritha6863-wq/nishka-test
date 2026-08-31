"""Staff List import — updates existing staff (contact + HR core) and creates
new joiners. Matches by Employee ID (normalised to 3-digit). NEVER blanks an
existing field when the source cell is empty. Dry-run by default.

Run dry:   python import_staff.py
Execute:   python import_staff.py --go
"""
import os
import sys
import datetime
import openpyxl
from pymongo import MongoClient
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(HERE)), ".env"))
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

GO = "--go" in sys.argv

# column indices
C = dict(sl=0, id=1, name=2, desig=3, grade=4, doj=5, dob=6, division=7, dept=8,
         section=9, loc=10, status=11, off_email=28, per_email=29,
         off_pref=30, off_mob=31, per_pref=32, per_mob=33)


def cell(r, i):
    v = r[i] if i < len(r) else None
    if v is None:
        return ""
    if isinstance(v, datetime.datetime):
        return v
    return str(v).strip()


def norm_id(x):
    x = str(x).strip()
    return x.zfill(3) if x.isdigit() else x


def iso_date(v):
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    return ""


def ddmmyyyy(v):
    if isinstance(v, datetime.datetime):
        return v.strftime("%d%m%Y")
    return ""


def full_phone(pref, num):
    p = "".join(ch for ch in str(pref) if ch.isdigit())
    n = "".join(ch for ch in str(num) if ch.isdigit())
    if not n:
        return ""
    return "+" + p + n


def map_branch(loc):
    u = loc.strip().upper()
    if not u:
        return None
    if u == "MUSSAFAH":
        return "MUSAFFAH"
    if u == "MEENA BAZAR":
        return "MEENA BAZAR"
    if u == "INDIA":
        return "India"
    return u  # HO, KARAMA, HAMDAN, SAFARI MALL, BARSHA


wb = openpyxl.load_workbook(os.path.join(HERE, "staff.xlsx"), data_only=True, read_only=True)
ws = wb[wb.sheetnames[0]]
rows = [r for r in list(ws.iter_rows(values_only=True))[1:]
        if any((c is not None and str(c).strip() != "") for c in r)]

app_ids = set(norm_id(u.get("employee_id", "")) for u in DB.users.find({}, {"employee_id": 1}))

field_counts = {}
existing_n = new_n = 0
new_payloads = []
sample_diffs = []
branch_tally = {}
blanks_skipped = {"official_email": 0, "personal_email": 0}
update_ops = []  # (norm_id, set_dict)

for r in rows:
    nid = norm_id(cell(r, C["id"]))
    upd = {}
    # contact
    oe = cell(r, C["off_email"])
    pe = cell(r, C["per_email"])
    if oe:
        upd["work_email"] = oe.lower()
        upd["email"] = oe.lower()
    else:
        blanks_skipped["official_email"] += 1
    if pe:
        upd["personal_email"] = pe.lower()
    else:
        blanks_skipped["personal_email"] += 1
    off = full_phone(cell(r, C["off_pref"]), cell(r, C["off_mob"]))
    per = full_phone(cell(r, C["per_pref"]), cell(r, C["per_mob"]))
    if off:
        upd["official_mobile"] = off
    if per:
        upd["personal_mobile"] = per
    legacy = off or per
    if legacy:
        upd["mobile_number"] = legacy
    # HR core (1b)
    for src, dst in [("desig", "designation"), ("dept", "department"), ("division", "division")]:
        val = cell(r, C[src])
        if val:
            upd[dst] = val
    b = map_branch(cell(r, C["loc"]))
    if b:
        upd["branch_id"] = b
        branch_tally[b] = branch_tally.get(b, 0) + 1
    dob = iso_date(cell(r, C["dob"]))
    if dob:
        upd["date_of_birth"] = dob
    doj = iso_date(cell(r, C["doj"]))
    if doj:
        upd["date_of_joining"] = doj

    for k in upd:
        field_counts[k] = field_counts.get(k, 0) + 1

    if nid in app_ids:
        existing_n += 1
        update_ops.append((nid, upd))
        if len(sample_diffs) < 4:
            sample_diffs.append((nid, cell(r, C["name"]), {k: upd[k] for k in ("work_email", "official_mobile", "personal_mobile", "designation", "branch_id", "date_of_birth") if k in upd}))
    else:
        new_n += 1
        name = cell(r, C["name"])
        parts = name.split()
        payload = {
            "employee_id": nid,
            "password": ddmmyyyy(cell(r, C["dob"])) or "changeme",
            "first_name": parts[0] if parts else name,
            "middle_name": " ".join(parts[1:-1]) if len(parts) > 2 else "",
            "last_name": parts[-1] if len(parts) > 1 else "",
            "role": "director" if "director" in cell(r, C["desig"]).lower() else "employee",
            "branch_id": map_branch(cell(r, C["loc"])) or "HO",
            "designation": cell(r, C["desig"]),
            "department": cell(r, C["dept"]),
            "work_email": (oe or pe or f"{nid}@nishkajewellery.com").lower(),
            "personal_email": pe.lower() if pe else "",
            "official_mobile": off, "personal_mobile": per,
            "date_of_birth": dob, "date_of_joining": doj,
            "name": name,
        }
        new_payloads.append(payload)

print("=" * 70)
print("DRY RUN" if not GO else "EXECUTING")
print("Total file rows:", len(rows))
print("UPDATE existing:", existing_n, "| CREATE new:", new_n)
print("Fields that WILL be set (count of rows):")
for k in sorted(field_counts):
    print("   ", field_counts[k], "x", k)
print("Blank source cells SKIPPED (kept existing):", blanks_skipped)
print("Branch tally after mapping:", branch_tally)
print("Sample update diffs:")
for nid, nm, d in sample_diffs:
    print("   ", nid, nm[:24], "->", d)
print("NEW joiner payloads:")
for p in new_payloads:
    print("   ", p["employee_id"], p["name"], "| role", p["role"], "| branch", p["branch_id"],
          "| off", p["official_mobile"], "| email", p["work_email"], "| pwd", p["password"])
print("=" * 70)

if GO:
    upd_done = 0
    for nid, setd in update_ops:
        if not setd:
            continue
        setd["updated_at"] = datetime.datetime.utcnow().isoformat()
        res = DB.users.update_one({"employee_id": nid}, {"$set": setd})
        upd_done += res.modified_count
    print("UPDATED docs modified:", upd_done)
    print("NEW creates are handled via API (run create step separately).")
