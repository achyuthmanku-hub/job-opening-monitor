"""Content-based and URL-normalized deduplication."""

from pathlib import Path

from src.models import JobPosting
from src.store import JobStore


def test_canonical_url_strips_tracking_params(make_job):
    a = make_job(url="https://boards.greenhouse.io/acme/jobs/1?gh_src=xyz")
    b = make_job(url="https://boards.greenhouse.io/acme/jobs/1")
    assert a.id == b.id


def test_content_key_collapses_cross_source_duplicates():
    greenhouse = JobPosting(
        company="Stripe",
        title="Backend Engineer",
        url="https://boards.greenhouse.io/stripe/jobs/1",
        source="greenhouse:stripe",
        location="Remote - US",
    )
    linkedin = JobPosting(
        company="Stripe",
        title="Backend Engineer",
        url="https://www.linkedin.com/jobs/view/999",
        source="linkedin",
        location="Remote - US",
    )
    assert greenhouse.content_key == linkedin.content_key
    assert greenhouse.id != linkedin.id


def test_store_rejects_same_content_from_second_source(tmp_path: Path, make_job):
    store = JobStore(tmp_path / "seen.db")
    first = make_job(
        "Backend Engineer",
        company="Acme",
        location="Austin, TX",
        url="https://boards.greenhouse.io/acme/jobs/1",
        source="greenhouse:acme",
    )
    second = make_job(
        "Backend Engineer",
        company="Acme",
        location="Austin, TX",
        url="https://www.linkedin.com/jobs/view/2",
        source="linkedin",
    )

    assert store.is_new(first)
    store.mark_seen(first)
    assert not store.is_new(second)
    store.close()


def test_store_rejects_tracking_param_variant(tmp_path: Path, make_job):
    store = JobStore(tmp_path / "seen.db")
    clean = make_job(url="https://boards.greenhouse.io/acme/jobs/1")
    tracked = make_job(url="https://boards.greenhouse.io/acme/jobs/1?gh_src=email")

    store.mark_seen(clean)
    assert not store.is_new(tracked)
    store.close()
