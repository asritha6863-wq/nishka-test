# HR module

Built in steps. Each step is added to this file when it is finished and tested.

| Step | Feature | Status |
|---|---|---|
| 1 | Vacancy request, Internal Controller, Chairman, open job | **Done** |
| 2 | Public Careers page and Apply form | **Done** |
| 3A | Recruitment: candidates, CV bank, bulk upload, ranking, talent pool, position master | **Done** |
| 3B | Recruitment: invitation, candidate portal, interviews, offer, joined | **Done** (see HR_STEP3B.md) |
| 4 | Employee register and organisation | Done |
| 5 | Onboarding, induction, training | Done |
| 6 | Company assets | Done |
| 7 | Complaints to HR | Done |
| 8 | Chat | Already in the app |
| 9 | HR operations (attendance, leave, exits, internships, payroll, performance) | Done (missing parts only) |
| 10 | General rules (nightly backups, migrations) | Done |

## Who is who

The app already has roles; the HR module maps onto them. Three HR roles did not exist, so they are *capabilities* stored on the user (`hr_roles`) and given by the Admin on the **HR roles** screen.

| HR module role | In this system |
|---|---|
| Admin | role `superadmin` |
| Chairman / MD | role `chairman` / `md` |
| Executive Director | role `coo` |
| HR Manager | role `hr` |
| Department Head | head (HOD) of the department in the Departments master |
| Internal Controller | `hr_roles` contains `internal_controller` |
| Recruiter | `hr_roles` contains `recruiter` |
| Finance Director | `hr_roles` contains `finance_director` |
| Employee | everyone else |

Sign-in stays employee ID + password, as in the rest of the app.

## Step 1: data model

**`hr_vacancies`** (one per request)

| Field | Meaning |
|---|---|
| `vacancy_id`, `job_code` | ids. `job_code` is generated per department (`NJ-IT-001`); a typed code is ignored. Unique. |
| `status` | `draft`, `ic_review`, `chairman_review`, `returned`, `rejected`, `cancelled`, `approved` |
| `department`, `title`, `headcount`, `reason` (`new`/`replacement`), `replacing_name`, `needed_by` | the request |
| `job_description`, `requirements{education, experience, technical_skills[], soft_skills[], languages[], min_years}` | what the person will do and need |
| `salary_min`, `salary_max`, `location`, `chairman_interview`, `ic_note`, `verified_by/at` | set by the Internal Controller |
| `chairman_note`, `approved_by/at`, `job_id` | later steps |
| `requested_by`, `requested_by_name` | who raised it |
| `history[]` | `{action, by, by_name, at, note}` for every step. Nothing is deleted. |

**`hr_jobs`** (created on approval): `job_id`, `vacancy_id` (unique), `job_code`, `title`, `department`, `description`, `requirements`, `headcount`/`openings`, `location`, `min_years`, `languages`, `salary_min/max` (internal only), `interview_levels` (`hr`, `department_head`, `chairman` if chosen), `apply_slug` (random, unique), `status` (`open`), `scoring_weights` (skills 40, experience 25, projects 20, education 15).

**`hr_counters`**: atomic counters for job codes.

## Step 1: endpoints and who may call them

All under `/api/hr`. Everything is checked on the server. A person who may not see a request gets **404**, not 403.

| Endpoint | Allowed |
|---|---|
| `GET /access/me` | anyone signed in |
| `GET /access` | Admin, HR Manager |
| `PUT /access/{employee_id}` | Admin only |
| `GET /vacancies/my-departments` | anyone (empty unless they head a department; Admin sees all) |
| `POST /vacancies` | head of that department (Admin: any) |
| `GET /vacancies` (search `q`, `status`, `department`, `mine`, paging) | sees only: own requests; requests of departments they head (after submit); Internal Controller: all submitted; Chairman: those needing him; HR/recruiter: approved ones; Admin: all |
| `GET /vacancies/{id}` | same rule as the list. Returns `can{}` flags for the screen. |
| `PUT /vacancies/{id}` | requester, while `draft` or `returned`. Department cannot change. |
| `POST /vacancies/{id}/submit` | requester. Needs job description of 10+ characters, needed-by date (not past), replaced person's name if replacement. |
| `POST /vacancies/{id}/ic/verify` | Internal Controller (or Admin), not the requester. Only salary min/max, location, Chairman Yes/No, note. The job description cannot be sent. |
| `POST /vacancies/{id}/ic/return`, `/ic/reject` | same, note required (3+ characters) |
| `POST /vacancies/{id}/chairman/approve`, `/return`, `/reject` | Chairman, not the requester. Note required for return/reject. |
| `POST /vacancies/{id}/cancel` | requester or Admin, while not approved/rejected/cancelled |
| `GET /jobs`, `GET /jobs/{id}` | Admin, HR Manager, recruiter |

