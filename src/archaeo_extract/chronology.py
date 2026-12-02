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
    # Greek geometric pottery phases (CVA)
    "pg": (-1050, -900),
    "fg": (-900, -850),
    "mg": (-850, -760),
    "sg": (-760, -700),
    "subg": (-700, -650),
}


def parse_chronology_span(text: str) -> tuple[int | None, int | None]:
    """Return (start_year, end_year) in astronomical/historical integers (negative = BCE), or (None, None)."""
    if not text or not isinstance(text, str):
        return None, None
    s = text.strip()
    low = s.lower()

    # 1. Explicit year range e.g. "750–690 v. Chr." or "120-180 n. Chr."
    m_yr = re.search(r"(\d{2,4})\s*[–\-/]\s*(\d{2,4})\s*(v\.\s*chr\.?|n\.\s*chr\.?)?", low)
    if m_yr:
        y1, y2 = int(m_yr.group(1)), int(m_yr.group(2))
        era = m_yr.group(3) or ""
        is_bc = "v." in era or (not era and y1 > y2)
        if is_bc:
            return -max(y1, y2), -min(y1, y2)
        return min(y1, y2), max(y1, y2)

    # 2. Century / half-century e.g. "2. Hälfte 3. Jh. n. Chr." or "5. Jh. v. Chr."
    is_bc = "v. chr" in low or "v.chr" in low
    m_half = re.search(r"(erste|1\.|zweite|2\.)\s*hälfte\s*(?:des\s+)?(\d{1,2})\.\s*(?:jh\.|jahrh)", low)
    if m_half:
        first_half = "1" in m_half.group(1) or "erste" in m_half.group(1)
        c = int(m_half.group(2))
        if is_bc:
            return (-c * 100, -c * 100 + 50) if first_half else (-c * 100 + 50, -(c - 1) * 100)
        return ((c - 1) * 100, (c - 1) * 100 + 50) if first_half else ((c - 1) * 100 + 50, c * 100)

    m_cent = re.search(r"(\d{1,2})\.\s*(?:jh\.|jahrh)", low)
    if m_cent:
        c = int(m_cent.group(1))
        if is_bc:
            return -c * 100, -(c - 1) * 100
        return (c - 1) * 100, c * 100

    # 3. Named epoch / emperor / CVA style phase
    starts: list[int] = []
    ends: list[int] = []
    for key, (st, en) in EPOCH_YEAR_RANGES.items():
        if re.search(r"\b" + re.escape(key), low):
            starts.append(st)
            ends.append(en)
    if starts:
        return min(starts), max(ends)

    return None, None
