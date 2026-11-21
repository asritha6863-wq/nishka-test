# Nishka One — Engineering Conventions

These are **non-negotiable** rules for any code change. Adding to / refactoring this codebase MUST follow these. They exist because each one was earned through a bug that bit production.

## 0. ⏰ Reminder timing — OWNER RULE (pt.569, 21/11/2026): 10:00 UAE, Monday to Saturday — never ask again

**Rule**: every once-a-morning reminder / digest / nudge in ANY module (new or changed) fires at **10:00 UAE, Monday to Saturday** (Sunday off), once per day (claim a `proc_flags` / log key before sending). The owner said: *"This is the permanent fix across everybody. Don't ask these questions… 10 am only… on any other module also."* Do NOT put reminder time / day questions in `ask_human`. Applied in pt.569: payment reminders / due-date reminders (`payreq.REMIND_WINDOW = (10, 19)`), late-payments list + slip reminder (`paydue.LATE_HOUR`), PO nudges (`alerts.PO_NUDGE_HOUR_UAE`), signature + supplier-confirm reminders (`po_docs.SIG_NUDGE_HOUR_UAE`, `ACK_REMIND_HOUR_UAE`), unassigned-director reminder (was 08:30 daily), WhatsApp flagged-numbers digest (was 11:00 daily), Sameer's one-time resend. pt.570: Helpdesk daily plan (Mon–Sat) + Monday digest moved to 10:00 in helpdesk_engine_settings + defaults. Not touched (times set in a Settings screen, or not once-a-morning): CRM wisher / scheme / doc-expiry / security / HR-expiry schedules, hourly SLA reminders, evening (18:00+) nudges, monthly reports, birthday greetings.


## 1. 📅 Date format — DD/MM/YYYY everywhere (user-facing)

**Rule**: Every date or date-range that a human user will see — in any PDF, Excel, email, dashboard chip, toast, modal, etc. — MUST be rendered as **DD/MM/YYYY** (compact) or **DD MMM YYYY** (long form for cover pages). No exceptions. No `MM/DD/YYYY`, no `YYYY-MM-DD`, no `Apr 13, 2026`, no `13 April`.

**Use the shared helpers** — do NOT format inline.

### Backend (Python)
```python
from helpers.date_format import fmt_date, fmt_date_long, fmt_range, fmt_month
fmt_date("2026-05-19")             # "19/05/2026"
fmt_date_long(datetime.now())      # "19 May 2026"
fmt_range("2026-05-01", "2026-05-17")  # "01/05/2026 → 17/05/2026"
fmt_month(2026, 5)                 # "May 2026"
```

### Frontend (TypeScript / React Native)
```tsx
import { fmtDate, fmtDateLong, fmtDateRange, fmtMonth } from '@/utils/dateFormat';
fmtDate('2026-05-19')              // "19/05/2026"
fmtDateLong(new Date(2026, 4, 19)) // "19 May 2026"
fmtDateRange('2026-05-01', '2026-05-17')  // "01/05/2026 — 17/05/2026"
fmtMonth(2026, 5)                  // "May 2026"
```

**What stays as-is (NOT user-facing → keep ISO `YYYY-MM-DD`)**:
- MongoDB document keys (`{date: "2026-05-19"}`).
- API query/body params (`?date=2026-05-19`).
- Generated filenames containing dates (`Sales_Report_2026-05.xlsx`).
- Cache keys, hash inputs, sort keys.

## 2. 🌍 Timezone — Asia/Dubai (GST, UTC+04:00, no DST)

Every timestamp the user sees should be in **Gulf Standard Time** (the entire business operates only in UAE). The label MUST read `GST` (never `UTC` or implicit).

```python
from datetime import datetime, timezone, timedelta
label = (datetime.utcnow() + timedelta(hours=4)).strftime("%d/%m/%Y %H:%M GST")
```

UAE has no DST, so a fixed `+4` offset is always correct — no `zoneinfo` needed.

## 3. 🚫 No `active` typos — guard rail enforced

