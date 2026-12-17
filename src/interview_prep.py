"""Interview Prep Agent (Level 4): job posting + profile -> prep pack.

When a match scores >= 85 the monitor recommends generating a prep pack
(``prep_recommended``). The pack is deterministic and template/rule-based:
skills are extracted with the existing ontology parser
(``src.nlp.jd_parser.extract_skills``), the match score is the existing
skill-overlap scorer from ``src.evaluation``, and questions are generated
from templates keyed to the extracted skills and role type. No API key
is required. An optional ``--llm`` enhancement only runs when
``OPENAI_API_KEY`` is set in the environment, is labelled as LLM output,
and falls back silently to the deterministic pack on any failure
(untested without a key).

Story prompts are prompts only — this module never invents candidate
achievements. Sample/demo data is synthetic.

Run:
    python scripts/interview_prep.py demo
    python scripts/interview_prep.py --job job.json --profile profile.json \
        --out prep.md --print
    python scripts/interview_prep.py --job job.txt --print
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from src.config import ROOT
from src.evaluation import skill_overlap_score
from src.nlp.jd_parser import extract_skills
from src.skill_gap import load_profile

DEFAULT_JOB = ROOT / "evaluation" / "sample_interview_job.json"
DEFAULT_PROFILE = ROOT / "evaluation" / "sample_profile.json"
PREP_THRESHOLD = 85.0

# skill -> (question, why likely, [what a good answer covers])
SKILL_QUESTIONS: dict[str, tuple[str, str, list[str]]] = {
    "sql": (
        "Write a query to find duplicate records / the second-highest value per group. How would you debug a slow query?",
        "SQL is the core screening skill for analyst roles; expect a live or take-home query.",
        [
            "Joins, GROUP BY/HAVING, window functions (ROW_NUMBER, RANK)",
            "Reading an execution plan; indexes and filtering early",
            "Validating row counts before and after joins",
        ],
    ),
    "python": (
        "How do you use Python in your analysis workflow? Walk through cleaning a messy dataset with pandas.",
        "Tests whether Python is real working skill or resume keyword.",
        [
            "pandas cleaning: types, missing values, duplicates",
            "Reproducible scripts/notebooks vs one-off manual steps",
            "Validation checks on outputs",
        ],
    ),
    "pandas": (
        "A CSV has inconsistent dates, duplicates and missing values. How do you clean and validate it in pandas?",
        "Data cleaning is where analyst time actually goes.",
        [
            "Parsing with errors='coerce', then inspecting failures",
            "Dedupe keys and why you chose them",
            "Assertions on shape, nulls and totals",
        ],
    ),
    "snowflake": (
        "How do you model data in Snowflake for self-service reporting? Star schema vs wide tables?",
        "Warehouse modelling drives dashboard performance and trust.",
        [
            "Fact/dimension design, grain of the fact table",
            "Clustering/partitioning and cost awareness",
            "Semantic layer / business definitions",
        ],
    ),
    "databricks": (
        "Describe a Databricks/PySpark pipeline you built: sources, transforms, scheduling, failure handling.",
        "Pipeline ownership is the data-engineering half of this role.",
        [
            "Bronze/silver/gold or staging layers",
            "Idempotent loads and late-arriving data",
            "Monitoring, retries and alerting on failure",
        ],
    ),
    "pyspark": (
        "When does PySpark beat pandas, and what Spark pitfalls have you hit (shuffle, skew, small files)?",
        "Separates tutorial knowledge from production experience.",
        [
            "Partitioning and avoiding unnecessary shuffles",
            "Broadcast joins for small dimensions",
            "Caching only when reused",
        ],
    ),
    "spark": (
        "Explain Spark's execution model and how you would tune a slow job.",
        "Common depth check for Spark roles.",
        [
            "DAG, stages, shuffle boundaries",
            "Skew, spill and executor sizing signals",
            "Measuring before tuning",
        ],
    ),
    "etl": (
        "How do you design an ETL/ELT pipeline that is safe to re-run?",
        "Idempotency is the difference between a script and a pipeline.",
        [
            "Natural keys / merge-upsert strategy",
            "Watermarks and incremental loads",
            "Reconciliation counts source vs target",
        ],
    ),
    "data-quality": (
        "How do you monitor data quality — metadata, lineage, validation rules — and what do you do when a check fails?",
        "Data quality/governance is explicit in this posting.",
        [
            "Checks: uniqueness, nulls, referential integrity, freshness, volume",
            "Quarantine vs fail-the-load trade-offs",
            "Lineage and business definitions for trust",
        ],
    ),
    "tableau": (
        "How do you design a dashboard executives actually use? Tell me about one you built.",
        "BI roles test communication, not just tool clicks.",
        [
            "Start from the decision, not the chart type",
            "KPI definitions agreed with stakeholders",
            "Performance: extracts, filters, aggregation",
        ],
    ),
    "powerbi": (
        "How do you model data and write measures in Power BI (star schema, DAX, row-level security)?",
        "Power BI depth check: modelling over visuals.",
        [
            "Star schema and relationship direction",
            "DAX measures vs calculated columns",
            "RLS and refresh strategy",
        ],
    ),
    "excel": (
        "Which Excel skills do you use weekly — pivot tables, XLOOKUP/VLOOKUP, formulas/models?",
        "Excel remains the stakeholder lingua franca in banking.",
        [
            "Pivot tables and structured references",
            "XLOOKUP error handling",
            "Checks that a model ties out",
        ],
    ),
    "statistics": (
        "How do you test a hypothesis with business data — significance, sample size, and explaining it to non-statisticians?",
        "Analyst roles test statistical judgement, not formulas.",
        [
            "Null/alternative and practical vs statistical significance",
            "Confounders and segmentation",
            "Plain-English recommendation with uncertainty",
        ],
    ),
    "ab-testing": (
        "Design an A/B test: hypothesis, primary metric, guardrails, duration, and how you would call the result.",
        "Experimentation is a core product-analytics skill.",
        [
            "Randomisation unit and power/sample size",
            "Guardrail metrics and novelty effects",
            "Decision rule agreed before launch",
        ],
    ),
    "aws": (
        "Which AWS services have you used for data work (S3, Glue, EMR/Athena) and how did data flow between them?",
        "Cloud data platform experience check.",
        ["S3 layout/partitioning", "Glue/EMR job design and cost", "IAM least-privilege basics"],
    ),
    "azure": (
        "Describe your Azure data stack experience (Data Factory, Synapse/Fabric, Databricks on Azure).",
        "Platform-specific experience check.",
        [
            "ADF pipelines/triggers vs code-first orchestration",
            "Synapse/Fabric modelling choices",
            "CI/CD for data pipelines",
        ],
    ),
    "rag": (
        "How does your RAG system work end to end, and how do you evaluate retrieval and answer quality?",
        "RAG evaluation is where most candidates are weakest.",
        [
            "Chunking, embeddings, retrieval, reranking",
            "Precision/recall or labelled eval set",
            "Hallucination checks and citations",
        ],
    ),
    "langgraph": (
        "Why LangGraph for your multi-agent system? How do agents hand off state, and what happens when one fails?",
        "Agent-framework depth check.",
        [
            "Typed state and explicit handoffs",
            "Conditional edges / stopping instead of hallucinating",
            "Tracing and failure recovery",
        ],
    ),
    "langchain": (
        "What have you built with LangChain, and where did you drop down to plain code instead?",
        "Tests judgement about framework vs hand-rolled code.",
        [
            "Chains/tools/retrievers actually used",
            "Debugging and observability",
            "When the abstraction hurt",
        ],
    ),
    "embeddings": (
        "How do you choose an embedding model and measure whether retrieval is good?",
        "Core retrieval-quality question.",
        [
            "Labelled query set and recall@k",
            "Chunk size/overlap trade-offs",
            "Cost/latency vs quality",
        ],
    ),
    "vector-db": (
        "Which vector database have you used, and how do you keep its index fresh and correct?",
        "Production RAG operations check.",
        [
            "Indexing and metadata filtering",
            "Re-embedding on document change",
            "Deleting stale vectors",
        ],
    ),
    "fastapi": (
        "How do you structure a FastAPI service — validation, auth, error handling, tests?",
        "API engineering check for AI Engineer roles.",
        ["Pydantic models and status codes", "Auth that fails closed", "TestClient/unit tests"],
    ),
    "docker": (
        "How do you containerise a data/AI service and keep images small and reproducible?",
        "Deployment basics check.",
        [
            "Pinned dependencies, multi-stage builds",
            "Env vars for secrets, never in image",
            "Health checks",
        ],
    ),
    "airflow": (
        "How do you design Airflow DAGs — scheduling, retries, backfills, and testing?",
        "Orchestration depth check; a common gap skill to prepare honestly.",
        [
            "Idempotent tasks and catchup/backfill behaviour",
            "Sensors vs schedule-based triggers",
            "Alerting on SLA misses",
        ],
    ),
    "dbt": (
        "How do you use dbt — models, tests, documentation, and environments?",
        "Analytics-engineering depth check; prepare honestly if it is a gap.",
        [
            "Staging/mart layering and ref() lineage",
            "Generic + singular tests",
            "Docs and exposures for stakeholders",
        ],
    ),
    "scikit-learn": (
        "Walk through a model you built: target, features, validation, metric choice, and limitations.",
        "Modelling judgement over algorithm names.",
        [
            "Train/test split without leakage",
            "Metric matched to business cost (e.g. AUC vs accuracy)",
            "Honest limitations and monitoring",
        ],
    ),
    "ml": (
        "How do you decide a problem needs ML versus a rule or a report?",
        "Tests problem-framing, not model trivia.",
        [
            "Baseline first",
            "Label quality and feedback loops",
            "Cost of false positives vs false negatives",
        ],
    ),
    "ai": (
        "Where have you applied AI/LLMs in a real workflow, and how did you keep outputs trustworthy?",
        "Separates demos from production AI.",
        ["Human-in-the-loop points", "Evaluation before rollout", "Cost/latency monitoring"],
    ),
    "git": (
        "How do you use Git in a team — branches, pull requests, code review?",
        "Collaboration basics check.",
        [
            "Small PRs with clear descriptions",
            "Reviewing data/SQL changes",
            "Resolving conflicts safely",
        ],
    ),
    "kafka": (
        "How does Kafka fit into a data pipeline — topics, partitions, consumer groups, exactly-once claims?",
        "Streaming depth check.",
        [
            "Partitioning and ordering guarantees",
            "Offset management and replay",
            "Schema evolution",
        ],
    ),
    "kubernetes": (
        "What have you deployed on Kubernetes, and how do you debug a crashing pod?",
        "Platform operations check.",
        [
            "Deployments, services, config/secrets",
            "Logs, describe, resource limits",
            "Rolling updates and rollbacks",
        ],
    ),
}

REVISION_TOPICS: dict[str, str] = {
    "sql": "window functions, CTEs, dedupe patterns, query-plan reading; practise 5 timed queries",
    "python": "pandas cleaning patterns, functions vs notebooks, basic testing",
    "snowflake": "star-schema modelling, clustering, semi-structured data, cost controls",
    "databricks": "Delta Lake basics, job scheduling, medallion architecture",
    "pyspark": "joins/shuffle, partitioning, skew handling",
    "data-quality": "validation rule types, lineage/metadata, quarantine patterns",
    "tableau": "dashboard design principles, LOD expressions, extract performance",
    "powerbi": "star schema, DAX measures, RLS, refresh options",
    "statistics": "hypothesis testing, confidence intervals, regression interpretation",
    "ab-testing": "power/sample size, guardrails, peeking pitfalls",
    "rag": "chunking, retrieval evaluation (recall@k, precision), reranking, citations",
    "langgraph": "state graphs, conditional edges, checkpointing, tracing",
    "langchain": "retrievers/tools, when to hand-roll, observability",
    "airflow": "DAG design, scheduling/backfill, retries, testing DAGs",
    "dbt": "model layering, tests, docs, snapshots, environments",
    "aws": "S3/Glue/Athena data flow, IAM basics, cost awareness",
    "azure": "Data Factory pipelines, Synapse/Fabric concepts, CI/CD",
    "fastapi": "Pydantic validation, auth, error handling, TestClient tests",
    "docker": "Dockerfile hygiene, compose services, health checks",
    "excel": "pivot tables, XLOOKUP, model checks",
    "etl": "incremental loads, merge/upsert, reconciliation",
    "embeddings": "embedding model choice, recall@k evaluation",
    "vector-db": "indexing, metadata filters, freshness/deletes",
    "scikit-learn": "leakage, validation strategy, metric choice",
}


@dataclass
class InterviewQuestion:
    category: str  # technical | role | case | behavioural
    question: str
    why_likely: str
    good_answer_covers: list[str] = field(default_factory=list)
    skill: str = ""


@dataclass
class PrepPack:
    title: str
    company: str
    role_type: str
    banking: bool
    match_score: float
    prep_recommended: bool
    required_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    questions: list[InterviewQuestion] = field(default_factory=list)
    story_prompts: list[str] = field(default_factory=list)
    revision_plan: dict[str, list[str]] = field(default_factory=dict)
    questions_to_ask: list[str] = field(default_factory=list)
    checklist: list[str] = field(default_factory=list)
    llm_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "company": self.company,
            "role_type": self.role_type,
            "banking": self.banking,
            "match_score": self.match_score,
            "prep_recommended": self.prep_recommended,
            "prep_threshold": PREP_THRESHOLD,
            "required_skills": self.required_skills,
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "questions": [vars(q) for q in self.questions],
            "story_prompts": self.story_prompts,
            "revision_plan": self.revision_plan,
            "questions_to_ask": self.questions_to_ask,
            "checklist": self.checklist,
            "llm_note": self.llm_note,
            "scorer": "skill-overlap (ontology-based, deterministic)",
        }


def detect_role_type(title: str, description: str, skills: list[str]) -> str:
    text = f"{title}\n{description}".lower()
    if any(
        k in text
        for k in ("ai engineer", "machine learning engineer", "ml engineer", "llm", "genai")
    ) or ({"rag", "langgraph", "langchain"} & set(skills) and "analyst" not in title.lower()):
        return "ai_engineer"
    if "data engineer" in text or "analytics engineer" in text:
        return "data_engineer"
    if any(
        k in text
        for k in ("data analyst", "business analyst", "analytics", "business intelligence")
    ):
        return "data_analyst"
    if "engineer" in title.lower() or "developer" in title.lower():
        return "software_engineer"
    return "general"


def _skill_question(skill: str, *, gap: bool) -> InterviewQuestion:
    if skill in SKILL_QUESTIONS:
        question, why, covers = SKILL_QUESTIONS[skill]
    else:
        question = (
            f"How have you used {skill} in your work, and what would you do differently next time?"
        )
        why = f"{skill} is named in the posting, so expect a depth check."
        covers = [
            "A concrete example with scale",
            "Trade-offs you considered",
            "How you validated the result",
        ]
    if gap:
        why += " This is a gap skill for your profile — answer honestly about adjacent experience and your learning plan; do not claim hands-on use you cannot demonstrate."
        covers = covers + ["Honest framing: adjacent experience + what you have studied/practised"]
    return InterviewQuestion(
        category="technical",
        question=question,
        why_likely=why,
        good_answer_covers=covers,
        skill=skill,
    )


def generate_questions(
    role_type: str, banking: bool, matched: list[str], missing: list[str]
) -> list[InterviewQuestion]:
    questions: list[InterviewQuestion] = []
    # Technical: top matched skills first (depth checks), then gap skills.
    for skill in matched[:6]:
        questions.append(_skill_question(skill, gap=False))
    for skill in missing[:2]:
        questions.append(_skill_question(skill, gap=True))

    if role_type == "data_analyst":
        questions.append(
            InterviewQuestion(
                category="role",
                question="A stakeholder says a KPI dropped 10% this week. Walk me through how you would investigate and communicate it.",
                why_likely="Core analyst scenario: decomposition, data checks, stakeholder communication.",
                good_answer_covers=[
                    "Check data freshness/quality first",
                    "Decompose by segment, channel, cohort",
                    "Quantify drivers, recommend action, agree monitoring",
                ],
            )
        )
        questions.append(
            InterviewQuestion(
                category="role",
                question="How do you turn a vague business request into metrics, a dashboard, and a decision?",
                why_likely="Tests requirements gathering and business partnership.",
                good_answer_covers=[
                    "Clarify the decision and audience",
                    "Define metrics with business definitions",
                    "Prototype, validate with stakeholder, iterate",
                ],
            )
        )
    elif role_type == "ai_engineer":
        questions.append(
            InterviewQuestion(
                category="role",
                question="Design an LLM feature for this team: architecture, evaluation, guardrails, cost and latency.",
                why_likely="System-design check for AI Engineer roles.",
                good_answer_covers=[
                    "Retrieval/model choice with reasons",
                    "Offline eval set + online monitoring",
                    "Guardrails, fallbacks, human review",
                    "Token cost and latency budget",
                ],
            )
        )
        questions.append(
            InterviewQuestion(
                category="role",
                question="Your AI feature's quality drops in production. How do you detect, diagnose and fix it?",
                why_likely="Production AI operations check.",
                good_answer_covers=[
                    "Quality metrics and alerting thresholds",
                    "Trace inspection: retrieval vs generation failure",
                    "Rollback / prompt / data fixes with re-evaluation",
                ],
            )
        )
    elif role_type == "data_engineer":
        questions.append(
            InterviewQuestion(
                category="role",
                question="Design a pipeline ingesting data from 5 source systems into a warehouse for 3 reporting teams.",
                why_likely="Core data-engineering design scenario.",
                good_answer_covers=[
                    "Staging, modelling, scheduling, idempotency",
                    "Data-quality gates and lineage",
                    "SLAs, monitoring and backfills",
                ],
            )
        )

    if banking or role_type == "data_analyst":
        questions.append(
            InterviewQuestion(
                category="case",
                question="Case: loss/default rate on a lending portfolio rises for two months. What do you check, how do you segment it, and what do you recommend?",
                why_likely="Banking/analyst case interviews test structured problem-solving with risk numbers.",
                good_answer_covers=[
                    "Clarify goal and definitions (default, loss, exposure)",
                    "Segment by vintage, channel, score band, delinquency bucket",
                    "Expected loss = PD x LGD x EAD framing",
                    "Recommendation with a test/monitoring plan and trade-offs",
                ],
            )
        )

    questions += [
        InterviewQuestion(
            category="behavioural",
            question="Tell me about a time you disagreed with a stakeholder about data or a metric definition. How did you resolve it?",
            why_likely="Stakeholder-management check; use STAR with a real example.",
            good_answer_covers=[
                "Situation and stakes",
                "How you used evidence, not opinion",
                "Agreed definition and outcome",
            ],
        ),
        InterviewQuestion(
            category="behavioural",
            question="Describe a project where the data was wrong or a pipeline broke. What did you do?",
            why_likely="Ownership and debugging under pressure.",
            good_answer_covers=[
                "How you detected it",
                "Blast-radius communication",
                "Fix plus prevention (checks/alerts)",
            ],
        ),
        InterviewQuestion(
            category="behavioural",
            question="Why this role and this company, and what would you do in your first 90 days?",
            why_likely="Motivation and ramp plan; connect your skills to this posting's top requirements.",
            good_answer_covers=[
                "Specific reasons tied to the posting",
                "30/60/90: learn, deliver small win, own a workstream",
                "How you would measure your own success",
            ],
        ),
    ]
    return questions


def build_prep_pack(
    job: dict[str, Any],
    profile: dict[str, Any],
    *,
    match_score: Optional[float] = None,
) -> PrepPack:
    title = str(job.get("title", "Role"))
    company = str(job.get("company", "Company"))
    description = str(job.get("description", ""))
    required = extract_skills(f"{title}\n{description}")
    profile_skills = {str(s).lower() for s in profile.get("skills", [])}
    # Order by interview importance, not alphabetically: core skills first.
    priority = [
        "sql",
        "python",
        "snowflake",
        "databricks",
        "pyspark",
        "spark",
        "etl",
        "data-quality",
        "tableau",
        "powerbi",
        "excel",
        "statistics",
        "rag",
        "langgraph",
        "langchain",
        "embeddings",
        "vector-db",
        "fastapi",
        "pandas",
        "scikit-learn",
        "aws",
        "azure",
        "docker",
        "airflow",
        "dbt",
        "ab-testing",
        "ml",
        "ai",
        "git",
    ]
    rank = {skill: i for i, skill in enumerate(priority)}
    required.sort(key=lambda s: (rank.get(s, len(priority)), s))
    matched = [s for s in required if s in profile_skills]
    missing = [s for s in required if s not in profile_skills]
    score = (
        round(float(match_score), 1)
        if match_score is not None
        else skill_overlap_score(profile, job)
    )
    role_type = detect_role_type(title, description, required)
    banking = bool(
        re.search(
            r"\b(bank|banking|lending|credit|loan|treasury|payments?)\b",
            f"{title} {company} {description}",
            re.I,
        )
    )
    questions = generate_questions(role_type, banking, matched, missing)

    story_prompts = [
        f"Prepare a STAR story about a time you used {skill} to deliver a measurable result — "
        "situation, task, action, result with numbers you can defend."
        for skill in matched[:5]
    ] or [
        "Prepare a STAR story about your most relevant project for this role, with numbers you can defend."
    ]

    revision_plan = {
        "day_1": (
            [
                f"Gap skill — {s}: {REVISION_TOPICS.get(s, 'core concepts, one hands-on exercise, honest adjacent-experience framing')}"
                for s in missing[:3]
            ]
            + [
                f"Deepen top required skill — {s}: {REVISION_TOPICS.get(s, 'core concepts and common interview questions')}"
                for s in matched[:3]
            ]
            + [
                "Re-read the job description; list every requirement and map one proof point to each."
            ]
        ),
        "day_2": [
            "Mock interview out loud: answer the technical + case questions in this pack, timed (2-3 minutes each).",
            "Rehearse your STAR stories; tighten each to under 2 minutes with numbers.",
            "Practise one hands-on exercise in the top required skill (timed query / small build).",
            "Prepare your 5 questions for the interviewer and your 90-day plan.",
            "Logistics check: link/location, resume copies, notebook, water, arrive/join early.",
        ],
    }

    questions_to_ask = [
        "What does success look like in this role in the first 6 months, and how is it measured?",
        "What are the team's biggest data/AI challenges right now?",
        "How is work prioritised, and who are the main stakeholders for this role?",
        "What does the team's stack and data platform look like day to day?",
        "What are the next steps in the process, and is there anything in my background you'd like me to expand on?",
    ]
    if banking:
        questions_to_ask[1] = (
            "Which portfolios/products would this role support, and what risk or reporting challenges matter most right now?"
        )

    checklist = [
        "Resume (printed/PDF) and this prep pack reviewed",
        "Top 3 STAR stories rehearsed out loud with numbers",
        "Gap skills: honest framing + learning plan ready",
        "Questions for the interviewer ready (above)",
        "Logistics confirmed: time zone, link/location, interviewer names if known",
        "Notebook and pen; water; quiet room / charged laptop for virtual rounds",
        "Thank-you email draft ready to send within 24 hours",
    ]

    return PrepPack(
        title=title,
        company=company,
        role_type=role_type,
        banking=banking,
        match_score=score,
        prep_recommended=score >= PREP_THRESHOLD,
        required_skills=required,
        matched_skills=matched,
        missing_skills=missing,
        questions=questions,
        story_prompts=story_prompts,
        revision_plan=revision_plan,
        questions_to_ask=questions_to_ask,
        checklist=checklist,
    )


def render_markdown(pack: PrepPack) -> str:
    lines = [
        f"# Interview Prep Pack — {pack.title} at {pack.company}",
        "",
        f"- **Match score:** {pack.match_score:.1f}/100 (skill-overlap scorer, deterministic)",
        f"- **Prep recommended (match >= {PREP_THRESHOLD:.0f}):** {'yes' if pack.prep_recommended else 'no — prep anyway if you applied'}",
        f"- **Role type:** {pack.role_type}"
        + (" · banking/finance context" if pack.banking else ""),
        "",
        "## 1. Role summary",
        "",
        f"- **Required skills extracted:** {', '.join(pack.required_skills) or 'none extracted'}",
        f"- **Matched:** {', '.join(pack.matched_skills) or 'none'}",
        f"- **Missing / gap:** {', '.join(pack.missing_skills) or 'none'}",
        "",
        "## 2. Likely interview questions",
        "",
    ]
    for i, q in enumerate(pack.questions, 1):
        label = f"[{q.category}" + (f" · {q.skill}" if q.skill else "") + "]"
        lines += [
            f"### Q{i}. {label} {q.question}",
            "",
            f"*Why likely:* {q.why_likely}",
            "",
            "*A good answer covers:*",
        ]
        lines += [f"- {item}" for item in q.good_answer_covers]
        lines.append("")
    lines += ["## 3. Experience story prompts (STAR — fill with your real examples)", ""]
    lines += [f"- {prompt}" for prompt in pack.story_prompts]
    lines += ["", "## 4. Two-day revision plan", "", "### Day 1 — gaps and top skills", ""]
    lines += [f"- {item}" for item in pack.revision_plan["day_1"]]
    lines += ["", "### Day 2 — mock and polish", ""]
    lines += [f"- {item}" for item in pack.revision_plan["day_2"]]
    lines += ["", "## 5. Questions to ask the interviewer", ""]
    lines += [f"{i}. {q}" for i, q in enumerate(pack.questions_to_ask, 1)]
    lines += ["", "## 6. Interview-day checklist", ""]
    lines += [f"- [ ] {item}" for item in pack.checklist]
    if pack.llm_note:
        lines += ["", f"_{pack.llm_note}_"]
    lines += [
        "",
        "_Generated deterministically from the posting + profile skills "
        "(ontology extraction, template questions). Story prompts are prompts "
        "only — fill them with real, defensible examples; do not invent achievements._",
        "",
    ]
    return "\n".join(lines)


def load_job(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if isinstance(data, dict) and "jobs" in data:
            return dict(data["jobs"][0])
        return dict(data)
    # Plain text: optional "Title:" / "Company:" header lines, rest is description.
    title, company = "", ""
    body: list[str] = []
    for line in text.splitlines():
        match = re.match(r"\s*(title|company)\s*:\s*(.+)", line, re.I)
        if match and not body:
            if match.group(1).lower() == "title":
                title = match.group(2).strip()
            else:
                company = match.group(2).strip()
        else:
            body.append(line)
    return {
        "title": title or path.stem,
        "company": company or "Company",
        "description": "\n".join(body).strip(),
    }


def maybe_llm_enhance(pack: PrepPack) -> PrepPack:
    """Optional LLM note; only with OPENAI_API_KEY, labelled, silent fallback."""
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        pack.llm_note = "LLM enhancement not run (no OPENAI_API_KEY); deterministic pack only."
        return pack
    try:
        payload = json.dumps(
            {
                "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            "In 3 bullet points, suggest extra interview prep focus for a "
                            f"{pack.title} role at {pack.company}. Required skills: "
                            f"{', '.join(pack.required_skills)}. Gap skills: "
                            f"{', '.join(pack.missing_skills) or 'none'}."
                        ),
                    }
                ],
                "max_tokens": 300,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
        suggestion = data["choices"][0]["message"]["content"].strip()
        pack.llm_note = f"LLM enhancement (optional, verify before use): {suggestion}"
    except Exception:
        pack.llm_note = "LLM enhancement attempted but unavailable; deterministic pack only."
    return pack


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Interview Prep Agent (Level 4)")
    parser.add_argument(
        "command",
        nargs="?",
        choices=["demo"],
        default=None,
        help="'demo' uses the synthetic sample job + profile",
    )
    parser.add_argument("--job", type=Path, default=None, help="Job posting .json or .txt")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument(
        "--match-score",
        type=float,
        default=None,
        help="Override match score (default: skill-overlap scorer)",
    )
    parser.add_argument("--out", type=Path, default=None, help="Write prep pack markdown here")
    parser.add_argument("--print", action="store_true", dest="print_pack")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of markdown")
    parser.add_argument(
        "--llm",
        action="store_true",
        help="Optional LLM enhancement (needs OPENAI_API_KEY; labelled)",
    )
    args = parser.parse_args(argv)

    job_path = DEFAULT_JOB if args.command == "demo" or args.job is None else args.job
    pack = build_prep_pack(
        load_job(job_path), load_profile(args.profile), match_score=args.match_score
    )
    if args.llm:
        pack = maybe_llm_enhance(pack)
    markdown = render_markdown(pack)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(markdown, encoding="utf-8")
        print(f"Wrote prep pack to {args.out}")
    if args.json:
        print(json.dumps(pack.to_dict(), indent=2))
    elif args.print_pack or not args.out:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
