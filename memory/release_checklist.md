# Release checklist — ONE backend, ONE app site (pt.438)

Nishka One is now exactly two deployments, each built automatically from GitHub:

1. **Backend** (`/app/backend`, Render web service `api.nishkaone.nishkajewellery.com`) = FastAPI API + legacy Admin Portal (`/`) + **Procurement web screens** (`backend/procurement_web`, Vite) served at `/api/procurement-portal/`.
   - The procurement screens are compiled BY THE BACKEND: `backend/build.sh` (Render Build Command: `bash build.sh` with Root Directory = backend, or `cd backend && bash build.sh` from the repo root) runs `pip install` + `yarn install` + `yarn build`. Safety net: `helpers/proc_web_build.ensure_built()` compiles at start-up in a background thread when `dist/` is missing or older than the source (Node is preinstalled in Render's Python runtime). `dist/` and `node_modules/` are git-ignored — never commit them.
   - Freshness guard: `GET /api/procurement-portal/build-info` → `{built_at, stale, self_build{status,reason}}`; SPA sidebar footer `Build dd/mm/yyyy hh:mm · api <commit> · live|preview`; amber `build-stale-banner`; `tests/test_proc_dist_fresh.py`.
   - In the preview pod, editing `procurement_web/src` does NOT hot-reload the bundle: run `cd /app/backend/procurement_web && yarn build` (≈3 s) or restart the backend (start-up self-build). The uvicorn reloader only watches `*.py`.
2. **App** (`/app/frontend`, Expo; Render static site `nishkaone.nishkajewellery.com`, `render.yaml` builds it from GitHub). The backend no longer carries a copy (`backend/web-build` deleted): any non-API path on the api domain is a **302 redirect** to `APP_PUBLIC_URL` (env; default `https://nishkaone.nishkajewellery.com` on Render, the backend URL in preview) with path + query preserved. All alert deep links (`/procurement/<id>?act=…`, `/tickets/…`, `/it-assets`, `/travel/…`, `/sign?t=…`, `/whatsapp-delivery`) are built with `procurement_alerts.app_url()`.

When the user says "production doesn't show X": compare the sidebar build line on production vs preview, check Render → backend → Events for the last deploy, `GET /api/build/status` (`behind` / `procurement_portal.stale`).
