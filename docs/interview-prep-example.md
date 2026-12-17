# Interview Prep Pack — Senior Data Analyst, Commercial Banking at Sample Bank

- **Match score:** 91.2/100 (skill-overlap scorer, deterministic)
- **Prep recommended (match >= 85):** yes
- **Role type:** data_analyst · banking/finance context

## 1. Role summary

- **Required skills extracted:** sql, python, snowflake, databricks, pyspark, etl, data-quality, tableau, powerbi, excel, statistics, pandas, aws, azure, airflow, dbt
- **Matched:** sql, python, snowflake, databricks, pyspark, etl, data-quality, tableau, powerbi, excel, statistics, pandas, aws, azure
- **Missing / gap:** airflow, dbt

## 2. Likely interview questions

### Q1. [technical · sql] Write a query to find duplicate records / the second-highest value per group. How would you debug a slow query?

*Why likely:* SQL is the core screening skill for analyst roles; expect a live or take-home query.

*A good answer covers:*
- Joins, GROUP BY/HAVING, window functions (ROW_NUMBER, RANK)
- Reading an execution plan; indexes and filtering early
- Validating row counts before and after joins

### Q2. [technical · python] How do you use Python in your analysis workflow? Walk through cleaning a messy dataset with pandas.

*Why likely:* Tests whether Python is real working skill or resume keyword.

*A good answer covers:*
- pandas cleaning: types, missing values, duplicates
- Reproducible scripts/notebooks vs one-off manual steps
- Validation checks on outputs

### Q3. [technical · snowflake] How do you model data in Snowflake for self-service reporting? Star schema vs wide tables?

*Why likely:* Warehouse modelling drives dashboard performance and trust.

*A good answer covers:*
- Fact/dimension design, grain of the fact table
- Clustering/partitioning and cost awareness
- Semantic layer / business definitions

### Q4. [technical · databricks] Describe a Databricks/PySpark pipeline you built: sources, transforms, scheduling, failure handling.

*Why likely:* Pipeline ownership is the data-engineering half of this role.

*A good answer covers:*
- Bronze/silver/gold or staging layers
- Idempotent loads and late-arriving data
- Monitoring, retries and alerting on failure

### Q5. [technical · pyspark] When does PySpark beat pandas, and what Spark pitfalls have you hit (shuffle, skew, small files)?

*Why likely:* Separates tutorial knowledge from production experience.

*A good answer covers:*
- Partitioning and avoiding unnecessary shuffles
- Broadcast joins for small dimensions
- Caching only when reused

### Q6. [technical · etl] How do you design an ETL/ELT pipeline that is safe to re-run?

*Why likely:* Idempotency is the difference between a script and a pipeline.

*A good answer covers:*
- Natural keys / merge-upsert strategy
- Watermarks and incremental loads
- Reconciliation counts source vs target

### Q7. [technical · airflow] How do you design Airflow DAGs — scheduling, retries, backfills, and testing?

*Why likely:* Orchestration depth check; a common gap skill to prepare honestly. This is a gap skill for your profile — answer honestly about adjacent experience and your learning plan; do not claim hands-on use you cannot demonstrate.

*A good answer covers:*
- Idempotent tasks and catchup/backfill behaviour
- Sensors vs schedule-based triggers
- Alerting on SLA misses
- Honest framing: adjacent experience + what you have studied/practised

### Q8. [technical · dbt] How do you use dbt — models, tests, documentation, and environments?

*Why likely:* Analytics-engineering depth check; prepare honestly if it is a gap. This is a gap skill for your profile — answer honestly about adjacent experience and your learning plan; do not claim hands-on use you cannot demonstrate.

*A good answer covers:*
- Staging/mart layering and ref() lineage
- Generic + singular tests
- Docs and exposures for stakeholders
- Honest framing: adjacent experience + what you have studied/practised

### Q9. [role] A stakeholder says a KPI dropped 10% this week. Walk me through how you would investigate and communicate it.

*Why likely:* Core analyst scenario: decomposition, data checks, stakeholder communication.

*A good answer covers:*
- Check data freshness/quality first
- Decompose by segment, channel, cohort
- Quantify drivers, recommend action, agree monitoring

### Q10. [role] How do you turn a vague business request into metrics, a dashboard, and a decision?

