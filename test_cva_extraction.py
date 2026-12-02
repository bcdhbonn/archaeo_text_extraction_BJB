#!/usr/bin/env python3
"""Compatibility wrapper -> delegates to `archaeo_extract.extractors.cva.CvaExtractor`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from archaeo_extract.config import ensure_utf8_stdout
from archaeo_extract.extractors import get_extractor

if __name__ == "__main__":
    ensure_utf8_stdout()
    pdf_path = Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT / "docs" / "043832385.pdf")
    start_p = int(sys.argv[2]) if len(sys.argv) > 2 else 17
    end_p = int(sys.argv[3]) if len(sys.argv) > 3 else 25

    extractor = get_extractor("cva")
    result = extractor.extract(pdf_path, start_page=start_p, end_page=end_p)
    outputs = extractor.save_outputs(result, ROOT)
    print(f"✅ CVA Extraktion abgeschlossen: {len(result.records)} Einträge")
    for k, v in outputs.items():
        print(f"   • {k}: {v}")
