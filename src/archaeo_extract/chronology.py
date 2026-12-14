"""Chronology parser: converts archaeological dating strings into numeric [start_year, end_year] spans.

Supports:
- Absolute year ranges: '750–690 v. Chr.', '260-275 n. Chr.', '(730–700)'
- Centuries & halves: '2. Hälfte 3. Jh. n. Chr.', '5. Jh. v. Chr.', '1./2. Jh.'
- Named archaeological epochs & Roman emperors (iDAI.chronontology-aligned ranges)
"""

from __future__ import annotations

import re

# Approximate canonical year ranges (negative = BCE / v. Chr., positive = CE / n. Chr.)
EPOCH_YEAR_RANGES: dict[str, tuple[int, int]] = {
    "paläolithikum": (-300000, -9600),
    "mesolithikum": (-9600, -5500),
    "neolithikum": (-5500, -2200),
    "bandkeramik": (-5500, -4900),
    "michelsberger": (-4400, -3500),
    "bronzezeit": (-2200, -800),
    "urnenfelder": (-1300, -800),
    "spätbronze": (-1300, -800),
    "eisenzeit": (-800, -50),
    "hallstatt": (-800, -450),
    "latène": (-450, -50),
    "frühlatène": (-450, -250),
    "frührömisch": (-50, 70),
    "römische kaiserzeit": (1, 375),
    "römische zeit": (-50, 450),
    "römisch": (-50, 450),
    "spätrömisch": (284, 476),
    "völkerwanderung": (375, 568),
    "merowinger": (481, 751),
    "frühmittelalter": (500, 1050),
    "karolinger": (751, 911),
    "ottonen": (919, 1024),
    "hochmittelalter": (1050, 1250),
    "spätmittelalter": (1250, 1500),
    "mittelalter": (500, 1500),
    "frühe neuzeit": (1500, 1800),
    "neuzeit": (1500, 1950),
    # Roman emperors
    "augustus": (-27, 14),
    "tiberius": (14, 37),
    "caligula": (37, 41),
    "claudius": (41, 54),
    "nero": (54, 68),
    "vespasian": (69, 79),
    "titus": (79, 81),
    "domitian": (81, 96),
    "nerva": (96, 98),
    "trajan": (98, 117),
    "hadrian": (117, 138),
    "antoninus pius": (138, 161),
    "mark aurel": (161, 180),
    "marc aurel": (161, 180),
    "commodus": (180, 192),
    "septimius severus": (193, 211),
    "caracalla": (211, 217),
    "gordian iii": (238, 244),
    "philippus": (244, 249),
    "gallienus": (253, 268),
    "diokletian": (284, 305),
    "konstantin": (306, 337),
    "constantin": (306, 337),
    # Roman dynasty & ceramic horizon phases
    "augusteisch-tiberisch": (-27, 37),
    "augusteisch": (-27, 14),
    "gallo-römisch": (-50, 450),
    "frühflavisch": (69, 85),
    "flavisch": (69, 96),
    "spätflavisch": (85, 96),
    "trajanisch": (98, 117),
    "hadrianisch": (117, 138),
    "antoninisch": (138, 192),
    "severisch": (193, 235),
    "niederbieberhorizont": (190, 260),
    # Greek geometric pottery phases (CVA)
    "pg": (-1050, -900),
    "fg": (-900, -850),
    "mg": (-850, -760),
    "sg": (-760, -700),
    "subg": (-700, -650),
}


