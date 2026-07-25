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
- **`Clock` is injected** so retention logic is testable without sleeping.
- **Errors return RFC 7807 problem details** with generic text; specifics go to the log rather than the client.

## API

```bash
curl -X POST http://localhost:8081/api/v1/alerts \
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
| `GET /actuator/health` | Liveness probe |

## Running

```bash
./mvnw spring-boot:run          # needs Postgres on localhost:5432
./mvnw verify                   # build + tests
docker build -t alert-service . # multi-stage, runs as non-root
```

Configuration is environment-driven: `DATABASE_URL`, `DATABASE_USER`, `DATABASE_PASSWORD`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_FROM`, `ALERT_RETENTION_DAYS`.

## Tests

19 tests across four layers:

| Suite | Covers |
|---|---|
| `AlertDispatchServiceTest` | Dedupe across runs and within a batch, dry run, case-insensitive recipients, no-record-on-failure |
| `AlertControllerTest` | Status codes, Bean Validation rejections, error mapping (`@WebMvcTest` + MockMvc) |
| `DeliveredAlertRepositoryTest` | Uniqueness constraint, per-recipient isolation, retention purge (`@DataJpaTest` + H2) |
| `AlertServiceApplicationTests` | Context loads and configuration binds |

## Stack

Java 21 · Spring Boot 3.4 · Spring Web · Spring Data JPA · Bean Validation · Thymeleaf · Actuator · JUnit 5 · Mockito · AssertJ · H2 · Maven · Docker
