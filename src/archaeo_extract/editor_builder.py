"""Unified standalone HTML annotation editor builder.

Bundles:
- Vocabularies (vocabularies.json)
- Rheinland Gazetteer (gaz_rheinland.csv)
- Discovered BJB documents (LVR_*_Split_Fixed.csv + text) AND CVA documents (cva_*_extracted.json)
- Frontend template (modular web/ sources when present, otherwise editor_template.html)

into a single offline-capable `annotation_editor.html`.
"""

from __future__ import annotations

import glob
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .chronology import parse_chronology_span
from .complexes import parse_measure_complexes
from .config import get_gazetteer_path, get_project_root, get_vocab_json_path
from .cva_iconography import extract_cva_iconography, scan_cva_iconography_spans
from .ocr_cleaner import clean_ocr_text, reflow_paragraphs
from .profiles import load_all_profiles
from .skos import GLOBAL_CONCEPT_PATTERNS, SkosVocabulary, detect_massnahme_art

_STOPWORDS: set[str] = {
    "in", "im", "an", "am", "er", "es", "en", "oder", "und", "mit", "von", "aus",
    "der", "die", "das", "dem", "den", "zu", "zur", "zum", "2", "3", "1", "4", "5", "t",
    "au", "ar", "s", "dp", "fol", "d", "av", "rv", "ric", "ric²", "ric3", "ric4", "ric5",
    "av.", "rv.", "g", "mm", "ca", "v.", "chr.", "rom", "typ", "var", "nr.", "nr",
    "zeit", "rest", "reste", "stück", "stücke", "stelle", "fund", "funde", "befund", "befunde",
}

# Everyday non-specific words excluded from the automatic full-1,877-SKOS scanner
_FULL_SKOS_STOPWORDS: set[str] = {
    "zeit", "rest", "stelle", "teil", "lage", "form", "spur", "seite", "ende", "mitte",
    "anfang", "fläche", "raum", "höhe", "tiefe", "breite", "länge", "ort", "stadt", "dorf",
    "feld", "berg", "wald", "bach", "fluss", "bau", "werk", "fund", "befund", "objekt",
    "gegenstand", "material", "struktur", "anlage", "bereich", "zone", "ebene", "linie",
    "punkt", "gruppe", "komplex", "zeitraum", "periode", "epoche", "phase", "stufe",
    "alter", "datierung", "rand", "wand", "boden", "band", "weg", "haus", "stein",
    "holz", "erde", "sand", "kies", "lehm", "kalk", "ton", "wasser", "feuer", "metall",
    "kern", "spitze", "kante", "platte", "block", "balken", "brett", "stab", "ring",
    "haken", "nagel", "draht", "blech", "rohr", "deckel", "henkel", "fuß", "hals",
    "schulter", "bauch", "körper", "kopf", "arm", "bein", "hand", "auge", "tier", "mensch",
    "frau", "mann", "kind", "name", "jahr", "monat", "tag", "nacht", "licht", "farbe",
    "größe", "menge", "zahl", "maß", "gewicht", "wert", "art", "weise", "zustand",
    "erhaltung", "verbreitung", "herkunft", "funktion", "nutzung", "verwendung",
    "unbekannt", "unbestimmt", "sonstige", "andere", "allgemein", "neu", "alt", "jung",
    "groß", "klein", "hoch", "tief", "lang", "kurz", "breit", "schmal", "dick", "dünn",
    "hell", "dunkel", "rot", "blau", "grün", "gelb", "weiß", "schwarz", "braun", "grau",
    "baugrube", "kabelgraben", "leitungsgraben", "acker", "begehung", "baustelle", "verfüllung",
}


