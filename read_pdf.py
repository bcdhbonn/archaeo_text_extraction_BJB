#!/usr/bin/env python3
"""Compatibility wrapper -> delegates to `archaeo_extract.cli` (`read-pdf`)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from archaeo_extract.cli import main

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(main(["read-pdf", "--help"]))
    argv = ["read-pdf", sys.argv[1]]
    if len(sys.argv) > 2:
        argv += ["--start", sys.argv[2]]
    if len(sys.argv) > 3:
        argv += ["--end", sys.argv[3]]
    sys.exit(main(argv))
