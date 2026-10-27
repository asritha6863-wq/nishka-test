# Release checklist — three artefacts must move together

Nishka One ships as THREE separately built things. Production only shows what was BUILT and DEPLOYED for each:

1. **Backend + legacy portal** (`/app/backend`, Render web service `api.nishkaone…`) — redeploys from GitHub (Save to GitHub → Render deploy of the backend service).
2. **Procurement portal SPA** (`/app/erp-procurement-frontend`) — a Vite bundle **committed in `dist/`** and served by the backend at `/api/procurement-portal/`. Render does NOT build it. If `src/` changed and `yarn build` was not run before Save to GitHub, production serves the OLD screens while the API is new → "procurement doesn't show what was developed".
   - ALWAYS run `cd /app/erp-procurement-frontend && yarn build` after touching anything under `src/`, `index.html`, `package.json`, `vite.config.js`, `tailwind.config.js`, `postcss.config.js`.
   - Guard: `backend/tests/test_proc_dist_fresh.py` FAILS when dist is stale; `GET /api/procurement-portal/build-info` → `stale: true`; the SPA shows an amber "screens are older than the saved code" banner and the sidebar footer shows `Build dd/mm/yyyy hh:mm · api <commit> · live|preview`.
   - The main portal's `GET /api/build/status` now takes its stamp from `dist/build-stamp.json` (no manual CODE_STAMP bump any more).
3. **Expo app / web** (`/app/frontend`, Render static site `nishka-frontend`) — Render builds it from GitHub on deploy (render.yaml). Native builds need EAS.

When the user says "production doesn't show X": compare the sidebar build line on production vs preview, check Render → backend service → Events for the last deploy, and `GET /api/build/status` (`behind` / `procurement_portal.stale`).
