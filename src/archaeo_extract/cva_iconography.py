"""CVA Iconography, Vessel-Form, Figure & Geometric Motif Text Extractor.

Reads CVA (*Corpus Vasorum Antiquorum*) German catalog descriptions and extracts:
  - `formen`: Vessel shapes (Krater, Skyphos, Amphore, Oinochoe, Kantharos, Pyxis, Vogelrhyton, ...)
  - `figuren`: Figurative depictions (Pferd, Vogel, Wasservogel, Hirsch, Krieger, Schlange, Fisch, ...)
  - `motive`: Geometric & floral ornaments (Mäander, Zickzack, Raute, Dreieck, Rosette, Schachbrett, ...)
  - `zonen`: Vessel decoration zones (AS, IS, Hals, Schulter, Bauch, Metope, Bildfeld, Lippe, Deckel, ...)

Also produces exact character-offset spans for live highlighting in `annotation_editor.html`.
"""

from __future__ import annotations

import re
from typing import Any

# Ordered longest/most-specific first per category
CVA_FORM_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bVogelrhyton(?:s|a)?\b", "Vogelrhyton"),
    (r"\bBauchamphore(?:n)?\b", "Bauchamphore"),
    (r"\bHalsamphore(?:n)?\b", "Halsamphore"),
    (r"\bAmphore(?:n)?\b|\bAmphora\b", "Amphore"),
    (r"\bOinochoe(?:n)?\b", "Oinochoe"),
    (r"\bKrater(?:s|e|en)?\b", "Krater"),
    (r"\bSkyphos\b|\bSkyphoi\b", "Skyphos"),
    (r"\bKantharos\b|\bKantharoi\b", "Kantharos"),
    (r"\bPyxis\b|\bPyxiden\b", "Pyxis"),
    (r"\bAryballos\b|\bAryballoi\b", "Aryballos"),
    (r"\bLekythos\b|\bLekythen\b", "Lekythos"),
    (r"\bKalathos\b|\bKalathoi\b", "Kalathos"),
    (r"\bPithos\b|\bPithoi\b", "Pithos"),
    (r"\bKotyle(?:n)?\b", "Kotyle"),
    (r"\bKanne(?:n)?\b", "Kanne"),
    (r"\bKrug(?:s|es)?\b|\bKrüge(?:n)?\b", "Krug"),
    (r"\bSchale(?:n)?\b", "Schale"),
    (r"\bTeller(?:s|n)?\b", "Teller"),
    (r"\bBecher(?:s|n)?\b", "Becher"),
    (r"\bTasse(?:n)?\b", "Tasse"),
    (r"\bDeckel(?:s|n)?\b", "Deckel"),
    (r"\bGefäß(?:es|e|en)?\b", "Gefäß"),
)

CVA_FIGURE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bWasservogel\b|\bWasservögel(?:n)?\b", "Wasservogel"),
    (r"\bVogel(?:s)?\b|\bVögel(?:n)?\b", "Vogel"),
    (r"\bPferd(?:es|e|en)?\b", "Pferd"),
    (r"\bReiter(?:s|n)?\b", "Reiter"),
    (r"\bWagenlenker(?:s|n)?\b", "Wagenlenker"),
    (r"\bKrieger(?:s|n)?\b", "Krieger"),
    (r"\bTänzer(?:in|innen|n|s)?\b", "Tänzer"),
    (r"\bTrauernde(?:r|n)?\b", "Trauernde"),
    (r"\bMensch(?:en)?\b|\bmenschliche[rn]?\s+Figur(?:en)?\b", "Menschliche Figur"),
    (r"\bHirsch(?:es|e|en)?\b", "Hirsch"),
    (r"\bSteinbock(?:s|es)?\b|\bSteinböcke(?:n)?\b", "Steinbock"),
    (r"\bZiege(?:n)?\b", "Ziege"),
    (r"\bLöwe(?:n)?\b", "Löwe"),
    (r"\bStier(?:es|e|en)?\b", "Stier"),
    (r"\bHund(?:es|e|en)?\b", "Hund"),
    (r"\bFisch(?:es|e|en)?\b", "Fisch"),
    (r"\bSchlange(?:n)?\b(?!linie)", "Schlange"),
    (r"\bSphinx(?:en)?\b", "Sphinx"),
    (r"\bKentaur(?:en)?\b", "Kentaur"),
    (r"\bVierfüßler(?:s|n)?\b", "Vierfüßler"),
    (r"\bTierfries(?:es|e)?\b", "Tierfries"),
    (r"\bTier(?:es|e|en)?\b", "Tier"),
)

