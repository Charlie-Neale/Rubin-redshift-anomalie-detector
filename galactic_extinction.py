"""Milky Way dust extinction in r-band, from a local copy of the SFD dust map.

Dust dims a supernova and makes it look farther away than it is. The Schlegel,
Finkbeiner & Davis (1998) map gives the reddening E(B-V) at a sky position; the
Schlafly & Finkbeiner (2011) r-band coefficient turns that into magnitudes.
Dust inside the host galaxy is not corrected for.

The map is downloaded once into dust_maps/ (134 MB, gitignored). The IRSA web
service offers the same values, but can't be reached from some GitHub runners.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import requests
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.wcs import WCS
from scipy.ndimage import map_coordinates

R_BAND_EXTINCTION_PER_REDDENING = 2.285  # A_r / E(B-V)_SFD for R_V = 3.1

MAP_DIRECTORY = Path(__file__).parent / "dust_maps"
MAP_BASE_URL = (
    "https://raw.githubusercontent.com/kbarbary/sfddata/"
    "7a5fe7fadf086561ba4748756e59a4c51d0ec632"
)
NORTH_MAP = "SFD_dust_4096_ngp.fits"
SOUTH_MAP = "SFD_dust_4096_sgp.fits"
MAP_SHA256 = {
    NORTH_MAP: "50b6aaad0b880762d0fd081177802dcc17c39d7044a410dd5649e2dfd0503e97",
    SOUTH_MAP: "84891a59054adab44a7be54051e4dcf0e66e3f13eee0d845ce3739242f553b83",
}
DOWNLOAD_TIMEOUT_SECONDS = 60


def ensure_dust_maps() -> None:
    """Download any missing map. Raises if a download fails or is corrupt."""
    MAP_DIRECTORY.mkdir(exist_ok=True)
    for name, expected_sha256 in MAP_SHA256.items():
        path = MAP_DIRECTORY / name
        if path.exists():
            continue
        response = requests.get(f"{MAP_BASE_URL}/{name}", timeout=DOWNLOAD_TIMEOUT_SECONDS)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != expected_sha256:
            raise RuntimeError(f"Downloaded dust map {name} is corrupt")
        partial_path = path.with_suffix(".partial")
        partial_path.write_bytes(response.content)
        partial_path.replace(path)


@lru_cache(maxsize=2)
def _load_map(name: str):
    with fits.open(MAP_DIRECTORY / name, memmap=False) as hdus:
        return WCS(hdus[0].header), hdus[0].data


def r_band_extinction(ra_deg: float, dec_deg: float) -> float:
    """Return A_r in magnitudes. Needs ensure_dust_maps() to have run."""
    position = SkyCoord(ra_deg, dec_deg, unit="deg").galactic
    wcs, reddening_map = _load_map(NORTH_MAP if position.b.deg >= 0 else SOUTH_MAP)
    x, y = wcs.wcs_world2pix(position.l.deg, position.b.deg, 0)
    reddening = map_coordinates(reddening_map, [[y], [x]], order=1, mode="nearest")[0]
    return R_BAND_EXTINCTION_PER_REDDENING * float(reddening)
