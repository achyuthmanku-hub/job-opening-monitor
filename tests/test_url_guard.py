"""SSRF protections for the user-supplied careers URL that the server fetches.

DNS is mocked in the public-URL tests: unit tests must not depend on live
DNS, whose answers vary by environment (some sandboxes/proxies resolve
public hostnames to reserved benchmarking addresses such as 198.18.0.0/15,
which correctly fail the public-address check). The guard itself is
unchanged — a hostname resolving to any private/reserved address, alone or
mixed with a public one, is still blocked.
"""

import socket

import pytest

import src.discovery.url_guard as url_guard
from src.discovery.url_guard import UnsafeUrlError, validate_public_url

PUBLIC_IP = "93.184.216.34"  # example.com's well-known public address


def _addr_info(*ips):
    return [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips
    ]


def _mock_dns(monkeypatch, *ips):
    monkeypatch.setattr(
        url_guard.socket, "getaddrinfo", lambda host, port: _addr_info(*ips)
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://boards.greenhouse.io/stripe",
        "https://jobs.ashbyhq.com/notion",
        "http://example.com/careers",
    ],
)
def test_allows_public_urls(url, monkeypatch):
    _mock_dns(monkeypatch, PUBLIC_IP)
    assert validate_public_url(url) == url


def test_blocks_hostname_resolving_to_private_address(monkeypatch):
    """DNS rebinding: a public-looking hostname pointing at a private IP."""
    _mock_dns(monkeypatch, "192.168.1.10")
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://careers.example.com/jobs")


def test_blocks_hostname_resolving_to_mixed_public_and_private(monkeypatch):
    _mock_dns(monkeypatch, PUBLIC_IP, "10.0.0.5")
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://careers.example.com/jobs")


def test_blocks_unresolvable_hostname(monkeypatch):
    def _fail(host, port):
        raise socket.gaierror("name resolution failed")

    monkeypatch.setattr(url_guard.socket, "getaddrinfo", _fail)
    with pytest.raises(UnsafeUrlError):
        validate_public_url("https://no-such-host.example.com/jobs")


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
