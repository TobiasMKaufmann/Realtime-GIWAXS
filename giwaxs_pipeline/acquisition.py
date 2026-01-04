from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import GIWAXSPipeline

import re
import fabio
from urllib3 import PoolManager
from pathlib import Path
from pyFAI.integrator.azimuthal import AzimuthalIntegrator

class AcquisitionMixin:
    def load_data_from_http(self, sample_name: str, data_root: str):
        """
        Load data from an HTTP source.

        Parameters:
        - sample_name: Name of the sample to load.
        - data_root: Root URL or directory for the data.
        """
        # Implementation for loading data from HTTP
        http = PoolManager()
        return http

    def load_data_from_files(self, sample_name: str, data_root: str, mask_file: str, calib_file: str, flux_file: str, files_dir: str, file_identifier: str = None):
        """
        Load data from local files.

        Parameters:
        - sample_name: Name of the sample to load.
        - data_root: Root directory for the data.
        - mask_file: Path to the mask file.
        - calib_file: Path to the calibration file.
        - flux_file: Path to the flux file.
        - files_dir: Directory containing the data files.
        - file_identifier: Optional identifier for filtering files.
        """
        # Implementation for loading data from local files
        self.mask_file = mask_file
        self.calib_file = calib_file
        self.flux_file = flux_file
        self.files_dir = files_dir
        self.file_identifier = file_identifier

        self.fetched_files = self.fetch_data_files(self.file_identifier)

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
        
    def fetch_data_files(self, file_identifier=None, copy_dir=None) -> list[Path]:
        """Fetch list of available data files and download them (if copy_dir is specified)
        copy_dir: if specified, copy files to this directory

        Returns a list of Paths to the data files.
        If copy_dir is specified, the paths of the copied files are returned.
        """

        #---------------------------------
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
        print("\n\n\n\n\n\nfile_identifier:", file_identifier, "\n\n\n\n\n\n")
        files_list = sorted([f for f in self.input_files_dir.glob("*.cbf") if f.is_file() and (not file_identifier or file_identifier in f.name)], key=lambda f: extract_frame_number(f.name))
        if copy_dir:
            downloaded = []
            for filepath in files_list:
                dest_path = Path(copy_dir) / filepath.name
                if not dest_path.exists():
                    dest_path.write_bytes(filepath.read_bytes())
                downloaded.append(dest_path)
            print(f"Found and copied {len(downloaded)} data files from local directory")
            return downloaded
        return files_list
    
    def load_flux_data(self):
        """flux = 0 is replaced with flux = 1.0 for normalization"""
        try:
            print("Loading flux data...")
            with open(self.flux_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    parts = line.split()
                    if len(parts) >= 2:
                        filename = parts[0]
                        flux_value = float(parts[1])
                        self.flux_data[filename] = flux_value if flux_value != 0.0 else 1.0
            
            print(f"-> Loaded flux data for {len(self.flux_data)} files")
        except Exception as e:
            print(f"-> Error loading flux data: {e}")

    def fetch_mask(self):
        """Fetch and load mask file"""
        print(f"\nFetching mask from file: {self.mask_file}")
        try:
            self.mask = fabio.open(self.mask_file).data.astype(bool)
            print(f"  → Mask loaded: shape {self.mask.shape}")
        except Exception as e:
            print(f"  → Could not load mask: {e}")
            self.mask = None
    
    def fetch_calibration(self):
        """Fetch and load calibration file"""
        print(f"\nFetching calibration from file: {self.calib_file}")
        try:
            self.ai = AzimuthalIntegrator()
            self.ai.load(str(self.calib_file))
            print(f"  → Calibration loaded")
        except Exception as e:
            print(f"  → Could not load calibration: {e}")
            self.ai = None
            
    #TODO:
    def fetch_calibration_http(self, calib_name="calibration.poni"):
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

    #TODO:
    def fetch_mask_http(self, mask_name="mask.edf"):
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
    
