# HR module: system map

Picture of every screen: `docs/images/hr_overview.png` (HR Manager view).

## How people use it

```
                      Platform Modules (Home)
                               |
                          [HR Module]
                               |
   +---------------------------+----------------------------+
   |  HR sidebar (same for everybody, items follow the role) |
   +---------------------------------------------------------+
   | Dashboard         hiring numbers, charts                |
   | HIRING     Vacancy requests > Jobs > Candidates >       |
   |            Talent pool > My interviews                  |
   | PEOPLE     Employees > Company structure > HR approvals |
   |            Onboarding (checklist, induction, L&D,       |
   |            probation)  > Assets > Complaints            |
   | Back to the app                                         |
   +---------------------------------------------------------+
   Public (no login): Careers > Apply > Candidate portal > Account activation
```

## Who sees what

| Person | Sees in the HR sidebar |
|---|---|
| HR Manager / Admin | everything |
| Department Head | Vacancy requests, My interviews, Company structure, Onboarding (own department), Assets (own), Complaints (own), Position master |
| Internal Controller / Recruiter | Vacancy requests or Candidates and Jobs, plus the items every employee has |
| Chairman / MD | Vacancy approvals, Company structure, HR approvals when they approve a post |
| Employee | Company structure, My onboarding, My assets, Complaints (own), My interviews when it is their turn |

## What already existed in the app (do not build again)

| Need in the HR spec | Already in the app | Where |
|---|---|---|
| Chat (step 8) | One-to-one, groups, channels, files, mute, reminders, privacy settings | `routes/team_chat.py`, `app/chat/*` |
| Attendance | Punch in/out, board, team, month, history, holidays, face register, BioTime | `routes/attendance*.py`, `app/attendance/*` |
| Leave | Request, approve, documents, tickets check, HR digest | `routes/attendance*.py`, `leave_*.py` |
| Duty roster / shifts | Roster, swaps, weekly off, fairness | `routes/duty_roster*.py`, `app/duty-roster/*` |
| Payroll | Salaries, payslips, payroll flow | `routes/payroll*.py`, `app/payroll/*` |
| Performance | Quarterly reviews, review form, performance reports | `app/hr/quarterly-reviews.tsx`, `review-form.tsx` |
| Training | Training calendar, report, certificates | `routes/ticket_training*.py`, `app/training` |
| Backups | Manual export and weekly backup with restore history | `routes/backup.py`, `routes/weekly_backup.py` |
| Users and departments | Users, departments, masters | `app/hr/users.tsx`, `departments.tsx` |

## Built in this HR module (steps 1 to 7)

Vacancy requests, Jobs, Careers and Apply, Candidates and CV ranking, Talent pool, Position master, Interviews, Candidate portal, Offer and join, Employee register, ERP logins and activation, Company structure and approvals, Onboarding, Probation, Induction, L&D, Assets, Complaints.

## What is really left

| Step | Plan (nothing that exists above is rebuilt) |
|---|---|
| 8 Chat | Build nothing. Add a "Messages" link to the existing chat in the HR sidebar. One decision for you: the existing chat lets the Admin and 007 read chats by setting. Your spec says only the two people can read. Keep the existing rule or switch it off for HR chats. |
| 9 HR operations | Link Attendance, Leave, Payroll and Performance from the HR sidebar. Build only what is missing: **Exit** (resignation, notice period, clearance checklist that includes returning assets, final approval, then the person is marked as left) and **Interns** (end the internship, or convert to an employee). |
| 10 General rules | Backups already exist: check they work on the SQL database, and add the database version check ("migrations") plus a nightly job. Final run of all tests and a short admin guide. |