A step can only be taken once: two people acting at the same moment get 409 and only one job is created.

Notifications (in-app, phone push, and e-mail with a link): submit tells the Internal Controllers; Chairman interview "Yes" tells the Chairman and the requester; return/reject tell the requester; approval tells the requester, HR Managers and recruiters.

## Step 1: screens

Profile tab → **HR Module** → Vacancy requests (list with status tabs, search, paging) → New / Edit → Detail (read-only job description, Internal Controller panel, Chairman panel, history). **Open jobs** for HR. **HR roles** for the Admin.

## Demo data and test plan

```
cd backend
python scripts/seed_hr_demo.py      # 8 demo people, password Demo@2026 (IDs 1101 to 1108)
python scripts/demo_step1.py        # prints the full walk-through against a running server
python -m unittest discover -s tests_hr -t . -v      # 23 automated tests on a throw-away database
```

| ID | Role | Try |
|---|---|---|
| 1105 | IT Head | New request, submit, edit a returned one |
| 1102 | Internal Controller | Verify / return / reject |
| 1101 | Chairman | Approve requests that need him |
| 1103 | HR Manager | Open jobs |
| 1104 | Recruiter | Open jobs |
| 1107 | Employee | Cannot raise or see requests |

---

## Step 2: public Careers page and Apply

### Pages (no login)

| Page | What it shows |
|---|---|
| `/careers` | Every open job that has an apply link: title, department, location, openings, minimum years, languages, short description (260 characters at most), "Posted X days ago". Search box, department and location filters. "No open positions right now." when empty. |
| `/careers?embed=1` | The same list without header and footer, for an `<iframe>` on the company website. Apply opens in a new tab. |
| `/apply/<slug>` | The job details and the form: full name, email, CV (PDF or DOCX, 5 MB at most), privacy consent. "← All open positions" link back. |
| `careers.<company-domain>` | Its root opens `/careers`, never the staff login (frontend `index.tsx`, and the backend `/` redirects too). |

To put the list on the company website: `<iframe src="https://<app-domain>/careers?embed=1" style="width:100%;height:900px;border:0"></iframe>`. The site that serves the app must not send an `X-Frame-Options: DENY` header.

### Public API (`/api/public/careers`, allow-listed, no token)

| Endpoint | Notes |
|---|---|
| `GET /jobs?q=&department=&location=` | Whitelisted fields only. Never salary, internal notes, job code, vacancy or candidate data. |
| `GET /filters` | Departments and locations of the open jobs. |
| `GET /jobs/{slug}` | Description and requirements. 404 "This position is no longer open." for closed or unknown jobs. |
| `POST /apply/{slug}` | Multipart: `full_name`, `email`, `consent`, `cv`. |

Apply rules (all checked on the server): name 2+ characters; valid email; consent ticked; the file type is decided from the file's own content (PDF or DOCX), not its name; empty file and files over 5 MB are refused; one application per email per job (409); at most 5 applications per hour and 20 per day per IP address (429 with `Retry-After`), counted before the file is read. The CV is stored with the file store (database fallback), its text is read, and it is scored right away. HR Managers and recruiters get an in-app notification. The applicant gets a thank-you email.

### Data model

**`hr_candidates`** (the CV bank): `candidate_id`, `job_id`, `job_code`, `job_title`, `department`, `full_name`, `email` (lower case), `source`, `stage` (`applied`), `in_talent_pool`, `cv{path, kind, size, filename}`, `cv_text`, `score{total, skills, experience, projects, education, weights, details}`, `consent{privacy, at, ip}`, `history[]`. Unique on `candidate_id` and on `(job_id, email)`.

**`hr_apply_log`**: one row per accepted application attempt (IP, time). Expires after one day.

### CV score

Out of the job's `scoring_weights` (default skills 40, experience 25, projects 20, education 15 = 100).