`yarn build` runs `yarn check:undef` first (in `package.json` `prebuild`), which calls `bash scripts/check-undef.sh`. This fails the build if any `TS2304: Cannot find name '<x>'` error exists anywhere in the codebase. This caught a 12.7-hour stuck spinner caused by a 5-character typo (`active` instead of `activeType`). Do not bypass it.

## 4. 🌐 Backend API routes — `/api/` prefix mandatory

All FastAPI routes MUST be prefixed with `/api` so Kubernetes ingress routes them to the backend pod. Routes without `/api` go to the frontend pod and 404. Example: `@router.get("/api/sales-dashboard/v2/...")`, NOT `@router.get("/sales-dashboard/v2/...")`.

## 5. 💰 Money formatting

Currency is always AED. Use `{:,.2f}` for amounts (`AED 8,044,012.70`). Drop the `.00` decimals only for headline totals if it helps fit a cell, never for line items.

### 5a. 🪙 The Dirham sign — ONE official file, NEVER redraw, NEVER ask the user again (12/10/2026)

The user supplied the exact UAE Dirham logo. It is saved permanently at
**`/app/backend/static/img/dirham_official.png`** (backup copy: `/app/memory/assets/dirham_official.png`).
Every rendered glyph is derived from it by `python3 /app/backend/scripts/build_dirham_assets.py`
(black ink on transparent, trimmed → `static/img/dirham.png` for portal + Expo, `static/img/dirham_inline.png` ≤128 px for PDFs,
`frontend/assets/images/dirham.png` / `dirham-symbol.png`). Do NOT hand-draw, generate, download or ask for another Dirham image.

**Size rule (user requirement): the sign is exactly as tall as the digits beside it and sits on the baseline.**
- PDFs (ReportLab): `height = 0.70 × font size`, `width = height × 1.153`, `valign="baseline"` — `po_pdf.currency_mark(cur, font_size)`, `pdf_generator._dh(str, size)`.
- Portal: `_dirham.js` → `height:.72em; width:.83em; vertical-align:baseline` (follows the text size automatically; the legacy `h` arg is ignored).
- Expo: `components/DirhamSymbol.tsx` exports `DIRHAM_ICON`, `DIRHAM_ASPECT` (1.153), `dirhamHeight(fontSize)` (= 0.72 × fontSize); `<DirhamSymbol size={fontSize}/>`, `<Aed/>`, `<Dirham/>`, `DhValue` all use it with `alignItems: 'baseline'`.
- Vite procurement SPA prints the word "AED" (text, no glyph) via `format.js money()`.

## 6. ⚖️ Weight formatting

Gold weights are always in grams to **3 decimals** (`14,889.118 g`). Diamonds are in carats to **3 decimals** (`12.345 ct`).

## 7. 🚨 Auth credentials — never log, never echo, always validate at boundary

- `email_service.py` saves `sender_password` to MongoDB — masked with `********` when returned via API.
- New auth-touching code MUST be approved via `integration_playbook_expert_v2` before merging.

## 8. 🧹 MongoDB responses — always exclude `_id`

ObjectId is not JSON-serializable. Project away `_id` in every query:
```python
db.coll.find({}, {"_id": 0})
db.coll.find_one({...}, {"_id": 0})
```

---

*Last updated 19/05/2026 (v213.16).*

## ⚠️ NEVER hit destructive endpoints against the shared DB (learned 2026-09-09)
- The preview pod shares the LIVE `nishka_production` Atlas DB. `POST /api/emergency-reset` (secret in backend/.env)
  RESETS the passwords of superadmin/007/110 to "1" and grants is_admin — an agent once "tested" it and had to restore
  passwords + revert 110's is_admin. Test break-glass/secret-gated endpoints ONLY with a wrong secret (expect 403).
- Same for /migrate-data (wipes users), admin-reset-*, /password/change on real staff. Use throwaway users if needed.

## pt.367 — Deploy Reminder stamp
- `backend/helpers/build_info.py`: bump `CODE_LABEL` (pt.N) **and** `CODE_STAMP` (UTC ISO, later than the previous one) in the SAME change set as any backend / portal / Vite / Expo code change. The portal banner compares the running stamp with the newest stamp recorded in `build_registry` (shared DB), so a forgotten bump means production never learns it is behind.
