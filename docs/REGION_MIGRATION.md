# Region Migration — put the database next to the backend

_pt.282 · June 2026_

## What we measured

| | |
|---|---|
| MongoDB Atlas cluster `nishkacluster` | **AWS ap-south-1 (Mumbai)**, replica set `ac-ru8xdpq` |
| Backend | **Render** (behind Cloudflare) — region shown by *System Settings → Infrastructure → Region Check* |
| Server-side work (group-by over all 38,396 sales rows) | **0.18 s** — the database itself is fast |
| Streaming documents to the app, one connection | **~65–95 KB/s** (latency-bound, RTT ≈ 150 ms from the preview pod) |
| Same test with 8 parallel connections | **8× faster** → the limit is per-connection distance, not the cluster |
| Whole database | 185 collections · ~154k documents · ~104 MB data · 32 MB indexes |

So every endpoint that pulls many documents to Python (uploads, Fix Everything on `scope=full`,
CRM full sync, Stock Turn recompute) is paying the Mumbai ⇄ Render distance on every batch.
Render has **no Mumbai or UAE region**, therefore the database is the part that moves.

## Step 0 — find the backend's region

Open the portal → **System Settings → Infrastructure — Region Check → Run region check** on
**production** (`api.nishkaone.nishkajewellery.com`). Note:

* *Render region (guess)* — Frankfurt / Singapore / Oregon / Ohio / Virginia
* *Suggested new cluster region* — the Atlas region in the same data-centre family

| Render region | New Atlas region |
|---|---|
| Frankfurt | AWS eu-central-1 (Frankfurt) |
| Singapore | AWS ap-southeast-1 (Singapore) |
| Oregon | AWS us-west-2 (Oregon) |
| Ohio | AWS us-east-2 (Ohio) |
| Virginia | AWS us-east-1 (N. Virginia) |

(If you would rather move the backend: Render → Service → *Settings → Region* is only possible
by creating a new service in the target region. Singapore is the closest Render region to
Mumbai (~60 ms) but still far; moving Atlas to the backend's region gives ~1–2 ms.)

## Step 1 — create the new cluster (Atlas console, ~5 min)

1. Atlas → your project → **Build a Database** → same tier as today (M0 free is fine for this
   data size; M10 if you want backups/alerts) → **AWS** → the region from Step 0.
2. Name it e.g. `nishkacluster-eu` (the name is not referenced anywhere in code).
3. **Database Access** → add the same user (`nishkaapp`) with *Read and write to any database*.
4. **Network Access** → `0.0.0.0/0` (Render web services have no fixed egress IPs).
5. Copy the new connection string → `mongodb+srv://nishkaapp:<password>@<new-host>/nishka_production?retryWrites=true&w=majority`.

## Step 2 — copy the data (from any machine with Python 3 + pymongo)

```bash
export OLD_URI='mongodb+srv://nishkaapp:...@nishkacluster.arow77h.mongodb.net/?retryWrites=true&w=majority'
export NEW_URI='mongodb+srv://nishkaapp:...@<new-host>/?retryWrites=true&w=majority'

# see what will be copied
python scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production --dry-run

# copy collections + indexes with 6 parallel connections, verify counts
python scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production
```

The copier is **idempotent** (upserts by `_id`), so it can be run again at any time to pick up
rows written since the last run. Expect a few minutes from Mumbai for the ~100 MB.

## Step 3 — switch over (a quiet moment, ~10 min)

1. Tell Finance not to upload Excel / Stock for 10 minutes.
2. Re-run the copier once more (picks up the delta, prints `all counts match`).
3. Render → backend service → **Environment** → set `MONGO_URL` to the new connection string
   (keep `DB_NAME=nishka_production`) → **Save** → Render redeploys automatically.
4. Run **Region Check** again on production → RTT should be **< 5 ms**, one connection several MB/s.
5. Tell the Emergent preview agent the new URI so the preview pod's `backend/.env` follows
   (the preview shares the production database on purpose).

## Step 4 — after a week

Pause, then terminate the Mumbai cluster in Atlas (Cluster → ⋯ → Pause / Terminate). Nothing in
the code references the cluster host — only `MONGO_URL`.

## Rollback

Set `MONGO_URL` back to the old string and redeploy. Rows written to the new cluster in
between can be copied back with the same script (swap `--source` / `--target`).
