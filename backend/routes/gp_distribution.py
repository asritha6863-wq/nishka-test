"""GP Target Distribution — split a branch's Gross-Profit target across the
team's individual `employee_sales_targets.gp_target_amount`.

Flow (director/HR):
  1. GET  /api/gp-distribution/team   — branch GP target (auto-filled from the
     HR "Store Sales Targets" screen) + every active employee in the branch
     with their current GP target and last-N-months actual GP (for the smart
     split suggestion).
  2. Smart / Equal split are computed on the client from the data above.
  3. POST /api/gp-distribution/ai-refine — optional LLM split with a short
     rationale per person (Emergent LLM key, gpt-5.2).
  4. Save reuses POST /api/targets/employee/bulk (role-checked + audited).
"""
from calendar import monthrange
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from database import db, EMERGENT_AVAILABLE, EMERGENT_LLM_KEY, LlmChat, UserMessage
from helpers.ai_models import TEXT_MODEL
from helpers.branch_scope import normalize_branch, branch_match_regex
from helpers.salesperson_match import resolve_salesperson_codes, normalize_person_name

router = APIRouter(prefix="/api", tags=["Targets"])

SALES_TARGETS_COL = "sales_targets"          # branch GP target (HR screen), category='gp'
EMP_TARGETS_COL = "employee_sales_targets"   # per-employee targets


def _last_n_months(year: int, month: int, n: int):
    """Date range (YYYY-MM-DD) covering the n calendar months immediately
    before (year, month)."""
    months = []
    y, m = year, month
    for _ in range(n):
        m -= 1
        if m == 0:
            m, y = 12, y - 1
        months.append((y, m))
    months.sort()
    fy, fm = months[0]
    ly, lm = months[-1]
    return f"{fy:04d}-{fm:02d}-01", f"{ly:04d}-{lm:02d}-{monthrange(ly, lm)[1]:02d}"


@router.get("/gp-distribution/team")
async def get_distribution_team(
    branch: str = Query(..., description="Branch (canonical short name, e.g. KARAMA)"),
    month: int = Query(..., ge=1, le=12),
    year: int = Query(..., ge=2020, le=2100),
    history_months: int = Query(3, ge=1, le=12),
):
    """Branch GP target + active branch employees with current GP target and
    recent actual GP (for the proportional 'smart split')."""
    canon = normalize_branch(branch)

    # 1. Branch GP target from the HR "Store Sales Targets" screen.
    gp_doc = await db[SALES_TARGETS_COL].find_one(
        {"category": "gp", "month": month, "year": year,
         "branch_id": branch_match_regex(branch)},
        {"_id": 0, "target": 1},
    )
    branch_gp_target = float(gp_doc.get("target")) if gp_doc else 0.0

    # 2. Active employees assigned to this branch.
    employees = []
    name_to_emp = {}
    async for u in db.users.find(
        {"is_active": {"$ne": False}},
        {"_id": 0, "employee_id": 1, "name": 1, "designation": 1,
         "branch_id": 1, "branch": 1},
    ):
        ub = normalize_branch(u.get("branch_id") or u.get("branch") or "")
        if ub != canon:
            continue
        if not u.get("name"):
            continue
        nm = normalize_person_name(u.get("name"))
        emp = {
            "employee_id": u.get("employee_id"),
            "employee_name": nm,
            "designation": u.get("designation") or "",
            "current_gp_target": 0.0,
            "current_sales_target": 0.0,
            "history_gp": 0.0,
        }
        employees.append(emp)
        name_to_emp[nm] = emp

    # 3. Existing per-employee targets for this month → current values.
    async for t in db[EMP_TARGETS_COL].find(
        {"month": month, "year": year},
        {"_id": 0, "employee_name": 1, "branch": 1,
         "gp_target_amount": 1, "target_amount": 1},
    ):
        if normalize_branch(t.get("branch") or "") != canon:
            continue
        emp = name_to_emp.get(normalize_person_name(t.get("employee_name") or ""))
        if emp:
            emp["current_gp_target"] = float(t.get("gp_target_amount") or 0)
            emp["current_sales_target"] = float(t.get("target_amount") or 0)

    # 4. Recent actual GP per salesperson → attribute to employees.
    date_from, date_to = _last_n_months(year, month, history_months)
    sp_gp = {}
    pipeline = [
        {"$match": {"date": {"$gte": date_from, "$lte": date_to},
                    "branch": branch_match_regex(canon)}},
        {"$group": {"_id": "$sales_person", "gp": {"$sum": "$profit"}}},
    ]
    async for r in db.sales_invoices.aggregate(pipeline):
        sp = r.get("_id")
        if sp:
            sp_gp[sp] = float(r.get("gp") or 0)

    if sp_gp:
        resolved = await resolve_salesperson_codes(db, list(sp_gp.keys()))
        code_to_emp = {e["employee_id"]: e for e in employees if e["employee_id"]}
        for sp, gp in sp_gp.items():
            info = resolved.get(sp)
            emp = None
            if info and info.get("code") in code_to_emp:
                emp = code_to_emp[info["code"]]
            else:
                emp = name_to_emp.get(normalize_person_name(sp))
            if emp:
                emp["history_gp"] = round(emp["history_gp"] + gp, 2)

    employees.sort(key=lambda e: (-e["history_gp"], e["employee_name"]))
    total_history_gp = round(sum(e["history_gp"] for e in employees), 2)

    return {
        "branch": canon,
        "month": month,
        "year": year,
        "history_months": history_months,
        "history_range": {"from": date_from, "to": date_to},
        "branch_gp_target": branch_gp_target,
        "branch_gp_target_source": "hr_store_targets" if gp_doc else "none",
        "total_history_gp": total_history_gp,
        "employees": employees,
    }


