# HR step 3B: invitation, candidate portal, interviews, offer, joining

(Added to `HR_MODULE.md`: step 3 is now complete.)

## The journey

```
applied / shortlisted
   │  HR: Invite to the portal            e-mail with a private link
invited
   │  candidate: one-time e-mail code, application form, documents (passport + photo required)
   │  HR: Start the interviews            (needs the form to be sent)
interviewing   rounds, in this order:  HR → Department Head → [MD: manager-level posts] → [Chairman: if the vacancy asked]
   │  last round "proceed"  →  interview complete
offered        HR sends the offer (PDF letter)  →  candidate downloads, signs, uploads
   │  HR: Signed offer checked, then Mark as joined
joined         employee record EMP-0001 / INT-0001 is created; one opening of the job is used up (0 left = job "filled")
```
A candidate who declines the offer becomes **withdrawn**. HR can reject at any time through the decision step.

## Candidate portal (public, no staff login)

| | |
|---|---|
| Page | `/candidate/<token>` |
| Link | random token (only its hash is stored), valid 30 days; sending a new invitation kills the old link |
| Sign-in | a 6-digit code to the candidate's e-mail: valid 10 minutes, 5 tries (then locked), 1 code per minute, 5 per hour; a code works once |
| Session | 2 hours, kept in the browser tab |
| Candidate can | save and send the application form; upload documents (PDF/JPG/PNG, 5 MB, checked by content; a new passport/visa/ID/photo replaces the old one, which is kept as "superseded"); see the interview steps; download the offer letter; upload the signed offer; decline the offer |
| Candidate never sees | marks, recommendations, comments, scores, other candidates |
| Local testing | with `HR_DEV_SHOW_CODE=1` the page shows the code (there is no mailbox). **Never set it in production.** |

## Interviews

- An interviewer sees a candidate **only while it is the turn of their round**. Before that, and after the round is closed to them, the answer is 404 (they cannot tell the candidate exists). After they submit they can still read their own evaluation.
- Who interviews: HR round = HR Manager, recruiters (Admin may too); Department Head = head of the job's department; MD = role `md`; Chairman = role `chairman`.
- Evaluation: four marks 0 to 10 (communication, role knowledge, experience, attitude), a recommendation (**proceed**, **hold**, **reject**) and comments (5+ characters). It cannot be changed after sending. The percentage is stored.
- **proceed** opens the next round and tells its interviewer. **hold** or **reject** stops the line and tells HR, who must **continue** or **reject** with a note. Rejecting skips the remaining rounds.
- HR sets the time (not in the past) and mode; the candidate gets an e-mail and sees it on the portal.
- An interviewer never sees the other rounds; HR sees all rounds with marks.
- Manager-level post: a checkbox on the vacancy request adds the MD round.

## Offer and joining

- The offer needs every round finished. It has salary, allowances, start date, probation, valid-until. The letter is a PDF made by the server.
- A new version replaces an unsigned offer (the old one is kept as superseded). A signed offer cannot be replaced.
- An expired offer cannot be signed. After the candidate uploads the signed copy HR opens it, clicks **Signed offer checked**, then **Mark as joined**.
- Joining needs the signed offer, and creates `hr_employees` (code `EMP-0001` or `INT-0001` for interns). Step 4 builds the register on this.

## Endpoints

Public `/api/public/candidate/{token}/` : `hello`, `send-code`, `verify`, `me`, `application`, `application/submit`, `documents`, `documents/{id}`, `offer/letter`, `offer/signed`, `offer/decline`.
Staff `/api/hr/` : `candidates/{id}/invite`, `/portal`, `/documents/{doc}`, `/interviews/start`, `/interviews`, `/offer`, `/offer/letter`, `/offer/signed`, `/offer/verify-signed`, `/join`; `interviews/{id}` (`/schedule`, `/decide`, `/submit`, `/cv`); `my-interviews`.

Candidate documents, CVs and offer files can be opened only by HR (the company download policy allows recruiters for these paths only) or, for the CV of the round, by the interviewer whose turn it is. Every open of a CV, document or signed offer is written to the candidate's history. HR responses never contain the portal token hash or storage paths.

## Data model additions

`hr_candidates`: `portal{token_hash, expires_at, invited_at, invited_by, last_login_at}`, `application{...}`, `application_submitted_at`, `documents[{doc_id, type, filename, kind, size, path, status}]`, `interview_complete`, `offer{version, reference, position_title, salary_monthly, allowances, start_date, probation_months, valid_until, status sent/signed_uploaded/signed/declined/superseded, letter_path, signed_path...}`, `offer_history[]`, `joined_at`.
New: `hr_interviews` (one per round: `level`, `seq`, `status` pending/active/done/skipped, `schedule`, `evaluation`, `decision_needed`, `decision`), `hr_portal_codes` and `hr_portal_sessions` (expire by themselves), `hr_employees`.

## Tests

`tests_hr/test_step3b_hiring.py`: 19 automated tests (invite rules, link replacement, code login rules and lock-out, expired link, form and document validation, replacing documents, HR and recruiter access to documents, interview levels per job type, turn-by-turn visibility for every role, evaluation validation, scheduling and what the candidate sees, hold/reject decisions, skipped rounds, offer rules, the full journey to joined, employee and intern numbers, new offer version, expired and declined offers, dashboard counts).
`scripts/browser_hiring.py`: the whole journey in real browsers: HR on a desktop, the candidate on a phone, the Department Head on a desktop.