def _compile_full_skos_scanners(vocab: SkosVocabulary) -> list[tuple[str, re.Pattern[str], dict[str, str]]]:
    """Compile one fast alternation regex per SKOS category covering ALL prefLabels & altLabels."""
    cat_map = (("Datierung", "datierung"), ("Befund", "befund"), ("Fund", "fund"))
    scanners: list[tuple[str, re.Pattern[str], dict[str, str]]] = []

    for vocab_cat, span_cat in cat_map:
        label_to_pref: dict[str, str] = {}
        for item in vocab.data.get(vocab_cat, []):
            pref = item.get("term", "").strip()
            if not pref:
                continue
            candidates = [pref, re.sub(r"\s*\([^)]*\)", "", pref).strip()] + list(item.get("alt") or [])
            for cand in candidates:
                c = cand.strip()
                c_low = c.lower()
                if len(c_low) < 4 or c_low in _STOPWORDS or c_low in _FULL_SKOS_STOPWORDS:
                    continue
                # Skip overly generic single-word prefixes or numeric strings
                if c_low.isdigit():
                    continue
                label_to_pref.setdefault(c_low, pref)

        if not label_to_pref:
            continue
        # Longest terms first so specific concepts ('Brandgräberfeld') win over shorter prefixes
        ordered = sorted(label_to_pref.keys(), key=len, reverse=True)
        big_pat = re.compile(
            r"(?<![A-Za-zäöüÄÖÜß0-9])(" + "|".join(re.escape(lbl) for lbl in ordered) + r")(?:e|en|er|es|em|n|s)?(?![A-Za-zäöüÄÖÜß0-9])",
            re.IGNORECASE,
        )
        scanners.append((span_cat, big_pat, label_to_pref))
    return scanners


def load_gazetteer(gaz_path: Path | None = None) -> dict[str, dict[str, Any]]:
    path = gaz_path or get_gazetteer_path()
    gazetteer_data: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return gazetteer_data

    df_gaz = pd.read_csv(path)
    valid_gaz = df_gaz.dropna(subset=["Lat", "Lon"])
    for _, r in valid_gaz.iterrows():
        p_name = str(r.get("Place", "")).strip()
        lat, lon = float(r.get("Lat")), float(r.get("Lon"))
        # Enforce Rhineland/NRW bounding box to prevent foreign/junk coordinates
        if not (50.0 <= lat <= 52.1 and 5.8 <= lon <= 8.2):
            continue
        if p_name and p_name != "nan":
            gazetteer_data[p_name.lower()] = {
                "place": p_name,
                "landkreis": str(r.get("Landkreis", "")).strip() if pd.notnull(r.get("Landkreis")) else "",
                "lat": lat,
                "lon": lon,
            }
    return gazetteer_data


