"""State persistence (save/load) and incremental file discovery helpers."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import readers
from .data_models import DataDirectory, DataFile
from .logging_utils import get_logger

logger = get_logger(__name__)


class NumpyEncoder(json.JSONEncoder):
    """JSON encoder that understands NumPy scalars/arrays and ``Path``."""

    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, Path):
            return str(obj)
        return super().default(obj)


class IOUtilsMixin:
    """Serialisation and file-discovery helpers for :class:`GIWAXSPipeline`."""

    def datafile_to_dict(self, datafile: DataFile) -> dict:
        return {
            "filepath": str(datafile.filepath),
            "q": np.asarray(datafile.q).tolist(),
            "I": np.asarray(datafile.I).tolist(),
            "time": datafile.time.isoformat() if datafile.time else None,
            "exposure": datafile.exposure,
            "flux": datafile.flux,
            "polarization": datafile.polarization,
        }

    def datadirectory_to_dict(self, datadirectory: DataDirectory) -> dict:
        return {"datafiles": [self.datafile_to_dict(df) for df in datadirectory.datafiles]}

    def save_pipeline_state(self, filepath: Path) -> None:
        """Serialise the whole pipeline (config + integrated data) to JSON."""
        state = {
            "sample_name": self.sample_name,
            "data_root": str(self.data_root) if self.data_root else None,
            "mask_file": str(self.mask_file) if self.mask_file else None,
            "calib_file": str(self.calib_file) if self.calib_file else None,
            "flux_file": str(self.flux_file) if self.flux_file else None,
            "input_files_dir": str(self.input_files_dir) if self.input_files_dir else None,
            "file_identifier": self.file_identifier,
            "config": self.config.to_dict(),
            "flux_data": self.flux_data,
            "_datadirectories": {
                key: self.datadirectory_to_dict(dd)
                for key, dd in self._datadirectories.items()
            },
        }
        with open(filepath, "w") as fh:
            json.dump(state, fh, indent=2, cls=NumpyEncoder)
        logger.info("Saved pipeline state to %s", filepath)

    @staticmethod
    def load_pipeline_state(filepath: Path) -> object:
        """Reconstruct a pipeline from a JSON state file."""
        from .config import BeamlineConfig
        from .core import GIWAXSPipeline

        with open(filepath) as fh:
            state = json.load(fh)

        config = BeamlineConfig.from_dict(state["config"]) if state.get("config") else None
        pipeline = GIWAXSPipeline(
            sample_name=state["sample_name"],
            data_root=state.get("data_root"),
            mask_file=state.get("mask_file"),
            calib_file=state.get("calib_file"),
            flux_file=state.get("flux_file"),
            files_dir=state.get("input_files_dir"),
            file_identifier=state.get("file_identifier"),
            config=config,
        )
        pipeline.flux_data = state.get("flux_data") or {}
        pipeline._datadirectories = {}
        for key, dd in state["_datadirectories"].items():
            directory = DataDirectory()
            for df in dd["datafiles"]:
                directory.datafiles.append(DataFile(
                    filepath=Path(df["filepath"]),
                    q=np.array(df["q"]),
                    I=np.array(df["I"]),
                    time=pd.to_datetime(df["time"]).to_pydatetime() if df["time"] else None,
                    exposure=df["exposure"],
                    flux=df["flux"],
                    polarization=df["polarization"],
                ))
            pipeline._datadirectories[key] = directory

        if "integrated_1d" in pipeline._datadirectories:
            pipeline.qItime1d = pipeline._datadirectories["integrated_1d"].as_arrays()
        pipeline.fetched_files = [
            df.filepath for dd in pipeline._datadirectories.values() for df in dd.datafiles
        ]
        logger.info("Restored pipeline with %d data directories",
                    len(pipeline._datadirectories))
        return pipeline

    # ------------------------------------------------------------------ #
    # Incremental discovery (used by the real-time watcher)
    # ------------------------------------------------------------------ #
    def get_existing_files(self, directory: Path) -> set[str]:
        """Filenames in ``directory`` matching the configured glob."""
        return {f.name for f in Path(directory).glob(self.config.file_glob)}

    def find_new_files(self, directory: Path, known_files: list[str]) -> list[str]:
        """New filenames in ``directory`` not in ``known_files``, sorted by frame number."""
        known = {Path(f).name for f in known_files}
        new = self.get_existing_files(directory) - known
        return sorted(new, key=lambda f: readers.parse_frame_number(f, self.config) or 0)
