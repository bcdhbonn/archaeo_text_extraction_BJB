"""Hierarchical Archaeological Subcomplex Parser (3-Level Model).

Decomposes complex multi-feature measure reports (e.g., cemeteries with
Grab 1..N + uncertain find complexes, or settlements with Stelle/Befund/Grube 1..N)
into a clean 3-level hierarchy:

  Level 1 (Measure / Parent):  Aggregated chronological range, phase counts, GIS pin
  Level 2 (Subcomplex / Child): Grab / Stelle / Fundkomplex with St./Fdnr., own dating,
                                uncertainty flag, and structured anthropology
  Level 3 (Find Item):          Individual object with SKOS label, typology (Drag., Hofh.,
                                Haltern), ware, burial role (Urne, Primär-/Sekundärbeigabe),
                                burn state, shard counts (RS/WS/BS), and measurements
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .chronology import parse_chronology_span
from .ocr_cleaner import dehyphenate
from .skos import SkosVocabulary

# Inline BJB running page headers & figure captions that sometimes interrupt a sentence
_INLINE_HEADER_RE = re.compile(
    r"(?:\n|^)\s*\d{2,4}\s+Ausgrabungen,\s+Funde\s+und\s+Befunde\s+\d{4}[^\n]*?(?:Maßstab\s+\d+\s*:\s*\d+\.?|\n|$)",
    re.IGNORECASE,
)

# Subcomplex boundary markers inside a measure report
# Note: Grab \d+: optionally consumes its own leading "Fdnr. X; St. Y." so it is never double-split!
_COMPLEX_START_RE = re.compile(
    r"(?:(?<=^)|(?<=[\.\?!\n:])\s+)"
    r"(?:"
    r"(?P<grab>(?:Brand|Körper|Urnen)?[Gg]rab\s+\d+[a-z]?)\s*:(?:\s*(?P<grab_meta>Fdnr\.\s*\d+[a-z]?(?:\s*;\s*St\.\s*[\d,\-\s]+)?)\.)?"
    r"|(?P<fdnr>Fdnr\.\s*\d+[a-z]?(?:\s*;\s*St\.\s*[\d,\-\s]+)?)\."
    r"|(?P<feature>(?:Stelle|Befund|Grube|Schnitt|Haus|Gebäude)\s+\d+[a-z]?)\s*:"
    r")"
)

# Context preface indicating subsequent Fdnr. blocks are uncertain graves
_UNCERTAIN_PREFACE_RE = re.compile(
    r"(?:nicht\s+sicher\s+als\s+Gräber|unsicher(?:e|er)?\s+(?:Gräber|Fundkomplexe)|mangels\s+Knochenbrand)",
    re.IGNORECASE,
)

# Trailing complex dating pattern (e.g. " - Erste Hälfte 2. Jh.", " - 2. / 3. Jh.", " - 3. Jh.")
_TRAILING_DATING_RE = re.compile(
    r"[\s]*[-–—]\s*"
    r"("
    r"(?:Erste|Zweite|1\.|2\.|3\.|4\.)\s*(?:Hälfte|Viertel|Drittel)\s*\d+\.?\s*(?:bis\s*\d+\.?\s*)?(?:[-–]|\.\s*)?Jh\.?(?:\s*[nv]\.\s*Chr\.?)?"
    r"|\d+\.\s*/\s*\d+\.\s*Jh\.?(?:\s*[nv]\.\s*Chr\.?)?"
    r"|\d+\.\s*(?:bis|[-–])\s*\d+\.\s*Jh\.?(?:\s*[nv]\.\s*Chr\.?)?"
    r"|\d+\.?\s*[-–]?\s*Jh\.?(?:\s*[nv]\.\s*Chr\.?)?"
    r"|(?:früh|mittel|spät)?(?:römisch|latènezeitlich|eisenzeitlich|merowingerzeitlich|karolingisch|mittelalterlich)[a-zäöüß\s]*"
    r")\s*\.?\s*$",
    re.IGNORECASE,
)

# Numbered inventory items inside a subcomplex ("1-2)", "1)", "3-4)", etc.)
# Guard against "(Abb. 26)" or "(Taf. 12)"!
_ITEM_SPLIT_RE = re.compile(
    r"(?:(?<=^)|(?<=[\.\;\n])\s+)(?<!Abb\.\s)(?<!Taf\.\s)(?<!Fig\.\s)(?P<nr>\d+(?:\s*[-–]\s*\d+)?)\)\s*"
)

# Typology patterns (Drag. 18/31, Hofh. 122, Haltern 98a, Niederbieber 89, etc.)
_TYPOLOGY_RE = re.compile(
    r"\b((?:Drag\.|Hofh\.|Haltern|Niederbieber|Alzei|Chenet|Gose|Stuart|Ritterling|Curle|Ludowici|Form|Typ)\s*\d+[a-z]?(?:/\d+[a-z]?)?)\b",
    re.IGNORECASE,
)

# Ware / surface / material keywords
_WARE_TERMS: tuple[tuple[str, str], ...] = (
    (r"\bTerra\s+sigillata\b", "Terra sigillata"),
    (r"\bTerra\s+nigra\b", "Terra nigra"),
    (r"\bglattw(?:andig)?\.?\b", "glattwandig"),
    (r"\brauh?w(?:andig)?\.?\b", "rauhwandig"),
    (r"\btongr(?:undig)?\.?\b", "tongrundig"),
    (r"\bengob(?:iert)?\.?\b", "engobiert"),
    (r"\bGrießbewurf\b", "Grießbewurf"),
    (r"\bScheibenware\b", "Scheibenware"),
    (r"\bhandaufgebaut\b", "handaufgebaut"),
    (r"\bPechanstrich\b", "Pechanstrich"),
    (r"\bEisen(?:teile)?\b", "Eisen"),
    (r"\bBronze\b", "Bronze"),
    (r"\bGlas\b", "Glas"),
)

# Rim / decorative attributes worth surfacing
_FORM_DETAIL_RE = re.compile(
    r"\b(Karniesrand|Horizontalrand|Schrägrand|herzförmigem?\s+Randprofil|überhängendem?\s+Rand|verdicktem?\s+Innenrand|"
    r"dreirippigem?\s+Henkel|zweirippigem?\s+Henkel|Federnden?\s+Blättchens?|Graffito|Standring)\b",
    re.IGNORECASE,
)


def _clean_ocr_for_complexes(text: str) -> str:
    """Fix common BJB OCR glitches inside grave catalogs without altering meaning."""
    t = dehyphenate(text)
    t = _INLINE_HEADER_RE.sub(" ", t)
    # Rejoin hyphenation broken across an inline page header (e.g. "Horizon-  talrand")
    t = re.sub(r"([a-zäöüß])-\s+([a-zäöüß])", r"\1\2", t)
    # Common OCR typos in Kempen & similar LVR reports
    t = re.sub(r"\burna\s*[\{\(]\s*[\?\}]{1,2}\s*[\)\}]?", "urna(?)", t, flags=re.IGNORECASE)
    t = re.sub(r"\bKrug\s*\(P\)", "Krug(?)", t)
    t = re.sub(r"\b(\d+)\s*-\s*Jh\.", r"\1. Jh.", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()


def _normalize_dating_phrase(raw: str) -> str:
    """Normalize a German dating phrase like 'Erste Hälfte 2. Jh.' -> '1. Hälfte 2. Jh. n. Chr.'."""
    s = raw.strip().rstrip(".")
    s = re.sub(r"^Erste\b", "1.", s, flags=re.IGNORECASE)
    s = re.sub(r"^Zweite\b", "2.", s, flags=re.IGNORECASE)
    s = re.sub(r"^Dritte\b", "3.", s, flags=re.IGNORECASE)
    s = re.sub(r"^Vierte\b", "4.", s, flags=re.IGNORECASE)
    s = re.sub(r"\b(\d+)\s*-\s*Jh\.?", r"\1. Jh.", s)
    s = re.sub(r"\s*/\s*", "–", s)
    s = re.sub(r"\s+bis\s+", "–", s, flags=re.IGNORECASE)
    if re.search(r"\bJh\.?$", s) and not re.search(r"[nv]\.\s*Chr", s):
        s = re.sub(r"\bJh\.?$", "Jh. n. Chr.", s)
    return s


def _parse_anthropology(snippet: str) -> dict[str, Any]:
    """Parse structured anthropological data from a Knochenbrand / Leichenbrand entry."""
    anthro: dict[str, Any] = {}
    m_w = re.search(r"(?:ca\.\s*)?(\d+(?:[.,]\d+)?)\s*g\b", snippet, re.IGNORECASE)
    if m_w:
        anthro["weight_g"] = float(m_w.group(1).replace(",", "."))
        if anthro["weight_g"].is_integer():
            anthro["weight_g"] = int(anthro["weight_g"])

    # Age
    m_age = re.search(
        r"\b(\d{1,2}\s*[-–]\s*\d{1,2}\s*(?:J\.|Jahre)|erwachsen|infans\s*[I12]*|juvenil|adult|matur|senil|Kind)\b",
        snippet,
        re.IGNORECASE,
    )
    if m_age:
        anthro["age"] = re.sub(r"\s*[-–]\s*", "–", m_age.group(1).strip())

    # Sex
    low = snippet.lower()
    if "nicht bestimmbar" in low:
        anthro["sex"] = "unbestimmbar"
        anthro["sex_symbol"] = "?"
    elif "nicht untersucht" in low:
        anthro["sex"] = "nicht untersucht"
        anthro["sex_symbol"] = "–"
    elif "tendenz männlich" in low or "eher männlich" in low:
        anthro["sex"] = "tend. männlich"
        anthro["sex_symbol"] = "♂?"
    elif "tendenz weiblich" in low or "eher weiblich" in low:
        anthro["sex"] = "tend. weiblich"
        anthro["sex_symbol"] = "♀?"
    elif re.search(r"\bmännlich\b", low):
        anthro["sex"] = "männlich"
        anthro["sex_symbol"] = "♂"
    elif re.search(r"\bweiblich\b", low):
        anthro["sex"] = "weiblich"
        anthro["sex_symbol"] = "♀"

    # Cremation quality & special notes
    if "vollkommene verbrennung" in low:
        anthro["cremation"] = "vollkommene Verbrennung"
    notes: list[str] = []
    if "grünspan" in low:
        notes.append("Grünspan")
    if "angebacken" in low:
        notes.append("an Eisen angebacken")
    if "nicht untersucht" in low:
        notes.append("nicht untersucht")
    if notes:
        anthro["note"] = ", ".join(notes)

    # Compact UI badge summary
    parts: list[str] = []
    if "weight_g" in anthro:
        parts.append(f"{anthro['weight_g']} g")
    if "age" in anthro:
        parts.append(anthro["age"])
    if "sex_symbol" in anthro and anthro["sex_symbol"] != "–":
        parts.append(anthro["sex_symbol"])
    elif anthro.get("sex") == "nicht untersucht":
        parts.append("nicht unters.")
    if parts:
        anthro["summary"] = " · ".join(parts)
    return anthro


def _parse_shards(snippet: str) -> dict[str, int]:
    """Extract shard counts (RS, WS, BS, Boden, Henkel)."""
    shards: dict[str, int] = {}
    for key, pat in (
        ("rs", r"\b(\d+)\s*RS\b"),
        ("ws", r"\b(\d+)\s*WS\b"),
        ("bs", r"\b(\d+)\s*BS\b"),
        ("boden", r"\b(\d+)\s*B(?:oden|öden)\b"),
        ("henkel", r"\b(\d+)\s*Henkel(?:ansatz|bruchstücke?)?\b"),
    ):
        m = re.search(pat, snippet)
        if m:
            shards[key] = int(m.group(1))
    return shards


def _parse_measurements(snippet: str) -> dict[str, str]:
    """Extract vessel measurements (Rdm., Bdm., H.)."""
    meas: dict[str, str] = {}
    for key, pat in (
        ("rdm_cm", r"\bRdm\.?\s*(?:ca\.?\s*)?(\d+(?:[.,]\s*\d+)?(?:\s*bzw\.?\s*\d+(?:[.,]\s*\d+)?)?)\s*cm"),
        ("bdm_cm", r"\bBdm\.?\s*(?:ca\.?\s*)?(\d+(?:[.,]\s*\d+)?(?:\s*bzw\.?\s*\d+(?:[.,]\s*\d+)?)?)\s*cm"),
        ("h_cm", r"\bH\.?\s*(?:ca\.?\s*)?(\d+(?:[.,]\s*\d+)?)\s*cm"),
    ):
        m = re.search(pat, snippet, re.IGNORECASE)
        if m:
            meas[key] = re.sub(r"([.,])\s+(\d)", r"\1\2", m.group(1).strip())
    return meas


def _parse_find_item(nr: str, snippet: str, vocab: SkosVocabulary) -> dict[str, Any]:
    """Parse a single numbered find item inside a subcomplex."""
    clean = snippet.strip().rstrip(";.")
    low = clean.lower()

    # Main object label: take leading phrase before first comma
    head = re.split(r"[,;]", clean, maxsplit=1)[0].strip()
    # Strip trailing parentheticals or "(?)" for clean SKOS lookup
    uncertain = bool(re.search(r"\(\?\)|urna\(\?\)|evtl\.|unklar|nicht sicher", clean, re.IGNORECASE))
    head_clean = re.sub(r"\(\?\)", "", head).strip()
    head_clean = re.sub(r"\(Abb\.\s*\d+\)", "", head_clean).strip()
    # If head starts with a shard count like "1 WS" or "8 zusammenpassende WS", classify as Scherbe/Keramik
    if re.match(r"^\d+\s+(?:zusammenpassende\s+)?(?:RS|WS|BS)\b", head_clean):
        if "terra sigillata" in low:
            label = "Terra Sigillata (Scherben)"
        elif "rauhw" in low:
            label = "Rauhwandige Keramik (Scherben)"
        else:
            label = head_clean
    elif re.match(r"^Oberteil\s+einer\s+", head_clean, re.IGNORECASE):
        label = re.sub(r"^Oberteil\s+einer\s+", "", head_clean, flags=re.IGNORECASE).strip()
    elif re.match(r"^Mindestens\s+\d+\s+", head_clean, re.IGNORECASE):
        label = re.sub(r"^Mindestens\s+\d+\s+", "", head_clean, flags=re.IGNORECASE).strip()
    else:
        # Remove leading quantity ("4 Nägel", "6 kleine Eisenteile")
        label = re.sub(r"^\d+\s+(?:kleine\s+)?", "", head_clean).strip()

    # Trim descriptive tail ("Krug mit dreirippigem Henkel" -> "Krug") for crisp badge label
    short_label = re.split(r"\s+mit\s+", label, maxsplit=1)[0].strip()
    if len(short_label) > 36:
        short_label = short_label[:35].rstrip() + "…"

    # SKOS resolution
    skos_lbl, _ = vocab.resolve_concept(short_label)
    if not skos_lbl:
        # Try first noun token (e.g. "Topf/Becher" -> "Topf", "Schere bzw. Messer" -> "Schere")
        first_tok = re.split(r"[/\s]", short_label)[0]
        skos_lbl, _ = vocab.resolve_concept(first_tok)
    if not skos_lbl and "knochenbrand" in low:
        skos_lbl = "Leichenbrand"
    elif not skos_lbl and ("nägel" in low or "nagel" in low):
        skos_lbl = "Nagel (Befestigungselement)"
    elif not skos_lbl and "terra sigillata" in low:
        skos_lbl = "Terra Sigillata"
    elif not skos_lbl and "fußschale" in low:
        skos_lbl = "Schale (Gefäß)"
    elif not skos_lbl and re.search(r"\b(?:rs|ws|bs)\b", low):
        skos_lbl = "Keramik"

    # Burial role
    role = ""
    if "knochenbrand" in low or "leichenbrand" in low:
        role = "Leichenbrand"
    elif "urna" in low or "urne" in low:
        role = "Urne"
    elif "primärbeigabe" in low:
        role = "Primärbeigabe"
    elif "sekundärbeigabe" in low:
        role = "Sekundärbeigabe"

    # Burn state
    burned = ""
    if "teils verbrannt" in low:
        burned = "teils verbrannt"
    elif "stark verbrannt" in low:
        burned = "stark verbrannt"
    elif "unverbrannt" in low:
        burned = "unverbrannt"
    elif "verbrannt" in low:
        burned = "verbrannt"
    elif "verschmaucht" in low:
        burned = "verschmaucht"

    # Typology & ware
    typs = [m.group(1) for m in _TYPOLOGY_RE.finditer(clean)]
    wares = [w_lbl for w_pat, w_lbl in _WARE_TERMS if re.search(w_pat, clean, re.IGNORECASE)]
    details = [m.group(1) for m in _FORM_DETAIL_RE.finditer(clean)]

    item: dict[str, Any] = {
        "nr": nr,
        "label": short_label or label,
        "skos": skos_lbl or "",
        "typ": ", ".join(dict.fromkeys(typs)),
        "ware": ", ".join(dict.fromkeys(wares)),
        "details": ", ".join(dict.fromkeys(details)),
        "role": role,
        "burned": burned,
        "uncertain": uncertain,
        "shards": _parse_shards(clean),
        "measurements": _parse_measurements(clean),
        "raw_snippet": clean[:220],
    }
    return item


def _format_aggregated_range(start_y: int | None, end_y: int | None, phase_labels: list[str]) -> str:
    """Create a human-readable aggregated dating label from subcomplex phases."""
    if not phase_labels:
        return ""
    if len(phase_labels) == 1:
        return phase_labels[0]
    if start_y is not None and end_y is not None:
        def _fmt_bound(y: int, is_end: bool) -> str:
            if y == 0 and not is_end:
                return "1. Jh. n. Chr."
            if y > 0:
                jh = (y // 100) + 1 if not is_end else ((y - 1) // 100) + 1
                rem = y % 100
                if not is_end and rem == 0:
                    return f"1. Hälfte {jh}. Jh."
                if not is_end and rem == 50:
                    return f"2. Hälfte {jh}. Jh."
                if is_end and rem == 50:
                    return f"1. Hälfte {jh}. Jh. n. Chr."
                return f"{jh}. Jh. n. Chr."
            return f"{abs(y)} v. Chr."

        lo = _fmt_bound(start_y, False)
        hi = _fmt_bound(end_y, True)
        if lo.replace(" n. Chr.", "") == hi.replace(" n. Chr.", ""):
            return hi
        return f"{lo} – {hi}"
    return f"{phase_labels[0]} – {phase_labels[-1]}"


def parse_measure_complexes(section_text: str, vocab: SkosVocabulary) -> dict[str, Any]:
    """Detect and parse hierarchical subcomplexes inside a measure report.

    Returns an empty dict if the measure has fewer than 2 subcomplexes
    (keeping simple single-feature reports compact and untouched).
    """
    if not section_text or len(section_text) < 120:
        return {}

    cleaned = _clean_ocr_for_complexes(section_text)
    matches = list(_COMPLEX_START_RE.finditer(cleaned))
    if len(matches) < 2:
        return {}

    # Detect where an "uncertain grave complex" preface appears (e.g. Kempen "Drei Fundkomplexe...")
    uncertain_after_pos: int | None = None
    m_unc = _UNCERTAIN_PREFACE_RE.search(cleaned)
    if m_unc:
        uncertain_after_pos = m_unc.start()

    subcomplexes: list[dict[str, Any]] = []
    phase_counter: Counter[str] = Counter()
    phase_sort_key: dict[str, tuple[int, int]] = {}
    all_starts: list[int] = []
    all_ends: list[int] = []
    total_graves = 0
    total_uncertain = 0
    total_items = 0

    for i, m in enumerate(matches):
        seg_start = m.start()
        seg_end = matches[i + 1].start() if i + 1 < len(matches) else len(cleaned)
        body = cleaned[m.end() : seg_end].strip()

        # Trim trailing summary / literature sentences from the last block ("Dieses ist das erste...", "Vgl. C. Bridger...")
        if i == len(matches) - 1:
            body = re.split(
                r"(?:\.\s+)(?:Dieses\s+ist|Dies\s+ist|Insgesamt|Zusammenfassend|Vgl\.\s+[A-Z]|Lit\.)",
                body,
                maxsplit=1,
            )[0].strip()
        else:
            # Trim an uncertain-preface sentence right before the next Fdnr. block
            body = re.split(
                r"(?:\.\s+)(?:Drei|Zwei|Mehrere|Weitere)\s+Fundkomplexe\b",
                body,
                maxsplit=1,
            )[0].strip()

        grab_lbl = m.group("grab")
        fdnr_lbl = m.group("fdnr")
        feat_lbl = m.group("feature")

        stelle_nr = ""
        fund_nr = ""
        is_uncertain = False

        if grab_lbl:
            label = grab_lbl.strip()
            anchor_text = f"{label}:"
            complex_type = "Brandgrab" if "brandgr" in cleaned.lower() else "Grab"
            total_graves += 1
            meta_str = (m.group("grab_meta") or "").strip()
            if meta_str:
                parts_meta = [p.strip() for p in meta_str.split(";")]
                fund_nr = parts_meta[0]
                stelle_nr = parts_meta[1] if len(parts_meta) > 1 else ""
            else:
                m_meta = re.match(r"^(Fdnr\.\s*\d+[a-z]?)(?:\s*;\s*(St\.\s*[\d,\-\s]+))?\.?\s*", body)
                if m_meta:
                    fund_nr = m_meta.group(1).strip()
                    stelle_nr = (m_meta.group(2) or "").strip()
                    body = body[m_meta.end() :].strip()
        elif fdnr_lbl:
            parts_meta = [p.strip() for p in fdnr_lbl.split(";")]
            fund_nr = parts_meta[0]
            stelle_nr = parts_meta[1] if len(parts_meta) > 1 else ""
            label = f"Fundkomplex {fund_nr}"
            anchor_text = fund_nr
            is_uncertain = uncertain_after_pos is not None and seg_start >= uncertain_after_pos
            complex_type = "Fundkomplex (Grab unsicher)" if is_uncertain else "Fundkomplex"
            if is_uncertain:
                total_uncertain += 1
        else:
            label = (feat_lbl or "Befund").strip()
            anchor_text = f"{label}:"
            complex_type = label.split()[0]

        # Extract trailing complex dating ("- Erste Hälfte 2. Jh.")
        dating_raw = ""
        dating_norm = ""
        c_start: int | None = None
        c_end: int | None = None
        m_dat = _TRAILING_DATING_RE.search(body)
        if m_dat:
            dating_raw = m_dat.group(1).strip()
            dating_norm = _normalize_dating_phrase(dating_raw)
            body = body[: m_dat.start()].strip()
            c_start, c_end = parse_chronology_span(dating_norm)

        if dating_norm:
            phase_counter[dating_norm] += 1
            phase_sort_key[dating_norm] = (c_start if c_start is not None else 9999, c_end if c_end is not None else 9999)
        if c_start is not None:
            all_starts.append(c_start)
        if c_end is not None:
            all_ends.append(c_end)

        # Parse numbered items (or single unnumbered item if Fdnr. has no "1)" numbering)
        item_matches = list(_ITEM_SPLIT_RE.finditer(body))
        items: list[dict[str, Any]] = []
        anthropology: dict[str, Any] = {}

        if item_matches:
            for j, im in enumerate(item_matches):
                i_start = im.end()
                i_end = item_matches[j + 1].start() if j + 1 < len(item_matches) else len(body)
                i_snip = body[i_start:i_end].strip()
                item = _parse_find_item(im.group("nr").strip(), i_snip, vocab)
                if item["role"] == "Leichenbrand":
                    anthropology = _parse_anthropology(i_snip)
                    item["anthropology"] = anthropology
                items.append(item)
        elif body:
            # Single-item find complex (e.g. "Oberteil einer Fußschale (Abb. 26)..." or "8 zusammenpassende WS, Terra sigillata, Drag. 33(?)")
            item = _parse_find_item("1", body, vocab)
            if dating_norm:
                item["item_dating"] = dating_norm
            items.append(item)

        total_items += len(items)
        subcomplexes.append({
            "id": f"cx_{i + 1}",
            "label": label,
            "complex_type": complex_type,
            "fund_nr": fund_nr,
            "stelle_nr": stelle_nr,
            "uncertain": is_uncertain,
            "dating_raw": dating_raw,
            "dating_norm": dating_norm,
            "start_year": c_start,
            "end_year": c_end,
            "anthropology": anthropology,
            "items": items,
            "anchor_text": anchor_text,
        })

    ordered_phases = sorted(phase_counter.keys(), key=lambda p: phase_sort_key.get(p, (9999, 9999)))
    agg_start = min(all_starts) if all_starts else None
    agg_end = max(all_ends) if all_ends else None
    agg_label = _format_aggregated_range(agg_start, agg_end, ordered_phases)

    return {
        "subcomplexes": subcomplexes,
        "phase_summary": [{"phase": p, "count": phase_counter[p]} for p in ordered_phases],
        "aggregated_start_year": agg_start,
        "aggregated_end_year": agg_end,
        "aggregated_dating": agg_label,
        "total_graves": total_graves,
        "total_uncertain_complexes": total_uncertain,
        "total_items": total_items,
    }
