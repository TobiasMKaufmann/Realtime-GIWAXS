"""Core data structures for integrated GIWAXS data."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from .logging_utils import get_logger

logger = get_logger(__name__)


@dataclass
class DataFile:
    """A single integrated 1D pattern plus its acquisition metadata."""

    filepath: Path
    q: np.ndarray
    I: np.ndarray
    time: datetime | None
    exposure: float
    flux: float
    polarization: float


class DataDirectory:
    """An ordered collection of :class:`DataFile` objects (a time series)."""

    def __init__(self, datafiles: Sequence[DataFile] | None = None) -> None:
        self.datafiles: list[DataFile] = list(datafiles) if datafiles is not None else []

    def add_datafiles(self, datafiles: Sequence[DataFile]) -> None:
        self.datafiles.extend(datafiles)

    def sort_by_time(self) -> None:
        self.datafiles.sort(key=lambda x: x.time if x.time else datetime.min)

    def as_arrays(self) -> dict[str, list]:
        """Return profiles as parallel lists: ``{"q": [...], "I": [...], "times": [...]}``."""
        return {
            "q": [df.q for df in self.datafiles],
            "I": [df.I for df in self.datafiles],
            "times": [df.time for df in self.datafiles],
        }

    def __len__(self) -> int:
        return len(self.datafiles)


#: Backwards-compatible alias for the historical (misspelled) class name.
DataDiretory = DataDirectory


class DataModelsMixin:
    """Pipeline mixin managing named :class:`DataDirectory` collections."""

    def add_datadirectories(self, key: str, datafiles: Sequence[DataFile] | None = None) -> None:
        if key in self._datadirectories:
            logger.info("Updating data directory for key: %s", key)
        self._datadirectories[key] = DataDirectory(datafiles)
