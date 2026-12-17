# Matching evaluation — labelled sample set

Dataset: **50 synthetic postings** (25 good-fit / 25 bad-fit) labelled for the generic sample profile in `evaluation/sample_profile.json`. Companies are fictional; labels are by role/skill fit, assigned when the sample was authored.

Scorers are the deterministic, no-API-key paths. The full RAG matcher (sentence-transformer embeddings + optional LLM) is not measured here — it needs the ML extras and a database. Treat this as a regression harness for ranking quality, not a production accuracy claim.

| Scorer | Precision@5 | Precision@10 | Precision@20 | Recall@20 |
|---|---:|---:|---:|---:|
| local-keyword (existing) | 1.00 | 1.00 | 1.00 | 0.80 |
| skill-overlap (new) | 1.00 | 1.00 | 0.90 | 0.72 |

## local-keyword (existing)

Top 10 ranked:

| Rank | Score | Label | Title | Company |
|---:|---:|---|---|---|
| 1 | 87.5 | good_fit | Data Engineer | Sample Cloud |
| 2 | 85.9 | good_fit | Senior Data Analyst | Sample Bank |
| 3 | 84.3 | good_fit | Senior Data Analyst, Commercial Banking | Sample Bank |
| 4 | 81.2 | good_fit | Senior Data Analyst, Risk | Example Bank |
| 5 | 81.2 | good_fit | Data Quality Analyst | Example Bank |
| 6 | 80.1 | good_fit | Cloud Data Analyst | Example Energy |
| 7 | 78.6 | good_fit | Data Analyst | Example Health |
| 8 | 77.7 | good_fit | Senior Data Analyst, Fraud | Sample Payments |
| 9 | 74.4 | good_fit | Business Intelligence Analyst | Example Insurance |
| 10 | 67.2 | good_fit | AI Engineer | Demo AI Labs |

Failures in the top 20 (bad-fit ranked too high):

- None.

Good fits missed below rank 20:

- Analytics Manager @ Demo Retail — score 43.8, label good_fit
- Machine Learning Engineer, Applied @ Sample AI — score 41.5, label good_fit
- Data Analyst, Operations @ Sample Manufacturing — score 35.4, label good_fit
- AI Engineer, GenAI @ Demo Fintech — score 25.0, label good_fit
- Data Scientist, Product Analytics @ Sample SaaS — score 17.8, label good_fit

## skill-overlap (new)

Top 10 ranked:

| Rank | Score | Label | Title | Company |
|---:|---:|---|---|---|
| 1 | 100.0 | good_fit | Senior Data Analyst | Sample Bank |
| 2 | 100.0 | good_fit | Data Analyst | Example Health |
| 3 | 100.0 | good_fit | Senior Data Analyst, Risk | Example Bank |
| 4 | 100.0 | good_fit | Data Engineer | Sample Cloud |
| 5 | 100.0 | good_fit | Business Intelligence Analyst | Example Insurance |
| 6 | 100.0 | good_fit | Machine Learning Engineer, Applied | Sample AI |
| 7 | 100.0 | good_fit | Senior Data Analyst, Commercial Banking | Sample Bank |
| 8 | 100.0 | good_fit | AI Engineer, Agents | Demo Automation |
| 9 | 100.0 | good_fit | ETL Developer | Example Logistics |
| 10 | 100.0 | good_fit | Analytics Manager | Demo Retail |

Failures in the top 20 (bad-fit ranked too high):

- BI Report Developer (SSRS) @ Example Enterprise — score 82.0, label bad_fit
- Data Governance Manager @ Demo Bank — score 82.0, label bad_fit

Good fits missed below rank 20:

- AI Solutions Engineer @ Demo Consulting — score 76.7, label good_fit
- Data Scientist, Product Analytics @ Sample SaaS — score 76.0, label good_fit
- Senior Analytics Engineer @ Sample SaaS — score 70.7, label good_fit
- Data Platform Analyst @ Example Fintech — score 70.7, label good_fit
- AI Engineer, GenAI @ Demo Fintech — score 41.0, label good_fit
- Data Analyst, Marketing @ Sample Media — score 0.0, label good_fit
- Data Analyst, Operations @ Sample Manufacturing — score 0.0, label good_fit

## Limitations

- Synthetic postings and labels; real ATS descriptions are longer and noisier.
- The sample set is vocabulary-separable, so the keyword scorer saturates;
  sparse good-fit descriptions with no ontology skills score 0 on skill-overlap.
- The skill-overlap scorer only sees skills in `data/skills_ontology.yaml`.
- Scores are ranking signals, not calibrated probabilities.

Reproduce: `python scripts/evaluate_matching.py`
