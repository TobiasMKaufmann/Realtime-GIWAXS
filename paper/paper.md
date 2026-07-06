---
title: 'giwaxs-pipeline: A beamline-agnostic, real-time pipeline for time-resolved GIWAXS data'
tags:
  - Python
  - X-ray scattering
  - GIWAXS
  - WAXS
  - synchrotron
  - azimuthal integration
  - in-situ
  - operando
authors:
  - name: Tobias Kaufmann
    orcid: 0000-0000-0000-0000  # TODO: add ORCID
    affiliation: 1
# TODO: add any co-authors here.
affiliations:
  - name: TODO — Institution, City, Country  # TODO: add affiliation
    index: 1
date: 14 June 2026
bibliography: paper.bib
---

# Summary

Grazing-Incidence Wide-Angle X-ray Scattering (GIWAXS) is a workhorse technique
for probing the structure and orientation of thin films, with applications across
organic and perovskite photovoltaics, battery electrodes and polymer science.
In-situ and operando GIWAXS experiments at synchrotron beamlines record the
structural evolution of a sample as a *time series* of two-dimensional (2D)
detector images, often hundreds to thousands of frames per measurement.

`giwaxs-pipeline` is a Python package that reduces such a time series to
normalised one-dimensional (1D) scattering profiles, tracks how diffraction peaks
evolve over time, and visualises the result. It builds on the established
azimuthal-integration engine pyFAI [@Kieffer:2020] and the multi-format image
reader fabio [@Knudsen:2013], adding the experiment-level workflow that sits
around them: frame discovery and time ordering, per-frame metadata extraction,
normalisation by exposure time and incident flux, peak-area integration with
baseline correction, time-resolved plotting, and state persistence.

Two design choices distinguish the package. First, every beamline- and
detector-specific assumption — the image file extension, the regular expressions
used to read detector headers, the normalisation strategy, the integration
parameters and the azimuthal sector definitions — is isolated in a single
`BeamlineConfig` object, so adapting the pipeline to a new instrument is a
configuration change rather than a code change. Second, the same code path can be
driven by an optional real-time watcher that processes frames as they are written
to disk, enabling live feedback while an experiment is still running.

# Statement of need

The low-level building blocks for X-ray scattering analysis are mature and widely
used: pyFAI [@Kieffer:2020] performs fast, geometry-correct azimuthal
integration, and fabio [@Knudsen:2013] reads essentially every detector format.
What is typically *not* shared between groups is the connective workflow that a
time-resolved GIWAXS experiment needs on top of them — discovering and ordering
frames, scraping per-frame exposure/flux/timestamp metadata from detector
headers, normalising consistently, integrating selected peaks over time, and
producing waterfall and time–q visualisations. In practice this layer is
re-written as bespoke, beamline-specific scripts that are difficult to reuse,
hard to reproduce, and rarely tested.

This fragmentation has two practical costs. It slows analysis, because each new
beamtime starts from a copy-and-edit of someone's notebook; and it impedes
*online* analysis, because steering an in-situ experiment requires turning raw
frames into interpretable trends within seconds of acquisition, which ad-hoc
scripts seldom support robustly.

`giwaxs-pipeline` addresses both. By confining instrument-specific behaviour to a
serialisable `BeamlineConfig` (with built-in presets for Dectris/PILATUS CBF,
ESRF EDF and generic TIFF data, and support for any format fabio can read), a
single tested codebase serves many beamlines; configurations can be
version-controlled and shared. By exposing an incremental `process_new_files`
entry point and a `watchdog`-based [@watchdog] real-time watcher (with a polling
fallback), the same analysis runs live during acquisition. The package is aimed
at experimental scientists and beamline staff working with thin-film scattering,
and it is intended both as a ready-to-use tool and as a reusable foundation for
more specialised analyses.

# Functionality

- **Azimuthal integration** of 2D images to 1D profiles (pyFAI), with per-frame
  normalisation by exposure and incident flux, and time ordering from header
  timestamps.
- **Beamline-agnostic configuration** via `BeamlineConfig`, covering file
  discovery, header-metadata regexes, normalisation source, integration
  parameters and azimuthal sectors, serialisable to YAML/JSON/TOML.
- **Peak tracking over time** — integrated areas (Simpson's rule), peak positions
  and inter-peak ratios, with asymmetric least-squares baseline subtraction
  [@Eilers:2005].
- **Visualisation** — waterfall plots, time–q contour maps and 2D cake plots
  (Matplotlib [@Hunter:2007]).
- **Real-time monitoring** of an acquisition directory.
- **State persistence** to JSON for reproducible re-analysis.

The package depends on NumPy [@Harris:2020], SciPy [@Virtanen:2020],
pandas [@McKinney:2010], Matplotlib [@Hunter:2007], pyFAI [@Kieffer:2020] and
fabio [@Knudsen:2013]. It ships with a small example dataset and an automated
test suite that exercises the full pipeline end-to-end.

# Acknowledgements

We thank the developers of pyFAI and fabio, on which this work builds. <!-- TODO:
add funding sources and beamline/facility acknowledgements. -->

# References