def _century_subspan(expr: str, century: int, is_bc: bool) -> tuple[int, int]:
    """Resolve a century qualifier ('Anfang', 'Mitte', '2. Hälfte', '1. Drittel', 'Ende', ...) to (start, end)."""
    base = -century * 100 if is_bc else (century - 1) * 100
    low = expr.lower()
    if re.search(r"\b(?:1\.|erste[ns]?)\s*viertel\b|\banfang\b|\bfrüh(?:e[nsr]?|es)\b", low):
        return base, base + 25
    if re.search(r"\b(?:2\.|zweite[ns]?)\s*viertel\b", low):
        return base + 25, base + 50
    if re.search(r"\b(?:3\.|dritte[ns]?)\s*viertel\b", low):
        return base + 50, base + 75
    if re.search(r"\b(?:4\.|vierte[ns]?|letzte[ns]?)\s*viertel\b|\bende\b|\bausgehend(?:e[nsr]?|es)?\b|\bspät(?:e[nsr]?|es)\b", low):
        return base + 75, base + 100
    if re.search(r"\b(?:1\.|erste[ns]?)\s*drittel\b", low):
        return base, base + 33
    if re.search(r"\b(?:2\.|zweite[ns]?|mittlere[ns]?)\s*drittel\b", low):
        return base + 33, base + 67
    if re.search(r"\b(?:3\.|dritte[ns]?|letzte[ns]?)\s*drittel\b", low):
        return base + 67, base + 100
    if re.search(r"\b(?:1\.|erste[ns]?)\s*hälfte\b", low):
        return base, base + 50
    if re.search(r"\b(?:2\.|zweite[ns]?)\s*hälfte\b", low):
        return base + 50, base + 100
    if re.search(r"\bmitte\b", low):
        return base + 40, base + 60
    return base, base + 100


def _extract_century_num(expr: str) -> int | None:
    m = re.search(r"(\d{1,2})\.\s*(?:jh\.?|jhs\.?|jahrh|$)", expr.lower())
    if m:
        return int(m.group(1))
    return None


def _parse_single_chronology_span(s: str) -> tuple[int | None, int | None]:
    low = s.strip().lower()
    if not low:
        return None, None

    # 1. Explicit year range e.g. "750–690 v. Chr." or "120-180 n. Chr."
    m_yr = re.search(r"(\d{2,4})\s*[–\-/]\s*(\d{2,4})\s*(v\.\s*chr\.?|n\.\s*chr\.?)?", low)
    if m_yr:
        y1, y2 = int(m_yr.group(1)), int(m_yr.group(2))
        era = m_yr.group(3) or ""
        is_bc = "v." in era or (not era and y1 > y2)
        if is_bc:
            return -max(y1, y2), -min(y1, y2)
        return min(y1, y2), max(y1, y2)

    is_bc = "v. chr" in low or "v.chr" in low

    # 2. Compositional "Von ... bis ..." century phrases
    # e.g. "Mitte bis zweite Hälfte 2. Jahrh.", "Ende 1. bis Anfang 2. Jh.", "ausgehendes 2. bis 1. Hälfte 3. Jh."
    if re.search(r"\b(?:jh\.?|jhs\.?|jahrh)", low) and re.search(r"\bbis\b", low):
        parts = re.split(r"\bbis\b", low, maxsplit=1)
        if len(parts) == 2:
            left_expr, right_expr = parts[0].strip(), parts[1].strip()
            c_right = _extract_century_num(right_expr)
            c_left = _extract_century_num(left_expr)
            if c_left is None:
                c_left = c_right
            if c_right is None:
                c_right = c_left
            if c_left is not None and c_right is not None:
                l_start, _ = _century_subspan(left_expr, c_left, is_bc)
                _, r_end = _century_subspan(right_expr, c_right, is_bc)
                return min(l_start, r_end), max(l_start, r_end)

    # 3. Century range e.g. "2. und 3. Jahrhunderts n. Chr.", "2. u. 3. Jh.", "1./2. Jh.", "2.-3. Jh."
    m_crange = re.search(
        r"(\d{1,2})\.\s*(?:und|u\.|bis|[–\-/])\s*(\d{1,2})\.\s*(?:jh\.|jhs\.|jahrh)",
        low,
    )
    if m_crange:
        c1, c2 = int(m_crange.group(1)), int(m_crange.group(2))
        if is_bc:
            return -max(c1, c2) * 100, -(min(c1, c2) - 1) * 100
        return (min(c1, c2) - 1) * 100, max(c1, c2) * 100

    # 4. Single century with optional qualifier ("Mitte 2. Jh.", "2. Hälfte 3. Jh.", "1. Drittel 4. Jh.")
    m_cent = re.search(r"(\d{1,2})\.\s*(?:jh\.?|jhs\.?|jahrh)", low)
    if m_cent:
        c = int(m_cent.group(1))
        return _century_subspan(low[: m_cent.end()], c, is_bc)

    # 5. Named epoch / emperor / CVA style phase
    starts: list[int] = []
    ends: list[int] = []
    for key, (st, en) in EPOCH_YEAR_RANGES.items():
        if re.search(r"\b" + re.escape(key), low):
            starts.append(st)
            ends.append(en)
    if starts:
        return min(starts), max(ends)

    return None, None


