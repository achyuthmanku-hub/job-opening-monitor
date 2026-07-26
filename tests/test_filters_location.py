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
        "Remote - US",
        "London, KY",  # US city that shares a UK name — state code wins
        "Cambridge, MA",
        "Manchester, NH",
        "Birmingham, AL",
        "3 Locations",
        "5 Locations",
        "Multiple Locations",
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
        "London, UK",
        "London",
        "UK",
        "UK - Remote",
        "Remote - UK",
        "UK - Multiple Locations",
        "3 Locations - UK",
        "Manchester, England",
        "Edinburgh, Scotland",
        "Cardiff, Wales",
        "Belfast, Northern Ireland",
        "Great Britain",
        "Galway, Ireland",
        "Singapore",
        "Berlin, Germany",
        "Dublin",
        "Toronto",
    ],
)
def test_rejects_non_us_locations(make_job, location):
    assert not is_us_location(make_job(location=location))


def test_multi_location_still_rejected_when_country_is_named(make_job):
    job = make_job(title="Engineer - India", location="4 Locations")
    assert not is_us_location(job)


def test_empty_location_is_not_us(make_job):
    assert not is_us_location(make_job(location="", title=""))
