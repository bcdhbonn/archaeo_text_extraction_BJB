# 🏛️ ArchaeoExtract

**Hybrid Archaeological Text Extraction, SKOS Normalization, German Morphological NLP, 4-Tier GIS & Offline Annotation Workbench for *Bonner Jahrbücher* (BJB) & *Corpus Vasorum Antiquorum* (CVA)**

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Gemini 3.5](https://img.shields.io/badge/AI-Gemini%203.5-orange.svg)](https://ai.google.dev/)
[![SKOS Vocabularies](https://img.shields.io/badge/Vocabularies-HECTOR%20SKOS-green.svg)](https://github.com/bcdhbonn/hector-editor-skos)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📌 Overview & Profiles

**ArchaeoExtract** turns unstructured historical archaeological publications into structured, SKOS-normalized, georeferenced datasets (CSV, JSON, QGIS GeoJSON, CIDOC-CRM JSON-LD, SQLite Knowledge Graph) with selectable profiles in both the CLI and the offline browser workbench:

* 🏛️ **Profile `bjb` (*Bonner Jahrbücher*, 1970–2014)**: Automated *Römische Zeit* chapter slicer (`-73.8%` pages), 1-/2-column layout recovery, historical OCR cleanup, German morphological/umlaut NLP over **2,105 SKOS concepts** (`15,203` RDF triples), optional Hybrid-RRF dense embedding fallback (`gemini-embedding-001`), compositional multi-dating chronology, 3-level subcomplex hierarchy (*Maßnahme → Befund/Grab → Fundstück*), and 4-tier Rhineland GIS.
* 🏺 **Profile `cva` (*Corpus Vasorum Antiquorum*)**: Two-column catalog parser (`Gattung`, `Tafel`, `Katalognr.`, `Gefäßform`, `Inv.-Nr.`, `Herkunft`, `Maße`, `Ton/Firnis`, `Dekor`, `Stilstufe`), text iconography scanner, and multimodal Gemini Vision plate bounding-box annotation.

---

## ⚡ Quickstart

### 1. Installation
```bash
pip install -r requirements.txt
# Optional editable install (exposes the `archaeo-extract` command):
pip install -e .
```

Set your Gemini API key (for AI extraction and dense embeddings):
```powershell
$env:GOOGLE_API_KEY="YOUR_GEMINI_API_KEY"
```

### 2. Unified CLI (`python -m archaeo_extract`)
```powershell
# List available extraction profiles
$env:PYTHONPATH="src"; python -m archaeo_extract profiles

# Fast local scan (0 API cost): locate the 'Römische Zeit' chapter in a PDF or archive folder
$env:PYTHONPATH="src"; python -m archaeo_extract scan-roman "PATH\TO\BJB_PDF_1970_2014"

# Extract a BJB volume (Roman chapter only; add --use-embeddings for Hybrid-RRF SKOS fallback)
$env:PYTHONPATH="src"; python -m archaeo_extract extract 2008.pdf --profile bjb --epoch roman

# Extract a CVA volume (regex parser; add --hybrid for Gemini gap-filling)
$env:PYTHONPATH="src"; python -m archaeo_extract extract docs/043832385.pdf --profile cva --start 17 --end 25

# Rebuild SKOS vocabularies.json from arch_vocab_rhineland.ttl
$env:PYTHONPATH="src"; python -m archaeo_extract build-vocab

# Build dense SKOS embeddings (vocab_embeddings.npz) & test hybrid semantic linking
$env:PYTHONPATH="src"; python -m archaeo_extract build-embeddings
$env:PYTHONPATH="src"; python -m archaeo_extract link-term "Verhüttungsrückstände"

# Rebuild the offline single-file HTML workbench
$env:PYTHONPATH="src"; python -m archaeo_extract build-editor
```

All legacy root scripts (`Extraction_pipline_BJB.py`, `read_pdf.py`, `test_cva_extraction.py`, `build_vocab_json.py`, `build_standalone_editor.py`) remain as thin backwards-compatible wrappers.

### 3. Open the Offline Workbench
After running `python build_standalone_editor.py`, open **[`annotation_editor.html`](annotation_editor.html)** directly in any modern browser (no local server required; API keys are never embedded). Use the built-in **3-Step PDF Pipeline** (*1. Auto-detect Roman chapter & layout with live PDF preview → 2. Local SKOS Exact-Match → 3. Send pre-annotated text to LLM*) and the **Exception-First Curation Cockpit** (`⚠️ Ohne Karte`, `🏷️ Neu f. SKOS`, `❓ Unsicher`, `🏆 Goldstandard (JSON)`).

---

## 🗂️ Project Structure

```text
src/archaeo_extract/
├── config.py             # Paths & environment variables (ARCHAEO_PDF_DIR, GOOGLE_API_KEY)
├── epoch_slicer.py       # Local 'Römische Zeit' chapter slicer (1970–2014)
├── pdf_reader.py         # PyMuPDF multi-band 1-/2-column reader with majority-layout guard
├── ocr_cleaner.py        # NFKC ligatures, 1970s OCR fixes, header/caption stripping & reflow
├── skos.py               # SKOS TTL parser, German morphological/umlaut NLP, negation & postprocessing
├── embeddings.py         # Dense gemini-embedding-001 index & Hybrid-RRF SKOS entity linker
├── chronology.py         # Compositional Von–Bis & multi-dating numeric span parser
├── complexes.py          # 3-level subcomplex hierarchy (Maßnahme -> Grab/Befund -> Fundstück)
├── relations.py          # Typed archaeological relation graph builder
├── gis.py                # 4-tier georeferencing (GK/TK25, Gazetteer, GeoJSON, CIDOC-CRM JSON-LD)
├── knowledge_graph.py    # Local SQLite Spatial Knowledge Graph & NL-to-SQL
├── cva_iconography.py    # CVA iconography text scanner
├── cva_vision.py         # Multimodal Gemini Vision plate bounding-box extractor
├── eval_harness.py       # Gold-standard Precision/Recall/F1 evaluator & Active Learning exporter
├── profiles.py           # Declarative JSON profile loader (profiles/*.json)
├── editor_builder.py     # Compiles web/ + vocab + gazetteer + docs -> annotation_editor.html
├── cli.py                # Unified CLI
└── extractors/
    ├── base.py           # BaseExtractor & ExtractionResult interface
    ├── bjb.py            # Segmented BJB extractor (Gemini 3.5 + evidence grounding + SKOS)
    └── cva.py            # CVA 2-column catalog parser + optional Gemini gap-filler

web/
├── index.html            # Workbench shell
├── styles.css            # Monochrome-pro stylesheet
└── js/                   # 10 modular JS files (pdf_engine, workbench_pro, gis_map, measure_graph, cva_plates, ...)

tests/
└── test_core.py          # 29 automated unit & integration tests
```

---

## 🧪 Running Tests
```powershell
python tests/test_core.py
```

## 📚 Further Documentation
* **[Technical Wiki (`WIKI.md`)](WIKI.md)**
* **Digitized BJB Volumes**: [UB Heidelberg BJB Archive](https://journals.ub.uni-heidelberg.de/index.php/bjb/index)
* **SKOS Vocabularies**: [BCDH HECTOR Editor SKOS](https://github.com/bcdhbonn/hector-editor-skos)
