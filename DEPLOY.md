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

## Option B: Railway

1. [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub**
2. Add the **Postgres** plugin (sets `DATABASE_URL` automatically).
3. Create two services from the same repo:
   - API: uses the root `Dockerfile` (via `railway.toml`)
   - Alert service: set the service root to `services/alert-service`
4. Set the same environment variables as the Render table above, plus on the
   API service: `ALERT_SERVICE_URL` = the alert-service's internal URL.
5. **Settings → Networking → Generate domain** for the API.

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
