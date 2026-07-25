# alert-service

Spring Boot service that owns **deduplicated job alert delivery** for the Job Opening Monitor pipeline.

## Why this is a separate service

The Python pipeline rescans ~537 company boards every day and is stateless between runs. It re-derives the same postings each time, and a retried or partially failed run can resubmit postings it has already emailed. Answering *"has this person already seen this job?"* needs durable state and a uniqueness guarantee, not process memory.

This service is that boundary. It holds a `delivered_alerts` table with a unique constraint on `(recipient, job_key)`, so submitting the same batch twice results in one email.

```
Python pipeline  ──POST /api/v1/alerts──▶  alert-service  ──▶  SMTP
 (scrape/filter)                            (dedupe, record)
```

## Design notes

- **Delivery is recorded only after the transport accepts the message.** Recording first would mean an SMTP outage permanently suppresses postings that were never sent.
- **Deduplication is one query per batch,** not per posting: `findDeliveredJobKeys` projects to keys with a single `IN` clause.
- **Batches are deduplicated internally too,** since the caller may include the same posting twice from two sources.
- **Flyway owns the schema** (`src/main/resources/db/migration`); Hibernate runs in `validate` mode. `DATABASE_URL` in Heroku/Render form (`postgresql://user:pass@host/db`) is normalized to JDBC automatically.
- **Spring Security fails closed.** Every `/api` request needs the `X-API-Key` header matching `ALERT_API_KEY`; the comparison is constant-time and a missing key rejects everything rather than opening the endpoint.
- **`Clock` is injected** so retention logic is testable without sleeping.
- **Errors return RFC 7807 problem details** with generic text; specifics go to the log rather than the client.
- **Micrometer counters** `alerts.postings.sent` / `alerts.postings.suppressed` plus HTTP and JVM metrics at `GET /actuator/prometheus`.

## API

All `/api` endpoints require `X-API-Key` (401 otherwise):

```bash
curl -X POST http://localhost:8081/api/v1/alerts \
  -H "X-API-Key: $ALERT_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{
        "recipient": "dev@example.com",
        "jobs": [{
          "jobKey": "greenhouse:stripe:12345",
          "company": "Stripe",
          "title": "Backend Engineer",
          "url": "https://boards.greenhouse.io/stripe/jobs/12345",
          "location": "Austin, TX",
          "source": "greenhouse"
        }],
        "dryRun": false
      }'
```

```json
{ "received": 1, "sent": 1, "suppressed": 0, "dryRun": false, "suppressedJobKeys": [] }
```

`201 Created` when an email went out, `200 OK` when everything was suppressed, `400` on validation failure, `502` when the transport fails.

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/alerts` | Dispatch a batch, suppressing already-delivered postings |
| `POST /api/v1/alerts/purge` | Drop delivery records past the retention window |
| `GET /actuator/health` | Liveness probe (unauthenticated) |
| `GET /actuator/prometheus` | Metrics scrape endpoint (unauthenticated) |

## Running

```bash
./mvnw spring-boot:run          # needs Postgres on localhost:5432
./mvnw verify                   # build + tests
docker build -t alert-service . # multi-stage, runs as non-root
```

Configuration is environment-driven: `DATABASE_URL`, `DATABASE_USER`, `DATABASE_PASSWORD`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_FROM`, `ALERT_RETENTION_DAYS`, `ALERT_API_KEY`.

## Tests

30 tests across five layers:

| Suite | Covers |
|---|---|
| `AlertDispatchServiceTest` | Dedupe across runs and within a batch, dry run, case-insensitive recipients, no-record-on-failure, metrics |
| `AlertControllerTest` | Status codes, API-key auth (401s), Bean Validation rejections, error mapping (`@WebMvcTest` + MockMvc) |
| `DeliveredAlertRepositoryTest` | Uniqueness constraint, per-recipient isolation, retention purge (`@DataJpaTest` + H2) |
| `PostgresMigrationIntegrationTest` | Flyway migrations, constraints, and indexes on real Postgres 16 (Testcontainers; skipped without Docker) |
| `AlertServiceApplicationTests` + `DatabaseUrlEnvironmentPostProcessorTest` | Context loads, configuration binds, managed-Postgres URL normalization |

## Stack

Java 21 · Spring Boot 3.4 · Spring Web · Spring Data JPA · Spring Security · Flyway · Bean Validation · Thymeleaf · Actuator · Micrometer/Prometheus · JUnit 5 · Mockito · AssertJ · Testcontainers · H2 · Maven · Docker
