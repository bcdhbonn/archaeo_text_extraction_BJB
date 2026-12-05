"""Unified OCR text cleaning, de-hyphenation, and paragraph reflow."""

from __future__ import annotations

import re
import unicodedata

# Old-style PDF font digits & common OCR glyph corruptions
_CHAR_REPLACEMENTS: dict[str, str] = {
    "": "1", "": "2", "": "3", "": "4", "": "5",
    "": "6", "": "7", "": "8", "": "9", "": "0",
}

_OCR_WORD_FIXES: list[tuple[str, str]] = [
    (r"\brbmisch(e|er|es|em|en)?\b", r"römisch\1"),
    (r"\bLbbabdeckung\b", "Lehmabdeckung"),
    (r"\bgebffnet\b", "geöffnet"),
    (r"\bliefi\b", "ließ"),
    (r"\bHalfte\b", "Hälfte"),
    (r"\bgrbBeren\b", "größeren"),
    (r"\bgrbBere\b", "größere"),
    (r"\bgrbBerer\b", "größerer"),
    (r"\bJiilich\b", "Jülich"),
    (r"\bBriihl\b", "Brühl"),
    (r"\bAnschluB\b", "Anschluss"),
    (r"\b(des|im|ins|Anfang|Mitte|Ende|Viertel|Hälfte)\s+l\.\s*(Jhs?\.|Jahrh)", r"\1 1. \2"),
    (r"\bProspektionsar\s+beit\b", "Prospektionsarbeit"),
    (r"\bKoch\s+topf\b", "Kochtopf"),
    (r"\bErfand\s+zahl\s+reiche\b", "Er fand zahlreiche"),
]

_ABBREVIATION_EXPANSIONS: list[tuple[str, str]] = [
    (r"\bBodenbrst\.(?!\w)", "Bodenbruchstück"),
    (r"\bWandbrst\.(?!\w)", "Wandbruchstück"),
    (r"\bRandbrst\.(?!\w)", "Randbruchstück"),
    (r"\bBruchst\.(?!\w)", "Bruchstück"),
    (r"\bBrst\.(?!\w)", "Bruchstück"),
    (r"\bbrst\.(?!\w)", "bruchstück"),
]

_GLUED_TEXT_FIXES: list[tuple[str, str]] = [
    # Archaeological glued OCR phrases
    (r"Siedlungbei", "Siedlung bei"),
    (r"Siersdorf,im", "Siersdorf, im"),
    (r"Arealeiner", "Areal einer"),
    (r"Teildes", "Teil des"),
    (r"Grabungsarealseine", "Grabungsareals eine "),
    (r"Trassederröm\.", "Trasse der röm."),
    (r"Speicheroder", "Speicher oder"),
    (r"Materialentnahmebereichenachgewiesen", "Materialentnahmebereiche nachgewiesen"),
    (r"Ausder", "Aus der"),
    (r"Neuzeitstammtein", "Neuzeit stammt ein"),
    (r"Schützengrabenmiteinzelnen", "Schützengraben mit einzelnen"),
    (r"8mauseinanderliegenden", "8 m auseinander liegenden"),
    # Pattern-based punctuation & word-boundary recovery
    (r"([a-zäöüß]+)\.oder([a-zäöüß]+)", r"\1. oder \2"),
    (r"\b([A-Za-zäöüÄÖÜß]{3,})u\.\s+([A-ZÄÖÜa-zäöüß])", r"\1 u. \2"),
    (r"([A-Z][a-zäöüß]+)f\.\s*([A-Z][a-zäöüß]+)", r"\1 f. \2"),
    (r"([IVXLCDM]+)\.f\.\s*([A-Z][a-zäöüß]+)", r"\1. f. \2"),
    (r"(\d+)\./(\d+)\.\s*Jh", r"\1. / \2. Jh"),
    (r"Jh\.n\.\s*Chr", "Jh. n. Chr"),
    (r"(\b[A-Za-zäöüÄÖÜß]+),dervorallemaus\b", r"\1, der vor allem aus"),
    (r"(\b[A-Za-zäöüÄÖÜß]+)dervorallemaus\b", r"\1 der vor allem aus"),
    (r"(\b[A-Za-zäöüÄÖÜß]+)dermittleren\b", r"\1 der mittleren"),
    (r"(\b[A-Za-zäöüÄÖÜß]+)au\.([A-ZÄÖÜa-zäöüß])", r"\1 a u. \2"),
    (r"([a-zäöüß]+)u\.([A-ZÄÖÜa-zäöüß])", r"\1 u. \2"),
    (r"(\b[A-Za-zäöüÄÖÜß]+)segmentatau\b", r"\1segmentata u."),
    (r"\b(RS|BS|WS|St|Nr)\.?([A-ZÄÖÜ][a-zäöüß]+)", r"\1 \2"),
    (r"([a-zäöüß0-9]{2,})([.!?])([A-ZÄÖÜ])", r"\1\2 \3"),
    (r"([a-zäöüß0-9])([,;:])([A-ZÄÖÜa-zäöüß0-9])", r"\1\2 \3"),
    (r"([a-zäöüß0-9])([–—])([A-ZÄÖÜa-zäöüß])", r"\1 \2 \3"),
    (r"([a-zäöüß]{3,})(bei|auf|in|im|aus|nach|vor|unter|über|vom|von|mit|durch|zu|zur|zum|und|oder)\s+([A-ZÄÖÜ])", r"\1 \2 \3"),
    (r"([a-zäöüß]{3,})(s\.o\.|s\.u\.|vgl\.)", r"\1 \2"),
    (r"\bs\.o\.", "s. o."),
    (r"\bs\.u\.", "s. u."),
    (r"\bd\.h\.", "d. h."),
    (r"(\b[A-Za-zäöüÄÖÜß]+)\.(\d+)", r"\1. \2"),
    (r"([a-zäöüß\.\)])([A-ZÄÖÜ])", r"\1 \2"),
    (r"(\))([A-ZÄÖÜa-zäöüß])", r"\1 \2"),
    (r"([a-zäöüß])(Abb\.|Bild)", r"\1 \2"),
]

