"""Compatibility entry point; generate the current calibration set, not legacy coupons."""
from pathlib import Path
from calibration import generate
if __name__ == "__main__":
    generate(Path(__file__).parent / "calibration_output")
