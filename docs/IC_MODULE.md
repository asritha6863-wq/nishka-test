# Internal Controller (IC) module

## Audit: what the app already had, and what is built here

| Section of the spec | Already in the app | Built in this module |
|---|---|---|
| 1 Purchase requests | A full procurement module (`routes/procurement*.py`, 40 files): requisition, staged approvals, quotations, PO, GRN, invoices, payments, monthly budgets per category. Its approval chain is set in Settings. The owner paused the MD and Chairman steps on 24/11/2026 (`senior_approval_paused`). | **Chain not changed.** Added the IC queue and the budget panel (below). The amount bands were not applied: the existing chain and the owner's pause of the MD / Chairman steps stay. |
| 2 Financial year and budget | Only monthly budgets per procurement category. No financial year, no department budget, no revisions. | **Done** (below). |
| 3 Employee requests (vacancies) | Built earlier in the HR module step 1 (`routes/hr_vacancy.py`): job description read-only for the IC, salary range min <= max, location, Chairman interview yes/no, verify / return / reject, old requests without a job description. | Nothing to build. |
| 4 Projects | Nothing. | **Done** (below). |
| 5 Control and audit views | Attendance, leave, performance, tasks, procurement statements exist as separate screens. No unit-based view for the IC. | **Done**: units, employee activity view, links to the existing views. |
| 6 Tools | Tasks module and Nishka AI exist. | **Done**: Excel backup. |
| 7 General rules | Migration runner added in HR step 10. | Applied to every part. Amounts are whole fils (integers), never floats. |

## Section 2: Financial year and budget (done)

**Collection:** `ic_fin_years` (one document per year: name, start, end, months, versions, approved version, history). `ic_reminder_log` keeps reminders to once a day.

**Who:** the IC (capability "Internal Controller", or the Admin) writes and submits. Only the Chairman approves or returns, and never his own submission. Read: IC, Chairman, MD, Finance Director, Senior Internal Auditor (new capability, view only), Admin. A Department Head reads only his own department's approved figures.

**Rules (all on the server)**
- Years: name, start, end (default 1 Jan to 31 Dec), no overlap, 18 months at most, unique name.
- Money: stored as whole fils, shown with two decimals, rounded half up, at most 99,999,999,999.99.
- Budget per department per month. A yearly amount is spread evenly (the remainder fils go to the first months, so the total is exact). Editing single months makes the yearly amount their total.
- Copy another year's approved budget by a percent (+10 or -5). The new total is exact and the months keep their proportions.
- CSV template with every department. The upload is checked first. Unknown department, negative or non-numeric amount, duplicate department, wrong number of months: every problem is listed with its row number and nothing is saved.
- Submit (needs at least one department with an amount), Chairman approve or return (note required). Approved budget is locked.
- Revision 1, 2 ...: started on an approved year with a reason. The approved figures stay in use until the Chairman approves the revision. All versions are kept.
- Current year = the year whose dates include today (Asia/Dubai), so on 1 January the new year takes over by itself. A started year without an approved budget shows "Budget not approved" and budget 0.
- Reports: budget, spent, committed, remaining, % used per department (80% warning, over 100% flagged, spending without budget flagged red), month by month, Excel and PDF. Spent = invoiced or closed purchase requests and bills, committed = approved or PO created, counted by approved date inside the year.
- Reminders (scheduler): 30 days before year end the IC is told if next year has no approved budget. In the last 16 days the Chairman is told if a budget is waiting. Once a day each.

**Endpoints** (`/api/ic`): `GET access/me`, `GET fy`, `GET fy/current`, `POST fy`, `GET fy/{id}`, `PUT fy/{id}/budget`, `POST fy/{id}/copy`, `GET fy/{id}/template`, `POST fy/{id}/upload`, `POST fy/{id}/submit`, `POST fy/{id}/decide`, `POST fy/{id}/revision`, `GET reports/budget`, `GET reports/budget/export?kind=xlsx|pdf`.

**Screen:** "Financial year & budget" in the HR sidebar (IC, Chairman, MD, Admin, Department Heads).

**Tests:** `tests_hr/test_ic_budget.py` (14 tests). Browser check: `scripts/browser_ic_budget.py`.

