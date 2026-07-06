"""The :class:`GIWAXSPipeline` orchestrator.

``GIWAXSPipeline`` composes the acquisition, processing, plotting, peak-analysis
and I/O mixins into a single object. Beamline-specific behaviour is supplied via
a :class:`~giwaxs_pipeline.config.BeamlineConfig`; the legacy keyword arguments
(``n_points``, ``n_azim``, ``q_unit``) are still accepted and fold into a config
so existing notebooks keep working.
"""

from __future__ import annotations

from pathlib import Path

from .acquisition import AcquisitionMixin
from .config import BeamlineConfig
from .data_models import DataModelsMixin
from .io_utils import IOUtilsMixin
from .logging_utils import get_logger
from .peak_analysis import PeakAnalysisMixin
from .plotting import PlottingMixin
from .processing import ProcessingMixin

logger = get_logger(__name__)


class GIWAXSPipeline(
    DataModelsMixin,
    PlottingMixin,
    AcquisitionMixin,
    ProcessingMixin,
    PeakAnalysisMixin,
    IOUtilsMixin,
):
    """End-to-end GIWAXS time-series pipeline.

    Parameters
    ----------
    sample_name:
        Label for the sample / measurement series.
    data_root:
        Optional root directory for outputs and bookkeeping.
    mask_file, calib_file, flux_file:
        Paths to the detector mask, the pyFAI ``.poni`` calibration, and an
        external monitor/flux file. ``mask_file`` and ``flux_file`` are optional.
    files_dir:
        Directory containing the raw 2D images to process.
    file_identifier:
        Optional substring filter for selecting files in ``files_dir``.
    config:
        A :class:`BeamlineConfig`. If omitted, one is built from the
        ``n_points``/``n_azim``/``q_unit`` arguments (defaulting to the PILATUS
        CBF convention).
    n_points, n_azim, q_unit:
        Convenience overrides applied on top of ``config``.
    """

    def __init__(
        self,
        sample_name: str,
        data_root: str | Path | None = None,
        mask_file: str | Path | None = None,
        calib_file: str | Path | None = None,
        flux_file: str | Path | None = None,
        files_dir: str | Path | None = None,
        file_identifier: str | None = None,
        config: BeamlineConfig | None = None,
        datadirectories: dict | None = None,
        n_points: int | None = None,
        n_azim: int | None = None,
        q_unit: str | None = None,
    ) -> None:
        self.sample_name = sample_name
        self.data_root = Path(data_root) if data_root else None
        self.sample_dir = self.data_root / sample_name if self.data_root else None
        self.input_dir = self.sample_dir / "input" if self.sample_dir else None

        # Resolve configuration, letting explicit kwargs override the config.
        self.config = config or BeamlineConfig()
        if n_points is not None:
            self.config.n_points = n_points
        if n_azim is not None:
            self.config.n_azim = n_azim
        if q_unit is not None:
            self.config.q_unit = q_unit

        self.mask_file = Path(mask_file) if mask_file else None
        self.calib_file = Path(calib_file) if calib_file else None
        self.flux_file = Path(flux_file) if flux_file else None
        self.input_files_dir = Path(files_dir) if files_dir else None
        self.file_identifier = file_identifier

        if self.calib_file is None:
            raise ValueError(
                "A calibration file (calib_file=...) is required to integrate data."
            )

        # Data storage
        self.flux_data: dict[str, float] = {}
        self._datadirectories: dict = datadirectories if datadirectories is not None else {}
        self.qItime1d: dict = {}
        self.qItime2d: dict = {}
        self.fetched_files: list[Path] = []
        self.mask = None
        self.ai = None

    # ------------------------------------------------------------------ #
    @property
    def unit_label(self) -> str:
        """Display label for the active radial unit."""
        return self.config.unit_label

    @property
    def datadirectories(self) -> dict:
        return self._datadirectories

    # ------------------------------------------------------------------ #
    def load_resources(self) -> None:
        """Load calibration, mask and flux data (idempotent)."""
        self.fetch_calibration()
        self.fetch_mask()
        self.load_flux_data()

    def run_pipeline(self) -> GIWAXSPipeline:
        """Load resources, discover all frames and integrate them to 1D."""
        self.load_resources()
        self.fetched_files = self.fetch_data_files(self.file_identifier)
        self.add_datadirectories("integrated_1d")
        self.integrate_2d_to_1d(self.fetched_files)
        return self

    def process_new_files(self, paths) -> None:
        """Integrate newly arrived frames and append them to the time series.

        Used by :class:`~giwaxs_pipeline.watcher.RealTimeWatcher` for live
        processing, but also callable directly.
        """
        paths = [Path(p) for p in paths]
        # Refresh flux data so newly written monitor rows are picked up.
        if self.flux_file is not None:
            self.load_flux_data()
        self.integrate_2d_to_1d(paths)
        for p in paths:
            if p not in self.fetched_files:
                self.fetched_files.append(p)
