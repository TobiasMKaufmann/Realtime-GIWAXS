#!/usr/bin/env python3
"""
Complete GIWAXS pipeline with API data acquisition, processing, and interactive visualization
"""

from fileinput import filename
import urllib3
import json
from pathlib import Path
import numpy as np
import fabio
from pyFAI.integrator.azimuthal import AzimuthalIntegrator
from scipy.signal import find_peaks
from scipy.optimize import curve_fit
import matplotlib.pyplot as plt
from matplotlib.widgets import Button
import warnings
import re
from datetime import datetime
from dataclasses import dataclass
from typing import List, Optional
from scipy import sparse
from scipy.integrate import simpson
from scipy.signal import find_peaks
from scipy.sparse.linalg import spsolve
warnings.filterwarnings('ignore')

try:
    from peak_identifier import PeakIdentifier
    PEAK_IDENTIFIER_AVAILABLE = True
except ImportError:
    PEAK_IDENTIFIER_AVAILABLE = False


def is_notebook():
    """Detect if code is running in a Jupyter notebook"""
    try:
        from IPython import get_ipython
        if get_ipython() is not None and 'IPKernelApp' in get_ipython().config:
            return True
    except:
        pass
    return False

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


PROMINENCE_DEFAULT = 100000e-6  # Default prominence for peak finding

@dataclass
class DataFile:
    filepath: Path
    q: List[float]
    I: List[float]
    time: datetime
    exposure: float
    flux: float
    polarization: float

class DataDiretory:
    def __init__(self, path: Path, datafiles: Optional[List[DataFile]] = None):
        self.path = path
        if not self.path.exists():
            self.path.mkdir(parents=True, exist_ok=True)
        self.datafiles = list(datafiles) if datafiles is not None else []

    def add_datafiles(self, datafiles: List[DataFile]):
        self.datafiles.extend(datafiles)

    def sort_by_time(self):
        self.datafiles.sort(key=lambda x: x.time if x.time else datetime.min)

    def as_arrays(self):
        return {
            'q': [df.q for df in self.datafiles],
            'I': [df.I for df in self.datafiles],
            'times': [df.time for df in self.datafiles]
        }


