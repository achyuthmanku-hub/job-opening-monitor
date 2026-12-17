"""Tests for Market Intelligence (Level 5)."""

from src.config import ROOT
from src.market_intelligence import analyze_market, render_markdown, role_family
from src.skill_gap import load_jobs


def _job(
    title="Data Analyst",
    company="Sample Bank",
    location="McLean, VA",
    date="2026-10-05",
    desc="SQL Python Tableau",
    salary=None,
):
    job = {
        "title": title,
        "company": company,
        "location": location,
        "posted_date": date,
        "description": desc,
    }
    if salary:
        job["salary_min"], job["salary_max"] = salary
    return job


def test_skill_demand_pct():
    jobs = [_job(desc="SQL Python"), _job(desc="SQL Tableau"), _job(desc="SQL"), _job(desc="Excel")]
    report = analyze_market(jobs)
    demand = {r["skill"]: r for r in report.skill_demand}
    assert demand["sql"]["postings"] == 3
    assert demand["sql"]["demand_pct"] == 75.0
    assert report.skill_demand[0]["skill"] == "sql"


def test_trend_calculation_and_small_sample_guard():
    early = [_job(date="2026-10-05", desc="SQL Excel") for _ in range(20)]
    late = [_job(date="2026-11-05", desc="SQL LangGraph") for _ in range(20)]
    report = analyze_market(early + late)
    trends = {t["skill"]: t for t in report.skill_trends}
    assert trends["langgraph"]["change_pp"] == 100.0
    assert trends["langgraph"]["direction"] == "rising"
    assert trends["excel"]["change_pp"] == -100.0
    assert report.trend_note is None

    small = analyze_market(early[:5] + late[:5])
    assert small.skill_trends == []
    assert small.trend_note and "withheld" in small.trend_note

    one_period = analyze_market(early)
    assert one_period.trend_note and "fewer than two periods" in one_period.trend_note


def test_salary_median_with_n():
    jobs = [
        _job(salary=(100000, 120000)),  # midpoint 110k
        _job(salary=(120000, 140000)),  # 130k
        _job(salary=(140000, 160000)),  # 150k
        _job(),  # no salary, excluded
        _job(title="AI Engineer", location="Remote (US)", salary=(160000, 180000)),
    ]
    report = analyze_market(jobs)
    assert report.salary_overall.n == 4
    assert report.salary_overall.median == 140000  # median of 110,130,150,170k
    by_role = {s.group: s for s in report.salary_by_role}
    assert by_role["Data Analyst"].median == 130000
    assert by_role["Data Analyst"].n == 3
    assert by_role["AI Engineer"].n == 1


def test_hiring_velocity_and_remote_share():
    jobs = (
        [_job(company="Sample Bank") for _ in range(3)]
        + [_job(company="Demo Cloud", location="Remote (US)") for _ in range(2)]
        + [_job(company="Example Health", date="2026-11-05")]
    )
    report = analyze_market(jobs)
    assert report.postings_by_company[0] == {
        "company": "Sample Bank",
        "postings": 3,
        "share_pct": 50.0,
    }
    assert report.remote_share_pct == 33.3
    assert report.postings_by_period == [
        {"period": "2026-10", "postings": 5},
        {"period": "2026-11", "postings": 1},
    ]
    assert report.role_demand[0]["role"] == "Data Analyst"


def test_role_family():
    assert role_family("Senior Data Analyst, Commercial Banking") == "Senior Data Analyst"
    assert role_family("AI Engineer, Agents") == "AI Engineer"
    assert role_family("Data Engineer") == "Data Engineer"
    assert role_family("BI Analyst") == "BI Analyst"
    assert role_family("Marketing Manager") == "Other"


def test_sample_corpus_report_sections():
    jobs = load_jobs(ROOT / "evaluation" / "sample_market_jobs.json")
    assert len(jobs) == 120
    report = analyze_market(jobs)
    assert report.periods == ["2026-10", "2026-11"]
    assert report.salary_overall is not None and report.salary_overall.n > 0
    markdown = render_markdown(report)
    for section in (
        "Headline insights",
        "Skill demand",
        "Skill trend",
        "Salary intelligence",
        "Hiring velocity",
        "Role demand",
        "Method & limitations",
        "not real market data",
    ):
        assert section in markdown
