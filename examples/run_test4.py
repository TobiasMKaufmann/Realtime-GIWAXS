"""End-to-end example using the bundled ``test4/`` dataset.

Run from the repository root::

    python examples/run_test4.py

It integrates the four PILATUS CBF frames, then writes a waterfall plot, a
time-q contour and a peak-integration figure into ``examples/output/``.
"""

from pathlib import Path

import giwaxs_pipeline as gp

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "test4"
OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)


def main() -> None:
    gp.configure_logging()

    pipe = gp.GIWAXSPipeline(
        sample_name="test4",
        data_root=OUT,
        calib_file=DATA / "calib" / "5deg.poni",
        mask_file=DATA / "mask" / "5deg.edf",
        flux_file=DATA / "test4_mon.txt",
        files_dir=DATA / "files",
    )

    pipe.run_pipeline()
    print(f"Integrated {len(pipe.qItime1d['q'])} frames.")

    pipe.plot_waterfall(save_path=OUT / "waterfall.png")
    pipe.plot_time_q_contour(save_path=OUT / "time_q_contour.png")
    pipe.integrate_peaks_over_time(
        q_ranges=[(0.3, 0.6), (0.9, 1.2)],
        ratio_between=[(1, 2)],
        save_path=OUT / "peaks.png",
    )
    pipe.save_pipeline_state(OUT / "state.json")
    print(f"Done. Figures written to {OUT}")


if __name__ == "__main__":
    main()
