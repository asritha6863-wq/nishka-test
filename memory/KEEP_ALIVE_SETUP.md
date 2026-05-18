# Keep-Alive Setup — Eliminate Render Free-Tier Cold-Starts

> Render free-tier suspends services after 15 minutes of inactivity. The
> first request after suspension waits 30-60 seconds for the instance to
> wake up — this is what makes PDF downloads feel like they take "minutes".
>
> This guide sets up a tiny external ping every 14 minutes so the
> instance never goes to sleep. **5 minutes of setup, $0/month cost.**

## What you'll ping

A new ultra-light endpoint that:
- Returns 200 OK in **~2 ms** (no DB hit, no auth)
- Does NOT touch MongoDB so the keep-alive keeps working even if DB is
  temporarily unreachable
- Is safe to hit thousands of times per day

```
URL:    https://nishka-backend.onrender.com/api/health/ping
Method: GET
Expected response: 200 OK · { "alive": true, "ts": "2026-05-18T15:27:34Z" }
```

> Replace the host with your actual production backend URL if different.

---

## Option A — UptimeRobot (recommended)

**Cost**: Free for up to 50 monitors at 5-minute intervals.

1. Go to https://uptimerobot.com — sign up (free).
2. Click **+ New Monitor**.
3. Fill in:
   - **Monitor Type**: HTTP(s)
   - **Friendly Name**: `Nishka Backend Keep-Alive`
   - **URL**: `https://nishka-backend.onrender.com/api/health/ping`
   - **Monitoring Interval**: **5 minutes** (their minimum — perfect for our needs)
   - **Alert Contacts**: tick your email (optional but recommended — you'll get notified if the backend ever stays down for 5+ minutes)
4. Click **Create Monitor**. Done.

You'll see a green "Up" status within 30 seconds. The instance will now
stay warm 24/7.

---

## Option B — cron-job.org

**Cost**: Free, 1-minute interval is allowed (probably overkill — 14 min is enough).

1. Go to https://cron-job.org — sign up (free).
2. Click **Create cronjob**.
3. Fill in:
   - **Title**: `Nishka Backend Ping`
   - **URL**: `https://nishka-backend.onrender.com/api/health/ping`
   - **Schedule**: Every 14 minutes
4. Save.

---

## Option C — GitHub Actions (if you already use GitHub)

Free, runs on GitHub's runners. **5-minute minimum interval**.

Add this file to your repo at `.github/workflows/keep-alive.yml`:

```yaml
name: Keep Render Backend Warm

on:
  schedule:
    - cron: '*/14 * * * *'   # every 14 minutes
  workflow_dispatch:

jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - name: Ping backend
        run: |
          curl -fsS https://nishka-backend.onrender.com/api/health/ping \
            -w "Response %{http_code} in %{time_total}s\n"
```

---

## Verifying it works

After 30 minutes of setup, check Render's dashboard:
- **Suspended hours** should drop close to zero
- **Activity log** shows requests every ~5-14 minutes
- Front-end PDF downloads from a cold-feeling time should now feel fast
  on the first click as well as subsequent ones

If you're still seeing slow first-downloads, double-check the URL works:
```
curl -i https://nishka-backend.onrender.com/api/health/ping
```
should return `HTTP/1.1 200 OK` instantly.

---

## Cost considerations

| Service       | Pings/month  | CPU cost   | Render free-tier limit | Headroom |
|---------------|--------------|------------|------------------------|----------|
| @5 min        | 8,640        | ~26 s      | 750 free hrs           | 99%+ free |
| @14 min       | 3,090        | ~9 s       | 750 free hrs           | 99%+ free |

Free-tier compute is measured in **hours**, not requests. 2-ms pings 
don't move the needle.

---

*Setup completed? Verify with `curl https://nishka-backend.onrender.com/api/health/ping` — first call should be ~30s (waking up), every subsequent call should be ~50-300ms.*
