"""Format-agnostic image reading and configurable metadata extraction.

The pipeline reads detector images through :mod:`fabio`, which transparently
supports CBF, EDF, TIFF, HDF5 and many other formats. All the parts that used to
be hard-coded for Dectris CBF -- which header key to read and which regular
expressions to apply -- are now driven by a :class:`~giwaxs_pipeline.config.BeamlineConfig`,
so the same code path serves any beamline.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from .config import BeamlineConfig
from .logging_utils import get_logger

logger = get_logger(__name__)


def read_image(path: str | Path) -> np.ndarray:
    """Read a 2D detector image as a float32 NumPy array.

    Any format supported by fabio works. Raises a clear error if the file cannot
    be read.
    """
    import fabio

    try:
        return fabio.open(str(path)).data.astype(np.float32)
    except Exception as exc:  # noqa: BLE001 - re-raise with context
        raise OSError(f"Could not read image {path!r}: {exc}") from exc


def read_header_text(path: str | Path, config: BeamlineConfig) -> str:
    """Return the free-text header used for metadata scraping.

    If ``config.header_key`` is set, that fabio header entry is returned; this is
    the Dectris CBF mini-header. Otherwise every header value is concatenated,
    which lets the same regexes find fields in EDF/TIFF/HDF5 headers.
    """
    import fabio

    header = fabio.open(str(path)).header
    if config.header_key is not None and config.header_key in header:
        return str(header[config.header_key])
    return "\n".join(f"{k}: {v}" for k, v in header.items())


def _search_float(pattern: str, text: str, default: float | None) -> float | None:
    match = re.search(pattern, text)
    if not match:
        return default
    try:
        return float(match.group(1))
    except (ValueError, IndexError):
        return default


def parse_frame_number(filename: str, config: BeamlineConfig) -> int | None:
    """Extract an integer frame number from a filename.

    Uses ``config.frame_number_regex`` first, then falls back to the last run of
    digits in the name. Returns ``None`` if no number is present.
    """
    match = re.search(config.frame_number_regex, filename)
    if match:
        try:
            return int(match.group(1))
        except (ValueError, IndexError):
            pass
    numbers = re.findall(r"\d+", filename)
    return int(numbers[-1]) if numbers else None


def extract_metadata(
    path: str | Path,
    config: BeamlineConfig,
    flux_lookup: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Extract acquisition metadata for a single image.

    Parameters
    ----------
    path:
        Image file path.
    config:
        Beamline configuration providing header key, regexes and defaults.
    flux_lookup:
        Optional mapping of ``filename -> flux`` (from an external monitor file),
        used when ``config.flux_source == "file"``.

    Returns
    -------
    dict
        Keys: ``timestamp`` (datetime | None), ``exposure`` (float),
        ``flux`` (float), ``polarization`` (float), ``file`` (Path).
    """
    path = Path(path)
    flux_lookup = flux_lookup or {}

    fallback = {
        "timestamp": None,
        "exposure": config.default_exposure,
        "flux": 1.0,
        "polarization": config.default_polarization,
        "file": path,
    }

    try:
        text = read_header_text(path, config)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not read header from %s: %s", path.name, exc)
        return fallback

    ts_match = re.search(config.timestamp_regex, text)
    timestamp: datetime | None = None
    if ts_match:
        raw = ts_match.group(1).replace(" ", "T")
        try:
            timestamp = datetime.fromisoformat(raw)
        except ValueError:
            logger.debug("Unparseable timestamp %r in %s", raw, path.name)

    exposure = _search_float(config.exposure_regex, text, config.default_exposure)
    polarization = _search_float(
        config.polarization_regex, text, config.default_polarization
    )

    flux = _resolve_flux(path, text, config, flux_lookup)

    return {
        "timestamp": timestamp,
        "exposure": exposure,
        "flux": flux,
        "polarization": polarization,
        "file": path,
    }


def _resolve_flux(
    path: Path,
    header_text: str,
    config: BeamlineConfig,
    flux_lookup: dict[str, float],
) -> float:
    """Determine the per-frame flux according to the configured source.

    A flux of zero (or a missing value) is replaced by 1.0 so normalisation
    never divides by zero; a warning is logged once per frame.
    """
    if config.flux_source == "none" or not config.normalize_by_flux:
        return 1.0

    flux: float | None = None
    if config.flux_source == "file":
        flux = flux_lookup.get(path.name)
    elif config.flux_source == "header":
        flux = _search_float(config.flux_header_regex, header_text, None)

    if flux is None or flux == 0.0:
        logger.warning(
            "No usable flux for %s (source=%s); using flux=1.0",
            path.name,
            config.flux_source,
        )
        return 1.0
    return flux


def load_flux_file(path: str | Path) -> dict[str, float]:
    """Parse an external monitor/flux file into ``{filename: flux}``.

    Expected format: one ``<filename> <flux>`` pair per line; blank lines and
    ``#`` comments are ignored. Zero flux is replaced by 1.0.
    """
    flux_data: dict[str, float] = {}
    path = Path(path)
    if not path.exists():
        logger.warning("Flux file not found: %s", path)
        return flux_data

    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2:
                try:
                    value = float(parts[1])
                except ValueError:
                    logger.debug("Skipping unparseable flux line: %r", line)
                    continue
                flux_data[parts[0]] = value if value != 0.0 else 1.0
    logger.info("Loaded flux data for %d files from %s", len(flux_data), path.name)
    return flux_data
