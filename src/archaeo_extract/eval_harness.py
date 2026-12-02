"""Gold-Standard evaluation harness (Precision / Recall / F1) & Active Learning Few-Shot exporter."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .profiles import load_all_profiles, save_profile


def _tokenize_field(val: Any) -> set[str]:
    if not val:
        return set()
    if isinstance(val, list):
        raw = ", ".join(str(x) for x in val)
    else:
        raw = str(val)
    clean = re.sub(r"\s*\(skos\)", "", raw, flags=re.IGNORECASE)
    parts = [p.strip().lower() for p in re.split(r"[,;|]+", clean) if p.strip() and p.strip() not in ("-", "none", "nan")]
    return set(parts)


def evaluate_predictions(
    gold_records: list[dict[str, Any]],
    pred_records: list[dict[str, Any]],
    *,
    fields: tuple[str, ...],
    key_field: str,
) -> dict[str, dict[str, float]]:
    """Compute micro Precision, Recall, and F1 per field by matching records on `key_field`."""
    pred_by_key = {str(r.get(key_field, "")).strip().lower(): r for r in pred_records if r.get(key_field)}
    metrics: dict[str, dict[str, float]] = {}

    for field in fields:
        tp = fp = fn = 0
        for g in gold_records:
            key = str(g.get(key_field, "")).strip().lower()
            p = pred_by_key.get(key, {})
            g_set = _tokenize_field(g.get(field))
            p_set = _tokenize_field(p.get(field))
            tp += len(g_set & p_set)
            fp += len(p_set - g_set)
            fn += len(g_set - p_set)

        prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        metrics[field] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}

    macro_f1 = sum(m["f1"] for m in metrics.values()) / len(metrics) if metrics else 0.0
    metrics["__macro_f1__"] = {"f1": round(macro_f1, 4)}
    return metrics


def learn_fewshots_from_project(project_json_path: str | Path, profile_id: str | None = None) -> tuple[Path, int]:
    """Extract verified rows from a `.archaeo.json` project and append them as Active-Learning Few-Shots to `profiles/<id>.json`."""
    proj = json.loads(Path(project_json_path).read_text(encoding="utf-8"))
    pid = (profile_id or proj.get("profile") or "bjb").lower()
    doc = proj.get("document", {})
    rows = doc.get("manual_table_rows") or doc.get("table_rows") or []

    verified = [r for r in rows if r.get("verified")] or rows[:5]
    examples = [
        {
            "ort": r.get("ort", "-"),
            "kreis": r.get("kreis", "-"),
            "massnahme": r.get("massnahme", "-"),
            "datierung": r.get("datierung", []),
            "befunde": r.get("befunde", []),
            "funde": r.get("funde", []),
        }
        for r in verified[:10]
    ]

    profiles = load_all_profiles()
    prof = profiles.get(pid)
    if not prof:
        raise ValueError(f"Profil '{pid}' nicht in profiles/*.json gefunden.")

    existing = prof.get("fewShotExamples") or []
    prof["fewShotExamples"] = (existing + examples)[-15:]
    out_path = save_profile(prof)
    return out_path, len(examples)
