# Contributing to giwaxs-pipeline

Thanks for your interest in improving `giwaxs-pipeline`! Contributions of all
kinds — bug reports, documentation, new beamline presets, features and tests —
are welcome.

## Reporting bugs and requesting features

Please use the [GitHub issue tracker](https://github.com/TobiasMKaufmann/real-time-giwaxs/issues).
For bug reports, include:

- what you expected to happen and what actually happened,
- a minimal example (ideally using the bundled `test4/` dataset),
- your OS, Python version, and the versions of `giwaxs-pipeline`, `pyFAI` and
  `fabio` (`pip show giwaxs-pipeline pyFAI fabio`).

## Getting help / questions

Open a [Discussion or Issue](https://github.com/TobiasMKaufmann/real-time-giwaxs/issues)
with the `question` label.

## Development setup

```bash
git clone https://github.com/TobiasMKaufmann/real-time-giwaxs
cd real-time-giwaxs
pip install -e ".[dev]"
```

## Running the tests

```bash
pytest                 # full suite (uses the bundled test4/ dataset)
pytest --cov=giwaxs_pipeline
```

New features should come with tests. The test suite skips automatically if the
optional scientific dependencies (`fabio`, `pyFAI`) are unavailable.

## Code style

- We use [ruff](https://docs.astral.sh/ruff/) for linting and import sorting:
  `ruff check .` and `ruff format .`.
- Public functions and classes should have docstrings (NumPy/Google style).
- Prefer `logging` over `print`; use `giwaxs_pipeline.get_logger(__name__)`.
- Keep beamline-specific behaviour in `BeamlineConfig`, not in the processing
  code.

## Submitting changes

1. Fork the repository and create a feature branch.
2. Make your change with tests and documentation.
3. Ensure `pytest` and `ruff check .` pass.
4. Open a pull request describing the change and motivation.

By contributing, you agree that your contributions are licensed under the
project's [MIT License](LICENSE).
