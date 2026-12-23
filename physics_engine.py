"""Standard-candle physics for Type Ia supernovae.

Pure math, no I/O. Given an apparent magnitude and a host-galaxy redshift,
decide whether the SN's standard-candle distance is consistent with the
host's catalog distance, or whether the mismatch implies significant
peculiar velocity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import astropy.constants as const
import astropy.units as u
from astropy.cosmology import Planck18, z_at_value

ABSOLUTE_MAG_IA = -19.3
SIGNIFICANCE_THRESHOLD_SIGMA = 3.0
# Peak-magnitude scatter of normal Ia without light-curve shape/colour
# standardisation (standardised samples reach ~0.15 mag; we don't standardise).
INTRINSIC_SCATTER_MAG = 0.4
# Ordinary galaxy motions, which perturb the host redshift.
HOST_VELOCITY_DISPERSION_KMS = 300.0
SPEED_OF_LIGHT_KMS = const.c.to("km/s").value
COSMOLOGY = Planck18

_Z_BRACKET = (1e-6, 5.0)


@dataclass
class AnomalyResult:
    z_host: float | None
    z_standard_candle: float
    d_l_host_mpc: float | None
    d_l_standard_candle_mpc: float
    anomaly_score: float | None
    peculiar_velocity_kms: float | None
    is_anomaly: bool
    galactic_extinction_mag: float = 0.0
    distance_modulus_residual_mag: float | None = None
    significance_sigma: float | None = None


def distance_modulus(apparent_mag: float, absolute_mag: float = ABSOLUTE_MAG_IA) -> float:
    return apparent_mag - absolute_mag


def luminosity_distance_from_modulus(modulus: float) -> float:
    return 10 ** ((modulus - 25) / 5)


def redshift_from_luminosity_distance(d_l_mpc: float) -> float:
    return float(
        z_at_value(
            COSMOLOGY.luminosity_distance,
            d_l_mpc * u.Mpc,
            zmin=_Z_BRACKET[0],
            zmax=_Z_BRACKET[1],
        )
    )


def luminosity_distance_from_redshift(z: float) -> float:
    return float(COSMOLOGY.luminosity_distance(z).to("Mpc").value)


def distance_modulus_uncertainty(z_host: float) -> float:
    """1-sigma scatter (mag) expected between candle and host distances."""
    host_scatter_mag = (5 / math.log(10)) * HOST_VELOCITY_DISPERSION_KMS / (
        SPEED_OF_LIGHT_KMS * z_host
    )
    return math.hypot(INTRINSIC_SCATTER_MAG, host_scatter_mag)


def compute_anomaly(
    apparent_mag: float,
    z_host: float | None,
    galactic_extinction_mag: float = 0.0,
    significance_threshold_sigma: float = SIGNIFICANCE_THRESHOLD_SIGMA,
) -> AnomalyResult:
    modulus = distance_modulus(apparent_mag - galactic_extinction_mag)
    d_l_sc = luminosity_distance_from_modulus(modulus)
    z_sc = redshift_from_luminosity_distance(d_l_sc)

    if z_host is None:
        return AnomalyResult(
            z_host=None,
            z_standard_candle=z_sc,
            d_l_host_mpc=None,
            d_l_standard_candle_mpc=d_l_sc,
            anomaly_score=None,
            peculiar_velocity_kms=None,
            is_anomaly=False,
            galactic_extinction_mag=galactic_extinction_mag,
        )

    d_l_host = luminosity_distance_from_redshift(z_host)
    delta_z = z_sc - z_host
    v_pec = float(SPEED_OF_LIGHT_KMS * delta_z)
    residual_mag = 5 * math.log10(d_l_sc / d_l_host)
    significance = residual_mag / distance_modulus_uncertainty(z_host)
    return AnomalyResult(
        z_host=z_host,
        z_standard_candle=z_sc,
        d_l_host_mpc=d_l_host,
        d_l_standard_candle_mpc=d_l_sc,
        anomaly_score=abs(delta_z) / z_host,
        peculiar_velocity_kms=v_pec,
        is_anomaly=abs(significance) > significance_threshold_sigma,
        galactic_extinction_mag=galactic_extinction_mag,
        distance_modulus_residual_mag=residual_mag,
        significance_sigma=significance,
    )


if __name__ == "__main__":
    print("--- CLAUDE.md sanity (magpsf=18.5, z_host=0.077) ---")
    print(compute_anomaly(apparent_mag=18.5, z_host=0.077))
    print("\n--- No host (magpsf=19.03, z_host=None) ---")
    print(compute_anomaly(apparent_mag=19.03, z_host=None))
    print("\n--- Forced anomaly (magpsf=18.5, z_host=0.04) ---")
    print(compute_anomaly(apparent_mag=18.5, z_host=0.04))
