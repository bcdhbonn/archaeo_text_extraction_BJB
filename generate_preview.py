#!/usr/bin/env python3
"""Static HTML extraction preview generator (uses unified `archaeo_extract.skos` rules)."""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from archaeo_extract.config import ensure_utf8_stdout
from archaeo_extract.skos import GLOBAL_CONCEPT_PATTERNS, extract_dating_prefix, parse_raw_fragments


def create_highlighted_html(csv_path: str | Path, raw_text_path: str | Path, html_out_path: str | Path) -> None:
    c_path, r_path = Path(csv_path), Path(raw_text_path)
    if not c_path.is_file() or not r_path.is_file():
        print(f"❌ Datei nicht gefunden: {c_path} oder {r_path}")
        return

    df = pd.read_csv(c_path, sep=";")
    raw_text = r_path.read_text(encoding="utf-8")

    fragments: list[tuple[str, str]] = []

    def add_fragment(val: str, category: str) -> None:
        for clean in parse_raw_fragments(val):
            epoch, noun_rem = extract_dating_prefix(clean)
            if epoch and noun_rem:
                fragments.append((clean.split()[0], "datierung"))
                fragments.append((noun_rem, category))
            else:
                fragments.append((clean, category))

    for _, row in df.iterrows():
        for col, cat in (
            ("massnahme_id", "aktivitaet"),
            ("befunde_roh", "befund"),
            ("funde_roh", "fund"),
            ("datierung_roh", "datierung"),
            ("ort", "ort"),
            ("autor", "autor"),
        ):
            add_fragment(str(row.get(col, "")), cat)

    spans: list[tuple[int, int, str]] = []
    for frag_text, category in fragments:
        clean_frag = frag_text.strip()
        if len(clean_frag) < 3 and clean_frag != "As":
            continue
        pat = re.compile(r"(?<![a-zA-ZäöüÄÖÜß0-9])(?:" + re.escape(clean_frag) + r")", re.IGNORECASE)
        for m in pat.finditer(raw_text):
            if not re.search(r"\b(keine|kein|ohne|keinerlei)\s+$", raw_text[: m.start()], re.IGNORECASE):
                spans.append((m.start(), m.end(), category))

    for pat_str, category, _ in GLOBAL_CONCEPT_PATTERNS:
        pat = re.compile(r"(?<![a-zA-ZäöüÄÖÜß0-9])(?:" + pat_str + r")", re.IGNORECASE)
        for m in pat.finditer(raw_text):
            if not re.search(r"\b(keine|kein|ohne|keinerlei)\s+$", raw_text[: m.start()], re.IGNORECASE):
                spans.append((m.start(), m.end(), category))

    cat_order = {"datierung": 5, "befund": 4, "fund": 3, "aktivitaet": 2, "ort": 1}
    spans.sort(key=lambda s: (s[0], -cat_order.get(s[2], 0), -(s[1] - s[0])))

    filtered: list[tuple[int, int, str]] = []
    last_end = 0
    for st, en, cat in spans:
        if st >= last_end:
            filtered.append((st, en, cat))
            last_end = en

    parts: list[str] = []
    curr = len(raw_text)
    for st, en, cat in reversed(filtered):
        parts.append(html.escape(raw_text[en:curr]))
        parts.append(f'<mark class="{cat}">{html.escape(raw_text[st:en])}</mark>')
        curr = st
    parts.append(html.escape(raw_text[:curr]))
    annotated_text = "".join(reversed(parts))

    table_rows = []
    for _, row in df.iterrows():
        table_rows.append(
            f"<tr><td><strong>S. {html.escape(str(row.get('Seitenzahl', '-')))}</strong></td>"
            f"<td><span class='badge ort'>{html.escape(str(row.get('ort', '-')))}</span><br><small>{html.escape(str(row.get('kreis', '-')))}</small></td>"
            f"<td><span class='badge aktivitaet'>{html.escape(str(row.get('massnahme_id', '-')))}</span></td>"
            f"<td><span class='badge datierung'>{html.escape(str(row.get('datierung_norm', '-')))}</span></td>"
            f"<td><span class='badge befund'>{html.escape(str(row.get('befunde_norm', '-')))}</span></td>"
            f"<td><span class='badge fund'>{html.escape(str(row.get('funde_norm', '-')))}</span></td>"
            f"<td><span class='badge autor'>{html.escape(str(row.get('autor', '-')))}</span></td></tr>"
        )

    full_html = f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>Vorschau ({c_path.name})</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 0; padding: 15px; background: #f4f6f9; height: 100vh; display: flex; flex-direction: column; }}
.main-layout {{ display: flex; gap: 15px; flex: 1; min-height: 0; }}
.pane {{ background: #fff; border-radius: 8px; padding: 15px; overflow-y: auto; flex: 1; box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
.text-content {{ white-space: pre-wrap; font-family: Georgia, serif; line-height: 1.7; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
th, td {{ padding: 8px; border-bottom: 1px solid #e2e8f0; text-align: left; vertical-align: top; }}
mark.aktivitaet, .badge.aktivitaet {{ background: #cce5ff; color: #004085; padding: 2px 5px; border-radius: 4px; }}
mark.befund, .badge.befund {{ background: #f8d7da; color: #721c24; padding: 2px 5px; border-radius: 4px; }}
mark.fund, .badge.fund {{ background: #d1e7dd; color: #0f5132; padding: 2px 5px; border-radius: 4px; }}
mark.datierung, .badge.datierung {{ background: #fff3cd; color: #664d03; padding: 2px 5px; border-radius: 4px; }}
mark.ort, .badge.ort {{ background: #e2e3e5; color: #1b1e21; padding: 2px 5px; border-radius: 4px; }}
mark.autor, .badge.autor {{ background: #e2d9f3; color: #491217; padding: 2px 5px; border-radius: 4px; }}
</style></head><body>
<h2>Archäologische Extraktions-Vorschau ({c_path.name})</h2>
<div class="main-layout">
  <div class="pane"><div class="text-content">{annotated_text}</div></div>
  <div class="pane"><table><thead><tr><th>Seite</th><th>Ort/Kreis</th><th>Maßnahme</th><th>Datierung</th><th>Befunde</th><th>Funde</th><th>Autor</th></tr></thead><tbody>{''.join(table_rows)}</tbody></table></div>
</div></body></html>"""
    Path(html_out_path).write_text(full_html, encoding="utf-8")
    print(f"✅ Preview generiert: {html_out_path}")


if __name__ == "__main__":
    ensure_utf8_stdout()
    if len(sys.argv) < 4:
        print("Verwendung: python generate_preview.py <csv_path> <raw_text_path> <html_out_path>")
        sys.exit(1)
    create_highlighted_html(sys.argv[1], sys.argv[2], sys.argv[3])
