"""Lightweight logging helpers for the GIWAXS pipeline.

The package uses the standard :mod:`logging` module instead of ``print`` so that
applications embedding the pipeline can control verbosity, redirect output, and
silence the library entirely. Calling code can opt into console output with
:func:`configure_logging`.
"""

from __future__ import annotations

import logging

#: Name of the root logger for the package. Child loggers are created with
#: ``get_logger(__name__)`` so messages can be filtered per-module.
ROOT_LOGGER_NAME = "giwaxs_pipeline"


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a logger namespaced under the package root logger.

    Parameters
    ----------
    name:
        Usually ``__name__`` of the calling module. ``None`` returns the root
        package logger.
    """
    if name is None or name == ROOT_LOGGER_NAME:
        return logging.getLogger(ROOT_LOGGER_NAME)
    # Ensure everything lives under the package namespace regardless of how the
    # module was imported.
    short = name.split(".")[-1]
    return logging.getLogger(f"{ROOT_LOGGER_NAME}.{short}")


def configure_logging(level: int | str = logging.INFO) -> logging.Logger:
    """Attach a simple console handler to the package logger.

    This is a convenience for interactive/notebook use. Libraries should *not*
    call this implicitly on import; it is opt-in so we never hijack the host
    application's logging configuration.

    Parameters
    ----------
    level:
        Logging level (e.g. ``logging.DEBUG`` or ``"INFO"``).

    Returns
    -------
    logging.Logger
        The configured package logger.
    """
    logger = logging.getLogger(ROOT_LOGGER_NAME)
    logger.setLevel(level)
    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                              datefmt="%H:%M:%S")
        )
        logger.addHandler(handler)
    logger.propagate = False
    return logger