def _process_bjb_document(
    csv_path: Path,
    txt_path: Path,
    doc_title: str,
    vocab: SkosVocabulary,
) -> dict[str, Any]:
    df = pd.read_csv(csv_path, sep=";")
    raw_text = reflow_paragraphs(clean_ocr_text(txt_path.read_text(encoding="utf-8"), strip_bjb_headers=False))

    df = df[
        ~(
            (df["massnahme_id"].isna() | (df["massnahme_id"] == "None") | (df["massnahme_id"] == "nan"))
            & df["ort"].astype(str).str.contains("Auxiliarlager|Matronenaltar|Terra sigillata", case=False, na=False)
        )
    ].copy()
    df.reset_index(drop=True, inplace=True)

    row_sections: list[tuple[int, str, int, Any]] = []
    search_cursor = 0
    for idx, row in df.iterrows():
        row_id = f"row_{idx}"
        ort_val = str(row.get("ort", "")).strip()
        mid_val = str(row.get("massnahme_id", "")).strip()

        match_pos = -1
        if mid_val and mid_val not in ("-", "nan", "None"):
            pat = r"(?:" + re.escape(ort_val) + r"[\s\S]{0,100}?" + re.escape(mid_val) + r"|" + re.escape(mid_val) + r"\s+(?:Bei|Im|In|Am)\b)"
            m = re.search(pat, raw_text[search_cursor:], re.IGNORECASE)
            if m:
                match_pos = search_cursor + m.start()

        if match_pos == -1 and ort_val and ort_val not in ("-", "nan", "None"):
            m = re.search(r"\b" + re.escape(ort_val) + r"\b", raw_text[search_cursor:], re.IGNORECASE)
            if m:
                match_pos = search_cursor + m.start()

        if match_pos != -1:
            row_sections.append((match_pos, row_id, idx, row))
            search_cursor = match_pos
        else:
            row_sections.append((search_cursor, row_id, idx, row))

    spans: list[dict[str, Any]] = []
    section_texts_by_row: dict[str, str] = {}
    for i, (sec_start, row_id, _, row) in enumerate(row_sections):
        sec_end = row_sections[i + 1][0] if i + 1 < len(row_sections) else len(raw_text)
        sec_text = raw_text[sec_start:sec_end]
        section_texts_by_row[row_id] = sec_text

        ort_str = str(row.get("ort", "")).strip()
        mid_str = str(row.get("massnahme_id", "")).strip()
        mid_badge = f"📍 Maßnahme: {ort_str}" + (f" ({mid_str})" if mid_str and mid_str not in ("-", "nan", "None") else "")

        m_head = re.search(r"^(?:[0-9]+\.\s*)?(?:[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)*|\b" + re.escape(ort_str) + r"\b)", sec_text, re.IGNORECASE)
        h_len = m_head.end() if m_head else len(ort_str)
        spans.append({
            "start": sec_start,
            "end": sec_start + max(h_len, 4),
            "category": "aktivitaet",
            "text": raw_text[sec_start : sec_start + max(h_len, 4)],
            "row_id": row_id,
            "skos": mid_badge,
        })

        candidates: list[tuple[str, str, tuple[str | None, str]]] = []
        for field_norm, field_roh, cat in (
            ("datierung_norm", "datierung_roh", "datierung"),
            ("befunde_norm", "befunde_roh", "befund"),
            ("funde_norm", "funde_roh", "fund"),
        ):
            combined = f"{row.get(field_norm, '')} {row.get(field_roh, '')}"
            if cat == "fund":
                for dm in re.findall(r"\b(?:Drag\.|Form|Typ)\s*\d+[a-z]?\b", combined, re.IGNORECASE):
                    candidates.append((dm, "fund", vocab.resolve_concept(dm)))
            for tok in re.split(r"[,|;]", combined):
                c = re.sub(r"\s*\(skos\)", "", tok, flags=re.IGNORECASE).strip().strip("'\"[]")
                if not c or c in ("-", "nan", "None") or len(c) < 3:
                    continue
                if cat == "befund" and re.match(r"^(Bei|Im|In|Am|Eine|Auf)\b", c):
                    continue
                if cat == "fund" and (
                    re.match(r"^(Taf\.|Fig\.|Abb\.|Taf|Fig|Abb|Oswald|Knorr|Forrer|Mary|Ricken|Fölzer)\s*\d*", c, re.IGNORECASE)
                    or len(c) >= 40
                ):
                    continue
                candidates.append((c, cat, vocab.resolve_concept(c)))

        for term_text, cat, (skos_label, skos_type) in candidates:
            term_clean = term_text.strip()
            if term_clean.lower() in _STOPWORDS or len(term_clean) < 3:
                continue
            word_pat = re.compile(r"(?<![a-zA-ZäöüÄÖÜß0-9])(?:" + re.escape(term_clean) + r")(?![a-zA-ZäöüÄÖÜß0-9])", re.IGNORECASE)
            for match in word_pat.finditer(sec_text):
                st, en = sec_start + match.start(), sec_start + match.end()
                spans.append({
                    "start": st, "end": en, "category": cat,
                    "text": raw_text[st:en], "row_id": row_id,
                    "skos": skos_label, "skos_type": skos_type,
                })

    for pat_str, cat, skos_raw in GLOBAL_CONCEPT_PATTERNS:
        # Enforce right word boundary so 'Hütte' never slices 'Hüttenlehmfragmente' and 'Pfostenbau' never slices 'Pfostenbauten'
        word_pat = re.compile(r"(?<![a-zA-ZäöüÄÖÜß0-9])(?:" + pat_str + r")(?![a-zA-ZäöüÄÖÜß0-9])", re.IGNORECASE)
        for match in word_pat.finditer(raw_text):
            st, en = match.span()
            if re.search(r"\b(keine|kein|ohne|keinerlei)\s+$", raw_text[:st], re.IGNORECASE):
                continue
            match_text = raw_text[st:en]
            if cat == "datierung" and any(k in match_text.lower() for k in ("hälfte", "jahrh", "jh.")):
                skos_label, skos_type = vocab.resolve_concept(match_text)
            else:
                skos_label, skos_type = vocab.resolve_concept(skos_raw)
            spans.append({
                "start": st, "end": en, "category": cat,
                "text": match_text, "row_id": "",
                "skos": skos_label, "skos_type": skos_type,
            })

    # Case-sensitive archaeological pottery shard abbreviations (RS, WS, BS, TS)
    for abbr, skos_lbl in (("RS", "Randscherbe"), ("WS", "Wandscherbe"), ("BS", "Bodenbruchstück"), ("TS", "Terra Sigillata")):
        abbr_pat = re.compile(r"(?<![A-Za-zäöüÄÖÜß0-9])" + abbr + r"(?![A-Za-zäöüÄÖÜß0-9])")
        for match in abbr_pat.finditer(raw_text):
            st, en = match.span()
            spans.append({
                "start": st, "end": en, "category": "fund",
                "text": raw_text[st:en], "row_id": "",
                "skos": f"{skos_lbl} (SKOS)", "skos_type": "direct",
            })

    # Pass 2b: Full HECTOR SKOS Vocabulary Scanner across ALL 1,877 concepts (prefLabel + altLabel + German inflections)
    for span_cat, big_pat, label_to_pref in _compile_full_skos_scanners(vocab):
        for match in big_pat.finditer(raw_text):
            st, en = match.span()
            if re.search(r"\b(keine|kein|ohne|keinerlei)\s+$", raw_text[:st], re.IGNORECASE):
                continue
            base_key = match.group(1).lower()
            pref_label = label_to_pref.get(base_key, match.group(0))
            spans.append({
                "start": st, "end": en, "category": span_cat,
                "text": raw_text[st:en], "row_id": "",
                "skos": f"{pref_label} (SKOS)", "skos_type": "direct",
            })

    # Pass 3: Place & Toponym Scanner (table places + Gazetteer + "Stadtteil / Ortsteil / Richtung / westlich von ...")
    place_candidates: set[str] = set()
    for _, row in df.iterrows():
        for col in ("ort", "kreis"):
            val = str(row.get(col, "")).strip()
            if val and val not in ("-", "nan", "None") and len(val) >= 3:
                place_candidates.add(val)
    gaz = load_gazetteer()
    for g_entry in gaz.values():
        p_name = g_entry.get("place", "").strip()
        if len(p_name) >= 4:
            place_candidates.add(p_name)

    for pname in sorted(place_candidates, key=len, reverse=True):
        pat = re.compile(r"(?<![a-zA-ZäöüÄÖÜß0-9])" + re.escape(pname) + r"(?![a-zA-ZäöüÄÖÜß0-9])")
        for m in pat.finditer(raw_text):
            spans.append({
                "start": m.start(), "end": m.end(), "category": "ort",
                "text": raw_text[m.start() : m.end()], "row_id": "",
                "skos": f"Ort: {pname}", "skos_type": "direct",
            })

    # Also detect local districts/micro-toponyms introduced by spatial prepositions (e.g., "Stadtteil Rheindahlen", "Ortsteil Mülfort", "östlich von Genhausen")
    topo_re = re.compile(
        r"\b(?:Stadtteil|Ortsteil|Gemarkung|östlich\s+von|westlich\s+von|nördlich\s+von|südlich\s+von|Richtung|über|nach)\s+([A-ZÄÖÜ][a-zäöüß]{3,}(?:-[A-ZÄÖÜ][a-zäöüß]+)?)\b"
    )
    _TOPO_EXCLUDE = {"Straße", "Niers", "Rhein", "Nord", "Süd", "West", "Ost", "Bagger", "Graben", "Acker", "Trasse", "Bahnlinie", "Niersniederung"}
    for m in topo_re.finditer(raw_text):
        topo = m.group(1)
        if topo in _TOPO_EXCLUDE:
            continue
        st, en = m.span(1)
        spans.append({
            "start": st, "end": en, "category": "ort",
            "text": topo, "row_id": "",
            "skos": f"Ort/Ortsteil: {topo}", "skos_type": "broader",
        })

    cat_order = {"datierung": 5, "befund": 4, "fund": 3, "aktivitaet": 2, "ort": 1}
    spans.sort(key=lambda s: (s["start"], -cat_order.get(s["category"], 0), -(s["end"] - s["start"])))

    filtered_spans: list[dict[str, Any]] = []
    last_end = 0
    for s in spans:
        if s["start"] >= last_end:
            filtered_spans.append(s)
            last_end = s["end"]

    table_rows = []
    for idx, row in df.iterrows():
        row_id = f"row_{idx}"
        sec_txt = section_texts_by_row.get(row_id, "")
        dat_str = str(row.get("datierung_norm", "-"))
        st_yr, en_yr = parse_chronology_span(dat_str)
        raw_mart = str(row.get("massnahme_art", "") or "").strip()
        m_art = raw_mart if (raw_mart and raw_mart not in ("-", "nan", "None")) else detect_massnahme_art(sec_txt or str(row.get("evidence_quote", "")))

        cx_data = parse_measure_complexes(sec_txt, vocab)
        if cx_data and cx_data.get("aggregated_dating"):
            dat_str = cx_data["aggregated_dating"]
            if cx_data.get("aggregated_start_year") is not None:
                st_yr = cx_data["aggregated_start_year"]
            if cx_data.get("aggregated_end_year") is not None:
                en_yr = cx_data["aggregated_end_year"]

        row_obj: dict[str, Any] = {
            "id": row_id,
            "page": str(row.get("Seitenzahl", "-")),
            "ort": str(row.get("ort", "-")),
            "kreis": str(row.get("kreis", "-")),
            "massnahme": str(row.get("massnahme_id", "-")),
            "massnahme_art": m_art,
            "datierung": dat_str,
            "befunde": str(row.get("befunde_norm", "-")),
            "funde": str(row.get("funde_norm", "-")),
            "autor": str(row.get("autor", "-")),
            "start_year": st_yr,
            "end_year": en_yr,
        }
        if cx_data:
            row_obj["subcomplexes"] = cx_data["subcomplexes"]
            row_obj["phase_summary"] = cx_data["phase_summary"]
            row_obj["total_graves"] = cx_data["total_graves"]
            row_obj["total_uncertain_complexes"] = cx_data["total_uncertain_complexes"]
            row_obj["total_items"] = cx_data["total_items"]
        table_rows.append(row_obj)

    return {
        "profile": "bjb",
        "title": doc_title,
        "raw_text": raw_text,
        "spans": filtered_spans,
        "table_rows": table_rows,
    }


