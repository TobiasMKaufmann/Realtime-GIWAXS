"""Tests for the real-time watcher (polling backend; no watchdog required)."""

import shutil

import pytest


@pytest.fixture
def watch_pipeline(data_dir, tmp_path):
    """Pipeline pointed at an initially-empty watch directory."""
    pytest.importorskip("fabio")
    pytest.importorskip("pyFAI")
    from giwaxs_pipeline import GIWAXSPipeline

    watch_dir = tmp_path / "incoming"
    watch_dir.mkdir()
    pipe = GIWAXSPipeline(
        sample_name="test4",
        data_root=tmp_path,
        mask_file=data_dir / "mask" / "5deg.edf",
        calib_file=data_dir / "calib" / "5deg.poni",
        flux_file=data_dir / "test4_mon.txt",
        files_dir=watch_dir,
    )
    pipe.load_resources()
    pipe.add_datadirectories("integrated_1d")
    return pipe, watch_dir


def test_scan_once_picks_up_new_frames(watch_pipeline, data_dir):
    from giwaxs_pipeline.watcher import RealTimeWatcher

    pipe, watch_dir = watch_pipeline
    watcher = RealTimeWatcher(pipe, watch_dir=watch_dir)

    # Nothing yet
    assert watcher.scan_once() == []

    # Drop two frames in
    src = sorted((data_dir / "files").glob("*.cbf"))
    for f in src[:2]:
        shutil.copy(f, watch_dir / f.name)

    new = watcher.scan_once()
    assert len(new) == 2
    assert len(pipe.qItime1d["q"]) == 2

    # Re-scanning without new files does nothing
    assert watcher.scan_once() == []
    assert len(pipe.qItime1d["q"]) == 2


def test_on_update_callback(watch_pipeline, data_dir):
    from giwaxs_pipeline.watcher import RealTimeWatcher

    pipe, watch_dir = watch_pipeline
    calls = []
    watcher = RealTimeWatcher(pipe, watch_dir=watch_dir,
                              on_update=lambda p: calls.append(len(p.qItime1d["q"])))
    shutil.copy(next((data_dir / "files").glob("*.cbf")), watch_dir / "f.cbf")
    watcher.scan_once()
    assert calls == [1]
