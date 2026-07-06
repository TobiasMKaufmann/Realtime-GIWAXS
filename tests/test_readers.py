"""Tests for the readers module (frame numbers, flux files, metadata)."""

import pytest

from giwaxs_pipeline import BeamlineConfig, readers


@pytest.mark.parametrize("name,expected", [
    ("test4_10032.cbf", 10032),
    ("sample_0001.edf", 1),
    ("ZnSO4_1mA_P3_10232_peaks.cbf", 10232),
    ("no_numbers_here.cbf", None),
])
def test_parse_frame_number(name, expected):
    assert readers.parse_frame_number(name, BeamlineConfig()) == expected


def test_load_flux_file(tmp_path):
    f = tmp_path / "mon.txt"
    f.write_text("# comment\nframe_1.cbf 100.0\nframe_2.cbf 0\n\nframe_3.cbf 50\n")
    flux = readers.load_flux_file(f)
    assert flux["frame_1.cbf"] == 100.0
    # Zero flux is replaced by 1.0 to avoid divide-by-zero
    assert flux["frame_2.cbf"] == 1.0
    assert flux["frame_3.cbf"] == 50.0


def test_load_flux_file_missing(tmp_path):
    assert readers.load_flux_file(tmp_path / "nope.txt") == {}


def test_extract_metadata_from_cbf(data_dir):
    pytest.importorskip("fabio")
    cfg = BeamlineConfig()
    cbf = data_dir / "files" / "test4_10032.cbf"
    flux = readers.load_flux_file(data_dir / "test4_mon.txt")
    meta = readers.extract_metadata(cbf, cfg, flux)
    assert meta["timestamp"] is not None
    assert meta["exposure"] == pytest.approx(7.997, rel=1e-3)
    assert meta["polarization"] == pytest.approx(0.99, rel=1e-3)
    assert meta["flux"] == pytest.approx(36993884.0)


def test_extract_metadata_flux_from_header(data_dir):
    pytest.importorskip("fabio")
    cfg = BeamlineConfig(flux_source="header")
    cbf = data_dir / "files" / "test4_10032.cbf"
    meta = readers.extract_metadata(cbf, cfg, {})
    # Header "Flux 120.0" is used when flux_source == "header"
    assert meta["flux"] == pytest.approx(120.0)
