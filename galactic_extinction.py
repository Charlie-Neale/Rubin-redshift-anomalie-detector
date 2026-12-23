"""Milky Way dust extinction in r-band, from the IRSA dust service.

Dust dims a supernova and makes it look farther away than it is. IRSA returns
the Schlegel, Finkbeiner & Davis (1998) reddening E(B-V) at a sky position; the
Schlafly & Finkbeiner (2011) r-band coefficient turns that into magnitudes.
Dust inside the host galaxy is not corrected for.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ElementTree
from functools import lru_cache

import requests

IRSA_DUST_URL = "https://irsa.ipac.caltech.edu/cgi-bin/DUST/nph-dust"
R_BAND_EXTINCTION_PER_REDDENING = 2.285  # A_r / E(B-V)_SFD for R_V = 3.1
REQUEST_TIMEOUT_SECONDS = 20


class ExtinctionLookupError(Exception):
    """The dust service failed or returned something unusable."""


def parse_reddening(xml_text: str | bytes) -> float:
    try:
        text = ElementTree.fromstring(xml_text).findtext(".//meanValueSFD")
        reddening = float((text or "").split()[0])
    except (ElementTree.ParseError, IndexError, ValueError) as e:
        raise ExtinctionLookupError(f"Unexpected dust service response: {e}") from e
    if not math.isfinite(reddening) or reddening < 0:
        raise ExtinctionLookupError(f"Invalid reddening: {reddening}")
    return reddening


@lru_cache(maxsize=1024)
def r_band_extinction(ra_deg: float, dec_deg: float) -> float:
    """Return A_r in magnitudes. Raises ExtinctionLookupError on failure."""
    try:
        response = requests.get(
            IRSA_DUST_URL,
            params={"locstr": f"{ra_deg:.4f} {dec_deg:+.4f} equ j2000"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as e:
        raise ExtinctionLookupError(f"Dust service request failed: {e}") from e
    return R_BAND_EXTINCTION_PER_REDDENING * parse_reddening(response.content)
