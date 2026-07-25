"""Add indexes for hot query paths and the missing job_matches uniqueness.

The initial migration declared the (profile_id, job_id) uniqueness on the model
but never created it in the database, so re-running a match could insert
duplicate rows.

Revision ID: d7e8f9a0b1c2
Revises: c6d7e8f9a0b1
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d7e8f9a0b1c2"
down_revision: Union[str, Sequence[str], None] = "c6d7e8f9a0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing(inspector, table: str, kind: str) -> set:
    if table not in inspector.get_table_names():
        return set()
    if kind == "index":
        return {ix["name"] for ix in inspector.get_indexes(table)}
    return {uc["name"] for uc in inspector.get_unique_constraints(table)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if "ix_jobs_created_at" not in _existing(inspector, "jobs", "index"):
        op.create_index("ix_jobs_created_at", "jobs", ["created_at"])

    if "ix_job_parsed_seniority" not in _existing(inspector, "job_parsed", "index"):
        op.create_index("ix_job_parsed_seniority", "job_parsed", ["seniority"])

    match_indexes = _existing(inspector, "job_matches", "index")
    if "ix_job_matches_profile_score" not in match_indexes:
        op.create_index(
            "ix_job_matches_profile_score", "job_matches", ["profile_id", "score"]
        )

    match_uniques = _existing(inspector, "job_matches", "unique")
    if "uq_job_matches_profile_job" not in match_uniques:
        # De-duplicate before enforcing uniqueness, keeping the newest row.
        op.execute(
            sa.text(
                """
                DELETE FROM job_matches
                WHERE id NOT IN (
                    SELECT MAX(id) FROM job_matches GROUP BY profile_id, job_id
                )
                """
            )
        )
        # Batch mode: SQLite cannot ALTER a table to add a constraint.
        with op.batch_alter_table("job_matches") as batch:
            batch.create_unique_constraint(
                "uq_job_matches_profile_job", ["profile_id", "job_id"]
            )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if "uq_job_matches_profile_job" in _existing(inspector, "job_matches", "unique"):
        with op.batch_alter_table("job_matches") as batch:
            batch.drop_constraint("uq_job_matches_profile_job", type_="unique")

    match_indexes = _existing(inspector, "job_matches", "index")
    if "ix_job_matches_profile_score" in match_indexes:
        op.drop_index("ix_job_matches_profile_score", table_name="job_matches")

    if "ix_job_parsed_seniority" in _existing(inspector, "job_parsed", "index"):
        op.drop_index("ix_job_parsed_seniority", table_name="job_parsed")

    if "ix_jobs_created_at" in _existing(inspector, "jobs", "index"):
        op.drop_index("ix_jobs_created_at", table_name="jobs")
