"""BJB (Bonner Jahrbücher) LLM-based excavation report extraction profile.

Precision & recall enhancements:
- Deterministic report segmentation BEFORE LLM (`segment_bjb_reports`) with inherited Ort/Kreis headers
- Context-aware Top-K SKOS retrieval per report chunk (lower token usage, higher accuracy)
- Strict Gemini `response_schema` with mandatory `evidence_quote` + `confidence`
- Programmatic evidence grounding check + negation & parallel-comparison filter
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import re
import time
from pathlib import Path
from typing import Any

import pandas as pd

from ..config import DEFAULT_GEMINI_MODEL, get_google_api_key
from ..epoch_slicer import detect_roman_section, is_roman_segment, trim_text_to_roman_section
from ..ocr_cleaner import clean_ocr_text
from ..pdf_reader import extract_pdf_pages
from ..skos import INVALID_ORTS, SkosVocabulary, normalize_massnahme_art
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
                    "massnahme_art": {"type": "STRING"},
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

    # Pattern for typical BJB location headings: 1970s-2010s including "Rhein-Sieg-Kr.", "Rhein-Erft-Kr.",
    # "Rhein-Kr. Neuss", lowercase OCR "Kr. euskirchen", and kreisfreie Städte ("Bonn (TK 5208)", "Aachen 1.")
    loc_header_re = re.compile(
        r"(?:^|\n\n|\n)\s*(?:"
        r"([A-ZÄÖÜ][a-zäöüß\-]+(?:\s+[A-ZÄÖÜ][a-zäöüß\-]+)?)\s*,\s*((?:Rhein-Sieg-Kr(?:eis|\.)|Rhein-Erft-Kr(?:eis|\.)|Rhein-Kr\.\s*[A-Za-zÄÖÜäöüß\-]+|Erftkreis|Kreis\s+[A-Za-zÄÖÜäöüß\-]+|Kr\.\s*[A-Za-zÄÖÜäöüß\-]+|Stadt\s+[A-Za-zÄÖÜäöüß\-]+|[A-ZÄÖÜ][a-zäöüß\-]+kreis))\b\.?"
        r"|(Bonn|Köln|Aachen|Düsseldorf|Duisburg|Essen|Krefeld|Mönchengladbach|Oberhausen|Mülheim|Solingen|Remscheid|Wuppertal|Leverkusen)\s*(?:\(TK\s*\d{4}[^)]*\)|\.\s*(?:1\.|I\.|\(\d)|\s+1\.\s*\()"
        r")",
    )

    matches = list(loc_header_re.finditer(full_text))
    if not matches:
        return [{"ort_hint": "", "kreis_hint": "", "text": full_text.strip()}]

    segments: list[dict[str, str]] = []
    # Preserve leading mid-report text before the first "Ort, Kreis" heading (e.g. continued reports at page start)
    if matches[0].start() >= 80:
        preamble = full_text[: matches[0].start()].strip()
        if len(preamble) >= 80:
            inferred_ort = ""
            m_ort = re.search(
                r"\b(?:Ringstraße\s+|Stadt\s+|Abb\.\s*\d+\s+|^\d+\s+)([A-ZÄÖÜ][a-zäöüß]{2,})(?:-West|-Ost|-Nord|-Süd|,|\b)",
                preamble,
                re.MULTILINE,
            )
            if m_ort and m_ort.group(1) not in ("Ausgrabungen", "Funde", "Befunde", "Römische", "Stadtteil", "Distrikt"):
                inferred_ort = m_ort.group(1)
            segments.append({"ort_hint": inferred_ort, "kreis_hint": "", "text": preamble})

    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
        if m.group(1):
            ort_hint = m.group(1).strip()
            kreis_hint = (m.group(2) or "").strip()
        else:
            ort_hint = (m.group(3) or "").strip()
            kreis_hint = f"Stadt {ort_hint}" if ort_hint else ""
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

    # 2. Negation check inside the evidence quote (preceding & trailing clause negations incl. present tense "fehlen", "nicht belegt")
    if _NEGATION_RE.search(quote) or re.search(
        r"\b(?:wurde[n]?|konnte[n]?)\s+nicht\s+(?:beobachtet|festgestellt|angetroffen|nachgewiesen|gefunden|belegt)\b|\bfehl(?:t|te|ten|en)\b",
        quote,
        re.IGNORECASE,
    ):
        if re.search(r"keine\s+(?:datierenden\s+)?funde|fundfrei|ziegel[^.]{0,40}nicht\s+beobachtet", quote, re.IGNORECASE):
            rec["funde_norm"] = "-"
        if re.search(r"ohne\s+(?:archäologischen\s+)?befund|keine\s+befunde|befundfrei|mauerreste[^.]{0,40}nicht\s+beobachtet|straße[^.]{0,40}nicht\s+belegt", quote, re.IGNORECASE):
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

    # 4. Terra Sigillata potter vs. Roman emperor guard (e.g. "Art des Severus" in La Graufesenque != Emperor Septimius Severus)
    for potter in ("Severus", "Germanicus", "Vitalis"):
        if re.search(rf"\b(?:Art\s+des|Töpfer|Stil\s+des|\()\s*{potter}\b", source_text, re.IGNORECASE):
            for col in ("datierung_roh", "datierung_norm"):
                val = str(rec.get(col, "") or "")
                if re.search(rf"\b{potter}\b", val, re.IGNORECASE):
                    cleaned_d = re.sub(rf",?\s*\b{potter}\b(?:\s*\(SKOS\))?", "", val, flags=re.IGNORECASE).strip(" ,;")
                    rec[col] = cleaned_d or "-"

    return rec


def _build_bjb_system_prompt(year: int, vocab_instruction: str, extra_fewshots: str = "") -> str:
    prompt_common = vocab_instruction + """

