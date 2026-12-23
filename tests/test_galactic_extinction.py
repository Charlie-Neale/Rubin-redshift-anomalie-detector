"""Tests for galactic_extinction (no network)."""

from __future__ import annotations

import pytest
import requests

import galactic_extinction as ge

RESPONSE = b"""<?xml version="1.0"?><results status="ok"><result><statistics>
<meanValueSFD>
     0.1000 (mag)
</meanValueSFD></statistics></result></results>"""


@pytest.fixture(autouse=True)
def clear_cache():
    ge.r_band_extinction.cache_clear()


def test_extinction_from_response(monkeypatch):
    response = requests.Response()
    response.status_code = 200
    response._content = RESPONSE
    monkeypatch.setattr(ge._session, "get", lambda url, params, timeout: response)
    assert ge.r_band_extinction(185.8, -4.9) == pytest.approx(0.2285)


def test_network_failure_raises(monkeypatch):
    def fail(url, params, timeout):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(ge._session, "get", fail)
    with pytest.raises(ge.ExtinctionLookupError):
        ge.r_band_extinction(185.8, 4.9)


@pytest.mark.parametrize("body", ["not xml", "<results/>", "<r><meanValueSFD>nan</meanValueSFD></r>"])
def test_bad_response_raises(body):
    with pytest.raises(ge.ExtinctionLookupError):
        ge.parse_reddening(body)


def test_connection_failures_are_retried():
    assert ge._session.get_adapter(ge.IRSA_DUST_URL).max_retries.total == 3