def _process_cva_document(json_path: Path, txt_path: Path | None = None) -> dict[str, Any]:
    records = json.loads(json_path.read_text(encoding="utf-8"))
    if txt_path and txt_path.is_file():
        raw_text = txt_path.read_text(encoding="utf-8")
    else:
        lines = []
        for r in records:
            header = f"{r.get('tafel', '')} Nr. {r.get('katalognr', '')} – {r.get('gefaessform', '')} ({r.get('gattung', '')})"
            details = f"Inv.-Nr.: {r.get('inv_nr', '-')} | Herkunft: {r.get('herkunft_fundort', '-')} | Datierung: {r.get('datierung_stufe', '')} {r.get('datierung_jahre', '')}"
            lines.append(f"{header}\n{details}\n{r.get('text_auszug', '')}")
        raw_text = "\n\n".join(lines)

    table_rows = []
    for idx, r in enumerate(records):
        dat_str = " ".join(x for x in (r.get("datierung_stufe", ""), r.get("datierung_jahre", "")) if x) or "-"
        st_yr, en_yr = parse_chronology_span(dat_str)
        ico_src = " ".join(str(r.get(k, "") or "") for k in ("gefaessform", "dekor", "text_auszug"))
        ico = extract_cva_iconography(ico_src)
        table_rows.append({
            "id": f"cva_{idx}",
            "page": str(r.get("seitenzahl", "-")),
            "ort": r.get("herkunft_fundort") or "-",
            "kreis": r.get("gattung") or "-",
            "massnahme": f"{r.get('tafel', '')} Nr. {r.get('katalognr', '')}".strip(),
            "tafel": str(r.get("tafel", "")).strip(),
            "katalognr": str(r.get("katalognr", "")).strip(),
            "datierung": dat_str,
            "befunde": r.get("masse") or "-",
            "funde": r.get("gefaessform") or "-",
            "formen": ico["formen"],
            "figuren": ico["figuren"],
            "motive": ico["motive"],
            "zonen": ico["zonen"],
            "autor": f"Inv. {r['inv_nr']}" if r.get("inv_nr") else "-",
            "start_year": st_yr,
            "end_year": en_yr,
            "cva": r,
        })

    spans: list[dict[str, Any]] = []
    for idx, r in enumerate(records):
        row_id = f"cva_{idx}"
        header_tag = f"{r.get('tafel', '')} Nr. {r.get('katalognr', '')}".strip()
        for term, cat, label in (
            (header_tag, "aktivitaet", f"🏺 {header_tag}"),
            (r.get("gefaessform", ""), "fund", r.get("gefaessform", "")),
            (r.get("datierung_stufe", ""), "datierung", r.get("datierung_stufe", "")),
            (r.get("datierung_jahre", ""), "datierung", r.get("datierung_jahre", "")),
            (r.get("herkunft_fundort", ""), "ort", r.get("herkunft_fundort", "")),
        ):
            term = (term or "").strip()
            if len(term) < 2:
                continue
            for m in re.finditer(re.escape(term), raw_text):
                spans.append({
                    "start": m.start(),
                    "end": m.end(),
                    "category": cat,
                    "text": raw_text[m.start() : m.end()],
                    "row_id": row_id,
                    "skos": label,
                    "skos_type": "direct",
                })

    # Add CVA iconography spans (Formen, Figuren & Motive) across the full catalog text
    spans.extend(scan_cva_iconography_spans(raw_text))

    cat_order = {"aktivitaet": 6, "befund": 5, "datierung": 4, "fund": 3, "ort": 2}
    spans.sort(key=lambda s: (s["start"], -cat_order.get(s["category"], 0), -(s["end"] - s["start"])))
    filtered_spans: list[dict[str, Any]] = []
    last_end = 0
    for s in spans:
        if s["start"] >= last_end:
            filtered_spans.append(s)
            last_end = s["end"]

    # Embed annotated CVA photographic plates if present
    cva_plates: list[dict[str, Any]] = []
    plates_json = json_path.parent / "cva_plates_annotated.json"
    if plates_json.is_file():
        try:
            cva_plates = json.loads(plates_json.read_text(encoding="utf-8"))
        except Exception:
            cva_plates = []

    return {
        "profile": "cva",
        "title": f"CVA: {json_path.stem.replace('_extracted', '')}",
        "raw_text": raw_text,
        "spans": filtered_spans,
        "table_rows": table_rows,
        "cva_plates": cva_plates,
    }