| Part | How it is marked |
|---|---|
| Skills | Share of the job's technical skills found in the CV (if none are listed, the words of the job title). |
| Experience | Years found ("6 years", or the span of year ranges such as 2018 – present, overlaps counted once) against the job's minimum years. |
| Projects | Mentions of "project" and a Projects section. |
| Education | Highest level found (doctorate, master's, bachelor's, diploma, high school) against the level the job asks for. |

`score.details` records what was found, so a recruiter can see why. A scanned CV with no readable text is still stored, with a low score.

### Tests

`tests_hr/test_step2_careers.py`: 14 automated tests (public access with no token, no leaked fields, only open jobs listed, search and filters, PDF and DOCX applications, storage and scoring, validation messages, wrong content with a right-looking name, 5 MB limit, duplicates, rate limit per IP, careers sub-domain redirect, scoring rules).

`backend/scripts/browser_careers.py` drives the real pages in Edge at phone size: list, search, empty state, embed mode, Apply from embed in a new tab, form validation, a real application, back link. Screenshots go to `.qa_tmp/shots`.

---

## Step 3A: candidates, CV bank, ranking, talent pool, position master

Everything here is for the **HR Manager, recruiters and the Admin**. Anyone else gets 403 (interviewers will see a candidate only when it is their turn, in step 3B).

### Screens (Profile → HR Module)

| Screen | What it does |
|---|---|
| Candidates | List with search, stage tabs with counts, minimum score, best score first, paging. **Upload CVs** (up to 30 files). |
| Candidate | Score bars with what was found and what is missing, Open CV, Shortlist / Reject (note required) / Back to Applied, Keep in talent pool, CV text, history. |
| Jobs → a job | **Ranking** (best first), **Talent matches**, **Score weights**, Close / Reopen job (HR Manager and Admin). |
| Talent pool | People kept for future jobs. Search also looks inside the CV text. |
| Position master | Job templates. HR Manager / Admin edit, recruiters read. A department head can start a vacancy request from one. |

### Rules

- **Bulk upload:** each file is checked by its content (PDF or DOCX, 5 MB at most). The name and email are read from the CV. A file that fails (not a CV, empty, too big, no email found) is reported by name and the others still go in. With one file HR can type the name and email. Same person and same job (or same person in the bank) = "already there", not a second record.
- **Stages:** `applied`, `shortlisted`, `invited`, `interviewing`, `offered`, `joined`, `rejected`. By hand HR can move only between `applied`, `shortlisted` and `rejected` (reject needs a note). The later stages are set by the invitation, interview and offer steps (3B). Every change is kept in the history with who, when and the note.
- **Ranking:** score, then earliest application. Rejected people are hidden unless asked for.
- **Weights:** each job has its own four weights; they must add up to 100. Saving re-scores every candidate of the job.
- **Talent pool:** HR keeps a CV for later. When a vacancy is **approved**, the pool and the bank-only CVs are scored against the new job automatically. Those scoring 50 or more (`HR_MATCH_MIN_SCORE`) are suggested on the job's Talent matches tab (one per person) and HR and recruiters are notified. **Add to job** creates a normal application (a new record; the old one is untouched). Someone who already applied to the job is never suggested.
- **CV download:** only HR. The company download policy blocks PDF downloads for ordinary employees, so recruiters (who are employees with an HR capability) are allowed for this one path only. Each download is written to the candidate's history.

### Endpoints (`/api/hr`, all HR only unless noted)

`GET /candidates`, `GET /candidates/{id}`, `GET /candidates/{id}/cv`, `PUT /candidates/{id}`, `POST /candidates/upload`, `POST /candidates/{id}/stage`, `POST /candidates/{id}/talent-pool`, `POST /candidates/{id}/rescore`, `GET /talent-pool`, `GET /jobs/{id}/ranking`, `PUT /jobs/{id}/weights`, `POST /jobs/{id}/status` (HR Manager / Admin), `GET /jobs/{id}/matches`, `POST /jobs/{id}/matches/{candidate_id}/add`, `GET /position-templates` (HR and department heads), `POST` / `PUT` / `POST .../active` on `/position-templates` (HR Manager / Admin).

### Data model

`hr_candidates` now also has `phone`, `origin_candidate_id` (when added from the talent pool), `source` (`careers_page`, `hr_upload`, `talent_pool`) and `job_id = null` for bank-only CVs. New: **`hr_job_matches`** (`job_id`, `candidate_id`, `email`, `full_name`, `score`, `status` suggested/added) and **`hr_position_templates`** (`template_id`, `title`, `department` or null for all, `headcount`, `job_description`, `requirements`, `active`).

