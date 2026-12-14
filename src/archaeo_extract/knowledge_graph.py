"""Local Spatial Knowledge Graph (SQLite + Haversine) & Natural-Language-to-GIS (GraphRAG) engine.

Ingests multi-volume BJB & CVA records into a single portable SQLite spatial database (`archaeo_kg.db`),
performs cross-volume site coreference resolution, and translates natural German archaeological questions
into safe read-only spatial SQL queries + GeoJSON output.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

from .chronology import parse_chronology_span
from .config import DEFAULT_GEMINI_MODEL, get_google_api_key, get_project_root
from .gis import export_geojson, georeference_record


def haversine_km(lat1: float | None, lon1: float | None, lat2: float | None, lon2: float | None) -> float | None:
    if None in (lat1, lon1, lat2, lon2):
        return None
    R = 6371.0
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * R * math.asin(math.sqrt(a)), 3)


def get_default_kg_path(root_dir: Path | None = None) -> Path:
    return (root_dir or get_project_root()) / "archaeo_kg.db"


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sites (
    site_id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_ort TEXT NOT NULL,
    kreis TEXT,
    profile TEXT NOT NULL,
    lat REAL,
    lon REAL,
    pleiades_uri TEXT,
    UNIQUE(canonical_ort, profile)
);

CREATE TABLE IF NOT EXISTS observations (
    obs_id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER REFERENCES sites(site_id),
    source_doc TEXT NOT NULL,
    profile TEXT NOT NULL,
    page TEXT,
    ort TEXT,
    kreis TEXT,
    massnahme TEXT,
    datierung TEXT,
    start_year INTEGER,
    end_year INTEGER,
    befunde TEXT,
    funde TEXT,
    autor TEXT,
    lat REAL,
    lon REAL,
    uncertainty_m INTEGER,
    provenance_type TEXT,
    pleiades_uri TEXT
);

CREATE INDEX IF NOT EXISTS idx_obs_profile ON observations(profile);
CREATE INDEX IF NOT EXISTS idx_obs_years ON observations(start_year, end_year);
CREATE INDEX IF NOT EXISTS idx_obs_ort ON observations(ort);

CREATE TABLE IF NOT EXISTS relations (
    rel_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_doc TEXT NOT NULL,
    ort TEXT,
    massnahme TEXT,
    source_label TEXT NOT NULL,
    source_type TEXT NOT NULL,
    relation TEXT NOT NULL,
    target_label TEXT NOT NULL,
    target_type TEXT NOT NULL,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_rel_relation ON relations(relation);
"""