*Why likely:* Tests requirements gathering and business partnership.

*A good answer covers:*
- Clarify the decision and audience
- Define metrics with business definitions
- Prototype, validate with stakeholder, iterate

### Q11. [case] Case: loss/default rate on a lending portfolio rises for two months. What do you check, how do you segment it, and what do you recommend?

*Why likely:* Banking/analyst case interviews test structured problem-solving with risk numbers.

*A good answer covers:*
- Clarify goal and definitions (default, loss, exposure)
- Segment by vintage, channel, score band, delinquency bucket
- Expected loss = PD x LGD x EAD framing
- Recommendation with a test/monitoring plan and trade-offs

### Q12. [behavioural] Tell me about a time you disagreed with a stakeholder about data or a metric definition. How did you resolve it?

*Why likely:* Stakeholder-management check; use STAR with a real example.

*A good answer covers:*
- Situation and stakes
- How you used evidence, not opinion
- Agreed definition and outcome

### Q13. [behavioural] Describe a project where the data was wrong or a pipeline broke. What did you do?

*Why likely:* Ownership and debugging under pressure.

*A good answer covers:*
- How you detected it
- Blast-radius communication
- Fix plus prevention (checks/alerts)

### Q14. [behavioural] Why this role and this company, and what would you do in your first 90 days?

*Why likely:* Motivation and ramp plan; connect your skills to this posting's top requirements.

*A good answer covers:*
- Specific reasons tied to the posting
- 30/60/90: learn, deliver small win, own a workstream
- How you would measure your own success

## 3. Experience story prompts (STAR — fill with your real examples)

- Prepare a STAR story about a time you used sql to deliver a measurable result — situation, task, action, result with numbers you can defend.
- Prepare a STAR story about a time you used python to deliver a measurable result — situation, task, action, result with numbers you can defend.
- Prepare a STAR story about a time you used snowflake to deliver a measurable result — situation, task, action, result with numbers you can defend.
- Prepare a STAR story about a time you used databricks to deliver a measurable result — situation, task, action, result with numbers you can defend.
- Prepare a STAR story about a time you used pyspark to deliver a measurable result — situation, task, action, result with numbers you can defend.

## 4. Two-day revision plan

### Day 1 — gaps and top skills

- Gap skill — airflow: DAG design, scheduling/backfill, retries, testing DAGs
- Gap skill — dbt: model layering, tests, docs, snapshots, environments
- Deepen top required skill — sql: window functions, CTEs, dedupe patterns, query-plan reading; practise 5 timed queries
- Deepen top required skill — python: pandas cleaning patterns, functions vs notebooks, basic testing
- Deepen top required skill — snowflake: star-schema modelling, clustering, semi-structured data, cost controls
- Re-read the job description; list every requirement and map one proof point to each.

### Day 2 — mock and polish

- Mock interview out loud: answer the technical + case questions in this pack, timed (2-3 minutes each).
- Rehearse your STAR stories; tighten each to under 2 minutes with numbers.
- Practise one hands-on exercise in the top required skill (timed query / small build).
- Prepare your 5 questions for the interviewer and your 90-day plan.
- Logistics check: link/location, resume copies, notebook, water, arrive/join early.

## 5. Questions to ask the interviewer

1. What does success look like in this role in the first 6 months, and how is it measured?
2. Which portfolios/products would this role support, and what risk or reporting challenges matter most right now?
3. How is work prioritised, and who are the main stakeholders for this role?
4. What does the team's stack and data platform look like day to day?
5. What are the next steps in the process, and is there anything in my background you'd like me to expand on?

## 6. Interview-day checklist

- [ ] Resume (printed/PDF) and this prep pack reviewed
- [ ] Top 3 STAR stories rehearsed out loud with numbers
- [ ] Gap skills: honest framing + learning plan ready
- [ ] Questions for the interviewer ready (above)
- [ ] Logistics confirmed: time zone, link/location, interviewer names if known
- [ ] Notebook and pen; water; quiet room / charged laptop for virtual rounds
- [ ] Thank-you email draft ready to send within 24 hours

_Generated deterministically from the posting + profile skills (ontology extraction, template questions). Story prompts are prompts only — fill them with real, defensible examples; do not invent achievements._