_EPOCH_ABBREV_EXPANSIONS: list[tuple[str, str]] = [
    (r"\bneolith\.u\.", "neolithisch u."),
    (r"\bneolith\.", "neolithisch"),
    (r"\bspätbronze-", "spätbronzezeitlich"),
    (r"\bfrüheisenzeitl\.", "früheisenzeitlich"),
    (r"\beisenzeitl\.", "eisenzeitlich"),
    (r"\bfrühröm\.", "frührömisch"),
    (r"\bspätröm\.", "spätrömisch"),
    (r"\bmittelalterl\.", "mittelalterlich"),
    (r"\bfrüheneuzeitl\.", "früheneuzeitlich"),
    (r"\bjüngereisenzeitl\.", "jüngereisenzeitlich"),
    (r"\bbandkeram\.", "bandkeramisch"),
]


def dehyphenate(text: str) -> str:
    """Rejoin words split across line breaks or by inline soft hyphens (U+00AD)."""
    text = re.sub(r"([a-zäöüßA-ZÄÖÜ])\u00ad\s*([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"([a-zäöüß])-\s*\n\s*([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"(\b[\wöäüß]+)-[\u00ad]?\s*\n\s*([\wöäüß]+)", r"\1\2", text)
    return text


def clean_ocr_text(
    text: str,
    *,
    strip_bjb_headers: bool = True,
    expand_epoch_abbrevs: bool = False,
) -> str:
    """Apply unified OCR cleanup, de-hyphenation, and optional header stripping."""
    if not text:
        return ""

    text = unicodedata.normalize("NFC", text)
    for old, new in _CHAR_REPLACEMENTS.items():
        text = text.replace(old, new)

    for pattern, repl in _OCR_WORD_FIXES:
        text = re.sub(pattern, repl, text)

    for pattern, repl in _ABBREVIATION_EXPANSIONS:
        text = re.sub(pattern, repl, text)

    if expand_epoch_abbrevs:
        for pattern, repl in _EPOCH_ABBREV_EXPANSIONS:
            text = re.sub(pattern, repl, text)

    text = dehyphenate(text)

    for pattern, repl in _GLUED_TEXT_FIXES:
        text = re.sub(pattern, repl, text)

    if strip_bjb_headers:
        text = re.sub(r"(Römische\s+Zeit\s+\d+)|(\d+\s+Römische\s+Zeit)", "", text, flags=re.IGNORECASE)
        text = re.sub(
            r"Abb\.\s*\d+[^\n]*?(?:\n[^\n]*?){0,2}?Ma[ßfhmalit-]{1,5}\s*stab\s*\d+\s*:\s*\d+\.?",
            "",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(r"Abb\.\s*\d+\s+[A-ZÄÖÜ][^\n]+", "", text)

    text = re.sub(r"[ \t]{2,}", " ", text)
    return text


def reflow_paragraphs(text: str) -> str:
    """Reflow hard-wrapped OCR lines into clean paragraphs while keeping section markers."""
    if not text:
        return ""

    text = dehyphenate(text)
    lines = text.split("\n")
    out_paras: list[str] = []
    cur_para = ""

    for line in lines:
        s = line.strip()
        if not s:
            if cur_para:
                out_paras.append(cur_para)
                cur_para = ""
            continue
        if re.match(r"^---\s*SEITE\s*\d+\s*---$", s, re.IGNORECASE) or re.match(
            r"^---\s*(?:LEFT|RIGHT)\s*COLUMN\s*---$", s, re.IGNORECASE
        ):
            if cur_para:
                out_paras.append(cur_para)
                cur_para = ""
            out_paras.append(s)
            continue
        if not cur_para:
            cur_para = s
        else:
            prev_ends_punct = bool(re.search(r"[.!?]$", cur_para))
            next_is_measure = bool(re.match(r"^\d+\.\s+[A-ZÄÖÜ]", s))
            next_is_loc = bool(re.match(r"^[A-ZÄÖÜ][a-zäöüß]+,\s+[A-ZÄÖÜ]", s))
            next_is_verbleib = bool(re.match(r"^Verbleib:", s, re.IGNORECASE))

            if (prev_ends_punct and (next_is_measure or next_is_loc or next_is_verbleib)) or (
                next_is_measure or next_is_loc
            ):
                out_paras.append(cur_para)
                cur_para = s
            else:
                cur_para += " " + s

    if cur_para:
        out_paras.append(cur_para)

    return "\n\n".join(out_paras)
