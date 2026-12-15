r"""The Chairman's report: what waits for him, sales, department budgets, purchases, the books, people and tasks, in one place.
Built from the app's own data with plain rules (no AI key needed), as text sections + one spoken script ("speech") that the app reads aloud.
Who: the Chairman, the MD and the Admin. Complaints are never included (only the complainant, HR and the Admin may see them).
GET /api/chairman/report?period=today|week|month"""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from database import db
from helpers.hr_access import is_admin, load_actor, norm_dept, role_of, today_uae

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chairman", tags=["Chairman report"])
PR_WAITING = ("pending_line_manager", "pending_store_head", "pending_cluster_head", "pending_tech_validation", "pending_category_head", "pending_budget",
              "pending_operations", "pending_finance", "pending_md", "pending_chairman")


def _bad(msg, code=422):
    raise HTTPException(status_code=code, detail=msg)


def money(v) -> str:
    v = float(v or 0)
    return f"AED {v:,.0f}" if abs(v) >= 1000 else f"AED {v:,.2f}"


def spoken(v) -> str:
    """AED 1,234,567 -> '1.2 million dirhams' (easier to listen to)"""
    v = float(v or 0)
    a = abs(v)
    s = f"{v / 1e6:.1f} million" if a >= 1e6 else f"{v / 1e3:.1f} thousand" if a >= 1e4 else f"{v:,.0f}"
    return s.replace(".0 ", " ") + " dirhams"


def _period(p: str):
    t = today_uae()
    if p == "today":
        return t, t, "today"
    if p == "week":
        return t - timedelta(days=6), t, "the last 7 days"
    return t.replace(day=1), t, f"{t.strftime('%B %Y')} so far"


async def _safe(coro, label):
    try:
        return await coro
    except Exception as e:  # noqa: BLE001
        logger.warning("[chairman-report] %s failed: %s", label, e)
        return None


# ------------------------------------------------------------------ sections
async def _waiting(u):
    me = u["employee_id"]
    prs = await db.proc_requisitions.find({"status": "pending_chairman"}, {"_id": 0, "pr_id": 1, "number": 1, "est_total": 1, "budget_department": 1, "for_department": 1,
                                                                         "department": 1, "over_budget_reason": 1, "stage_entered_at": 1}).sort("stage_entered_at", 1).to_list(200)
    budgets = [y for y in await db.ic_fin_years.find({}, {"_id": 0, "fy_id": 1, "name": 1, "versions": 1}).to_list(100)
               if y["versions"] and y["versions"][-1].get("status") == "submitted" and y["versions"][-1].get("submitted_by") != me]
    vac = await db.hr_vacancies.find({"status": "chairman_review"}, {"_id": 0, "vacancy_id": 1, "title": 1, "department": 1}).to_list(100)
    intv = await db.hr_interviews.count_documents({"level": "chairman", "status": "active"})
    items, lines, say = [], [], []
    pl = lambda n, one, many: f"{n} {one if n == 1 else many}"   # noqa: E731
    if prs:
        tot = sum(float(p.get("est_total") or 0) for p in prs)
        lines.append(f"{len(prs)} purchase request(s) over the department budget wait for your approval ({money(tot)}).")
        say.append(f"{pl(len(prs), 'purchase over its department budget', 'purchases over their department budgets')}, worth {spoken(tot)}.")
        for p in prs[:5]:
            d = p.get("budget_department") or norm_dept(p.get("for_department") or p.get("department") or "")
            items.append({"label": f"{p.get('number')} · {d}", "value": money(p.get("est_total")), "note": p.get("over_budget_reason") or "", "path": f"/procurement/{p['pr_id']}"})
    for y in budgets:
        lines.append(f"The {y['name']} budget waits for your approval.")
        say.append(f"The {y['name']} budget.")
        items.append({"label": f"{y['name']} budget", "value": "Approve or return", "path": "/ic/budget"})
    if vac:
        lines.append(f"{len(vac)} vacancy request(s) wait for your approval.")
        say.append(f"{pl(len(vac), 'vacancy request', 'vacancy requests')}.")
        items += [{"label": f"Vacancy · {v.get('title')}", "value": v.get("department") or "", "path": "/hr/vacancies"} for v in vac[:5]]
    if intv:
        lines.append(f"{intv} candidate interview(s) wait for you.")
        say.append(f"{pl(intv, 'candidate interview', 'candidate interviews')}.")
        items.append({"label": "Interviews", "value": str(intv), "path": "/hr/interviews"})
    n = len(prs) + len(budgets) + len(vac) + intv
    return {"key": "waiting", "title": "Waiting for you", "status": "bad" if n else "ok", "count": n,
            "lines": lines or ["Nothing waits for your approval."], "items": items,
            "speech": (f"{n} thing{'s' if n != 1 else ''} wait{'' if n != 1 else 's'} for you: " + " ".join(say)) if n else "Nothing waits for your approval."}


