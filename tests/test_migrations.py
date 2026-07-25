"""Alembic migrations must apply cleanly and match the ORM models.

Regression guard: the phase-5 migration used a bare ALTER to add a foreign key,
which SQLite rejects, so `alembic upgrade head` failed on a fresh database.
"""

import sqlite3

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from src.db.models import Base

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


@pytest.fixture
def alembic_config(tmp_path, monkeypatch):
    db_path = tmp_path / "migration_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    return config, db_path


def test_upgrade_head_succeeds(alembic_config):
    config, db_path = alembic_config
    command.upgrade(config, "head")
    assert db_path.exists()


def test_full_downgrade_and_reupgrade(alembic_config):
    config, _ = alembic_config
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


@pytest.mark.parametrize(
    ("index_name", "table"),
    [
        ("ix_jobs_created_at", "jobs"),
        ("ix_job_parsed_seniority", "job_parsed"),
        ("ix_job_matches_profile_score", "job_matches"),
    ],
)
def test_query_indexes_exist(alembic_config, index_name, table):
    config, db_path = alembic_config
    command.upgrade(config, "head")

    inspector = inspect(create_engine(f"sqlite:///{db_path}"))
    assert index_name in {ix["name"] for ix in inspector.get_indexes(table)}


def test_job_matches_uniqueness_is_enforced(alembic_config):
    """The model declared this constraint but no migration ever created it."""
    config, db_path = alembic_config
    command.upgrade(config, "head")

    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO profiles (id, name, resume_text, preferences_json) VALUES (1, 'p', '', '{}')"
    )
    conn.execute(
        "INSERT INTO companies (id, name, ats_type, slug, careers_url)"
        " VALUES (1, 'Acme', 'greenhouse', 'acme', 'https://x.test')"
    )
    conn.execute(
        "INSERT INTO jobs (id, job_key, company_id, title, url, location, source,"
        " description, posted_at) VALUES (1, 'k', 1, 't', 'u', '', '', '', '')"
    )
    insert_match = (
        "INSERT INTO job_matches (profile_id, job_id, score, summary,"
        " strengths_json, gaps_json, evidence_json) VALUES (1, 1, ?, '', '[]', '[]', '[]')"
    )
    conn.execute(insert_match, (90.0,))

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert_match, (95.0,))
    conn.close()


def test_migrations_match_orm_models(alembic_config):
    """Every table the ORM declares should exist after upgrading."""
    config, db_path = alembic_config
    command.upgrade(config, "head")

    inspector = inspect(create_engine(f"sqlite:///{db_path}"))
    migrated = set(inspector.get_table_names())
    declared = set(Base.metadata.tables)
    assert declared - migrated == set()
