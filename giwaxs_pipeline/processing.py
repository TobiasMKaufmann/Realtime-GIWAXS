from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import GIWAXSPipeline

from .data_models import DataFile

from datetime import datetime
import numpy as np
import fabio
import re
from scipy import sparse
from scipy.sparse.linalg import spsolve

class ProcessingMixin:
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
        print(f"Extracted metadata for {len(metadata_list)} files")
        
        # Sort by timestamp
        metadata_list.sort(key=lambda x: x['timestamp'] if x['timestamp'] else datetime.min)
        print(f"Sorted {len(metadata_list)} files by timestamp\n")
        
        # q_profiles = []
        # I_profiles = []
        # metadata_sorted = []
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
                # # Save 1D data with metadata
                # output_file = self.output_dir / f"{cbf_file.stem}.dat"
                # #f"{self.unit_label} I(a.u.)\n"
                # header = (f"# Timestamp: {meta['timestamp']}\n"
                #          f"# Exposure: {meta['exposure']} s\n"
                #          f"# Flux: {meta['flux']}\n"
                #          f"# Polarization: {meta['polarization']}\n"
                #          f"# Normalization: {normalization}")
                # print( f"  Saving integrated data to {output_file}")
                # print(f"Header :\n{header}\n")
                # np.savetxt(output_file, np.column_stack([q, I_normalized]),
                #           header=header, fmt="%.20f")
                
                obj = DataFile(cbf_file, q, I_normalized, meta['timestamp'], meta['exposure'], meta['flux'], meta['polarization'])
                
                # q_profiles.append(q)
                # I_profiles.append(I_normalized)
                # metadata_sorted.append(meta)
                datafiles.append(obj)
                
            except Exception as e:
                print(f"  → Error: {e}")
                continue

        print(f"DAFBAUHFGVBAUHBFAUF, {datafiles}")
        self.datadirectories["integrated_1d"].add_datafiles(datafiles)
        self.datadirectories["integrated_1d"].sort_by_time()
        self.qItime1d = self.datadirectories["integrated_1d"].as_arrays()

        
        # print(f"\nIntegrated {len(q_profiles)} files")
        # return q_profiles, I_profiles, metadata_sorted

    def integrate_2d(self, cbf_file):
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
            
            return res2d.intensity, res2d.radial, res2d.azimuthal
            
        except Exception as e:
            print(f"Error in integrate_2d analysis: {e}")
            import traceback
            traceback.print_exc()
            return None, None, None
    
    @staticmethod
    def als(I, lam=1e5, p=0.001, niter=10):
        L = len(I)
        D = sparse.diags([1, -2, 1], [0, -1, -2], shape=(L, L-2))
        w = np.ones(L)
        for i in range(niter):
            W = sparse.diags(w, 0, shape=(L, L))
            Z = W + lam * D.dot(D.T)
            z = spsolve(Z, w * I)
            w = p * (I > z) + (1 - p) * (I <= z)

        return z