async def _sales(frm: date, to: date, label: str):
    from helpers.ai_sales_turnover import sales_turnover
    now = datetime.now(timezone.utc) + timedelta(hours=4)
    if label == "today":
        spec = {"date_ref": "yesterday", "compare": "previous"}
        lbl = "yesterday (the last day uploaded)"
    else:
        spec = {"date_from": frm.isoformat(), "date_to": to.isoformat(), "compare": "previous"}
        lbl = label
    r = await sales_turnover(spec, now, None)
    t = (r or {}).get("totals") or {}
    if not t or (not t.get("turnover_net") and not t.get("bills")):
        return {"key": "sales", "title": "Sales", "status": "info", "lines": [f"No sales data for {lbl}."], "items": [], "speech": f"There is no sales data for {lbl}."}
    g = t.get("growth_pct")
    gl = (f", {'up' if g >= 0 else 'down'} {abs(g):.1f}% on the period before" if isinstance(g, (int, float)) else "")
    lines = [f"Turnover {money(t.get('turnover_net'))}{gl}.", f"Gross profit {money(t.get('gross_profit'))} · {int(t.get('bills') or 0):,} bills."]
    items = [{"label": "Turnover", "value": money(t.get("turnover_net"))}, {"label": "Gross profit", "value": money(t.get("gross_profit"))}, {"label": "Bills", "value": f"{int(t.get('bills') or 0):,}"}]
    try:
        from routes.ai_search import _branch_performance
        perf = await _branch_performance({}, to.year, to.month, None)
        br = [b for b in perf.get("branches") or [] if b.get("gp_ach") is not None]
        if br:
            lines.append(f"Best store this month: {br[0]['branch']} at {br[0]['gp_ach']}% of its GP target; lowest: {br[-1]['branch']} at {br[-1]['gp_ach']}%.")
    except Exception as e:  # noqa: BLE001
        logger.info("[chairman-report] branch performance skipped: %s", e)
    return {"key": "sales", "title": f"Sales · {lbl}", "status": "ok" if not isinstance(g, (int, float)) or g >= 0 else "warn", "lines": lines, "items": items,
            "speech": f"Sales for {lbl}: turnover {spoken(t.get('turnover_net'))}{gl.replace('%', ' percent')}. Gross profit {spoken(t.get('gross_profit'))}."
                      + (f" {lines[2]}".replace("%", " percent") if len(lines) > 2 else "")}