CVA_MOTIF_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bHakenmäander(?:s|n)?\b", "Hakenmäander"),
    (r"\bStufenmäander(?:s|n)?\b", "Stufenmäander"),
    (r"\bZinnenmäander(?:s|n)?\b", "Zinnenmäander"),
    (r"\bMäander(?:band|fries|s|n)?\b", "Mäander"),
    (r"\bZickzack(?:band|bänder|linie|linien|muster|s)?\b", "Zickzack"),
    (r"\bGitterraute(?:n)?\b", "Gitterraute"),
    (r"\bRautenkette(?:n)?\b", "Rautenkette"),
    (r"\bRaute(?:n)?\b", "Raute"),
    (r"\bGitterdreieck(?:s|e|en)?\b", "Gitterdreieck"),
    (r"\bDreieck(?:s|e|en)?\b", "Dreieck"),
    (r"\bStrahlenkranz(?:es)?\b|\bStrahlen\b", "Strahlenkranz"),
    (r"\bkonzentrische[rn]?\s+(?:Kreis(?:e|en)?|Halbkreis(?:e|en)?)\b", "Konzentrische Kreise"),
    (r"\bPunktkreis(?:es|e|en)?\b", "Punktkreis"),
    (r"\bPunktrosette(?:n)?\b", "Punktrosette"),
    (r"\bRosette(?:n)?\b", "Rosette"),
    (r"\bStern(?:es|e|en)?\b", "Stern"),
    (r"\bKreis(?:es|e|en)?\b", "Kreis"),
    (r"\bHalbkreis(?:es|e|en)?\b", "Halbkreis"),
    (r"\bSchachbrett(?:muster|band|s)?\b", "Schachbrettmuster"),
    (r"\bWellenlinie(?:n)?\b|\bgewellte[rn]?\s+(?:Horizontal)?linie(?:n)?\b", "Wellenlinie"),
    (r"\bSchlangenlinie(?:n)?\b", "Schlangenlinie"),
    (r"\bSanduhr(?:muster|en)?\b", "Sanduhr"),
    (r"\bHakenkreuz(?:es|e|en)?\b|\bSwastika(?:s)?\b", "Hakenkreuz / Swastika"),
    (r"\bMalteserkreuz(?:es|e)?\b", "Malteserkreuz"),
    (r"\bDoppelaxt\b|\bDoppeläxte(?:n)?\b", "Doppelaxt"),
    (r"\bKreuz(?:es|e|en)?\b", "Kreuz"),
    (r"\bFischgrät(?:muster|band)?\b", "Fischgrätmuster"),
    (r"\bLeiterband\b|\bLeitermuster\b", "Leiterband"),
    (r"\bPunkt(?:linie|linien|reihe|reihen|band|bänder)\b|\bTupfen\b", "Punktlinie / Tupfen"),
    (r"\bPalmette(?:n)?\b", "Palmette"),
    (r"\bLotos(?:blüte|knospe)?\b", "Lotos"),
    (r"\bRanke(?:n)?\b", "Ranke"),
    (r"\bBlatt(?:fries|kranz|muster)?\b|\bBlätter(?:n)?\b|\bBlättchen\b", "Blattmotiv"),
    (r"\bTriglyphe(?:n)?\b", "Triglyphe"),
    (r"\bMetope(?:n)?\b", "Metope"),
    (r"\bSchraffur(?:en)?\b|\bschraffiert(?:e|en|er|es|em)?\b|\bKreuzschraffur\b|\bGittermuster\b", "Schraffur / Gitter"),
    (r"\bQuerstreifen\b", "Querstreifen"),
    (r"\bHorizontallinie(?:n)?\b|\bwaagerechte[rn]?\s+Linie(?:n)?\b", "Horizontallinien"),
    (r"\bVertikallinie(?:n)?\b|\bvertikale[rn]?\s+Linie(?:n)?\b", "Vertikallinien"),
    (r"\bFirnisband\b|\bFirnisbänder(?:n)?\b|\bumlaufende[rn]?\s+Streifen\b|\bStreifen\b", "Streifen / Firnisband"),
    (r"\bBogen(?:fries|reihe)?\b|\bBögen\b", "Bogenmotiv"),
    (r"\bWinkel(?:band|haken|reihe|n)?\b", "Winkelmuster"),
)

