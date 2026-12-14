"""Unified command-line interface for ArchaeoExtract."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import DEFAULT_GEMINI_MODEL, ensure_utf8_stdout, find_pdf, get_project_root
from .editor_builder import build_standalone_editor
from .embeddings import HybridSkosLinker, build_skos_embeddings, export_embedding_map
from .skos_viewer import build_skos_viewer
from .eval_harness import evaluate_predictions, learn_fewshots_from_project
from .extractors import get_extractor, list_profiles
from .gis import export_cidoc_crm_jsonld, export_geojson, georeference_record
from .knowledge_graph import ArchaeoKnowledgeGraph
from .pdf_reader import extract_pdf_pages
from .profiles import load_all_profiles
from .skos import build_vocab_json


def _cmd_profiles(_args: argparse.Namespace) -> int:
    print("Available extraction profiles (profiles/*.json):")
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
        print(f"❌ Input file not found: {inp}")
        return 1

    if inp.suffix.lower() == ".json":
        records = json.loads(inp.read_text(encoding="utf-8"))
    else:
        records = pd.read_csv(inp, sep=";").fillna("").to_dict(orient="records")

    enriched = [georeference_record(r, profile=args.profile) for r in records]
    located = sum(1 for r in enriched if r.get("lat") is not None)
    print(f"🗺️ Georeferencing ({args.profile}): {located}/{len(enriched)} entries located.")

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
        print(f"❌ No PDFs found at: {args.path}")
        return 1

    tot_p, tot_r = 0, 0
    for p in pdfs:
        r = detect_roman_section(p, include_cross_mentions=args.include_cross_mentions)
        tot_p += r["total_pages"]
        tot_r += r["roman_pages_count"]
        rng = f"p.{r['start_page']:3d}-{r['end_page']:3d}" if r["start_page"] else "NONE"
        print(f"{p.name:16s} | {r['mode']:19s} | {rng:11s} ({r['roman_pages_count']:3d}/{r['total_pages']:3d} pp., -{r['saved_pct']:4.1f}%) | {r['start_marker'][:28]} -> {r['end_marker'][:24]}")
    saved = round(100.0 * (1.0 - tot_r / max(tot_p, 1)), 1)
    print(f"\n📊 Total: {len(pdfs)} PDFs | {tot_r}/{tot_p} Roman pages (-{saved}% saved)")
    return 0


def _cmd_extract(args: argparse.Namespace) -> int:
    raw_target = Path(args.pdf)
    if raw_target.is_dir():
        pdf_list = sorted(raw_target.rglob("*.pdf"))
    else:
        pdf_path = find_pdf(args.pdf)
        pdf_list = [pdf_path] if pdf_path else []
    if not pdf_list:
        print(f"❌ PDF/directory not found: {args.pdf}")
        return 1

    kwargs: dict = {}
    if args.profile.lower() == "bjb":
        kwargs["model_name"] = args.model
        kwargs["use_embeddings"] = bool(args.use_embeddings)
    extractor = get_extractor(args.profile, **kwargs)
    out_dir = Path(args.out_dir) if args.out_dir else get_project_root()

    for pdf_path in pdf_list:
        print(f"🚀 Running profile '{extractor.name}' ({extractor.label}) on {pdf_path.name}...")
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
        print(f"✅ Done ({pdf_path.name}): {len(result.records)} entries extracted.")
        for label, path in outputs.items():
            print(f"   • {label}: {path}")
    return 0


def _cmd_read_pdf(args: argparse.Namespace) -> int:
    pdf_path = find_pdf(args.pdf)
    if not pdf_path:
        print(f"❌ PDF not found: {args.pdf}")
        return 1

    pages = extract_pdf_pages(pdf_path, start_page=args.start, end_page=args.end, force_layout=args.layout)
    full_text = "\n\n".join(f"--- SEITE {p.book_page} ---\n\n{p.text}" for p in pages)
    out_path = Path(args.out) if args.out else (get_project_root() / f"LVR_{pdf_path.stem}_extracted.txt")
    out_path.write_text(full_text, encoding="utf-8")
    print(f"✅ Extracted {len(pages)} pages ({len(full_text.split())} words) -> {out_path}")
    return 0


def _cmd_build_vocab(args: argparse.Namespace) -> int:
    use_hector = not bool(args.ttl)
    data = build_vocab_json(args.ttl, args.out, from_hector=use_hector)
    src_label = f"local TTL ({args.ttl})" if args.ttl else "live HECTOR Skosmos (https://vocabs.bcdh.uni-bonn.de/hector/de/)"
    print(f"✅ SKOS vocabularies.json synced from {src_label}:")
    for cat in ("Datierung", "Befund", "Fund"):
        alt_cnt = sum(len(x.get("alt") or []) for x in data.get(cat, []))
        print(f"   • {cat}: {len(data.get(cat, []))} concepts ({alt_cnt} altLabels)")
    return 0


def _cmd_build_editor(_args: argparse.Namespace) -> int:
    editor_path = build_standalone_editor()
    print(f"✅ Standalone Annotation Editor built: {editor_path}")
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    import json

    gold_path = Path(args.gold) if args.gold else (get_project_root() / "tests" / "gold_eval.json")
    gold = json.loads(gold_path.read_text(encoding="utf-8"))

    pred_path = Path(args.pred) if args.pred else (get_project_root() / "cva_test_extracted.json")
    if not pred_path.is_file():
        print(f"❌ Prediction file not found: {pred_path}")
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
    print(f"🧠 Active Learning: saved {count} verified examples to {out_path}")
    return 0


def _cmd_build_embeddings(args: argparse.Namespace) -> int:
    out = build_skos_embeddings(out_npz_path=args.out)
    print(f"✅ Dense SKOS embeddings created: {out} ({out.stat().st_size / 1024:.1f} KB)")
    return 0


def _cmd_plot_embeddings(args: argparse.Namespace) -> int:
    html_p, png_p = export_embedding_map(npz_path=args.npz, html_out=args.html, png_out=args.png)
    print(f"🗺️ Interactive HECTOR embedding map created: {html_p}")
    if png_p:
        print(f"🖼️ High-res 300-DPI paper figure created:  {png_p}")
    return 0


def _cmd_build_skos_viewer(args: argparse.Namespace) -> int:
    out = build_skos_viewer(npz_path=args.npz, html_out=args.out)
    print(f"✨ Standalone English SKOS Embedding & Hierarchy Viewer created: {out} ({out.stat().st_size / 1024:.1f} KB)")
    return 0


def _cmd_link_term(args: argparse.Namespace) -> int:
    linker = HybridSkosLinker()
    hits = linker.link(args.term, category=args.category, top_k=args.top_k)
    print(f"🔗 Hybrid SKOS Entity Linking for «{args.term}»:")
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
    print(f"🗄️ Spatial Knowledge Graph updated ({args.db or 'archaeo_kg.db'}): {st}")
    return 0


def _cmd_kg_query(args: argparse.Namespace) -> int:
    kg = ArchaeoKnowledgeGraph(args.db)
    res = kg.query_natural_language(args.question, export_geojson_path=args.geojson)
    kg.close()
    print(f"🔎 Question: {res['question']}")
    print(f"   SQL: {res['sql']}")
    print(f"   Matches: {res['count']}")
    for r in res["rows"][:15]:
        print(f"   • [{r.get('profile')}] {r.get('ort')} | {r.get('datierung')} | B: {r.get('befunde')} | F: {r.get('funde')}")
    if res.get("geojson"):
        print(f"   🗺️ GeoJSON exported: {res['geojson']}")
    return 0


def _cmd_kg_export_n4o(args: argparse.Namespace) -> int:
    import json
    from .knowledge_graph import export_records_to_n4o_rdf

    out_path = Path(args.out)
    if args.input:
        records = json.loads(Path(args.input).read_text(encoding="utf-8"))
        st = export_records_to_n4o_rdf(records, out_path, fmt=args.format)
    else:
        kg = ArchaeoKnowledgeGraph(args.db)
        st = kg.export_n4o_rdf(out_path, fmt=args.format)
        kg.close()
    print(f"🌐 NFDI4Objects Knowledge Graph exported -> {out_path} ({st['records']} records, {st['triples']} triples, {st['hector_links']} HECTOR links, {st['geometries']} GeoSPARQL geometries)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archaeo-extract",
        description="Consolidated Archaeological Text Extraction Pipeline (BJB & CVA) + Standalone Workbench.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prof = sub.add_parser("profiles", help="List available extraction profiles")
    p_prof.set_defaults(func=_cmd_profiles)

    p_ext = sub.add_parser("extract", help="Extract a PDF or folder using a profile (bjb | cva)")
    p_ext.add_argument("pdf", help="Path to a PDF file or directory of PDFs")
    p_ext.add_argument("--profile", "-p", default="bjb", choices=["bjb", "cva"], help="Extraction profile (default: bjb)")
    p_ext.add_argument("--epoch", default="all", choices=["all", "roman"], help="Epoch filter for BJB (roman = 'Römische Zeit' chapter only)")
    p_ext.add_argument("--include-cross-mentions", action="store_true", help="Also flag Roman side-finds outside the Roman chapter")
    p_ext.add_argument("--use-embeddings", action="store_true", help="Enable Hybrid-RRF dense SKOS embedding fallback (requires vocab_embeddings.npz)")
    p_ext.add_argument("--start", type=int, default=1, help="Start page (PDF or printed book page)")
    p_ext.add_argument("--end", type=int, default=None, help="End page")
    p_ext.add_argument("--layout", default="auto", choices=["auto", "1col", "2col"], help="Column layout (BJB only)")
    p_ext.add_argument("--year", type=int, default=None, help="Override publication year (BJB only)")
    p_ext.add_argument("--model", default=DEFAULT_GEMINI_MODEL, help=f"Gemini model (default: {DEFAULT_GEMINI_MODEL})")
    p_ext.add_argument("--hybrid", action="store_true", help="CVA hybrid mode: use Gemini to fill missing regex fields")
    p_ext.add_argument("--out-dir", default=None, help="Output directory")
    p_ext.set_defaults(func=_cmd_extract)

    p_scan = sub.add_parser("scan-roman", help="Fast local scan (0 API cost): locate 'Römische Zeit' chapter in PDF(s)")
    p_scan.add_argument("path", help="Path to a BJB PDF or directory (e.g. BJB_PDF_1970_2014)")
    p_scan.add_argument("--include-cross-mentions", action="store_true", help="Also count pages with Roman side-finds")
    p_scan.set_defaults(func=_cmd_scan_roman)

    p_read = sub.add_parser("read-pdf", help="Extract cleaned text from a PDF only")
    p_read.add_argument("pdf", help="Path or filename of the PDF")
    p_read.add_argument("--start", type=int, default=1, help="Start page")
    p_read.add_argument("--end", type=int, default=None, help="End page")
    p_read.add_argument("--layout", default="auto", choices=["auto", "1col", "2col"])
    p_read.add_argument("--out", default=None, help="Output file (.txt)")
    p_read.set_defaults(func=_cmd_read_pdf)

    p_voc = sub.add_parser("build-vocab", help="Sync vocabularies.json from live HECTOR Skosmos (default) or a local .ttl file")
    p_voc.add_argument("--ttl", default=None, help="Optional local .ttl file (overrides live HECTOR Skosmos)")
    p_voc.add_argument("--out", default=None, help="Output path for vocabularies.json")
    p_voc.set_defaults(func=_cmd_build_vocab)

    p_sync = sub.add_parser("sync-hector", help="Sync official HECTOR vocabulary from https://vocabs.bcdh.uni-bonn.de/rest/v1/hector")
    p_sync.add_argument("--ttl", default=None, help=argparse.SUPPRESS)
    p_sync.add_argument("--out", default=None, help="Output path for vocabularies.json")
    p_sync.set_defaults(func=_cmd_build_vocab)

    p_ed = sub.add_parser("build-editor", help="Rebuild standalone annotation_editor.html")
    p_ed.set_defaults(func=_cmd_build_editor)

    p_geo = sub.add_parser("georef", help="Batch georeference CSV/JSON (GeoJSON & optional CIDOC-CRM JSON-LD)")
    p_geo.add_argument("input", help="Path to extracted CSV or JSON file")
    p_geo.add_argument("--profile", "-p", default="bjb", choices=["bjb", "cva"], help="Profile (bjb | cva)")
    p_geo.add_argument("--geojson", default=None, help="Output path for GeoJSON")
    p_geo.add_argument("--jsonld", default=None, help="Optional output path for CIDOC-CRM JSON-LD")
    p_geo.set_defaults(func=_cmd_georef)

    p_eval = sub.add_parser("eval", help="Measure Precision / Recall / F1 against a gold standard")
    p_eval.add_argument("--gold", default=None, help="Path to gold standard JSON (default: tests/gold_eval.json)")
    p_eval.add_argument("--pred", default=None, help="Path to prediction JSON (default: cva_test_extracted.json)")
    p_eval.set_defaults(func=_cmd_eval)

    p_learn = sub.add_parser("learn", help="Active learning: promote verified .archaeo.json rows into profile few-shots")
    p_learn.add_argument("project", help="Path to .archaeo.json project file")
    p_learn.add_argument("--profile", "-p", default=None, help="Target profile (default: from project file)")
    p_learn.set_defaults(func=_cmd_learn)

    p_emb = sub.add_parser("build-embeddings", help="Build dense embeddings (vocab_embeddings.npz) for all SKOS concepts")
    p_emb.add_argument("--out", default=None, help="Output path (.npz)")
    p_emb.set_defaults(func=_cmd_build_embeddings)

    p_plt = sub.add_parser("plot-embeddings", help="Export 2D/3D t-SNE semantic embedding map (interactive HTML + 300-DPI PNG)")
    p_plt.add_argument("--npz", default=None, help="Path to vocab_embeddings.npz")
    p_plt.add_argument("--html", default=None, help="Output HTML path (default: hector_embedding_map.html)")
    p_plt.add_argument("--png", default=None, help="Output PNG path (default: hector_embedding_map.png)")
    p_plt.set_defaults(func=_cmd_plot_embeddings)

    p_sv = sub.add_parser("build-skos-viewer", help="Build standalone English SKOS Embedding & Hierarchy Viewer (skos_embedding_viewer.html)")
    p_sv.add_argument("--npz", default=None, help="Path to vocab_embeddings.npz")
    p_sv.add_argument("--out", default=None, help="Output HTML path (default: skos_embedding_viewer.html)")
    p_sv.set_defaults(func=_cmd_build_skos_viewer)

    p_link = sub.add_parser("link-term", help="Semantic Hybrid-RRF SKOS entity linking for a query term")
    p_link.add_argument("term", help="Query term or paraphrase (e.g. 'Verhüttungsrückstände')")
    p_link.add_argument("--category", "-c", default=None, choices=["Datierung", "Befund", "Fund"])
    p_link.add_argument("--top-k", type=int, default=5)
    p_link.set_defaults(func=_cmd_link_term)

    p_kgb = sub.add_parser("kg-build", help="Build Spatial Knowledge Graph (archaeo_kg.db) from bundled BJB/CVA data")
    p_kgb.add_argument("--db", default=None, help="Path to SQLite DB")
    p_kgb.set_defaults(func=_cmd_kg_build)

    p_kgq = sub.add_parser("kg-query", help="Natural-language-to-GIS query over the Spatial Knowledge Graph")
    p_kgq.add_argument("question", help="Archaeological query")
    p_kgq.add_argument("--db", default=None, help="Path to SQLite DB")
    p_kgq.add_argument("--geojson", default=None, help="Optional: export results directly as QGIS GeoJSON")
    p_kgq.set_defaults(func=_cmd_kg_query)

    p_n4o = sub.add_parser("kg-export-n4o", help="Export BJB/CVA data as NFDI4Objects RDF (CIDOC-CRM + CRMarchaeo + GeoSPARQL + PROV-O + HECTOR URIs)")
    p_n4o.add_argument("--input", default=None, help="Optional: JSON file (e.g. Gold Standard or *_extracted.json); defaults to SQLite KG")
    p_n4o.add_argument("--db", default=None, help="Path to SQLite DB (when --input is omitted)")
    p_n4o.add_argument("--out", default="bjb_n4o_kg.ttl", help="Output RDF path (default: bjb_n4o_kg.ttl)")
    p_n4o.add_argument("--format", default="turtle", choices=["turtle", "json-ld", "nt"], help="RDF serialization format")
    p_n4o.set_defaults(func=_cmd_kg_export_n4o)

    return parser


def main(argv: list[str] | None = None) -> int:
    ensure_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
