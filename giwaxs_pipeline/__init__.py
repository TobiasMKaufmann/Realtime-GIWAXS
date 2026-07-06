"""GIWAXS Pipeline.

A beamline-agnostic pipeline for processing, analysing and visualising
time-resolved GIWAXS (Grazing-Incidence Wide-Angle X-ray Scattering) data:
azimuthal integration of 2D detector images to 1D profiles, peak tracking over
time, anisotropy/cake analysis and real-time monitoring of an acquisition
directory.
"""

from .config import PRESETS, BeamlineConfig, Sector
from .core import GIWAXSPipeline
from .data_models import DataDirectory, DataFile
from .logging_utils import configure_logging, get_logger
from .watcher import RealTimeWatcher

__version__ = "0.2.0"
__author__ = "Tobias Kaufmann"

__all__ = [
    "GIWAXSPipeline",
    "BeamlineConfig",
    "Sector",
    "PRESETS",
    "DataFile",
    "DataDirectory",
    "RealTimeWatcher",
    "configure_logging",
    "get_logger",
    "__version__",
]
