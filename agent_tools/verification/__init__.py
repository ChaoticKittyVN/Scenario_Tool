"""Independent, read-only workbook write verification."""

API_VERSION = 1
__version__ = "1.3.0"

from .comparison import cell_values_match, validate_comparison
from .audit import capture_prewrite, verify_backup, verify_postwrite, wait_for_owned_excel_exit

__all__ = [
    "API_VERSION", "__version__", "capture_prewrite", "verify_backup",
    "verify_postwrite", "wait_for_owned_excel_exit",
    "cell_values_match", "validate_comparison",
]
