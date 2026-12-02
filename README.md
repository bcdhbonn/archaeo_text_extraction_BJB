# 🏛️ ArchaeoExtract

**Konsolidierte Text-Extraktion, SKOS-Normalisierung, 3-Tier-GIS-Georeferenzierung & Standalone-Annotations-Editor für archäologische Publikationen (*Bonner Jahrbücher* & *Corpus Vasorum Antiquorum*)**

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Gemini 2.5](https://img.shields.io/badge/AI-Gemini%202.5-orange.svg)](https://ai.google.dev/)
[![SKOS Vocabularies](https://img.shields.io/badge/Vocabularies-HECTOR%20SKOS-green.svg)](https://github.com/bcdhbonn/hector-editor-skos)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📌 Überblick & Profile

**ArchaeoExtract** unterstützt wählbare Extraktionsprofile in CLI und Browser-Editor:

* 🏛️ **Profil `bjb` (*Bonner Jahrbücher*)**: KI-gestützte Extraktion archäologischer Fundberichte (`Datierung`, `Befund`, `Fund`, `Ort / Kreis`, `Maßnahme`) mit automatischer SKOS-Normalisierung und 3-Tier-GIS-Georeferenzierung.
* 🏺 **Profil `cva` (*Corpus Vasorum Antiquorum*)**: Regelbasierter Zweispalt-Katalogparser (sowie KI-Profil im Browser) für Vasenkataloge (`Gattung`, `Tafel`, `Katalognr.`, `Gefäßform`, `Inv.-Nr.`, `Herkunft`, `Maße`, `Ton/Firnis`, `Dekor`, `Stilstufe`).

---

## ⚡ Quickstart

### 1. Installation
```bash
pip install -r requirements.txt
# Optional als editierbares Paket (stellt den Befehl `archaeo-extract` bereit):
pip install -e .
```

Gemini API-Key setzen (für KI-Extraktion):
```powershell
$env:GOOGLE_API_KEY="YOUR_GEMINI_API_KEY"
```

### 2. Einheitliche CLI (`python -m archaeo_extract`)
```powershell
# Verfügbare Profile anzeigen
$env:PYTHONPATH="src"; python -m archaeo_extract profiles

# BJB-Band extrahieren (Profil: bjb)
$env:PYTHONPATH="src"; python -m archaeo_extract extract 1984.pdf --profile bjb --start 1 --end 20

# CVA-Band extrahieren (Profil: cva)
$env:PYTHONPATH="src"; python -m archaeo_extract extract docs/043832385.pdf --profile cva --start 17 --end 25

# Nur bereinigten PDF-Text extrahieren
$env:PYTHONPATH="src"; python -m archaeo_extract read-pdf 1984.pdf --start 598 --end 605

# SKOS vocabularies.json aus arch_vocab_rhineland.ttl neu erzeugen
$env:PYTHONPATH="src"; python -m archaeo_extract build-vocab

# Standalone-HTML-Editor neu bauen
$env:PYTHONPATH="src"; python -m archaeo_extract build-editor
```

Alle bisherigen Skripte (`Extraction_pipline_BJB.py`, `read_pdf.py`, `test_cva_extraction.py`, `build_vocab_json.py`, `build_standalone_editor.py`) funktionieren als dünne Wrapper weiterhin unverändert.

### 3. Standalone-Editor im Browser öffnen
Nach `python build_standalone_editor.py` einfach **[`annotation_editor.html`](annotation_editor.html)** per Doppelklick im Browser öffnen (kein lokaler Server nötig). Im Header lässt sich direkt zwischen **`🏛️ Profil: BJB`** und **`🏺 Profil: CVA`** umschalten.

---

## 🗂️ Projektstruktur

```text
src/archaeo_extract/
├── config.py             # Pfade & Umgebungsvariablen (ARCHAEO_PDF_DIR, GOOGLE_API_KEY)
├── pdf_reader.py         # Zentrale PyMuPDF-Engine (1-/2-Spalten & Multi-Band-Lesereihenfolge)
├── ocr_cleaner.py        # Einheitliche OCR-Bereinigung, Silbentrennung & Absatz-Reflow
├── skos.py               # SKOS-TTL-Parser, Konzept-Resolver & Postprocessing
├── editor_builder.py     # Bündelt web/ + Daten in eine Standalone annotation_editor.html
├── cli.py                # Einheitliche CLI (extract, read-pdf, build-vocab, build-editor)
└── extractors/
    ├── base.py           # Basis-Interface für Extraktionsprofile
    ├── bjb.py            # BJB-Profil (Gemini 2.5 + SKOS)
    └── cva.py            # CVA-Profil (Zweispalt-Katalogparser)

web/
├── index.html            # HTML-Grundgerüst des Editors
├── styles.css            # Stylesheet
└── js/
    ├── state_and_skos.js # Vokabular-Index & Skosmos-Server-Integration
    ├── llm.js            # Multi-LLM-Verwaltung (Gemini 2.5 / Claude 3.5)
    ├── profiles.js       # Profil-Umschalter (BJB / CVA) inkl. Spalten & CVA-Prompt
    ├── pdf_engine.js     # In-Browser PDF.js-Verarbeitung & KI-Extraktion
    ├── reader_and_annotations.js
    ├── import_export.js
    └── gis_map.js        # 3-Tier-GIS-Karte & QGIS GeoJSON Export

tests/
└── test_core.py          # Automatisierte Unit- & Integrationstests
```

---

## 🧪 Tests ausführen
```powershell
python tests/test_core.py
```

## 📚 Weiterführende Dokumentation
* **[Technical Wiki (WIKI.md)](WIKI.md)**
* **Digitalisierte BJB-Bände**: [UB Heidelberg BJB-Archiv](https://journals.ub.uni-heidelberg.de/index.php/bjb/index)
* **SKOS-Vokabulare**: [BCDH HECTOR Editor SKOS](https://github.com/bcdhbonn/hector-editor-skos)
