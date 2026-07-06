"""Azimuthal integration (2D -> 1D and cake), normalisation and baseline."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

from . import readers
from .data_models import DataFile
from .logging_utils import get_logger

logger = get_logger(__name__)


class ProcessingMixin:
    """Integration and processing methods for :class:`GIWAXSPipeline`."""

    def extract_metadata(self, image_file: Path) -> dict:
        """Extract acquisition metadata for ``image_file`` using the config."""
        return readers.extract_metadata(image_file, self.config, self.flux_data)

    def integrate_2d_to_1d(self, image_files, key: str = "integrated_1d") -> None:
        """Integrate a batch of 2D images to normalised 1D profiles.

        Results are appended to the named data directory (sorted by time) and
        cached in ``self.qItime1d``.
        """
        if not image_files:
            logger.info("No image files to integrate.")
            return
        if getattr(self, "ai", None) is None:
            logger.error("No calibration loaded; cannot integrate.")
            return

        logger.info("Integrating %d images (2D -> 1D)...", len(image_files))
        metadata_list = [self.extract_metadata(Path(f)) for f in image_files]
        metadata_list.sort(key=lambda m: m["timestamp"] or datetime.min)

        datafiles: list[DataFile] = []
        for meta in metadata_list:
            df = self._integrate_one(meta)
            if df is not None:
                datafiles.append(df)

        if key not in self._datadirectories:
            self.add_datadirectories(key)
        self._datadirectories[key].add_datafiles(datafiles)
        self._datadirectories[key].sort_by_time()
        self.qItime1d = self._datadirectories[key].as_arrays()
        logger.info("Integrated %d/%d images into '%s'.",
                    len(datafiles), len(image_files), key)

    def _integrate_one(self, meta: dict) -> DataFile | None:
        """Integrate a single image given its metadata dict. Returns ``None`` on error."""
        image_file = meta["file"]
        try:
            data = readers.read_image(image_file)
            result = self.ai.integrate1d(
                data,
                npt=self.config.n_points,
                unit=self.config.q_unit,
                mask=self.mask,
                polarization_factor=meta["polarization"],
                method=self.config.integration_method,
            )
            q, intensity = result.radial, result.intensity

            norm = 1.0
            if self.config.normalize_by_exposure:
                norm *= meta["exposure"]
            if self.config.normalize_by_flux:
                norm *= meta["flux"]
            intensity = intensity / norm if norm else intensity

            logger.debug("Integrated %s (norm=%.3g)", Path(image_file).name, norm)
            return DataFile(
                Path(image_file), q, intensity, meta["timestamp"],
                meta["exposure"], meta["flux"], meta["polarization"],
            )
        except Exception as exc:  # noqa: BLE001 - skip a bad frame, keep going
            logger.warning("Failed to integrate %s: %s", Path(image_file).name, exc)
            return None

    def integrate_2d(self, image_file: Path):
        """2D "cake" integration (q vs azimuthal angle chi) for one image.

        Returns ``(intensity, q, chi)`` or ``(None, None, None)`` on failure.
        """
        if getattr(self, "ai", None) is None:
            logger.error("No calibration loaded; cannot integrate 2D.")
            return None, None, None
        try:
            data = readers.read_image(image_file)
            meta = self.extract_metadata(Path(image_file))
            res2d = self.ai.integrate2d(
                data,
                npt_rad=self.config.n_points,
                npt_azim=self.config.n_azim,
                unit=self.config.q_unit,
                mask=self.mask,
                polarization_factor=meta["polarization"],
                method=self.config.integration_method,
            )
            return res2d.intensity, res2d.radial, res2d.azimuthal
        except Exception as exc:  # noqa: BLE001
            logger.warning("2D integration failed for %s: %s",
                          Path(image_file).name, exc)
            return None, None, None

    def als(self, I, lam: float | None = None, p: float | None = None,
            niter: int | None = None) -> np.ndarray:
        """Asymmetric Least Squares baseline (Eilers & Boelens, 2005).

        Defaults come from the active :class:`BeamlineConfig`.
        """
        lam = self.config.als_lam if lam is None else lam
        p = self.config.als_p if p is None else p
        niter = self.config.als_niter if niter is None else niter

        I = np.asarray(I, dtype=float)
        L = len(I)
        D = sparse.diags([1.0, -2.0, 1.0], [0, -1, -2], shape=(L, L - 2)).tocsc()
        DDT = lam * D.dot(D.T)
        w = np.ones(L)
        z = I
        for _ in range(niter):
            W = sparse.diags(w, 0, shape=(L, L))
            Z = (W + DDT).tocsc()
            z = spsolve(Z, w * I)
            w = p * (I > z) + (1 - p) * (I <= z)
        return z
