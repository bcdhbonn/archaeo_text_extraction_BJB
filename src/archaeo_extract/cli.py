"""Unified command-line interface for ArchaeoExtract."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import DEFAULT_GEMINI_MODEL, ensure_utf8_stdout, find_pdf, get_project_root
from .editor_builder import build_standalone_editor
from .eval_harness import evaluate_predictions, learn_fewshots_from_project
from .extractors import get_extractor, list_profiles
from .gis import export_cidoc_crm_jsonld, export_geojson, georeference_record
from .pdf_reader import extract_pdf_pages
from .profiles import load_all_profiles
from .skos import build_vocab_json


def _cmd_profiles(_args: argparse.Namespace) -> int:
    print("Verfügbare Extraktions-Profile (profiles/*.json):")
    json_profiles = load_all_profiles()
    if json_profiles:
        for pid, p in json_profiles.items():
            print(f"  - {pid:<8} | {p.get('label', pid)}: {p.get('description', '')}")
    else:
        for p in list_profiles():
            print(f"  - {p['name']:<8} | {p['label']}: {p['description']}")
    return 0


def _cmd_georef(args: argparse.Namespace) -> int:
    import json
    import pandas as pd

    inp = Path(args.input)
    if not inp.is_file():
        print(f"❌ Eingabedatei nicht gefunden: {inp}")
        return 1

    if inp.suffix.lower() == ".json":
        records = json.loads(inp.read_text(encoding="utf-8"))
    else:
        records = pd.read_csv(inp, sep=";").fillna("").to_dict(orient="records")

    enriched = [georeference_record(r, profile=args.profile) for r in records]
    located = sum(1 for r in enriched if r.get("lat") is not None)
    print(f"🗺️ Georeferenzierung ({args.profile}): {located}/{len(enriched)} Einträge verortet.")

    geojson_out = Path(args.geojson) if args.geojson else inp.with_suffix(".geojson")
    export_geojson(enriched, geojson_out, name=inp.stem)
    print(f"   • GeoJSON: {geojson_out}")

    if args.jsonld:
        jsonld_out = Path(args.jsonld)
        export_cidoc_crm_jsonld(enriched, jsonld_out, profile=args.profile)
        print(f"   • CIDOC-CRM JSON-LD: {jsonld_out}")
    return 0


def _cmd_extract(args: argparse.Namespace) -> int:
    pdf_path = find_pdf(args.pdf)
    if not pdf_path:
        print(f"❌ PDF nicht gefunden: {args.pdf}")
        return 1

    kwargs = {}
    if args.profile.lower() == "bjb":
        kwargs["model_name"] = args.model
    extractor = get_extractor(args.profile, **kwargs)

    print(f"🚀 Starte Profil '{extractor.name}' ({extractor.label}) auf {pdf_path.name}...")
    extract_kwargs = {}
    if args.profile.lower() == "bjb" and args.layout:
        extract_kwargs["layout"] = args.layout
    if args.profile.lower() == "bjb" and args.year is not None:
        extract_kwargs["year"] = args.year
    if args.profile.lower() == "cva" and args.hybrid:
        extract_kwargs["hybrid_ai_fallback"] = True
        extract_kwargs["model_name"] = args.model

    result = extractor.extract(
        pdf_path,
        start_page=args.start,
        end_page=args.end,
        **extract_kwargs,
    )
    out_dir = Path(args.out_dir) if args.out_dir else get_project_root()
    outputs = extractor.save_outputs(result, out_dir)
    print(f"✅ Fertig: {len(result.records)} Einträge extrahiert.")
    for label, path in outputs.items():
        print(f"   • {label}: {path}")
    return 0


def _cmd_read_pdf(args: argparse.Namespace) -> int:
    pdf_path = find_pdf(args.pdf)
    if not pdf_path:
        print(f"❌ PDF nicht gefunden: {args.pdf}")
        return 1

    pages = extract_pdf_pages(pdf_path, start_page=args.start, end_page=args.end, force_layout=args.layout)
    full_text = "\n\n".join(f"--- SEITE {p.book_page} ---\n\n{p.text}" for p in pages)
    out_path = Path(args.out) if args.out else (get_project_root() / f"LVR_{pdf_path.stem}_extracted.txt")
    out_path.write_text(full_text, encoding="utf-8")
    print(f"✅ {len(pages)} Seiten extrahiert ({len(full_text.split())} Wörter) -> {out_path}")
    return 0


def _cmd_build_vocab(args: argparse.Namespace) -> int:
    data = build_vocab_json(args.ttl, args.out)
    print("✅ SKOS vocabularies.json aktualisiert:")
    for cat in ("Datierung", "Befund", "Fund"):
        print(f"   • {cat}: {len(data.get(cat, []))} Konzepte")
    return 0


def _cmd_build_editor(_args: argparse.Namespace) -> int:
    editor_path = build_standalone_editor()
    print(f"✅ Standalone Annotation Editor erstellt: {editor_path}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    import json

    gold_path = Path(args.gold) if args.gold else (get_project_root() / "tests" / "gold_eval.json")
    gold = json.loads(gold_path.read_text(encoding="utf-8"))

    pred_path = Path(args.pred) if args.pred else (get_project_root() / "cva_test_extracted.json")
    if not pred_path.is_file():
        print(f"❌ Vorhersagedatei nicht gefunden: {pred_path}")
        return 1
    preds = json.loads(pred_path.read_text(encoding="utf-8"))

    metrics = evaluate_predictions(
        gold.get("cva", []),
        preds,
        fields=("gattung", "tafel", "gefaessform", "datierung_stufe"),
        key_field="inv_nr",
    )
    print(f"📊 Gold-Standard Evaluation ({pred_path.name} vs. {gold_path.name}):")
    for field, m in metrics.items():
        if field == "__macro_f1__":
            continue
        print(f"   • {field:<16} | P={m['precision']:.2f}  R={m['recall']:.2f}  F1={m['f1']:.2f}  (TP={m['tp']}, FP={m['fp']}, FN={m['fn']})")
    print(f"   ➤ Macro-F1: {metrics['__macro_f1__']['f1']:.2f}")
    return 0


def _cmd_learn(args: argparse.Namespace) -> int:
    out_path, count = learn_fewshots_from_project(args.project, profile_id=args.profile)
    print(f"🧠 Active Learning: {count} verifizierte Beispiele in {out_path} gespeichert!")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archaeo-extract",
        description="Konsolidierte Archäologie-Extraktions-Pipeline (BJB & CVA) + Standalone-Editor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prof = sub.add_parser("profiles", help="Verfügbare Extraktions-Profile auflisten")
    p_prof.set_defaults(func=_cmd_profiles)

    p_ext = sub.add_parser("extract", help="PDF mit wählbarem Profil (bjb | cva) extrahieren")
    p_ext.add_argument("pdf", help="Pfad oder Dateiname der PDF-Datei")
    p_ext.add_argument("--profile", "-p", default="bjb", choices=["bjb", "cva"], help="Extraktionsprofil (Standard: bjb)")
    p_ext.add_argument("--start", type=int, default=1, help="Startseite (PDF- oder Buchseite)")
    p_ext.add_argument("--end", type=int, default=None, help="Endseite")
    p_ext.add_argument("--layout", default="auto", choices=["auto", "1col", "2col"], help="Spaltenlayout (nur BJB)")
    p_ext.add_argument("--year", type=int, default=None, help="Erscheinungsjahr überschreiben (nur BJB)")
    p_ext.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help=f"Gemini-Modell (Standard: {DEFAULT_GEMINI_MODEL})")
    p_ext.add_argument("--hybrid", action="store_true", help="CVA Hybrid-Modus: Gemini füllt fehlende Regex-Felder nach")
    p_ext.add_argument("--out-dir", default=None, help="Ausgabeverzeichnis")
    p_ext.set_defaults(func=_cmd_extract)

    p_read = sub.add_parser("read-pdf", help="Nur bereinigten Text aus PDF extrahieren")
    p_read.add_argument("pdf", help="Pfad oder Dateiname der PDF-Datei")
    p_read.add_argument("--start", type=int, default=1, help="Startseite")
    p_read.add_argument("--end", type=int, default=None, help="Endseite")
    p_read.add_argument("--layout", default="auto", choices=["auto", "1col", "2col"])
    p_read.add_argument("--out", default=None, help="Zieldatei (.txt)")
    p_read.set_defaults(func=_cmd_read_pdf)

    p_voc = sub.add_parser("build-vocab", help="vocabularies.json aus SKOS-Turtle (.ttl) neu erzeugen")
    p_voc.add_argument("--ttl", default=None, help="Pfad zur .ttl-Datei")
    p_voc.add_argument("--out", default=None, help="Zielpfad für vocabularies.json")
    p_voc.set_defaults(func=_cmd_build_vocab)

    p_ed = sub.add_parser("build-editor", help="Standalone annotation_editor.html neu bauen")
    p_ed.set_defaults(func=_cmd_build_editor)

    p_geo = sub.add_parser("georef", help="CSV/JSON im Batch georeferenzieren (GeoJSON & optional CIDOC-CRM JSON-LD)")
    p_geo.add_argument("input", help="Pfad zur extrahierten CSV- oder JSON-Datei")
    p_geo.add_argument("--profile", "-p", default="bjb", choices=["bjb", "cva"], help="Profil (bjb | cva)")
    p_geo.add_argument("--geojson", default=None, help="Zielpfad für GeoJSON")
    p_geo.add_argument("--jsonld", default=None, help="Optionaler Zielpfad für CIDOC-CRM JSON-LD")
    p_geo.set_defaults(func=_cmd_georef)

    p_eval = sub.add_parser("eval", help="Precision / Recall / F1 gegen Gold-Standard-Referenz messen")
    p_eval.add_argument("--gold", default=None, help="Pfad zur Gold-Standard-JSON (Standard: tests/gold_eval.json)")
    p_eval.add_argument("--pred", default=None, help="Pfad zur Extraktions-JSON (Standard: cva_test_extracted.json)")
    p_eval.set_defaults(func=_cmd_eval)

    p_learn = sub.add_parser("learn", help="Active Learning: verifizierte Zeilen aus .archaeo.json als Few-Shot-Beispiele ins Profil übernehmen")
    p_learn.add_argument("project", help="Pfad zur .archaeo.json Projektdatei")
    p_learn.add_argument("--profile", "-p", default=None, help="Zielprofil (Standard: aus Projektdatei)")
    p_learn.set_defaults(func=_cmd_learn)

    return parser


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
