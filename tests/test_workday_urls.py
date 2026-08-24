"""Workday public job URLs must include the career-site slug or they 404."""

from src.scrapers.workday import public_job_url

HOST = "https://nvidia.wd5.myworkdayjobs.com"
SITE = "NVIDIAExternalCareerSite"
PATH = "/job/US-Remote/Software-Engineer--OpenShell_JR2020825"


def test_inserts_career_site_slug():
    assert public_job_url(HOST, SITE, PATH) == f"{HOST}/{SITE}{PATH}"


def test_does_not_duplicate_site_when_already_in_path():
    already = f"/{SITE}{PATH}"
    assert public_job_url(HOST, SITE, already) == f"{HOST}{already}"


def test_accepts_full_url_that_already_has_the_site():
    full = f"{HOST}/{SITE}{PATH}"
    assert public_job_url(HOST, SITE, full) == full


def test_inserts_site_when_full_url_omits_it():
    bare = f"{HOST}{PATH}"
    assert public_job_url(HOST, SITE, bare) == f"{HOST}/{SITE}{PATH}"


def test_adds_leading_slash():
    assert public_job_url(HOST, SITE, PATH.lstrip("/")) == f"{HOST}/{SITE}{PATH}"


def test_encodes_spaces_in_path():
    url = public_job_url(HOST, SITE, "/job/New York/Engineer_R1")
    assert "New%20York" in url
    assert url.startswith(f"{HOST}/{SITE}/")