async def _budgets():
    from routes.ic_budget import build_report, current_fy
    fy = await current_fy()
    if not fy:
        return {"key": "budget", "title": "Department budgets", "status": "info", "lines": ["No financial year is set for today."], "items": [], "speech": "No financial year is set for today."}
    rep = await build_report(fy, None)
    if rep["state"] != "approved":
        return {"key": "budget", "title": f"Department budgets · {fy['name']}", "status": "warn", "lines": [f"The {fy['name']} budget is not approved yet."], "items": [],
                "path": "/ic/budget", "speech": f"The {fy['name']} budget is not approved yet."}
    f = lambda s: float(s or 0)   # noqa: E731
    tb = sum(f(r["budget"]) for r in rep["rows"])
    used = sum(f(r["actual"]) + f(r["committed"]) for r in rep["rows"])
    wait = sum(f(r.get("in_approval")) for r in rep["rows"])
    over = [r for r in rep["rows"] if r["flag"] in ("over", "no_budget")]
    warn = [r for r in rep["rows"] if r["flag"] == "warn"]
    lines = [f"{money(used)} used of {money(tb)} ({round(used * 100 / tb) if tb else 0}%) · {money(wait)} more in approval."]
    if over:
        lines.append("Over budget: " + ", ".join(f"{r['department']} (+{money(f(r['over_by']))})" if r["flag"] == "over" else f"{r['department']} (no budget)" for r in over) + ".")
    if warn:
        lines.append("Above 80%: " + ", ".join(f"{r['department']} {r['pct_used']}%" for r in warn) + ".")
    items = [{"label": r["department"], "value": f"{r['pct_used']}% used" if r["pct_used"] is not None else "no budget", "note": f"left {money(f(r['remaining']))}",
              "flag": r["flag"], "path": "/ic/budget"} for r in sorted(rep["rows"], key=lambda r: -(r["pct_used"] or 999))[:8]]
    sp = f"Department budgets for {fy['name']}: {round(used * 100 / tb) if tb else 0} percent used."
    if over:
        sp += " Over budget: " + ", ".join(r["department"] for r in over) + "."
    if warn:
        sp += " Close to the limit: " + ", ".join(r["department"] for r in warn) + "."
    return {"key": "budget", "title": f"Department budgets · {fy['name']}", "status": "bad" if over else "warn" if warn else "ok", "lines": lines, "items": items, "path": "/ic/budget", "speech": sp}


