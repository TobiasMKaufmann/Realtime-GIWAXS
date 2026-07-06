"""Physical constants and library-wide default values.

Centralising these here keeps "magic numbers" out of the processing code and
makes the assumptions of the pipeline explicit and easy to audit.
"""

from __future__ import annotations

# --- Physics ---------------------------------------------------------------

#: Planck constant times speed of light, in keV·Angstrom. Used to convert
#: between photon energy ``E`` (keV) and wavelength ``lambda`` (Angstrom)
#: via ``lambda = HC_KEV_ANGSTROM / E``.
HC_KEV_ANGSTROM: float = 12.398419843320026

# --- Azimuthal integration defaults ----------------------------------------

#: Number of radial (q) bins used for 1D azimuthal integration.
DEFAULT_N_POINTS: int = 1500

#: Number of azimuthal (chi) bins used for 2D "cake" integration.
DEFAULT_N_AZIM: int = 360

#: Default radial unit for pyFAI integration. Any unit understood by pyFAI is
#: accepted (e.g. ``"q_A^-1"``, ``"q_nm^-1"``, ``"2th_deg"``).
DEFAULT_Q_UNIT: str = "q_A^-1"

#: Default pyFAI integration method.
DEFAULT_INTEGRATION_METHOD: str = "bbox"

# --- Asymmetric Least Squares (ALS) baseline defaults ----------------------
# Eilers & Boelens (2005), "Baseline Correction with Asymmetric Least Squares
# Smoothing". ``lam`` controls smoothness, ``p`` the asymmetry, ``niter`` the
# number of reweighting iterations.

DEFAULT_ALS_LAM: float = 1e5
DEFAULT_ALS_P: float = 0.001
DEFAULT_ALS_NITER: int = 10

# --- Human-readable axis labels for common pyFAI units ---------------------

UNIT_LABELS: dict[str, str] = {
    "q_A^-1": "q (Å⁻¹)",
    "q_nm^-1": "q (nm⁻¹)",
    "2th_deg": "2θ (deg)",
    "2th_rad": "2θ (rad)",
    "d_A": "d (Å)",
    "d_nm": "d (nm)",
    "r_mm": "r (mm)",
}
