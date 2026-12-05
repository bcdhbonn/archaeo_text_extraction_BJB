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
            raise ValueError("Schreibende SQL-Befehle sind im Knowledge Graph nicht erlaubt.")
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
