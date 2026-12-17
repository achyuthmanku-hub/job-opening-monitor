"""Tests for the Interview Prep Agent (Level 4)."""

import json

from src.config import ROOT
from src.interview_prep import (
    PREP_THRESHOLD,
    build_prep_pack,
    load_job,
    main,
    render_markdown,
)
from src.skill_gap import load_profile


def _sample_pack():
    job = load_job(ROOT / "evaluation" / "sample_interview_job.json")
    profile = load_profile(ROOT / "evaluation" / "sample_profile.json")
    return build_prep_pack(job, profile)


def test_sample_pack_skills_matched_and_missing():
    pack = _sample_pack()
    assert pack.title == "Senior Data Analyst, Commercial Banking"
    assert pack.role_type == "data_analyst"
    assert pack.banking is True
    for skill in ("sql", "python", "snowflake", "tableau", "data-quality"):
        assert skill in pack.matched_skills
    assert pack.missing_skills == ["airflow", "dbt"]
    assert set(pack.matched_skills) | set(pack.missing_skills) == set(pack.required_skills)


def test_prep_recommended_trigger_at_85():
    pack = _sample_pack()
    assert pack.match_score >= PREP_THRESHOLD
    assert pack.prep_recommended is True
    job = {"title": "Data Analyst", "company": "X", "description": "SQL Python"}
    low = build_prep_pack(job, {"skills": ["sql"]}, match_score=84.9)
    assert low.prep_recommended is False
    edge = build_prep_pack(job, {"skills": ["sql"]}, match_score=85.0)
    assert edge.prep_recommended is True


def test_questions_count_and_skill_relevance():
    pack = _sample_pack()
    assert len(pack.questions) >= 10
    technical_skills = {q.skill for q in pack.questions if q.category == "technical"}
    # Top matched skills and both gap skills get technical questions.
    assert {"sql", "python", "snowflake"} <= technical_skills
    assert {"airflow", "dbt"} <= technical_skills
    categories = {q.category for q in pack.questions}
    assert {"technical", "role", "case", "behavioural"} <= categories
    for question in pack.questions:
        assert question.why_likely
        assert question.good_answer_covers


def test_prep_pack_sections_and_no_invented_stories():
    pack = _sample_pack()
    markdown = render_markdown(pack)
    for heading in (
        "## 1. Role summary",
        "## 2. Likely interview questions",
        "## 3. Experience story prompts",
        "## 4. Two-day revision plan",
        "### Day 1",
        "### Day 2",
        "## 5. Questions to ask the interviewer",
        "## 6. Interview-day checklist",
    ):
        assert heading in markdown
    assert len(pack.questions_to_ask) == 5
    assert len(pack.story_prompts) >= 3
    assert all("STAR story" in prompt for prompt in pack.story_prompts)
    # Revision plan focuses on the gap skills.
    day1 = " ".join(pack.revision_plan["day_1"]).lower()
    assert "airflow" in day1 and "dbt" in day1
    data = pack.to_dict()
    assert data["prep_threshold"] == 85.0
    json.dumps(data)  # JSON-serialisable for the API


def test_cli_demo_and_text_job_input(tmp_path, capsys):
    out = tmp_path / "prep.md"
    assert main(["demo", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "Interview Prep Pack" in text
    assert "91.2" in text

    job_file = tmp_path / "job.txt"
    job_file.write_text(
        "Title: AI Engineer\nCompany: Sample AI\n"
        "Build RAG with LangGraph, embeddings and a vector database. "
        "Python, FastAPI and Docker required.\n",
        encoding="utf-8",
    )
    assert main(["--job", str(job_file), "--print"]) == 0
    printed = capsys.readouterr().out
    assert "AI Engineer" in printed
    assert "ai_engineer" in printed
