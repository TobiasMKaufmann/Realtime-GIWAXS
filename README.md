# giwaxs-pipeline

[![CI](https://github.com/TobiasMKaufmann/real-time-giwaxs/actions/workflows/ci.yml/badge.svg)](https://github.com/TobiasMKaufmann/real-time-giwaxs/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)

A **beamline-agnostic, real-time pipeline for time-resolved GIWAXS**
(Grazing-Incidence Wide-Angle X-ray Scattering) experiments. It turns a stream of
2D detector images into normalised 1D profiles, tracks how diffraction peaks
evolve over time, and visualises the result — either as a batch after the
experiment or **live, frame-by-frame, while data is still being collected**.

<!-- A figure such as docs/img/waterfall.png can be embedded here. -->

## Statement of need

In-situ and operando GIWAXS/WAXS experiments at synchrotron beamlines produce
hundreds to thousands of 2D detector frames per measurement, and the scientific
questions — *when does a phase appear? how does texture evolve? what is the ratio
between two reflections over time?* — require reducing those frames to 1D
profiles and tracking features across the series, ideally **fast enough to steer
the experiment**.

General-purpose tools such as [pyFAI](https://pyfai.readthedocs.io) and
[fabio](https://fabio.readthedocs.io) provide excellent low-level azimuthal
integration and file I/O, but the surrounding workflow — discovering frames,
reading per-frame metadata, normalising by exposure and incident flux, ordering
by acquisition time, integrating peaks, and producing time-resolved
visualisations — is usually re-implemented as ad-hoc, beamline-specific scripts
that are hard to reuse or reproduce.

`giwaxs-pipeline` packages that workflow into a small, documented, tested library
whose every beamline-specific assumption is isolated in a single
[`BeamlineConfig`](giwaxs_pipeline/config.py). Adapting it to a new detector,
file format, header convention or normalisation scheme is a configuration change,
not a code change. It also offers an optional real-time watcher that processes
frames as they land on disk, so the same code serves both offline analysis and
live experiment feedback.

## Features

- **2D → 1D azimuthal integration** via pyFAI, with per-frame normalisation by
  exposure time and incident flux.
- **Beamline-agnostic configuration.** File globbing, frame-number parsing,
  header metadata extraction, normalisation source, integration parameters and
  azimuthal sectors are all driven by `BeamlineConfig`. Built-in presets for
  PILATUS CBF, ESRF EDF and generic TIFF.
- **Format-agnostic I/O.** Any format fabio can read (CBF, EDF, TIFF, HDF5, …).
- **Peak tracking over time** — integrated areas (Simpson's rule), peak
  positions, and ratios between peaks, with ALS baseline subtraction
  (Eilers & Boelens 2005).
- **Visualisation** — waterfall plots, time–q contour maps, and 2D cake plots.
- **Real-time monitoring** — an optional `watchdog`-backed (or polling) watcher
  that processes new frames as they arrive.
- **State persistence** — save/load the full pipeline state to JSON.

## Installation

```bash
pip install giwaxs-pipeline           # core
pip install "giwaxs-pipeline[realtime]"  # + watchdog for live monitoring
```

From source:

```bash
git clone https://github.com/TobiasMKaufmann/real-time-giwaxs
cd real-time-giwaxs
pip install -e ".[dev]"
```

## Quick start

```python
import giwaxs_pipeline as gp

gp.configure_logging()  # optional: console progress output

pipe = gp.GIWAXSPipeline(
    sample_name="test4",
    data_root="output",
    calib_file="test4/calib/5deg.poni",   # pyFAI calibration (required)
    mask_file="test4/mask/5deg.edf",       # detector mask (optional)
    flux_file="test4/test4_mon.txt",       # monitor/flux file (optional)
    files_dir="test4/files",               # directory of 2D images
)

pipe.run_pipeline()                        # discover + integrate all frames

pipe.plot_waterfall(save_path="waterfall.png")
pipe.plot_time_q_contour(save_path="contour.png")
pipe.integrate_peaks_over_time(
    q_ranges=[(0.3, 0.6), (0.9, 1.2)],
    ratio_between=[(1, 2)],
    save_path="peaks.png",
)
```

A runnable version of this lives in [`examples/run_test4.py`](examples/run_test4.py),
using the small dataset bundled in [`test4/`](test4/).

### Adapting to your beamline

```python
from giwaxs_pipeline import GIWAXSPipeline, BeamlineConfig

cfg = BeamlineConfig(
    file_glob="*.edf",                 # detector file extension
    flux_source="header",              # read flux from the image header
    q_unit="q_nm^-1",                  # any pyFAI unit
    n_points=2000,
)
pipe = GIWAXSPipeline(..., config=cfg)
```

Configs round-trip to YAML/JSON/TOML so they can be version-controlled per
beamline:

```python
cfg.to_yaml("beamlines/sls_x06sa.yaml")
cfg = BeamlineConfig.from_file("beamlines/sls_x06sa.yaml")
cfg = BeamlineConfig.preset("esrf_edf")   # start from a built-in preset
```

See [`docs/beamline_config.md`](docs/beamline_config.md) for every field.

### Real-time monitoring

```python
from giwaxs_pipeline import GIWAXSPipeline, RealTimeWatcher

pipe = GIWAXSPipeline(..., files_dir="/data/incoming")
pipe.load_resources()
pipe.add_datadirectories("integrated_1d")

watcher = RealTimeWatcher(pipe, on_update=lambda p: p.plot_waterfall(show=True))
watcher.start()   # processes frames as they appear; uses watchdog or polling
# ... experiment runs ...
watcher.stop()
```

## Documentation

- [Beamline configuration reference](docs/beamline_config.md)
- API docstrings in each module under [`giwaxs_pipeline/`](giwaxs_pipeline/)
- Example script: [`examples/run_test4.py`](examples/run_test4.py)

## Testing

```bash
pip install -e ".[test]"
pytest
```

The suite runs the full pipeline end-to-end on the bundled `test4/` dataset.

## Community guidelines

Contributions, bug reports and feature requests are welcome — see
[CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md).
Please open an issue on the
[issue tracker](https://github.com/TobiasMKaufmann/real-time-giwaxs/issues) for
bugs or questions.

## Citing

If this software supports your research, please cite it (see
[`paper/paper.md`](paper/paper.md) and `CITATION.cff`).

## License

MIT — see [LICENSE](LICENSE).
