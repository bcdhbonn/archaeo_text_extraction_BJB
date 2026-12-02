#!/usr/bin/env python3
"""OCR preprocessing & side-by-side HTML diff review (uses unified `archaeo_extract` core)."""

from __future__ import annotations

import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from archaeo_extract.config import ensure_utf8_stdout, find_pdf
from archaeo_extract.ocr_cleaner import clean_ocr_text
from archaeo_extract.pdf_reader import extract_pdf_pages


def create_ocr_review_html(raw_text: str, cleaned_text: str, output_html_path: str | Path) -> None:
    html_content = f"""<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="UTF-8">
    <title>OCR-Bereinigung: Vorschau & Review</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #0f172a; color: #f8fafc; }}
        header {{ background: #1e293b; padding: 15px 30px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #334155; }}
        h1 {{ margin: 0; font-size: 1.2rem; color: #38bdf8; }}
        .container {{ display: flex; height: calc(100vh - 65px); }}
        .pane {{ flex: 1; padding: 20px; overflow-y: auto; border-right: 1px solid #334155; }}
        .pane:last-child {{ border-right: none; }}
        h2 {{ font-size: 1rem; color: #94a3b8; margin-top: 0; border-bottom: 1px solid #334155; padding-bottom: 8px; }}
        pre {{ white-space: pre-wrap; word-break: break-word; font-family: Consolas, monospace; font-size: 0.9rem; line-height: 1.6; color: #cbd5e1; }}
        .cleaned pre {{ color: #4ade80; }}
    </style>
</head>
<body>
    <header><h1>🔍 OCR-Bereinigungs-Pipeline (Review vor Extraktion)</h1></header>
    <div class="container">
        <div class="pane"><h2>📄 Original OCR</h2><pre>{html.escape(raw_text)}</pre></div>
        <div class="pane cleaned"><h2>✨ Bereinigter Text</h2><pre>{html.escape(cleaned_text)}</pre></div>
    </div>
</body>
</html>"""
    Path(output_html_path).write_text(html_content, encoding="utf-8")


if __name__ == "__main__":
    ensure_utf8_stdout()
    if len(sys.argv) < 2:
        print("Verwendung: python OCR_Preprocessing_Pipeline.py <pdf_oder_txt> [max_pages]")
        sys.exit(1)

    target = Path(sys.argv[1])
    max_pages = int(sys.argv[2]) if len(sys.argv) > 2 else 7

    if target.suffix.lower() == ".txt" and target.is_file():
        raw_text = target.read_text(encoding="utf-8")
        cleaned_text = clean_ocr_text(raw_text, expand_epoch_abbrevs=True)
    else:
        pdf_path = find_pdf(target)
        if not pdf_path:
            print(f"❌ Datei nicht gefunden: {target}")
            sys.exit(1)
        pages = extract_pdf_pages(pdf_path, start_page=1, end_page=max_pages)
        raw_text = "\n\n".join(f"--- SEITE {p.book_page} ---\n{p.text}" for p in pages)
        cleaned_text = clean_ocr_text(raw_text, expand_epoch_abbrevs=True)

    out_html = ROOT / "OCR_Review_Preview.html"
    create_ocr_review_html(raw_text, cleaned_text, out_html)
    print(f"✅ OCR Review HTML erstellt: {out_html}")