class ArchaeoKnowledgeGraph:
    """Spatial Knowledge Graph over multi-volume BJB & CVA datasets with NL-to-GIS queries."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else get_default_kg_path()
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.create_function("haversine_km", 4, haversine_km)
        self.conn.executescript(_SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def _get_or_create_site(self, ort: str, kreis: str, profile: str, lat: float | None, lon: float | None, pleiades: str | None) -> int | None:
        clean_ort = (ort or "").strip()
        if not clean_ort or clean_ort == "-":
            return None
        cur = self.conn.execute(
            "SELECT site_id, lat, lon FROM sites WHERE lower(canonical_ort) = lower(?) AND profile = ?",
            (clean_ort, profile),
        )
        row = cur.fetchone()
        if row:
            if row["lat"] is None and lat is not None:
                self.conn.execute("UPDATE sites SET lat=?, lon=?, pleiades_uri=COALESCE(pleiades_uri, ?) WHERE site_id=?", (lat, lon, pleiades, row["site_id"]))
            return int(row["site_id"])

        # Cross-volume spatial coreference: merge if another site of same profile is within 350 m
        if lat is not None and lon is not None:
            near = self.conn.execute(
                "SELECT site_id FROM sites WHERE profile=? AND lat IS NOT NULL AND haversine_km(lat, lon, ?, ?) <= 0.35 LIMIT 1",
                (profile, lat, lon),
            ).fetchone()
            if near:
                return int(near["site_id"])

        cur = self.conn.execute(
            "INSERT INTO sites (canonical_ort, kreis, profile, lat, lon, pleiades_uri) VALUES (?, ?, ?, ?, ?, ?)",
            (clean_ort, kreis or "", profile, lat, lon, pleiades),
        )
        return int(cur.lastrowid)

    def ingest_records(self, records: list[dict[str, Any]], *, source_doc: str, profile: str = "bjb") -> int:
        """Georeference and ingest a list of BJB or CVA records into the knowledge graph."""
        # Avoid duplicate ingestion of the same source_doc
        self.conn.execute("DELETE FROM observations WHERE source_doc = ?", (source_doc,))
        inserted = 0
        for raw in records:
            rec = georeference_record(raw, profile=profile) if raw.get("lat") is None else dict(raw)
            is_cva = profile.lower() == "cva"

            ort = str(rec.get("herkunft_fundort" if is_cva else "ort", "") or rec.get("ort", "") or "-").strip()
            kreis = str(rec.get("gattung" if is_cva else "kreis", "") or rec.get("kreis", "") or "-").strip()
            massnahme = str(rec.get("massnahme") or rec.get("massnahme_id") or (f"{rec.get('tafel', '')} Nr. {rec.get('katalognr', '')}".strip() if is_cva else "-"))
            datierung = rec.get("datierung") or rec.get("datierung_norm") or f"{rec.get('datierung_stufe', '')} {rec.get('datierung_jahre', '')}".strip() or "-"
            befunde = rec.get("befunde") or rec.get("befunde_norm") or (rec.get("masse") if is_cva else "-") or "-"
            funde = rec.get("funde") or rec.get("funde_norm") or (rec.get("gefaessform") if is_cva else "-") or "-"
            if isinstance(datierung, list):
                datierung = ", ".join(datierung)
            if isinstance(befunde, list):
                befunde = ", ".join(befunde)
            if isinstance(funde, list):
                funde = ", ".join(funde)

            st_yr, en_yr = rec.get("start_year"), rec.get("end_year")
            if st_yr is None and en_yr is None:
                st_yr, en_yr = parse_chronology_span(str(datierung))

            site_id = self._get_or_create_site(ort, kreis, profile, rec.get("lat"), rec.get("lon"), rec.get("pleiades_uri"))
            self.conn.execute(
                """INSERT INTO observations
                (site_id, source_doc, profile, page, ort, kreis, massnahme, datierung, start_year, end_year, befunde, funde, autor, lat, lon, uncertainty_m, provenance_type, pleiades_uri)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    site_id, source_doc, profile, str(rec.get("page") or rec.get("seitenzahl") or "-"),
                    ort, kreis, massnahme, str(datierung), st_yr, en_yr,
                    str(befunde), str(funde), str(rec.get("autor") or "-"),
                    rec.get("lat"), rec.get("lon"), rec.get("uncertainty_m"),
                    rec.get("provenance_type", "findspot"), rec.get("pleiades_uri"),
                ),
            )
            inserted += 1

        self.conn.commit()
        return inserted

    def ingest_measure_graph(self, graph: dict[str, Any], *, source_doc: str, ort: str = "", massnahme: str = "") -> int:
        """Persist extracted semantic nodes & edges of a measure into the `relations` table."""
        node_by_id = {n["id"]: n for n in graph.get("nodes", [])}
        count = 0
        for edge in graph.get("edges", []):
            src = node_by_id.get(edge.get("source"))
            tgt = node_by_id.get(edge.get("target"))
            if not src or not tgt:
                continue
            self.conn.execute(
                """INSERT INTO relations (source_doc, ort, massnahme, source_label, source_type, relation, target_label, target_type, note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    source_doc, ort, massnahme,
                    src.get("label", ""), src.get("type", ""),
                    edge.get("relation", "ZUGEHÖRIG"),
                    tgt.get("label", ""), tgt.get("type", ""),
                    edge.get("note", ""),
                ),
            )
            count += 1
        self.conn.commit()
        return count

    def stats(self) -> dict[str, int]:
        sites = self.conn.execute("SELECT COUNT(*) FROM sites").fetchone()[0]
        obs = self.conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        geo_obs = self.conn.execute("SELECT COUNT(*) FROM observations WHERE lat IS NOT NULL").fetchone()[0]
        docs = self.conn.execute("SELECT COUNT(DISTINCT source_doc) FROM observations").fetchone()[0]
        rels = self.conn.execute("SELECT COUNT(*) FROM relations").fetchone()[0]
        return {"sites": sites, "observations": obs, "georeferenced": geo_obs, "documents": docs, "relations": rels}

    def query_sql(self, sql: str) -> list[dict[str, Any]]:
        """Execute a read-only SELECT query safely."""
        cleaned = sql.strip().rstrip(";")
        if not re.match(r"^SELECT\b", cleaned, re.IGNORECASE):
            raise ValueError("Nur lesende SELECT-Abfragen sind erlaubt.")
        if re.search(r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|ATTACH|PRAGMA)\b", cleaned, re.IGNORECASE):
            raise ValueError("Write SQL statements are not allowed in the Knowledge Graph.")
        rows = self.conn.execute(cleaned).fetchall()
        return [dict(r) for r in rows]

    def query_natural_language(
        self,
        question: str,
        *,
        model_name: str = DEFAULT_GEMINI_MODEL,
        export_geojson_path: str | Path | None = None,
    ) -> dict[str, Any]:
        """Translate a German archaeological question into Spatial SQL, execute it, and optionally export GeoJSON."""
        from google import genai

        api_key = get_google_api_key()
        client = genai.Client(api_key=api_key) if api_key else genai.Client()

        prompt = f"""Du bist ein SQLite-Spatial-Experte für eine archäologische Datenbank.
Haupttabelle:
- observations(obs_id, site_id, source_doc, profile ['bjb'|'cva'], page, ort, kreis, massnahme, datierung, start_year, end_year, befunde, funde, autor, lat, lon, uncertainty_m, provenance_type, pleiades_uri)

REGELN:
1. Frage IMMER `SELECT * FROM observations WHERE ... LIMIT 50` ab (damit `ort`, `datierung`, `befunde`, `funde`, `lat`, `lon` zurückgegeben werden).
2. Verwende für Textspalten (`ort`, `kreis`, `datierung`, `befunde`, `funde`) IMMER `LIKE '%begriff%'` statt `=` (z. B. `ort LIKE '%Argos%'`, weil dort oft "Aus Argos, Heraion" steht).
3. Verfügbare Spatial-Funktion: `haversine_km(lat1, lon1, lat2, lon2)` -> Distanz in km. Prüfe `lat IS NOT NULL`.
4. Bei `profile = 'cva'` sind ALLE Einträge Vasen/Keramik; `kreis` enthält die Gattung (z. B. `'Argivisch'`, `'Attisch'`), `funde` enthält die konkrete Gefäßform (z. B. `'Krater'`, `'Skyphos'`). Filtere bei allgemeinen Fragen nach "Vasen" also NICHT auf `funde LIKE '%Vase%'`, sondern auf `profile = 'cva'` und ggf. `kreis LIKE '%Argivisch%'`!
5. Referenzpunkte: Köln (50.9375, 6.9603), Bonn (50.7374, 7.0982), Jülich (50.9222, 6.3606), Aachen (50.7753, 6.0839), Athen (37.9755, 23.7275), Argos (37.6333, 22.7333).
6. Jahreszahlen: v. Chr. ist negativ (z. B. -750), n. Chr. ist positiv (z. B. 250).

Übersetze diese Frage in EINE gültige SQLite SELECT-Abfrage und antworte NUR als JSON {{"sql": "SELECT ..."}}:
Frage: {question}"""

        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "temperature": 0.0,
                "response_mime_type": "application/json",
                "response_schema": {
                    "type": "OBJECT",
                    "properties": {"sql": {"type": "STRING"}},
                    "required": ["sql"],
                },
            },
        )
        sql = json.loads(resp.text)["sql"]
        rows = self.query_sql(sql)

        geojson_out = None
        if export_geojson_path and rows:
            geojson_out = str(export_geojson(rows, export_geojson_path, name="ArchaeoKG_Query"))

        return {"question": question, "sql": sql, "count": len(rows), "rows": rows, "geojson": geojson_out}

    def export_n4o_rdf(
        self,
        output_path: str | Path,
        *,
        vocab_path: str | Path | None = None,
        fmt: str = "turtle",
    ) -> dict[str, int]:
        """Export all observations in the SQLite Knowledge Graph as NFDI4Objects-compliant RDF (CIDOC-CRM + CRMarchaeo + GeoSPARQL + PROV-O)."""
        rows = self.query_sql("SELECT * FROM observations")
        return export_records_to_n4o_rdf(rows, output_path, vocab_path=vocab_path, fmt=fmt)


def _slugify_uri(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "_", (text or "item").strip()).strip("_")
    return s[:64] or "item"


def _split_clean_terms(val: Any) -> list[str]:
    if not val:
        return []
    raw = ", ".join(str(x) for x in val) if isinstance(val, list) else str(val)
    out: list[str] = []
    for tok in re.split(r"[,;|]+", raw):
        clean = re.sub(r"\s*\(skos\)\s*", "", tok, flags=re.IGNORECASE).strip()
        if clean and clean not in ("-", "none", "nan", "None"):
            out.append(clean)
    return out


def export_records_to_n4o_rdf(
    records: list[dict[str, Any]],
    output_path: str | Path,
    *,
    vocab_path: str | Path | None = None,
    base_uri: str = "https://data.bcdh.uni-bonn.de/archaeoextract/bjb/",
    fmt: str = "turtle",
) -> dict[str, int]:
    """Export BJB/CVA records into an NFDI4Objects-aligned RDF graph (CIDOC-CRM 7.1, CRMarchaeo, CRMsci, GeoSPARQL, PROV-O, HECTOR SKOS)."""
    from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef
    from rdflib.namespace import DCTERMS, SKOS, XSD

    from .config import get_vocab_json_path

    CRM = Namespace("http://www.cidoc-crm.org/cidoc-crm/")
    CRMARCH = Namespace("http://www.cidoc-crm.org/extensions/crmarchaeo/")
    CRMSCI = Namespace("http://www.cidoc-crm.org/extensions/crmsci/")
    GEO = Namespace("http://www.opengis.net/ont/geosparql#")
    PROV = Namespace("http://www.w3.org/ns/prov#")
    BJB = Namespace(base_uri)
    HA = Namespace("http://vocabs.bcdh.uni-bonn.de/hector_heritage_assets/")
    HEP = Namespace("http://vocabs.bcdh.uni-bonn.de/hector_epochs/")

    # Build fast term -> official HECTOR URI lookup
    vpath = Path(vocab_path) if vocab_path else get_vocab_json_path()
    hector_uri_by_term: dict[str, str] = {}
    if vpath.is_file():
        vdata = json.loads(vpath.read_text(encoding="utf-8"))
        for _cat, items in vdata.items():
            for it in items:
                u = str(it.get("uri") or "").strip()
                t = str(it.get("term") or "").strip().lower()
                if u and t:
                    hector_uri_by_term.setdefault(t, u)
                for a in it.get("alt") or []:
                    al = str(a or "").strip().lower()
                    if u and al:
                        hector_uri_by_term.setdefault(al, u)

    g = Graph()
    g.bind("crm", CRM)
    g.bind("crmarchaeo", CRMARCH)
    g.bind("crmsci", CRMSCI)
    g.bind("geo", GEO)
    g.bind("prov", PROV)
    g.bind("skos", SKOS)
    g.bind("dct", DCTERMS)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)
    g.bind("bjb", BJB)
    g.bind("ha", HA)
    g.bind("hep", HEP)

    agent_uri = BJB["agent/ArchaeoExtract"]
    g.add((agent_uri, RDF.type, PROV.SoftwareAgent))
    g.add((agent_uri, RDFS.label, Literal("ArchaeoExtract Hybrid SKOS+Embedding Pipeline", lang="en")))

    stats = {"records": 0, "hector_links": 0, "geometries": 0, "triples": 0}
    seen_places: dict[str, URIRef] = {}

    for idx, rec in enumerate(records, start=1):
        source_doc = str(rec.get("source_doc") or "bjb_corpus").strip()
        ort = str(rec.get("ort") or "-").strip()
        kreis = str(rec.get("kreis") or "-").strip()
        mid = str(rec.get("massnahme_id") or rec.get("massnahme") or f"m{idx}").strip()
        mart = str(rec.get("massnahme_art") or "Untersuchung").strip()
        page = str(rec.get("page") or rec.get("seitenzahl") or "-").strip()

        ev_id = f"event/{_slugify_uri(source_doc)}_{idx}"
        ev_uri = BJB[ev_id]
        g.add((ev_uri, RDF.type, CRMSCI.S19_Encounter_Event))
        if mart.lower() == "ausgrabung":
            g.add((ev_uri, RDF.type, CRMARCH.A1_Excavation_Process_Unit))
        g.add((ev_uri, RDFS.label, Literal(f"{ort} ({mid})" if mid != "-" else ort, lang="de")))
        g.add((ev_uri, CRM.P2_has_type, Literal(mart, lang="de")))

        if mid and mid != "-":
            id_uri = BJB[f"identifier/{_slugify_uri(source_doc)}_{idx}"]
            g.add((id_uri, RDF.type, CRM.E42_Identifier))
            g.add((id_uri, RDFS.label, Literal(mid)))
            g.add((ev_uri, CRM.P1_is_identified_by, id_uri))

        place_key = f"{ort.lower()}|{kreis.lower()}"
        if place_key not in seen_places:
            p_uri = BJB[f"place/{_slugify_uri(ort)}_{len(seen_places) + 1}"]
            seen_places[place_key] = p_uri
            g.add((p_uri, RDF.type, CRM.E53_Place))
            g.add((p_uri, RDFS.label, Literal(f"{ort}, {kreis}" if kreis != "-" else ort, lang="de")))
            pleiades = rec.get("pleiades_uri")
            if pleiades and str(pleiades).startswith("http"):
                g.add((p_uri, SKOS.exactMatch, URIRef(str(pleiades))))
            lat, lon = rec.get("lat"), rec.get("lon")
            if lat not in (None, "") and lon not in (None, ""):
                geom_uri = BJB[f"geometry/{_slugify_uri(ort)}_{len(seen_places)}"]
                g.add((geom_uri, RDF.type, GEO.Geometry))
                g.add((geom_uri, GEO.asWKT, Literal(f"POINT({float(lon):.6f} {float(lat):.6f})", datatype=GEO.wktLiteral)))
                g.add((p_uri, GEO.hasGeometry, geom_uri))
                stats["geometries"] += 1
        g.add((ev_uri, CRM.P7_took_place_at, seen_places[place_key]))

        dat_terms = _split_clean_terms(rec.get("datierung_norm") or rec.get("datierung"))
        st_yr, en_yr = rec.get("start_year"), rec.get("end_year")
        if st_yr is None and en_yr is None and dat_terms:
            st_yr, en_yr = parse_chronology_span(", ".join(dat_terms))
        if dat_terms or st_yr is not None or en_yr is not None:
            ts_uri = BJB[f"timespan/{_slugify_uri(source_doc)}_{idx}"]
            g.add((ts_uri, RDF.type, CRM.E52_Time_Span))
            if dat_terms:
                g.add((ts_uri, RDFS.label, Literal(", ".join(dat_terms), lang="de")))
            if st_yr is not None:
                g.add((ts_uri, CRM.P82a_begin_of_the_begin, Literal(int(st_yr), datatype=XSD.integer)))
            if en_yr is not None:
                g.add((ts_uri, CRM.P82b_end_of_the_end, Literal(int(en_yr), datatype=XSD.integer)))
            for dt in dat_terms:
                h_uri = hector_uri_by_term.get(dt.lower())
                if h_uri:
                    g.add((ts_uri, CRM.P2_has_type, URIRef(h_uri)))
                    stats["hector_links"] += 1
            g.add((ev_uri, CRM["P4_has_time-span"], ts_uri))

        for bi, bt in enumerate(_split_clean_terms(rec.get("befunde_norm") or rec.get("befunde")), start=1):
            b_uri = BJB[f"feature/{_slugify_uri(source_doc)}_{idx}_{bi}"]
            g.add((b_uri, RDF.type, CRMARCH.A8_Stratigraphic_Unit))
            g.add((b_uri, RDFS.label, Literal(bt, lang="de")))
            h_uri = hector_uri_by_term.get(bt.lower())
            if h_uri:
                g.add((b_uri, CRM.P2_has_type, URIRef(h_uri)))
                stats["hector_links"] += 1
            g.add((ev_uri, CRMARCH.AP15_is_or_contains_remains_of, b_uri))

        for fi, ft in enumerate(_split_clean_terms(rec.get("funde_norm") or rec.get("funde")), start=1):
            f_uri = BJB[f"object/{_slugify_uri(source_doc)}_{idx}_{fi}"]
            g.add((f_uri, RDF.type, CRM.E22_Human_Made_Object))
            g.add((f_uri, RDFS.label, Literal(ft, lang="de")))
            h_uri = hector_uri_by_term.get(ft.lower())
            if h_uri:
                g.add((f_uri, CRM.P2_has_type, URIRef(h_uri)))
                stats["hector_links"] += 1
            g.add((ev_uri, CRMSCI.O19_has_found_object, f_uri))

        src_uri = BJB[f"source/{_slugify_uri(source_doc)}"]
        g.add((src_uri, RDF.type, PROV.Entity))
        g.add((src_uri, DCTERMS.title, Literal(source_doc)))
        g.add((ev_uri, PROV.wasDerivedFrom, src_uri))
        g.add((ev_uri, PROV.wasAttributedTo, agent_uri))
        if page and page != "-":
            g.add((ev_uri, DCTERMS.bibliographicCitation, Literal(f"{source_doc}, S. {page}")))
        if rec.get("evidence_quote"):
            g.add((ev_uri, DCTERMS.description, Literal(str(rec["evidence_quote"])[:400], lang="de")))
        if rec.get("verified"):
            g.add((ev_uri, BJB.verified, Literal(True, datatype=XSD.boolean)))
        if rec.get("has_uncertainty"):
            g.add((ev_uri, BJB.hasUncertainty, Literal(True, datatype=XSD.boolean)))
        if rec.get("is_literature_reference"):
            g.add((ev_uri, BJB.isLiteratureReference, Literal(True, datatype=XSD.boolean)))

        stats["records"] += 1

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(out), format=fmt)
    stats["triples"] = len(g)
    return stats