## Section 1 (the missing part): Purchase approvals for the IC
`routes/ic_purchase.py`. The existing "Budget" stage (`pending_budget`) of the purchase chain is the IC review. The IC decides with the existing actions `approve`, `return`, `reject` of `/api/procurement/requisitions/{id}`, which already check who may act. Nothing in the chain was changed.
- `GET /api/ic/purchase/queue?tab=waiting|done&q=&department=`: the queue with counts, search and a department filter.
- `GET /api/ic/purchase/{pr_id}/panel`: the request, its lines and history, the requester's last 12 months, and the department's budget for the current year: approved, spent, committed, this request, remaining, remaining after this request, % used after. The request itself is never counted twice. Warning from 80%, "Over budget" above 100%, and the states "Budget not approved", "No budget", "No financial year".
- Who: IC, Admin and the other budget readers. Anybody else gets 403.
- **Not done:** the amount bands (below 500 IC only, to 2,000 Finance Director, to 5,000 MD, above 5,000 Chairman) and "IC step is never skipped automatically". Both need changes inside the existing procurement chain. They are open, see "Open decisions".

## Section 4: Projects and expense approvals
`routes/ic_projects.py`. Collections `ic_projects`, `ic_project_expenses`, `ic_settings`.
- Project: department, total budget, work items with a planned amount (items never add up to more than the budget). Created by the IC or the Department Head of the department.
- Expense: against a work item or outside the plan. The part above the plan is the **extra**. The plan check counts everything committed (recorded + approved + pending + sent back), so two expenses cannot both slip under the plan.
- Approval by the size of the extra (limits are settings, default 5,000 and 50,000): Department Head; Department Head then IC; Department Head, IC, Chairman.
- A step nobody holds, or that is the requester himself, is skipped and written on the expense. If nothing is left, the IC approves (the Chairman if the IC raised it, the Admin if nobody else exists). Nobody approves his own expense.
- Approve / Return (note) / Reject (note). A returned expense is edited by the requester and sent again.
- "Add to the plan": the last approver can add the extra to the item's plan. If that takes the plan above the project budget, a Chairman step is added.
- Endpoints: `/api/ic/projects`, `/projects/{id}`, `/projects/{id}/items`, `/projects/{id}/close`, `/projects/{id}/expenses`, `/expenses/{id}` (edit), `/expenses/{id}/submit|approve|return|reject`, `/project-approvals?tab=waiting|done`, `/project-settings`, `/project-reports`, `/project-reports/export`.

## Sections 5 and 6: Control and audit views, tools
`routes/ic_audit.py` (read only).
- `GET /api/ic/dashboard`: counts (purchases waiting, PO checks waiting for me, vacancy requests waiting, project approvals waiting), budget state, units.
- Units: the Admin names the departments an IC oversees (`PUT /api/ic/units/{employee_id}`). The Admin and the Senior Internal Auditor see all.
- `GET /api/ic/employees/{id}/activity?month=`: attendance (present, late days and minutes, daily list), purchase requests and project expenses of that person. Only for people in the IC's units.
- `GET /api/ic/backup/export`: Excel with budgets, purchase approvals, projects, project expenses, vacancy requests.
- Linked, not rebuilt: purchase orders, GRN, invoices, payments and statements (Procurement), attendance, performance reviews, tasks.
- Not built: the AI assistant scope for the IC (the existing Nishka AI stays as it is).

## Screens
Sidebar items (shown by role): Internal Control (dashboard), Purchase approvals, Projects, Project approvals, Control & audit, Financial year & budget. A card "Internal Control" is on the home screen for Admin, Chairman and MD. An IC gets it through the Permission Center (the IC is a capability, not a role).

## Tests
`test_ic_budget.py` (14), `test_ic_purchase.py` (5), `test_ic_projects.py` (14), `test_ic_audit.py` (5). Browser checks: `scripts/browser_ic_budget.py`, `scripts/browser_ic.py`.

## Open decisions
1. Apply the amount bands to the existing purchase chain, or keep the chain as it is?
2. Make the IC step impossible to skip automatically? (The existing chain skips empty steps by itself.)