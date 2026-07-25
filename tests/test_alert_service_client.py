"""Client contract with the Spring Boot alert-service."""

import pytest
import requests

from src.notifier.alert_service import (
    AlertServiceError,
    DispatchResult,
    alert_service_url,
    dispatch_alerts,
)


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")


@pytest.fixture
def captured(monkeypatch):
    calls = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls["url"] = url
        calls["json"] = json
        calls["headers"] = headers
        calls["timeout"] = timeout
        return FakeResponse({"received": 2, "sent": 1, "suppressed": 1, "dryRun": False})

    monkeypatch.setattr(requests, "post", fake_post)
    return calls


def test_reads_base_url_from_environment(monkeypatch):
    monkeypatch.setenv("ALERT_SERVICE_URL", "http://alerts:8081/")
    assert alert_service_url() == "http://alerts:8081"

    monkeypatch.setenv("ALERT_SERVICE_URL", "  ")
    assert alert_service_url() is None


def test_posts_jobs_in_the_service_schema(make_job, captured):
    jobs = [make_job("Java Developer"), make_job("Backend Engineer")]

    result = dispatch_alerts(jobs, "dev@example.com", base_url="http://alerts:8081")

    assert captured["url"] == "http://alerts:8081/api/v1/alerts"
    body = captured["json"]
    assert body["recipient"] == "dev@example.com"
    assert body["dryRun"] is False
    assert set(body["jobs"][0]) == {"jobKey", "company", "title", "url", "location", "source"}
    assert result == DispatchResult(received=2, sent=1, suppressed=1, dry_run=False)


def test_sends_api_key_header_when_configured(make_job, captured, monkeypatch):
    monkeypatch.setenv("ALERT_SERVICE_API_KEY", "s3cret")

    dispatch_alerts([make_job()], "dev@example.com", base_url="http://alerts:8081")

    assert captured["headers"] == {"X-API-Key": "s3cret"}


def test_omits_api_key_header_when_unset(make_job, captured, monkeypatch):
    monkeypatch.delenv("ALERT_SERVICE_API_KEY", raising=False)

    dispatch_alerts([make_job()], "dev@example.com", base_url="http://alerts:8081")

    assert captured["headers"] == {}


def test_empty_batch_short_circuits_without_a_request(monkeypatch):
    def explode(*args, **kwargs):
        raise AssertionError("should not issue a request for an empty batch")

    monkeypatch.setattr(requests, "post", explode)
    result = dispatch_alerts([], "dev@example.com", base_url="http://alerts:8081")
    assert result.sent == 0


def test_missing_url_raises(make_job, monkeypatch):
    monkeypatch.delenv("ALERT_SERVICE_URL", raising=False)
    with pytest.raises(AlertServiceError, match="not configured"):
        dispatch_alerts([make_job()], "dev@example.com")


def test_transport_failure_is_wrapped(make_job, monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(requests, "post", fail)
    with pytest.raises(AlertServiceError, match="request failed"):
        dispatch_alerts([make_job()], "dev@example.com", base_url="http://alerts:8081")


def test_error_status_is_wrapped(make_job, monkeypatch):
    monkeypatch.setattr(
        requests, "post", lambda *a, **k: FakeResponse({"title": "boom"}, status=502)
    )
    with pytest.raises(AlertServiceError):
        dispatch_alerts([make_job()], "dev@example.com", base_url="http://alerts:8081")


def test_summary_is_human_readable():
    result = DispatchResult(received=10, sent=3, suppressed=7, dry_run=False)
    assert result.summary == "3 sent, 7 suppressed of 10 received"