class GIWAXSPipeline:
    def __init__(self, sample_name, base_url="http://localhost:8888", data_root="data", n_points=1500, n_azim=360, q_unit="q_A^-1", mask_dir=None, calib_dir=None, files_dir=None, flux_file=None, datadirectories=None, must_contain=None):
        """
        Initialize GIWAXS pipeline for a specific sample.
        Creates or uses existing sample directory structure.
        
        Args:
            sample_name: Name of the sample (creates subfolder with this name)
            base_url: API endpoint URL
            data_root: Root directory for all sample data
        """
        self.sample_name = sample_name
        self.base_url = base_url
        self.http = urllib3.PoolManager()
        
        # Sample-specific directory structure under data/{sample_name}/
        self.data_root = Path(data_root)
        self.sample_dir = self.data_root / sample_name
        self.input_dir = self.sample_dir / "Input_2D"
        self.mask_dir = self.sample_dir / "Mask"
        self.calib_dir = self.sample_dir / "Calibrant"
        self.output_dir = self.sample_dir / "Output_1D"
        self.plot_dir = self.sample_dir / "Plots"

        self.mask_dir = mask_dir
        self.calib_dir = calib_dir
        self.files_dir = files_dir
        
        # Check if sample directory already exists
        if self.sample_dir.exists():
            print(f"Using existing sample directory: {self.sample_dir}")
        else:
            print(f"Creating new sample directory: {self.sample_dir}")
        
        # Create/ensure all subdirectories exist
        for d in [self.input_dir, self.mask_dir, self.calib_dir, 
                  self.output_dir, self.plot_dir]:
            d.mkdir(parents=True, exist_ok=True)
        
        self.n_points = n_points
        self.n_azim = n_azim
        self.q_unit = q_unit
        self.mask = None
        self.ai = None
        self.qi_min = None
        self.qi_max = None

        self.flux_file = flux_file
        self.flux_data = {}

        if self.flux_file:
            self._load_flux_data()

            self._datadirectories = datadirectories if datadirectories is not None else {}
        self.qItime1d = {}
        self.qItime2d = {}

        self.must_contain = must_contain    
        
        print(f"Sample structure ready at: {self.sample_dir}")

    @property
    def datadirectories(self):
        return self._datadirectories
    
    def add_datadirectories(self, key, value):
        if key in self._datadirectories:
            print(f"Updating data directory for key: {key}")
        self._datadirectories[key] = value
    
    def remove_datadirectories(self, key):
        if key in self._datadirectories:
            print(f"Deleting data directory for key: {key}")
            del self._datadirectories[key]

    def add_data(self, paths: List[Path], flux_file: Optional[Path] = None):
        """Add data files to the input directory from given paths"""

        flux_path = Path(self.flux_file)
        new_flux_data = {}
        if not flux_path.exists():
            print(f"Flux file not found: {flux_path}")
            return
        try:
            print("Loading flux data...")
            with open(flux_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    parts = line.split()
                    if len(parts) >= 2:
                        filename = parts[0]
                        flux_value = float(parts[1])
                        new_flux_data[filename] = flux_value
            
            print(f"-> Loaded flux data for {len(new_flux_data)} files")
        except Exception as e:
            print(f"-> Error loading flux data: {e}")

        new_paths = []
        for p in new_paths:
            dest_path = self.input_dir / p.name
            if not dest_path.exists():
                dest_path.write_bytes(p.read_bytes())
                print(f"Copied {p} to {dest_path}")
                new_paths.append(dest_path)
                if flux_file:
                    self.flux_data[p.name] = new_flux_data.get(p.name, 1.0)

            else:
                print(f"File already exists: {dest_path}")

        _ = self.integrate_2d_to_1d(new_paths)        
            

    
    @property
    def unit_label(self):
        """Return a display label for the current unit"""
        unit_map = {
            "q_A^-1": "q (Å⁻¹)",
            "q_nm^-1": "q (nm⁻¹)",
            "2th_deg": "2θ (deg)",
            "2th_rad": "2θ (rad)",
            "d_A": "d (Å)",
            "d_nm": "d (nm)"
        }
        return unit_map.get(self.q_unit, self.q_unit)
    
    def _load_flux_data(self):
        flux_path = Path(self.flux_file)
        if not flux_path.exists():
            print(f"Flux file not found: {flux_path}")
            return
        try:
            print("Loading flux data...")
            with open(flux_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    parts = line.split()
                    if len(parts) >= 2:
                        filename = parts[0]
                        flux_value = float(parts[1])
                        self.flux_data[filename] = flux_value
            
            print(f"-> Loaded flux data for {len(self.flux_data)} files")
        except Exception as e:
            print(f"-> Error loading flux data: {e}")

        
    def download_file(self, endpoint, filename, save_dir):
        """Download a file from the API"""
        url = f"{self.base_url}/{endpoint}/{filename}"
        print(f"Downloading {filename}...")
        
        try:
            response = self.http.request('GET', url)
            if response.status == 200:
                filepath = save_dir / filename
                with open(filepath, 'wb') as f:
                    f.write(response.data)
                print(f"  → Saved to {filepath}")
                return filepath
            else:
                print(f"  → Failed: HTTP {response.status}")
                return None
        except Exception as e:
            print(f"  → Error: {e}")
            return None
    
    def fetch_data_files(self, directory=None, must_contain=None):
        """Fetch list of available data files and download them"""

        if directory:
            print(f"\nFetching data files from local directory: {directory}")
            dir_path = Path(directory)
            #---------------------------------
            import re
            def extract_frame_number(filename):
                """Extract frame number from filename like 'ZnSO4_1mA_0p5mAh_P3_10232_peaks'
                
                Returns the number before '_peaks' or the last number in the filename
                """
                # Try to match number before '_peaks' (or similar suffix)
                match = re.search(r'_(\d+)(?:_peaks)?(?:\..*)?$', filename)
                if match:
                    return int(match.group(1))
                
                # Fallback: get last number in filename
                numbers = re.findall(r'\d+', filename)
                if numbers:
                    return int(numbers[-1])
                
                return None

            #---------------------------------
            print("\n\n\n\n\n\nmustcontain:", must_contain, "\n\n\n\n\n\n")
            files_list = sorted([f for f in dir_path.glob("*.cbf") if f.is_file() and (not must_contain or must_contain in f.name)], key=lambda f: extract_frame_number(f.name))
            print(files_list)
            downloaded = []
            for filepath in files_list:
                dest_path = self.input_dir /filepath.name
                if not dest_path.exists():
                    dest_path.write_bytes(filepath.read_bytes())
                downloaded.append(dest_path)
            print(f"Found and copied {len(downloaded)} data files from local directory")
            return downloaded

        print(f"\n{'='*60}")
        print(f"FETCHING DATA FOR SAMPLE: {self.sample_name}")
        print(f"{'='*60}\n")
        
        # Get file list
        try:
            response = self.http.request('GET', f"{self.base_url}/files/list")
            file_list = json.loads(response.data.decode('utf-8'))
            files = file_list.get('files', [])
            print(f"Found {len(files)} data files on server")
        except Exception as e:
            print(f"Error fetching file list: {e}")
            return []
        
        # Download data files
        downloaded = []
        for filename in files:
            filepath = self.download_file("files/data", filename, self.input_dir)
            if filepath and filepath.stat().st_size > 0:
                downloaded.append(filepath)
        
        return downloaded
    
    def fetch_mask(self, mask_name="mask.edf", directory=None):
        """Fetch and load mask file"""

        if directory:
            print(f"\nFetching mask from file: {mask_name}")
            filepath = Path(directory) / mask_name
            self.mask_filepath = filepath
            try:
                self.mask = fabio.open(filepath).data.astype(bool)
                print(f"  → Mask loaded: shape {self.mask.shape}")
            except Exception as e:
                print(f"  → Could not load mask: {e}")
                self.mask = None

            return


        print(f"\nFetching mask: {mask_name}")
        filepath = self.download_file("files/mask", mask_name, self.mask_dir)
        
        if filepath and filepath.stat().st_size > 0:
            self.mask_filepath = filepath
            try:
                self.mask = fabio.open(filepath).data.astype(bool)
                print(f"  → Mask loaded: shape {self.mask.shape}")
            except Exception as e:
                print(f"  → Could not load mask: {e}")
                self.mask = None
        else:
            print("  → Using no mask")
            self.mask = None
    
    def fetch_calibration(self, calib_name="LaB6.poni", directory=None):
        """Fetch and load calibration file"""

        if directory:
            print(f"\nFetching calibration from file: {calib_name}")
            filepath = Path(directory) / calib_name
            self.calib_filepath = filepath
            try:
                self.ai = AzimuthalIntegrator()
                self.ai.load(str(filepath))
                print(f"  → Calibration loaded")
            except Exception as e:
                print(f"  → Could not load calibration: {e}")
                self.ai = None
                
            return

        print(f"\nFetching calibration: {calib_name}")
        filepath = self.download_file("files/calibration", calib_name, self.calib_dir)
        
        if filepath and filepath.exists():
            self.calib_filepath = filepath
            try:
                self.ai = AzimuthalIntegrator()
                self.ai.load(str(filepath))
                print(f"  → Calibration loaded")
            except Exception as e:
                print(f"  → Could not load calibration: {e}")
                self.ai = None
        else:
            print("  → No calibration available")
            self.ai = None
    
    def extract_metadata(self, cbf_file):
        """Extract metadata from CBF file
        
        Args:
            cbf_file: Path to CBF file
            
        Returns:
            Dictionary with timestamp, exposure, flux, polarization
        """
        try:
            img = fabio.open(cbf_file)
            header = img.header.get('_array_data.header_contents', '')
            
            # Extract metadata using regex
            timestamp_match = re.search(r'# (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+)', header)
            exposure_match = re.search(r'# Exposure_time ([\d.]+) s', header)
            polarization_match = re.search(r'# Polarization ([\d.]+)', header)
            
            timestamp = datetime.fromisoformat(timestamp_match.group(1)) if timestamp_match else None
            exposure = float(exposure_match.group(1)) if exposure_match else 1.0
            polarization = float(polarization_match.group(1)) if polarization_match else 0.99

            flux = self.flux_data.get(cbf_file.name, None)
            
            # If flux is zero, set to 1 and print warning
            if flux is None or flux == 0.0:
                print(f"  ⚠ Flux is zero for {cbf_file.name}, using flux=1.0 for normalization")
                flux = 1.0
            
            return {
                'timestamp': timestamp,
                'exposure': exposure,
                'flux': flux,
                'polarization': polarization,
                'file': cbf_file
            }
        except Exception as e:
            print(f"  ⚠ Error extracting metadata from {cbf_file.name}: {e}")
            return {
                'timestamp': None,
                'exposure': 1.0,
                'flux': 1.0,
                'polarization': 0.99,
                'file': cbf_file
            }
    
    def integrate_2d_to_1d(self, cbf_files):
        """Convert 2D images to 1D profiles with metadata extraction and normalization"""
        print(f"\n{'='*60}")
        print(f"INTEGRATING 2D → 1D")
        print(f"{'='*60}\n")
        
        if self.ai is None:
            print("ERROR: No calibration loaded")
            return [], [], []
        
        # Extract metadata from all files
        print("Extracting metadata from files...")
        metadata_list = [self.extract_metadata(cbf_file) for cbf_file in cbf_files]
        
        # Sort by timestamp
        metadata_list.sort(key=lambda x: x['timestamp'] if x['timestamp'] else datetime.min)
        print(f"Sorted {len(metadata_list)} files by timestamp\n")
        
        q_profiles = []
        I_profiles = []
        metadata_sorted = []
        datafiles = []
        
        for meta in metadata_list:
            cbf_file = meta['file']
            try:
                print(f"Processing {cbf_file.name}...")
                print(f"  Timestamp: {meta['timestamp']}")
                print(f"  Exposure: {meta['exposure']} s, Flux: {meta['flux']}, Polarization: {meta['polarization']}")
                
                img = fabio.open(cbf_file)
                data = img.data.astype(np.float32)
                
                result = self.ai.integrate1d(
                    data,
                    npt=self.n_points,
                    unit=self.q_unit,
                    mask=self.mask,
                    polarization_factor=meta['polarization']
                )
                
                q = result.radial
                I = result.intensity
                
                normalization = meta['exposure'] * meta['flux']
                print(f"  Normalization factor (exposure * flux): {normalization:.2f}")
                I_normalized = I / normalization
                                

                # TODO: REMOVE                
                # Save 1D data with metadata
                output_file = self.output_dir / f"{cbf_file.stem}.dat"
                #f"{self.unit_label} I(a.u.)\n"
                header = (f"# Timestamp: {meta['timestamp']}\n"
                         f"# Exposure: {meta['exposure']} s\n"
                         f"# Flux: {meta['flux']}\n"
                         f"# Polarization: {meta['polarization']}\n"
                         f"# Normalization: {normalization}")
                print( f"  Saving integrated data to {output_file}")
                print(f"Header :\n{header}\n")
                np.savetxt(output_file, np.column_stack([q, I_normalized]),
                          header=header, fmt="%.20f")
                
                obj = DataFile(cbf_file, q, I_normalized, meta['timestamp'], meta['exposure'], meta['flux'], meta['polarization'])
                
                q_profiles.append(q)
                I_profiles.append(I_normalized)
                metadata_sorted.append(meta)
                datafiles.append(obj)
                
            except Exception as e:
                print(f"  → Error: {e}")
                continue

        self.datadirectories["integrated_1d"].add_datafiles(datafiles)
        self.datadirectories["integrated_1d"].sort_by_time()
        self.qItime1d = self.datadirectories["integrated_1d"].as_arrays()

        
        print(f"\nIntegrated {len(q_profiles)} files")
        return q_profiles, I_profiles, metadata_sorted
    
    def als(self, I, lam=1e5, p=0.001, niter=10):
        L = len(I)
        D = sparse.diags([1, -2, 1], [0, -1, -2], shape=(L, L-2))
        w = np.ones(L)
        for i in range(niter):
            W = sparse.diags(w, 0, shape=(L, L))
            Z = W + lam * D.dot(D.T)
            z = spsolve(Z, w * I)
            w = p * (I > z) + (1 - p) * (I <= z)

        return z


    def integrate_peaks_over_time(self, q_ranges, ratio_between=None, which=slice(0, None, 1),exclude_times=None):
        """Integrate peaks given q-ranges over time
        
        Args:
            q_ranges: List of (q_min, q_max) tuples
            ratio_between: List of tuples indicating which peaks to take ratios of
            which: Slice object to select which data points to use (default: all data)
        """
        print(f"\n{'='*60}")
        print(f"INTEGRATING PEAKS OVER TIME (Simpson's Rule)")
        print(f"{'='*60}\n")
        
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
        
        print(f"Processing {len(q_data)} data points (slice: {which})")
        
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
            print(f"Peak {idx+1}: q ∈ [{q_min:.3f}, {q_max:.3f}] Å⁻¹, avg position: {avg_peak_pos:.3f} Å⁻¹")
        
        # Compute ratios after all peaks are processed
        ratios = {}
        if ratio_between:
            for one, two in ratio_between:
                ratio_areas = peak_data[f'peak_{two}']['areas'] / peak_data[f'peak_{one}']['areas']
                ratios[f"peak_{two}/peak_{one}"] = {
                    'ratios': ratio_areas,
                    'times': time_points,
                    'peak_one': one,
                    'peak_two': two
                }
                print(f"Computed ratio: Peak {two} / Peak {one}")
        
        self._plot_peak_areas_and_overlay(peak_data, q_ranges, q_data, I_data, ratios)
        
        return peak_data
    
    def _plot_peak_areas_and_overlay(self, peak_data, q_ranges, q_data, I_data, ratios=None):
        """Create overlay plot with labeled peaks and individual peak evolution plots
        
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
        for peak_num, (peak_name, data) in enumerate(peak_data.items(), start=1):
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
        
        ax_overlay.set_xlabel('q (Å⁻¹)', fontsize=12)
        ax_overlay.set_ylabel('Intensity (a.u.)', fontsize=12)
        ax_overlay.set_title('Overlay Plot with Labeled Peak Regions', fontsize=14, fontweight='bold')
        ax_overlay.grid(True, alpha=0.3)
        
        # Individual peak evolution plots (right side)
        for idx, (peak_name, data) in enumerate(peak_data.items()):
            ax = fig.add_subplot(gs[idx, 1])
            
            peak_num = idx + 1
            q_min, q_max = data['q_range']
            
            # Plot peak area vs time
            ax.plot(data['times'], data['areas'], 'o-', 
                   color=f'C{peak_num-1}', linewidth=2, markersize=6)
            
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
            for ratio_idx, (ratio_name, ratio_data) in enumerate(ratios.items()):
                ax = fig.add_subplot(gs[n_peaks + ratio_idx, 1])
                
                peak_one = ratio_data['peak_one']
                peak_two = ratio_data['peak_two']
                
                # Plot ratio vs time
                ax.plot(ratio_data['times'], ratio_data['ratios'], 'o-', 
                       color='purple', linewidth=2, markersize=6)
                
                ax.set_xlabel('Time (s)', fontsize=11)
                ax.set_ylabel(f'Ratio', fontsize=11)
                ax.set_title(f'Ratio: Peak {peak_two} / Peak {peak_one}', 
                            fontsize=12, fontweight='bold')
                ax.grid(True, alpha=0.3)
                
                # Add ratio label in corner
                ax.text(0.05, 0.95, f'{peak_two}/{peak_one}', 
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
        
        # Save figure
        output_file = self.plot_dir / f"peak_integration_analysis_{self.must_contain}.png"
        plt.savefig(output_file, dpi=150, bbox_inches='tight')
        print(f"\nSaved peak integration analysis: {output_file}")
        plt.close()

        
    
    def gaussian(self, x, amplitude, center, width, baseline):
        """Gaussian function for peak fitting"""
        return amplitude * np.exp(-(x - center)**2 / (2 * width**2)) + baseline
    
    def fit_gaussian_to_peak(self, q, I, peak_idx, window=20):
        """Fit Gaussian to a peak region
        
        Args:
            q: q-values array
            I: intensity array
            peak_idx: index of peak
            window: points around peak to use for fitting
            
        Returns:
            Dictionary with fit parameters and area
        """
        start = max(0, peak_idx - window)
        end = min(len(q), peak_idx + window + 1)
        
        q_region = q[start:end]
        I_region = I[start:end]
        
        try:
            amplitude_guess = I[peak_idx]
            center_guess = q[peak_idx]
            width_guess = 0.05
            baseline_guess = np.min(I_region)
            
            popt, pcov = curve_fit(
                self.gaussian,
                q_region,
                I_region,
                p0=[amplitude_guess, center_guess, width_guess, baseline_guess],
                maxfev=5000
            )
            
            amplitude, center, width, baseline = popt
            
            area = amplitude * width * np.sqrt(2 * np.pi)
            
            # Calculate R-squared
            residuals = I_region - self.gaussian(q_region, *popt)
            ss_res = np.sum(residuals**2)
            ss_tot = np.sum((I_region - np.mean(I_region))**2)
            r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
            
            return {
                'amplitude': amplitude,
                'center': center,
                'width': width,
                'baseline': baseline,
                'area': area,
                'r_squared': r_squared,
                'success': True
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def find_peaks_in_profile(self, q, I, prominence=PROMINENCE_DEFAULT):
        """Find peaks in 1D profile"""
        peaks, properties = find_peaks(I, prominence=prominence, distance=20)
        print(f"  → Found {len(peaks)} peaks with prominence > {prominence}")
        return peaks, properties
    
    def integrate_peaks_over_time_old(self, q_profiles, I_profiles, metadata_list, q_tolerance=0.05):
        """Integrate peak areas over time using Gaussian fitting
        
        Args:
            q_profiles: List of q arrays
            I_profiles: List of intensity arrays
            metadata_list: List of metadata dictionaries
            q_tolerance: Tolerance for matching peak positions across frames
            
        Returns:
            Dictionary with peak evolution data
        """
        print(f"\n{'='*60}")
        print(f"INTEGRATING PEAKS OVER TIME (Gaussian Fitting)")
        print(f"{'='*60}\n")
        
        if not q_profiles:
            return {}
        # Find peaks in first frame to establish reference positions
        first_peaks, _ = self.find_peaks_in_profile(q_profiles[0], I_profiles[0])
        reference_q_positions = q_profiles[0][first_peaks]
        
        print(f"Found {len(reference_q_positions)} reference peaks in first frame")
        print(f"Reference peak positions (q): {reference_q_positions}")
        
        # Extract time points
        time_points = []
        for meta in metadata_list:
            if meta['timestamp']:
                # Calculate relative time in seconds from first timestamp
                time_delta = (meta['timestamp'] - metadata_list[0]['timestamp']).total_seconds()
                time_points.append(time_delta)
            else:
                time_points.append(None)
        
        time_points = np.array(time_points)
        
        # Track each peak over time
        peak_evolution = {}
        
        for ref_idx, ref_q in enumerate(reference_q_positions):
            peak_data = {
                'q_position': ref_q,
                'times': [],
                'areas': [],
                'amplitudes': [],
                'widths': [],
                'centers': [],
                'r_squared': []
            }
            
            print(f"\nTracking peak at q = {ref_q:.4f} Å⁻¹")
            
            for frame_idx, (q, I, meta) in enumerate(zip(q_profiles, I_profiles, metadata_list)):
                # Find closest peak to reference position
                q_diff = np.abs(q - ref_q)
                closest_idx = np.argmin(q_diff)
                
                if q_diff[closest_idx] < q_tolerance:
                    # Fit Gaussian to this peak
                    fit_result = self.fit_gaussian_to_peak(q, I, closest_idx)
                    
                    if fit_result['success']:
                        peak_data['times'].append(time_points[frame_idx])
                        peak_data['areas'].append(fit_result['area'])
                        peak_data['amplitudes'].append(fit_result['amplitude'])
                        peak_data['widths'].append(fit_result['width'])
                        peak_data['centers'].append(fit_result['center'])
                        peak_data['r_squared'].append(fit_result['r_squared'])
                        
                        if frame_idx < 3:  # Print first few for verification
                            print(f"  Frame {frame_idx}: Area={fit_result['area']:.2f}, R²={fit_result['r_squared']:.3f}")
            
            # Convert to arrays
            for key in ['times', 'areas', 'amplitudes', 'widths', 'centers', 'r_squared']:
                peak_data[key] = np.array(peak_data[key])
            
            peak_evolution[f"peak_{ref_idx}_q{ref_q:.4f}"] = peak_data
            print(f"  → Tracked across {len(peak_data['times'])} frames")
        
        return peak_evolution
    
    def plot_peak_evolution(self, peak_evolution):
        """Plot peak area evolution over time
        
        Args:
            peak_evolution: Dictionary from integrate_peaks_over_time
        """
        if not peak_evolution:
            print("No peak evolution data to plot")
            return
        
        n_peaks = len(peak_evolution)
        fig, axes = plt.subplots(n_peaks, 1, figsize=(10, 4*n_peaks))
        
        if n_peaks == 1:
            axes = [axes]
        
        for ax, (peak_name, peak_data) in zip(axes, peak_evolution.items()):
            ax.plot(peak_data['times'], peak_data['areas'], 'o-', linewidth=2, markersize=6)
            ax.set_xlabel('Time (s)', fontsize=12)
            ax.set_ylabel('Integrated Area', fontsize=12)
            ax.set_title(f"{peak_name.replace('_', ' ').title()} Evolution", fontsize=14)
            #ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        output_file = self.plot_dir / f"peak_evolution_over_time_{self.must_contain}.png"
        plt.savefig(output_file, dpi=150, bbox_inches='tight')
        print(f"\nSaved peak evolution plot: {output_file}")
        plt.close()


    def plot_waterfall(self, offset=100, labels=False, which=slice(0, None, 1), exclude_times=None):
        """Waterfall plot of multiple patterns"""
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
        
        plt.xlabel('q (Å⁻¹)', fontsize=12)
        plt.ylabel('Intensity (a.u., offset)', fontsize=12)
        plt.title('Waterfall Plot', fontsize=12)
        plt.tight_layout()
        output = self.plot_dir / f"{self.sample_name}_waterfall_{self.must_contain}.png"
        plt.savefig(output, dpi=150, bbox_inches='tight')
        plt.close()
        print(f"Saved: {output}")
    
    def plot_time_q_contour(self, q_profiles, I_profiles, timestamps):
        """Plot 2D contour map of intensity evolution: time vs q
        
        Args:
            q_profiles: List of q arrays
            I_profiles: List of intensity arrays  
            metadata_list: List of metadata dictionaries with timestamps
        """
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
        
        # Use logarithmic normalization
        from matplotlib.colors import LogNorm
        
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
        output_file = self.plot_dir / f"{self.sample_name}_time_q_contour_{self.must_contain}.png"
        plt.savefig(output_file, dpi=200, bbox_inches='tight')
        print(f"Saved time-q contour plot: {output_file}")
        plt.close()
        
        # Also create a version with contour lines
        fig, ax = plt.subplots(figsize=(12, 8))
        
        # Filled contours
        contourf = ax.contourf(Q, T, I_2d_log, levels=levels,
                              norm=LogNorm(vmin=vmin, vmax=vmax),
                              cmap='viridis', alpha=0.9)
        
        # Overlay contour lines
        contour_lines = ax.contour(Q, T, I_2d_log, levels=10,
                                   colors='white', linewidths=0.5, alpha=0.4)
        
        # Colorbar
        cbar = plt.colorbar(contourf, ax=ax, label='Intensity (a.u.)', pad=0.02)
        cbar.ax.tick_params(labelsize=10)
        
        # Labels
        ax.set_xlabel(self.unit_label, fontsize=14, fontweight='bold')
        ax.set_ylabel('Time (s)', fontsize=14, fontweight='bold')
        ax.set_title('Intensity Evolution: Time vs Q (with contour lines)', 
                    fontsize=16, fontweight='bold', pad=20)
        
        #ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
        ax.tick_params(labelsize=11)
        
        plt.tight_layout()
        
        output_file_lines = self.plot_dir / f"time_q_contour_lines_{self.must_contain}.png"
        plt.savefig(output_file_lines, dpi=200, bbox_inches='tight')
        print(f"Saved time-q contour plot (with lines): {output_file_lines}")
        plt.close()
    
    def identify_peaks(self, q, peaks, I=None, wavelength=1.54):
        """
        Identify crystal structure from detected peaks
        
        Args:
            q: q-values array
            peaks: indices of detected peaks
            I: intensity values (optional)
            wavelength: X-ray wavelength in Angstroms
        
        Returns:
            Dictionary with identification results
        """
        if not PEAK_IDENTIFIER_AVAILABLE:
            print("Peak identifier module not available")
            return None
        
        identifier = PeakIdentifier(wavelength_angstrom=wavelength)
        q_peaks = q[peaks]
        I_peaks = I[peaks] if I is not None else None
        
        results = identifier.identify_peaks(q_peaks, I_peaks, method="materials_project")
        return results
    
    def plot_1d_with_peaks(self, q, I, peaks, filename):
        """Plot 1D profile with annotated peaks"""
        fig, ax = plt.subplots(figsize=(10, 6))
        
        ax.plot(q, I, 'k-', lw=1.5, label='Intensity')
        
        for peak_idx in peaks:
            q_peak = q[peak_idx]
            I_peak = I[peak_idx]
            ax.plot(q_peak, I_peak, 'ro', markersize=8)
            ax.annotate(f'q={q_peak:.3f}', 
                       xy=(q_peak, I_peak),
                       xytext=(10, 10), textcoords='offset points',
                       fontsize=9, color='red',
                       bbox=dict(boxstyle='round,pad=0.3', facecolor='yellow', alpha=0.7),
                       arrowprops=dict(arrowstyle='->', color='red', lw=1))
        
        ax.set_xlabel(self.unit_label, fontsize=12)
        ax.set_ylabel('Intensity (a.u.)', fontsize=12)
        ax.set_title(filename, fontsize=12)
        ax.grid(alpha=0.3)
        ax.legend()
        plt.tight_layout()
        
        output = self.plot_dir / f"{filename}_peaks_{self.must_contain}.png"
        plt.savefig(output, dpi=150, bbox_inches='tight')
        plt.close()
        return output
    
    def create_interactive_carousel(self, q_profiles, I_profiles, cbf_files):
        """Create interactive carousel to navigate through chronological data"""
        print(f"\n{'='*60}")
        print(f"LAUNCHING INTERACTIVE CAROUSEL")
        print(f"{'='*60}\n")
        
        if len(q_profiles) == 0:
            print("No data to display")
            return
        
        if is_notebook():
            self._create_ipywidget_carousel(q_profiles, I_profiles, cbf_files)
        else:
            self._create_matplotlib_carousel(q_profiles, I_profiles, cbf_files)
    
    def _create_ipywidget_carousel(self, q_profiles, I_profiles, cbf_files):
        """Create carousel using ipywidgets for Jupyter notebooks"""
        try:
            from ipywidgets import interact, IntSlider
            from IPython.display import clear_output
        except ImportError:
            print("ipywidgets not available, falling back to matplotlib")
            self._create_matplotlib_carousel(q_profiles, I_profiles, cbf_files)
            return
        
        # Find peaks for all frames
        all_peaks = []
        for q, I in zip(q_profiles, I_profiles):
            peaks, _ = find_peaks(I, prominence=PROMINENCE_DEFAULT, distance=20)
            all_peaks.append(peaks)
        
        def plot_frame(frame_idx):
            """Plot a specific frame with peaks"""
            clear_output(wait=True)
            
            q = q_profiles[frame_idx]
            I = I_profiles[frame_idx]
            peaks = all_peaks[frame_idx]
            
            plt.figure(figsize=(12, 6))
            
            plt.plot(q, I, 'k-', lw=1.5)
            
            for peak_idx in peaks:
                q_peak = q[peak_idx]
                I_peak = I[peak_idx]
                plt.plot(q_peak, I_peak, 'ro', markersize=8)
                plt.annotate(f'{q_peak:.3f}', 
                           xy=(q_peak, I_peak),
                           xytext=(0, 10), textcoords='offset points',
                           fontsize=8, color='red', ha='center',
                           bbox=dict(boxstyle='round,pad=0.3', 
                                   facecolor='yellow', alpha=0.7))
            
            plt.xlabel(self.unit_label, fontsize=12)
            plt.ylabel('Intensity (a.u.)', fontsize=12)
            title = f"Frame {frame_idx + 1}/{len(q_profiles)}: {cbf_files[frame_idx].stem}"
            plt.title(title, fontsize=12, fontweight='bold')
            plt.grid(alpha=0.3)
            plt.tight_layout()
            plt.show()
        
        slider = IntSlider(
            min=0,
            max=len(q_profiles) - 1,
            step=1,
            value=0,
            description='Frame:',
            continuous_update=False
        )
        
        interact(plot_frame, frame_idx=slider)
    
    def _create_matplotlib_carousel(self, q_profiles, I_profiles, cbf_files):
        """Create carousel using matplotlib buttons for .py scripts"""
        
        class CarouselViewer:
            def __init__(self, q_data, I_data, filenames, unit_label):
                self.q_data = q_data
                self.I_data = I_data
                self.filenames = filenames
                self.unit_label = unit_label
                self.current_idx = 0
                self.n_frames = len(q_data)
                
                # Find peaks for all frames
                self.all_peaks = []
                for q, I in zip(q_data, I_data):
                    peaks, _ = find_peaks(I, prominence=PROMINENCE_DEFAULT, distance=20)
                    self.all_peaks.append(peaks)
                
                self.fig, self.ax = plt.subplots(figsize=(12, 7))
                plt.subplots_adjust(bottom=0.2)
                
                ax_prev = plt.axes([0.3, 0.05, 0.1, 0.05])
                ax_next = plt.axes([0.6, 0.05, 0.1, 0.05])
                self.btn_prev = Button(ax_prev, 'Previous')
                self.btn_next = Button(ax_next, 'Next')
                
                self.btn_prev.on_clicked(self.prev_frame)
                self.btn_next.on_clicked(self.next_frame)
                
                # Initial plot
                self.update_plot()
                
            def update_plot(self):
                self.ax.clear()
                
                q = self.q_data[self.current_idx]
                I = self.I_data[self.current_idx]
                peaks = self.all_peaks[self.current_idx]
                
                self.ax.plot(q, I, 'k-', lw=1.5)
                
                for peak_idx in peaks:
                    q_peak = q[peak_idx]
                    I_peak = I[peak_idx]
                    self.ax.plot(q_peak, I_peak, 'ro', markersize=8)
                    self.ax.annotate(f'{q_peak:.3f}', 
                                   xy=(q_peak, I_peak),
                                   xytext=(0, 10), textcoords='offset points',
                                   fontsize=8, color='red', ha='center',
                                   bbox=dict(boxstyle='round,pad=0.3', 
                                           facecolor='yellow', alpha=0.7))
                
                self.ax.set_xlabel(self.unit_label, fontsize=12)
                self.ax.set_ylabel('Intensity (a.u.)', fontsize=12)
                title = f"Frame {self.current_idx + 1}/{self.n_frames}: {self.filenames[self.current_idx].stem}"
                self.ax.set_title(title, fontsize=12, fontweight='bold')
                self.ax.grid(alpha=0.3)
                
                self.fig.canvas.draw_idle()
            
            def next_frame(self, event):
                self.current_idx = (self.current_idx + 1) % self.n_frames
                self.update_plot()
            
            def prev_frame(self, event):
                self.current_idx = (self.current_idx - 1) % self.n_frames
                self.update_plot()
            
            def show(self):
                plt.show()
        
        viewer = CarouselViewer(q_profiles, I_profiles, cbf_files, self.unit_label)
        viewer.show()

    # TODO: Normalize
    def analyze_anisotropy(self, cbf_file, peaks_q=None):
        """
        Perform detailed anisotropy analysis on a specific frame:
        1. 2D Integration (Cake plot)
        2. Angle dependence (Chi vs Intensity at peak q)
        3. Selective sector integration
        """
        print(f"\n{'='*60}")
        print(f"ANALYZING ANISOTROPY: {cbf_file.name}")
        print(f"{'='*60}\n")
        
        if self.ai is None:
            print("ERROR: No calibration loaded")
            return

        # Load data
        try:
            img = fabio.open(cbf_file)
            data = img.data.astype(np.float32)
            meta = self.extract_metadata(cbf_file)
            
            # 1. Perform 2D Integration
            print("1. Performing 2D Integration (Cake)...")
            npt_rad = self.n_points
            npt_azim = 360
            
            res2d = self.ai.integrate2d(
                data,
                npt_rad=npt_rad,
                npt_azim=npt_azim,
                unit=self.q_unit,
                mask=self.mask,
                polarization_factor=meta['polarization'],
                method='bbox'
            )
            
            I_2d, q_axis, chi_axis = res2d.intensity, res2d.radial, res2d.azimuthal
            
            # Plot Cake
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
            ax.set_title(f'2D Integration (Cake): {cbf_file.name}')
            
            output_cake = self.plot_dir / f"{cbf_file.stem}_cake_{self.must_contain}.png"
            plt.savefig(output_cake, dpi=150)
            plt.close()
            print(f"  → Saved cake plot: {output_cake}")

            # 2. Angle Dependence (Chi cuts at specific q)
            if peaks_q is not None and len(peaks_q) > 0:
                print("2. Plotting Angle Dependence (Chi cuts)...")
                fig, ax = plt.subplots(figsize=(10, 6))
                
                for q_val in peaks_q:
                    # Find nearest q index
                    idx = np.abs(q_axis - q_val).argmin()
                    # Extract chi profile (column at idx)
                    chi_profile = I_2d[:, idx]
                    
                    ax.plot(chi_axis, chi_profile, label=f'q={q_val:.3f} Å⁻¹')
                
                ax.set_xlabel('Chi (degrees)')
                ax.set_ylabel('Intensity')
                ax.set_title(f'Angle Dependence at Peak Positions: {cbf_file.name}')
                ax.legend()
                ax.grid(True, alpha=0.3)
                
                output_chi = self.plot_dir / f"{cbf_file.stem}_chi_cuts_{self.must_contain}.png"
                plt.savefig(output_chi, dpi=150)
                plt.close()
                print(f"  → Saved chi cuts: {output_chi}")

            # 3. Selective Sector Integration
            print("3. Performing Selective Sector Integration...")
            # Define sectors (adjust ranges as needed for your specific geometry)
            # Standard pyFAI chi: -180 to 180 usually.
            # Vertical: around -90 and 90? Or 0 and 180? 
            # Let's try 4 quadrants/sectors
            sectors = [
                {'name': 'Vertical', 'range': (-20, 20)},
                {'name': 'Horizontal', 'range': (70, 110)},
                {'name': 'Full', 'range': (-180, 180)}
            ]
            
            fig, ax = plt.subplots(figsize=(10, 6))
            
            for sector in sectors:
                res1d = self.ai.integrate1d(
                    data,
                    npt=self.n_points,
                    unit=self.q_unit,
                    mask=self.mask,
                    polarization_factor=meta['polarization'],
                    azimuth_range=sector['range']
                )
                
                ax.plot(res1d.radial, res1d.intensity, label=f"{sector['name']} {sector['range']}°")
                
            ax.set_xlabel(self.unit_label)
            ax.set_ylabel('Intensity')
            ax.set_title(f'Sector Integrations: {cbf_file.name}')
            ax.legend()
            ax.set_yscale('log')
            #ax.grid(True, alpha=0.3)
            
            output_sectors = self.plot_dir / f"{cbf_file.stem}_sectors_{self.must_contain}.png"
            plt.savefig(output_sectors, dpi=150)
            plt.close()
            print(f"  → Saved sector plot: {output_sectors}")
            
        except Exception as e:
            print(f"Error in anisotropy analysis: {e}")
            import traceback
            traceback.print_exc()
    
    def run_full_pipeline(self, mask_name="mask.edf", calib_name="LaB6.poni"):
        """Execute complete pipeline"""
        print(f"\n{'#'*60}")
        print(f"# GIWAXS PIPELINE")
        print(f"# SAMPLE: {self.sample_name}")
        print(f"# LOCATION: {self.sample_dir}")
        print(f"{'#'*60}\n")
        
        cbf_files = self.fetch_data_files(directory=self.files_dir, must_contain=self.must_contain)
        if not cbf_files:
            print("\nNo data files downloaded. Exiting.")
            return
        
        self.fetch_mask(mask_name, directory=self.mask_dir)
        
        self.fetch_calibration(calib_name, directory=self.calib_dir)


        self.add_datadirectories("integrated_1d", DataDiretory(self.output_dir))
        
        q_profiles, I_profiles, metadata_list = self.integrate_2d_to_1d(cbf_files)
        self.q_profiles = q_profiles
        self.I_profiles = I_profiles
        self.metadata_list = metadata_list
        
        if not q_profiles:
            print("\nNo profiles generated. Exiting.")
            return
        
        print(f"\n{'='*60}")
        print(f"GENERATING ANNOTATED PLOTS")
        print(f"{'='*60}\n")
        
        # Use sorted files from metadata
        sorted_files = [meta['file'] for meta in metadata_list]
        # for i, (q, I, cbf) in enumerate(zip(q_profiles, I_profiles, sorted_files)):
        #     peaks, _ = self.find_peaks_in_profile(q, I)
        #     output = self.plot_1d_with_peaks(q, I, peaks, cbf.stem)
        #     print(f"Saved: {output}")
        
        # Integrate peaks over time
        # peak_evolution = self.integrate_peaks_over_time(q_profiles, I_profiles, metadata_list)
        # print(f"Peak evolution data keys: {list(peak_evolution.keys())}")
        # if peak_evolution:
        #     self.plot_peak_evolution(peak_evolution)
        
        print(f"\n\n\n\n\n{self.qItime1d.keys()}\n\n\n\n\n")

        # Generate time-q contour plot
        self.plot_time_q_contour(self.qItime1d['q'], self.qItime1d['I'], self.qItime1d['times'])
        
        # Perform Anisotropy Analysis on the first frame (as an example)
        # if len(sorted_files) > 0:
        #     first_file = sorted_files[0]
        #     first_q = q_profiles[0]
        #     first_I = I_profiles[0]
        #     first_peaks, _ = self.find_peaks_in_profile(first_q, first_I)
            
        #     # Get q values for peaks
        #     peaks_q = first_q[first_peaks] if len(first_peaks) > 0 else None
            
        #     self.analyze_anisotropy(first_file, peaks_q)
        
        # if len(q_profiles) > 0 and PEAK_IDENTIFIER_AVAILABLE:
        #     print(f"\n{'='*60}")
        #     print(f"IDENTIFYING CRYSTAL STRUCTURE (First Frame)")
        #     print(f"{'='*60}\n")
            
        #     first_q = q_profiles[0]
        #     first_I = I_profiles[0]
        #     first_peaks, _ = self.find_peaks_in_profile(first_q, first_I)
            
        #     if len(first_peaks) > 0:
        #         from peak_identifier import PeakIdentifier
        #         identifier = PeakIdentifier(wavelength_angstrom=1.54)
        #         results = self.identify_peaks(first_q, first_peaks, first_I)
        #         if results:
        #             identifier.print_identification_report(results)
        
        #self.create_interactive_carousel(q_profiles, I_profiles, sorted_files)
        
        print(f"\n{'='*60}")
        print(f"PIPELINE COMPLETE - {self.sample_name}")
        print(f"{'='*60}\n")
        print(f"Sample directory: {self.sample_dir}")
        print(f"  - Raw 2D data: {self.input_dir}")
        print(f"  - Integrated 1D: {self.output_dir}")
        print(f"  - Plots: {self.plot_dir}")
        print(f"\nTo process another sample, create a new pipeline:")
        print(f"  pipeline = GIWAXSPipeline(sample_name='your_sample_name')")

    def generate_plots(self):
        self.plot_time_q_contour(self.qItime1d['q'], self.qItime1d['I'], self.qItime1d['times'])


def main():
    """
    Main entry point - demonstrates using pipeline with different samples
    
    Usage:
    1. Start the mock API server in a separate terminal:
       python mock_beamline_api.py
    
    2. Run this pipeline:
       python giwaxs_pipeline.py
    """

    pipeline = GIWAXSPipeline("test4", data_root="testfolder", mask_dir=Path(r"Z://6M//test4//mask"), calib_dir=Path(r"Z://6M//test4//calib"), files_dir=Path(r"Z://6M//test4//files"), flux_file=Path(r"Z://6M//test4//test4_mon.txt"))
    pipeline.run_full_pipeline(mask_name="5def.edf", calib_name="5deg.poni")

    print(pipeline.datadirectories["integrated_1d"].datafiles)
    
    #API_URL = "http://localhost:8888"
    #MASK_FILE = "mask.edf"
    #CALIBRATION_FILE = "LaB6.poni"
    
    # Example: Create pipeline for a specific sample
    # Each sample gets its own data/{sample_name}/ directory
    #SAMPLE_NAME = "battery_electrode_cycle1"
    
    #print(f"\nInitializing pipeline for sample: {SAMPLE_NAME}\n")
    
    # Create pipeline - automatically creates or uses existing sample directory
    #pipeline = GIWAXSPipeline(
    #    sample_name=SAMPLE_NAME,
    #    base_url=API_URL
    #)
    
    # Run the full processing pipeline
    #pipeline.run_full_pipeline(mask_name=MASK_FILE, calib_name=CALIBRATION_FILE)
    
    # Example: Create another sample (uncomment to use)
    # pipeline2 = GIWAXSPipeline(sample_name="polymer_film_150C")
    # pipeline2.run_full_pipeline(mask_name=MASK_FILE, calib_name=CALIBRATION_FILE)


if __name__ == "__main__":
    main()
