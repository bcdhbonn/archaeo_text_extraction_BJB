"""Automatic Roman-Epoch Chapter Slicer & Filter for Bonner Jahrbücher (1970–2014).

Full BJB "Ausgrabungen, Funde und Befunde" / "Jahresbericht" PDFs contain all
archaeological epochs (Paleolithic, Neolithic, Bronze Age, Iron Age, Roman,
Frankish/Merovingian, Medieval, Modern). This module scans a PDF locally with
PyMuPDF (< 0.5 s, zero API cost) and slices out ONLY the Roman section
(`Römische Zeit` / `Römerzeit` / `Römische Kaiserzeit`), handling 1970s–2010s
OCR umlaut & spacing artifacts (`Romische Zeit`, `Rbmische Zeit`, `R ö m i s c h e  Z e i t`).

For purely alphabetical volumes without epoch chapters, it falls back to a
fast local Roman-signal filter per page/segment.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

# OCR-tolerant compact patterns (matched against whitespace-stripped lowercase lines)
# Handles 1970s OCR umlaut glitches: ö -> o/ö/0/b/e/d/6 (e.g. "Romische Zeit", "Rbmische Zeit", "Rd mis che Zeit", "R 6 mis ch e Zeit")
_ROMAN_HEADING_COMPACT_RE = re.compile(
    r"^(?:[\d\.\-\–\—/]+)?(?:hallstatt-?undlat[eè]nezeit/)?r[oö0bed6]mische(?:kaiser)?zeit(?:/[a-zäöüß]+)?(?:[\d\.\-\–\—]+)?$"
    r"|^(?:[\d\.\-\–\—/]+)?r[oö0bed6]merzeit(?:[\d\.\-\–\—]+)?$",
    re.IGNORECASE,
)

# Standalone inline heading inside a page (e.g. "Römische Zeit", "RÖMISCHE ZEIT", "Rbmische Zeit", "Rd mis che Zeit")
_ROMAN_INLINE_RE = re.compile(
    r"^\s*(?:(?:\d{2,4}\s+)?(?:Hallstatt-\s*und\s+Lat[eè]nezeit\s*/\s*)?)?"
    r"R\s*[oö0bed6]\s*m\s*i\s*s\s*c\s*h\s*e\s+(?:K\s*a\s*i\s*s\s*e\s*r\s*)?Z\s*e\s*i\s*t"
    r"(?:\s*\d{2,4})?\s*$",
    re.IGNORECASE,
)

# Next major epoch after Roman (marks the end of the Roman chapter)
_POST_ROMAN_INLINE_RE = re.compile(
    r"^\s*(?:\d{2,4}\s+)?"
    r"(?:"
    r"Fr\s*[aäde]\s*n\s*k\s*i\s*s\s*c\s*h\s*e\s+Z\s*e\s*i\s*t(?:\s*\([^)]*\))?"
    r"|M\s*e\s*r\s*o\s*w\s*i\s*n\s*g\s*e\s*r\s*z\s*e\s*i\s*t"
    r"|M\s*i\s*t\s*t\s*e\s*l\s*a\s*l\s*t\s*e\s*r(?:\s+und\s+(?:fr[uüi]{1,2}he\s+)?N\s*e\s*u\s*z\s*e\s*i\s*t)?"
    r"|F\s*r\s*[uüi]{1,2}\s*h\s*e\s*s\s+M\s*i\s*t\s*t\s*e\s*l\s*a\s*l\s*t\s*e\s*r"
    r"|U\s*n\s*b\s*e\s*s\s*t\s*i\s*m\s*m\s*t\s*e\s+Z\s*e\s*i\s*t"
    r"|N\s*e\s*u\s*z\s*e\s*i\s*t"
    r")"
    r"(?:\s*\d{2,4})?\s*$",
    re.IGNORECASE,
)

# Running header on top of a page mentioning Roman time alongside another epoch
_ROMAN_RUNNING_HDR_RE = re.compile(
    r"R[oö0be]mische\s+(?:Kaiser)?[Zz]eit|R[oö0be]merzeit",
    re.IGNORECASE,
)

# Exclude museum front-matter lines (e.g. "Römische Sammlung", "Abteilung für...")
_FRONTMATTER_EXCLUDE_RE = re.compile(
    r"\b(sammlung|abteilung|museum|jahresbericht|tätigkeitsbericht|lehrveranstaltung|vorlesung|publikation)\b",
    re.IGNORECASE,
)

# Strong Roman archaeological signals for alphabetical fallback & cross-mention detection
_ROMAN_SIGNAL_RE = re.compile(
    r"\b("
    r"(?:fr[uüi]{1,2}h|mittel|sp[aä]t)?r[oö0be]misch\w*"
    r"|r[oö0be]merzeit\w*|r[oö0be]m\."
    r"|terra\s+sigillata|terra\s+nigra|\bTS-"
    r"|Drag\.?\s*\d+|Hofh(?:eim)?\.?\s*\d+|Haltern\s*\d+|Niederbieber\s*\d+|Gose\s*\d+|Chenet\s*\d+|Alzei\s*\d+"
    r"|Villa\s+rustica|Hypokaust\w*|Ziegelstempel|Legionsziegel|Matronen\w*|Vicus|Kastell|Limes"
    r"|Sesterz|Denar|Antoninian|Follis|Solidus|Dupondius|Nemausus-As"
    r"|(?:1\.|2\.|3\.|4\.)\s*(?:Jh\.|Jahrhundert)\s*(?:n\.\s*Chr\.)?"
    r")\b",
    re.IGNORECASE,
)


def _is_roman_heading_line(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 65 or _FRONTMATTER_EXCLUDE_RE.search(s):
        return False
    if _ROMAN_INLINE_RE.match(s):
        return True
    compact = re.sub(r"\s+", "", s).lower()
    return bool(_ROMAN_HEADING_COMPACT_RE.match(compact))


def _is_post_roman_heading_line(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 65 or _FRONTMATTER_EXCLUDE_RE.search(s):
        return False
    return bool(_POST_ROMAN_INLINE_RE.match(s))


def detect_roman_section(
    pdf_path: str | Path,
    *,
    include_cross_mentions: bool = False,
) -> dict[str, Any]:
    """Detect the exact 1-based PDF page range of the 'Römische Zeit' chapter in a BJB PDF.

    Returns a dict with:
      - `mode`: `"chapter"` | `"alphabetical_filter"`
      - `start_page`, `end_page` (1-based inclusive PDF page numbers, or None)
      - `selected_pages`: sorted list of 1-based PDF page numbers to extract
      - `cross_mention_pages`: optional list of non-Roman pages with Roman side-finds
      - `total_pages`, `roman_pages_count`, `saved_pct`
      - `start_marker`, `end_marker`
    """
    path = Path(pdf_path)
    doc = fitz.open(str(path))
    total_pages = len(doc)

    roman_start: int | None = None
    roman_start_marker = ""
    roman_end: int | None = None
    roman_end_marker = ""
    roman_running_pages: list[int] = []
    page_texts: list[str] = []

    try:
        # Skip front-matter (first ~12% of pages if total > 30, e.g. museum Jahresbericht)
        min_catalog_page = 1 if total_pages <= 25 else max(3, int(total_pages * 0.08))

        for i in range(total_pages):
            pno = i + 1
            txt = doc[i].get_text("text")
            page_texts.append(txt)
            if pno < min_catalog_page:
                continue

            lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            if not lines:
                continue

            # Check top 3 lines (running header) and all lines (standalone chapter heading)
            for idx_ln, ln in enumerate(lines):
                if roman_start is None:
                    if _is_roman_heading_line(ln):
                        roman_start = pno
                        roman_start_marker = ln
                        break
                    if idx_ln < 3 and len(ln) < 70 and _ROMAN_RUNNING_HDR_RE.search(ln) and not _FRONTMATTER_EXCLUDE_RE.search(ln):
                        roman_start = pno
                        roman_start_marker = ln
                        roman_running_pages.append(pno)
                        break
                else:
                    # Track running headers while inside Roman chapter
                    if idx_ln < 3 and len(ln) < 70 and _ROMAN_RUNNING_HDR_RE.search(ln):
                        roman_running_pages.append(pno)
                    # Check if a post-Roman major epoch chapter starts here
                    if pno > roman_start and _is_post_roman_heading_line(ln):
                        # If it's a top running header (idx_ln < 3), the Roman chapter ended on the previous page
                        if idx_ln < 3 and not _ROMAN_RUNNING_HDR_RE.search(ln):
                            roman_end = pno - 1
                        else:
                            # Mid-page chapter transition -> include this page (will be trimmed at heading)
                            roman_end = pno
                        roman_end_marker = ln
                        break
            if roman_end is not None:
                break
    finally:
        doc.close()

    if roman_start is not None:
        if roman_end is None:
            roman_end = total_pages
        selected = list(range(roman_start, roman_end + 1))

        cross_pages: list[int] = []
        if include_cross_mentions:
            for pno in range(1, total_pages + 1):
                if roman_start <= pno <= roman_end:
                    continue
                if len(_ROMAN_SIGNAL_RE.findall(page_texts[pno - 1])) >= 2:
                    cross_pages.append(pno)

        saved_pct = round(100.0 * (1.0 - len(selected) / max(total_pages, 1)), 1)
        return {
            "pdf_name": path.name,
            "total_pages": total_pages,
            "mode": "chapter",
            "start_page": roman_start,
            "end_page": roman_end,
            "selected_pages": selected,
            "cross_mention_pages": cross_pages,
            "roman_pages_count": len(selected),
            "saved_pct": saved_pct,
            "start_marker": roman_start_marker,
            "end_marker": roman_end_marker,
        }

    # Fallback: Alphabetical or unstructured volume -> select pages with >= 2 Roman signals
    roman_pages = [
        pno for pno in range(1, total_pages + 1)
        if len(_ROMAN_SIGNAL_RE.findall(page_texts[pno - 1])) >= 2
    ]
    image_only_pages = sum(1 for t in page_texts if len(t.strip()) < 40)
    saved_pct = round(100.0 * (1.0 - len(roman_pages) / max(total_pages, 1)), 1)
    return {
        "pdf_name": path.name,
        "total_pages": total_pages,
        "mode": "alphabetical_filter",
        "start_page": roman_pages[0] if roman_pages else None,
        "end_page": roman_pages[-1] if roman_pages else None,
        "selected_pages": roman_pages,
        "cross_mention_pages": [],
        "roman_pages_count": len(roman_pages),
        "image_only_pages": image_only_pages,
        "saved_pct": saved_pct,
        "start_marker": f"Alphabetischer Roman-Filter ({image_only_pages} Bild-Seiten ohne OCR)" if image_only_pages else "Alphabetischer Roman-Filter",
        "end_marker": "",
    }


def trim_text_to_roman_section(full_text: str) -> str:
    """Trim leading prehistoric text before 'Römische Zeit' and trailing text after 'Fränkische Zeit'/'Mittelalter'."""
    if not full_text:
        return ""
    lines = full_text.splitlines()
    start_idx = 0
    end_idx = len(lines)

    # Trim before first standalone Roman heading (only in the first 25% of lines)
    head_limit = max(25, len(lines) // 4)
    for i in range(min(head_limit, len(lines))):
        if _is_roman_heading_line(lines[i]):
            start_idx = i
            break

    # Trim at first post-Roman standalone heading (only in the last 30% of lines)
    tail_start = max(start_idx + 10, int(len(lines) * 0.7))
    for i in range(tail_start, len(lines)):
        if _is_post_roman_heading_line(lines[i]):
            end_idx = i
            break

    trimmed = "\n".join(lines[start_idx:end_idx]).strip()
    # Strip stray leading prehistoric figure captions (even when wrapped across lines, e.g. "8 Hallstattzeitliche Keramik aus\nSt. Augustin. - Maßstab 1:3.")
    trimmed = re.sub(
        r"^(?:(?:---\s*SEITE\s+\d+\s*---\s*)?\d+\s+[\s\S]{0,180}?(?:Maßstab|Mafistab|Mahstab|JVlafistab)\s+\d+\s*:\s*\d+\.?\s*\n*)+",
        "",
        trimmed,
        flags=re.IGNORECASE,
    )
    return trimmed.strip()


def is_roman_segment(text: str) -> bool:
    """Return True if a segmented BJB report text contains Roman archaeological signals."""
    return bool(_ROMAN_SIGNAL_RE.search(text or ""))
