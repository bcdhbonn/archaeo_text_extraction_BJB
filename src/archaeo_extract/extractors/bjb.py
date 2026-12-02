"""BJB (Bonner Jahrbücher) LLM-based excavation report extraction profile.

Precision & recall enhancements:
- Deterministic report segmentation BEFORE LLM (`segment_bjb_reports`) with inherited Ort/Kreis headers
- Context-aware Top-K SKOS retrieval per report chunk (lower token usage, higher accuracy)
- Strict Gemini `response_schema` with mandatory `evidence_quote` + `confidence`
- Programmatic evidence grounding check + negation & parallel-comparison filter
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import pandas as pd
from tqdm import tqdm

from ..config import DEFAULT_GEMINI_MODEL, get_google_api_key
from ..ocr_cleaner import clean_ocr_text
from ..pdf_reader import extract_pdf_pages
from ..skos import INVALID_ORTS, SkosVocabulary
from .base import BaseExtractor, ExtractionResult

BJB_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "eintraege": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "Seitenzahl": {"type": "STRING"},
                    "bundesland": {"type": "STRING"},
                    "ort": {"type": "STRING"},
                    "kreis": {"type": "STRING"},
                    "massnahme_id": {"type": "STRING"},
                    "datierung_roh": {"type": "STRING"},
                    "datierung_norm": {"type": "STRING"},
                    "befunde_roh": {"type": "STRING"},
                    "befunde_norm": {"type": "STRING"},
                    "funde_roh": {"type": "STRING"},
                    "funde_norm": {"type": "STRING"},
                    "autor": {"type": "STRING"},
                    "evidence_quote": {"type": "STRING"},
                    "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
                },
                "required": ["ort", "datierung_norm", "befunde_norm", "funde_norm", "evidence_quote", "confidence"],
            },
        }
    },
    "required": ["eintraege"],
}

_NEGATION_RE = re.compile(
    r"\b(keine\s+(?:datierenden\s+)?(?:funde|befunde|spuren|reste)|ohne\s+(?:archäologischen\s+)?(?:befund|funde)|modern\s+gestört|befundfrei|fundfrei)\b",
    re.IGNORECASE,
)

_PARALLEL_PLACE_RE = re.compile(
    r"(?:vergleichbar\s+mit[^.\n]{0,50}?\b(?:aus|in)|wie\s+[^.\n]{0,30}?\baus|parallelen?\s+(?:in|aus)|bekannt\s+aus|töpferei(?:en)?\s+(?:in|von))\s+([A-ZÄÖÜ][a-zäöüß\-]+)",
    re.IGNORECASE,
)


def segment_bjb_reports(full_text: str) -> list[dict[str, str]]:
    """Deterministically segment BJB text into individual report units with inherited Ort/Kreis headers."""
    if not full_text or not full_text.strip():
        return []

    # Pattern for typical BJB location headings: "Alfter, Rhein-Sieg-Kreis." or "Aachen, Kr. Aachen" or "Bergheim, Erftkreis."
    loc_header_re = re.compile(
        r"(?:^|\n\n|\n)\s*([A-ZÄÖÜ][a-zäöüß\-]+(?:\s+[A-ZÄÖÜ][a-zäöüß\-]+)?)\s*,\s*((?:Rhein-Sieg-Kreis|Rhein-Erft-Kreis|Erftkreis|Kreis\s+[A-ZÄÖÜ][a-zäöüß\-]+|Kr\.\s*[A-ZÄÖÜ][a-zäöüß\-]+|Stadt\s+[A-ZÄÖÜ][a-zäöüß\-]+|[A-ZÄÖÜ][a-zäöüß\-]+kreis))\b\.?",
    )

    matches = list(loc_header_re.finditer(full_text))
    if not matches:
        return [{"ort_hint": "", "kreis_hint": "", "text": full_text.strip()}]

    segments: list[dict[str, str]] = []
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
        ort_hint = m.group(1).strip()
        kreis_hint = m.group(2).strip()
        body = full_text[start:end].strip()
        if len(body) >= 40:
            segments.append({"ort_hint": ort_hint, "kreis_hint": kreis_hint, "text": body})
    return segments or [{"ort_hint": "", "kreis_hint": "", "text": full_text.strip()}]


def verify_evidence_grounding(record: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Check whether `evidence_quote` is grounded in source_text and filter negated/parallel false positives."""
    rec = dict(record)
    quote = str(rec.get("evidence_quote", "") or "").strip()
    src_norm = " ".join(source_text.lower().split())

    # 1. Check quote overlap (at least 45% of 4+-char words from quote appear in source)
    q_words = re.findall(r"[a-zäöüß]{4,}", quote.lower())
    if q_words:
        hits = sum(1 for w in q_words if w in src_norm)
        ratio = hits / len(q_words)
        rec["evidence_grounded"] = ratio >= 0.45
        if ratio < 0.45:
            rec["confidence"] = "low"
    else:
        rec["evidence_grounded"] = False
        rec["confidence"] = "low"

    # 2. Negation check inside the evidence quote
    if _NEGATION_RE.search(quote):
        if re.search(r"keine\s+(?:datierenden\s+)?funde|fundfrei", quote, re.IGNORECASE):
            rec["funde_norm"] = "-"
        if re.search(r"ohne\s+(?:archäologischen\s+)?befund|keine\s+befunde|befundfrei", quote, re.IGNORECASE):
            rec["befunde_norm"] = "-"

    # 3. Parallel-comparison guard: if extracted `ort` ONLY appears as a comparative parallel in source_text
    ort_val = str(rec.get("ort", "") or "").strip()
    if ort_val and ort_val != "-":
        parallel_places = {m.group(1).lower() for m in _PARALLEL_PLACE_RE.finditer(source_text)}
        if ort_val.lower() in parallel_places:
            # Check if it appears outside comparison context (e.g. as a heading)
            non_parallel = _PARALLEL_PLACE_RE.sub("", source_text)
            if not re.search(r"\b" + re.escape(ort_val) + r"\b", non_parallel, re.IGNORECASE):
                rec["ort"] = "-"
                rec["confidence"] = "low"

    return rec