async def _purchases(frm: date, to: date, label: str):
    hi = (to + timedelta(days=1)).isoformat()
    q = {"request_type": {"$in": ["purchase", "bill"]}, "approved_at": {"$gte": frm.isoformat(), "$lt": hi}}
    appr = await db.proc_requisitions.find(q, {"_id": 0, "est_total": 1}).to_list(100000)
    pos = await db.proc_purchase_orders.count_documents({"created_at": {"$gte": frm.isoformat(), "$lt": hi}})
    waiting = await db.proc_requisitions.find({"status": {"$in": list(PR_WAITING)}}, {"_id": 0, "stage_entered_at": 1}).to_list(100000)
    old = [w for w in waiting if str(w.get("stage_entered_at") or "") < (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()]
    tot = sum(float(a.get("est_total") or 0) for a in appr)
    lines = [f"{len(appr)} request(s) approved in {label} ({money(tot)}) · {pos} PO(s) raised.",
             f"{len(waiting)} request(s) in approval" + (f", {len(old)} waiting more than 3 days at the same step." if old else ".")]
    return {"key": "purchases", "title": "Purchases", "status": "warn" if old else "ok", "lines": lines, "path": "/procurement",
            "items": [{"label": "Approved", "value": money(tot)}, {"label": "POs raised", "value": str(pos)}, {"label": "In approval", "value": str(len(waiting))}, {"label": "Stuck > 3 days", "value": str(len(old))}],
            "speech": f"Purchases: {len(appr)} approved in {label}, worth {spoken(tot)}. {len(waiting)} in approval" + (f", {len(old)} of them stuck for more than three days." if old else ".")}


async def _books(frm: date, to: date, label: str):
    st = await db.ic_books_settings.find_one({"key": "books"}, {"_id": 0})
    if not st or not st.get("opening_date"):
        return {"key": "books", "title": "Accounts", "status": "info", "lines": ["The books are not imported yet (Internal Control · Books import)."], "items": [],
                "speech": "The accounts are not imported yet."}
    from routes.ic_books import balance_sheet, profit_loss
    f = max(frm.isoformat(), st["opening_date"])
    pl = await profit_loss(f, to.isoformat())
    bs = await balance_sheet(to.isoformat())
    cash = sum(a["amount"] for g in bs["assets"] for a in g["accounts"] if any(k in (g["group"] + " " + a["name"]).lower() for k in ("cash", "bank")))
    last = await db.ic_gl.find_one({"active": True}, {"_id": 0, "date": 1}, sort=[("date", -1)])
    A = lambda x: x / 100   # noqa: E731  (fils)
    np_ = A(pl["net_profit"])
    lines = [f"{'Profit' if np_ >= 0 else 'Loss'} for {label}: {money(abs(np_))} (income {money(A(pl['total_income']))}, expenses {money(A(pl['total_expenses']))}).",
             f"Cash and bank: {money(A(cash))} · total assets {money(A(bs['total_assets']))}.",
             f"Books up to {(last or {}).get('date') or st['opening_date']}."]
    return {"key": "books", "title": "Accounts", "status": "ok" if np_ >= 0 else "warn", "lines": lines, "path": "/ic/books/profit-loss",
            "items": [{"label": "Income", "value": money(A(pl["total_income"]))}, {"label": "Expenses", "value": money(A(pl["total_expenses"]))},
                      {"label": "Net profit" if np_ >= 0 else "Net loss", "value": money(abs(np_))}, {"label": "Cash & bank", "value": money(A(cash))}],
            "speech": f"Accounts: a {'profit' if np_ >= 0 else 'loss'} of {spoken(abs(np_))} for {label}. Cash and bank stand at {spoken(A(cash))}."}


async def _people(frm: date, to: date, label: str):
    hi = (to + timedelta(days=1)).isoformat()
    staff = await db.users.count_documents({"is_active": {"$ne": False}, "is_test_account": {"$ne": True}})
    joined = await db.hr_employees.count_documents({"joining_date": {"$gte": frm.isoformat(), "$lt": hi}})
    left = await db.hr_employees.count_documents({"status": "left", "left_date": {"$gte": frm.isoformat(), "$lt": hi}})
    exits = await db.hr_exits.count_documents({"status": {"$in": ["requested", "approved", "cleared"]}})
    jobs = await db.hr_jobs.count_documents({"status": "open"})
    cands = await db.hr_candidates.count_documents({"created_at": {"$gte": frm.isoformat(), "$lt": hi}})
    lines = [f"{staff:,} active staff · {joined} joined and {left} left in {label}.", f"{jobs} open job(s) · {cands} new candidate(s) · {exits} exit(s) in progress."]
    return {"key": "people", "title": "People", "status": "ok", "lines": lines, "path": "/hr/module",
            "items": [{"label": "Active staff", "value": f"{staff:,}"}, {"label": "Joined", "value": str(joined)}, {"label": "Left", "value": str(left)}, {"label": "Open jobs", "value": str(jobs)}],
            "speech": f"People: {staff} active staff. {joined} joined and {left} left in {label}. {jobs} open jobs."}


async def _tasks():
    t = today_uae().isoformat()
    openq = {"status": {"$in": ["todo", "in_progress", "in_review"]}}
    n_open = await db.tasks.count_documents(openq)
    late = await db.tasks.count_documents({**openq, "due_date": {"$lt": t, "$nin": [None, ""]}})
    lines = [f"{n_open} open task(s), {late} overdue."]
    return {"key": "tasks", "title": "Tasks", "status": "warn" if late else "ok", "lines": lines, "path": "/task",
            "items": [{"label": "Open", "value": str(n_open)}, {"label": "Overdue", "value": str(late)}],
            "speech": f"Tasks: {n_open} open, {late} overdue." if late else f"Tasks: {n_open} open, none overdue."}


@router.get("/report")
async def report(request: Request, period: str = "month", lang: str = "en"):
    u = await load_actor(request)
    if not (role_of(u) in ("chairman", "md") or is_admin(u)):
        _bad("The Chairman's report is for the Chairman, the MD and the Admin.", 403)
    if period not in ("today", "week", "month"):
        period = "month"
    frm, to, label = _period(period)
    parts = await asyncio.gather(_safe(_waiting(u), "waiting"), _safe(_sales(frm, to, label), "sales"), _safe(_budgets(), "budget"),
                                 _safe(_purchases(frm, to, label), "purchases"), _safe(_books(frm, to, label), "books"),
                                 _safe(_people(frm, to, label), "people"), _safe(_tasks(), "tasks"))
    sections = [p for p in parts if p]
    hour = (datetime.now(timezone.utc) + timedelta(hours=4)).hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    name = (u.get("name") or "").split(" ")[0] if role_of(u) != "chairman" else ""
    head = f"{hello}{', ' + name if name else ''}. Here is your report for {label}."
    speech = " ".join([head] + [s["speech"] for s in sections if s.get("speech")])
    out = {"period": period, "label": label, "from": frm.isoformat(), "to": to.isoformat(), "generated_at": datetime.now(timezone.utc).isoformat(),
           "headline": head, "attention": sum(1 for s in sections if s["status"] == "bad"), "sections": sections, "speech": speech, "lang": "en",
           "text": "\n\n".join([head] + [f"{s['title']}\n" + "\n".join(f"• {ln}" for ln in s["lines"]) for s in sections])}
    return to_arabic(out, hour) if lang == "ar" else out


# ------------------------------------------------------------------ Arabic (the same figures, Arabic sentences). Please have an Arabic reader check the wording.
import re as _re   # noqa: E402

_AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
_EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _ar_period(lbl: str) -> str:
    lbl = lbl.replace("yesterday (the last day uploaded)", "أمس (آخر يوم تم رفعه)").replace("the last 7 days", "آخر 7 أيام")
    m = _re.fullmatch(r"(\w+) (\d{4}) so far", lbl)
    if m and m.group(1) in _EN_MONTHS:
        return f"{_AR_MONTHS[_EN_MONTHS.index(m.group(1))]} {m.group(2)} حتى الآن"
    return {"today": "اليوم"}.get(lbl, lbl)


_LINES = [
    (r"(\d+) purchase request\(s\) over the department budget wait for your approval \((.+)\)\.", "{0} طلب شراء يتجاوز ميزانية القسم بانتظار موافقتك ({1})."),
    (r"The (.+) budget waits for your approval\.", "ميزانية {0} بانتظار موافقتك."),
    (r"(\d+) vacancy request\(s\) wait for your approval\.", "{0} طلب وظيفة بانتظار موافقتك."),
    (r"(\d+) candidate interview\(s\) wait for you\.", "{0} مقابلة مرشحين بانتظارك."),
    (r"Nothing waits for your approval\.", "لا يوجد شيء بانتظار موافقتك."),
    (r"No sales data for (.+)\.", "لا توجد بيانات مبيعات لـ {P0}."),
    (r"Turnover (AED [\d,.]+), (up|down) ([\d.]+)% on the period before\.", "المبيعات {0}، {UD1} {2}% عن الفترة السابقة."),
    (r"Turnover (AED [\d,.]+)\.", "المبيعات {0}."),
    (r"Gross profit (AED [\d,.]+) · ([\d,]+) bills\.", "إجمالي الربح {0} · {1} فاتورة."),
    (r"Best store this month: (.+) at ([\d.]+)% of its GP target; lowest: (.+) at ([\d.]+)%\.", "أفضل متجر هذا الشهر: {0} بنسبة {1}% من هدف الربح؛ الأدنى: {2} بنسبة {3}%."),
    (r"No financial year is set for today\.", "لا توجد سنة مالية محددة لليوم."),
    (r"The (.+) budget is not approved yet\.", "ميزانية {0} لم تُعتمد بعد."),
    (r"(AED [\d,.]+) used of (AED [\d,.]+) \((\d+)%\) · (AED [\d,.]+) more in approval\.", "تم استخدام {0} من {1} ({2}%) · و{3} أخرى قيد الموافقة."),
    (r"Over budget: (.+)\.", "تجاوز الميزانية: {0}."),
    (r"Above 80%: (.+)\.", "أكثر من 80%: {0}."),
    (r"(\d+) request\(s\) approved in (.+) \((AED [\d,.]+)\) · (\d+) PO\(s\) raised\.", "تمت الموافقة على {0} طلب في {P1} ({2}) · وإصدار {3} أمر شراء."),
    (r"(\d+) request\(s\) in approval, (\d+) waiting more than 3 days at the same step\.", "{0} طلب قيد الموافقة، منها {1} تنتظر أكثر من 3 أيام في نفس الخطوة."),
    (r"(\d+) request\(s\) in approval\.", "{0} طلب قيد الموافقة."),
    (r"The books are not imported yet \(Internal Control · Books import\)\.", "لم يتم إعداد الدفاتر بعد (الرقابة الداخلية · استيراد الدفاتر)."),
    (r"(Profit|Loss) for (.+): (AED [\d,.]+) \(income (AED [\d,.]+), expenses (AED [\d,.]+)\)\.", "{PL0} {P1}: {2} (الإيرادات {3}، المصروفات {4})."),
    (r"Cash and bank: (AED [\d,.]+) · total assets (AED [\d,.]+)\.", "النقد والبنك: {0} · إجمالي الأصول {1}."),
    (r"Books up to (.+)\.", "الدفاتر حتى {0}."),
    (r"([\d,]+) active staff · (\d+) joined and (\d+) left in (.+)\.", "{0} موظف نشط · انضم {1} وغادر {2} في {P3}."),
    (r"(\d+) open job\(s\) · (\d+) new candidate\(s\) · (\d+) exit\(s\) in progress\.", "{0} وظيفة شاغرة · {1} مرشح جديد · {2} حالة إنهاء خدمة قيد التنفيذ."),
    (r"(\d+) open task\(s\), (\d+) overdue\.", "{0} مهمة مفتوحة، منها {1} متأخرة."),
]
_TITLES = {"Waiting for you": "بانتظارك", "Sales": "المبيعات", "Purchases": "المشتريات", "Accounts": "الحسابات", "People": "الموظفون", "Tasks": "المهام"}
_ITEMS = {"Turnover": "المبيعات", "Gross profit": "إجمالي الربح", "Bills": "الفواتير", "Approved": "تمت الموافقة", "POs raised": "أوامر الشراء", "In approval": "قيد الموافقة",
          "Stuck > 3 days": "متأخرة > 3 أيام", "Income": "الإيرادات", "Expenses": "المصروفات", "Net profit": "صافي الربح", "Net loss": "صافي الخسارة", "Cash & bank": "النقد والبنك",
          "Active staff": "الموظفون النشطون", "Joined": "انضموا", "Left": "غادروا", "Open jobs": "وظائف شاغرة", "Open": "مفتوحة", "Overdue": "متأخرة", "Interviews": "المقابلات",
          "Approve or return": "اعتماد أو إرجاع", "no budget": "بلا ميزانية"}


def _aed(t: str) -> str:
    return _re.sub(r"AED ([\d,.]+)", r"\1 درهم", t)


def _ar_line(line: str) -> str:
    for pat, tpl in _LINES:
        m = _re.fullmatch(pat, line)
        if m:
            g = m.groups()
            out = tpl
            for i, v in enumerate(g):
                out = out.replace(f"{{P{i}}}", _ar_period(v or "")).replace(f"{{UD{i}}}", "بارتفاع" if v == "up" else "بانخفاض").replace(f"{{PL{i}}}", "الربح لـ" if v == "Profit" else "الخسارة لـ")
                out = out.replace(f"{{{i}}}", (v or "").replace("(no budget)", "(بلا ميزانية)"))
            return _aed(out)
    return _aed(line)   # no Arabic pattern: the English line stays (still readable)


def to_arabic(rep: dict, hour: int) -> dict:
    hello = "صباح الخير" if hour < 12 else "مساء الخير"
    label = _ar_period(rep["label"])
    head = f"{hello}. هذا تقريرك عن {label}."
    for sec in rep["sections"]:
        t = sec["title"]
        if t.startswith("Sales · "):
            sec["title"] = "المبيعات · " + _ar_period(t[8:])
        elif t.startswith("Department budgets · "):
            sec["title"] = "ميزانيات الأقسام · " + t[21:]
        elif t == "Department budgets":
            sec["title"] = "ميزانيات الأقسام"
        else:
            sec["title"] = _TITLES.get(t, t)
        sec["lines"] = [_ar_line(x) for x in sec["lines"]]
        for it in sec.get("items") or []:
            lab = it.get("label", "")
            it["label"] = _ITEMS.get(lab, lab.replace(" budget", " (الميزانية)").replace("Vacancy · ", "وظيفة · "))
            it["value"] = _aed(str(it.get("value", "")).replace("% used", "% مستخدم").replace("no budget", "بلا ميزانية").replace("Approve or return", "اعتماد أو إرجاع"))
            if it.get("note"):
                it["note"] = _aed(it["note"].replace("left ", "المتبقي "))
        sec["speech"] = f"{sec['title']}: " + " ".join(sec["lines"])
    rep.update({"lang": "ar", "label": label, "headline": head,
                "speech": " ".join([head] + [s["speech"] for s in rep["sections"]]),
                "text": "\n\n".join([head] + [f"{s['title']}\n" + "\n".join(f"• {ln}" for ln in s["lines"]) for s in rep["sections"]])})
    return rep
