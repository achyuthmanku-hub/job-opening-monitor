# Job Opening Monitor

[![CI](https://github.com/achyuthmanku-hub/job-opening-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/achyuthmanku-hub/job-opening-monitor/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![Java 21](https://img.shields.io/badge/java-21-orange)](https://openjdk.org/projects/jdk/21/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Monitors **1,000 companies** across **8 applicant tracking systems** (~100,000 jobs tracked), filters postings down to a target role and experience band, ranks them against a resume, and emails what is actually new — replacing roughly 5 hours a day of manual job-board checking.

Two services: a **Python** ingestion pipeline that scrapes and filters, and a **Java/Spring Boot** service that owns deduplicated delivery.

**Live demo:** https://achyuthmanku-hub.github.io/job-opening-monitor/ (free static demo with sample data, via GitHub Pages from `docs/`)

![Job Opening Monitor demo alert — sample data](docs/demo.svg)

**Reliability snapshot:** Workday coverage repaired from ~40% of configured boards to **99 working sources**; alert delivery is idempotent (unique `recipient + job` constraint, so the same job is never emailed twice); every run records sources succeeded/failed and jobs fetched/matched/new. Matching quality is measured, not asserted — see [Evaluation](#evaluation--does-the-matcher-rank-good-fits-first).

---

## The interesting problem: half the Workday boards were lying

Workday hosts the careers site for most large US employers, and it is where this project spent most of its engineering effort.

**Symptom.** Alerts arrived for Greenhouse and Ashby companies but never for GEICO, Fidelity, Walmart, Home Depot, or CVS. Every run reported success.

**Three separate causes, none obvious:**

1. **Dead tenant configuration.** Workday's JSON API lives at `/wday/cxs/{tenant}/{site}/jobs`, where `site` is a per-company path that changes without notice. Roughly 60% of configured boards returned `404`, `422`, or an HTML login wall instead of JSON. Each scrape "succeeded" with zero results, so failures were invisible.

2. **Day-granular timestamps.** Workday reports `"Posted Today"` and `"Posted 3 Days Ago"`, never a timestamp. The posting window was 1–25 hours, so anything that parsed to "1 day old" fell outside it. Almost every Workday role was silently discarded.

3. **Hidden multi-site locations.** When a role spans offices, Workday returns `"3 Locations"` instead of city names. The US-only filter saw no state code and dropped US roles.

**What I built.** [`scripts/repair_workday_sources.py`](scripts/repair_workday_sources.py) probes every configured Workday endpoint in a thread pool, and for each failure walks candidate `wd1`–`wd5` instances and site paths discovered from the careers homepage. If a working configuration exists it rewrites the config; if not, it falls back to the company's career portal or LinkedIn. Rate-limited hosts (`429`) are kept rather than deleted, so throttling is never mistaken for death.

The filters were fixed alongside it: the posting window widened to 7 days with `"Posted Today"` normalized to 12 hours, and `"N Locations"` treated as US-eligible unless a non-US marker is present.

**Result:** Workday coverage went from ~40% of configured boards to 99 working sources, and those employers now produce alerts.

The general lesson is in the failure mode, not the fix: a scraper that returns zero results looks identical to a scraper that has nothing to report. Both are `HTTP 200` with an empty list.

---

## Architecture

```mermaid
flowchart LR
    subgraph sources["1000 companies / 8 ATS types"]
        GH[Greenhouse]
        WD[Workday]
        ASH[Ashby]
        OTHER[Lever · LinkedIn · portals]
    end

    subgraph python["Python pipeline"]
        SCRAPE[Scrape<br/>rate-limited + retried] --> FILTER[Filter<br/>role · US · age · experience]
        FILTER --> NLP[NLP parse<br/>skills · seniority · years]
        NLP --> RAG[RAG match<br/>resume embeddings]
    end

    subgraph java["alert-service (Java / Spring Boot)"]
        AUTH[X-API-Key auth] --> DEDUPE[Dedupe<br/>unique recipient+job]
        DEDUPE --> SEND[Render + send]
        SEND --> RECORD[Record delivery]
    end

    sources --> SCRAPE
    FILTER -- "POST /api/v1/alerts" --> AUTH
    SEND --> SMTP[(SMTP)]
    RECORD --> PG[(PostgreSQL<br/>Flyway-managed)]
    RAG --> PG2[(PostgreSQL<br/>Alembic-managed)]
    java -- "/actuator/prometheus" --> PROM[Prometheus metrics]
```

### Why delivery is a separate Java service

The pipeline is stateless between runs: it rescans the same 1000 boards daily and re-derives the same postings. A retried or partially failed run will resubmit jobs it has already emailed. Answering *"has this person already seen this posting?"* needs durable state and a uniqueness guarantee, not process memory.

`alert-service` is that boundary. A unique constraint on `(recipient, job_key)` makes delivery idempotent, so submitting a batch twice sends one email. It records delivery **only after** the SMTP transport accepts the message — recording first would mean an outage permanently suppresses postings that were never sent.

The service is built the way a production Java service should be:

- **Flyway migrations** own the schema (`db/migration`); Hibernate runs in `validate` mode and never mutates tables.
- **Spring Security** protects the API with a constant-time `X-API-Key` check that fails closed when no key is configured.
- **Testcontainers** integration tests run the real migrations against Postgres 16 in Docker; fast unit tests stay on H2.
- **Micrometer** counters (`alerts.postings.sent`, `alerts.postings.suppressed`) plus JVM and HTTP metrics are exposed at `/actuator/prometheus`.

The split also follows the dependency weight. The pipeline needs `torch` and `sentence-transformers`; the alert path needs neither and stays a small, fast-starting service.

See [`services/alert-service/README.md`](services/alert-service/README.md) for the API and design notes.

---

## What it covers

| Source | Companies |
|---|---|
| Greenhouse | 179 |
| LinkedIn | 168 |
| Workday | 99 |
| Ashby | 52 |
| Career portals | 45 |
| Lever | 15 |
| Oracle / Amazon | 4 |

**Filtering pipeline** — each posting must pass all stages:

1. **Role** — title match with normalization, plus `exclude_keywords` so "Software Engineer, Machine Learning" does not alert when you want backend/Java
2. **Location** — US-only, handling `"Austin, TX"`, `"Remote (United States)"`, Workday's `"3 Locations"`, and rejecting UK/Canada/India markers
3. **Posting age** — 48-hour window; undated postings only pass for ATS types that omit dates (Ashby, career portals), not Greenhouse/Workday
4. **Experience** — targets 1–5 years from the title **and** the job description (JD text is fetched for cheap-filter survivors so "8+ years required" in the body is caught)

**Optional platform layer** — FastAPI REST API, Celery workers, resume upload, and RAG matching (`sentence-transformers` embeddings with optional LLM explanations) for ranking postings against a resume.

---

## Evaluation — does the matcher rank good fits first?

A labelled harness (`evaluation/sample_jobs.json`: 50 synthetic postings, 25 good-fit / 25 bad-fit for a generic sample profile) measures the deterministic, no-API-key scorers. The full RAG matcher (embeddings + optional LLM) is not measured here — it needs the ML extras and a database.

| Scorer | Precision@5 | Precision@10 | Precision@20 | Recall@20 |
|---|---:|---:|---:|---:|
| local-keyword (existing production fallback) | 1.00 | 1.00 | 1.00 | 0.80 |
| skill-overlap (new, ontology-based) | 1.00 | 1.00 | 0.90 | 0.72 |

Honest read: the synthetic set is vocabulary-separable, so the keyword scorer saturates — this is a regression harness, not a production accuracy claim. The skill-overlap failures are the useful part: near-miss postings (BI Report Developer, Data Governance Manager) rank too high on familiar skills, and sparse good-fit descriptions with no ontology skills score 0. Full ranked lists and failures: [docs/evaluation.md](docs/evaluation.md).

```bash
python scripts/evaluate_matching.py            # print report
python scripts/evaluate_matching.py --json     # metrics only
```

## Skill Gap Coach

Turns the posting corpus into a learning plan: skill demand % across target-role postings vs your profile, ranked gaps first. On the 25 good-fit sample postings, the sample profile's top gaps are **Airflow, dbt and LangChain (12% each)**, then embeddings and vector databases (8% each); top strengths are Python/SQL (68%), data quality (56%) and Snowflake (40%). Sample output: [docs/skill-gap-example.md](docs/skill-gap-example.md).

```bash
python scripts/skill_gap.py --only-good-fit    # sample corpus, target roles
python scripts/skill_gap.py --title-contains analyst
python scripts/skill_gap.py --jobs my_export.json --profile my_profile.json
```

## Feedback loop (v1)

Thumbs up/down on alerts, stored locally (`data/feedback.json`, gitignored), re-ranks matches with two capped, explainable adjustments: company feedback (max ±10 points) and skill feedback (max ±5). Feedback can flip close rankings but never override a large base-score gap, and every adjusted job carries its reasons. Simple v1 by design — no model training, fully auditable.

```bash
python scripts/feedback.py demo                # sample before/after re-ranking
python scripts/feedback.py add --job-id <id> --company "<company>" --skills sql,python --vote up
python scripts/feedback.py list
```

The API exposes the same pieces: `GET /api/insights/demo-status`, `GET /api/insights/skill-gap`, and authenticated `POST /api/insights/feedback`.

## Application Tracker (Level 3)

Track each application **saved → applied → interview → offer / rejected** (rejected allowed from any stage, transitions validated), stored locally in `data/applications.json` (gitignored). Applications sitting in `applied` for 7+ days are flagged follow-up due, with a polite template follow-up email draft — deterministic, no API key, nothing sent automatically.

On the fictional sample set (12 applications, fixed sample date): **50% response/interview rate, 10% offer rate, 3 follow-ups due averaging 11.7 days waiting**. Definitions and full sample output: [docs/application-tracker-example.md](docs/application-tracker-example.md).

```bash
python scripts/application_tracker.py demo     # sample stats + follow-ups + draft
python scripts/application_tracker.py add --company "<company>" --title "<title>" --stage applied --match-score 87
python scripts/application_tracker.py list
python scripts/application_tracker.py update <id> --stage interview
python scripts/application_tracker.py stats
python scripts/application_tracker.py follow-ups
python scripts/application_tracker.py draft <id>
```

API (authenticated — applications are personal data): `GET/POST /api/tracker/applications`, `PATCH /api/tracker/applications/{id}`, `GET /api/tracker/stats`, `GET /api/tracker/follow-ups`, `GET /api/tracker/applications/{id}/draft`. Limitation: single-user local JSON store, not yet the Postgres multi-user path.

## Interview Prep Agent (Level 4)

When a match scores **85+**, generate a structured interview prep pack from the posting + your profile skills: role summary with matched/missing skills (existing ontology extraction), 10+ likely questions (technical per top skill, role-specific, banking/analyst case, behavioural — each with why it's likely and what a good answer covers), STAR story prompts mapped to matched skills, a 2-day revision plan focused on gap skills, 5 questions to ask the interviewer, and an interview-day checklist. Deterministic and template-based — no API key required; story prompts are prompts only, never invented achievements. Optional `--llm` enhancement only runs with `OPENAI_API_KEY` set, is labelled, and falls back silently.

On the fictional sample posting (Senior Data Analyst, Commercial Banking at Sample Bank vs the sample profile): **match 91.2/100, prep recommended, gaps Airflow and dbt, 14 questions**. Full generated pack: [docs/interview-prep-example.md](docs/interview-prep-example.md).

```bash
python scripts/interview_prep.py demo          # sample job + sample profile
python scripts/interview_prep.py --job job.json --profile my_profile.json --out prep.md --print
python scripts/interview_prep.py --job job.txt --print   # plain-text posting also works
```

API (authenticated — profile is personal data): `POST /api/insights/interview-prep` with title/company/description/profile_skills, returning the pack as JSON + markdown with a `prep_recommended` flag at match >= 85. Limitations: template questions keyed to ontology skills (not a real interviewer's list), match score is the deterministic skill-overlap scorer, and LLM mode is untested without a key.

## Market Intelligence (Level 5)

Weekly-style market report computed from a job corpus: skill demand overall and by role, skill trend between the earliest and latest period (percentage points, withheld when a period has < 20 postings), salary medians from range midpoints overall/by role/by location (n always shown), hiring velocity per company/period, remote share, and role-family demand. Deterministic, no API key; skills via the same ontology extraction as Skill Gap Coach.

On the bundled synthetic corpus (120 fictional postings, Oct–Nov 2026, sample salaries on 86): **top skill Python 90.0% (108/120), fastest-rising Airflow and LangGraph +25.0 pp, AI Engineer median $158,946 (n=18), New York, NY median $142,930 (n=8), most postings Sample Bank 27 (22.5%), remote share 26.7%**. These are computed sample numbers demonstrating the method — **not real market statistics**. Full generated report: [docs/market-intelligence-example.md](docs/market-intelligence-example.md).

```bash
python scripts/market_intelligence.py demo            # sample corpus report
python scripts/market_intelligence.py --input jobs.json --out report.md --print
```

API (read-only aggregate over sample data, like demo-status/skill-gap): `GET /api/insights/market-intelligence`, returning the aggregates as JSON + markdown, labelled `sample_data`. Limitations: sample corpus and salary subset; real trends/medians need time-series exports from live scans, and small-n medians are anecdotes (n is always shown).

## Demo dashboard (no database, no Docker)

```bash
python scripts/build_demo_dashboard.py         # writes docs/demo-dashboard.html
```

A self-contained HTML snapshot from the synthetic sample corpus: configured coverage, top matches, evaluation metrics and skill gaps — every sample number labelled as sample. The live dashboard (real Postgres data) runs with the full stack below.

---

## Quick start

**One command, full stack** (Postgres, Redis, FastAPI API on `:8000`, Celery worker/beat, Java alert-service on `:8081`) — needs a `.env` (see `.env.example`) plus local `config.yaml` / `companies.yaml` copied from the examples below:

```bash
docker compose up
```

**No-Docker demo** (sample data, no API keys): `python scripts/build_demo_dashboard.py`, then open `docs/demo-dashboard.html`. Evaluation, Skill Gap Coach and feedback demo also run standalone — see sections above.

The CLI monitor is the core path and needs 5 dependencies — no database, no Docker.

```bash
git clone https://github.com/achyuthmanku-hub/job-opening-monitor.git
cd job-opening-monitor
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp config.example.yaml config.yaml
cp companies.example.yaml companies.yaml
python scripts/bootstrap_companies.py   # merge packs → ~1000 companies
cp .env.example .env          # add SMTP_USER, SMTP_PASSWORD, NOTIFY_EMAIL

python run.py --dry-run       # preview matches, send nothing
python run.py --seed          # mark current postings as seen
python run.py                 # real run + email
```

`companies.yaml` stays local (gitignored). Tracked packs under `data/company_packs/` are the source of truth — `bootstrap_companies.py` merges them into your local list (us tech, Fortune 500, growth ATS, Java/backend/platform, and the to-1000 expansion).

Schedule it daily at 9am:

```bash
./scripts/install_all_launchd.sh    # macOS launchd
```

### Full stack

```bash
docker compose up
```

Starts Postgres, Redis, the FastAPI API (`:8000`), Celery worker and beat, and `alert-service` (`:8081`).

| Layer | Install |
|---|---|
| CLI monitor | `pip install -r requirements.txt` |
| REST API + workers | `pip install -r requirements-api.txt` |
| RAG matching | `pip install -r requirements-ml.txt` |
| Tests and linting | `pip install -r requirements-dev.txt` |

---

## Development

```bash
pytest                                  # 231 tests
ruff check . && ruff format --check .
mypy src api                            # clean across 70 files

cd services/alert-service && ./mvnw verify   # 30 JUnit tests (Testcontainers ones need Docker)
```

CI runs the Python suite on 3.9/3.11/3.12, lint, type checks, and the Java build on every push.

**Tests focus on the logic that has actually broken:** date parsing across ATS formats, title normalization, exclude keywords, US location detection, JD-based experience band, content-key dedup, SSRF and path-traversal guards, migration round-trips, and alert deduplication — including four integration tests that run the Flyway migrations against a real Postgres container.

Every run writes operational stats (sources succeeded/failed, jobs fetched/matched/new, JD rejects, duration) to the log and `data/last_run_summary.json`.

Repair dead boards periodically:

```bash
python scripts/repair_workday_sources.py   # Workday tenant/site drift
python scripts/repair_ats_boards.py        # Greenhouse + Ashby slug drift
```

---

## Security

Notable hardening, since this service handles credentials and fetches user-supplied URLs:

- **Authentication fails closed.** `API_AUTH_ENABLED` defaults to on; a missing environment variable can no longer silently expose every write endpoint.
- **SSRF protection.** Discovery resolves each submitted URL and rejects loopback, private, link-local, and reserved addresses — including the cloud metadata endpoint at `169.254.169.254`.
- **Path traversal protection.** Pack import accepts a bare filename and verifies the resolved path stays inside the packs directory.
- **No credential leakage.** `/health` reports connection state, never the DSN. Internal exceptions are logged, not returned to clients.
- **Registration requires proof.** Callers must present `BOOTSTRAP_SECRET`, compared in constant time.
- **The Java service fails closed too.** Without `ALERT_API_KEY` set, every dispatch request is rejected; the pipeline authenticates with a constant-time `X-API-Key` comparison.

---

## Configuration

```yaml
# config.yaml
keywords:
  - "software engineer"
  - "java developer"
  - "sr java developer"
  - "full stack java developer"
  - "senior software engineer"
  - "platform engineer"
  - "j2ee"
  - "backend engineer"

filters:
  us_only: true
  posted_min_hours: 0
  posted_max_hours: 48             # 48 hours; Workday "Posted Today" still matches
  allow_missing_posted_time: true  # some portals omit a post date
  experience_filter_enabled: true
  experience_min_years: 1
  experience_max_years: 5
```

Invalid configuration fails at startup with a specific message — inverted ranges, unknown ATS types, negative timeouts, and companies without sources are all rejected rather than surfacing as a confusing error mid-run.

Supported source types: `greenhouse`, `ashby`, `lever`, `workday`, `oracle`, `amazon`, `smartrecruiters`, `career_portal`, `linkedin`, `indeed`, `glassdoor`.

Add a company by URL:

```bash
curl -X POST http://localhost:8000/companies/discover \
  -H "Content-Type: application/json" \
  -d '{"url": "https://jobs.ashbyhq.com/ramp", "company_name": "Ramp"}'
```

---

## Layout

```
job-opening-monitor/
├── src/
│   ├── scrapers/           # per-ATS fetchers, shared rate limiting and retries
│   ├── filters/            # role / location / recency / experience matching
│   ├── nlp/                # JD parsing: skills, seniority, years, clearance
│   ├── rag/                # chunking, embeddings, resume-to-job scoring
│   ├── discovery/          # ATS auto-detection and SSRF guard
│   └── notifier/           # SMTP fallback + alert-service client
├── api/                    # FastAPI routes, services, Celery tasks, web UI
├── services/alert-service/ # Spring Boot delivery service (Flyway, Spring Security, Testcontainers)
├── tests/                  # 231 pytest tests
├── alembic/                # database migrations
├── evaluation/             # labelled synthetic sample set + sample profile
├── docs/                   # demo.svg, evaluation.md, skill-gap-example.md, demo dashboard
├── scripts/evaluate_matching.py / skill_gap.py / feedback.py / build_demo_dashboard.py
├── scripts/repair_workday_sources.py
└── scripts/repair_ats_boards.py   # Greenhouse + Ashby board repair
```

---

## Limitations

Most operational limits are now mitigated in code; what remains is mostly product/hosting.

| Limitation | Mitigation in this repo |
|---|---|
| Dead Greenhouse/Ashby/Workday boards | `repair_ats_boards.py` + `repair_workday_sources.py`; monthly launchd via `install_repair_launchd.sh`; run warns below 85% source success |
| UK / non-US noise | Stricter location markers; ambiguous `"N Locations"` re-checked against JD text |
| Title-only experience lies | JD enrichment for new candidates; stronger year regexes; 7-day JD cache |
| Alert volume | 48-hour posting window; exclude keywords; content-key dedup |
| First-run inbox flood | Warning at ≥50 new jobs; use `python run.py --seed` once |
| JD fetch latency | Only enrich *new* postings; SQLite JD cache (`data/jd_cache.db`) |
| LinkedIn blocks scrapers | Prefer ATS boards; LinkedIn is fallback only after repair |
| No public demo URL | Still needs you to deploy — see [DEPLOY.md](DEPLOY.md) |
| RAG explanations | Optional `OPENAI_API_KEY` + `requirements-ml.txt` |

## Stack

**Python** 3.9+ · FastAPI · SQLAlchemy · Alembic · Celery · Redis · sentence-transformers · pytest · ruff · mypy
**Java** 21 · Spring Boot 3.4 · Spring Data JPA · Spring Security · Flyway · Micrometer · Thymeleaf · JUnit 5 · Mockito · Testcontainers · Maven
**Infrastructure** PostgreSQL · Docker Compose · GitHub Actions

Deploying? See [DEPLOY.md](DEPLOY.md) for Render, Railway, and Docker Compose setups.

---

## License

MIT — see [LICENSE](LICENSE).

Built by [Achyuth Reddy Manku](https://github.com/achyuthmanku-hub).
