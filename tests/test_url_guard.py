"""SSRF protections for the user-supplied careers URL that the server fetches."""

import pytest

from src.discovery.url_guard import UnsafeUrlError, validate_public_url


@pytest.mark.parametrize(
    "url",
    [
        "https://boards.greenhouse.io/stripe",
        "https://jobs.ashbyhq.com/notion",
        "http://example.com/careers",
    ],
)
def test_allows_public_urls(url):
    assert validate_public_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/admin",
        "http://127.0.0.1/",
        "http://0.0.0.0/",
        "http://192.168.1.1/",
        "http://10.0.0.5/internal",
        "http://[::1]/",
    ],
)
def test_blocks_private_and_loopback(url):
    with pytest.raises(UnsafeUrlError):
        validate_public_url(url)


def test_blocks_cloud_metadata_endpoint():
    """169.254.169.254 exposes cloud instance credentials."""
    with pytest.raises(UnsafeUrlError):
        validate_public_url("http://169.254.169.254/latest/meta-data/")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com", "gopher://example.com"])
def test_blocks_non_http_schemes(url):
    with pytest.raises(UnsafeUrlError):
        validate_public_url(url)


@pytest.mark.parametrize("url", ["", "   ", "not-a-url", "https://"])
def test_blocks_malformed_urls(url):
    with pytest.raises(UnsafeUrlError):
        validate_public_url(url)


def test_blocks_overlong_url():
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://example.com/" + "a" * 3000)
