from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import GIWAXSPipeline

from .data_models import DataDiretory, DataFile

from pathlib import Path
import json
import numpy as np
import pandas as pd
from typing import List, Set
import re

class NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, Path):
            return str(obj)
        return super().default(obj)

class IOUtilsMixin:
    def datafile_to_dict(self, datafile):
        d = {
            'filepath': str(datafile.filepath),
            'q': datafile.q.tolist(),
            'I': datafile.I.tolist(),
            'time': datafile.time.isoformat(),
            'exposure': datafile.exposure,
            'flux': datafile.flux,
            'polarization': datafile.polarization,
        }

        return d

    def datadirectory_to_dict(self, datadirectory):
        d = {
            'datafiles': [self.datafile_to_dict(df) for df in datadirectory.datafiles],
        }

        return d


    def save_pipeline_state(self, filepath: Path):
        d = {
            'sample_name': self.sample_name,
            'data_root': str(self.data_root),
            'sample_dir': str(self.sample_dir),
            'input_dir': str(self.input_dir),
            'mask_file': str(self.mask_file),
            'calib_file': str(self.calib_file),
            'input_files_dir': str(self.input_files_dir),
            'n_points': self.n_points,
            'n_azim': self.n_azim,
            'q_unit': self.q_unit,
            'flux_file': str(self.flux_file) if self.flux_file else None,
            'flux_data': self.flux_data.tolist() if hasattr(self.flux_data, 'tolist') else self.flux_data,
            '_datadirectories': {key: self.datadirectory_to_dict(dd) for key, dd in self._datadirectories.items()},
            'file_identifier': self.file_identifier,
            }

        with open(filepath, 'w') as f:
            json.dump(d, f, indent=4, cls=NumpyEncoder)

    @staticmethod
    def load_pipeline_state(filepath: Path):
        # Import here to avoid circular dependency
        from .core import GIWAXSPipeline
        
        with open(filepath, 'r') as f:
            d = json.load(f)
        
        pipeline = GIWAXSPipeline(
            sample_name=d['sample_name'],
            data_root=d['data_root'],
            mask_file=d['mask_file'],
            calib_file=d['calib_file'],
            flux_file=d['flux_file'],
            files_dir=d['input_files_dir'],
            file_identifier=d.get('file_identifier'),
            n_points=d['n_points'],
            n_azim=d['n_azim'],
            q_unit=d['q_unit']
        )
        
        # Restore data
        pipeline.flux_data = d['flux_data'] if isinstance(d['flux_data'], dict) else {}
        pipeline._datadirectories = {}
        
        for key, dd in d['_datadirectories'].items():
            datadirectory = DataDiretory()
            for df in dd['datafiles']:
                datafile = DataFile(
                    filepath=Path(df['filepath']),
                    q=np.array(df['q']),
                    I=np.array(df['I']),
                    time=pd.to_datetime(df['time']) if df['time'] else None,
                    exposure=df['exposure'],
                    flux=df['flux'],
                    polarization=df['polarization']
                )
                datadirectory.datafiles.append(datafile)
            pipeline._datadirectories[key] = datadirectory
        
        # Restore qItime arrays
        if 'integrated_1d' in pipeline._datadirectories:
            pipeline.qItime1d = pipeline._datadirectories['integrated_1d'].as_arrays()
        if 'integrated_2d' in pipeline._datadirectories:
            pipeline.qItime2d = pipeline._datadirectories['integrated_2d'].as_arrays()

        for key, dd in pipeline._datadirectories.items():
            print(f"Restored DataDirectory '{key}' with {len(dd.datafiles)} datafiles.")
            pipeline.fetched_files = []
            for df in dd.datafiles:
                pipeline.fetched_files.append(df.filepath)
        
        pipeline.fetch_calibration()
        pipeline.fetch_mask()
        
        return pipeline

    @staticmethod
    def extract_basename(filename: str) -> str:
        """
        Extract basename pattern from filename.
        Example: 'test4_10032.cbf' -> 'test4'
        """
        # Remove extension
        stem = Path(filename).stem
        # Remove trailing numbers (assumes pattern: basename_number)
        match = re.match(r'^(.+?)_\d+$', stem)
        if match:
            return match.group(1)
        return stem

    @staticmethod
    def get_existing_files(directory: Path, basename: str) -> Set[str]:
        """
        Get all existing files matching the basename pattern.
        
        Args:
            directory: Directory to search
            basename: Base pattern (e.g., 'test4')
        
        Returns:
            Set of filenames matching the pattern
        """
        pattern = f"{basename}_*.cbf"
        files = set(f.name for f in directory.glob(pattern))
        return files
    
    @staticmethod
    def find_new_files(directory: Path, basename: str, known_files: List[str]) -> List[str]:
        """
        Find new files in directory that match basename but aren't in known_files list.
        
        Args:
            directory: Directory to check for files
            basename: Base pattern to match (e.g., 'test4')
            known_files: List of already known filenames
        
        Returns:
            List of new filenames sorted by frame number
        """
        # Get current files in directory
        current_files = IOUtilsMixin.get_existing_files(directory, basename)
        
        # Convert known_files to set of just filenames (not full paths)
        known_set = set(Path(f).name for f in known_files)
        
        # Find new files
        new_files = current_files - known_set
        
        # Sort by frame number
        def get_frame_number(filename):
            match = re.search(r'_(\d+)\.cbf$', filename)
            return int(match.group(1)) if match else 0
        
        return sorted(list(new_files), key=get_frame_number)