# Application Tracker — sample output

Fictional sample data (`evaluation/sample_applications.json`, 12 applications,
fixed sample "today" 2026-12-17 so the numbers below are deterministic).
Your real tracker data lives in `data/applications.json` (gitignored).

```bash
python scripts/application_tracker.py demo
```

## Sample stats

| Metric | Sample value |
|---|---:|
| Total applications | 12 |
| Saved / Applied / Interview / Offer / Rejected | 2 / 4 / 3 / 1 / 2 |
| Actually applied (denominator) | 10 |
| Response rate | 50% |
| Interview rate | 50% |
| Offer rate | 10% |
| Follow-ups due | 3 |
| Avg days waiting (follow-up due) | 11.7 |

Definitions: denominator = applications with an `applied_date`.
Response/interview rate = share of applied that ever reached interview or
offer (stage history is tracked, so rejected-after-interview counts; an
offer implies an interview). Rejections are not counted as responses,
because stage alone cannot distinguish a reply from silence.
Offer rate = currently at offer / applied.

## Follow-up rule

An application in `applied` is follow-up due when its explicit
`follow_up_date` is today/past, or when 7+ days have passed since the
later of `applied_date` and the last stage update. In the sample, the
applications from 2026-12-01, 2026-12-05 and 2026-12-10 are due
(16, 12 and 7 days); the 2026-12-15 one is not yet.

## Sample follow-up draft

Template-based and deterministic — no LLM or API key needed.

> Subject: Following up — Senior Data Analyst application
>
> Hello Sample Bank hiring team,
>
> I applied for the Senior Data Analyst role on 2026-12-01 (16 days ago)
> and wanted to follow up on my application. The role was a strong match
> for my background (match score 91/100 in my tracker). I remain very
> interested in the opportunity and would welcome the chance to discuss
> how my experience could contribute to your team.
>
> Please let me know if any additional information would be helpful.
> Thank you for your time and consideration.
>
> Best regards

## Commands

```bash
python scripts/application_tracker.py add --company "Sample Bank" \
    --title "Senior Data Analyst" --stage applied --match-score 87
python scripts/application_tracker.py list
python scripts/application_tracker.py update <id> --stage interview
python scripts/application_tracker.py stats
python scripts/application_tracker.py follow-ups
python scripts/application_tracker.py draft <id>
```

API (authenticated, personal data): `GET/POST /api/tracker/applications`,
`PATCH /api/tracker/applications/{id}`, `GET /api/tracker/stats`,
`GET /api/tracker/follow-ups`, `GET /api/tracker/applications/{id}/draft`.

Limitations: single-user local JSON store (not the Postgres multi-user
path), stage transitions are a simple validated pipeline, drafts are
templates you should personalise before sending, and nothing is emailed
automatically.
