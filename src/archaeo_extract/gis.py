"""Precision-aware Python GIS & Linked-Open-Data (CIDOC-CRM / JSON-LD) engine for batch workflows.

Supports:
- Tier 0: Direct Gauß-Krüger (DHDN Zone 2/3 -> WGS84) & German TK25 sheet math + vector offsets
- Tier 1: Profile-aware Gazetteer (Rhineland BJB + Ancient Mediterranean CVA with Pleiades URIs)
- WGS84 -> ETRS89 / UTM32N conversion
- Rich GeoJSON export (with uncertainty_m, chronology start/end years, ETRS89, Pleiades URIs)
- CIDOC-CRM JSON-LD export for Linked Open Data interoperability
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .chronology import parse_chronology_span
from .editor_builder import load_gazetteer

CVA_PLEIADES_GAZETTEER: dict[str, dict[str, Any]] = {
    "argos, heraion": {"place": "Argos, Heraion", "lat": 37.6914, "lon": 22.7753, "uncertainty_m": 400, "pleiades": "https://pleiades.stoa.org/places/570107"},
    "heraion": {"place": "Argos, Heraion", "lat": 37.6914, "lon": 22.7753, "uncertainty_m": 400, "pleiades": "https://pleiades.stoa.org/places/570107"},
    "argos": {"place": "Argos", "lat": 37.6333, "lon": 22.7333, "uncertainty_m": 1500, "pleiades": "https://pleiades.stoa.org/places/570106"},
    "tiryns": {"place": "Tiryns", "lat": 37.5994, "lon": 22.7997, "uncertainty_m": 500, "pleiades": "https://pleiades.stoa.org/places/570745"},
    "mykene": {"place": "Mykene", "lat": 37.7308, "lon": 22.7561, "uncertainty_m": 600, "pleiades": "https://pleiades.stoa.org/places/570491"},
    "athen, dipylon": {"place": "Athen, Dipylon / Kerameikos", "lat": 37.9784, "lon": 23.7185, "uncertainty_m": 350, "pleiades": "https://pleiades.stoa.org/places/579885"},
    "dipylon": {"place": "Athen, Dipylon / Kerameikos", "lat": 37.9784, "lon": 23.7185, "uncertainty_m": 350, "pleiades": "https://pleiades.stoa.org/places/579885"},
    "athen": {"place": "Athen", "lat": 37.9755, "lon": 23.7275, "uncertainty_m": 2500, "pleiades": "https://pleiades.stoa.org/places/579885"},
    "attika": {"place": "Attika (Region)", "lat": 38.0167, "lon": 23.8167, "uncertainty_m": 18000, "pleiades": "https://pleiades.stoa.org/places/579888"},
    "korinth": {"place": "Korinth", "lat": 37.9061, "lon": 22.8803, "uncertainty_m": 1500, "pleiades": "https://pleiades.stoa.org/places/570182"},
    "böotien": {"place": "Böotien", "lat": 38.3667, "lon": 23.1000, "uncertainty_m": 20000, "pleiades": "https://pleiades.stoa.org/places/540688"},
    "theben": {"place": "Theben", "lat": 38.3208, "lon": 23.3189, "uncertainty_m": 1500, "pleiades": "https://pleiades.stoa.org/places/541138"},
    "eretria": {"place": "Eretria", "lat": 38.3931, "lon": 23.7942, "uncertainty_m": 1000, "pleiades": "https://pleiades.stoa.org/places/540775"},
    "olympia": {"place": "Olympia", "lat": 37.6386, "lon": 21.6300, "uncertainty_m": 500, "pleiades": "https://pleiades.stoa.org/places/570531"},
    "delphi": {"place": "Delphi", "lat": 38.4824, "lon": 22.5010, "uncertainty_m": 500, "pleiades": "https://pleiades.stoa.org/places/540726"},
    "samos": {"place": "Samos", "lat": 37.6900, "lon": 26.9422, "uncertainty_m": 5000, "pleiades": "https://pleiades.stoa.org/places/599925"},
    "rhodos": {"place": "Rhodos", "lat": 36.4341, "lon": 28.2176, "uncertainty_m": 10000, "pleiades": "https://pleiades.stoa.org/places/589993"},
    "kreta": {"place": "Kreta", "lat": 35.2401, "lon": 24.8093, "uncertainty_m": 30000, "pleiades": "https://pleiades.stoa.org/places/589748"},
}

_DIRECTION_AZIMUTH: dict[str, float] = {
    "n": 0.0, "nördlich": 0.0, "nord": 0.0,
    "no": 45.0, "nö": 45.0, "nordöstlich": 45.0,
    "o": 90.0, "östlich": 90.0, "ost": 90.0,
    "so": 135.0, "sö": 135.0, "südöstlich": 135.0,
    "s": 180.0, "südlich": 180.0, "süd": 180.0,
    "sw": 225.0, "südwestlich": 225.0,
    "w": 270.0, "westlich": 270.0, "west": 270.0,
    "nw": 315.0, "nordwestlich": 315.0,
}


def gauss_krueger_to_wgs84(rechts: float, hoch: float) -> tuple[float, float] | None:
    """Convert German Gauß-Krüger (DHDN Bessel 1841, zones 2-5) to WGS84 (lat, lon)."""
    zone = int(rechts // 1_000_000)
    if zone < 2 or zone > 5:
        return None
    lon0 = zone * 3.0
    y = rechts - zone * 1_000_000 - 500_000
    x = hoch

    a = 6377397.155
    f = 1.0 / 299.1528128
    b = a * (1.0 - f)
    e2 = (a * a - b * b) / (a * a)
    ep2 = (a * a - b * b) / (b * b)
    n = (a - b) / (a + b)

    alpha = ((a + b) / 2.0) * (1.0 + n**2 / 4.0 + n**4 / 64.0)
    beta = (-3.0 * n) / 2.0 + (9.0 * n**3) / 16.0
    gamma = (15.0 * n**2) / 16.0 - (15.0 * n**4) / 32.0
    delta = (-35.0 * n**3) / 48.0

    sigma = x / alpha
    phi_f = sigma - beta * math.sin(2 * sigma) - gamma * math.sin(4 * sigma) - delta * math.sin(6 * sigma)
    cos_p, tan_p = math.cos(phi_f), math.tan(phi_f)
    t2 = tan_p * tan_p
    eta2 = ep2 * cos_p * cos_p
    N = a / math.sqrt(1.0 - e2 * math.sin(phi_f) ** 2)

    phi_b = (
        phi_f
        - (tan_p * (1 + eta2) / (2 * N * N)) * y**2
        + (tan_p * (5 + 3 * t2 + 6 * eta2 - 6 * t2 * eta2) / (24 * N**4)) * y**4
    )
    lam_b = math.radians(lon0) + y / (N * cos_p) - ((1 + 2 * t2 + eta2) / (6 * N**3 * cos_p)) * y**3

    sin_p, cos_pb = math.sin(phi_b), math.cos(phi_b)
    sin_l, cos_l = math.sin(lam_b), math.cos(lam_b)
    v = a / math.sqrt(1.0 - e2 * sin_p * sin_p)
    xb, yb, zb = v * cos_pb * cos_l, v * cos_pb * sin_l, v * (1 - e2) * sin_p

    dx, dy, dz = 598.1, 73.7, 418.2
    rx, ry, rz = math.radians(0.202 / 3600), math.radians(0.045 / 3600), math.radians(-2.455 / 3600)
    s = 1.0 + 6.7e-6

    xw = dx + s * (xb + rz * yb - ry * zb)
    yw = dy + s * (-rz * xb + yb + rx * zb)
    zw = dz + s * (ry * xb - rx * yb + zb)

    aw, fw = 6378137.0, 1.0 / 298.257223563
    e2w = 2 * fw - fw * fw
    p = math.hypot(xw, yw)
    lat = math.atan2(zw, p * (1.0 - e2w))
    for _ in range(5):
        nw = aw / math.sqrt(1.0 - e2w * math.sin(lat) ** 2)
        lat = math.atan2(zw + e2w * nw * math.sin(lat), p)
    lon = math.atan2(yw, xw)
    return round(math.degrees(lat), 6), round(math.degrees(lon), 6)


def tk25_to_wgs84(tk_code: str | int) -> dict[str, Any] | None:
    """Convert German TK25 sheet number (e.g. 'TK 5208') to center (lat, lon) and bounds."""
    digits = re.sub(r"\D", "", str(tk_code))
    if len(digits) != 4:
        return None
    num = int(digits)
    row, col = divmod(num, 100)
    if not (10 <= row <= 86 and 1 <= col <= 57):
        return None
    north = 56.0 - row * 0.1
    south = north - 0.1
    west = 5.8333333333 + (col - 1) / 6.0
    east = west + 1.0 / 6.0
    return {
        "lat": round((north + south) / 2.0, 6),
        "lon": round((west + east) / 2.0, 6),
        "bounds": [[south, west], [north, east]],
        "uncertainty_m": 5500,
        "tk": digits,
    }


def offset_point(lat: float, lon: float, distance_m: float, azimuth_deg: float) -> tuple[float, float]:
    """Displace a WGS84 point by distance_m along azimuth_deg (0=N, 90=E, 180=S, 270=W)."""
    R = 6371000.0
    d_r = distance_m / R
    brng = math.radians(azimuth_deg)
    lat1, lon1 = math.radians(lat), math.radians(lon)
    lat2 = math.asin(math.sin(lat1) * math.cos(d_r) + math.cos(lat1) * math.sin(d_r) * math.cos(brng))
    lon2 = lon1 + math.atan2(
        math.sin(brng) * math.sin(d_r) * math.cos(lat1),
        math.cos(d_r) - math.sin(lat1) * math.sin(lat2),
    )
    return round(math.degrees(lat2), 6), round(math.degrees(lon2), 6)


def parse_relative_vector(text: str) -> tuple[float, float] | None:
    """Parse relative distance + direction such as '800 m nordwestlich' or '1,5 km sö.'."""
    m = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(km|m)\s+(nördlich|nordöstlich|östlich|südöstlich|südlich|südwestlich|westlich|nordwestlich|no|nö|so|sö|sw|nw|n|o|s|w)\.?\b",
        text,
        re.IGNORECASE,
    )
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    dist_m = val * 1000.0 if m.group(2).lower() == "km" else val
    az = _DIRECTION_AZIMUTH.get(m.group(3).lower())
    if az is None:
        return None
    return dist_m, az


def wgs84_to_utm32(lat: float, lon: float) -> tuple[int, int]:
    """Convert WGS84 (lat, lon) to ETRS89 / UTM Zone 32N (easting, northing)."""
    a, f, k0 = 6378137.0, 1.0 / 298.257223563, 0.9996
    e2 = 2 * f - f * f
    ep2 = e2 / (1 - e2)
    phi, lam, lam0 = math.radians(lat), math.radians(lon), math.radians(9.0)
    N = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    T = math.tan(phi) ** 2
    C = ep2 * math.cos(phi) ** 2
    A = math.cos(phi) * (lam - lam0)
    M = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * phi
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * phi)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * phi)
        - (35 * e2**3 / 3072) * math.sin(6 * phi)
    )
    easting = k0 * N * (A + (1 - T + C) * A**3 / 6 + (5 - 18 * T + T**2 + 72 * C - 58 * ep2) * A**5 / 120) + 500000
    northing = k0 * (M + N * math.tan(phi) * (A**2 / 2 + (5 - T + 9 * C + 4 * C**2) * A**4 / 24 + (61 - 58 * T + T**2 + 600 * C - 330 * ep2) * A**6 / 720))
    return round(easting), round(northing)


def georeference_record(
    record: dict[str, Any],
    *,
    profile: str = "bjb",
    gazetteer: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Enrich a BJB or CVA record with coordinates, precision tier, uncertainty_m, ETRS89, and chronology years."""
    rec = dict(record)
    is_cva = profile.lower() == "cva"

    # Chronology start/end years
    dating_text = (
        f"{rec.get('datierung_stufe', '')} {rec.get('datierung_jahre', '')}"
        if is_cva
        else f"{rec.get('datierung_norm', '')} {rec.get('datierung_roh', '')}"
    )
    start_yr, end_yr = parse_chronology_span(dating_text)
    rec["start_year"] = start_yr
    rec["end_year"] = end_yr

    ort = str(rec.get("herkunft_fundort" if is_cva else "ort", "") or "").strip()
    context = f"{rec.get('massnahme_id', '')} {ort} {rec.get('text_auszug', '')}"

    if not is_cva:
        # Tier 0a: Gauß-Krüger
        m_gk = re.search(r"\b[rR]\.?\s*(\d{2})\s*(\d{2})\s*(\d{2,3})\s*[,;/\s]+\s*[hH]\.?\s*(\d{2})\s*(\d{2})\s*(\d{2,3})\b", context)
        if m_gk:
            r_s = m_gk.group(1) + m_gk.group(2) + m_gk.group(3)
            h_s = m_gk.group(4) + m_gk.group(5) + m_gk.group(6)
            if len(r_s) == 6:
                r_s += "0"
            if len(h_s) == 6:
                h_s += "0"
            conv = gauss_krueger_to_wgs84(int(r_s), int(h_s))
            if conv:
                e, n = wgs84_to_utm32(*conv)
                rec.update(lat=conv[0], lon=conv[1], tier=0, uncertainty_m=50, coord_source=f"GK R {r_s} / H {h_s}", etrs89_e=e, etrs89_n=n)
                return rec

        # Tier 0b: TK25
        m_tk = re.search(r"\b(?:TK(?:\s*25)?|Mtbl\.?|Messtischblatt)\s*(\d{4})\b", context, re.IGNORECASE)
        if m_tk:
            tk = tk25_to_wgs84(m_tk.group(1))
            if tk:
                e, n = wgs84_to_utm32(tk["lat"], tk["lon"])
                rec.update(lat=tk["lat"], lon=tk["lon"], tier=0, uncertainty_m=5500, coord_source=f"TK25 {tk['tk']}", etrs89_e=e, etrs89_n=n)
                return rec

        # Tier 1: Rheinland Gazetteer + optional relative vector offset
        gaz = gazetteer if gazetteer is not None else load_gazetteer()
        raw_ort = ort.lower()
        parts = [p.strip() for p in re.split(r"[\-–,/]+", raw_ort) if len(p.strip()) >= 3]
        for cand in [raw_ort, re.sub(r"^(bad|sankt|st\.)\s+", "", raw_ort), *reversed(parts)]:
            if cand in gaz:
                hit = gaz[cand]
                lat, lon = float(hit["lat"]), float(hit["lon"])
                unc = 1500
                src = f"Gazetteer: {hit['place']}"
                vec = parse_relative_vector(context)
                if vec:
                    lat, lon = offset_point(lat, lon, vec[0], vec[1])
                    unc = 300
                    src += f" (+{int(vec[0])}m Vektor)"
                e, n = wgs84_to_utm32(lat, lon)
                rec.update(lat=lat, lon=lon, tier=1, uncertainty_m=unc, coord_source=src, etrs89_e=e, etrs89_n=n)
                return rec
    else:
        raw_ort = ort.lower()
        is_art_market = bool(re.search(r"kunsthandel|erworben|sammlung|auktion", raw_ort))
        for key in sorted(CVA_PLEIADES_GAZETTEER.keys(), key=len, reverse=True):
            if key in raw_ort:
                hit = CVA_PLEIADES_GAZETTEER[key]
                rec.update(
                    lat=hit["lat"],
                    lon=hit["lon"],
                    tier=1,
                    uncertainty_m=max(hit["uncertainty_m"], 5000) if is_art_market else hit["uncertainty_m"],
                    pleiades_uri=hit["pleiades"],
                    provenance_type="art_market" if is_art_market else "findspot",
                    coord_source=f"CVA/Pleiades: {hit['place']}",
                )
                return rec

    return rec


