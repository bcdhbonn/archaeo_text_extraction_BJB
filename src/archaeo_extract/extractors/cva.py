"""CVA (Corpus Vasorum Antiquorum) structured catalog extraction profile."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import fitz
import pandas as pd

from ..config import DEFAULT_GEMINI_MODEL, get_google_api_key
from ..pdf_reader import extract_two_column_blocks
from .base import BaseExtractor, ExtractionResult

CVA_GAPFILL_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "inv_nr": {"type": "STRING"},
        "herkunft_fundort": {"type": "STRING"},
        "masse": {"type": "STRING"},
        "erhaltung": {"type": "STRING"},
        "ton_firnis": {"type": "STRING"},
        "dekor": {"type": "STRING"},
        "datierung_stufe": {"type": "STRING"},
        "datierung_jahre": {"type": "STRING"},
    },
}

_CVA_CORE_FIELDS = ("inv_nr", "masse", "erhaltung", "ton_firnis", "dekor", "datierung_stufe")


def _fill_cva_gaps_with_gemini(
    parsed: dict[str, Any],
    raw_text: str,
    client: Any,
    model_name: str = DEFAULT_GEMINI_MODEL,
) -> dict[str, Any]:
    """Use Gemini with strict schema ONLY to fill fields left empty by the fast regex parser."""
    missing = [f for f in _CVA_CORE_FIELDS if not str(parsed.get(f, "")).strip()]
    if not missing or client is None:
        return parsed

    prompt = (
        "Du bist ein klassischer Archäologe (Corpus Vasorum Antiquorum). "
        f"Extrahiere NUR die fehlenden Felder ({', '.join(missing)}) aus diesem Katalogeintrag. "
        "Wenn ein Feld im Text wirklich nicht vorkommt, gib einen leeren String \"\" zurück.\n\n"
        f"Eintrag ({parsed.get('tafel', '')} Nr. {parsed.get('katalognr', '')} – {parsed.get('gefaessform', '')}):\n{raw_text}"
    )
    try:
        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "temperature": 0.0,
                "response_mime_type": "application/json",
                "response_schema": CVA_GAPFILL_SCHEMA,
            },
        )
        filled = json.loads(resp.text)
        updated = dict(parsed)
        changed = False
        for field in missing:
            val = str(filled.get(field, "") or "").strip()
            if val:
                updated[field] = val
                changed = True
        if changed:
            updated["ai_gap_filled"] = True
        return updated
    except Exception as exc:
        print(f"⚠️ CVA KI-Gap-Fill fehlgeschlagen ({parsed.get('katalognr')}): {exc}")
        return parsed

CVA_GATTUNGEN: set[str] = {
    "ARGIVISCH", "ATTISCH", "BÖOTISCH", "PROTOKORINTHISCH", "KORINTHISCH",
    "KRETISCH", "KYKLADISCH", "LAKONISCH", "OSTGRIECHISCH", "EUBÖISCH",
    "CHALKIDISCH", "ETRUSKISCH", "APULISCH", "KAMPANISCH", "LUKANISCH", "PAESTANISCH",
}

_ITEM_HEADER_RE = re.compile(
    r"^([0-9]+(?:\s*[–-]\s*[0-9]+)?)\.\s*(?:(Beilage\s+[0-9]+,\s*[0-9]+)\.\s*)?([A-ZÄÖÜ][^\n]+)$"
)

_RUNNING_HEADER_RE = re.compile(r"(?:^|\n)\s*(?:\d+\s+Tafel\s+\d+|Tafel\s+\d+\s+\d+)\s*(?=\n|$)", re.IGNORECASE)

_PHASE_TOKEN = r"(?:SubPG|SubG|SPG|FG|MG|SG|LG|PG|EG)(?:\s+[IVX]+(?:\s*[–-]\s*[IVX]+)?)?"
_DATING_PHASE_RE = re.compile(
    rf"\b({_PHASE_TOKEN}(?:\s*[–-]\s*(?:{_PHASE_TOKEN}|[IVX]+))?)\s*\(([0-9]{{3,4}}\s*[–-]\s*[0-9]{{3,4}})\)"
)
_DATING_PHASE_ONLY_RE = re.compile(
    rf"\b({_PHASE_TOKEN}(?:\s*[–-]\s*(?:{_PHASE_TOKEN}|[IVX]+))?)\b"
)


def _clean_cva_text(raw: str) -> str:
    """Remove running column headers and rejoin spaced hyphenations like 'un - terhalb'."""
    text = _RUNNING_HEADER_RE.sub("\n", raw)
    text = re.sub(r"\b\d{1,3}\s+Tafel\s+\d+\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"([a-zäöüß])\s+-\s+([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"([a-zäöüß])-\s*\n\s*([a-zäöüß])", r"\1\2", text)
    return text.strip()


def finalize_cva_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Parse structured CVA metadata fields from the raw text blocks of a catalog entry."""
    full_text = _clean_cva_text("\n".join(entry["content_blocks"]))
    flat_text = " ".join(full_text.split())

    # 1. Inventarnummer (incl. optional letter suffix like '2148 a') & Herkunft / Fundort
    inv_nr = ""
    herkunft = ""
    m_inv = re.search(
        r"(?:^|\n)\s*([0-9]+(?:\.[0-9]+)?(?:\s+[a-z])?)\.\s*(Aus\s+[^\.\n]+(?:\.|\n)|[^\.\n]+(?:\.|\n))",
        full_text,
    )
    if m_inv:
        inv_nr = m_inv.group(1).strip()
        herkunft_cand = m_inv.group(2).strip().rstrip(".")
        if any(kw in herkunft_cand.lower() for kw in ("aus ", "athen", "argos", "tiryns", "kunsthandel", "dipylon", "heraion", "ehemals")):
            herkunft = herkunft_cand
    else:
        m_alt = re.search(r"\bInv\.?\s*(?:Nr\.)?\s*([0-9]+(?:\.[0-9]+)?(?:\s+[a-z])?)", full_text)
        if m_alt:
            inv_nr = m_alt.group(1).strip()

    if not herkunft:
        m_h = re.search(r"(?:^|\n)\s*(Aus\s+[^\.\n]+(?:\.|\n))", full_text)
        if m_h:
            herkunft = m_h.group(1).strip().rstrip(".")

    # 2. Maße (multi-line safe; does not stop at abbreviation 'rek.' or 'ca.')
    masse = ""
    m_masse = re.search(
        r"((?:H(?:\s+mit\s+Deckel)?|L|B|D|W|Dm|DmF|DmK|DmM|rek\.\s*Dm|Wst|Volumen)\s+[0-9]+(?:,[0-9]+)?\s*cm(?:(?:\brek\.|\bca\.|[^.])*?))\.(?=\s+[A-ZÄÖÜ]|\s*$)",
        flat_text,
    )
    if m_masse:
        masse = re.sub(r"\s*[\uFFFD\u2022•–-]\s*(?=(?:H|L|B|D|W|Dm|rek\.|Wst|Volumen)\b)", " • ", m_masse.group(1).strip())
        masse = re.sub(r"\s*[\uFFFD\u2022•]\s*", " • ", masse).strip(" .–-")

    # 3. Ton & Firnis
    ton_firnis = ""
    m_ton = re.search(
        r"((?:Sehr\s+grober|Grober|Mittelfeiner|Feiner|[A-ZÄÖÜ][a-zäöüß]+(?:gelber|brauner|roter|beiger|grauer))\s+[^.]+?Ton[^.]*?\.[^.]+?Firnis[^.]*?\.)",
        flat_text,
        re.IGNORECASE,
    )
    if m_ton:
        ton_firnis = m_ton.group(1).strip()
    else:
        m_ton_alt = re.search(r"([^.]+?\bTon\b[^.]*?\.[^.]+?\bFirnis\b[^.]*?\.)", flat_text, re.IGNORECASE)
        if m_ton_alt:
            ton_firnis = m_ton_alt.group(1).strip()

    # 4. Erhaltung (full sentence with word boundaries so 'Bruchrand' doesn't false-match 'Bruch')
    erhaltung = ""
    sentences = re.split(r"(?<=[.!?])\s+", flat_text)
    erh_kw = re.compile(
        r"\b(verrieben|bestoßen|bestoen|versintert|verschmutzt|ergänzt|Platzrisse|gebrochen|geklebt|abgeplatzt|erhalten|Bruch)\b",
        re.IGNORECASE,
    )
    for sent in sentences:
        if erh_kw.search(sent) and not sent.startswith(("AS:", "IS:", "US:", "OS:")):
            erhaltung = sent.strip()
            break

    # 5. Datierung (full style phase incl. Roman numerals/spans + absolute years)
    datierung_stufe = ""
    datierung_jahre = ""
    m_dat = _DATING_PHASE_RE.search(flat_text)
    if m_dat:
        datierung_stufe = re.sub(r"\s*([–-])\s*", "–", m_dat.group(1).strip())
        datierung_jahre = m_dat.group(2).strip().replace(" ", "") + " v. Chr."
    else:
        m_dat_alt = _DATING_PHASE_ONLY_RE.search(flat_text)
        if m_dat_alt:
            datierung_stufe = re.sub(r"\s*([–-])\s*", "–", m_dat_alt.group(1).strip())
        m_years = re.search(r"\(([0-9]{3,4}\s*[–-]\s*[0-9]{3,4})\)", flat_text)
        if m_years:
            datierung_jahre = m_years.group(1).strip().replace(" ", "") + " v. Chr."

    # 6. Dekor (AS / IS / Deckel)
    dekor_parts: list[str] = []
    stop_pat = r"(?=(?:\bIS:|\bUS:|\bOS:|\b(?:SubPG|SubG|SPG|FG|MG|SG|LG|PG|EG)\b|\n\n|$))"
    if "AS:" in flat_text:
        m_as = re.search(rf"AS:\s*(.*?){stop_pat}", flat_text)
        if m_as:
            dekor_parts.append("AS: " + m_as.group(1).strip().rstrip("–• "))
    if "IS:" in flat_text:
        m_is = re.search(r"IS:\s*(.*?)(?=(?:\bUS:|\bOS:|\bDeckel:|\b(?:SubPG|SubG|SPG|FG|MG|SG|LG|PG|EG)\b|$))", flat_text)
        if m_is:
            dekor_parts.append("IS: " + m_is.group(1).strip().rstrip("–• "))
    if "Deckel:" in flat_text:
        m_dk = re.search(r"Deckel:\s*(.*?)(?=(?:\b(?:SubPG|SubG|SPG|FG|MG|SG|LG|PG|EG)\b|$))", flat_text)
        if m_dk:
            dekor_parts.append("Deckel: " + m_dk.group(1).strip().rstrip("–• "))

    return {
        "seitenzahl": entry["seitenzahl"],
        "gattung": entry["gattung"],
        "tafel": entry["tafel"],
        "katalognr": entry["katalognr"],
        "beilage": entry["beilage"],
        "gefaessform": entry["gefaessform"],
        "inv_nr": inv_nr,
        "herkunft_fundort": herkunft,
        "masse": masse,
        "erhaltung": erhaltung,
        "ton_firnis": ton_firnis,
        "dekor": " | ".join(dekor_parts),
        "datierung_stufe": datierung_stufe,
        "datierung_jahre": datierung_jahre,
        "text_auszug": flat_text[:280] + ("..." if len(flat_text) > 280 else ""),
    }


