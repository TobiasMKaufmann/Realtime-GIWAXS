from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import simpson
from scipy.signal import find_peaks

from .logging_utils import get_logger

logger = get_logger(__name__)


class PeakAnalysisMixin:
    def integrate_peaks_over_time(self, q_ranges, ratio_between=None,
                                  which=slice(0, None, 1), exclude_times=None,
                                  save_path=None, show=False, **kwargs):
        """Integrate peaks over given q-ranges as a function of time.

        Args:
            q_ranges: List of ``(q_min, q_max)`` tuples defining peak windows.
            ratio_between: List of ``(i, j)`` 1-based peak index pairs whose area
                ratios should be computed.
            which: Slice selecting which time points to use (default: all).
            exclude_times: Optional iterable of timestamps to drop.

        Returns:
            Dict mapping ``peak_<n>`` to its integrated areas, times and position.
        """
        logger.info("Integrating %d peak window(s) over time (Simpson's rule).",
                    len(q_ranges))

        peak_data = {}

        q_data = self.qItime1d['q'][which]
        I_data = self.qItime1d['I'][which]
        times_data = self.qItime1d['times'][which]

        # Apply exclusion mask if needed
        if exclude_times is not None:
            # Convert to list for filtering
            exclude_times_set = set(exclude_times)
            mask = [t not in exclude_times_set for t in times_data]

            q_data = [q for q, m in zip(q_data, mask) if m]
            I_data = [I for I, m in zip(I_data, mask) if m]
            times_data = [t for t, m in zip(times_data, mask) if m]

        baselines = []
        for I in I_data:
            baseline = self.als(I)
            baselines.append(baseline)

        baselines = np.array(baselines)
        I_data = np.array(I_data) - baselines

        time_points = []
        for t in times_data:
            if t:
                time_delta = (t - times_data[0]).total_seconds()
                time_points.append(time_delta)
            else:
                time_points.append(None)
        time_points = np.array(time_points)

        logger.debug("Processing %d data points (slice: %s)", len(q_data), which)

        for idx, (q_min, q_max) in enumerate(q_ranges):
            peak_area = []
            peak_positions = []

            for q, I in zip(q_data, I_data):
                mask = (q >= q_min) & (q <= q_max)
                area = simpson(I[mask], q[mask]) if np.any(mask) else 0.0
                peak_area.append(area)

                if np.any(mask):
                    q_region = q[mask]
                    I_region = I[mask]
                    if len(I_region) > 0:
                        peak_idx = np.argmax(I_region)
                        peak_positions.append(q_region[peak_idx])
                    else:
                        peak_positions.append((q_min + q_max) / 2)
                else:
                    peak_positions.append((q_min + q_max) / 2)

            # Use the most common peak position (median)
            avg_peak_pos = np.median(peak_positions) if peak_positions else (q_min + q_max) / 2

            peak_data[f'peak_{idx+1}'] = {
                'q_range': (q_min, q_max),
                'areas': np.array(peak_area),
                'times': time_points,
                'peak_position': avg_peak_pos
            }
            logger.info("Peak %d: q in [%.3f, %.3f], avg position %.3f",
                        idx + 1, q_min, q_max, avg_peak_pos)

        # Compute ratios after all peaks are processed
        ratios = {}
        if ratio_between:
            for one, two in ratio_between:
                denom = peak_data[f'peak_{two}']['areas']
                # Guard against division by zero (peak fully absent at some times)
                ratio_areas = np.divide(
                    peak_data[f'peak_{one}']['areas'], denom,
                    out=np.full_like(denom, np.nan, dtype=float),
                    where=denom != 0,
                )
                ratios[f"peak_{one}/peak_{two}"] = {
                    'ratios': ratio_areas,
                    'times': time_points,
                    'peak_one': one,
                    'peak_two': two
                }
                logger.info("Computed ratio: peak %d / peak %d", one, two)

        self._plot_peak_areas_and_overlay(
            peak_data, q_ranges, q_data, I_data, ratios,
            save_path=save_path, show=show, **kwargs,
        )

        return peak_data

    def _plot_peak_areas_and_overlay(self, peak_data, q_ranges, q_data, I_data,
                                     ratios=None, save_path=None, show=False, **kwargs):
        """Create overlay plot with labeled peaks and individual peak evolution plots.

        Args:
            peak_data: Dictionary with peak integration data
            q_ranges: List of (q_min, q_max) tuples
            q_data: Selected q profiles (after applying slice)
            I_data: Selected intensity profiles (after applying slice)
            ratios: Dictionary with ratio data (optional)
        """
        n_peaks = len(peak_data)
        n_ratios = len(ratios) if ratios else 0
        total_plots = n_peaks + n_ratios

        # Create figure with overlay plot on left and peak evolution plots on right
        fig = plt.figure(figsize=(16, max(8, 3 * total_plots)))

        # Create grid: overlay on left, peak evolution plots stacked on right
        gs = fig.add_gridspec(total_plots, 2, width_ratios=[1.2, 1], hspace=0.3, wspace=0.3)

        # Overlay plot (left side, spanning all rows)
        ax_overlay = fig.add_subplot(gs[:, 0])

        # Get colormap for different times
        cmap = plt.get_cmap('viridis')
        n_profiles = len(q_data)

        # Plot all profiles with offset=0 (overlay)
        for i, (q, I) in enumerate(zip(q_data, I_data)):
            color = cmap(i / n_profiles)
            alpha = 0.3 + 0.5 * (i / n_profiles)  # Increasing alpha over time
            ax_overlay.plot(q, I, lw=1.0, color=color, alpha=alpha)

        # Mark and label peaks
        for peak_num, data in enumerate((d for _, d in peak_data.items()), start=1):
            q_min, q_max = data['q_range']
            peak_pos = data['peak_position']

            # Shade the q-range
            ax_overlay.axvspan(q_min, q_max, alpha=0.15, color=f'C{peak_num-1}', zorder=0)

            # Find if there's a peak in the first profile in this range
            q_first = q_data[0]
            I_first = I_data[0]
            mask = (q_first >= q_min) & (q_first <= q_max)

            if np.any(mask):
                I_region = I_first[mask]
                q_region = q_first[mask]

                # Try to find a local maximum
                if len(I_region) > 3:
                    peaks_in_region, _ = find_peaks(I_region, prominence=np.max(I_region) * 0.1)

                    if len(peaks_in_region) > 0:
                        # Use the highest peak
                        highest_peak_idx = peaks_in_region[np.argmax(I_region[peaks_in_region])]
                        label_q = q_region[highest_peak_idx]
                        label_I = I_region[highest_peak_idx]
                    else:
                        # No peak found, use center
                        label_q = peak_pos
                        center_idx = len(I_region) // 2
                        label_I = I_region[center_idx]
                else:
                    # Too few points, use center
                    label_q = peak_pos
                    label_I = np.mean(I_region) if len(I_region) > 0 else 0
            else:
                # No data in range, use center
                label_q = peak_pos
                label_I = 0

            # Add label number at peak or center
            ax_overlay.text(label_q, label_I, str(peak_num),
                          fontsize=14, fontweight='bold',
                          color=f'C{peak_num-1}',
                          ha='center', va='bottom',
                          bbox=dict(boxstyle='circle,pad=0.3',
                                  facecolor='white',
                                  edgecolor=f'C{peak_num-1}',
                                  linewidth=2, alpha=0.9))

        ax_overlay.set_xlabel(self.unit_label, fontsize=12)
        ax_overlay.set_ylabel('Intensity (a.u.)', fontsize=12)
        ax_overlay.set_title('Overlay Plot with Labeled Peak Regions',
                             fontsize=14, fontweight='bold')
        ax_overlay.grid(True, alpha=0.3)

        # Individual peak evolution plots (right side)
        for idx, data in enumerate((d for _, d in peak_data.items())):
            ax = fig.add_subplot(gs[idx, 1])

            peak_num = idx + 1
            q_min, q_max = data['q_range']

            # Plot peak area vs time
            ax.scatter(data['times'], data['areas'],
                   color=f'C{peak_num-1}', s=8)

            ax.set_xlabel('Time (s)', fontsize=11)
            ax.set_ylabel('Integrated Area', fontsize=11)
            ax.set_title(f'Peak {peak_num}: q ∈ [{q_min:.3f}, {q_max:.3f}] Å⁻¹',
                        fontsize=12, fontweight='bold')
            ax.grid(True, alpha=0.3)

            # Add peak number in corner
            ax.text(0.05, 0.95, str(peak_num),
                   transform=ax.transAxes,
                   fontsize=20, fontweight='bold',
                   color=f'C{peak_num-1}',
                   va='top', ha='left',
                   bbox=dict(boxstyle='circle,pad=0.4',
                           facecolor='white',
                           edgecolor=f'C{peak_num-1}',
                           linewidth=2))

        # Plot ratios below peak evolution plots
        if ratios:
            for ratio_idx, ratio_data in enumerate((d for _, d in ratios.items())):
                ax = fig.add_subplot(gs[n_peaks + ratio_idx, 1])

                peak_one = ratio_data['peak_one']
                peak_two = ratio_data['peak_two']

                # Plot ratio vs time
                ax.scatter(ratio_data['times'], ratio_data['ratios'],
                       color='purple', s=8)

                ax.set_xlabel('Time (s)', fontsize=11)
                ax.set_ylabel('Ratio', fontsize=11)
                ax.set_title(f'Ratio: Peak {peak_one} / Peak {peak_two}',
                            fontsize=12, fontweight='bold')
                ax.grid(True, alpha=0.3)

                if "ylim_ratio" in kwargs:
                    ax.set_ylim(kwargs["ylim_ratio"])

                # Add ratio label in corner
                ax.text(0.05, 0.95, f'{peak_one}/{peak_two}',
                       transform=ax.transAxes,
                       fontsize=14, fontweight='bold',
                       color='purple',
                       va='top', ha='left',
                       bbox=dict(boxstyle='round,pad=0.4',
                               facecolor='white',
                               edgecolor='purple',
                               linewidth=2))

        plt.suptitle(f'Peak Integration Analysis - {self.sample_name}',
                    fontsize=16, fontweight='bold', y=0.995)

        # Save/show figure
        if save_path is not None:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            logger.info("Saved peak integration analysis: %s", save_path)

        if show:
            plt.show()
        else:
            plt.close()
        return fig