def _assemble_template(root_dir: Path) -> str:
    """Load modular web/ template if available, otherwise fall back to editor_template.html."""
    web_dir = root_dir / "web"
    index_html = web_dir / "index.html"
    if index_html.is_file():
        content = index_html.read_text(encoding="utf-8")
        # Inline /* __INLINE_CSS:styles.css__ */ and /* __INLINE_JS:app.js__ */ markers
        def _replace_css(m: re.Match[str]) -> str:
            css_file = web_dir / m.group(1)
            return css_file.read_text(encoding="utf-8") if css_file.is_file() else ""

        def _replace_js(m: re.Match[str]) -> str:
            js_file = web_dir / m.group(1)
            return js_file.read_text(encoding="utf-8") if js_file.is_file() else ""

        content = re.sub(r"/\*\s*__INLINE_CSS:([^_]+)__\s*\*/", _replace_css, content)
        content = re.sub(r"//\s*__INLINE_JS:([^\n]+)__", _replace_js, content)
        return content

    return (root_dir / "editor_template.html").read_text(encoding="utf-8")


def build_standalone_editor(root_dir: Path | None = None) -> Path:
    """Build the standalone `annotation_editor.html` and return its path."""
    root = root_dir or get_project_root()
    vocab_path = get_vocab_json_path()
    vocab_data = json.loads(vocab_path.read_text(encoding="utf-8"))
    vocab = SkosVocabulary(vocab_data)
    gazetteer_data = load_gazetteer(root / "gaz_rheinland.csv")

    docs_data: dict[str, Any] = {}

    # 1. Auto-discover BJB documents
    for csv_str in sorted(glob.glob(str(root / "LVR_*_Split_Fixed.csv")), reverse=True):
        csv_path = Path(csv_str)
        base_name = csv_path.name.replace("_Split_Fixed.csv", "")
        txt_path = next(
            (root / cand for cand in (f"{base_name}_cleaned_text.txt", f"{base_name}_cleaned.txt", f"{base_name}_raw_text.txt") if (root / cand).is_file()),
            None,
        )
        if txt_path:
            tag = base_name.replace("LVR_", "").replace("_", " ")
            docs_data[txt_path.name] = _process_bjb_document(csv_path, txt_path, f"LVR {tag}", vocab)

    # 2. Auto-discover CVA documents
    for cva_json_str in sorted(glob.glob(str(root / "cva_*_extracted.json"))):
        cva_json = Path(cva_json_str)
        cva_txt = root / cva_json.name.replace("_extracted.json", "_raw_text.txt")
        docs_data[cva_json.name] = _process_cva_document(cva_json, cva_txt if cva_txt.is_file() else None)

    editor_path = root / "annotation_editor.html"

    # Preserve previously bundled BJB docs if none exist on disk (keeps standalone sample data intact)
    if not any(d.get("profile") == "bjb" for d in docs_data.values()) and editor_path.is_file():
        existing_html = editor_path.read_text(encoding="utf-8")
        m_docs = re.search(r"const EMBEDDED_DOCS = ({.*?});\s*const GAZETTEER_DATA", existing_html, re.DOTALL)
        if m_docs:
            try:
                existing_docs = json.loads(m_docs.group(1))
                for k, v in existing_docs.items():
                    if k not in docs_data:
                        v.setdefault("profile", "bjb")
                        docs_data[k] = v
            except Exception:
                pass

    profiles_data = load_all_profiles(root)
    template_content = _assemble_template(root)
    html_content = (
        template_content
        .replace("__VOCAB_JSON__", json.dumps(vocab_data, ensure_ascii=False))
        .replace("__DOCS_JSON__", json.dumps(docs_data, ensure_ascii=False))
        .replace("__GAZETTEER_JSON__", json.dumps(gazetteer_data, ensure_ascii=False))
        .replace("__PROFILES_JSON__", json.dumps(profiles_data, ensure_ascii=False))
        .replace("__DEFAULT_GEMINI_KEY__", json.dumps(""))
        .replace("__DEFAULT_CLAUDE_KEY__", json.dumps(""))
    )

    editor_path.write_text(html_content, encoding="utf-8")
    return editor_path
