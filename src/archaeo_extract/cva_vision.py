"""CVA Plate Multimodal Vision Detector (Forms, Figures & Motifs on Vase Plates).

Locates `TAFEL N` photographic plates in a CVA PDF, renders them with PyMuPDF,
and uses Gemini Vision (`gemini-3.5-flash`) grounded with the corresponding
German catalog descriptions to detect normalized 2D bounding boxes (`[ymin, xmin, ymax, xmax]`
on a 0..1000 scale) for:
  - `form`:   Each numbered vessel / fragment on the plate (linked to `katalognr`)
  - `figur`:  Figurative depictions (horses, birds, warriors, fish, quadrupeds, ...)
  - `motiv`:  Painted geometric / floral ornaments (meander, zigzag, lozenges, triangles, circles, ...)
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from .config import DEFAULT_GEMINI_MODEL, get_google_api_key

PLATE_VISION_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "plate_summary": {"type": "STRING"},
        "detections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "category": {"type": "STRING", "enum": ["form", "figur", "motiv"]},
                    "label": {"type": "STRING"},
                    "katalognr": {"type": "STRING"},
                    "zone": {"type": "STRING"},
                    "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
                    "box_2d": {
                        "type": "ARRAY",
                        "items": {"type": "INTEGER"},
                    },
                },
                "required": ["category", "label", "box_2d"],
            },
        },
    },
    "required": ["plate_summary", "detections"],
}


def find_cva_plate_pages(pdf_path: str | Path) -> dict[str, int]:
    """Scan a CVA PDF and map normalized plate labels ('TAFEL 1', 'TAFEL 2', ...) to 1-based PDF page numbers."""
    doc = fitz.open(str(pdf_path))
    mapping: dict[str, int] = {}
    try:
        for i in range(len(doc)):
            p = doc[i]
            if not p.get_images():
                continue
            txt = p.get_text("text")
            if len(txt) > 500:
                continue
            m = re.search(r"\bTAFEL\s+(\d+)\b", txt, re.IGNORECASE)
            if m:
                key = f"TAFEL {int(m.group(1))}"
                mapping.setdefault(key, i + 1)
    finally:
        doc.close()
    return mapping


def render_plate_jpeg(
    pdf_path: str | Path,
    page_no: int,
    *,
    max_width: int = 1050,
    quality: int = 78,
) -> tuple[bytes, int, int]:
    """Render a 1-based PDF plate page to JPEG bytes and return (jpeg_bytes, width, height)."""
    doc = fitz.open(str(pdf_path))
    try:
        page = doc[page_no - 1]
        rect = page.rect
        scale = min(2.0, max_width / max(rect.width, 1.0))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
        jpeg_bytes = pix.tobytes("jpeg", jpg_quality=quality)
        return jpeg_bytes, pix.width, pix.height
    finally:
        doc.close()


def normalize_detections(raw_dets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Clamp and validate Gemini 2D bounding boxes `[ymin, xmin, ymax, xmax]` in 0..1000."""
    out: list[dict[str, Any]] = []
    for idx, d in enumerate(raw_dets or []):
        box = d.get("box_2d")
        if not isinstance(box, list) or len(box) != 4:
            continue
        try:
            y0, x0, y1, x1 = [max(0, min(1000, int(round(float(v))))) for v in box]
        except Exception:
            continue
        if y1 <= y0 + 5 or x1 <= x0 + 5:
            continue
        cat = str(d.get("category", "motiv")).lower().strip()
        if cat not in ("form", "figur", "motiv"):
            cat = "motiv"
        out.append({
            "id": f"det_{idx + 1}",
            "category": cat,
            "label": str(d.get("label", "")).strip() or cat,
            "katalognr": str(d.get("katalognr", "")).strip(),
            "zone": str(d.get("zone", "")).strip(),
            "confidence": str(d.get("confidence", "medium")).lower(),
            "box_2d": [y0, x0, y1, x1],
        })
    return out


