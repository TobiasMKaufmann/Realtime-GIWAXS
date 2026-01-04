"""
TODO:
- Make sure no data files are duplicate when provided
"""



from .plotting import PlottingMixin
from .acquisition import AcquisitionMixin
from .processing import ProcessingMixin
from .io_utils import IOUtilsMixin
from .data_models import DataFile, DataDiretory, DataModelsMixin
from .peak_analysis import PeakAnalysisMixin
from pathlib import Path

class GIWAXSPipeline(DataModelsMixin, PlottingMixin, AcquisitionMixin, ProcessingMixin, PeakAnalysisMixin, IOUtilsMixin):
    def __init__(self, sample_name, data_root, mask_file=None, calib_file=None, flux_file=None, files_dir=None, file_identifier=None, http_base=None, datadirectories=None, n_points=1500, n_azim=360, q_unit="q_A^-1"):
        # No super().__init__() needed since mixins don't have __init__
        
        self.sample_name = sample_name
        self.data_root = Path(data_root) if data_root else None
        self.sample_dir = self.data_root / sample_name if self.data_root else None
        self.input_dir = self.sample_dir / "input" if self.sample_dir else None

        if self.sample_dir.exists():
            print(f"Using existing sample directory: {self.sample_dir}")
        else:
            print(f"Creating new sample directory: {self.sample_dir}")

        assert((mask_file is not None and calib_file is not None and flux_file is not None and files_dir is not None) or http_base is not None), "Either provide local files or an HTTP base URL."

        #TODO: When running this, the files should be downloaded to some local directory
        self.http_base = http_base
        
        self.mask_file = Path(mask_file) if mask_file else None
        self.calib_file = Path(calib_file) if calib_file else None
        self.flux_file = Path(flux_file) if flux_file else None
        self.input_files_dir = Path(files_dir) if files_dir else None
        self.file_identifier = file_identifier

        # Processing parameters
        self.n_points = n_points
        self.n_azim = n_azim
        self.q_unit = q_unit
        
        # Initialize data storage
        self.flux_data = {}
        self._datadirectories = datadirectories if datadirectories is not None else {}
        self.qItime1d = {}
        self.qItime2d = {}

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

    @property
    def datadirectories(self):
        return self._datadirectories

    def run_pipeline(self):
        if self.http_base is not None:
            self.load_data_from_http(self.sample_name, self.http_base)
        else:
            self.fetch_calibration()
            self.fetch_mask()
            self.load_flux_data()
            self.load_data_from_files(self.sample_name, self.data_root, self.mask_file, self.calib_file, self.flux_file, self.input_files_dir, file_identifier=self.file_identifier)

        self.add_datadirectories("integrated_1d")
        self.integrate_2d_to_1d(self.fetched_files)
            

    