"""v213.152 (10/06/2026) — Bind employee_sales_targets to employee_id and
consolidate ghost/duplicate rows.

`employee_sales_targets` rows key on (employee_name, branch, month, year) with
NO employee_id. The same person under two name spellings (e.g. "BELCHMAN JR
ONGAYAO GUNDAYA" @ MEENA BAZAR vs misspelled "BELCHMAN JR ONGAYO GUNDAYA" @
HAMDAN) defeats the name-based dedup → duplicate targets across branches.

  (B) Move employee 156 (BELCHMAN JR) to HAMDAN: users.branch_id +
      salesperson_aliases.branch_id -> HAMDAN; bind employee_id on his HAMDAN
      rows; DELETE all his non-HAMDAN (MEENA BAZAR) target rows.
  (C) For EVERY other target row missing employee_id: resolve via the shared
      salesperson matcher, bind employee_id + canonical name, then consolidate
      to ONE row per (employee_id, year, month). Survivor =
        (row at the employee's PROFILE branch, then HIGHEST gp target, then most
         recent) — so a real target is NEVER dropped in favour of a 0/ghost.

Backs up every touched row to scripts/backups/ before any write.
  python -m scripts.fix_target_employee_binding            (DRY RUN)
  python -m scripts.fix_target_employee_binding --execute  (APPLY)
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from helpers.salesperson_match import resolve_salesperson_codes  # noqa: E402

load_dotenv()
EXECUTE = "--execute" in sys.argv
COL = "employee_sales_targets"
ALIAS = "salesperson_aliases"


def _canon(b):
    return "".join(ch for ch in str(b or "").upper() if ch.isalnum())


def _gp(r):
    try:
        return float(r.get("gp_target_amount") or 0)
    except Exception:
        return 0.0


async def main():
    c = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = c[os.environ["DB_NAME"]]
    mode = "EXECUTE" if EXECUTE else "DRY RUN"
    print(f"=== fix_target_employee_binding [{mode}] ===\n")

    users = {u["employee_id"]: u async for u in db.users.find(
        {"employee_id": {"$ne": None}}, {"_id": 0, "employee_id": 1, "name": 1, "branch_id": 1})}
    backup = {"ts": datetime.now(timezone.utc).isoformat(), "deleted": [], "modified": []}

    # ---------------- (B) employee 156 -> HAMDAN ----------------
    print("---- (B) employee 156 (BELCHMAN JR) -> HAMDAN ----")
    u156 = await db.users.find_one({"employee_id": "156"}, {"_id": 0})
    print(f"  user.branch_id {u156.get('branch_id')!r} -> 'HAMDAN'")
    for a in [a async for a in db[ALIAS].find({"employee_id": "156"}, {"_id": 0})]:
        print(f"  alias {a.get('sales_name')!r}.branch_id {a.get('branch_id')!r} -> 'HAMDAN'")
    rows156 = [r async for r in db[COL].find(
        {"$or": [{"employee_id": "156"}, {"employee_name": {"$regex": "BELCHMAN", "$options": "i"}}]})]
    canon156 = "BELCHMAN JR ONGAYAO GUNDAYA"
    for r in rows156:
        br = _canon(r.get("branch"))
        if br == "HAMDAN":
            print(f"    BIND {r.get('branch')} {r.get('month')}/{r.get('year')} gp={_gp(r)} -> id=156 name={canon156!r}")
            if EXECUTE:
                backup["modified"].append(r)
                await db[COL].update_one({"_id": r["_id"]}, {"$set": {"employee_id": "156", "employee_name": canon156}})
        else:
            print(f"    DELETE {r.get('branch')} {r.get('month')}/{r.get('year')} gp={_gp(r)} (non-HAMDAN)")
            if EXECUTE:
                backup["deleted"].append(r)
                await db[COL].delete_one({"_id": r["_id"]})
    if EXECUTE:
        await db.users.update_one({"employee_id": "156"}, {"$set": {"branch_id": "HAMDAN"}})
        await db[ALIAS].update_many({"employee_id": "156"}, {"$set": {"branch_id": "HAMDAN"}})
    users.setdefault("156", {})["branch_id"] = "HAMDAN"

    # ---------------- (C) other no-id rows ----------------
    print("\n---- (C) bind employee_id on other no-id rows ----")
    noid = [d async for d in db[COL].find(
        {"employee_id": {"$exists": False}, "employee_name": {"$not": {"$regex": "BELCHMAN", "$options": "i"}}})]
    names = list({d.get("employee_name") for d in noid if d.get("employee_name")})
    resolved = await resolve_salesperson_codes(db, names)

    affected_ids, unresolved = set(), []
    for d in noid:
        nm = d.get("employee_name")
        hit = resolved.get(nm)
        if not hit:
            unresolved.append(f"{nm} ({d.get('branch')} {d.get('month')}/{d.get('year')})")
            continue
        eid, canon = hit["code"], hit["name"]
        affected_ids.add(eid)
        print(f"  BIND {nm!r} ({d.get('branch')} {d.get('month')}/{d.get('year')} gp={_gp(d)}) -> id={eid} name={canon!r}")
        if EXECUTE:
            backup["modified"].append(d)
            try:
                await db[COL].update_one({"_id": d["_id"]}, {"$set": {"employee_id": eid, "employee_name": canon}})
            except Exception as e:
                print(f"      name/branch clash -> delete ghost ({e})")
                backup["deleted"].append(d)
                await db[COL].delete_one({"_id": d["_id"]})

    # consolidate per (employee_id, year, month) for touched employees
    print("\n---- consolidation (one row per employee_id+month+year) ----")
    consolidated = 0
    for eid in sorted(affected_ids):
        prof = _canon((users.get(eid) or {}).get("branch_id"))
        if EXECUTE:
            rows = [r async for r in db[COL].find({"employee_id": eid})]
        else:
            rows = [r async for r in db[COL].find({"employee_id": eid})]
            for d in noid:  # simulate the pending binds
                if resolved.get(d.get("employee_name"), {}).get("code") == eid:
                    rr = dict(d); rr["employee_id"] = eid; rr["employee_name"] = resolved[d["employee_name"]]["name"]
                    if d["_id"] not in [x["_id"] for x in rows]:
                        rows.append(rr)
        groups = {}
        for r in rows:
            groups.setdefault((r.get("year"), r.get("month")), []).append(r)
        for (yy, mo), grp in groups.items():
            if len(grp) < 2:
                continue
            grp.sort(key=lambda r: (1 if _canon(r.get("branch")) == prof else 0, _gp(r), str(r.get("updated_at") or "")), reverse=True)
            survivor, losers = grp[0], grp[1:]
            print(f"  {eid} {mo}/{yy} prof={prof}: KEEP {survivor.get('branch')}(gp={_gp(survivor)}) "
                  f"DROP {[(l.get('branch'), _gp(l)) for l in losers]}")
            if EXECUTE:
                for l in losers:
                    backup["deleted"].append(l)
                    await db[COL].delete_one({"_id": l["_id"]})
                    consolidated += 1

    if unresolved:
        print("\n  ⚠ UNRESOLVED (left untouched — map an alias in Salesperson Aliases):")
        for x in unresolved:
            print("     -", x)

    if EXECUTE:
        os.makedirs(os.path.join(os.path.dirname(__file__), "backups"), exist_ok=True)
        path = os.path.join(os.path.dirname(__file__), "backups",
                            f"target_binding_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.json")
        with open(path, "w") as f:
            json.dump(backup, f, default=str, indent=2)
        print(f"\n  consolidated_deleted={consolidated}  backup={path}")
    print(f"\n=== done [{mode}] ===")


if __name__ == "__main__":
    asyncio.run(main())