def analyze_cva_plate_with_gemini(
    jpeg_bytes: bytes,
    tafel_label: str,
    catalog_records: list[dict[str, Any]],
    *,
    model: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    """Run Gemini Multimodal Vision on a CVA plate grounded by its catalog text."""
    from google import genai
    from google.genai import types

    api_key = get_google_api_key()
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY / google_API.txt not found for CVA Vision analysis.")

    # Build concise catalog context for this plate
    ctx_lines = []
    for r in catalog_records:
        nr = r.get("katalognr", "?")
        form = r.get("gefaessform", "")
        dek = str(r.get("dekor", ""))[:260]
        ctx_lines.append(f"- Nr. {nr}: {form} | Dekor: {dek}")
    ctx_str = "\n".join(ctx_lines) or "(Keine Katalogeinträge übergeben)"

    prompt = f"""Du bist ein klassischer Archäologe und Computer-Vision-Experte für das Corpus Vasorum Antiquorum (CVA).
Analysiere diese fotografische CVA-Tafel ({tafel_label}) und markiere mit präzisen Bounding Boxes (`box_2d: [ymin, xmin, ymax, xmax]` auf Skala 0 bis 1000):

1. `category: "form"` — Jedes einzelne nummerierte Gefäß bzw. Keramikfragment auf der Tafel (mit exakter `katalognr` wie "1", "2", ... und der Gefäßform als `label`, z. B. "Skyphos-Fragment (Nr. 3)").
2. `category: "figur"` — Jede erkennbare figürliche Darstellung auf den Gefäßen/Scherben (z. B. Pferd, Vogel, Wasservogel, Krieger, Tierfries, Schlange, Fisch) mit exakter Bounding Box um die Figur.
3. `category: "motiv"` — Die wichtigsten gemalten geometrischen oder floralen Motive/Ornamente (z. B. Mäander, Zickzackband, Gitterraute, schraffierte Dreiecke, konzentrische Kreise, Wellenlinien, Metope, Streifen) mit enger Bounding Box auf der jeweiligen Scherbe.

Zugehöriger CVA-Katalogtext für {tafel_label}:
{ctx_str}

WICHTIG:
- Gib Koordinaten exakt als `[ymin, xmin, ymax, xmax]` (Ganzzahlen 0..1000) an.
- Markiere zuerst alle sichtbaren Gefäße/Fragmente (`form`), dann Figuren (`figur`) und markante Dekor-Motive (`motiv`).
- `plate_summary`: 1-2 knappe Sätze auf Deutsch zur Tafel."""

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg"),
            prompt,
        ],
        config={
            "temperature": 0.0,
            "response_mime_type": "application/json",
            "response_schema": PLATE_VISION_SCHEMA,
        },
    )
    data = json.loads(response.text)
    return {
        "plate_summary": data.get("plate_summary", ""),
        "detections": normalize_detections(data.get("detections", [])),
        "model": model,
    }


def build_cva_plates_bundle(
    pdf_path: str | Path,
    cva_records: list[dict[str, Any]],
    *,
    tafeln: list[str] | None = None,
    out_json: str | Path | None = None,
    model: str = DEFAULT_GEMINI_MODEL,
) -> list[dict[str, Any]]:
    """Render and analyze selected CVA plates with Gemini Vision, optionally caching to JSON."""
    plate_map = find_cva_plate_pages(pdf_path)
    if tafeln is None:
        # Default to the first 3 unique tafeln referenced in cva_records
        seen: list[str] = []
        for r in cva_records:
            t = str(r.get("tafel", "")).strip().upper()
            if t and t in plate_map and t not in seen:
                seen.append(t)
        tafeln = seen[:3]

    plates: list[dict[str, Any]] = []
    for t_lbl in tafeln:
        t_norm = t_lbl.strip().upper()
        page_no = plate_map.get(t_norm)
        if not page_no:
            continue
        jpeg_bytes, w, h = render_plate_jpeg(pdf_path, page_no)
        rel_recs = [r for r in cva_records if str(r.get("tafel", "")).strip().upper() == t_norm]
        vis = analyze_cva_plate_with_gemini(jpeg_bytes, t_norm, rel_recs, model=model)
        plates.append({
            "tafel": t_norm,
            "pdf_page": page_no,
            "width": w,
            "height": h,
            "image_data_uri": "data:image/jpeg;base64," + base64.b64encode(jpeg_bytes).decode("ascii"),
            "plate_summary": vis["plate_summary"],
            "model": vis["model"],
            "detections": vis["detections"],
        })

    if out_json:
        Path(out_json).write_text(json.dumps(plates, indent=2, ensure_ascii=False), encoding="utf-8")
    return plates
