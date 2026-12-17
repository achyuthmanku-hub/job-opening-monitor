# Market Intelligence — weekly-style report

Corpus: **120 postings** (sample corpus — fictional postings/salaries, not real market data). Periods: 2026-10, 2026-11.

## Headline insights (computed from this corpus)

- Top skill: **python** in 90.0% of postings (108/120).
- Fastest-rising skill: **airflow** 13.3% → 38.3% (+25.0 pp, 2026-10 → 2026-11).
- Highest median salary by role: **AI Engineer** $158,946 (n=18 postings with salary).
- Highest median salary by location: **New York, NY** $142,930 (n=8).
- Most postings: **Sample Bank** with 27 (22.5% of corpus).
- Remote share: **26.7%** of postings.

## Skill demand

| Skill | Postings | Demand |
|---|---:|---:|
| python | 108 | 90.0% |
| sql | 96 | 80.0% |
| excel | 56 | 46.7% |
| tableau | 54 | 45.0% |
| data-quality | 53 | 44.2% |
| statistics | 51 | 42.5% |
| pandas | 49 | 40.8% |
| dbt | 46 | 38.3% |
| rag | 42 | 35.0% |
| snowflake | 42 | 35.0% |
| langgraph | 37 | 30.8% |
| airflow | 31 | 25.8% |
| aws | 28 | 23.3% |
| powerbi | 27 | 22.5% |
| ai | 24 | 20.0% |

## Skill trend (earliest vs latest period)

| Skill | From | To | Change |
|---|---:|---:|---:|
| airflow | 13.3% | 38.3% | +25.0 pp |
| langgraph | 18.3% | 43.3% | +25.0 pp |
| tableau | 51.7% | 38.3% | -13.4 pp |
| pandas | 46.7% | 35.0% | -11.7 pp |
| dbt | 33.3% | 43.3% | +10.0 pp |
| excel | 51.7% | 41.7% | -10.0 pp |
| rag | 30.0% | 40.0% | +10.0 pp |
| fastapi | 10.0% | 16.7% | +6.7 pp |
| ai | 16.7% | 23.3% | +6.6 pp |
| snowflake | 31.7% | 38.3% | +6.6 pp |
| sql | 83.3% | 76.7% | -6.6 pp |
| data-quality | 46.7% | 41.7% | -5.0 pp |

## Salary intelligence (range midpoints, postings with salary only)

Overall median: **$127,664** (n=86).

| Role | Median | n |
|---|---:|---:|
| AI Engineer | $158,946 | 18 |
| Data Engineer | $143,221 | 12 |
| Senior Data Analyst | $130,981 | 25 |
| Data Analyst | $104,861 | 24 |
| BI Analyst | $101,861 | 7 |

| Location | Median | n |
|---|---:|---:|
| New York, NY | $142,930 | 8 |
| Remote (US) | $134,421 | 20 |
| McLean, VA | $131,282 | 20 |
| Bentonville, AR | $126,944 | 9 |
| Chicago, IL | $124,801 | 14 |
| Richmond, VA | $111,080 | 15 |

Medians with n < 3 are anecdotes, not signals — n is always shown.

## Hiring velocity

| Company | Postings | Share |
|---|---:|---:|
| Sample Bank | 27 | 22.5% |
| Demo Cloud | 16 | 13.3% |
| Example Health | 13 | 10.8% |
| Sample Retail | 11 | 9.2% |
| Example Insurance | 11 | 9.2% |
| Demo Fintech | 10 | 8.3% |
| Demo Marketplace | 9 | 7.5% |
| Example Pharma | 7 | 5.8% |
| Example Energy | 5 | 4.2% |
| Sample Logistics | 5 | 4.2% |

| Period | Postings |
|---|---:|
| 2026-10 | 60 |
| 2026-11 | 60 |

## Role demand

| Role | Postings | Share |
|---|---:|---:|
| Data Analyst | 34 | 28.3% |
| Senior Data Analyst | 31 | 25.8% |
| AI Engineer | 24 | 20.0% |
| Data Engineer | 19 | 15.8% |
| BI Analyst | 12 | 10.0% |

## Method & limitations

- Skills via ontology extraction (`data/skills_ontology.yaml`), same as Skill Gap Coach.
- Salary = midpoint of the posted range; only postings with a salary count, n always shown.
- Trend compares earliest vs latest month in the corpus and is withheld when a period has < 20 postings.
- The bundled corpus is synthetic sample data: trends/medians demonstrate the method, they are not real market statistics. Real signals need time-series exports from live scans.