class AiRefineEmployee(BaseModel):
    employee_name: str
    designation: Optional[str] = ""
    history_gp: float = 0.0


class AiRefineRequest(BaseModel):
    branch: str
    month: int
    year: int
    branch_gp_target: float
    employees: List[AiRefineEmployee]


def _rebalance_to_total(items: List[dict], total: float) -> List[dict]:
    """Scale gp_target values so they sum exactly to `total` (largest-remainder
    rounding puts any leftover on the biggest allocation)."""
    raw_sum = sum(max(0.0, i["gp_target"]) for i in items)
    if raw_sum <= 0:
        # Even split fallback.
        n = len(items) or 1
        base = round(total / n)
        for i in items:
            i["gp_target"] = base
    else:
        scale = total / raw_sum
        for i in items:
            i["gp_target"] = round(max(0.0, i["gp_target"]) * scale)
    diff = round(total - sum(i["gp_target"] for i in items))
    if diff and items:
        top = max(range(len(items)), key=lambda k: items[k]["gp_target"])
        items[top]["gp_target"] += diff
    return items


@router.post("/gp-distribution/ai-refine")
async def ai_refine_distribution(req: AiRefineRequest):
    """LLM-suggested GP split with a one-line rationale per person. Falls back
    to a proportional split if the model is unavailable or returns bad JSON."""
    if req.branch_gp_target <= 0:
        raise HTTPException(status_code=400, detail="Branch GP target must be greater than 0")
    if not req.employees:
        raise HTTPException(status_code=400, detail="No employees to distribute to")

    def _proportional_fallback(reason: str):
        items = [{"employee_name": e.employee_name, "gp_target": max(0.0, e.history_gp),
                  "rationale": "Proportional to recent GP contribution"} for e in req.employees]
        _rebalance_to_total(items, req.branch_gp_target)
        return {"source": "fallback", "note": reason, "suggestions": items}

    if not EMERGENT_AVAILABLE or LlmChat is None:
        return _proportional_fallback("AI model unavailable — used proportional split")

    try:
        import json as _json
        import uuid as _uuid
        roster = "\n".join(
            f"- {e.employee_name} ({e.designation or 'staff'}): last-3mo actual GP = AED {round(e.history_gp):,}"
            for e in req.employees
        )
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"gpdist_{_uuid.uuid4()}",
            system_message=(
                "You are a retail sales planning assistant for Nishka Jewellery (UAE). "
                "You fairly distribute a branch's monthly Gross Profit (GP) target across its team, "
                "rewarding recent performers while keeping stretch goals realistic."
            ),
        ).with_model(*TEXT_MODEL)  # pt.460 — Claude Sonnet 5.5

        prompt = f"""Distribute the branch monthly GP target across the team below.

BRANCH: {normalize_branch(req.branch)}
PERIOD: {req.month}/{req.year}
TOTAL GP TARGET TO DISTRIBUTE: AED {round(req.branch_gp_target):,}

TEAM (with last-3-month actual GP):
{roster}

Rules:
- Allocate MORE to consistent recent performers, but give every listed person a realistic number.
- A person with little/no recent GP (e.g. on leave or new) may get a small or zero target.
- The allocations MUST sum to exactly the total GP target (AED {round(req.branch_gp_target):,}).
- Return ONLY valid JSON, no markdown, in this exact shape:
{{"suggestions": [{{"employee_name": "<EXACT name from list>", "gp_target": <integer AED>, "rationale": "<<=12 words>"}}]}}"""

        resp = await chat.send_message(UserMessage(text=prompt))
        text = (resp or "").strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
        start, end = text.find("{"), text.rfind("}")
        parsed = _json.loads(text[start:end + 1])
        raw = parsed.get("suggestions", [])

        def _clean_name(n: str) -> str:
            n = normalize_person_name(n)
            i = n.find(" (")          # model sometimes echoes "(designation)"
            return n[:i] if i > 0 else n

        by_name = {_clean_name(s.get("employee_name", "")): s for s in raw}
        items = []
        for e in req.employees:
            key = normalize_person_name(e.employee_name)
            s = by_name.get(key)
            if s is None:             # tolerant fallback (prefix / contains)
                for mk, mv in by_name.items():
                    if mk and (mk == key or mk.startswith(key) or key.startswith(mk)):
                        s = mv
                        break
            s = s or {}
            items.append({
                "employee_name": e.employee_name,
                "gp_target": float(s.get("gp_target") or 0),
                "rationale": (s.get("rationale") or "")[:60],
            })
        _rebalance_to_total(items, req.branch_gp_target)
        return {"source": "ai", "suggestions": items}
    except Exception as e:
        return _proportional_fallback(f"AI parse failed ({type(e).__name__}) — used proportional split")
