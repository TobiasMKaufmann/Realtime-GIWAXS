"""Discovery and loading of raw data, calibration, mask and flux files."""

from __future__ import annotations

from pathlib import Path

from . import readers
from .logging_utils import get_logger

logger = get_logger(__name__)


class AcquisitionMixin:
    """File discovery and resource loading for :class:`GIWAXSPipeline`."""

    def fetch_data_files(
        self,
        file_identifier: str | None = None,
        copy_dir: Path | None = None,
    ) -> list[Path]:
        """Find raw 2D images in the input directory, sorted by frame number.

        Parameters
        ----------
        file_identifier:
            Optional substring; only filenames containing it are kept.
        copy_dir:
            If given, copy the matched files there and return the new paths.
        """
        if self.input_files_dir is None:
            logger.warning("No input directory configured.")
            return []

        files = [
            f for f in self.input_files_dir.glob(self.config.file_glob)
            if f.is_file() and (not file_identifier or file_identifier in f.name)
        ]
        files.sort(key=lambda f: (
            readers.parse_frame_number(f.name, self.config) or 0, f.name
        ))
        logger.info("Found %d data file(s) matching '%s' in %s",
                    len(files), self.config.file_glob, self.input_files_dir)

        if copy_dir is not None:
            copy_dir = Path(copy_dir)
            copy_dir.mkdir(parents=True, exist_ok=True)
            copied = []
            for src in files:
                dest = copy_dir / src.name
                if not dest.exists():
                    dest.write_bytes(src.read_bytes())
                copied.append(dest)
            logger.info("Copied %d data file(s) to %s", len(copied), copy_dir)
            return copied
        return files

    def load_flux_data(self) -> None:
        """Load the external monitor/flux file into ``self.flux_data``."""
        if self.flux_file is None:
            logger.info("No flux file configured; normalisation will use flux=1.0.")
            self.flux_data = {}
            return
        self.flux_data = readers.load_flux_file(self.flux_file)

    def fetch_mask(self) -> None:
        """Load the detector mask (any fabio format) into ``self.mask``."""
        if self.mask_file is None:
            self.mask = None
            return
        try:
            import fabio
            self.mask = fabio.open(str(self.mask_file)).data.astype(bool)
            logger.info("Mask loaded: shape %s", self.mask.shape)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not load mask %s: %s", self.mask_file, exc)
            self.mask = None

    def fetch_calibration(self) -> None:
        """Load the pyFAI calibration (.poni) into ``self.ai``."""
        if self.calib_file is None:
            self.ai = None
            return
        try:
            from pyFAI.integrator.azimuthal import AzimuthalIntegrator
            self.ai = AzimuthalIntegrator()
            self.ai.load(str(self.calib_file))
            logger.info("Calibration loaded from %s", self.calib_file)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not load calibration %s: %s", self.calib_file, exc)
            self.ai = None
