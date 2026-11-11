# pt.502 plan (11/11/2026) — user decisions
- Face registration on web broken ("Face detection library not loaded") → load face-api script dynamically (face-register.tsx + usePunch.ts).
- Tariq evening "still unread" WhatsApp → stop; escalation default ["007"].
- Leave balance cards: ONLY Annual Leave + Week Off. Week off = duty-roster comp-off ledger (worked weekly off w/o another off) — kept until taken but LAPSES at year end (current calendar year only). Sick/emergency/unpaid stay on the request form.
- Punch-in places: HR ticks per person stores (`users.punch_stores`). Allowed = home store (branch_id) ∪ punch_stores (unset → home ∪ assigned_branches). At a store NOT allowed: staff → refused; managers (manager+ roles) → accepted as pending, WhatsApp one-tap Approve/Reject to their manager (manager_id → director_id → 007); reject needs reason.
- One-tap Approve / Reject pages (no login, token for that approver only, reject asks reason) for procurement approvals via WhatsApp + e-mail (and punch approvals).
- Procurement + Travel "joined fully into Nishka One": no second "Signing you in…" (cached /me, timeout + retry), open inside the app (iframe/WebView with one-time sign-in code), same login.
- Renewal reminders 60/30/15/7 days (+ expiry day, weekly after) until updated — WhatsApp + e-mail + app; coloured countdown on store list + app Home card.
- Duplicate request warning while filling a new request (open requests with the same items).
- Face ID login offered after setting a new password (phones).

## DONE 11/11/2026 — see PRD.md pt.502. Owner decisions in the forked session: everyone at another store → accepted + manager approval (not refused); reminders 60/30/14/7 (not 15).
