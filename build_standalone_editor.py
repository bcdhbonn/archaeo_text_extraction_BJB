#!/usr/bin/env python3
"""Compatibility wrapper -> delegates to `archaeo_extract.editor_builder`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from archaeo_extract.config import ensure_utf8_stdout
from archaeo_extract.editor_builder import build_standalone_editor

if __name__ == "__main__":
    ensure_utf8_stdout()
    out = build_standalone_editor()
    print(f"✅ Standalone Annotation Editor created at: {out}")
