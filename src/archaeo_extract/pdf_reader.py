"""Unified PDF text extraction engine (PyMuPDF primary, optional pdfplumber fallback).

Opens each PDF once and supports:
- Automatic 1-column vs. 2-column detection with multi-band reading order
  (centered headings / figure captions spanning the gutter)
- Printed book-page lookup as well as 1-based PDF page indices
- Clean block extraction for two-column catalog layouts (CVA)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF

from .ocr_cleaner import clean_ocr_text, dehyphenate


@dataclass
class ExtractedPage:
    pdf_page: int          # 1-based PDF page number
    book_page: str         # Detected printed page label (falls back to str(pdf_page))
    text: str              # Cleaned, reading-order text
    is_two_column: bool    # Whether 2-column layout was detected


def _extract_words_from_fitz_page(page: fitz.Page, header_margin: float = 48.0, footer_margin: float = 35.0) -> list[dict]:
    """Return word dicts compatible with layout analysis: x0, top, x1, bottom, text."""
    page_height = page.rect.height
    raw_words = page.get_text("words")  # (x0, y0, x1, y1, word, block_no, line_no, word_no)
    words: list[dict] = []
    for x0, y0, x1, y1, text, *_ in raw_words:
        if y0 < header_margin or y1 > page_height - footer_margin:
            continue
        if not text.strip():
            continue
        words.append({"x0": x0, "top": y0, "x1": x1, "bottom": y1, "text": text})
    return words


def _detect_two_column_gutter(words: list[dict], page_width: float) -> tuple[bool, float | None]:
    """Detect whether a page uses a 2-column layout and find the optimal gutter x-coordinate."""
    if not words:
        return False, None

    center_start = page_width * 0.35
    center_end = page_width * 0.65

    wide_center_crossings = 0
    for w in words:
        if w["text"].startswith("Abb.") or w["text"].startswith("Taf."):
            continue
        if (w["x1"] - w["x0"]) > page_width * 0.48:
            wide_center_crossings = 99
            break
        if w["x0"] < center_start and w["x1"] > center_end:
            wide_center_crossings += 1

    if wide_center_crossings > 2:
        return False, None

    non_banner = [w for w in words if not w["text"].startswith("Abb.") and (w["x1"] - w["x0"]) < 140]
    best_cx: float | None = None
    min_cross = 999
    max_gut = 0.0

    for cx in range(int(center_start), int(center_end), 2):
        crossing = sum(1 for w in non_banner if w["x0"] < cx and w["x1"] > cx)
        min_l = min([cx - w["x1"] for w in non_banner if w["x1"] < cx] or [0.0])
        min_r = min([w["x0"] - cx for w in non_banner if w["x0"] > cx] or [0.0])
        gut = min_l + min_r
        if crossing < min_cross or (crossing == min_cross and gut > max_gut):
            min_cross = crossing
            max_gut = gut
            best_cx = float(cx)

    if max_gut >= 6.0 and best_cx is not None and min_cross <= 3:
        return True, best_cx
    return False, None


def _assemble_column(col_words: list[dict]) -> str:
    """Group words into lines and reflow them into clean paragraphs."""
    if not col_words:
        return ""

    lines: list[tuple[float, str]] = []
    cur_line: list[dict] = []
    cur_y: float | None = None

    for w in sorted(col_words, key=lambda x: (round(x["top"] / 3.5) * 3.5, x["x0"])):
        y = round(w["top"] / 3.5) * 3.5
        if cur_y is None or abs(y - cur_y) <= 3.5:
            cur_line.append(w)
            if cur_y is None:
                cur_y = y
        else:
            cur_line.sort(key=lambda x: x["x0"])
            lines.append((cur_y, " ".join(x["text"] for x in cur_line)))
            cur_line = [w]
            cur_y = y

    if cur_line and cur_y is not None:
        cur_line.sort(key=lambda x: x["x0"])
        lines.append((cur_y, " ".join(x["text"] for x in cur_line)))

    paras: list[str] = []
    cur_para = ""
    for _, l_text in lines:
        l_text = l_text.strip()
        if not cur_para:
            cur_para = l_text
        else:
            if re.search(r"[\wöäüß]-[­]?$", cur_para):
                cur_para = re.sub(r"-[­]?$", "", cur_para) + l_text
            else:
                cur_para += " " + l_text

        if l_text.startswith("Verbleib:") or (
            re.search(r"[.!?]$", l_text)
            and (re.match(r"^\d+\.\s+[A-ZÄÖÜ]", l_text) or re.match(r"^[A-ZÄÖÜ][a-zäöüß]+,\s+[A-ZÄÖÜ]", l_text))
        ):
            paras.append(cur_para)
            cur_para = ""

    if cur_para:
        paras.append(cur_para)
    return "\n\n".join(paras)


def extract_page_multi_band(
    page: fitz.Page,
    *,
    force_layout: str = "auto",
    strip_bjb_headers: bool = True,
) -> ExtractedPage:
    """Extract text from a single PyMuPDF page with automatic multi-band 1/2-column reading order."""
    pdf_page_num = page.number + 1
    full_raw = page.get_text("text") or ""
    # Find printed book page number in header/footer while strictly ignoring report years (1900-2035)
    hdr_ftr = full_raw[:180] + " " + full_raw[-180:]
    page_nums = [n for n in re.findall(r"\b(\d{2,4})\b", hdr_ftr) if not (1900 <= int(n) <= 2035)]
    book_page_label = page_nums[0] if page_nums else str(pdf_page_num)

    words = _extract_words_from_fitz_page(page)
    if force_layout == "1col":
        is_two_col, best_gutter_x = False, None
    elif force_layout == "2col":
        is_two_col, best_gutter_x = True, page.rect.width / 2.0
    else:
        is_two_col, best_gutter_x = _detect_two_column_gutter(words, page.rect.width)

    if is_two_col and best_gutter_x is not None:
        page_lines: dict[float, list[dict]] = {}
        for w in words:
            y = round(w["top"] / 4.0) * 4.0
            page_lines.setdefault(y, []).append(w)

        dividers: list[tuple[float, float, list[dict]]] = []
        for y in sorted(page_lines.keys()):
            row = sorted(page_lines[y], key=lambda x: x["x0"])
            row_text = " ".join(x["text"] for x in row)
            min_x = row[0]["x0"]
            max_x = row[-1]["x1"]

            if max_x < best_gutter_x - 10 or min_x > best_gutter_x + 10:
                continue

            touches_left = min_x < page.rect.width * 0.22
            touches_right = max_x > page.rect.width * 0.78

            is_figure_caption = re.match(r"^(?:Abb\.|Taf\.|Karte|Fig\.)\s*\d+", row_text, re.I) is not None
            is_center_heading = not touches_left and not touches_right and len(row) <= 6
            is_wide_banner = (
                not touches_left
                and len(row) <= 8
                and any(k in row_text.lower() for k in ["zeit", "epoche", "ausgrabung", "jahrhundert"])
            )

            if is_figure_caption or is_center_heading or is_wide_banner:
                div_top = min(w["top"] for w in row)
                div_bot = max(w["bottom"] for w in row)
                dividers.append((div_top, div_bot, row))

        band_ranges: list[tuple[str, float, float, list[dict] | None]] = []
        curr_y = 0.0
        for div_top, div_bot, div_row in dividers:
            if div_top > curr_y + 8:
                band_ranges.append(("columns", curr_y, div_top - 2, None))
            band_ranges.append(("banner", div_top - 2, div_bot + 2, div_row))
            curr_y = div_bot + 2
        band_ranges.append(("columns", curr_y, 9999.0, None))

        reconstructed_bands: list[str] = []
        for b_type, y_start, y_end, b_content in band_ranges:
            if b_type == "banner" and b_content is not None:
                b_text = _assemble_column(b_content)
                if b_text:
                    reconstructed_bands.append(b_text)
            else:
                b_words = [w for w in words if y_start <= w["top"] < y_end]
                if not b_words:
                    continue
                left_b = [w for w in b_words if w["x1"] <= best_gutter_x]
                right_b = [w for w in b_words if w["x0"] >= best_gutter_x]
                lt = _assemble_column(left_b)
                rt = _assemble_column(right_b)
                if lt:
                    reconstructed_bands.append(lt)
                if rt:
                    reconstructed_bands.append(rt)

        page_body = "\n\n".join(reconstructed_bands)
    else:
        page_body = _assemble_column(words)

    cleaned = clean_ocr_text(page_body.strip(), strip_bjb_headers=strip_bjb_headers)
    return ExtractedPage(
        pdf_page=pdf_page_num,
        book_page=book_page_label,
        text=cleaned,
        is_two_column=is_two_col,
    )


def resolve_page_range(doc: fitz.Document, start_page: int = 1, end_page: int | None = None) -> tuple[int, int]:
    """Convert 1-based PDF page numbers OR printed book page numbers into 0-based slice [start, end)."""
    total = len(doc)
    if start_page > total:
        # Treat as printed book page number
        pdf_start_idx = 0
        found = False
        for idx in range(total):
            txt = doc[idx].get_text("text") or ""
            header_footer = txt[:150] + " " + txt[-150:]
            if str(start_page) in re.findall(r"\b(\d{2,4})\b", header_footer):
                pdf_start_idx = idx
                found = True
                break
        if not found:
            for idx in range(min(10, total)):
                txt = doc[idx].get_text("text") or ""
                m = re.search(r"\b(\d{3,4})\b", txt[:150])
                if m:
                    printed_start = int(m.group(1))
                    pdf_start_idx = max(0, min(total - 1, idx + (start_page - printed_start)))
                    break

        if end_page is not None and end_page >= start_page:
            pdf_end_idx = min(total, pdf_start_idx + (end_page - start_page) + 1)
        else:
            pdf_end_idx = min(total, pdf_start_idx + 15)
        return pdf_start_idx, pdf_end_idx

    pdf_start_idx = max(0, start_page - 1)
    pdf_end_idx = min(total, end_page) if end_page is not None else total
    return pdf_start_idx, pdf_end_idx


def extract_pdf_pages(
    pdf_path: str | Path,
    start_page: int = 1,
    end_page: int | None = None,
    *,
    force_layout: str = "auto",
    strip_bjb_headers: bool = True,
) -> list[ExtractedPage]:
    """Open a PDF once and extract cleaned pages in reading order."""
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF nicht gefunden: {path}")

    pages: list[ExtractedPage] = []
    with fitz.open(path) as doc:
        p_start, p_end = resolve_page_range(doc, start_page, end_page)
        for idx in range(p_start, p_end):
            pages.append(
                extract_page_multi_band(
                    doc[idx],
                    force_layout=force_layout,
                    strip_bjb_headers=strip_bjb_headers,
                )
            )
        # Document-level majority layout guard: if >=60% of pages are 2-column, re-extract outlier transition pages as 2-column
        if force_layout == "auto" and len(pages) >= 3:
            two_col_cnt = sum(1 for p in pages if p.is_two_column)
            if two_col_cnt / len(pages) >= 0.6:
                for i, pg in enumerate(pages):
                    if not pg.is_two_column:
                        pages[i] = extract_page_multi_band(
                            doc[p_start + i],
                            force_layout="2col",
                            strip_bjb_headers=strip_bjb_headers,
                        )
    return pages


def extract_two_column_blocks(page: fitz.Page, top_margin: float = 35.0, bottom_margin: float = 25.0) -> list[str]:
    """Extract clean, de-hyphenated text blocks in reading order for 2-column catalogs (CVA)."""
    width = page.rect.width
    mid_x = width / 2.0
    blocks = page.get_text("blocks")

    valid = [b for b in blocks if b[1] >= top_margin and b[3] <= page.rect.height - bottom_margin]
    top_blocks = [b for b in valid if b[0] < mid_x - 30 and b[2] > mid_x + 30]
    left_col = [b for b in valid if b not in top_blocks and b[2] <= mid_x + 30]
    right_col = [b for b in valid if b not in top_blocks and b[0] >= mid_x - 30]

    top_blocks.sort(key=lambda b: b[1])
    left_col.sort(key=lambda b: b[1])
    right_col.sort(key=lambda b: b[1])

    clean_blocks: list[str] = []
    for b in top_blocks + left_col + right_col:
        txt = b[4].strip()
        if txt:
            txt = dehyphenate(txt)
            clean_blocks.append(txt)
    return clean_blocks
