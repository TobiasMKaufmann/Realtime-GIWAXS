"""
Plotting utilities for GIWAXS pipeline

TODO:
- Potentially return the fig for futher customization
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import GIWAXSPipeline

import numpy as np
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from scipy.signal import find_peaks


class PlottingMixin:
    def plot_waterfall(self, offset=100, labels=False, which=slice(0, None, 1), exclude_times=None, show=False, save_path=None):
        """Waterfall plot of multiple patterns
        
        Args:
            offset: Vertical offset between curves
            labels: Whether to show labels for each curve
            which: Slice to select which patterns to plot
            exclude_times: Times to exclude from plotting
            show: If True, display plot with plt.show()
            save_path: Path to save the plot. If None, uses default path
        """
        plt.figure(figsize=(8, 6))
        cmap = plt.get_cmap('viridis')
        
        rel_times = np.array(self.qItime1d['times'][which])
        q_data = np.array(self.qItime1d['q'][which])
        I_data = np.array(self.qItime1d['I'][which])
        
        # Find indices to exclude
        if exclude_times is not None:
            exclude_times = np.array(exclude_times) if not isinstance(exclude_times, np.ndarray) else exclude_times
            # Create mask for times NOT in exclude_times
            mask = np.array([t not in exclude_times for t in rel_times])
            rel_times = rel_times[mask]
            q_data = q_data[mask]
            I_data = I_data[mask]
        
        for i, (q, I) in enumerate(zip(q_data, I_data)):
            color = cmap(i / len(q_data))
            if labels:
                plt.plot(q, I + offset * i, lw=1.2, color=color, label=f"Time {rel_times[i].strftime('%Y-%m-%d %H:%M:%S')} s")
            else:
                plt.plot(q, I + offset * i, lw=1.2, color=color)
        
        plt.xlabel(self.unit_label, fontsize=12)
        plt.ylabel('Intensity (a.u., offset)', fontsize=12)
        plt.title('Waterfall Plot', fontsize=12)
        plt.tight_layout()
        
        if save_path is not None:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            print(f"Saved: {save_path}")
        
        if show:
            plt.show()
        else:
            plt.close()


    def plot_time_q_contour(self, show=False, save_path=None):
        """Plot 2D contour map of intensity evolution: time vs q
        
        Args:
            show: If True, display plot with plt.show()
            save_path: Path to save the plot. If None, uses default path
        """
        q_profiles = self.qItime1d.get('q', [])
        I_profiles = self.qItime1d.get('I', [])
        timestamps = self.qItime1d.get('times', [])
        if not q_profiles or not I_profiles:
            print("No data to plot")
            return
        
        # Check if we have enough data points for contour plot (need at least 2)
        if len(q_profiles) < 2:
            print(f"\n{'='*60}")
            print(f"SKIPPING TIME-Q CONTOUR PLOT")
            print(f"{'='*60}")
            print(f"Need at least 2 data files for contour plot, but only have {len(q_profiles)}")
            print("Process more files to generate time-q contour visualization\n")
            return
        
        print(f"\n{'='*60}")
        print(f"GENERATING TIME-Q CONTOUR PLOT")
        print(f"{'='*60}\n")
        
        # Extract time points
        time_points = []
        for timestamp in timestamps:
            if timestamp:
                time_delta = (timestamp - timestamps[0]).total_seconds()
                time_points.append(time_delta)
            else:
                time_points.append(None)
        
        time_points = np.array(time_points)
        
        # Use first q array as reference (all should be the same from integration)
        q = q_profiles[0]
        
        # Stack intensity profiles into 2D array: (time, q)
        I_2d = np.array(I_profiles)
        
        # Replace zeros and negatives with small positive value for log scale
        I_2d_log = I_2d.copy()
        I_2d_log[I_2d_log <= 0] = I_2d[I_2d > 0].min() if np.any(I_2d > 0) else 1e-10
        
        # Create figure
        fig, ax = plt.subplots(figsize=(12, 8))
        
        # Create contour plot with log scale
        Q, T = np.meshgrid(q, time_points)        
        
        # Determine vmin and vmax for log scale
        vmin = I_2d_log[I_2d_log > 0].min()
        vmax = I_2d_log.max()
        
        # Create filled contour plot
        levels = np.logspace(np.log10(vmin), np.log10(vmax), 100)
        contour = ax.contourf(Q, T, I_2d_log, levels=levels, 
                             norm=LogNorm(vmin=vmin, vmax=vmax),
                             cmap='viridis')
        
        # Add colorbar
        cbar = plt.colorbar(contour, ax=ax, label='Intensity (a.u.)', pad=0.02)
        cbar.ax.tick_params(labelsize=10)
        
        # Labels and title
        ax.set_xlabel(self.unit_label, fontsize=14, fontweight='bold')
        ax.set_ylabel('Time (s)', fontsize=14, fontweight='bold')
        ax.set_title('Intensity Evolution: Time vs Q', fontsize=16, fontweight='bold', pad=20)
        
        # Grid
        #ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
        
        # Format
        ax.tick_params(labelsize=11)
        
        plt.tight_layout()
        
        # Save
        if save_path is not None:
            plt.savefig(save_path, dpi=200, bbox_inches='tight')
            print(f"Saved time-q contour plot: {save_path}")
        
        if show:
            plt.show()
        else:
            plt.close()
        
        # # Also create a version with contour lines
        # fig, ax = plt.subplots(figsize=(12, 8))
        
        # # Filled contours
        # contourf = ax.contourf(Q, T, I_2d_log, levels=levels,
        #                       norm=LogNorm(vmin=vmin, vmax=vmax),
        #                       cmap='viridis', alpha=0.9)
        
        # # Overlay contour lines
        # contour_lines = ax.contour(Q, T, I_2d_log, levels=10,
        #                            colors='white', linewidths=0.5, alpha=0.4)
        
        # # Colorbar
        # cbar = plt.colorbar(contourf, ax=ax, label='Intensity (a.u.)', pad=0.02)
        # cbar.ax.tick_params(labelsize=10)
        
        # # Labels
        # ax.set_xlabel(self.unit_label, fontsize=14, fontweight='bold')
        # ax.set_ylabel('Time (s)', fontsize=14, fontweight='bold')
        # ax.set_title('Intensity Evolution: Time vs Q (with contour lines)', 
        #             fontsize=16, fontweight='bold', pad=20)
        
        # #ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
        # ax.tick_params(labelsize=11)
        
        # plt.tight_layout()
        
        # if save_path is not None:
        #     # Append '_lines' suffix before extension
        #     save_path_obj = Path(save_path)
        #     output_file_lines = save_path_obj.parent / f"{save_path_obj.stem}_lines{save_path_obj.suffix}"
        #     plt.savefig(output_file_lines, dpi=200, bbox_inches='tight')
        #     print(f"Saved time-q contour plot (with lines): {output_file_lines}")
        
        # if show:
        #     plt.show()
        # else:
        #     plt.close()

    def plot_cake(self, I_2d, q_axis, chi_axis, show=False, save_path=None):
        """Plot 2D cake (azimuthal integration) visualization
        
        Args:
            I_2d: 2D intensity array
            q_axis: Q-axis values
            chi_axis: Chi (azimuthal angle) values
            show: If True, display plot with plt.show()
            save_path: Path to save the plot. If None, uses default path
        """
        fig, ax = plt.subplots(figsize=(10, 8))
            
        # Use pcolormesh for 2D plot
        # Note: I_2d shape is typically (npt_azim, npt_rad)
        # We need to handle potential zeros/negatives for log scale if desired, 
        # but linear scale is often safer for raw visualization first.
        # Let's use linear scale with robust limits.
        vmin = np.percentile(I_2d[I_2d > 0], 5) if np.any(I_2d > 0) else 0
        vmax = np.percentile(I_2d, 99)
        
        im = ax.pcolormesh(q_axis, chi_axis, I_2d, cmap='viridis', shading='auto', 
                            vmin=vmin, vmax=vmax)
        plt.colorbar(im, ax=ax, label='Intensity')
        ax.set_xlabel(self.unit_label)
        ax.set_ylabel('Chi (degrees)')
        ax.set_title('2D Integration (Cake)')
        
        if save_path is not None:
            plt.savefig(save_path, dpi=150, bbox_inches='tight')
            print(f"Saved cake plot: {save_path}")
        
        if show:
            plt.show()
        else:
            plt.close()