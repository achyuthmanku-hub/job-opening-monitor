# Deployment Guide

Two services share one Postgres database:

| Service | Stack | Purpose |
|---------|-------|---------|
| `job-intelligence-api` | Python / FastAPI | Scraping, filtering, resume matching, dashboard |
| `job-alert-service` | Java / Spring Boot | Deduplicated email delivery behind API-key auth |

The Python pipeline calls the Java service at `ALERT_SERVICE_URL`, authenticating
with an `X-API-Key` header. If the Java service is unreachable, the pipeline
falls back to sending SMTP directly, so a partial deployment still works.

---

## Option A: Render (Blueprint, recommended)

`render.yaml` defines both web services plus a free Postgres instance.

1. [render.com](https://render.com) → sign in with GitHub → **New** → **Blueprint**
2. Select `achyuthmanku-hub/job-opening-monitor` and apply the blueprint.
3. Render prompts for the secrets marked `sync: false`. Set at minimum:

| Key | Service | Value |
|-----|---------|-------|
| `ALERT_API_KEY` | alert-service | Generate one: `openssl rand -hex 32` |
| `ALERT_SERVICE_API_KEY` | api | **Same value** as `ALERT_API_KEY` |
| `SMTP_HOST` / `SMTP_USER` / `SMTP_PASSWORD` | both | Your SMTP provider (Gmail app password works) |
| `NOTIFY_EMAIL` | api | Where alerts should go |

4. Deploy. Health checks: the API at `/health`, the alert-service at `/actuator/health`.

Notes:

- The alert-service accepts Render's `postgresql://user:pass@host/db` connection
  string as-is — it normalizes it to a JDBC URL at startup.
- On first boot, Flyway creates the `delivered_alerts` schema automatically.
- Free web services sleep after idle; the first request can take ~1 minute.
- The Python API needs ~1–2 GB RAM for resume matching — use the Starter plan
  if the free tier hits out-of-memory.

### Seed jobs (from your laptop)

A full scan of 500+ companies is too long for an HTTP request on free hosts.
Run it locally against the hosted database:

```bash
cd ~/job-opening-monitor
source .venv/bin/activate
export DATABASE_URL='postgresql://USER:PASS@HOST/job_monitor?sslmode=require'  # Render External URL
python scripts/seed_job_pool.py
```

---

## Option B: Railway (step-by-step)

You will create **one project** with **three pieces**: Postgres, the Python API, and the Java alert-service.

### 0. Prepare secrets on your Mac (do this first)

```bash
# Shared API key for Python ↔ Java (keep this; you will paste it twice)
openssl rand -hex 32
```

Also have ready:

- Gmail (or other) SMTP: host, user, **app password**
- Your notify email
- OpenAI key (**use a rotated key** — never paste keys into chat)

### 1. Create the project from GitHub

1. Go to [https://railway.app](https://railway.app) and sign in with **GitHub**.
2. Click **New Project**.
3. Choose **Deploy from GitHub repo**.
4. Select `achyuthmanku-hub/job-opening-monitor` (authorize Railway if asked).
5. Railway creates a service from the root `Dockerfile` / `railway.toml` — this is your **API**. Rename it to `api` (optional but clearer).

### 2. Add Postgres

1. In the same project, click **+ Create** → **Database** → **PostgreSQL**.
2. Open the Postgres service → **Variables** (or **Connect**).
3. Copy the `DATABASE_URL` (Railway often sets this automatically for services in the project).

You want every app service to receive `DATABASE_URL`. Easiest way:

1. Open the **Postgres** service → **Variables**.
2. For each app service (`api`, later `alert-service`): open **Variables** → **Add variable** → **Add reference** → pick Postgres `DATABASE_URL`.

### 3. Configure the API service

Open the **api** service → **Variables** → add:

| Variable | Value |
|----------|--------|
| `DATABASE_URL` | Reference from Postgres (do not hardcode if you can reference) |
| `API_AUTH_ENABLED` | `false` (private demo) or `true` (public) |
| `IMPORT_FORTUNE500` | `true` |
| `WEB_WORKERS` | `1` |
| `NOTIFY_EMAIL` | your email |
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USER` | your Gmail |
| `SMTP_PASSWORD` | Gmail app password |
| `OPENAI_API_KEY` | your **rotated** OpenAI key |
| `OPENAI_MODEL` | `gpt-4o-mini` |
| `ALERT_SERVICE_API_KEY` | the hex key from step 0 |

Leave `ALERT_SERVICE_URL` empty for now — you will set it after the alert-service has a URL.

**Settings → Networking → Generate domain** for the API. Copy the public URL (e.g. `https://api-production-xxxx.up.railway.app`).

Health check: open `https://YOUR-API-DOMAIN/health` — should return JSON with database ok.

### 4. Add the Java alert-service

1. In the project: **+ Create** → **GitHub Repo** → same repo again  
   **or** **Empty Service** and connect the same repo.
2. Open that service → rename to `alert-service`.
3. **Settings → Build**:
   - Root directory / watch path: `services/alert-service`
   - Dockerfile path: `Dockerfile` (inside that folder)
4. **Variables**:

| Variable | Value |
|----------|--------|
| `DATABASE_URL` | Same Postgres reference as the API |
| `ALERT_API_KEY` | **Same hex key** as `ALERT_SERVICE_API_KEY` on the API |
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USER` | your Gmail |
| `SMTP_PASSWORD` | Gmail app password |
| `PORT` | `8081` (Railway may override with its own `PORT`; the app reads `${PORT:8081}`) |

5. **Settings → Networking → Generate domain** for alert-service.

Health check: `https://YOUR-ALERT-DOMAIN/actuator/health`

### 5. Wire the two services together

On the **api** service, set:

| Variable | Value |
|----------|--------|
| `ALERT_SERVICE_URL` | `https://YOUR-ALERT-DOMAIN` (public domain is fine) |

Redeploy the API if it does not pick up the variable automatically.

### 6. Verify

```bash
curl https://YOUR-API-DOMAIN/health
curl https://YOUR-ALERT-DOMAIN/actuator/health

# Must be 401 without a key
curl -X POST https://YOUR-ALERT-DOMAIN/api/v1/alerts \
  -H 'Content-Type: application/json' -d '{}'

# Dry-run with your shared key
export ALERT_API_KEY='paste-the-hex-from-step-0'
curl -X POST https://YOUR-ALERT-DOMAIN/api/v1/alerts \
  -H "X-API-Key: $ALERT_API_KEY" -H 'Content-Type: application/json' \
  -d '{"recipient":"you@example.com","dryRun":true,"jobs":[{"jobKey":"test:1","company":"Acme","title":"Java Developer","url":"https://example.com/1","location":"Austin, TX","source":"greenhouse"}]}'
```

Friends / demo UI:

```text
https://YOUR-API-DOMAIN/ui/upload
```

### 7. Seed the job pool (from your laptop)

A full 500-company scan is too long for Railway’s HTTP timeout. Seed against the **public** Postgres URL:

1. Railway → Postgres → **Connect** → copy the public/`DATABASE_URL` (add `?sslmode=require` if needed).
2. On your Mac:

```bash
cd ~/job-opening-monitor
source .venv/bin/activate
export DATABASE_URL='postgresql://USER:PASS@HOST:PORT/railway?sslmode=require'
python scripts/seed_job_pool.py
```

### Railway tips

- Give the **api** service enough RAM (resume matching + embeddings need ~1–2 GB). If it OOMs, raise the memory limit in service settings.
- Redis/Celery are optional for a demo; the web Dockerfile path is enough for `/ui/upload` + health.
- Never commit `.env`. Paste secrets only in Railway’s Variables UI.
- Put the public API URL at the top of your README when it works: `Live demo: https://…`

---

## Option C: any VPS with Docker Compose

Everything — Postgres, Redis, API, alert-service, Celery workers — is defined
in `docker-compose.yml`:

```bash
git clone https://github.com/achyuthmanku-hub/job-opening-monitor.git
cd job-opening-monitor
cp config.example.yaml config.yaml   # edit filters + SMTP
echo "ALERT_API_KEY=$(openssl rand -hex 32)" >> .env

docker compose up -d
docker compose exec api python scripts/seed_job_pool.py
```

Compose wires the shared API key into both services automatically. Point a
domain with Caddy/Nginx at port 8000 for HTTPS.

---

## Verifying a deployment

```bash
# API up and DB reachable
curl https://YOUR-API/health

# Alert service up (no auth required for the probe)
curl https://YOUR-ALERTS/actuator/health

# Auth is enforced: this must return 401
curl -X POST https://YOUR-ALERTS/api/v1/alerts -H 'Content-Type: application/json' -d '{}'

# End-to-end dry run (no email actually sent)
curl -X POST https://YOUR-ALERTS/api/v1/alerts \
  -H "X-API-Key: $ALERT_API_KEY" -H 'Content-Type: application/json' \
  -d '{"recipient":"you@example.com","dryRun":true,"jobs":[{"jobKey":"test:1","company":"Acme","title":"Java Developer","url":"https://example.com/1","location":"Austin, TX","source":"greenhouse"}]}'
```

Prometheus metrics (alert volume, JVM, HTTP latencies) are exposed at
`/actuator/prometheus` on the alert-service. The Python monitor writes
per-run stats to `data/last_run_summary.json`.

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Alert service returns 401 to the pipeline | `ALERT_SERVICE_API_KEY` (Python) must equal `ALERT_API_KEY` (Java) |
| Alert service crashes on boot with schema errors | Check `DATABASE_URL`; Flyway logs the failing migration on startup |
| Deploy crashes / OOM on the API | Upgrade to Starter (Render) or a larger Railway instance |
| No matches in the dashboard | Run `scripts/seed_job_pool.py` against the hosted `DATABASE_URL` |
| `postgres://` URL errors | Both apps normalize managed-Postgres URLs automatically |
| Free Render sleeps | First request after idle takes 30–60s |

---

## Security notes

- Never deploy the alert-service without `ALERT_API_KEY` — it fails closed
  (every request rejected), which is safe but useless.
- Keep `API_AUTH_ENABLED=false` on the Python API only for a private link;
  set it to `true` and issue API keys for a wider audience.
- Do not commit `.env` or real SMTP passwords.
- Resume text is stored in Postgres — use a host you trust.
