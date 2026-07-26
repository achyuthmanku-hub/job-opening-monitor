"""JD cache and ambiguous multi-location enrichment."""

from pathlib import Path

from src.filters import description_suggests_non_us, is_ambiguous_multi_location
from src.scrapers.jd_cache import JobDescriptionCache
from src.scrapers.job_description import fetch_job_description


def test_jd_cache_round_trip(tmp_path: Path):
    cache = JobDescriptionCache(tmp_path / "jd.db", ttl_seconds=60)
    cache.put("https://example.com/1", "Requires 3 years of experience.")
    assert cache.get("https://example.com/1") == "Requires 3 years of experience."
    cache.close()


def test_jd_cache_expires(tmp_path: Path, monkeypatch):
    cache = JobDescriptionCache(tmp_path / "jd.db", ttl_seconds=10)
    cache.put("https://example.com/1", "old")
    monkeypatch.setattr("src.scrapers.jd_cache.time.time", lambda: 1_000_000)
    # fetched_at was ~now when put; force expiry by rewriting with old timestamp
    cache.conn.execute("UPDATE jd_cache SET fetched_at = ?", (1_000_000 - 100,))
    cache.conn.commit()
    assert cache.get("https://example.com/1") is None
    cache.close()


def test_fetch_uses_cache(monkeypatch, make_job, tmp_path):
    cache = JobDescriptionCache(tmp_path / "jd.db")
    job = make_job(url="https://boards.greenhouse.io/acme/jobs/1")
    cache.put(job.url, "cached body")

    def boom(*args, **kwargs):
        raise AssertionError("network should not be hit")

    monkeypatch.setattr("src.scrapers.job_description.http_get", boom)
    assert fetch_job_description(job, {}, cache=cache) == "cached body"
    cache.close()


def test_ambiguous_multi_location_detected(make_job):
    assert is_ambiguous_multi_location(make_job(location="3 Locations"))
    assert is_ambiguous_multi_location(make_job(location="Multiple Locations"))
    assert not is_ambiguous_multi_location(make_job(location="Austin, TX"))
    assert not is_ambiguous_multi_location(make_job(location="3 Locations, United States"))


def test_description_non_us_detection():
    assert description_suggests_non_us("Role based in London, United Kingdom.")
    assert description_suggests_non_us("Office: Bangalore, India")
    assert not description_suggests_non_us("Offices in Austin, TX and Seattle, WA, United States.")