### Tests

`tests_hr/test_step3a_recruitment.py`: 15 automated tests (permissions for every role, bulk upload with good, bad, duplicate and missing-email files, single upload with typed details, limits, list filters and counts, stage rules and history, edit and duplicate-email guard, CV download and policy, ranking and re-scoring, close/reopen and the careers page, talent pool, automatic matching of a new vacancy, templates, name/email guessing).
`backend/scripts/browser_recruitment.py`: real browser run as the HR Manager (sign in, module cards, bulk upload with one bad file, ranking, shortlist, reject-needs-note, talent pool, weights).

---

## Look and feel (all HR screens)

The HR module uses a dashboard layout: a dark plum **sidebar** (Dashboard, Vacancy requests, Jobs, Candidates, Talent pool, Position master, HR roles, Back to the app), a **top bar** with search, notifications and your initials, a light grey page and white rounded **cards**. On a phone the sidebar becomes a menu button that slides the same list in. The sidebar collapses to icons on wide screens.

- The sidebar shows only what the person may use (an Internal Controller sees Dashboard and Vacancy requests; HR sees everything except HR roles, which is Admin only). The server still refuses everything else.
- **Dashboard** (`/hr/module`, data from `GET /api/hr/dashboard`): shortlist-rate ring, request-approval ring, open positions with a 14-day applications chart, hiring pipeline by stage, KPI cards (applications in 7 days, open jobs, requests pending, talent pool), "Waiting for you" (requests to verify or approve, returned requests, drafts, talent-pool matches) and recent vacancy requests. People who are not in HR get their own request numbers instead of the HR cards.
- The top-bar search opens Candidates (HR) or Vacancy requests (everyone else) filtered by what was typed.
- Building blocks: `frontend/components/hr/HrShell.tsx` (frame) and `frontend/components/hr/charts.tsx` (Card, Ring, MiniBars, Stat, HBar). New HR screens only need to be wrapped in `<HrShell>`.
- Check with `python scripts/browser_dashboard.py` (desktop and phone screenshots for the HR Manager and the Internal Controller).

## Step 4: Employee register, ERP logins, company structure

**Collections:** `hr_employees` (codes EMP-/INT-), `hr_posts` (tree, max depth 12, posts are closed, never deleted), `hr_post_assignments`. User fields added: activation token and `hr_employee_code`.

**Rules**
- Only the HR Manager and Admin can use the register.
- Creating an ERP login uses the existing user creation (role employee, branch HEAD_OFFICE). The department head becomes manager and HOD, so the department needs a head (otherwise 409). A 24-hour activation link lets the person set a password at `/activate/<token>`.
- Reset and resend are refused for superadmin, chairman and MD logins.
- A placement is approved by the occupants of the post above. If there are none, the MD approves, then the Chairman, then Admin. Nobody approves their own placement.
- Every signed-in user can read the company tree. It contains no personal data.

**Screens:** Employees (list, new, detail), Company structure, HR approvals.

**Not done:** placements do not change `users.manager_id`. Existing reporting lines stay as they are.

**Tests:** `tests_hr/test_step4_people.py` (24 tests). The full suite is 112 tests, all passing.

## Step 5: Onboarding, probation, induction, L&D

**Collections:** `hr_onboarding` (one file per employee), `hr_induction_templates` (topics per department; a default list is used when none is saved).

**Rules**
- HR Manager or Admin starts the file from the register. Only once per employee, and not for someone who has left.
- Checklist tasks have an owner (HR, employee, Department Head). Only the owner or HR can tick one.
- Induction: the Department Head verifies each topic and submits. HR approves, or returns it with a reason. Nobody verifies their own induction. For a Department Head the MD or Admin verifies.
- L&D: HR refers a course with a pass mark and records the marks (0-100).
- Probation starts on the joining date, 6 months at most in total. Interns have none. HR confirms, extends or ends it. Confirming needs the induction approved and every L&D course passed. Extend and end need a reason.
- Who sees a file: HR, Admin, the Department Head of that department, and the employee. Others get 404.

**Endpoints:** under `/api/hr/onboarding` (list, start, templates, checklist, induction verify/submit/decide, lnd, marks, probation/decide) and `/api/hr/my/onboarding`.

