"""Tests for galactic_extinction (no network)."""

from __future__ import annotations

import hashlib

import numpy as np
import pytest
import requests
from astropy.wcs import WCS

import galactic_extinction as ge


def _uniform_map(reddening):
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["GLON-ZEA", "GLAT-ZEA"]
    wcs.wcs.crval = [0, 90]
    wcs.wcs.crpix = [50.5, 50.5]
    wcs.wcs.cdelt = [-2, 2]
    return wcs, np.full((100, 100), reddening)


def _serve(monkeypatch, tmp_path, content):
    calls = []

    def get(url, timeout):
        calls.append(url)
        response = requests.Response()
        response.status_code = 200
        response._content = content
        return response

    monkeypatch.setattr(ge, "MAP_DIRECTORY", tmp_path / "maps")
    monkeypatch.setattr(ge.requests, "get", get)
    return calls


def test_extinction_uses_map_for_the_right_hemisphere(monkeypatch):
    maps = {ge.NORTH_MAP: _uniform_map(0.1), ge.SOUTH_MAP: _uniform_map(0.2)}
    monkeypatch.setattr(ge, "_load_map", maps.__getitem__)
    assert ge.r_band_extinction(192.86, 27.13) == pytest.approx(0.2285)  # b = +90
    assert ge.r_band_extinction(20.36, -27.46) == pytest.approx(0.4570)  # b = -83


def test_maps_are_downloaded_once(monkeypatch, tmp_path):
    calls = _serve(monkeypatch, tmp_path, b"map")
    digest = hashlib.sha256(b"map").hexdigest()
    monkeypatch.setattr(ge, "MAP_SHA256", {ge.NORTH_MAP: digest, ge.SOUTH_MAP: digest})
    ge.ensure_dust_maps()
    ge.ensure_dust_maps()
    assert len(calls) == 2
    assert (tmp_path / "maps" / ge.NORTH_MAP).read_bytes() == b"map"


def test_corrupt_download_is_rejected(monkeypatch, tmp_path):
    _serve(monkeypatch, tmp_path, b"not the map")
    with pytest.raises(RuntimeError):
        ge.ensure_dust_maps()
    assert not list((tmp_path / "maps").iterdir())
