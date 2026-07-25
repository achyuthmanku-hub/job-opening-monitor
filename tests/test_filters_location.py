"""US location detection across the very different formats each ATS emits."""

import pytest

from src.filters import is_us_location


@pytest.mark.parametrize(
    "location",
    [
        "Austin, TX",
        "CONCORD, CA",
        "New York, NY",
        "Remote (United States)",
        "Seattle, WA, USA",
        "US - Remote",
    ],
)
def test_accepts_us_locations(make_job, location):
    assert is_us_location(make_job(location=location))


@pytest.mark.parametrize(
    "location",
    [
        "Hyderabad, India",
        "Bengaluru, India",
        "Toronto, Canada",
        "London, United Kingdom",
        "Galway, Ireland",
        "Singapore",
        "Berlin, Germany",
    ],
)
def test_rejects_non_us_locations(make_job, location):
    assert not is_us_location(make_job(location=location))


@pytest.mark.parametrize("location", ["3 Locations", "5 Locations", "Multiple Locations"])
def test_allows_workday_multi_location_placeholder(make_job, location):
    """Workday hides cities behind "N Locations"; dropping these lost most US roles."""
    assert is_us_location(make_job(location=location))


def test_multi_location_still_rejected_when_country_is_named(make_job):
    job = make_job(title="Engineer - India", location="4 Locations")
    assert not is_us_location(job)


def test_empty_location_is_not_us(make_job):
    assert not is_us_location(make_job(location="", title=""))
