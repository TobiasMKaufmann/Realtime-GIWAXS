"""Beamline-agnostic configuration for the GIWAXS pipeline.

Every assumption that used to be hard-coded for a single beamline -- the image
file extension, the regular expressions used to scrape detector headers, the
normalisation strategy, integration parameters and azimuthal sector
definitions -- now lives in a single :class:`BeamlineConfig` dataclass. Adapting
the pipeline to a new instrument is therefore a matter of writing (or loading) a
config, not editing source code.

Configs can be created in Python, loaded from YAML/JSON/TOML, or selected from a
small registry of :data:`PRESETS` for known beamlines.

Example
-------
>>> from giwaxs_pipeline import BeamlineConfig
>>> cfg = BeamlineConfig(file_glob="*.edf", q_unit="q_nm^-1")
>>> cfg = BeamlineConfig.from_yaml("my_beamline.yaml")  # doctest: +SKIP
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from . import constants


@dataclass
class Sector:
    """An azimuthal sector used for anisotropy / orientation analysis.

    ``chi_min``/``chi_max`` are azimuthal angles in degrees, in the convention
    used by the calibration (pyFAI ``chi``).
    """

    name: str
    chi_min: float
    chi_max: float


def _default_sectors() -> list[Sector]:
    return [
        Sector("vertical", -20.0, 20.0),
        Sector("horizontal", 70.0, 110.0),
        Sector("full", -180.0, 180.0),
    ]


@dataclass
class BeamlineConfig:
    """All beamline- and detector-specific settings for the pipeline.

    The defaults reproduce the behaviour of the original Dectris/PILATUS CBF
    pipeline so existing data keeps working, but every field can be overridden
    for a different detector, file format or experiment.
    """

    # --- Identification ----------------------------------------------------
    name: str = "default"
    description: str = "Generic CBF/PILATUS GIWAXS configuration"

    # --- File discovery ----------------------------------------------------
    #: Glob used to find raw 2D images in the input directory. Change the
    #: extension for other detectors, e.g. ``"*.edf"``, ``"*.tif"``, ``"*.h5"``.
    file_glob: str = "*.cbf"
    #: Regex whose first capture group is an integer frame number, used to sort
    #: frames acquired in a time series. Falls back to the last number in the
    #: filename when it does not match.
    frame_number_regex: str = r"_(\d+)(?:_[A-Za-z]+)?(?:\.[A-Za-z0-9]+)?$"

    # --- Header metadata extraction ----------------------------------------
    #: fabio header key holding the free-text detector header. For Dectris CBF
    #: this is ``"_array_data.header_contents"``. Set to ``None`` to search the
    #: concatenation of all header values instead (works for many formats).
    header_key: str | None = "_array_data.header_contents"
    #: Regex (first group) for the acquisition timestamp (ISO-8601 by default).
    timestamp_regex: str = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+)"
    #: Regex (first group) for the exposure time in seconds.
    exposure_regex: str = r"Exposure_time\s+([\d.eE+-]+)\s*s"
    #: Regex (first group) for the polarization factor.
    polarization_regex: str = r"Polarization\s+([\d.eE+-]+)"
    #: Used when the corresponding header field is missing.
    default_exposure: float = 1.0
    default_polarization: float = 0.99

    # --- Normalisation -----------------------------------------------------
    #: Divide intensities by the exposure time.
    normalize_by_exposure: bool = True
    #: Divide intensities by the incident flux / monitor counts.
    normalize_by_flux: bool = True
    #: Where the per-frame flux comes from: ``"file"`` (external monitor file
    #: keyed by filename), ``"header"`` (scraped from the image header) or
    #: ``"none"``.
    flux_source: str = "file"
    #: Regex (first group) for flux when ``flux_source == "header"``.
    flux_header_regex: str = r"Flux\s+([\d.eE+-]+)"

    # --- Azimuthal integration ---------------------------------------------
    n_points: int = constants.DEFAULT_N_POINTS
    n_azim: int = constants.DEFAULT_N_AZIM
    q_unit: str = constants.DEFAULT_Q_UNIT
    integration_method: str = constants.DEFAULT_INTEGRATION_METHOD

    # --- Baseline (ALS) ----------------------------------------------------
    als_lam: float = constants.DEFAULT_ALS_LAM
    als_p: float = constants.DEFAULT_ALS_P
    als_niter: int = constants.DEFAULT_ALS_NITER

    # --- Anisotropy --------------------------------------------------------
    sectors: list[Sector] = field(default_factory=_default_sectors)

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    def __post_init__(self) -> None:
        if self.flux_source not in {"file", "header", "none"}:
            raise ValueError(
                f"flux_source must be 'file', 'header' or 'none', got {self.flux_source!r}"
            )
        if self.n_points <= 0:
            raise ValueError(f"n_points must be positive, got {self.n_points}")
        if self.n_azim <= 0:
            raise ValueError(f"n_azim must be positive, got {self.n_azim}")
        # Coerce dict sectors (e.g. loaded from YAML) into Sector objects.
        self.sectors = [
            s if isinstance(s, Sector) else Sector(**s) for s in self.sectors
        ]

    @property
    def unit_label(self) -> str:
        """Human-readable axis label for :attr:`q_unit`."""
        return constants.UNIT_LABELS.get(self.q_unit, self.q_unit)

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict[str, Any]:
        """Return a plain-dict representation suitable for YAML/JSON."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BeamlineConfig:
        """Build a config from a dict, ignoring unknown keys with a clear error."""
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown config keys: {sorted(unknown)}")
        return cls(**data)

    def to_yaml(self, path: str | Path) -> None:
        import yaml  # local import: yaml is an optional convenience dependency

        with open(path, "w") as fh:
            yaml.safe_dump(self.to_dict(), fh, sort_keys=False)

    @classmethod
    def from_yaml(cls, path: str | Path) -> BeamlineConfig:
        import yaml

        with open(path) as fh:
            return cls.from_dict(yaml.safe_load(fh))

    def to_json(self, path: str | Path) -> None:
        with open(path, "w") as fh:
            json.dump(self.to_dict(), fh, indent=2)

    @classmethod
    def from_json(cls, path: str | Path) -> BeamlineConfig:
        with open(path) as fh:
            return cls.from_dict(json.load(fh))

    @classmethod
    def from_toml(cls, path: str | Path) -> BeamlineConfig:
        import tomllib

        with open(path, "rb") as fh:
            return cls.from_dict(tomllib.load(fh))

    @classmethod
    def from_file(cls, path: str | Path) -> BeamlineConfig:
        """Load a config, dispatching on the file extension (.yaml/.json/.toml)."""
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix in {".yaml", ".yml"}:
            return cls.from_yaml(path)
        if suffix == ".json":
            return cls.from_json(path)
        if suffix == ".toml":
            return cls.from_toml(path)
        raise ValueError(f"Unsupported config format: {suffix!r}")

    @classmethod
    def preset(cls, name: str) -> BeamlineConfig:
        """Return a copy of a named built-in preset (see :data:`PRESETS`)."""
        if name not in PRESETS:
            raise KeyError(f"Unknown preset {name!r}; available: {sorted(PRESETS)}")
        return cls.from_dict(PRESETS[name])


#: Built-in presets for known detector/beamline conventions. These are starting
#: points -- copy and adjust as needed.
PRESETS: dict[str, dict[str, Any]] = {
    # Dectris PILATIS / EIGER style CBF (e.g. SLS X06SA): the defaults.
    "pilatus_cbf": dict(
        name="pilatus_cbf",
        description="Dectris PILATUS CBF mini-header (SLS/ESRF style)",
    ),
    # ESRF-style EDF images with a separate monitor file.
    "esrf_edf": dict(
        name="esrf_edf",
        description="ESRF EDF images; header scanned across all keys",
        file_glob="*.edf",
        header_key=None,
        timestamp_regex=r"(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?)",
        exposure_regex=r"(?:ExposureTime|count_time)\s*[=:]\s*([\d.eE+-]+)",
    ),
    # Generic TIFF (e.g. lab source / Perkin-Elmer) with external metadata.
    "generic_tiff": dict(
        name="generic_tiff",
        description="Generic TIFF; metadata supplied externally",
        file_glob="*.tif",
        header_key=None,
        flux_source="none",
        normalize_by_flux=False,
    ),
}
