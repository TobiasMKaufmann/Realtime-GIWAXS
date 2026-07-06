"""End-to-end pipeline tests over the bundled test4 dataset."""

import numpy as np
import pytest


def test_requires_calibration(tmp_path):
    from giwaxs_pipeline import GIWAXSPipeline
    with pytest.raises(ValueError):
        GIWAXSPipeline(sample_name="x", calib_file=None)


def test_run_pipeline(pipeline):
    pipeline.run_pipeline()
    q = pipeline.qItime1d["q"]
    I = pipeline.qItime1d["I"]
    times = pipeline.qItime1d["times"]
    assert len(q) == 4
    assert len(I) == 4
    # Frames are time-ordered
    assert times == sorted(times)
    # q axis is monotonically increasing and physical
    assert np.all(np.diff(q[0]) > 0)
    assert q[0].min() > 0


def test_incremental_processing(pipeline, data_dir):
    """process_new_files appends to the existing series (real-time path)."""
    pipeline.load_resources()
    files = sorted((data_dir / "files").glob("*.cbf"))
    pipeline.add_datadirectories("integrated_1d")
    pipeline.process_new_files(files[:2])
    assert len(pipeline.qItime1d["q"]) == 2
    pipeline.process_new_files(files[2:])
    assert len(pipeline.qItime1d["q"]) == 4


def test_peak_integration(pipeline, tmp_path):
    pipeline.run_pipeline()
    peaks = pipeline.integrate_peaks_over_time(
        [(0.3, 0.6), (0.9, 1.2)],
        ratio_between=[(1, 2)],
        save_path=tmp_path / "peaks.png",
    )
    assert set(peaks) == {"peak_1", "peak_2"}
    assert len(peaks["peak_1"]["areas"]) == 4
    assert (tmp_path / "peaks.png").exists()


def test_als_baseline_runs_clean(pipeline, recwarn):
    pipeline.run_pipeline()
    I = pipeline.qItime1d["I"][0]
    baseline = pipeline.als(I)
    assert baseline.shape == I.shape
    # Baseline should sit at or below the signal on average
    assert np.mean(baseline) <= np.mean(I) * 1.1


def test_plots_return_figures(pipeline, tmp_path):
    pipeline.run_pipeline()
    fig = pipeline.plot_waterfall(save_path=tmp_path / "wf.png")
    assert fig is not None and (tmp_path / "wf.png").exists()
    fig = pipeline.plot_time_q_contour(save_path=tmp_path / "c.png")
    assert fig is not None and (tmp_path / "c.png").exists()


def test_cake_integration(pipeline, tmp_path):
    pipeline.run_pipeline()
    I2d, q, chi = pipeline.integrate_2d(pipeline.fetched_files[0])
    assert I2d.shape == (pipeline.config.n_azim, pipeline.config.n_points)
    fig = pipeline.plot_cake(I2d, q, chi, save_path=tmp_path / "cake.png")
    assert fig is not None and (tmp_path / "cake.png").exists()


def test_state_round_trip(pipeline, tmp_path):
    pipeline.run_pipeline()
    state = tmp_path / "state.json"
    pipeline.save_pipeline_state(state)

    from giwaxs_pipeline import GIWAXSPipeline
    restored = GIWAXSPipeline.load_pipeline_state(state)
    assert len(restored.qItime1d["q"]) == 4
    assert restored.config.q_unit == pipeline.config.q_unit
    np.testing.assert_allclose(restored.qItime1d["q"][0], pipeline.qItime1d["q"][0])
