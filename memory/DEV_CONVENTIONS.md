# Nishka One — Engineering Conventions

These are **non-negotiable** rules for any code change. Adding to / refactoring this codebase MUST follow these. They exist because each one was earned through a bug that bit production.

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