def _build_bjb_system_prompt(year: int, vocab_instruction: str, extra_fewshots: str = "") -> str:
    prompt_common = vocab_instruction + """

Du bist ein hochspezialisierter Experte für die archäologische Datenerfassung der "Bonner Jahrbücher". Deine Aufgabe ist die präzise Extraktion von Fundstellen und den darunter erfolgten Maßnahmen in ein strukturiertes JSON-Format.

### KERN-AUFGABEN & STRIKTE KLASSENTRENNUNG:
1. **ort** & **kreis**: Geografische Lage (Städte, Gemeinden, Kreise, Ortsteile, z. B. 'Jülich', 'Brühl', 'Haaren').
   - **SEHR WICHTIG**: Verwende NIEMALS Personalpronomen, Präpositionen, Töpfereien (Rheinzabern, La Graufesenque, Trier) oder Vergleichsorte ("vergleichbar mit einem Stück aus Xanten") als Fundort!
2. **massnahme_id**: Ausschließlich Nummerierungen, Aktivitätsnummern ("1.", "2.", "(1161/187)", "(NW97/1025)") oder Grabbezeichnungen – KEINE Ortsteile/Flurnamen.
3. **datierung_norm** / **datierung_roh**: Zeitstellung, Epochen, Jahrhunderte (mit `v. Chr.` / `n. Chr.`), Herrscher & Kulturen (NIEMALS Befunde wie "Gräberfeld").
4. **befunde_norm** / **befunde_roh**: Ausschließlich archäologische, immobile Strukturen (Grube, Graben, Mauer, Brunnen, Siedlung, Brandgrab, Gräberfeld, Villa rustica, Wasserleitung).
   - **NEGATIV-REGEL**: Moderne Aufschlüsse/Flächen (Kabelgraben, Baugrube, Acker, Begehung, Fundstelle) sind KEINE Befunde! Vereinzelte Funde (Schlackenreste, Ziegelbruch) NIEMALS zu erfundenen Großbefunden ("Schlackenhalde") aufwerten.
   - **NEGATIONEN**: Bei "ohne Befund" / "keine Funde" das jeweilige Feld auf "-" setzen!
5. **funde_norm** / **funde_roh**: Ausschließlich mobile Objekte/Artefakte (Terra Sigillata, Münze, Fibel, Ziegel, Keramik, Mahlstein) – NIEMALS Gräber/Brandgräber.
6. **evidence_quote** & **confidence**: Zitiere für jeden Eintrag den entscheidenden kurzen Originalsatz wörtlich aus dem Text als `evidence_quote` und bewerte deine Sicherheit (`high`, `medium`, `low`).
"""
    if extra_fewshots:
        prompt_common += f"\n### VERIFIZIERTE BEISPIELE (ACTIVE LEARNING):\n{extra_fewshots}\n"

    if year < 1990:
        return prompt_common + """
### SPECIFICS FÜR ÄLTERE BÄNDE (< 1990, EINSPALTIGES LAYOUT)
- Jeder Bericht beginnt mit "Ort, Kreis." (z. B. "Alfter, Rhein-Sieg-Kreis.").
- Unter einer Ortsüberschrift mit nummerierten Maßnahmen ("1.", "2.") behalten alle Maßnahmen denselben Ort und Kreis.
- Ignoriere reine Bildunterschriften mit Maßstabsangaben ("Maßstab 1 : 2").
"""
    return prompt_common + """
### SPECIFICS FÜR 1990er/2000er BÄNDE (ZWEISPALTIGES LAYOUT)
- Zerlege den Text in einzelne Fundstellen/Maßnahmen und erfasse Aktivitätsnummern ("1. (1161/187)", "(NW97/1025)") als `massnahme_id`.
- Beispiel: `datierung_norm`: "Spätrömische Zeit", `befunde_norm`: "Graben, Brandgrab", `funde_norm`: "Terra Sigillata, Münze".
"""


