#!/usr/bin/env python3
"""Compatibility wrapper -> delegates to `archaeo_extract.skos.build_vocab_json`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from archaeo_extract.config import ensure_utf8_stdout
from archaeo_extract.skos import build_vocab_json

if __name__ == "__main__":
    ensure_utf8_stdout()
    data = build_vocab_json()
    print("✅ SKOS JSON vocabulary updated:")
    for cat in ("Datierung", "Befund", "Fund"):
        print(f"  {cat:<10} concepts: {len(data.get(cat, []))}")
