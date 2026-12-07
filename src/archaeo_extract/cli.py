"""Unified command-line interface for ArchaeoExtract."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import DEFAULT_GEMINI_MODEL, ensure_utf8_stdout, find_pdf, get_project_root
from .editor_builder import build_standalone_editor
from .embeddings import HybridSkosLinker, build_skos_embeddings
from .eval_harness import evaluate_predictions, learn_fewshots_from_project
from .extractors import get_extractor, list_profiles
from .gis import export_cidoc_crm_jsonld, export_geojson, georeference_record
from .knowledge_graph import ArchaeoKnowledgeGraph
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


def _cmd_scan_roman(args: argparse.Namespace) -> int:
    from .epoch_slicer import detect_roman_section

    target = Path(args.path)
    pdfs = sorted(target.rglob("*.pdf")) if target.is_dir() else [find_pdf(args.path)]
    pdfs = [p for p in pdfs if p and p.is_file()]
    if not pdfs:
        print(f"❌ Keine PDFs gefunden unter: {args.path}")
        return 1

    tot_p, tot_r = 0, 0
    for p in pdfs:
        r = detect_roman_section(p, include_cross_mentions=args.include_cross_mentions)
        tot_p += r["total_pages"]
        tot_r += r["roman_pages_count"]
        rng = f"p.{r['start_page']:3d}-{r['end_page']:3d}" if r["start_page"] else "NONE"
        print(f"{p.name:16s} | {r['mode']:19s} | {rng:11s} ({r['roman_pages_count']:3d}/{r['total_pages']:3d} S., -{r['saved_pct']:4.1f}%) | {r['start_marker'][:28]} -> {r['end_marker'][:24]}")
    saved = round(100.0 * (1.0 - tot_r / max(tot_p, 1)), 1)
    print(f"\n📊 Gesamt: {len(pdfs)} PDFs | {tot_r}/{tot_p} römische Seiten (-{saved}% gespart)")
    return 0


def _cmd_extract(args: argparse.Namespace) -> int:
    raw_target = Path(args.pdf)
    if raw_target.is_dir():
        pdf_list = sorted(raw_target.rglob("*.pdf"))
    else:
        pdf_path = find_pdf(args.pdf)
        pdf_list = [pdf_path] if pdf_path else []
    if not pdf_list:
        print(f"❌ PDF/Ordner nicht gefunden: {args.pdf}")
        return 1

    kwargs = {}
    if args.profile.lower() == "bjb":
        kwargs["model_name"] = args.model
    extractor = get_extractor(args.profile, **kwargs)
    out_dir = Path(args.out_dir) if args.out_dir else get_project_root()

    for pdf_path in pdf_list:
        print(f"🚀 Starte Profil '{extractor.name}' ({extractor.label}) auf {pdf_path.name}...")
        extract_kwargs = {}
        if args.profile.lower() == "bjb":
            if args.layout:
                extract_kwargs["layout"] = args.layout
            if args.year is not None:
                extract_kwargs["year"] = args.year
            extract_kwargs["epoch"] = args.epoch
            extract_kwargs["include_cross_mentions"] = args.include_cross_mentions
        if args.profile.lower() == "cva" and args.hybrid:
            extract_kwargs["hybrid_ai_fallback"] = True
            extract_kwargs["model_name"] = args.model

        result = extractor.extract(
            pdf_path,
            start_page=args.start,
            end_page=args.end,
            **extract_kwargs,
        )
        outputs = extractor.save_outputs(result, out_dir)
        print(f"✅ Fertig ({pdf_path.name}): {len(result.records)} Einträge extrahiert.")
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


def _cmd_build_embeddings(args: argparse.Namespace) -> int:
    out = build_skos_embeddings(out_npz_path=args.out)
    print(f"✅ Dense SKOS Embeddings erstellt: {out} ({out.stat().st_size / 1024:.1f} KB)")
    return 0


def _cmd_link_term(args: argparse.Namespace) -> int:
    linker = HybridSkosLinker()
    hits = linker.link(args.term, category=args.category, top_k=args.top_k)
    print(f"🔗 Hybrid SKOS Entity Linking für «{args.term}»:")
    for h in hits:
        print(f"   • {h['term']:<32} [{h['category']:<9}] dense={h['dense_sim']:.3f}  rrf={h['rrf_score']:.4f}")
    return 0


def _cmd_kg_build(args: argparse.Namespace) -> int:
    import json
    import re

    kg = ArchaeoKnowledgeGraph(args.db)
    editor_path = get_project_root() / "annotation_editor.html"
    if editor_path.is_file():
        html = editor_path.read_text(encoding="utf-8")
        m = re.search(r"const EMBEDDED_DOCS = ({.*?});\s*const GAZETTEER_DATA", html, re.DOTALL)
        if m:
            docs = json.loads(m.group(1))
            for doc_key, d in docs.items():
                kg.ingest_records(d.get("table_rows", []), source_doc=doc_key, profile=d.get("profile", "bjb"))
    st = kg.stats()
    kg.close()
    print(f"🗄️ Spatial Knowledge Graph aktualisiert ({args.db or 'archaeo_kg.db'}): {st}")
    return 0


def _cmd_kg_query(args: argparse.Namespace) -> int:
    kg = ArchaeoKnowledgeGraph(args.db)
    res = kg.query_natural_language(args.question, export_geojson_path=args.geojson)
    kg.close()
    print(f"🔎 Frage: {res['question']}")
    print(f"   SQL: {res['sql']}")
    print(f"   Treffer: {res['count']}")
    for r in res["rows"][:15]:
        print(f"   • [{r.get('profile')}] {r.get('ort')} | {r.get('datierung')} | B: {r.get('befunde')} | F: {r.get('funde')}")
    if res.get("geojson"):
        print(f"   🗺️ GeoJSON exportiert: {res['geojson']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archaeo-extract",
        description="Konsolidierte Archäologie-Extraktions-Pipeline (BJB & CVA) + Standalone-Editor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prof = sub.add_parser("profiles", help="Verfügbare Extraktions-Profile auflisten")
    p_prof.set_defaults(func=_cmd_profiles)

    p_ext = sub.add_parser("extract", help="PDF oder Ordner mit wählbarem Profil (bjb | cva) extrahieren")
    p_ext.add_argument("pdf", help="Pfad zu einer PDF-Datei oder einem Ordner mit PDFs")
    p_ext.add_argument("--profile", "-p", default="bjb", choices=["bjb", "cva"], help="Extraktionsprofil (Standard: bjb)")
    p_ext.add_argument("--epoch", default="all", choices=["all", "roman"], help="Epochenfilter für BJB (roman = nur Kapitel Römische Zeit)")
    p_ext.add_argument("--include-cross-mentions", action="store_true", help="Auch römische Beifunde außerhalb des Römer-Kapitels markieren")
    p_ext.add_argument("--start", type=int, default=1, help="Startseite (PDF- oder Buchseite)")
    p_ext.add_argument("--end", type=int, default=None, help="Endseite")
    p_ext.add_argument("--layout", default="auto", choices=["auto", "1col", "2col"], help="Spaltenlayout (nur BJB)")
    p_ext.add_argument("--year", type=int, default=None, help="Erscheinungsjahr überschreiben (nur BJB)")
    p_ext.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help=f"Gemini-Modell (Standard: {DEFAULT_GEMINI_MODEL})")
    p_ext.add_argument("--hybrid", action="store_true", help="CVA Hybrid-Modus: Gemini füllt fehlende Regex-Felder nach")
    p_ext.add_argument("--out-dir", default=None, help="Ausgabeverzeichnis")
    p_ext.set_defaults(func=_cmd_extract)

    p_scan = sub.add_parser("scan-roman", help="Schnellscan (0 API-Kosten): findet das Kapitel 'Römische Zeit' in einem PDF oder Ordner")
    p_scan.add_argument("path", help="Pfad zu einer BJB-PDF oder einem Ordner (z. B. BJB_PDF_1970_2014)")
    p_scan.add_argument("--include-cross-mentions", action="store_true", help="Auch Seiten mit römischen Beifunden zählen")
    p_scan.set_defaults(func=_cmd_scan_roman)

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

    p_emb = sub.add_parser("build-embeddings", help="Dense Embeddings (vocab_embeddings.npz) für alle SKOS-Konzepte erzeugen")
    p_emb.add_argument("--out", default=None, help="Zielpfad (.npz)")
    p_emb.set_defaults(func=_cmd_build_embeddings)

    p_link = sub.add_parser("link-term", help="Semantisches Hybrid-RRF SKOS Entity Linking für einen Begriff")
    p_link.add_argument("term", help="Suchbegriff oder Paraphrase (z. B. 'Verhüttungsrückstände')")
    p_link.add_argument("--category", "-c", default=None, choices=["Datierung", "Befund", "Fund"])
    p_link.add_argument("--top-k", type=int, default=5)
    p_link.set_defaults(func=_cmd_link_term)

    p_kgb = sub.add_parser("kg-build", help="Spatial Knowledge Graph (archaeo_kg.db) aus allen gebündelten BJB/CVA-Daten bauen")
    p_kgb.add_argument("--db", default=None, help="Pfad zur SQLite-DB")
    p_kgb.set_defaults(func=_cmd_kg_build)

    p_kgq = sub.add_parser("kg-query", help="Natural-Language-to-GIS Abfrage auf den Spatial Knowledge Graph")
    p_kgq.add_argument("question", help="Archäologische Frage auf Deutsch")
    p_kgq.add_argument("--db", default=None, help="Pfad zur SQLite-DB")
    p_kgq.add_argument("--geojson", default=None, help="Optional: Ergebnis direkt als QGIS GeoJSON speichern")
    p_kgq.set_defaults(func=_cmd_kg_query)

    return parser


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
