# Beamline configuration reference

All beamline- and detector-specific behaviour lives in a single
`BeamlineConfig` object ([`giwaxs_pipeline/config.py`](../giwaxs_pipeline/config.py)).
Adapting the pipeline to a new instrument is a configuration change, not a code
change. Configs can be built in Python or loaded from YAML/JSON/TOML.

```python
from giwaxs_pipeline import BeamlineConfig

cfg = BeamlineConfig(file_glob="*.edf", q_unit="q_nm^-1")
cfg = BeamlineConfig.from_file("examples/sls_x06sa.yaml")
cfg = BeamlineConfig.preset("esrf_edf")
```

## Fields

### File discovery

| Field | Default | Meaning |
|-------|---------|---------|
| `file_glob` | `"*.cbf"` | Glob pattern for raw 2D images. Change the extension for other detectors (`"*.edf"`, `"*.tif"`, `"*.h5"`). |
| `frame_number_regex` | `_(\d+)(?:_[A-Za-z]+)?...` | Regex whose first group is an integer frame number, used to order a time series. Falls back to the last number in the filename. |

### Header metadata extraction

| Field | Default | Meaning |
|-------|---------|---------|
| `header_key` | `_array_data.header_contents` | fabio header entry holding the free-text header (Dectris CBF). Set to `null`/`None` to scan all header values — works for EDF/TIFF/HDF5. |
| `timestamp_regex` | ISO-8601 | First group is the acquisition timestamp. |
| `exposure_regex` | `Exposure_time\s+([\d.eE+-]+)\s*s` | First group is the exposure in seconds. |
| `polarization_regex` | `Polarization\s+([\d.eE+-]+)` | First group is the polarization factor. |
| `default_exposure` | `1.0` | Used when the field is absent. |
| `default_polarization` | `0.99` | Used when the field is absent. |

### Normalisation

| Field | Default | Meaning |
|-------|---------|---------|
| `normalize_by_exposure` | `true` | Divide intensity by exposure time. |
| `normalize_by_flux` | `true` | Divide intensity by incident flux / monitor counts. |
| `flux_source` | `"file"` | `"file"` (external monitor file keyed by filename), `"header"` (scraped from the image header), or `"none"`. |
| `flux_header_regex` | `Flux\s+([\d.eE+-]+)` | First group is the flux, when `flux_source="header"`. |

A flux of zero or a missing value is replaced by `1.0` so normalisation never
divides by zero (a warning is logged).

### Azimuthal integration

| Field | Default | Meaning |
|-------|---------|---------|
| `n_points` | `1500` | Number of radial (q) bins. |
| `n_azim` | `360` | Number of azimuthal (chi) bins for 2D/cake integration. |
| `q_unit` | `"q_A^-1"` | Any pyFAI unit (`q_nm^-1`, `2th_deg`, `d_A`, …). |
| `integration_method` | `"bbox"` | pyFAI integration method. |

### Baseline (ALS)

| Field | Default | Meaning |
|-------|---------|---------|
| `als_lam` | `1e5` | Smoothness of the asymmetric-least-squares baseline. |
| `als_p` | `0.001` | Asymmetry. |
| `als_niter` | `10` | Reweighting iterations. |

### Anisotropy sectors

`sectors` is a list of `{name, chi_min, chi_max}` azimuthal windows (degrees)
used for orientation/anisotropy analysis.

## Built-in presets

| Preset | For |
|--------|-----|
| `pilatus_cbf` | Dectris PILATUS/EIGER CBF mini-header (e.g. SLS X06SA). The defaults. |
| `esrf_edf` | ESRF-style EDF images; header scanned across all keys. |
| `generic_tiff` | Generic TIFF with externally-supplied metadata; no flux normalisation. |

## Serialisation

```python
cfg.to_yaml("beamlines/my_beamline.yaml")
cfg.to_json("beamlines/my_beamline.json")
cfg = BeamlineConfig.from_file("beamlines/my_beamline.yaml")
```
