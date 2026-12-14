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
    (r"\b(des|im|ins|Anfang|Mitte|Ende|Viertel|Hälfte)\s+l\.(\s*(?:[-–/]\s*\d+\.\s*)?(?:Jhs?\.|Jahrh))", r"\1 1.\2"),
    (r"\bProspektionsar\s+beit\b", "Prospektionsarbeit"),
    (r"\bKoch\s+topf\b", "Kochtopf"),
    (r"\bErfand\s+zahl\s+reiche\b", "Er fand zahlreiche"),
    # Systematic 1970s BJB OCR umlaut & ß restorations (ii->ü, fi->ß, b->ö, I.->1.)
    (r"\bRbmisch(e|er|es|em|en)?\b", r"Römisch\1"),
    (r"\bRomisch(e|er|es|em|en)?\b", r"Römisch\1"),
    (r"\bromisch(e|er|es|em|en)?\b", r"römisch\1"),
    (r"\bRomerstra\s*Ee\b", "Römerstraße"),
    (r"\bRomerstra(?:fi|ss|ß)e\b", "Römerstraße"),
    (r"([a-zäöü])strafie\b", r"\1straße"),
    (r"\bFufiweg\b", "Fußweg"),
    (r"\b(?:Mafistab|Mahstab|JVlafistab)\b", "Maßstab"),
    (r"\bgrofie(n|r|s|m)?\b", r"große\1"),
    (r"\bsprieben\b", "sprießen"),
    (r"\bbstlich(e|en|er|es)?\b", r"östlich\1"),
    (r"\bBbgen\b", "Bögen"),
    (r"\bTbpfer(s|n|ei|eien)?\b", r"Töpfer\1"),
    (r"\bTbpf(e|en|er)?\b", r"Töpf\1"),
    (r"\bKbln", "Köln"),
    (r"\bSiid", "Süd"),
    (r"\bsiid", "süd"),
    (r"\bFriih", "Früh"),
    (r"\bfriih", "früh"),
    (r"schiissel(n)?\b", r"schüssel\1"),
    (r"Schiissel(n)?\b", r"Schüssel\1"),
    (r"stiick(e|en|es|s)?\b", r"stück\1"),
    (r"Stiick(e|en|es|s)?\b", r"Stück\1"),
    (r"\bfiihr(t|te|ten|end|ende|enden|ender)\b", r"führ\1"),
    (r"\bgefiillt(e|en|er|es)?\b", r"gefüllt\1"),
    (r"\bFiill(motiv|motive|ung|schicht)?", r"Füll\1"),
    (r"\bBliite(n)?\b", r"Blüte\1"),
    (r"\bzuriick", "zurück"),
    (r"\bfiinf", "fünf"),
    (r"\biiber\b", "über"),
    (r"\bdariiber\b", "darüber"),
    (r"\bgeschmiickt(e|en|er|es)?\b", r"geschmückt\1"),
    (r"\bBogenschiitze(n)?\b", r"Bogenschütze\1"),
    (r"\bMiinz(e|en|fund|funde|schatz)?\b", r"Münz\1"),
    (r"\bGiirtel", "Gürtel"),
    (r"verfiillung(en)?\b", r"verfüllung\1"),
    (r"\bGrabungsgelande\b", "Grabungsgelände"),
    (r"\bGegenstande(n)?\b", r"Gegenstände\1"),
    (r"\bPerlstabe(n)?\b", r"Perlstäbe\1"),
    (r"\bBlattern\b", "Blättern"),
    (r"\bhangend(e|en|er|es)\b", r"hängend\1"),
    (r"blattrig(e|en|er|es)\b", r"blättrig\1"),
    (r"stabchen\b", "stäbchen"),
    (r"blattchen\b", "blättchen"),
    (r"\bWellentaler(n)?\b", r"Wellentäler\1"),
    (r"\bTaler\b", "Täler"),
    (r"\babwarts\b", "abwärts"),
    (r"\bschrag", "schräg"),
    (r"\baufgefachert(e|en|er|es)?\b", r"aufgefächert\1"),
    # Measure numbering OCR glitch: "(TK 5208). I. Der vom..." -> "(TK 5208). 1. Der vom..."
    (r"(\(TK\s*\d{4}[^)]*\)\.?\s+)I\.(\s+[A-ZÄÖÜ])", r"\g<1>1.\2"),
    # Additional 1970s OCR patterns (Ee->ße, fbrmig->förmig, bse->öse, Mbrtel, Miihlstein, Triimmer, Radchensigillata...)
    (r"\bGefa\s*(?:E|B|ß|fi|h)(es|e|en|bruchstück\w*|beigaben|form\w*|fragment\w*|scherbe\w*|typ\w*|rest\w*|keramik)?\b", r"Gefäß\1"),
    (r"\bAu\s*Eerdem\b", "Außerdem"),
    (r"\bUmri\s*E\b", "Umriß"),
    (r"\bFu\s*Estempel\b", "Fußstempel"),
    (r"\bgro\s*B(e|en|er|es|em)?\b", r"groß\1"),
    (r"\bGro\s*B(e|en|er|es|em)?\b", r"Groß\1"),
    (r"\bVerfarbung(en)?\b", r"Verfärbung\1"),
    (r"\bfur\b", "für"),
    (r"\buber\b", "über"),
    (r"\bsudlich(e|en|er|es)?\b", r"südlich\1"),
    (r"\bostlich(e|en|er|es)?\b", r"östlich\1"),
    (r"\bnordlich(e|en|er|es)?\b", r"nördlich\1"),
    (r"\bHohe\b", "Höhe"),
    (r"\bStarke\b", "Stärke"),
    (r"\bTopfe(n)?\b", r"Töpfe\1"),
    (r"([a-zäöü])\s*Ee(n|s|r|m)?\b", r"\1ße\2"),
    (r"([a-zäöü])\s+E(stempel|erdem)\b", r"\1ß\2"),
    (r"fbrmig(e|en|er|es|em)?\b", r"förmig\1"),
    (r"bse(n)?\b", r"öse\1"),
    (r"\bkbnnte(n)?\b", r"könnte\1"),
    (r"\bnbrdlich(e|en|er|es)?\b", r"nördlich\1"),
    (r"\bRiickseite\b", "Rückseite"),
    (r"\bZ\s*i\s*e\s*g\s*e\s*1\b", "Ziegel"),
    (r"\bTriimmer", "Trümmer"),
    (r"\btriimmer", "trümmer"),
    (r"\btiefgepfliigt\b", "tiefgepflügt"),
    (r"\bDuren\b", "Düren"),
    (r"\bMbrtel", "Mörtel"),
    (r"\bMiihlstein", "Mühlstein"),
    (r"\bRadchensigillata\b", "Rädchensigillata"),
    (r"\b(?:a)?ugusteischtiberisch(e|en|er|es)?\b", r"augusteisch-tiberisch\1"),
    (r"\bGrabern\b", "Gräbern"),
    (r"\bBurg\s*[-–]\s*altendor\s*f\b", "Burgaltendorf"),
    (r"\bLangendor\s+f\b", "Langendorf"),
    # General 1970s OCR umlaut corruption: consonant + "ii" + consonant -> "ü"
    # (100% precision across all 7 BJB volumes; preserves Latin -ii endings and Roman II/III)
    (r"(?<=[bcdfghklmnpqrstvwxzBCDFGHKLMNPQRSTVWXZ])ii(?=[bcdfghklmnpqrstvwxz])", "ü"),
    # Dropped umlaut dots (ä->a, ö->o, ü->u) in 1970s BJB scans
    (r"\b(Trass|Kalk|Ziegel|Kalktrass)?mortel(n|s|reste|resten|estrich|putz)?\b", r"\1mörtel\2"),
    (r"\bMortel(n|s|reste|resten|estrich|putz)?\b", r"Mörtel\1"),
    (r"\b(Holz|Stein|Neben|Haupt|Wohn|Wirtschafts)?gebaude(s|n)?\b", r"\1gebäude\2"),
    (r"\bGebaude(s|n)?\b", r"Gebäude\1"),
    (r"\bArchaolog(ie|isch\w*)\b", r"Archäolog\1"),
    (r"\barchaolog(ie|isch\w*)\b", r"archäolog\1"),
    (r"\bGraber(feld\w*|komplex\w*|gruppe\w*|n)?\b", r"Gräber\1"),
    (r"\bSpatr(?:o|ö|d)misch(e|en|er|es|em)?\b", r"Spätrömisch\1"),
    (r"\bspatr(?:o|ö|d)misch(e|en|er|es|em)?\b", r"spätrömisch\1"),
    (r"bruchst(?:u|tt|ti)ck(e|en|es|s)?\b", r"bruchstück\1"),
    (r"\bRauh\s+wand\s*ige(r|s|n|m)?\b", r"Rauhwandige\1"),
    (r"\brauh\s+wand\s*ige(r|s|n|m)?\b", r"rauhwandige\1"),
    (r"\bSchalchen(s)?\b", r"Schälchen\1"),
    (r"\bTopfer(ei|eien|s|n|stempel)?\b", r"Töpfer\1"),
    (r"\bMunz(e|en|fund\w*|schatz)?\b", r"Münz\1"),
    (r"\bSchussel(n)?\b", r"Schüssel\1"),
    (r"schussel(n)?\b", r"schüssel\1"),
    (r"([a-zäöüß])flache(n)?\b", r"\1fläche\2"),
    (r"([a-zäöüß])statte(n)?\b", r"\1stätte\2"),
    (r"rückstande(n)?\b", r"rückstände\1"),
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
    """Strip inline BJB figure captions / scale bars, then rejoin hyphenated words."""
    # Remove inline figure captions & scale-bar OCR (both line-based and inline before next heading)
    text = re.sub(
        r"(?:(?:\n|^)\s*|(?:(?<=\.)\s+))(?:0\s*m\s+[LIl_—\-\s\d]+)?\d{1,3}\s+[A-ZÄÖÜ][^\n]{2,110}(?:\n[^\n]{1,110})?[-–—]?\s*(?:Maßstab|Mafistab|Mahstab|JVlafistab)\s+\d+[^\n]{0,45}?(?::\s*)?(?=\n|$|\s+(?:Römische\s+Zeit|Bonn|Aachen|Köln))",
        "\n",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"([a-zäöüßA-ZÄÖÜ])\u00ad\s*([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"([a-zäöüß])-\s*\n+\s*([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"(\b[\wöäüß]+)-[\u00ad]?\s*\n+\s*([\wöäüß]+)", r"\1\2", text)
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

    # NFKC decomposes compatibility ligatures (ﬁ->fi, ﬂ->fl, ﬀ->ff, ﬃ->ffi) common in 2000s BJB PDFs
    text = unicodedata.normalize("NFKC", text)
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

    # Normalize OCR-split LVR activity code prefixes inside parens: "(n W2008/0342 )" -> "(nW2008/0342)"
    text = re.sub(r"\(\s*([nNoOpP])\s+([wWiIvVrR]\s*\d{2,4}/\d{3,4})\s*\)", lambda m: f"({m.group(1)}{re.sub(r'\\s+', '', m.group(2))})", text)

    if strip_bjb_headers:
        # 1. Running headers paired with page numbers (e.g. "526 Römische Zeit", "Römische Zeit 599")
        text = re.sub(r"\b(?:R[öo]mische\s+Zeit\s+\d{1,4}|\d{1,4}\s+R[öo]mische\s+Zeit)\b", "", text, flags=re.IGNORECASE)
        # 2. Running headers "442 Ausgrabungen, Funde und Befunde 1997" / "Fundbericht 2008 413"
        text = re.sub(
            r"\b(?:\d{1,4}\s+)?Ausgrabungen,\s+Funde\s+und\s+Befunde\s+\d{4}(?:\s+\d{1,4})?\b",
            "",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"\b(?:\d{1,4}\s+Fundbericht(?:\s+\d{4})?|Fundbericht(?:\s+\d{4})?\s+\d{1,4})\b",
            "",
            text,
            flags=re.IGNORECASE,
        )
        # 3. Standalone epoch/running-header lines (e.g. "Römische Zeit" at top of chapter/page)
        text = re.sub(
            r"(?m)^\s*(?:\d{1,4}\s+)?(?:R[öo]mische\s+Zeit|Vorgeschichte|Mittelalter(?:\s+und\s+Neuzeit)?|Neuzeit|Steinzeit|Metallzeiten)(?:\s+\d{1,4})?\s*$",
            "",
            text,
            flags=re.IGNORECASE,
        )
        # 4. Inline section transition "Römische Zeit" glued directly before a BJB Ort heading
        text = re.sub(
            r"(?<=[\.\)])\s+R[öo]mische\s+Zeit\s+(?=[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)*(?:,\s*(?:Kr\.|Kreis|Rhein-|Erftkreis|Oberberg|Stadt)|\s+1\.|\s+Aachen\b|\s*\())",
            "\n\n",
            text,
        )
        # 5. Figure captions with scale bar (including lowercase "maßstab 1: 2." and inline bare-number captions like "3 Bronzefunde. ... maßstab 1: 2.")
        text = re.sub(
            r"(?:(?<=\n)|^|(?<=\.)\s+)(?:Abb\.\s*)?\d{1,3}\s+[A-ZÄÖÜ][^\n]{2,160}?(?:\n[^\n]{1,120})?\s*Ma[ßfhmalit-]{1,5}\s*stab\s*\d+\s*:\s*\d+\.?",
            "\n",
            text,
            flags=re.IGNORECASE,
        )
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
