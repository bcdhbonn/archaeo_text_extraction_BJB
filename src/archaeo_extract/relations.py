"""Semantic Archaeological Context & Relation Graph Extractor (per measure).

Moves beyond flat term lists to structured understanding:
- 1–2 sentence source-grounded archaeological synthesis ("Was genau wurde entdeckt?")
- Typed nodes (ort, massnahme, befund, fund, datierung, anthropologie) with attributes
  (quantity, material, role e.g. Primärbeigabe/Sekundärbeigabe, condition, dating)
- Typed archaeological edges (GEFUNDEN_IN, DATIERT_DURCH, TEIL_VON, SCHNEIDET, ÜBERLAGERT, BEGLEITET, LIEGT_IN)
"""

from __future__ import annotations

import json
from typing import Any

from .config import DEFAULT_GEMINI_MODEL, get_google_api_key

MEASURE_GRAPH_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING"},
        "nodes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING"},
                    "label": {"type": "STRING"},
                    "type": {
                        "type": "STRING",
                        "enum": ["ort", "massnahme", "befund", "fund", "datierung", "anthropologie"],
                    },
                    "material": {"type": "STRING"},
                    "quantity": {"type": "STRING"},
                    "role": {"type": "STRING"},
                    "condition": {"type": "STRING"},
                    "dating": {"type": "STRING"},
                },
                "required": ["id", "label", "type"],
            },
        },
        "edges": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "source": {"type": "STRING"},
                    "target": {"type": "STRING"},
                    "relation": {
                        "type": "STRING",
                        "enum": [
                            "GEFUNDEN_IN",
                            "DATIERT_DURCH",
                            "TEIL_VON",
                            "SCHNEIDET",
                            "ÜBERLAGERT",
                            "BEGLEITET",
                            "LIEGT_IN",
                            "ZUGEHÖRIG",
                        ],
                    },
                    "note": {"type": "STRING"},
                },
                "required": ["source", "target", "relation"],
            },
        },
    },
    "required": ["summary", "nodes", "edges"],
}


def build_deterministic_measure_graph(row: dict[str, Any]) -> dict[str, Any]:
    """Build an instant offline baseline graph from a table row (0 API calls)."""
    ort = str(row.get("ort") or "Unbekannt").strip()
    mid = str(row.get("massnahme") or row.get("massnahme_id") or "Maßnahme").strip()

    def _as_list(val: Any) -> list[str]:
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip() and str(x).strip() != "-"]
        if isinstance(val, str) and val.strip() and val.strip() != "-":
            return [x.strip() for x in val.split(",") if x.strip() and x.strip() != "-"]
        return []

    befunde = _as_list(row.get("befunde") or row.get("befunde_norm"))
    funde = _as_list(row.get("funde") or row.get("funde_norm"))
    datierungen = _as_list(row.get("datierung") or row.get("datierung_norm"))

    nodes: list[dict[str, Any]] = [
        {"id": "n_ort", "label": ort, "type": "ort"},
        {"id": "n_m", "label": f"{ort} ({mid})" if mid != "-" else ort, "type": "massnahme"},
    ]
    edges: list[dict[str, Any]] = [
        {"source": "n_m", "target": "n_ort", "relation": "LIEGT_IN", "note": ""},
    ]

    for i, b in enumerate(befunde[:8]):
        bid = f"n_b{i}"
        nodes.append({"id": bid, "label": b.replace(" (SKOS)", ""), "type": "befund"})
        edges.append({"source": bid, "target": "n_m", "relation": "TEIL_VON", "note": ""})

    anchor = "n_b0" if befunde else "n_m"
    for i, f in enumerate(funde[:10]):
        fid = f"n_f{i}"
        nodes.append({"id": fid, "label": f.replace(" (SKOS)", ""), "type": "fund"})
        edges.append({"source": fid, "target": anchor, "relation": "GEFUNDEN_IN", "note": ""})

    for i, d in enumerate(datierungen[:5]):
        did = f"n_d{i}"
        nodes.append({"id": did, "label": d.replace(" (SKOS)", ""), "type": "datierung"})
        edges.append({"source": anchor, "target": did, "relation": "DATIERT_DURCH", "note": ""})

    summary = (
        f"Maßnahme {mid} in {ort}: "
        + (f"Befunde ({', '.join(befunde[:3])})" if befunde else "ohne kartierte Befunde")
        + (f", Funde ({', '.join(funde[:4])})" if funde else "")
        + (f", Datierung: {', '.join(datierungen[:2])}." if datierungen else ".")
    )
    return {"summary": summary, "nodes": nodes, "edges": edges, "source": "deterministic"}


def extract_measure_graph(
    report_text: str,
    *,
    ort: str = "",
    massnahme: str = "",
    model_name: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    """Extract a deep semantic archaeological context & relation graph using Gemini."""
    from google import genai

    api_key = get_google_api_key()
    client = genai.Client(api_key=api_key) if api_key else genai.Client()

    prompt = f"""Du bist ein erfahrener Archäologe (LVR-Amt für Bodendenkmalpflege im Rheinland).
Analysiere den folgenden Fundbericht und rekonstruiere exakt, WAS gefunden wurde und WIE alles zusammenhängt (Befund-Fund-Beziehungen, Datierungen, Stratigraphie, Beigabenrollen, Anthropologie).

KONTEXT: Ort="{ort}", Maßnahme="{massnahme}"

REGELN:
1. `summary`: Präzise, quellenbelegte 1–2-Satz-Synthese auf Deutsch, was hier archäologisch entdeckt wurde.
2. `nodes`: Erstelle klare Knoten mit kurzen IDs (`m1`, `b1`, `f1`, `d1`, `a1`, `o1`) und Typen (`ort`, `massnahme`, `befund`, `fund`, `datierung`, `anthropologie`).
   - Fülle bei Funden/Anthropologie nach Möglichkeit `quantity` (z. B. "14 RS, 62 WS, 4 BS" oder "312 g"), `material` (z. B. "Terra nigra", "Eisen"), `role` (z. B. "Primärbeigabe", "Sekundärbeigabe"), `condition` (z. B. "verbrannt", "unverbrannt", "stark korrodiert") und `dating`.
   - Erfinde KEINE modernen Aufschlüsse (Baugrube, Kabelgraben, Acker) als archäologische Befunde!
3. `edges`: Verbinde die Knoten mit exakten Relationen:
   - `GEFUNDEN_IN` (Fund/Anthropologie -> Befund oder Maßnahme)
   - `DATIERT_DURCH` (Befund/Maßnahme -> Datierung oder datierender Leitfund)
   - `TEIL_VON` (z. B. Grab 8 -> Brandgräberfeld; Pfostengrube -> Pfostenbau)
   - `SCHNEIDET` / `ÜBERLAGERT` / `BEGLEITET` (Stratigraphie & Raumbeziehung)
   - `LIEGT_IN` (Maßnahme -> Ort)
4. Halte den Graphen übersichtlich (maximal ~16 wichtigste Knoten, keine Dubletten).

TEXT:
{report_text[:6000]}"""

    resp = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config={
            "temperature": 0.0,
            "response_mime_type": "application/json",
            "response_schema": MEASURE_GRAPH_SCHEMA,
        },
    )
    graph = json.loads(resp.text)
    graph["source"] = model_name
    return graph
