"""Validation for user-supplied URLs before the server fetches them.

Company discovery takes a careers URL from an API caller and fetches it
server-side, which is a server-side request forgery (SSRF) sink. Everything
here exists to keep that endpoint from reaching internal infrastructure.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

ALLOWED_SCHEMES = {"http", "https"}
BLOCKED_HOSTNAMES = {"localhost", "metadata", "metadata.google.internal"}
MAX_URL_LENGTH = 2048


class UnsafeUrlError(ValueError):
    """Raised when a URL is malformed or points at a non-public address."""


def _is_public_address(host: str) -> bool:
    """Resolve host and require every A/AAAA record to be publicly routable.

    All resolved addresses are checked because a hostname can resolve to both a
    public and a private address (a DNS rebinding technique).
    """
    try:
        addr_info = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"Could not resolve host {host!r}.") from exc

    for *_unused, sockaddr in addr_info:
        try:
            ip = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            return False
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


def validate_public_url(url: str) -> str:
    """Return a normalized URL, or raise UnsafeUrlError if it is not safe to fetch."""
    if not url or not url.strip():
        raise UnsafeUrlError("URL is required.")

    url = url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise UnsafeUrlError(f"URL exceeds {MAX_URL_LENGTH} characters.")

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeUrlError(
            f"Only http and https URLs are allowed, got {parsed.scheme or 'none'!r}."
        )

    host = (parsed.hostname or "").lower()
    if not host:
        raise UnsafeUrlError("URL is missing a hostname.")
    if host in BLOCKED_HOSTNAMES:
        raise UnsafeUrlError(f"Host {host!r} is not allowed.")

    if not _is_public_address(host):
        raise UnsafeUrlError(f"Host {host!r} resolves to a private or reserved address.")

    return url