class CvaExtractor(BaseExtractor):
    name = "cva"
    label = "Corpus Vasorum Antiquorum (CVA)"
    description = "Regelbasierter Zweispalt-Katalogparser für CVA-Bände (Vasen, Tafeln, Inventarnummern, Maße, Stilstufen)."

    def extract(
        self,
        pdf_path: str | Path,
        start_page: int = 17,
        end_page: int | None = 25,
        *,
        hybrid_ai_fallback: bool = False,
        model_name: str = DEFAULT_GEMINI_MODEL,
        **kwargs: Any,
    ) -> ExtractionResult:
        path = Path(pdf_path)
        if not path.is_file():
            raise FileNotFoundError(f"PDF nicht gefunden: {path}")

        current_gattung = ""
        current_tafel = ""
        page_blocks: list[tuple[int, str]] = []
        raw_page_texts: list[str] = []

        with fitz.open(path) as doc:
            total_pages = len(doc)
            real_end = min(end_page, total_pages) if end_page is not None else total_pages
            for p_no in range(max(1, start_page), real_end + 1):
                blist = extract_two_column_blocks(doc[p_no - 1])
                cleaned_blist = [_clean_cva_text(b) for b in blist]
                cleaned_blist = [b for b in cleaned_blist if b]
                raw_page_texts.append(f"--- SEITE {p_no} ---\n" + "\n\n".join(cleaned_blist))
                for b in cleaned_blist:
                    page_blocks.append((p_no, b))

        entries: list[dict[str, Any]] = []
        raw_entry_texts: list[str] = []
        current_entry: dict[str, Any] | None = None

        for p_no, block in page_blocks:
            lines = [line.strip() for line in block.split("\n") if line.strip()]
            if not lines:
                continue

            first_line = lines[0]

            if first_line.upper() in CVA_GATTUNGEN:
                current_gattung = first_line.capitalize()
                lines = lines[1:]
                if not lines:
                    continue
                first_line = lines[0]

            if re.match(r"^TAFEL\s+\d+$", first_line, re.IGNORECASE):
                current_tafel = first_line.upper()
                lines = lines[1:]
                if not lines:
                    continue
                first_line = lines[0]

            m = _ITEM_HEADER_RE.match(first_line)
            if m and not re.search(r"\b(Jh|Dynastie|Jahrhundert)\b", first_line):
                title_text = m.group(3).strip()
                num_cand = m.group(1).replace(" ", "")
                beilage = m.group(2) or ""

                is_provenance_line = bool(
                    re.match(r"^(Aus\s+|Ehemals\s+|Inv\.?\s*|Bonn\b|Athen\b|Argos\b|Gefund\w+|Erworb\w+)", title_text, re.IGNORECASE)
                )
                is_inv_number = False
                try:
                    base_num = int(num_cand.split("–")[0].split("-")[0])
                    if base_num > 60 and not beilage:
                        is_inv_number = True
                except ValueError:
                    pass

                if is_provenance_line or is_inv_number:
                    if current_entry:
                        current_entry["content_blocks"].extend(lines)
                    continue

                if current_entry:
                    raw_entry_texts.append(_clean_cva_text("\n".join(current_entry["content_blocks"])))
                    entries.append(finalize_cva_entry(current_entry))

                current_entry = {
                    "seitenzahl": p_no,
                    "gattung": current_gattung or "Unbekannt",
                    "tafel": current_tafel or "TAFEL 1",
                    "katalognr": num_cand,
                    "beilage": beilage,
                    "gefaessform": title_text,
                    "content_blocks": lines[1:],
                }
            elif current_entry:
                current_entry["content_blocks"].extend(lines)

        if current_entry:
            raw_entry_texts.append(_clean_cva_text("\n".join(current_entry["content_blocks"])))
            entries.append(finalize_cva_entry(current_entry))

        gap_filled_count = 0
        if hybrid_ai_fallback:
            from google import genai

            api_key = get_google_api_key()
            client = genai.Client(api_key=api_key) if api_key else genai.Client()
            for idx, rec in enumerate(entries):
                updated = _fill_cva_gaps_with_gemini(rec, raw_entry_texts[idx], client, model_name=model_name)
                if updated.get("ai_gap_filled"):
                    gap_filled_count += 1
                entries[idx] = updated

        return ExtractionResult(
            profile=self.name,
            source_pdf=path,
            records=entries,
            raw_text="\n\n".join(raw_page_texts),
            metadata={
                "start_page": start_page,
                "end_page": end_page,
                "entries_count": len(entries),
                "hybrid_ai_fallback": hybrid_ai_fallback,
                "ai_gap_filled_count": gap_filled_count,
            },
        )

    def save_outputs(self, result: ExtractionResult, out_dir: str | Path) -> dict[str, Path]:
        out_path = Path(out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        stem = result.source_pdf.stem

        json_file = out_path / f"cva_{stem}_extracted.json"
        json_file.write_text(json.dumps(result.records, indent=2, ensure_ascii=False), encoding="utf-8")

        csv_file = out_path / f"cva_{stem}_extracted.csv"
        pd.DataFrame(result.records).to_csv(csv_file, index=False, encoding="utf-8-sig")

        txt_file = out_path / f"cva_{stem}_raw_text.txt"
        txt_file.write_text(result.raw_text, encoding="utf-8")

        return {"json": json_file, "csv": csv_file, "raw_text": txt_file}