Du bist ein hochspezialisierter Experte für die archäologische Datenerfassung der "Bonner Jahrbücher". Deine Aufgabe ist die präzise Extraktion von Fundstellen und den darunter erfolgten Maßnahmen in ein strukturiertes JSON-Format.

### KERN-AUFGABEN & STRIKTE KLASSENTRENNUNG:
1. **ort** & **kreis**: Geografische Lage (Städte, Gemeinden, Kreise, Ortsteile, z. B. 'Jülich', 'Brühl', 'Haaren').
   - **PFLICHTFELD**: JEDE Maßnahme MUSS einen gültigen Fundort (`ort`) haben! Übernimm bei nummerierten Unter-Maßnahmen (`1.`, `2.`, `3.`) immer den Ort und Kreis aus der übergeordneten Ortsüberschrift. Verwende NIEMALS Personalpronomen, Präpositionen, Töpfereien (Rheinzabern, La Graufesenque, Trier) oder Vergleichsorte als Fundort!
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
    description = "AI-assisted extraction of archaeological field reports with report segmentation, evidence grounding, and SKOS normalization."

    def __init__(
        self,
        model_name: str = DEFAULT_GEMINI_MODEL,
        escalate_model: str = "gemini-2.5-pro",
        enable_escalation: bool = True,
        max_concurrency: int = 4,
        use_embeddings: bool = False,
        vocab: SkosVocabulary | None = None,
    ) -> None:
        self.model_name = model_name
        self.escalate_model = escalate_model
        self.enable_escalation = enable_escalation
        self.max_concurrency = max(1, max_concurrency)
        self.use_embeddings = use_embeddings
        self.vocab = vocab or SkosVocabulary.load(use_embeddings=use_embeddings)

    def _get_client(self) -> Any:
        from google import genai

        api_key = get_google_api_key()
        return genai.Client(api_key=api_key) if api_key else genai.Client()

    def _call_gemini(self, client: Any, text_chunk: str, system_prompt: str, *, model_override: str | None = None) -> dict[str, Any]:
        target_model = model_override or self.model_name
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=target_model,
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
                    time.sleep(4 * (attempt + 1))
                    continue
                print(f"⚠️ Gemini extraction error ({target_model}): {exc}")
                return {"eintraege": []}
        return {"eintraege": []}

    def _process_single_unit(self, client: Any, unit: dict[str, str], year: int) -> tuple[list[dict[str, Any]], bool]:
        """Extract one segmented report with Flash, escalating to Pro if low-confidence or ungrounded."""
        chunk = unit["text"]
        if unit["ort_hint"]:
            chunk = f"[KONTEXT-HEADER: Ort={unit['ort_hint']}, Kreis={unit['kreis_hint']}]\n{chunk}"

        vocab_instruction = self.vocab.build_prompt_instruction(context_text=chunk, top_k_per_cat=45)
        sys_prompt = _build_bjb_system_prompt(year, vocab_instruction)

        def _parse_and_verify(data: dict[str, Any], model_used: str, escalated: bool) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            for item in data.get("eintraege", []) or []:
                if (not item.get("ort") or item.get("ort") == "-") and unit["ort_hint"]:
                    item["ort"] = unit["ort_hint"]
                if (not item.get("kreis") or item.get("kreis") == "-") and unit["kreis_hint"]:
                    item["kreis"] = unit["kreis_hint"]
                item["massnahme_art"] = normalize_massnahme_art(
                    str(item.get("massnahme_art", "") or ""),
                    str(item.get("evidence_quote", "") or unit["text"][:300]),
                )
                item["is_literature_reference"] = (item["massnahme_art"] == "Literaturverweis")
                verified = verify_evidence_grounding(item, unit["text"])
                processed = self.vocab.postprocess_record(verified)
                processed["model_used"] = model_used
                if escalated:
                    processed["escalated_to_pro"] = True
                out.append(processed)
            return out

        data = self._call_gemini(client, chunk, sys_prompt, model_override=self.model_name)
        records = _parse_and_verify(data, self.model_name, escalated=False)

        needs_escalation = self.enable_escalation and self.escalate_model != self.model_name and (
            (len(records) == 0 and len(unit["text"]) >= 250)
            or any(r.get("confidence") == "low" or not r.get("evidence_grounded", True) for r in records)
        )
        if needs_escalation:
            pro_data = self._call_gemini(client, chunk, sys_prompt, model_override=self.escalate_model)
            pro_records = _parse_and_verify(pro_data, self.escalate_model, escalated=True)
            if pro_records:
                return pro_records, True
        return records, False

    async def _extract_units_async(self, client: Any, units: list[dict[str, str]], year: int) -> tuple[list[dict[str, Any]], int]:
        sem = asyncio.Semaphore(self.max_concurrency)
        loop = asyncio.get_running_loop()

        with ThreadPoolExecutor(max_workers=self.max_concurrency) as pool:
            async def _run_one(u: dict[str, str]) -> tuple[list[dict[str, Any]], bool]:
                async with sem:
                    return await loop.run_in_executor(pool, self._process_single_unit, client, u, year)

            results = await asyncio.gather(*(_run_one(u) for u in units))

        all_recs: list[dict[str, Any]] = []
        escalations = 0
        last_ort, last_kreis = "", "-"
        for recs, esc in results:
            for r in recs:
                ort_now = str(r.get("ort", "") or "").strip()
                if ort_now and ort_now.lower() not in INVALID_ORTS and len(ort_now) > 1:
                    last_ort = ort_now
                    if r.get("kreis") and str(r.get("kreis")).strip() not in ("", "-"):
                        last_kreis = str(r.get("kreis")).strip()
                elif last_ort:
                    r["ort"] = last_ort
                    if not r.get("kreis") or str(r.get("kreis")).strip() in ("", "-"):
                        r["kreis"] = last_kreis
                all_recs.append(r)
            if esc:
                escalations += 1
        return all_recs, escalations

    def extract_from_text(
        self,
        full_text: str,
        *,
        year: int = 1984,
        segment_reports: bool = True,
        sleep_seconds: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Run parallel segmented, evidence-grounded BJB extraction with automatic Flash->Pro escalation."""
        client = self._get_client()
        units = segment_bjb_reports(full_text) if segment_reports else [{"ort_hint": "", "kreis_hint": "", "text": full_text}]
        all_records, _ = asyncio.run(self._extract_units_async(client, units, year))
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
        epoch: str = "all",
        include_cross_mentions: bool = False,
        sleep_seconds: float = 1.0,
        **kwargs: Any,
    ) -> ExtractionResult:
        path = Path(pdf_path)
        if year is None:
            m_year = re.search(r"\b(19\d{2}|20\d{2})\b", path.name)
            year = int(m_year.group(1)) if m_year else 2006

        effective_layout = "1col" if (layout == "auto" and year < 1990) else layout
        epoch_info: dict[str, Any] | None = None

        if epoch.lower() == "roman" and start_page == 1 and end_page is None:
            epoch_info = detect_roman_section(path, include_cross_mentions=include_cross_mentions)
            if epoch_info["start_page"] is not None:
                start_page = epoch_info["start_page"]
                end_page = epoch_info["end_page"]
                print(
                    f"🎯 Römische Zeit erkannt ({epoch_info['mode']}): "
                    f"PDF S. {start_page}–{end_page} ({epoch_info['roman_pages_count']}/{epoch_info['total_pages']} S., "
                    f"-{epoch_info['saved_pct']}% gespart)"
                )

        pages = extract_pdf_pages(path, start_page=start_page, end_page=end_page, force_layout=effective_layout)

        raw_chunks = [f"--- SEITE {p.book_page} ---\n{p.text}" for p in pages if p.text.strip()]
        full_raw_text = "\n\n".join(raw_chunks)
        if epoch.lower() == "roman" and (epoch_info is None or epoch_info["mode"] == "chapter"):
            full_raw_text = trim_text_to_roman_section(full_raw_text)

        units = segment_bjb_reports(full_raw_text)
        if epoch.lower() == "roman" and epoch_info and epoch_info["mode"] == "alphabetical_filter":
            units = [u for u in units if is_roman_segment(u["text"])]

        client = self._get_client()
        t0 = time.perf_counter()
        all_records, escalations = asyncio.run(self._extract_units_async(client, units, year))
        elapsed = round(time.perf_counter() - t0, 2)

        filtered = [
            r for r in all_records
            if str(r.get("ort", "")).strip().lower() not in INVALID_ORTS and len(str(r.get("ort", "")).strip()) > 1
        ]

        return ExtractionResult(
            profile=self.name,
            source_pdf=path,
            records=filtered,
            raw_text=clean_ocr_text(full_raw_text),
            metadata={
                "year": year,
                "epoch": epoch,
                "epoch_slice": epoch_info,
                "pages_processed": len(pages),
                "segments": len(units),
                "model": self.model_name,
                "escalate_model": self.escalate_model,
                "escalations_to_pro": escalations,
                "elapsed_seconds": elapsed,
            },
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