def export_geojson(records: list[dict[str, Any]], out_path: str | Path, *, name: str = "ArchaeoExtract") -> Path:
    """Export georeferenced records to a QGIS-ready GeoJSON FeatureCollection."""
    features = []
    for r in records:
        if r.get("lat") is None or r.get("lon") is None:
            continue
        props = {k: v for k, v in r.items() if k not in ("lat", "lon")}
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]},
            "properties": props,
        })
    fc = {"type": "FeatureCollection", "name": name, "features": features}
    path = Path(out_path)
    path.write_text(json.dumps(fc, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def export_cidoc_crm_jsonld(records: list[dict[str, Any]], out_path: str | Path, *, profile: str = "bjb") -> Path:
    """Export records as Linked Open Data (CIDOC-CRM / GeoSPARQL JSON-LD)."""
    graph = []
    for idx, r in enumerate(records):
        item_id = f"urn:archaeo-extract:{profile}:{idx + 1}"
        node: dict[str, Any] = {
            "@id": item_id,
            "@type": "crm:E22_Human-Made_Object" if profile == "cva" else "crm:E27_Site",
            "rdfs:label": r.get("gefaessform") if profile == "cva" else f"{r.get('ort', '-')} ({r.get('massnahme_id', '-')})",
            "crm:P4_has_time-span": {
                "@type": "crm:E52_Time-Span",
                "rdfs:label": r.get("datierung_stufe") if profile == "cva" else r.get("datierung_norm", "-"),
                "crm:P82a_begin_of_the_begin": r.get("start_year"),
                "crm:P82b_end_of_the_end": r.get("end_year"),
            },
        }
        if r.get("lat") is not None and r.get("lon") is not None:
            place_node: dict[str, Any] = {
                "@type": "crm:E53_Place",
                "rdfs:label": r.get("herkunft_fundort") if profile == "cva" else r.get("ort", "-"),
                "geo:asWKT": f"POINT({r['lon']} {r['lat']})",
                "archaeo:uncertainty_m": r.get("uncertainty_m"),
            }
            if r.get("pleiades_uri"):
                place_node["owl:sameAs"] = r["pleiades_uri"]
            node["crm:P53_has_former_or_current_location"] = place_node
        graph.append(node)

    doc = {
        "@context": {
            "crm": "http://www.cidoc-crm.org/cidoc-crm/",
            "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
            "geo": "http://www.opengis.net/ont/geosparql#",
            "owl": "http://www.w3.org/2002/07/owl#",
            "archaeo": "http://vocabs.bcdh.uni-bonn.de/archaeo/",
        },
        "@graph": graph,
    }
    path = Path(out_path)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
