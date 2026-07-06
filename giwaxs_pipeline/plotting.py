"""Visualisation: waterfall, time-q contour and cake plots.

Every plotting method returns its Matplotlib ``Figure`` so callers can further
customise, embed or save it. Saving and showing are optional side effects.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

from .logging_utils import get_logger

logger = get_logger(__name__)


def _finish(fig, save_path: Path | None, show: bool, dpi: int = 150):
    """Shared save/show/close logic for the plotting methods."""
    if save_path is not None:
        fig.savefig(save_path, dpi=dpi, bbox_inches="tight")
        logger.info("Saved figure: %s", save_path)
    if show:
        plt.show()
    else:
        plt.close(fig)
    return fig


class PlottingMixin:
    """Plotting methods for :class:`GIWAXSPipeline`."""

    def plot_waterfall(self, offset: float = 100, labels: bool = False,
                       which: slice = slice(0, None, 1), exclude_times=None,
                       show: bool = False, save_path: Path | None = None):
        """Stacked (waterfall) plot of 1D patterns coloured by time."""
        fig, ax = plt.subplots(figsize=(8, 6))
        cmap = plt.get_cmap("viridis")

        rel_times = np.array(self.qItime1d["times"][which], dtype=object)
        q_data = list(self.qItime1d["q"][which])
        I_data = list(self.qItime1d["I"][which])

        if exclude_times is not None:
            exclude = set(exclude_times)
            keep = [t not in exclude for t in rel_times]
            rel_times = rel_times[keep]
            q_data = [q for q, k in zip(q_data, keep) if k]
            I_data = [I for I, k in zip(I_data, keep) if k]

        n = max(len(q_data), 1)
        for i, (q, I) in enumerate(zip(q_data, I_data)):
            color = cmap(i / n)
            label = None
            if labels and rel_times[i] is not None:
                label = f"{rel_times[i].strftime('%Y-%m-%d %H:%M:%S')}"
            ax.plot(q, np.asarray(I) + offset * i, lw=1.2, color=color, label=label)

        if labels:
            ax.legend(fontsize=7, ncol=2)
        ax.set_xlabel(self.unit_label, fontsize=12)
        ax.set_ylabel("Intensity (a.u., offset)", fontsize=12)
        ax.set_title(f"Waterfall - {self.sample_name}", fontsize=12)
        fig.tight_layout()
        return _finish(fig, save_path, show)

    def plot_time_q_contour(self, show: bool = False, save_path: Path | None = None):
        """2D contour map of intensity evolution (q vs elapsed time, log colour)."""
        q_profiles = self.qItime1d.get("q", [])
        I_profiles = self.qItime1d.get("I", [])
        timestamps = self.qItime1d.get("times", [])
        if len(q_profiles) < 2:
            logger.warning("Need >= 2 profiles for a contour plot; have %d.",
                          len(q_profiles))
            return None

        t0 = timestamps[0]
        time_points = np.array([
            (t - t0).total_seconds() if t else np.nan for t in timestamps
        ])

        q = q_profiles[0]
        I_2d = np.array(I_profiles)
        positive = I_2d[I_2d > 0]
        floor = positive.min() if positive.size else 1e-10
        I_2d_log = np.where(I_2d <= 0, floor, I_2d)
        vmin, vmax = I_2d_log.min(), I_2d_log.max()

        fig, ax = plt.subplots(figsize=(12, 8))
        Q, T = np.meshgrid(q, time_points)
        levels = np.logspace(np.log10(vmin), np.log10(vmax), 100)
        contour = ax.contourf(Q, T, I_2d_log, levels=levels,
                              norm=LogNorm(vmin=vmin, vmax=vmax), cmap="viridis")
        fig.colorbar(contour, ax=ax, label="Intensity (a.u.)", pad=0.02)
        ax.set_xlabel(self.unit_label, fontsize=14)
        ax.set_ylabel("Time (s)", fontsize=14)
        ax.set_title(f"Intensity evolution: time vs q - {self.sample_name}", fontsize=15)
        fig.tight_layout()
        return _finish(fig, save_path, show, dpi=200)

    def plot_cake(self, I_2d, q_axis, chi_axis, show: bool = False,
                  save_path: Path | None = None):
        """2D "cake" plot of an azimuthal integration (q vs chi)."""
        fig, ax = plt.subplots(figsize=(10, 8))
        positive = I_2d[I_2d > 0]
        vmin = np.percentile(positive, 5) if positive.size else 0
        vmax = np.percentile(I_2d, 99)
        im = ax.pcolormesh(q_axis, chi_axis, I_2d, cmap="viridis",
                           shading="auto", vmin=vmin, vmax=vmax)
        fig.colorbar(im, ax=ax, label="Intensity")
        ax.set_xlabel(self.unit_label)
        ax.set_ylabel("χ (degrees)")
        ax.set_title(f"2D integration (cake) - {self.sample_name}")
        fig.tight_layout()
        return _finish(fig, save_path, show)
