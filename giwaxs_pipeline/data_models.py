from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import GIWAXSPipeline

from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime
from pathlib import Path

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
    def __init__(self, datafiles: Optional[List[DataFile]] = None):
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
    
class DataModelsMixin:
    def add_datadirectories(self, key, datafiles=None):
        if key in self._datadirectories:
            print(f"Updating data directory for key: {key}")
        self._datadirectories[key] = DataDiretory(datafiles)

    def add_data(self, paths: List[Path], flux_file: Optional[Path] = None):
        """Add data files to the input directory from given paths
        flux = 0 is replaced with flux = 1.0 for normalization
        """

        new_flux_data = {}
        if not flux_file or not flux_file.exists():
            print(f"Flux file not found: {flux_file}")
            return
        try:
            print("Loading flux data...")
            with open(flux_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    parts = line.split()
                    if len(parts) >= 2:
                        filename = parts[0]
                        flux_value = float(parts[1])
                        new_flux_data[filename] = flux_value if flux_value != 0.0 else 1.0
            
            print(f"-> Loaded flux data for {len(new_flux_data)} files")
        except Exception as e:
            print(f"-> Error loading flux data: {e}")
        
        for p in paths:
            filename = p.name
            if filename in new_flux_data:
                self.flux_data[filename] = new_flux_data[filename]
            else:
                print(f"  ⚠ Warning: No flux data for file {filename}, setting flux=1.0")
                self.flux_data[filename] = 1.0

        _ = self.integrate_2d_to_1d(paths) 