**Screens:** Onboarding list and file, and My onboarding.

**Not done:** ending probation does not mark the employee as left. HR does that from the register.

**Tests:** `tests_hr/test_step5_onboarding.py` (12 tests), browser check `scripts/browser_onboarding.py`.

## Step 6: Company assets

**Collection:** `hr_assets` (unique tag; status in_stock, issued, lost, retired; history of every change; nothing is deleted).

**Rules**
- HR Manager and Admin keep the register. An employee sees only the items issued to them (`/api/hr/my/assets`).
- Issue: only an in-stock item, only to an active employee. One holder at a time, also when two requests arrive together.
- The holder confirms receipt. Nobody else can.
- Return: HR records the condition. `unusable` retires the item, anything else puts it back in stock.
- Lost and retire need a reason.
- Exit: marking a person as left is refused (409) while they hold assets, unless HR writes `assets_reason`. The item stays on that person until HR records the return.
- The onboarding file shows the assets the employee holds.

**Not done:** this is separate from the older IT Assets module (`/api/assets`). The two are not linked.

**Tests:** `tests_hr/test_step6_assets.py` (9 tests), browser check `scripts/browser_assets.py`.

## Step 7: Complaints

**Collection:** `hr_complaints` (codes CMP-0001...; messages and history are never edited or deleted).

**Who sees a complaint:** the person who raised it, the HR Manager(s) and the Admin. Nobody else, including Department Heads, the MD and the Chairman. They get 404, so the complaint's existence is not revealed. An HR Manager named in the complaint as the person it is about does not see it (the other HR Managers and the Admin do).

**Rules**
- Anybody signed in can raise one (category, subject, details, optional person it is about). At most 10 open per person.
- Flow: open, in review, resolved, closed. Resolve and close need a written outcome. Closed is final.
- The complainant and HR write messages on it. The complainant can reopen a resolved complaint once, with a reason.
- The list for HR shows no complaint text. Notifications never contain the text, only the code.
- The complainant does not see the history or who was named.

**Screens:** Complaints (raise, my complaints, all complaints for HR) and the complaint page with its messages.

**Not done:** anonymous complaints, and attachments.

**Tests:** `tests_hr/test_step7_complaints.py` (9 tests), browser check `scripts/browser_complaints.py`.

## Steps 8 to 10: only what the app did not have

The app already had chat, attendance, leave, duty roster, payroll, performance reviews, training and backups. They were not rebuilt (see `docs/HR_SYSTEM_MAP.md`).

### Step 8 Chat
Nothing built. The existing chat (`routes/team_chat.py`) is used. Open question: it lets the Admin and 007 read chats by setting, while the HR spec says only the two people can read.

### Step 9 Exits and interns
**Collection:** `hr_exits` (EXIT-0001...). Types: resignation, termination, contract end, end of internship, other.
- An employee raises their own resignation (notice period 30 days). HR raises the other types for anybody.
- HR approves (sets the last working day; a shorter notice needs a written reason) or rejects. The person or HR can withdraw.
- Clearance after approval: handover (Department Head, or MD/Admin for a head), finance dues (Finance Director or Admin), HR papers (HR). Nobody signs their own. Company assets are checked by the system.
- HR completes the exit only when all three are signed and no asset is held. It then marks the person as left with the register rules (post ended, login off).
- Who sees an exit: HR, Admin, the person, the Department Head of the department, the Finance Director. Others get 404.
- Intern to employee: `POST /api/hr/employees/{code}/convert` creates a new EMP code, keeps the INT record as `converted`, moves the login and assets.
**Screens:** Exits (raise, list), Exit page (decision, clearance), and two buttons on the employee page.
**Tests:** `tests_hr/test_step9_exits.py` (8 tests), browser check `scripts/browser_exits.py`.

### Step 10 General rules
- **Migrations:** `helpers/migrations.py` runs numbered steps once at start-up and records them in `schema_migrations`. First step creates the HR indexes.
- **Backups:** the existing backup builds its archive from the SQL database (102 collections tested) and runs a restore check. Added: `BACKUP_DIR` (keep files in a folder when the file-storage key is not set), `BACKUP_DAILY=1` (nightly instead of Sunday), `BACKUP_KEEP`. Fixed the restore check on Windows. On Render, point `BACKUP_DIR` at a persistent disk, or use the database's own backups.
- **Tests:** `tests_hr/test_step10_general.py` (3 tests).
