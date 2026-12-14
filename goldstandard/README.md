# BJB 4-Decade Gold Standard Curation & Evaluation Protocol

This directory stores the frozen baseline predictions and manually curated Gold Standard annotations for our 4-decade *Bonner Jahrbücher* (BJB) benchmark:

| Volume | Era / Layout Profile | Baseline Measures |
| :--- | :--- | ---: |
| `LVR_1979` | 1970s (1-column, heavy historical OCR) | 60 |
| `LVR_1980` | 1980s (1-column, held-out test volume) | 41 |
| `LVR_1999` | 1990s (nested grave/subcomplex structures, e.g. *Kempen*) | 40 |
| `LVR_2008` | 2000s (ligatures, inline LVR activity codes, held-out test volume) | 69 |
| **Total** | **4 Decades (1979–2008)** | **210** |

## Curation Workflow in `annotation_editor.html`

1. Open [annotation_editor.html](../annotation_editor.html) in your browser and select one of the four documents (`LVR_1979`, `LVR_1980`, `LVR_1999`, `LVR_2008`).
2. Review each measure card against the left-hand source text:
   - Fix any missing/erroneous **Datierung**, **Befunde**, **Funde**, **Ort/Kreis**, or **Maßnahmenart** via the card chips or **`✏️` Quick-Edit**.
   - Pay special attention to **`≈ Emb`** badges (embedding-matched concepts) and **`🏷️ Neu f. SKOS`** items.
   - Verify **literature-only cross-references** (`Literaturverweis`) and **uncertainty markers** (`?`).
   - Click **`✓`** (or press **`V`** in Review Mode) once a measure is completely verified.
3. Save intermediate progress anytime via **`💾 Projekt speichern (.archaeo.json)`** (your browser also auto-saves to `localStorage`).
4. Once all four volumes are verified, click **`🏆 Goldstandard (JSON)`** (or via Command Palette `Ctrl+K`) and save the downloaded file into `goldstandard/curated/`.

## Running the Evaluation Report

```powershell
python goldstandard/evaluate_goldstandard.py `
  --gold goldstandard/curated/gold_bjb_v1_210rows.json `
  --pred goldstandard/baselines/bjb_4decades_baseline.json `
  --out goldstandard/eval_report_4decades.json
```

This outputs ready-to-paste Markdown tables (Precision, Recall, F1 per field, literature/uncertainty F1, chronology span exact match, and Core Macro-F1 overall and per decade).