class BjbExtractor(BaseExtractor):
    name = "bjb"
    label = "Bonner Jahrbücher (BJB)"
    description = "KI-gestützte Extraktion archäologischer Fundberichte mit Report-Segmentierung, Evidence-Grounding & SKOS-Normalisierung."

    def __init__(self, model_name: str = DEFAULT_GEMINI_MODEL, vocab: SkosVocabulary | None = None) -> None:
        self.model_name = model_name
        self.vocab = vocab or SkosVocabulary.load()

    def _get_client(self) -> Any:
        from google import genai

        api_key = get_google_api_key()
        return genai.Client(api_key=api_key) if api_key else genai.Client()

    def _call_gemini(self, client: Any, text_chunk: str, system_prompt: str) -> dict[str, Any]:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=f"Analysiere exakt diesen Text:\n{text_chunk}",
                    config={
                        "system_instruction": system_prompt,
                        "temperature": 0.0,
                        "response_mime_type": "application/json",
                        "response_schema": BJB_RESPONSE_SCHEMA,
                    },
                )
                return json.loads(response.text)
            except Exception as exc:
                err_str = str(exc).lower()
                if "503" in err_str or "quota" in err_str or "429" in err_str:
                    time.sleep(5 * (attempt + 1))
                    continue
                print(f"⚠️ Fehler bei Gemini-Extraktion: {exc}")
                return {"eintraege": []}
        return {"eintraege": []}

    def extract_from_text(
        self,
        full_text: str,
        *,
        year: int = 1984,
        segment_reports: bool = True,
        sleep_seconds: float = 0.5,
    ) -> list[dict[str, Any]]:
        """Run segmented, evidence-grounded BJB extraction on already-extracted text."""
        client = self._get_client()
        units = segment_bjb_reports(full_text) if segment_reports else [{"ort_hint": "", "kreis_hint": "", "text": full_text}]

        all_records: list[dict[str, Any]] = []
        for idx, unit in enumerate(units):
            chunk = unit["text"]
            if unit["ort_hint"]:
                chunk = f"[KONTEXT-HEADER: Ort={unit['ort_hint']}, Kreis={unit['kreis_hint']}]\n{chunk}"
            vocab_instruction = self.vocab.build_prompt_instruction(context_text=chunk, top_k_per_cat=45)
            sys_prompt = _build_bjb_system_prompt(year, vocab_instruction)
            data = self._call_gemini(client, chunk, sys_prompt)

            for item in data.get("eintraege", []) or []:
                if (not item.get("ort") or item.get("ort") == "-") and unit["ort_hint"]:
                    item["ort"] = unit["ort_hint"]
                if (not item.get("kreis") or item.get("kreis") == "-") and unit["kreis_hint"]:
                    item["kreis"] = unit["kreis_hint"]
                verified = verify_evidence_grounding(item, unit["text"])
                processed = self.vocab.postprocess_record(verified)
                all_records.append(processed)

            if sleep_seconds > 0 and idx + 1 < len(units):
                time.sleep(sleep_seconds)

        return [
            r for r in all_records
            if str(r.get("ort", "")).strip().lower() not in INVALID_ORTS and len(str(r.get("ort", "")).strip()) > 1
        ]

    def extract(
        self,
        pdf_path: str | Path,
        start_page: int = 1,
        end_page: int | None = None,
        *,
        year: int | None = None,
        layout: str = "auto",
        sleep_seconds: float = 1.0,
        **kwargs: Any,
    ) -> ExtractionResult:
        path = Path(pdf_path)
        if year is None:
            m_year = re.search(r"\b(19\d{2}|20\d{2})\b", path.name)
            year = int(m_year.group(1)) if m_year else 2006

        effective_layout = "1col" if (layout == "auto" and year < 1990) else layout
        pages = extract_pdf_pages(path, start_page=start_page, end_page=end_page, force_layout=effective_layout)

        raw_chunks = [f"--- SEITE {p.book_page} ---\n{p.text}" for p in pages if p.text.strip()]
        full_raw_text = "\n\n".join(raw_chunks)

        units = segment_bjb_reports(full_raw_text)
        client = self._get_client()
        all_records: list[dict[str, Any]] = []

        for idx in tqdm(range(len(units)), desc="BJB Extraktion"):
            unit = units[idx]
            chunk = unit["text"]
            if unit["ort_hint"]:
                chunk = f"[KONTEXT-HEADER: Ort={unit['ort_hint']}, Kreis={unit['kreis_hint']}]\n{chunk}"

            vocab_instruction = self.vocab.build_prompt_instruction(context_text=chunk, top_k_per_cat=45)
            system_prompt = _build_bjb_system_prompt(year, vocab_instruction)
            data = self._call_gemini(client, chunk, system_prompt)

            for item in data.get("eintraege", []) or []:
                if (not item.get("ort") or item.get("ort") == "-") and unit["ort_hint"]:
                    item["ort"] = unit["ort_hint"]
                if (not item.get("kreis") or item.get("kreis") == "-") and unit["kreis_hint"]:
                    item["kreis"] = unit["kreis_hint"]
                verified = verify_evidence_grounding(item, unit["text"])
                all_records.append(self.vocab.postprocess_record(verified))

            if sleep_seconds > 0 and idx + 1 < len(units):
                time.sleep(sleep_seconds)

        filtered = [
            r for r in all_records
            if str(r.get("ort", "")).strip().lower() not in INVALID_ORTS and len(str(r.get("ort", "")).strip()) > 1
        ]

        return ExtractionResult(
            profile=self.name,
            source_pdf=path,
            records=filtered,
            raw_text=clean_ocr_text(full_raw_text),
            metadata={"year": year, "pages_processed": len(pages), "segments": len(units), "model": self.model_name},
        )

    def save_outputs(self, result: ExtractionResult, out_dir: str | Path) -> dict[str, Path]:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        stem = result.source_pdf.stem

        txt_file = out_path / f"LVR_{stem}_raw_text.txt"
        txt_file.write_text(result.raw_text, encoding="utf-8")

        csv_file = out_path / f"LVR_{stem}_Split_Fixed.csv"
        df = pd.DataFrame(result.records)
        if not df.empty:
            for col in ("datierung_norm", "befunde_norm", "funde_norm"):
                if col in df.columns:
                    df[col] = df[col].apply(lambda v: ", ".join(self.vocab.normalize_items_list(str(v))) or "-")
            df.to_csv(csv_file, sep=";", index=False, encoding="utf-8-sig")

        json_file = out_path / f"LVR_{stem}_extracted.json"
        json_file.write_text(json.dumps(result.records, indent=2, ensure_ascii=False), encoding="utf-8")

        return {"csv": csv_file, "json": json_file, "raw_text": txt_file}
