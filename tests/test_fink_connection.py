"""Tests for fink_connection.is_sn_ia."""

from __future__ import annotations

import pytest

from fink_connection import is_sn_ia


@pytest.mark.parametrize(
    "tns, expected",
    [
        ("SN Ia", True),
        ("SN Ia-91T-like", False),
        ("SN Ia-pec", False),
        ("SN II", False),
        ("", False),
        ("nan", False),
        (None, False),
    ],
)
def test_only_confirmed_normal_ia_accepted(tns, expected):
    assert is_sn_ia({"tns": tns, "snn_snia_vs_nonia": 0.99}) is expected
