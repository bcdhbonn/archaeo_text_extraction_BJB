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
- **Official Geobasis NRW WMS Layers**: Free **NRW LiDAR (DGM1 Schummerung)** directly in the Leaflet layer switcher.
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

# Build dense SKOS embeddings (gemini-embedding-001) & test hybrid linking
$env:PYTHONPATH="src"; python -m archaeo_extract build-embeddings
$env:PYTHONPATH="src"; python -m archaeo_extract link-term "Halterner Kochtopf"

# Build & query the local SQLite Spatial Knowledge Graph
$env:PYTHONPATH="src"; python -m archaeo_extract kg-build
$env:PYTHONPATH="src"; python -m archaeo_extract kg-query "Welche römischen Brandgräber liegen im Umkreis von 30 km um Kempen?"

# Run automated unit & integration test suite (29 tests)
python tests/test_core.py
```

---

## 9. Advanced Architecture Modules

### 3-Level Subcomplex Hierarchy (`src/archaeo_extract/complexes.py`)
Multi-part reports (e.g., cremation cemeteries such as *Kempen Ni97/0264* with 8 graves + 3 uncertain complexes) are parsed losslessly into three levels:
1. **Measure (Parent):** Single GIS pin, controlled `massnahme_art`, overall site context, automatically aggregated min–max chronology across all child complexes (`100–300 CE`), and phase counts.
2. **Subcomplex / Feature (Child):** `Grab 1..N`, `St.`, `Fdnr.`, complex-level dating, uncertainty flag (`?`), and structured anthropology (`weight_g`, `age`, `sex`, `note`).
3. **Artifact (Item):** SKOS type, typology (`Drag. 18/31`, `Hofh. 122`, `Haltern 98a`), ware type, grave-good role (`Urne`, `Primärbeigabe`, `Sekundärbeigabe`, `Leichenbrand`), burning state, shard counts (`RS/WS/BS`), and measurements (`Rdm./Bdm./H.`).
- **UI & Export:** Compact accordion inside Site Cards with a "Certain only" filter, tooltips, jump-to-text, and normalized **`⚱️ Teilkomplexe / Gräber (CSV)`** export (1 row per grave/complex linked via `parent_massnahme_id`).

### Interactive Measure Context Graph (`src/archaeo_extract/relations.py`, `web/js/measure_graph.js`)
- Every site card (and individual grave) exposes a **`🕸️ Graph`** button rendering a 4-column SVG relation graph (`Site/Measure → Features/Graves → Finds & Anthropology → Chronology`) with typed edges (`TEIL_VON`, `URNE_IN`, `PRIMÄRBEIGABE`, `SEKUNDÄRBEIGABE`, `GEFUNDEN_IN`, `DATIERT_DURCH`).
- Includes subcomplex filtering, a 2-sentence synthesis, optional live Gemini 3.5 enrichment, and JSON export.

### CVA Text Iconography & Multimodal Plate Vision (`cva_iconography.py`, `cva_vision.py`, `web/js/cva_plates.js`)
- **Text Iconography:** Rule-based detection and color-coded highlighting of vessel shapes (`Krater`, `Skyphos`, `Vogelrhyton`), figures (`Pferd`, `Wasservogel`, `Krieger`), ornaments/motifs (`Mäander`, `Zickzack`, `Raute`, `Dreieck`, `Konzentrische Kreise`, `Schachbrett`), and vessel zones (`AS`, `IS`, `Metope`).
- **Multimodal Plate Vision:** Renders photographic CVA plates (`TAFEL 1–3`, PDF pp. 123–125 of `docs/043832385.pdf`) and detects 2D bounding boxes (`[ymin, xmin, ymax, xmax]`) for `form`, `figur`, and `motiv` via **`gemini-3.5-flash` Vision** grounded with the catalog text.
- **Interactive Plate Viewer (`🖼️ Tafel`):** Displays color-coded SVG boxes, layer toggles, catalog-number filter, manual drag-and-drop box drawing, and JSON export.

### Hybrid Dense SKOS Embeddings & Spatial Knowledge Graph (`embeddings.py`, `knowledge_graph.py`)
- **Dense Embeddings:** L2-normalized vector index (`vocab_embeddings.npz`, gitignored) over all 2,105 SKOS concepts using `gemini-embedding-001` (3,072 dims) with Reciprocal Rank Fusion (`HybridSkosLinker`), optionally wired as a cached fallback in `SkosVocabulary.resolve_concept()` via `--use-embeddings`.
- **Spatial Knowledge Graph:** Local SQLite database (`archaeo_kg.db`, gitignored) with `haversine_km()`, cross-volume site deduplication (`sites`, `observations`, `relations`), and natural-language-to-SQL (`kg-query`).

---

## 10. Changelog

### 2026-12-11 — Hybrid Embedding Fallback, English Code Review & Docs Polish
- Rebuilt `vocab_embeddings.npz` (11.7 MB) covering all **2,105 SKOS concepts** (`gemini-embedding-001`).
- Integrated `HybridSkosLinker` as an opt-in, cached semantic fallback (`embedding_min_sim=0.76`) into `SkosVocabulary.resolve_concept()` and exposed `--use-embeddings` on `extract` in `cli.py`.
- Completed repository-wide static AST code review (0 unused imports, 0 bare `except:` blocks) and translated all code comments, CLI help/messages, `README.md`, and `WIKI.md` to English while keeping German archaeological terminology intact (**29/29 unit tests passing**).

### 2026-12-07 — German Morphological NLP, 3-Step Browser PDF Pipeline, Curation Cockpit & Roman-Epoch Slicer
- **German Morphological & Umlaut NLP (`skos.py`, `editor_builder.py`, `pdf_engine.js`):** Automatic inflectional normalization including dative plural `-ern` and stem umlaut folding (`äu↔au`, `ä↔a`, `ö↔o`, `ü↔u`, e.g., `Wohnhäusern → Wohnhaus`, `Heiligtümern → Heiligtum (Raum)`, `Umfassungsgräben → Umfassungsgraben`), allowing removal of 42 redundant grammatical `altLabel`s from `arch_vocab_rhineland.ttl` (now **2,105 concepts / 15,203 triples**).
- **3-Step In-Browser PDF Pipeline (`index.html`, `pdf_engine.js`):** Separated PDF ingestion into (1) automatic *Römische Zeit* & 1-/2-column detection with live PDF page preview → (2) local SKOS Exact-Match → (3) LLM extraction enriched with verified SKOS anchors.
- **Exception-First Curation Cockpit (`workbench_pro.js`, `styles.css`):** Progress bar (`✓ X / N`), exception filters (`Ungeprüft`, `⚠️ Ohne Karte`, `🏷️ Neu f. SKOS`, `❓ Unsicher`, `Ohne Verweise`), 8-chip budget with `+N weitere`, controlled 6-value `massnahme_art`, and 1-click **`🏆 Goldstandard (JSON)`** export.
- **Roman-Epoch Slicer (`epoch_slicer.py`):** Tested locally across all **43 BJB volumes (1970–2014, 3,435 pages)** — 42/43 exact chapter slices (**−73.8% API/compute saved**).
- **Chronology, OCR & Layout:** Multi-dating clause splitting (`Ende des 1. Jahrh. n. Chr. und insbesondere im 2. und 3. Jahrh. n. Chr.` → `75–300 CE`), document-level majority-layout guard in `pdf_reader.py`, NFKC ligature decomposition, running-header/caption stripping, and present-tense/contrastive negation guards.

### 2026-12-05 — Hierarchical Subcomplexes, CVA Vision, Context Graph & UX Redesign
- Added `complexes.py`, `relations.py`, `cva_iconography.py`, `cva_vision.py`, `embeddings.py`, `knowledge_graph.py`, `web/js/measure_graph.js`, and `web/js/cva_plates.js`.
- Verified live Gemini 3.5 Vision on CVA `TAFEL 1–3` (56 bounding boxes) and 3-level subcomplexes on *Kempen Ni97/0264* (8 graves + 3 uncertain complexes, 49 items).
- Monochrome workbench redesign, default Site Cards view, `Ctrl+K` Command Palette, 1-click SKOS `.ttl` export, and Rhineland gazetteer expansion (177 verified NRW coordinates).