_MULTI_DATING_SPLIT_RE = re.compile(
    r"[,;]|\b(?:und\s+(?:insbesondere|vor\s+allem|auch|ferner)\s+(?:im|in\s+der|aus\s+dem)?|sowie\s+(?:im|in\s+der|aus\s+dem)?|und\s+(?:im|in\s+der)\b)",
    re.IGNORECASE,
)


def parse_chronology_span(text: str) -> tuple[int | None, int | None]:
    """Return (start_year, end_year) in astronomical/historical integers (negative = BCE), or (None, None).

    Automatically splits multi-dating phrases (e.g. 'Ende des 1. Jahrh. n. Chr. und insbesondere im 2. und 3. Jahrh. n. Chr.')
    and merges all sub-spans (preferring specific century/year spans over broad 'Römische Zeit' when combined).
    """
    if not text or not isinstance(text, str):
        return None, None
    s = text.strip()
    clauses = [c.strip() for c in _MULTI_DATING_SPLIT_RE.split(s) if c and c.strip()]
    if len(clauses) <= 1:
        return _parse_single_chronology_span(s)

    specific_spans: list[tuple[int, int]] = []
    broad_spans: list[tuple[int, int]] = []
    for cl in clauses:
        st, en = _parse_single_chronology_span(cl)
        if st is None or en is None:
            continue
        if (en - st) >= 450 and re.search(r"\brömisch", cl, re.IGNORECASE) and not re.search(r"\d", cl):
            broad_spans.append((st, en))
        else:
            specific_spans.append((st, en))

    chosen = specific_spans or broad_spans
    if not chosen:
        return _parse_single_chronology_span(s)
    return min(x[0] for x in chosen), max(x[1] for x in chosen)


_CENTURY_RANGE_RE = re.compile(
    r"\b(\d{1,2})\.\s*(?:[-–]|bis|und|u\.|/)\s*(\d{1,2})\.\s*(?:Jh\.?|Jhs\.?|Jahrh(?:undert(?:s|es)?)?)(?:\s*(v\.\s*Chr\.?|n\.\s*Chr\.?))?",
    re.IGNORECASE,
)


def expand_century_ranges(text: str) -> list[str]:
    """Expand inclusive century ranges like '1.–4. Jh.' into all individual HECTOR SKOS centuries:
    ['1. Jahrhundert n. Chr. (SKOS)', '2. Jahrhundert n. Chr. (SKOS)', '3. Jahrhundert n. Chr. (SKOS)', '4. Jahrhundert n. Chr. (SKOS)'].
    """
    if not text or not isinstance(text, str):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for m in _CENTURY_RANGE_RE.finditer(text):
        c1, c2 = int(m.group(1)), int(m.group(2))
        era_raw = (m.group(3) or "").lower()
        is_bc = "v." in era_raw
        era_lbl = "v. Chr." if is_bc else "n. Chr."
        lo, hi = min(c1, c2), max(c1, c2)
        if hi - lo > 10 or lo < 1 or hi > 21:
            continue
        seq = range(hi, lo - 1, -1) if is_bc else range(lo, hi + 1)
        for c in seq:
            lbl = f"{c}. Jahrhundert {era_lbl} (SKOS)"
            if lbl not in seen:
                seen.add(lbl)
                out.append(lbl)
    return out
