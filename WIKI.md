# 📚 ArchaeoExtract: Technical Wiki & System Specification

Welcome to the technical wiki for **ArchaeoExtract** (v0.2.0) — a consolidated archaeological text-extraction, SKOS normalization, 4-tier precision-aware GIS, and standalone annotation workbench supporting **Bonner Jahrbücher (BJB)**, **Corpus Vasorum Antiquorum (CVA)**, and custom declarative publication profiles.

---

## 📋 Table of Contents

1. [Domain Background & Multi-Profile Architecture](#1-domain-background--multi-profile-architecture)
2. [Consolidated Package & Frontend Architecture](#2-consolidated-package--frontend-architecture)
3. [End-to-End Execution Pipeline](#3-end-to-end-execution-pipeline)
4. [SKOS Ontology, Compound Matching & Top-K Retrieval](#4-skos-ontology-compound-matching--top-k-retrieval)
5. [Evidence-Grounding, Segmentation & CVA Hybrid Extraction](#5-evidence-grounding-segmentation--cva-hybrid-extraction)
6. [4-Tier Precision-Aware Archaeological GIS & Linked Open Data](#6-4-tier-precision-aware-archaeological-gis--linked-open-data)
7. [Standalone Workbench Features & Active Learning](#7-standalone-workbench-features--active-learning)
8. [CLI Reference, Testing & Extending the System](#8-cli-reference-testing--extending-the-system)

---

## 1. Domain Background & Multi-Profile Architecture

**ArchaeoExtract** turns unstructured archaeological PDFs into structured, SKOS-normalized, georeferenced datasets (CSV, JSON, QGIS GeoJSON, CIDOC-CRM JSON-LD).

Instead of hardcoding publication rules, profiles are defined declaratively in **`profiles/*.json`**:
- **`profiles/bjb.json` (*Bonner Jahrbücher*)**: Excavation reports (*Fundchronik* / *Jahresberichte*) from the [Heidelberg University Library BJB Archive](https://journals.ub.uni-heidelberg.de/index.php/bjb/index) covering `Ort / Kreis`, `Maßnahme`, `Datierung`, `Befund`, and `Fund` in the German Rhineland.
- **`profiles/cva.json` (*Corpus Vasorum Antiquorum*)**: Two-column classical pottery catalogs covering `Gattung`, `Tafel`, `Katalognr.`, `Gefäßform`, `Inv.-Nr.`, `Herkunft`, `Maße`, `Erhaltung`, `Ton/Firnis`, `Dekor`, and stylistic chronology (`FG`, `MG`, `SG I–II`, `SubG`).
- **Custom Profiles**: New journals or catalogs (e.g., *Germania*, *FMRD*, *CIL*) can be added either by dropping a JSON file into `profiles/` or directly via the in-browser **Profile Manager Modal** (`➕ Profil importieren / verwalten...`).

---

## 2. Consolidated Package & Frontend Architecture

```text
src/archaeo_extract/
├── config.py             # Paths & env vars (ARCHAEO_PDF_DIR, GOOGLE_API_KEY)
├── pdf_reader.py         # Single PyMuPDF engine (1/2-col & multi-band reading order, book-page lookup)
├── ocr_cleaner.py        # Unified OCR fixes, de-hyphenation & paragraph reflow
├── skos.py               # SKOS TTL parser, compound/abbrev matcher, Top-K retrieval & postprocessing
├── chronology.py         # Converts epochs, centuries & ranges -> numeric [start_year, end_year]
├── gis.py                # Gauß-Krüger, TK25, vector offset, BJB/CVA gazetteer, GeoJSON & CIDOC-CRM JSON-LD
├── profiles.py           # Declarative JSON profile loader (profiles/*.json)
├── eval_harness.py       # Gold-Standard Precision/Recall/F1 evaluator & Active Learning Few-Shot exporter
├── editor_builder.py     # Bundles web/ + vocab + gazetteer + profiles + docs -> annotation_editor.html
├── cli.py                # Unified CLI (extract, read-pdf, build-vocab, build-editor, georef, eval, learn)
└── extractors/
    ├── base.py           # BaseExtractor & ExtractionResult interface
    ├── bjb.py            # Segmented BJB extractor (Gemini response_schema + evidence grounding)
    └── cva.py            # CVA 2-column regex parser + optional Gemini gap-filler (--hybrid)

web/
├── index.html            # Clean HTML shell (inlined into annotation_editor.html on build)
├── styles.css            # Application stylesheet
└── js/
    ├── state_and_skos.js # Local SKOS index & live BCDH Skosmos REST API integration
    ├── llm.js            # Multi-LLM settings (Gemini 2.5 Flash/Pro & Claude 3.5 Sonnet)
    ├── profiles.js       # Declarative profile switcher + JSON Profile Manager modal
    ├── pdf_engine.js     # In-browser PDF.js extraction + Multimodal Gemini Vision mode
    ├── reader_and_annotations.js
    ├── import_export.js  # CSV / JSON / TSV export & text import
    ├── gis_map.js        # 4-Tier GIS, NRW WMS (LiDAR/Hist.), MarkerCluster, QGIS GeoJSON
    └── workbench_pro.js  # Timeline Slider, GeoJSON/KML overlays, PDF scan preview, .archaeo.json, Review Mode
```

All legacy top-level scripts (`Extraction_pipline_BJB.py`, `read_pdf.py`, `test_cva_extraction.py`, `build_vocab_json.py`, `build_standalone_editor.py`) remain as thin backwards-compatible wrappers delegating to `archaeo_extract`.

---

## 3. End-to-End Execution Pipeline

```mermaid
sequenceDiagram
    autonumber
    participant PDF as PDF Reader (PyMuPDF / PDF.js)
    participant OCR as OCR Cleaner & Segmenter
    participant SKOS as SKOS Engine (Top-K Retrieval)
    participant LLM as Gemini 2.5 (Strict Schema / Vision)
    participant Verify as Evidence Grounding & Post-Processor
    participant GIS as 4-Tier GIS & Chronology Engine
    participant Editor as Standalone Editor (annotation_editor.html)

    PDF->>OCR: Multi-band 1/2-col extraction (opens PDF once)
    OCR->>OCR: De-hyphenate, fix OCR glyphs & segment individual reports
    OCR->>SKOS: Retrieve Top-K contextually relevant SKOS concepts
    SKOS-->>LLM: Inject focused SKOS vocabulary + profile rules + Active Learning Few-Shots
    OCR->>LLM: Send report unit (text or Vision JPEG scan)
    LLM->>Verify: Return schema-validated JSON + evidence_quote + confidence
    Verify->>Verify: Verify quote grounding, filter negations & parallel-comparison places
    Verify->>GIS: Resolve Tier 0 (GK/TK25) -> Tier 1 (Gazetteer/Pleiades) + [start_year, end_year]
    GIS->>Editor: Bundle into offline standalone annotation_editor.html
```

---

## 4. SKOS Ontology, Compound Matching & Top-K Retrieval

The controlled vocabulary **`arch_vocab_rhineland.ttl`** is sourced from the **[BCDH HECTOR Editor SKOS Repository](https://github.com/bcdhbonn/hector-editor-skos)** and compiled into `vocabularies.json` via `python -m archaeo_extract build-vocab`.

Key improvements in `src/archaeo_extract/skos.py`:
- **No false substring matches**: Inflectional stemming (`stem_german_word`) strips only true German endings (`-en`, `-er`, `-es`, `-em`, `-e`, `-n`, `-s`) without stripping semantic heads (`Holzbau` stays `Holzbau`, never `Holzwerkstatt`).
- **Compound head decomposition & archaeological abbreviations**: Automatically resolves compounds (`Buntmetallfibel` → `Fibel`, `Kalksteinmauer` → `Mauer`, `TS-Reibschüssel` → `Reibschale`) and domain abbreviations/synonyms (`TS` → `Terra Sigillata`, `Heizungsanlage` → `Hypokaustum`, `Töpferabfall` → `Fehlbrand`, `Nemausus-As` → `Münze (Tauschmittel)`).
- **Era-aware century resolution**: Explicitly distinguishes `v. Chr.` vs. `n. Chr.` (`5. Jh. v. Chr.` → `5. Jahrhundert v. Chr.`).
- **Context-aware Top-K Retrieval (`retrieve_relevant_concepts`)**: Selects the most relevant SKOS concepts per report chunk instead of dumping all 2,500+ concepts into every LLM call.

---

## 5. Evidence-Grounding, Segmentation & CVA Hybrid Extraction

### BJB Extractor (`src/archaeo_extract/extractors/bjb.py`)
1. **Report Segmentation (`segment_bjb_reports`)**: Splits pages into individual site reports (`Ort, Kreis.`) before calling Gemini, inheriting `ort` and `kreis` across sub-measures (`1.`, `2.`).
2. **Strict `response_schema` + Evidence-Grounding**: Enforces `evidence_quote` (verbatim source quote) and `confidence` (`high | medium | low`). `verify_evidence_grounding()` programmatically checks quote overlap with the source text, strips negated features/finds (*"ohne archäologischen Befund"*, *"keine datierenden Funde"*), and guards against comparative parallels (*"vergleichbar mit einem Stück aus Trier"*).
3. **Hardened archaeological negative rules**: Explicitly excludes modern trenches/surveys (`Kabelgraben`, `Baugrube`, `Acker`, `Begehung`) from archaeological features (`Befund`).

### CVA Hybrid Extractor (`src/archaeo_extract/extractors/cva.py`)
- **Fast Regex Pass**: Extracts `gattung`, `tafel`, `katalognr`, `gefaessform`, `inv_nr` (including letter suffixes like `2148 a`), multi-line `masse` (handling `rek.` / `ca.`), full stylistic phases (`SG I–II`, `FG–SG`), word-boundary `erhaltung`, `ton_firnis`, and `dekor` (including `Deckel:`), while stripping running headers (`18 Tafel 1`).
- **Optional Gemini Gap-Filler (`--hybrid`)**: Only for entries where core fields remain empty, `gemini-2.5-flash` fills the missing fields via strict `CVA_GAPFILL_SCHEMA`.

---

## 6. 4-Tier Precision-Aware Archaeological GIS & Linked Open Data

Available both in the Python batch engine (`src/archaeo_extract/gis.py`) and offline inside `annotation_editor.html` (`web/js/gis_map.js`):

| Tier | Source | Typical Precision (`uncertainty_m`) | Notes |
| :--- | :--- | :--- | :--- |
| **🔵 Tier 0** | Direct Text Coordinates (**Gauß-Krüger** Bessel 1841 + Helmert → WGS84; **TK25** sheet math; manual Drag & Drop) | `± 25–50 m` (GK/manual) / `± 5.5 km` (TK25 rectangle) | 100% offline geodetic math + ETRS89/UTM32N output |
| **🟢 Tier 1** | Profile-aware Gazetteer (**BJB**: verified Rhineland CSV with NRW bbox `50.0–52.1° N, 5.8–8.2° E` + Ortsteil splitting; **CVA**: Ancient Mediterranean with **Pleiades URIs**) | `± 350–1.500 m` | CVA flags `"Kunsthandel"` / `"erworben"` as `provenance_type: "art_market"` |
| **🟡 Tier 2** | Regionally scoped Nominatim (`⚡ Auto-Georef` batch & search) | `± 1.000–1.200 m` | Strictly bounded to NRW (`de`) for BJB or Mediterranean (`gr,it,tr,cy`) for CVA |
| **🟠 Tier 3** | **Gemini KI Flurnamen-Georeferencing** (`🤖 KI-Flur`) | Model-estimated radius | Draggable pin + reasoning; dragging upgrades to Tier 0 (`± 25 m`) |

### Archaeological Map & Export Features
- **Official Geobasis NRW WMS Layers**: Free **NRW LiDAR (DGM1 Schummerung)** and **Historische Karte NRW (Preußische Neuaufnahme TK25)** directly in the Leaflet layer switcher.
- **Marker Clustering** (`Leaflet.markercluster`), **Uncertainty Circles** (`⭕ Radien`), **Epoch/Genre Filter**, **Chronology Timeline Slider** (`⏳ Zeitstrahl`), and **Drag & Drop GeoJSON/KML Overlays** (`➕ Overlay`).
- **QGIS GeoJSON** (WGS84 + `etrs89_e`/`etrs89_n`, `uncertainty_m`, `tier_num`, `pleiades_uri`) & **CIDOC-CRM JSON-LD** (`crm:E27_Site` / `crm:E22_Human-Made_Object`, `crm:E52_Time-Span`, `geo:asWKT`).

---

## 7. Standalone Workbench Features & Active Learning

- **Single-File Distribution**: `python build_standalone_editor.py` compiles `web/`, `vocabularies.json`, `gaz_rheinland.csv`, `profiles/*.json`, and discovered BJB/CVA documents into one offline-capable **`annotation_editor.html`** (no local server required; API keys are never embedded and live only in browser `localStorage`).
- **Multimodal PDF Vision & Scan Preview**: Toggle **`📄 PDF-Scan`** to inspect the rendered PDF page beside the text, or enable **`👁️ Multimodal Vision-Modus`** to send page images directly to Gemini Vision.
- **Portable Project Files (`.archaeo.json`)**: Save and reload complete projects (text, profile, table, manual annotations, verified pins, SKOS candidates, custom profiles).
- **Keyboard Review Mode**: Toggle **`🔍 Review-Modus`** to step through entries with `J` (next), `K` (previous), and `V` (mark verified).
- **Active Learning Loop**: Run `python -m archaeo_extract learn my_project.archaeo.json` to feed human-verified rows directly back into `profiles/<id>.json` as Few-Shot examples.

---

## 8. CLI Reference, Testing & Extending the System

```powershell
# List declarative profiles (profiles/*.json)
$env:PYTHONPATH="src"; python -m archaeo_extract profiles

# Extract BJB volume (segmented + evidence-grounded + Top-K SKOS)
$env:PYTHONPATH="src"; python -m archaeo_extract extract 1984.pdf --profile bjb --start 1 --end 20

# Extract CVA volume (fast regex, or add --hybrid for Gemini gap-filling)
$env:PYTHONPATH="src"; python -m archaeo_extract extract docs/043832385.pdf --profile cva --start 17 --end 25 --hybrid

# Batch georeferencing -> QGIS GeoJSON + CIDOC-CRM JSON-LD
$env:PYTHONPATH="src"; python -m archaeo_extract georef cva_test_extracted.json --profile cva --geojson cva.geojson --jsonld cva.jsonld

# Evaluate extraction Precision / Recall / F1 against Gold Standard
$env:PYTHONPATH="src"; python -m archaeo_extract eval --gold tests/gold_eval.json --pred cva_test_extracted.json

# Active Learning: feed verified editor annotations back into profile Few-Shots
$env:PYTHONPATH="src"; python -m archaeo_extract learn projekt.archaeo.json

# Rebuild vocabularies.json & standalone annotation_editor.html
$env:PYTHONPATH="src"; python -m archaeo_extract build-vocab
$env:PYTHONPATH="src"; python -m archaeo_extract build-editor

# Run automated unit & integration test suite (21 tests)
python tests/test_core.py
```
