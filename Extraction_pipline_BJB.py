#!/usr/bin/env python3
"""Compatibility wrapper -> delegates to `archaeo_extract.cli` (`extract --profile bjb`)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from archaeo_extract.cli import main

if __name__ == "__main__":
    filename = sys.argv[1] if len(sys.argv) > 1 else "1984.pdf"
    argv = ["extract", filename, "--profile", "bjb"]
    if len(sys.argv) > 3:
        argv += ["--start", sys.argv[2], "--end", sys.argv[3]]
    sys.exit(main(argv))
