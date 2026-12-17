"""Tests for evaluation harness, Skill Gap Coach, feedback loop, demo dashboard."""

import json

from src.demo_dashboard import build_demo_data, render_html
from src.evaluation import evaluate, run_all, skill_overlap_score
from src.feedback import FeedbackEntry, FeedbackStore, rerank
from src.nlp.jd_parser import extract_skills
from src.skill_gap import analyze_skill_gap


def test_extract_skills_word_boundaries():
    # Short aliases must not fire inside unrelated words.
    assert extract_skills("Available storage, going forward") == []
    skills = extract_skills("RAG with LangGraph, Power BI and data quality in Snowflake")
    assert skills == ["data-quality", "langgraph", "powerbi", "rag", "snowflake"]


def test_evaluation_sample_set_metrics():
    results = {result.scorer: result for result in run_all()}
    local = results["local-keyword (existing)"]
    skill = results["skill-overlap (new)"]
    assert local.total == 50 and local.good_fit_total == 25
    # Measured on the synthetic labelled set (see docs/evaluation.md).
    assert local.precision_at[20] == 1.0
    assert skill.precision_at[20] == 0.9
    assert skill.recall_at_20 == 0.72
    # Near-miss failures are surfaced, not hidden.
    assert skill.false_positives_top20
    assert skill.missed_good_fits


def test_skill_overlap_score_blends_ratio_and_depth():
    profile = {"skills": ["sql", "python", "snowflake", "tableau", "excel"]}
    rich = {"title": "Data Analyst", "description": "SQL Python Snowflake Tableau Excel dbt"}
    thin = {"title": "Analyst", "description": "SQL reporting"}
    assert skill_overlap_score(profile, rich) > skill_overlap_score(profile, thin)
    assert skill_overlap_score(profile, {"title": "Chef", "description": "Cooking"}) == 0.0


def test_evaluate_precision_recall_math():
    jobs = [
        {"id": "1", "title": "A", "company": "X", "description": "", "label": "good_fit"},
        {"id": "2", "title": "B", "company": "Y", "description": "", "label": "bad_fit"},
    ]
    result = evaluate(jobs, {}, "toy", lambda profile, job: 10.0 if job["id"] == "1" else 1.0)
    assert result.precision_at[5] == 0.5
    assert result.recall_at_20 == 1.0


def test_skill_gap_ranked_gaps_and_strengths():
    jobs = [
        {"title": "Data Analyst", "description": "SQL Python dbt Snowflake"},
        {"title": "Analytics Engineer", "description": "SQL dbt Airflow"},
        {"title": "AI Engineer", "description": "Python LangGraph RAG dbt"},
    ]
    report = analyze_skill_gap(jobs, ["python", "sql"])
    assert report.corpus_size == 3
    assert report.gaps[0].skill == "dbt"
    assert report.gaps[0].demand_pct == 100.0
    assert {row.skill for row in report.strengths} == {"python", "sql"}
    filtered = analyze_skill_gap(jobs, ["python"], title_contains="analyst")
    assert filtered.corpus_size == 1


def test_feedback_store_round_trip(tmp_path):
    store = FeedbackStore(tmp_path / "feedback.json")
    store.add(FeedbackEntry("j1", "Sample Bank", "Data Analyst", ["SQL"], 1))
    loaded = store.load()
    assert len(loaded) == 1
    assert loaded[0].skills == ["sql"]
    assert json.loads((tmp_path / "feedback.json").read_text())[0]["vote"] == 1


def test_feedback_rerank_moves_voted_company_and_skills():
    jobs = [
        {
            "id": "a",
            "title": "Senior Data Analyst",
            "company": "Sample Bank",
            "skills": ["sql", "python"],
            "score": 80.0,
        },
        {
            "id": "b",
            "title": "Data Analyst",
            "company": "Example Health",
            "skills": ["sql", "excel"],
            "score": 82.0,
        },
    ]
    entries = [
        FeedbackEntry("x1", "Sample Bank", "Data Analyst", ["sql", "python"], 1),
        FeedbackEntry("x2", "Example Health", "Data Analyst", ["sql", "excel"], -1),
    ]
    ranked = rerank(jobs, entries)
    # Base order was b > a; feedback flips it, with explainable reasons.
    assert [row.job_id for row in ranked] == ["a", "b"]
    assert ranked[0].adjusted_score > ranked[0].base_score
    assert ranked[1].adjusted_score < ranked[1].base_score
    assert ranked[0].reasons and ranked[1].reasons
    # No feedback = base order preserved.
    assert [row.job_id for row in rerank(jobs, [])] == ["b", "a"]


def test_demo_dashboard_sample_data():
    data = build_demo_data()
    assert data["companies_configured"] == 1000
    assert data["sample_jobs_scanned"] == 50
    assert len(data["top_matches"]) == 8
    html = render_html(data)
    assert "demo dashboard" in html
    assert "Sample Bank" in html or "Example" in html
