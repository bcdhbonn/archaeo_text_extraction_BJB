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


# Preceding & trailing clause-level negation guards (e.g. "keine Funde", "Ziegel oder Mauerreste wurden nicht beobachtet.")
_PRE_NEGATION_RE = re.compile(r"\b(?:keine|kein|ohne|keinerlei|nicht)\s+(?:[a-zäöüß]+\s+){0,2}$", re.IGNORECASE)
_POST_NEGATION_RE = re.compile(
    r"^[^\.!?\n;]{0,85}\b(?:"
    r"(?:wurde[n]?|konnte[n]?|lie[ßs]en\s+sich|sind|war(?:en)?)\s+(?:nicht|keine?|nirgends)\s+"
    r"(?:beobachtet|festgestellt|angetroffen|nachgewiesen|gefunden|erhalten|erkennbar|vorhanden)"
    r"|fehlte[n]?"
    r")\b",
    re.IGNORECASE,
)


def _is_negated_span(raw_text: str, st: int, en: int) -> bool:
    if _PRE_NEGATION_RE.search(raw_text[max(0, st - 45) : st]):
        return True
    if _POST_NEGATION_RE.search(raw_text[en : min(len(raw_text), en + 110)]):
        return True
    return False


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
        # Add common German umlaut plurals & archaeological synonyms so words like "Töpfen", "Krüge", "Gräber", "Wurt", "Lager" always match
        _UMLAUT_EXTRAS: dict[str, tuple[tuple[str, str], ...]] = {
            "fund": (
                ("töpfe", "Topf (Behälter)"), ("töpfen", "Topf (Behälter)"),
                ("krüge", "Krug (Gefäß)"), ("krügen", "Krug (Gefäß)"),
                ("näpfe", "Napf"), ("näpfen", "Napf"),
                ("schüsseln", "Schüssel (Gefäß)"),
            ),
            "befund": (
                ("gräber", "Grab"), ("gräbern", "Grab"),
                ("gräben", "Graben"), ("öfen", "Ofen"),
                ("wälle", "Wall"), ("wällen", "Wall"),
                ("türme", "Turm"), ("türmen", "Turm"),
                ("schächte", "Schacht"), ("höfe", "Hof"),
                ("wurt", "Wurt"), ("wurten", "Wurt"),
            ),
        }
        for extra_k, extra_pref in _UMLAUT_EXTRAS.get(span_cat, ()):
            label_to_pref.setdefault(extra_k, extra_pref)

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
                if _is_negated_span(raw_text, st, en):
                    continue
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
            if _is_negated_span(raw_text, st, en):
                continue
            match_text = raw_text[st:en]
            if cat == "datierung" and any(k in match_text.lower() for k in ("hälfte", "jahrh", "jh.")):
                skos_label, skos_type = vocab.resolve_concept(match_text)
            elif re.match(r"^(?:Niederbieber|Alzei|Alzey|Gose|Arentsburg|Holdeurn|Hofheim|Hofh\.)\s*\d+", match_text, re.IGNORECASE):
                skos_label, skos_type = vocab.resolve_concept(match_text)
                if not skos_label or skos_label.lower() in ("gose", "arentsburg", "niederbieber", "alzei", "holdeurn", "hofheim"):
                    skos_label = match_text.strip()
                    skos_type = "broader"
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
            if _is_negated_span(raw_text, st, en):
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

    def _clean_cell(v: Any) -> str:
        s = str(v if v is not None else "").strip()
        return "-" if (not s or s.lower() in ("nan", "none", "null")) else s

    def _dedup_norm_field(raw_val: Any, *, is_dating: bool = False, sec_low: str = "") -> str:
        s = _clean_cell(raw_val)
        if s == "-":
            return "-"
        skip = {
            "fund (objekt)", "fund", "befund", "keine angaben", "keine angabe",
            "ohne funde", "keine funde", "ohne datierende funde", "ohne befunde", "keine befunde",
        }
        by_key: dict[str, str] = {}
        order: list[str] = []
        for tok in re.split(r"[,;]", s):
            t = tok.strip()
            if not t or t == "-":
                continue
            if is_dating and t.lower().startswith("römische eisenzeit") and "römische eisenzeit" not in sec_low:
                t = "Römische Zeit (SKOS)"
            ck = re.sub(r"\s*\(skos\)", "", t, flags=re.IGNORECASE).strip().lower()
            if not ck or ck in skip:
                continue
            if ck not in by_key:
                by_key[ck] = t
                order.append(ck)
            elif "(skos)" in t.lower() and "(skos)" not in by_key[ck].lower():
                by_key[ck] = t
        return ", ".join(by_key[k] for k in order) or "-"

    # Pre-index section ranges per row so we can sync newly matched SKOS spans (Alzei/Niederbieber/Wurt/Mayener Ware) into table_rows
    section_bounds_by_row: dict[str, tuple[int, int]] = {}
    for i, (sec_start, row_id, _, _) in enumerate(row_sections):
        sec_end = row_sections[i + 1][0] if i + 1 < len(row_sections) else len(raw_text)
        section_bounds_by_row[row_id] = (sec_start, sec_end)

    _SYNC_SPAN_RE = re.compile(
        r"^(?:Alzei\s+\d+|Niederbieber\s+\d+|Gose\s+\d+|Arentsburg\s+\d+|Holdeurn\s+\d+|Hofh(?:eim)?\.?\s*\d+|Mayener\s+Ware|Belgische\s+Ware|Pingsdorfer\s+Ware|Rädchensigillata|Knickwandschüssel|Bilderschüssel|Reliefschüssel|Umfassungsmauer|La\s+Graufesenque|Wurt|Halterner\s+Kochtopf|Weinamphore|Soßenamphore|Schrägrandbecher|Kleinfestung|Handelsstation|Bodenverfärbung|Kulturschicht|Brandschicht)",
        re.IGNORECASE,
    )

    from .gis import georeference_record

    table_rows = []
    for idx, row in df.iterrows():
        row_id = f"row_{idx}"
        sec_txt = section_texts_by_row.get(row_id, "")
        sec_low = sec_txt.lower()
        dat_str = _dedup_norm_field(row.get("datierung_norm", "-"), is_dating=True, sec_low=sec_low)
        st_yr, en_yr = parse_chronology_span(dat_str)
        raw_mart = _clean_cell(row.get("massnahme_art", ""))
        m_art = raw_mart if raw_mart != "-" else detect_massnahme_art(sec_txt or _clean_cell(row.get("evidence_quote", "")))

        cx_data = parse_measure_complexes(sec_txt, vocab)
        if cx_data and cx_data.get("aggregated_dating"):
            dat_str = cx_data["aggregated_dating"]
            if cx_data.get("aggregated_start_year") is not None:
                st_yr = cx_data["aggregated_start_year"]
            if cx_data.get("aggregated_end_year") is not None:
                en_yr = cx_data["aggregated_end_year"]

        # Sync specific newly-matched SKOS spans in this measure's text into befunde/funde
        extra_b: list[str] = []
        extra_f: list[str] = []
        s_lo, s_hi = section_bounds_by_row.get(row_id, (-1, -1))
        if s_lo >= 0:
            for sp in filtered_spans:
                if s_lo <= sp["start"] < s_hi:
                    skos_val = str(sp.get("skos") or "").strip()
                    skos_clean = re.sub(r"\s*\(skos\)", "", skos_val, flags=re.IGNORECASE).strip()
                    if skos_clean and _SYNC_SPAN_RE.match(skos_clean):
                        tagged = f"{skos_clean} (SKOS)"
                        if sp.get("category") == "befund":
                            extra_b.append(tagged)
                        elif sp.get("category") == "fund":
                            extra_f.append(tagged)

        bef_raw = _clean_cell(row.get("befunde_norm", "-"))
        fun_raw = _clean_cell(row.get("funde_norm", "-"))
        if extra_b:
            bef_raw = (", ".join(([bef_raw] if bef_raw != "-" else []) + extra_b))
        if extra_f:
            fun_raw = (", ".join(([fun_raw] if fun_raw != "-" else []) + extra_f))

        ort_clean = _clean_cell(row.get("ort", "-"))
        kreis_clean = _clean_cell(row.get("kreis", "-"))
        # Validate & auto-fill Kreis against verified Rhineland Gazetteer + kreisfreie Städte
        _KREISFREIE = {
            "bonn": "Stadt Bonn", "köln": "Stadt Köln", "aachen": "Städteregion Aachen",
            "düsseldorf": "Stadt Düsseldorf", "duisburg": "Stadt Duisburg", "essen": "Stadt Essen",
            "krefeld": "Stadt Krefeld", "mönchengladbach": "Stadt Mönchengladbach",
            "oberhausen": "Stadt Oberhausen", "leverkusen": "Stadt Leverkusen",
            "solingen": "Stadt Solingen", "remscheid": "Stadt Remscheid", "wuppertal": "Stadt Wuppertal",
        }
        ort_base = ort_clean.split("-")[0].strip().lower()
        official_kreis = _KREISFREIE.get(ort_clean.lower()) or _KREISFREIE.get(ort_base) or ""
        if not official_kreis:
            gaz_hit = gaz.get(ort_clean.lower()) or gaz.get(ort_base)
            if gaz_hit and gaz_hit.get("landkreis"):
                official_kreis = str(gaz_hit["landkreis"]).strip()
        if official_kreis and official_kreis not in ("-", "nan", "None"):
            k_low = kreis_clean.lower().replace("kr.", "kreis")
            off_low = official_kreis.lower()
            off_core = re.sub(r"^(?:kreis|stadt|städteregion|rhein-kreis|rhein-sieg-|rhein-erft-)\s*", "", off_low).strip()
            if kreis_clean == "-" or (off_core and off_core not in k_low and off_low not in k_low):
                kreis_clean = official_kreis
        geo = georeference_record({"ort": ort_clean, "kreis": kreis_clean, "text": sec_txt[:600]}, profile="bjb")

        row_obj: dict[str, Any] = {
            "id": row_id,
            "page": _clean_cell(row.get("Seitenzahl", "-")),
            "ort": ort_clean,
            "kreis": kreis_clean,
            "massnahme": _clean_cell(row.get("massnahme_id", "-")),
            "massnahme_art": m_art,
            "datierung": dat_str,
            "befunde": _dedup_norm_field(bef_raw),
            "funde": _dedup_norm_field(fun_raw),
            "autor": _clean_cell(row.get("autor", "-")),
            "start_year": st_yr,
            "end_year": en_yr,
            "lat": geo.get("lat"),
            "lon": geo.get("lon"),
            "coord_tier": geo.get("tier_num"),
            "uncertainty_m": geo.get("uncertainty_m"),
            "coord_source": geo.get("coord_source", ""),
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
            auszug = str(r.get("text_auszug", "") or "").strip()
            dekor = str(r.get("dekor", "") or "").strip()
            body = auszug if (auszug and (not dekor or dekor[:30] in auszug)) else (f"{auszug}\nDekor: {dekor}".strip() if dekor else auszug)
            lines.append(f"{header}\n{details}\n{body}")
        raw_text = "\n\n".join(lines)

    from .gis import georeference_record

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
