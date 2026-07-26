"""Unit tests for Greenhouse/Ashby board slug repair helpers."""

from scripts.repair_ats_boards import slug_guesses


def test_slug_guesses_include_compact_and_dashed_forms():
    guesses = slug_guesses("Crowd Strike", "crowdstrike")
    assert "crowdstrike" in guesses
    assert "crowd-strike" in guesses


def test_slug_guesses_include_known_renames():
    guesses = slug_guesses("Snowflake", "snowflake")
    assert "snowflakecomputing" in guesses


def test_slug_guesses_are_unique_and_lowercase():
    guesses = slug_guesses("Stripe Inc", "Stripe")
    assert guesses == list(dict.fromkeys(guesses))
    assert all(g == g.lower() for g in guesses)
