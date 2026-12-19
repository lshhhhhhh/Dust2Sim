"""In-place developer build, using the same targets as the installable wheel."""
import os
from pathlib import Path
import runpy
import sys

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parents[1])
    sys.argv[1:] = ["build_ext", "--inplace", *sys.argv[1:]]
    runpy.run_path("setup.py", run_name="__main__")