CVA_ZONE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bAS\s*:", "Außenseite (AS)"),
    (r"\bIS\s*:", "Innenseite (IS)"),
    (r"\bHals(?:zone|feld)?\b", "Hals"),
    (r"\bSchulter(?:zone|feld)?\b", "Schulter"),
    (r"\bBauch(?:zone|feld)?\b", "Bauch"),
    (r"\bHenkel(?:zone|ansatz|n)?\b", "Henkel"),
    (r"\bBildfeld(?:es|er|ern)?\b", "Bildfeld"),
    (r"\bLippe(?:n)?\b", "Lippe"),
    (r"\bStandring(?:es|s)?\b", "Standring"),
    (r"\bMündung(?:srand|s)?\b", "Mündung"),
)


def extract_cva_iconography(text: str) -> dict[str, list[str]]:
    """Extract deduplicated canonical lists of `formen`, `figuren`, `motive`, and `zonen` from CVA text."""
    if not text:
        return {"formen": [], "figuren": [], "motive": [], "zonen": []}

    def _scan(patterns: tuple[tuple[str, str], ...]) -> list[str]:
        found: list[str] = []
        seen: set[str] = set()
        for pat, label in patterns:
            if re.search(pat, text, re.IGNORECASE):
                if label not in seen:
                    seen.add(label)
                    found.append(label)
        return found

    return {
        "formen": _scan(CVA_FORM_PATTERNS),
        "figuren": _scan(CVA_FIGURE_PATTERNS),
        "motive": _scan(CVA_MOTIF_PATTERNS),
        "zonen": _scan(CVA_ZONE_PATTERNS),
    }


def scan_cva_iconography_spans(raw_text: str) -> list[dict[str, Any]]:
    """Scan a CVA document text and return non-overlapping highlight spans for forms, figures, motifs & zones."""
    spans: list[dict[str, Any]] = []
    # Map into the editor's visual categories while preserving exact CVA semantic labels:
    # - figur -> 'befund' (rose/crimson highlight so figures pop!)
    # - motiv -> 'datierung' (amber highlight for ornaments/motifs!)
    # - form  -> 'fund' (teal highlight for vessel shapes!)
    cat_specs = (
        (CVA_FIGURE_PATTERNS, "befund", "Figur", 4),
        (CVA_MOTIF_PATTERNS, "datierung", "Motiv", 3),
        (CVA_FORM_PATTERNS, "fund", "Form", 2),
    )
    for patterns, ui_cat, prefix, prio in cat_specs:
        for pat, label in patterns:
            for m in re.finditer(pat, raw_text, re.IGNORECASE):
                spans.append({
                    "start": m.start(),
                    "end": m.end(),
                    "category": ui_cat,
                    "text": raw_text[m.start() : m.end()],
                    "row_id": "",
                    "skos": f"{prefix}: {label}",
                    "skos_type": "direct",
                    "_prio": prio,
                })

    spans.sort(key=lambda s: (s["start"], -s["_prio"], -(s["end"] - s["start"])))
    filtered: list[dict[str, Any]] = []
    last_end = 0
    for s in spans:
        if s["start"] >= last_end:
            s.pop("_prio", None)
            filtered.append(s)
            last_end = s["end"]
    return filtered
