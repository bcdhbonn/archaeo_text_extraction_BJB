"""Evaluate curated 4-decade BJB Gold Standard against frozen pipeline baselines.

Usage:
    python goldstandard/evaluate_goldstandard.py \
        --gold goldstandard/curated/gold_bjb_v1_210rows.json \
        --pred goldstandard/baselines/bjb_4decades_baseline.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from archaeo_extract.eval_harness import _tokenize_field  # noqa: E402

FIELDS = ("ort", "massnahme_art", "datierung_norm", "befunde_norm", "funde_norm")


def _record_key(rec: dict[str, Any]) -> str:
    doc = str(rec.get("source_doc") or "").strip().lower()
    rid = str(rec.get("id") or "").strip().lower()
    if doc and rid:
        return f"{doc}::{rid}"
    ort = str(rec.get("ort") or "").strip().lower()
    mid = str(rec.get("massnahme_id") or "").strip().lower()
    return f"{doc}::{ort}::{mid}"


def _eval_subset(gold: list[dict[str, Any]], pred: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    pred_map = {_record_key(r): r for r in pred}
    out: dict[str, dict[str, float]] = {}

    for field in FIELDS:
        tp = fp = fn = 0
        for g in gold:
            p = pred_map.get(_record_key(g), {})
            g_set = _tokenize_field(g.get(field))
            p_set = _tokenize_field(p.get(field))
            tp += len(g_set & p_set)
            fp += len(p_set - g_set)
            fn += len(g_set - p_set)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        out[field] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "tp": tp,
            "fp": fp,
            "fn": fn,
        }

    # Boolean flags accuracy (literature reference & uncertainty)
    for flag in ("is_literature_reference", "has_uncertainty"):
        tp = fp = fn = 0
        for g in gold:
            p = pred_map.get(_record_key(g), {})
            gv = bool(g.get(flag))
            pv = bool(p.get(flag))
            if gv and pv:
                tp += 1
            elif pv and not gv:
                fp += 1
            elif gv and not pv:
                fn += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        out[flag] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}

    # Chronology exact span match
    chrono_total = chrono_exact = 0
    for g in gold:
        if g.get("start_year") is None and g.get("end_year") is None:
            continue
        chrono_total += 1
        p = pred_map.get(_record_key(g), {})
        if p.get("start_year") == g.get("start_year") and p.get("end_year") == g.get("end_year"):
            chrono_exact += 1
    out["chronology_span_exact"] = {
        "exact_match": round(chrono_exact / chrono_total, 4) if chrono_total else 1.0,
        "matched": chrono_exact,
        "total": chrono_total,
    }

    macro_f1 = sum(out[f]["f1"] for f in FIELDS) / len(FIELDS)
    out["__macro_f1_core__"] = {"f1": round(macro_f1, 4), "n_records": len(gold)}
    return out


def _print_markdown_table(title: str, metrics: dict[str, dict[str, float]]) -> None:
    print(f"\n### {title} (n = {metrics['__macro_f1_core__']['n_records']})")
    print("| Field | Precision | Recall | F1 | TP | FP | FN |")
    print("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for k in (*FIELDS, "is_literature_reference", "has_uncertainty"):
        m = metrics[k]
        print(f"| `{k}` | {m['precision']:.3f} | {m['recall']:.3f} | **{m['f1']:.3f}** | {int(m['tp'])} | {int(m['fp'])} | {int(m['fn'])} |")
    cs = metrics["chronology_span_exact"]
    print(f"\n- **Core Macro-F1 (5 fields)**: **{metrics['__macro_f1_core__']['f1']:.4f}**")
    print(f"- **Chronology Span Exact Match**: {cs['matched']}/{cs['total']} ({cs['exact_match']*100:.1f}%)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate 4-decade BJB Gold Standard JSON against pipeline predictions.")
    ap.add_argument("--gold", required=True, help="Curated Gold Standard JSON exported from annotation_editor.html")
    ap.add_argument("--pred", default="goldstandard/baselines/bjb_4decades_baseline.json", help="Prediction baseline JSON")
    ap.add_argument("--out", default="", help="Optional JSON report output path")
    args = ap.parse_args()

    gold_rows = json.loads(Path(args.gold).read_text(encoding="utf-8"))
    pred_rows = json.loads(Path(args.pred).read_text(encoding="utf-8"))

    overall = _eval_subset(gold_rows, pred_rows)
    _print_markdown_table("Overall 4-Decade BJB Gold Standard", overall)

    by_doc_gold: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_doc_pred: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in gold_rows:
        by_doc_gold[str(r.get("source_doc") or "unknown")].append(r)
    for r in pred_rows:
        by_doc_pred[str(r.get("source_doc") or "unknown")].append(r)

    per_doc: dict[str, Any] = {}
    for doc in sorted(by_doc_gold.keys()):
        res = _eval_subset(by_doc_gold[doc], by_doc_pred.get(doc, []))
        per_doc[doc] = res
        _print_markdown_table(f"Volume: {doc}", res)

    if args.out:
        report = {"overall": overall, "per_document": per_doc}
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved JSON evaluation report to {args.out}")


if __name__ == "__main__":
    main()
