"""Shared pytest fixtures.

The bundled ``test4/`` dataset (4 PILATUS CBF frames + mask + .poni + monitor
file) is used as a small but real end-to-end fixture. Tests that need pyFAI/fabio
are skipped automatically if those optional dependencies are missing.
"""

import importlib.util
from pathlib import Path

import matplotlib
import pytest

matplotlib.use("Agg")  # headless plotting for CI

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "test4"

_HAVE_SCI = all(
    importlib.util.find_spec(m) is not None for m in ("fabio", "pyFAI")
)
requires_sci = pytest.mark.skipif(
    not _HAVE_SCI, reason="requires fabio and pyFAI"
)


@pytest.fixture(scope="session")
def data_dir():
    if not DATA_DIR.exists():
        pytest.skip("bundled test4 dataset not present")
    return DATA_DIR


@pytest.fixture
def pipeline(data_dir, tmp_path):
    """A fully-loaded pipeline over the test4 dataset (skips without sci deps)."""
    pytest.importorskip("fabio")
    pytest.importorskip("pyFAI")
    from giwaxs_pipeline import GIWAXSPipeline

    pipe = GIWAXSPipeline(
        sample_name="test4",
        data_root=tmp_path,
        mask_file=data_dir / "mask" / "5deg.edf",
        calib_file=data_dir / "calib" / "5deg.poni",
        flux_file=data_dir / "test4_mon.txt",
        files_dir=data_dir / "files",
    )
    return pipe
