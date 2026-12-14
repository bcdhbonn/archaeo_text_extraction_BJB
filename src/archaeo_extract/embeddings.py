"""Dense SKOS Embeddings & Hybrid RRF (Reciprocal Rank Fusion) Semantic Entity Linker.

Precomputes L2-normalized embeddings for all HECTOR SKOS concepts using `gemini-embedding-001`
into `vocab_embeddings.npz`, then performs sub-millisecond hybrid semantic + lexical linking
(e.g., 'unterirdische Pfeilerheizung' -> 'Hypokaustum', 'Verhüttungsrückstände' -> 'Schlacke').
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np

from .config import get_google_api_key, get_project_root, get_vocab_json_path

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"


def get_embeddings_cache_path(root_dir: Path | None = None) -> Path:
    return (root_dir or get_project_root()) / "vocab_embeddings.npz"


def _concept_to_text(item: dict[str, Any]) -> str:
    alts = ", ".join(item.get("alt") or [])
    cat = item.get("category", "")
    path_list = item.get("path") or []
    hier = " › ".join(path_list[-3:]) if path_list else ""
    ctx = f"{cat} · {hier}" if hier else cat
    base = f"{item['term']} ({ctx})"
    return f"{base} – Synonyme: {alts}" if alts else base


def build_skos_embeddings(
    vocab_json_path: str | Path | None = None,
    out_npz_path: str | Path | None = None,
    *,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
    batch_size: int = 100,
    max_concepts: int | None = None,
) -> Path:
    """Compute and persist normalized dense embeddings for all SKOS concepts."""
    from google import genai

    v_path = Path(vocab_json_path) if vocab_json_path else get_vocab_json_path()
    o_path = Path(out_npz_path) if out_npz_path else get_embeddings_cache_path()
    vocab_data = json.loads(v_path.read_text(encoding="utf-8"))

    records: list[dict[str, Any]] = []
    for cat in ("Datierung", "Befund", "Fund"):
        for item in vocab_data.get(cat, []):
            records.append(item)
    if max_concepts is not None:
        records = records[:max_concepts]

    texts = [_concept_to_text(r) for r in records]
    api_key = get_google_api_key()
    client = genai.Client(api_key=api_key) if api_key else genai.Client()

    import time

    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        for attempt in range(5):
            try:
                resp = client.models.embed_content(model=model_name, contents=batch)
                break
            except Exception as exc:
                if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
                    wait_s = 15 * (attempt + 1)
                    print(f"⏳ Embedding rate limit at {i}/{len(texts)} — waiting {wait_s}s...")
                    time.sleep(wait_s)
                else:
                    raise
        for emb in resp.embeddings:
            vectors.append(list(emb.values))

    mat = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    mat = (mat / norms).astype(np.float16)

    np.savez_compressed(
        o_path,
        vectors=mat,
        terms=np.array([r["term"] for r in records], dtype=object),
        categories=np.array([r.get("category", "") for r in records], dtype=object),
        uris=np.array([r.get("uri", "") for r in records], dtype=object),
        paths=np.array([" › ".join(r.get("path") or []) for r in records], dtype=object),
        alts=np.array([json.dumps(r.get("alt") or [], ensure_ascii=False) for r in records], dtype=object),
        model=np.array([model_name], dtype=object),
    )
    return o_path


class HybridSkosLinker:
    """Sub-millisecond Hybrid (Dense Cosine + Lexical BM25-like) SKOS linker via Reciprocal Rank Fusion."""

    def __init__(self, npz_path: str | Path | None = None) -> None:
        self.npz_path = Path(npz_path) if npz_path else get_embeddings_cache_path()
        if not self.npz_path.is_file():
            raise FileNotFoundError(
                f"Embedding index not found: {self.npz_path}. Run `build-embeddings` first."
            )
        data = np.load(self.npz_path, allow_pickle=True)
        self.vectors: np.ndarray = data["vectors"].astype(np.float32)
        self.terms: list[str] = list(data["terms"])
        self.categories: list[str] = list(data["categories"])
        self.uris: list[str] = list(data["uris"])
        self.alts: list[list[str]] = [json.loads(a) for a in data["alts"]]
        self.model_name: str = str(data["model"][0]) if "model" in data else DEFAULT_EMBEDDING_MODEL
        self._client: Any = None

    def _embed_query(self, query: str) -> np.ndarray:
        if self._client is None:
            from google import genai

            api_key = get_google_api_key()
            self._client = genai.Client(api_key=api_key) if api_key else genai.Client()
        resp = self._client.models.embed_content(model=self.model_name, contents=query)
        vec = np.asarray(resp.embeddings[0].values, dtype=np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def _lexical_scores(self, query: str) -> np.ndarray:
        q_low = query.lower().strip()
        q_tokens = set(re.findall(r"[a-zäöüß]{3,}", q_low))
        scores = np.zeros(len(self.terms), dtype=np.float32)
        for idx, term in enumerate(self.terms):
            t_low = term.lower()
            if q_low == t_low:
                scores[idx] = 10.0
                continue
            if q_low in t_low or t_low in q_low:
                scores[idx] += 3.0
            for alt in self.alts[idx]:
                if q_low == alt.lower():
                    scores[idx] = max(scores[idx], 9.0)
                elif q_low in alt.lower():
                    scores[idx] += 2.0
            if q_tokens:
                t_tokens = set(re.findall(r"[a-zäöüß]{3,}", t_low))
                overlap = len(q_tokens & t_tokens)
                if overlap:
                    scores[idx] += overlap * 1.5
        return scores

    def link(
        self,
        query: str,
        *,
        category: str | None = None,
        top_k: int = 5,
        rrf_k: int = 60,
    ) -> list[dict[str, Any]]:
        """Return Top-K SKOS concepts ranked by Hybrid Dense + Lexical Reciprocal Rank Fusion."""
        q_vec = self._embed_query(query)
        dense_scores = self.vectors @ q_vec
        lex_scores = self._lexical_scores(query)

        dense_order = np.argsort(-dense_scores)
        lex_order = np.argsort(-lex_scores)

        rrf = np.zeros(len(self.terms), dtype=np.float32)
        for rank, idx in enumerate(dense_order[:100]):
            rrf[idx] += 1.0 / (rrf_k + rank + 1)
        for rank, idx in enumerate(lex_order[:100]):
            if lex_scores[idx] > 0:
                rrf[idx] += 0.8 / (rrf_k + rank + 1)

        results: list[dict[str, Any]] = []
        for idx in np.argsort(-rrf):
            if category and self.categories[idx].lower() != category.lower():
                continue
            results.append({
                "term": self.terms[idx],
                "category": self.categories[idx],
                "uri": self.uris[idx],
                "dense_sim": round(float(dense_scores[idx]), 4),
                "rrf_score": round(float(rrf[idx]), 5),
            })
            if len(results) >= top_k:
                break
        return results


def export_embedding_map(
    npz_path: str | Path | None = None,
    html_out: str | Path | None = None,
    png_out: str | Path | None = None,
    *,
    perplexity: float = 35.0,
) -> tuple[Path, Path | None]:
    """Project 3072-dim SKOS embeddings to 2D via PCA(50) + t-SNE (cosine) and export an interactive HTML map + optional 300-DPI PNG."""
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE

    src = Path(npz_path) if npz_path else get_embeddings_cache_path()
    if not src.is_file():
        raise FileNotFoundError(f"Embedding index not found: {src}. Run `build-embeddings` first.")

    root = get_project_root()
    out_html = Path(html_out) if html_out else (root / "hector_embedding_map.html")
    out_png = Path(png_out) if png_out else (root / "hector_embedding_map.png")

    data = np.load(src, allow_pickle=True)
    vecs = data["vectors"].astype(np.float32)
    terms = [str(t) for t in data["terms"]]
    cats = [str(c) for c in data["categories"]]
    uris = [str(u) for u in data["uris"]]
    paths = [str(p) for p in data["paths"]] if "paths" in data else [""] * len(terms)
    model_name = str(data["model"][0]) if "model" in data else DEFAULT_EMBEDDING_MODEL
    n = len(terms)

    # 1. PCA(50) -> 3D t-SNE (cosine distance) for interactive 3D + 2D view
    n_pca = min(50, vecs.shape[1], max(3, n - 1))
    reduced = PCA(n_components=n_pca, random_state=42).fit_transform(vecs)
    perp = min(perplexity, max(5.0, (n - 1) / 4.0))
    coords3d = TSNE(
        n_components=3,
        perplexity=perp,
        metric="cosine",
        init="pca",
        learning_rate="auto",
        random_state=42,
    ).fit_transform(reduced)

    # Normalize 3D coordinates to [-1, 1] cube
    c_min, c_max = coords3d.min(axis=0), coords3d.max(axis=0)
    span = np.where((c_max - c_min) == 0, 1.0, c_max - c_min)
    norm_xyz = 2.0 * (coords3d - c_min) / span - 1.0
    norm_xy = norm_xyz[:, :2]

    # Precompute Top-25 true 3072-dim cosine neighbors for every concept (for Gravity orbits, global net & pathfinder)
    sim_mat = vecs @ vecs.T
    np.fill_diagonal(sim_mat, -1.0)
    top_k = min(25, max(1, n - 1))
    top_idx = np.argpartition(-sim_mat, top_k, axis=1)[:, :top_k]

    # Compute BJB corpus frequencies from all LVR_*_Split_Fixed.csv files in workspace
    bjb_freq: dict[str, int] = {}
    try:
        import pandas as pd

        for csv_p in sorted(root.glob("LVR_*_Split_Fixed.csv")):
            df_c = pd.read_csv(csv_p, sep=";")
            for col in ("datierung_norm", "befunde_norm", "funde_norm"):
                if col not in df_c.columns:
                    continue
                for val in df_c[col].dropna().astype(str):
                    for tok in re.split(r"[,;](?![^(]*\))", val):
                        cl = re.sub(r"\s*\((?:skos|emb|syn:[^)]*)\)", "", tok, flags=re.IGNORECASE).strip().lower()
                        if cl and cl != "-":
                            bjb_freq[cl] = bjb_freq.get(cl, 0) + 1
    except Exception:
        pass

    term_to_idx_map = {t.lower(): i for i, t in enumerate(terms)}

    # Build true HECTOR SKOS parent edges & 3D cluster centroids
    cluster_buckets: dict[str, list[int]] = {}
    points: list[dict[str, Any]] = []
    for i in range(n):
        nbrs = sorted(
            ((int(j), round(float(sim_mat[i, j]), 3)) for j in top_idx[i]),
            key=lambda kv: -kv[1],
        )
        p_parts = [seg.strip() for seg in paths[i].split("›") if seg.strip()] if paths[i] else []
        parent_idx = -1
        for seg in reversed(p_parts):
            cand = term_to_idx_map.get(seg.lower())
            if cand is not None and cand != i:
                parent_idx = cand
                break
        if p_parts:
            # Prefer 2nd-level label when available (e.g. "Keramik", "Architektur und Urbanistik", "Epoche")
            c_lbl = p_parts[1] if len(p_parts) >= 2 else p_parts[0]
            cluster_buckets.setdefault(c_lbl, []).append(i)

        freq = bjb_freq.get(terms[i].lower(), 0)
        points.append({
            "t": terms[i],
            "c": cats[i],
            "u": uris[i],
            "p": paths[i],
            "x": round(float(norm_xyz[i, 0]), 4),
            "y": round(float(norm_xyz[i, 1]), 4),
            "z": round(float(norm_xyz[i, 2]), 4),
            "h": parent_idx,
            "f": freq,
            "n": nbrs,
        })

    # Compute top 16 semantic cluster centroids (minimum 35 concepts) for 3D region labels
    clusters: list[dict[str, Any]] = []
    for lbl, idxs in sorted(cluster_buckets.items(), key=lambda kv: -len(kv[1]))[:16]:
        if len(idxs) < 35:
            continue
        ctr = norm_xyz[idxs].mean(axis=0)
        cat_vote = cats[idxs[0]]
        clusters.append({
            "l": lbl,
            "c": cat_vote,
            "k": len(idxs),
            "x": round(float(ctr[0]), 4),
            "y": round(float(ctr[1]), 4),
            "z": round(float(ctr[2]), 4),
        })

    # 2. Export publication-ready 300 DPI PNG via matplotlib
    saved_png: Path | None = None
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(11, 8.2), dpi=300)
        fig.patch.set_facecolor("#ffffff")
        ax.set_facecolor("#f8fafc")
        palette = {"Datierung": "#d97706", "Befund": "#e11d48", "Fund": "#0d9488"}
        for cat_name in ("Fund", "Datierung", "Befund"):
            idxs = [i for i, c in enumerate(cats) if c == cat_name]
            if not idxs:
                continue
            ax.scatter(
                norm_xy[idxs, 0],
                norm_xy[idxs, 1],
                s=7,
                alpha=0.68,
                c=palette.get(cat_name, "#64748b"),
                edgecolors="none",
                label=f"{cat_name} ({len(idxs):,})",
            )

        # Annotate a few recognizable archaeological landmarks
        landmarks = [
            "Römische Zeit", "Latènezeit", "Mittelalter", "Villa rustica",
            "Umgangstempel", "Brandgrab", "Brunnen", "Hypokaustum",
            "Terra Sigillata", "Alzei 27", "Niederbieber 89", "Fibel",
            "Münze", "Amphore", "Schlacke", "Silex",
        ]
        term_to_idx = {t.lower(): i for i, t in enumerate(terms)}
        for lm in landmarks:
            i = term_to_idx.get(lm.lower())
            if i is None:
                continue
            ax.scatter([norm_xy[i, 0]], [norm_xy[i, 1]], s=28, c="#0f172a", zorder=5)
            ax.annotate(
                terms[i],
                (norm_xy[i, 0], norm_xy[i, 1]),
                xytext=(5, 4),
                textcoords="offset points",
                fontsize=7.5,
                fontweight="bold",
                color="#0f172a",
                bbox={"boxstyle": "round,pad=0.18", "fc": "#ffffff", "ec": "#cbd5e1", "alpha": 0.9},
                zorder=6,
            )

        ax.set_title(
            f"HECTOR SKOS Semantic Embedding Map ({n:,} Concepts · {model_name} → PCA+t-SNE)",
            fontsize=12.5,
            fontweight="bold",
            pad=12,
        )
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#e2e8f0")
        ax.legend(loc="upper right", frameon=True, facecolor="#ffffff", edgecolor="#cbd5e1", markerscale=2.2, fontsize=9)
        plt.tight_layout()
        fig.savefig(out_png, dpi=300)
        plt.close(fig)
        saved_png = out_png
    except Exception:
        saved_png = None

    # 3. Export ultra-modern Bright-Mode 3D + Gravity Interactive Explorer (zero external deps!)
    points_json = json.dumps(points, ensure_ascii=False, separators=(",", ":"))
    clusters_json = json.dumps(clusters, ensure_ascii=False, separators=(",", ":"))
    html_tpl = f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HECTOR 3D Semantic Space ({n:,} Konzepte)</title>
<style>
  :root {{
    --bg: #f8fafc;
    --surface: rgba(255, 255, 255, 0.90);
    --surface-solid: #ffffff;
    --border: #e2e8f0;
    --border-strong: #cbd5e1;
    --text: #0f172a;
    --muted: #64748b;
    --accent: #4f46e5;
    --accent-soft: #eef2ff;
    --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.06);
    --shadow-md: 0 10px 32px rgba(15, 23, 42, 0.09);
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
  body {{ display: flex; height: 100vh; background: radial-gradient(circle at 58% 45%, #ffffff 0%, #f1f5f9 100%); color: var(--text); overflow: hidden; }}
  #sidebar {{
    width: 348px; background: var(--surface); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border-right: 1px solid var(--border); display: flex; flex-direction: column; padding: 18px 16px; gap: 11px; z-index: 10;
    box-shadow: 4px 0 24px rgba(15, 23, 42, 0.04);
  }}
  .brand {{ display: flex; align-items: center; justify-content: space-between; }}
  h1 {{ font-size: 15.5px; font-weight: 700; letter-spacing: -0.02em; color: var(--text); display: flex; align-items: center; gap: 7px; }}
  .badge-count {{ font-size: 11px; font-weight: 600; color: var(--accent); background: var(--accent-soft); padding: 2px 8px; border-radius: 999px; }}
  .sub {{ font-size: 11.5px; color: var(--muted); line-height: 1.45; }}
  input[type=text] {{
    width: 100%; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--border-strong);
    background: var(--surface-solid); color: var(--text); font-size: 13px; outline: none; transition: all 0.15s ease;
    box-shadow: var(--shadow-sm);
  }}
  input[type=text]:focus {{ border-color: var(--accent); box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.12); }}
  .filters {{ display: flex; flex-wrap: wrap; gap: 6px; font-size: 11.5px; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px;
    background: var(--surface-solid); border: 1px solid var(--border); cursor: pointer; font-weight: 500;
    transition: all 0.14s ease; box-shadow: var(--shadow-sm); user-select: none;
  }}
  .pill:hover {{ border-color: var(--border-strong); background: #f8fafc; }}
  .pill input {{ accent-color: var(--accent); }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
  #bridgePanel {{
    display: none; background: #eef2ff; border: 1px solid #c7d2fe; border-radius: 11px; padding: 10px 12px; font-size: 12px;
  }}
  #detail {{
    background: var(--surface-solid); border: 1px solid var(--border); border-radius: 12px;
    padding: 11px 13px; font-size: 12px; display: none; box-shadow: var(--shadow-sm); max-height: 44vh; overflow-y: auto;
  }}
  .nbr-row {{
    display: flex; justify-content: space-between; align-items: center; padding: 4px 6px; border-radius: 6px;
    cursor: pointer; transition: background 0.12s ease;
  }}
  .nbr-row:hover {{ background: var(--accent-soft); }}
  .sim-pill {{ font-size: 10.5px; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 1px 6px; border-radius: 999px; }}
  #results {{ flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 5px; padding-right: 2px; }}
  .item {{
    padding: 8px 11px; border-radius: 9px; background: var(--surface-solid); border: 1px solid var(--border);
    cursor: pointer; font-size: 12.5px; transition: all 0.12s ease;
  }}
  .item:hover {{ border-color: var(--border-strong); transform: translateY(-1px); box-shadow: var(--shadow-sm); }}
  .item.sel {{ border-color: var(--accent); background: var(--accent-soft); }}
  .item-cat {{ font-size: 10.5px; color: var(--muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  #canvasWrap {{ flex: 1; position: relative; }}
  canvas {{ width: 100%; height: 100%; display: block; cursor: grab; }}
  canvas:active {{ cursor: grabbing; }}
  #tooltip {{
    position: absolute; pointer-events: none; background: rgba(255, 255, 255, 0.96); backdrop-filter: blur(10px);
    border: 1px solid var(--border-strong); padding: 8px 12px; border-radius: 10px; font-size: 12px;
    color: var(--text); display: none; box-shadow: var(--shadow-md); max-width: 310px; z-index: 20;
  }}
  .controls {{
    position: absolute; top: 14px; right: 16px; display: flex; gap: 5px; flex-wrap: wrap; max-width: 72vw; justify-content: flex-end;
    background: var(--surface); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    padding: 6px; border-radius: 14px; border: 1px solid var(--border); box-shadow: var(--shadow-md); z-index: 15;
  }}
  .ctrl-btn {{
    background: var(--surface-solid); color: var(--text); border: 1px solid var(--border); border-radius: 8px;
    padding: 5px 9px; font-size: 11.5px; font-weight: 600; cursor: pointer; transition: all 0.14s ease;
    display: inline-flex; align-items: center; gap: 4px;
  }}
  .ctrl-btn:hover {{ background: #f1f5f9; border-color: var(--border-strong); }}
  .ctrl-btn.active {{ background: #0f172a; color: #ffffff; border-color: #0f172a; }}
  #optikPopover {{
    position: absolute; top: 62px; right: 16px; width: 290px; display: none; flex-direction: column; gap: 10px;
    background: rgba(255, 255, 255, 0.96); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border: 1px solid var(--border-strong); border-radius: 14px; padding: 14px 15px; box-shadow: var(--shadow-md); z-index: 25;
    font-size: 12px;
  }}
  .opt-row {{ display: flex; flex-direction: column; gap: 4px; }}
  .opt-head {{ display: flex; justify-content: space-between; font-size: 11.5px; font-weight: 600; color: #334155; }}
  .opt-row input[type=range] {{ width: 100%; accent-color: var(--accent); }}
  .opt-toggles {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; padding-top: 6px; border-top: 1px solid var(--border); }}
  .opt-chk {{ display: flex; align-items: center; gap: 6px; font-size: 11.5px; cursor: pointer; color: #334155; font-weight: 500; }}
  .opt-chk input {{ accent-color: var(--accent); }}
  .hint-bar {{
    position: absolute; bottom: 14px; right: 16px; font-size: 11px; color: var(--muted);
    background: var(--surface); backdrop-filter: blur(10px); padding: 5px 12px; border-radius: 999px;
    border: 1px solid var(--border); box-shadow: var(--shadow-sm);
  }}
</style>
</head>
<body>
<div id="sidebar">
  <div>
    <div class="brand">
      <h1>✨ HECTOR Semantic Space</h1>
      <span class="badge-count">{n:,}</span>
    </div>
    <div class="sub" style="margin-top:4px;">3D-Bedeutungsraum, Gravitation &amp; HECTOR-Hierarchie ({model_name}).</div>
  </div>
  <input type="text" id="searchBox" placeholder="Begriff oder Pfad suchen (z. B. Alzei 27, Hypokaustum)...">
  <div class="filters">
    <label class="pill"><input type="checkbox" checked data-cat="Datierung"><span class="dot" style="background:#d97706"></span>Datierung</label>
    <label class="pill"><input type="checkbox" checked data-cat="Befund"><span class="dot" style="background:#e11d48"></span>Befund</label>
    <label class="pill"><input type="checkbox" checked data-cat="Fund"><span class="dot" style="background:#0d9488"></span>Fund</label>
  </div>
  <div id="bridgePanel"></div>
  <div id="detail"></div>
  <div id="results"></div>
</div>
<div id="canvasWrap">
  <canvas id="mapCanvas"></canvas>
  <div id="tooltip"></div>
  <div class="controls">
    <button class="ctrl-btn active" onclick="toggleMode3D()" id="btnMode3D" title="3D-Raum oder 2D-Karte">🧊 3D</button>
    <button class="ctrl-btn" onclick="toggleGravity()" id="btnGravity" title="Gravitationsmodell: Nachbarn auf konzentrischen 3D-Orbits">🌌 Gravitation</button>
    <button class="ctrl-btn active" onclick="toggleGlobalNet()" id="btnGlobalNet" title="KI-Ähnlichkeits-Konstellationsnetz ein-/ausschalten">🟣 KI-Netz</button>
    <button class="ctrl-btn" onclick="toggleSkosTree()" id="btnSkosTree" title="Echte HECTOR SKOS broader-Hierarchiekanten einblenden">🌳 HECTOR-Baum</button>
    <button class="ctrl-btn" onclick="toggleCorpusSize()" id="btnCorpus" title="Punktgröße nach realer Häufigkeit in unseren BJB-Bänden">📊 BJB-Korpus</button>
    <button class="ctrl-btn" onclick="toggleBridgeMode()" id="btnBridge" title="Kürzesten semantischen Pfad zwischen 2 Begriffen finden">🌉 Brücke</button>
    <button class="ctrl-btn" onclick="toggleOptikPopover()" id="btnOptik" title="Punktgröße, Transparenz, Tiefennebel & Linien-Optionen">⚙️ Optik</button>
    <button class="ctrl-btn" onclick="toggleAutoOrbit()" id="btnOrbit" title="Sanfte automatische 3D-Rotation">🔄 Orbit</button>
    <button class="ctrl-btn" onclick="exportRetinaPng()" title="2× Retina PNG-Snapshot für Paper & Vorträge (ohne UI)">📸 PNG</button>
    <button class="ctrl-btn" onclick="resetView()" title="Ansicht zurücksetzen">⟲</button>
  </div>

  <!-- Clean Studio Settings Popover -->
  <div id="optikPopover">
    <div style="display:flex; justify-content:space-between; align-items:center; font-weight:700; font-size:13px;">
      <span>⚙️ Optik &amp; Physik</span>
      <button type="button" onclick="toggleOptikPopover()" style="background:none;border:none;cursor:pointer;color:var(--muted);font-size:13px;">✕</button>
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>Punktgröße</span><span id="lblPtSize">1.0×</span></div>
      <input type="range" min="40" max="260" value="100" oninput="setPointSize(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>Punkt-Transparenz (Deckkraft)</span><span id="lblPtAlpha">88%</span></div>
      <input type="range" min="15" max="100" value="88" oninput="setPointAlpha(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>3D-Tiefennebel</span><span id="lblFog">65%</span></div>
      <input type="range" min="0" max="100" value="65" oninput="setDepthFog(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>KI-Netz Schwelle</span><span id="lblNetThresh">83%</span></div>
      <input type="range" min="75" max="95" value="83" oninput="setNetThresh(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>Nachbarn / Orbit (Top-K)</span><span id="lblTopK">12</span></div>
      <input type="range" min="5" max="25" value="12" oninput="setTopK(this.value)">
    </div>
    <div class="opt-toggles">
      <label class="opt-chk"><input type="checkbox" checked onchange="showLines=this.checked;draw();"> 🔗 Linien</label>
      <label class="opt-chk"><input type="checkbox" checked onchange="showSimValues=this.checked;draw();"> % Werte</label>
      <label class="opt-chk"><input type="checkbox" checked onchange="autoLabels=this.checked;draw();"> 🏷️ Labels</label>
      <label class="opt-chk"><input type="checkbox" checked onchange="showClusters=this.checked;draw();"> 🧭 Cluster</label>
    </div>
  </div>

  <div class="hint-bar" id="hintBar">3D: Ziehen = Drehen · Rechtsklick/Shift = Schieben · Mausrad = Freier Zoom · Klick = Fokus</div>
</div>
<script>
const POINTS = {points_json};
const CLUSTERS = {clusters_json};
const COLORS = {{ Datierung: '#d97706', Befund: '#e11d48', Fund: '#0d9488' }};
const canvas = document.getElementById('mapCanvas');
const ctx = canvas.getContext('2d');
const tooltip = document.getElementById('tooltip');
const detailEl = document.getElementById('detail');
const bridgeEl = document.getElementById('bridgePanel');
const resultsEl = document.getElementById('results');
const searchBox = document.getElementById('searchBox');

const curX = new Float32Array(POINTS.length), curY = new Float32Array(POINTS.length), curZ = new Float32Array(POINTS.length);
const tgtX = new Float32Array(POINTS.length), tgtY = new Float32Array(POINTS.length), tgtZ = new Float32Array(POINTS.length);
for (let i = 0; i < POINTS.length; i++) {{
  curX[i] = tgtX[i] = POINTS[i].x; curY[i] = tgtY[i] = POINTS[i].y; curZ[i] = tgtZ[i] = POINTS[i].z || 0;
}}

let mode3D = true, gravityOn = false, autoOrbit = false;
let showGlobalNet = true, showSkosTree = false, corpusSizeMode = false;
let showLines = true, showSimValues = true, autoLabels = true, showClusters = true;
let pointSizeMul = 1.0, pointAlphaMul = 0.88, depthFogStrength = 0.65, globalNetThresh = 0.83, topKCount = 12;
let rotY = 0.42, rotX = 0.24, scale = 1.0, panX = 0, panY = 0;
let dragging = false, panMode = false, movedDuringDrag = false, lastX = 0, lastY = 0;
let hoveredIdx = -1, selectedIdx = -1, animRunning = false;
let bridgeMode = false, bridgeA = -1, bridgeB = -1, bridgePath = [];
const visibleCats = new Set(['Datierung', 'Befund', 'Fund']);

const scrX = new Float32Array(POINTS.length), scrY = new Float32Array(POINTS.length), scrDepth = new Float32Array(POINTS.length);
const drawOrder = new Int32Array(POINTS.length);
for (let i = 0; i < POINTS.length; i++) drawOrder[i] = i;

// Build undirected adjacency for fast Semantic Bridge shortest-path search
const adj = Array.from({{ length: POINTS.length }}, () => []);
for (let i = 0; i < POINTS.length; i++) {{
  for (const [j, sim] of POINTS[i].n) {{
    adj[i].push([j, sim]);
    adj[j].push([i, sim]);
  }}
}}

function resize() {{
  canvas.width = canvas.clientWidth * devicePixelRatio;
  canvas.height = canvas.clientHeight * devicePixelRatio;
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  draw();
}}
window.addEventListener('resize', resize);

function computeGravityTargets() {{
  if (!gravityOn || selectedIdx < 0) {{
    for (let i = 0; i < POINTS.length; i++) {{
      tgtX[i] = POINTS[i].x; tgtY[i] = POINTS[i].y; tgtZ[i] = POINTS[i].z || 0;
    }}
    startAnim(); return;
  }}
  const p = POINTS[selectedIdx];
  const topSlice = p.n.slice(0, topKCount);
  const nbrMap = new Map(topSlice);
  tgtX[selectedIdx] = 0; tgtY[selectedIdx] = 0; tgtZ[selectedIdx] = 0;
  let k = 0;
  const nLen = topSlice.length;
  for (let i = 0; i < POINTS.length; i++) {{
    if (i === selectedIdx) continue;
    if (nbrMap.has(i)) {{
      const sim = nbrMap.get(i);
      const rOrbit = Math.max(0.14, (1.0 - sim) * 1.75);
      const phi = Math.acos(1 - 2 * (k + 0.5) / nLen);
      const theta = Math.PI * (1 + Math.sqrt(5)) * k;
      tgtX[i] = rOrbit * Math.sin(phi) * Math.cos(theta);
      tgtY[i] = rOrbit * Math.sin(phi) * Math.sin(theta);
      tgtZ[i] = rOrbit * Math.cos(phi);
      k++;
    }} else {{
      const dx = POINTS[i].x - p.x, dy = POINTS[i].y - p.y, dz = (POINTS[i].z || 0) - (p.z || 0);
      const len = Math.hypot(dx, dy, dz) || 1.0;
      const push = 0.88 + Math.min(0.65, len * 0.45);
      tgtX[i] = (dx / len) * push; tgtY[i] = (dy / len) * push; tgtZ[i] = (dz / len) * push;
    }}
  }}
  startAnim();
}}

function startAnim() {{
  if (animRunning) return;
  animRunning = true;
  requestAnimationFrame(tick);
}}

function tick() {{
  let maxDelta = 0;
  for (let i = 0; i < POINTS.length; i++) {{
    const dx = tgtX[i] - curX[i], dy = tgtY[i] - curY[i], dz = tgtZ[i] - curZ[i];
    if (Math.abs(dx) + Math.abs(dy) + Math.abs(dz) > 0.0008) {{
      curX[i] += dx * 0.14; curY[i] += dy * 0.14; curZ[i] += dz * 0.14;
      maxDelta = Math.max(maxDelta, Math.abs(dx) + Math.abs(dy) + Math.abs(dz));
    }} else {{
      curX[i] = tgtX[i]; curY[i] = tgtY[i]; curZ[i] = tgtZ[i];
    }}
  }}
  if (autoOrbit && mode3D && !dragging) rotY += 0.0042;
  draw();
  if (maxDelta > 0.001 || (autoOrbit && mode3D)) requestAnimationFrame(tick);
  else animRunning = false;
}}

function projectPoint(x0, y0, z0, w, h) {{
  const baseS = Math.min(w, h) * 0.42 * scale;
  if (!mode3D) return [w / 2 + panX + x0 * baseS, h / 2 + panY - y0 * baseS, 1.0];
  const cy = Math.cos(rotY), sy = Math.sin(rotY), cx = Math.cos(rotX), sx = Math.sin(rotX);
  const x1 = x0 * cy - z0 * sy, z1 = x0 * sy + z0 * cy;
  const y2 = y0 * cx - z1 * sx, z2 = y0 * sx + z1 * cx;
  const persp = 3.2 / (3.2 + z2 + 1.5);
  return [w / 2 + panX + x1 * baseS * persp, h / 2 + panY - y2 * baseS * persp, persp];
}}

function projectAll(w, h) {{
  const baseS = Math.min(w, h) * 0.42 * scale;
  const cy = Math.cos(rotY), sy = Math.sin(rotY), cx = Math.cos(rotX), sx = Math.sin(rotX);
  for (let i = 0; i < POINTS.length; i++) {{
    const x0 = curX[i], y0 = curY[i], z0 = mode3D ? curZ[i] : 0;
    if (!mode3D) {{
      scrX[i] = w / 2 + panX + x0 * baseS; scrY[i] = h / 2 + panY - y0 * baseS; scrDepth[i] = 1.0;
    }} else {{
      const x1 = x0 * cy - z0 * sy, z1 = x0 * sy + z0 * cy;
      const y2 = y0 * cx - z1 * sx, z2 = y0 * sx + z1 * cx;
      const persp = 3.2 / (3.2 + z2 + 1.5);
      scrX[i] = w / 2 + panX + x1 * baseS * persp;
      scrY[i] = h / 2 + panY - y2 * baseS * persp;
      scrDepth[i] = persp;
    }}
  }}
}}

function renderScene(targetCtx, w, h, solidWhiteBg = false) {{
  if (solidWhiteBg) {{
    targetCtx.fillStyle = '#ffffff';
    targetCtx.fillRect(0, 0, w, h);
  }} else {{
    targetCtx.clearRect(0, 0, w, h);
  }}
  projectAll(w, h);

  // Gravity orbit rings
  if (gravityOn && selectedIdx >= 0) {{
    const cx0 = scrX[selectedIdx], cy0 = scrY[selectedIdx];
    const baseS = Math.min(w, h) * 0.42 * scale * (mode3D ? scrDepth[selectedIdx] : 1.0);
    targetCtx.save();
    targetCtx.setLineDash([4, 5]);
    targetCtx.strokeStyle = 'rgba(79, 70, 229, 0.20)';
    targetCtx.lineWidth = 1.1;
    for (const simRing of [0.90, 0.80, 0.70]) {{
      const rad = Math.max(0.14, (1.0 - simRing) * 1.75) * baseS;
      targetCtx.beginPath(); targetCtx.arc(cx0, cy0, rad, 0, Math.PI * 2); targetCtx.stroke();
      if (showSimValues && rad > 26) {{
        targetCtx.font = '600 10px Inter, sans-serif';
        targetCtx.fillStyle = 'rgba(79, 70, 229, 0.6)';
        targetCtx.fillText(`${{Math.round(simRing * 100)}}% Orbit`, cx0 + 6, cy0 - rad + 12);
      }}
    }}
    targetCtx.restore();
  }}

  // 1. Global AI Similarity Constellation Network (default ON at 83%, alpha & width scaled by similarity!)
  if (showLines && showGlobalNet) {{
    for (let i = 0; i < POINTS.length; i++) {{
      if (!visibleCats.has(POINTS[i].c)) continue;
      const sx = scrX[i], sy = scrY[i];
      if (sx < -25 || sx > w + 25 || sy < -25 || sy > h + 25) continue;
      for (let m = 0; m < Math.min(6, POINTS[i].n.length); m++) {{
        const [ni, sim] = POINTS[i].n[m];
        if (sim < globalNetThresh || ni < i || !visibleCats.has(POINTS[ni].c)) continue;
        const t = Math.min(1, (sim - globalNetThresh) / Math.max(0.05, 0.96 - globalNetThresh));
        targetCtx.strokeStyle = `rgba(99, 102, 241, ${{(0.09 + t * 0.24).toFixed(3)}})`;
        targetCtx.lineWidth = 0.6 + t * 1.1;
        targetCtx.beginPath(); targetCtx.moveTo(sx, sy); targetCtx.lineTo(scrX[ni], scrY[ni]); targetCtx.stroke();
      }}
    }}
  }}

  // 2. True HECTOR SKOS Hierarchy Tree Edges (emerald green!)
  if (showLines && showSkosTree) {{
    targetCtx.strokeStyle = 'rgba(16, 185, 129, 0.34)';
    targetCtx.lineWidth = 1.05;
    targetCtx.beginPath();
    for (let i = 0; i < POINTS.length; i++) {{
      const hi = POINTS[i].h;
      if (hi < 0 || !visibleCats.has(POINTS[i].c) || !visibleCats.has(POINTS[hi].c)) continue;
      const sx = scrX[i], sy = scrY[i];
      if (sx < -25 || sx > w + 25 || sy < -25 || sy > h + 25) continue;
      targetCtx.moveTo(sx, sy); targetCtx.lineTo(scrX[hi], scrY[hi]);
    }}
    targetCtx.stroke();
  }}

  // 3. Selected concept Top-K neighbor lines + optional similarity % pills
  const selSlice = selectedIdx >= 0 ? POINTS[selectedIdx].n.slice(0, topKCount) : [];
  if (selectedIdx >= 0 && showLines) {{
    const sx = scrX[selectedIdx], sy = scrY[selectedIdx];
    for (const [ni, sim] of selSlice) {{
      const nx = scrX[ni], ny = scrY[ni];
      const isHov = (ni === hoveredIdx);
      targetCtx.strokeStyle = isHov ? 'rgba(79, 70, 229, 0.95)' : 'rgba(79, 70, 229, 0.52)';
      targetCtx.lineWidth = isHov ? 2.6 : 1.4;
      targetCtx.beginPath(); targetCtx.moveTo(sx, sy); targetCtx.lineTo(nx, ny); targetCtx.stroke();
      if (showSimValues) {{
        const mx = (sx + nx) / 2, my = (sy + ny) / 2;
        const pct = `${{Math.round(sim * 100)}}%`;
        targetCtx.font = '700 9.5px Inter, sans-serif';
        const tw = targetCtx.measureText(pct).width + 8;
        targetCtx.fillStyle = 'rgba(255, 255, 255, 0.93)';
        targetCtx.strokeStyle = '#c7d2fe';
        targetCtx.lineWidth = 1;
        targetCtx.beginPath(); targetCtx.roundRect(mx - tw / 2, my - 7, tw, 14, 7); targetCtx.fill(); targetCtx.stroke();
        targetCtx.fillStyle = '#4f46e5';
        targetCtx.fillText(pct, mx - tw / 2 + 4, my + 3);
      }}
    }}
  }}

  // 4. Semantic Bridge glowing path
  if (bridgePath.length >= 2) {{
    targetCtx.save();
    targetCtx.strokeStyle = '#f97316';
    targetCtx.lineWidth = 3.2;
    targetCtx.beginPath();
    for (let b = 0; b < bridgePath.length; b++) {{
      const idx = bridgePath[b];
      if (b === 0) targetCtx.moveTo(scrX[idx], scrY[idx]);
      else targetCtx.lineTo(scrX[idx], scrY[idx]);
    }}
    targetCtx.stroke();
    targetCtx.restore();
  }}

  // 5. Depth-sorted nodes
  if (mode3D) drawOrder.sort((a, b) => scrDepth[a] - scrDepth[b]);
  const selNbrSet = selectedIdx >= 0 ? new Set(selSlice.map(x => x[0])) : null;
  const bridgeSet = bridgePath.length ? new Set(bridgePath) : null;
  const visibleOnScreen = [];
  const baseR = Math.max(2.0, Math.min(6.0, 2.25 * Math.sqrt(scale))) * pointSizeMul;

  for (let k = 0; k < drawOrder.length; k++) {{
    const i = drawOrder[k];
    const p = POINTS[i];
    if (!visibleCats.has(p.c)) continue;
    const sx = scrX[i], sy = scrY[i];
    if (sx < -16 || sx > w + 16 || sy < -16 || sy > h + 16) continue;
    const d = scrDepth[i];
    let r = Math.max(1.3, baseR * (mode3D ? Math.pow(d, 1.08) : 1.0));
    if (corpusSizeMode) {{
      r = p.f > 0 ? Math.max(r * 1.15, (2.6 + Math.log2(p.f + 1) * 2.1) * pointSizeMul) : Math.max(1.1, r * 0.58);
    }}
    visibleOnScreen.push([i, sx, sy, d]);

    const isSel = (i === selectedIdx);
    const isNbr = selNbrSet && selNbrSet.has(i);
    const isBr = bridgeSet && bridgeSet.has(i);
    const isDimmed = (selectedIdx >= 0 && !isSel && !isNbr && !isBr) || (corpusSizeMode && p.f === 0 && !isSel && !isNbr);

    const fogFactor = mode3D ? (1.0 - depthFogStrength) + depthFogStrength * Math.max(0.18, Math.min(1.0, (d - 0.35) * 1.25)) : 1.0;
    let alpha = pointAlphaMul * fogFactor;
    if (isDimmed) alpha *= (gravityOn ? 0.16 : 0.25);
    if (isSel || isNbr || isBr) alpha = 1.0;
    targetCtx.globalAlpha = Math.max(0.05, Math.min(1.0, alpha));

    targetCtx.beginPath();
    targetCtx.arc(sx, sy, isSel ? r + 4 : (isBr || isNbr || i === hoveredIdx ? r + 1.8 : r), 0, Math.PI * 2);
    targetCtx.fillStyle = isSel ? '#4f46e5' : (isBr ? '#f97316' : (COLORS[p.c] || '#64748b'));
    targetCtx.fill();
    if (isSel || isBr) {{
      targetCtx.strokeStyle = '#ffffff'; targetCtx.lineWidth = 2.4; targetCtx.stroke();
    }} else if (isNbr) {{
      targetCtx.strokeStyle = '#ffffff'; targetCtx.lineWidth = 1.3; targetCtx.stroke();
    }}
  }}
  targetCtx.globalAlpha = 1.0;

  // 6. Floating 3D Cluster Region Titles (fade out smoothly as you zoom in!)
  if (showClusters && !gravityOn && scale < 2.4) {{
    const cAlpha = Math.max(0, Math.min(0.85, (2.4 - scale) / 1.2));
    targetCtx.save();
    targetCtx.globalAlpha = cAlpha;
    targetCtx.font = '700 12px Inter, sans-serif';
    for (const cl of CLUSTERS) {{
      if (!visibleCats.has(cl.c)) continue;
      const [cx1, cy1] = projectPoint(cl.x, cl.y, cl.z, w, h);
      if (cx1 < 20 || cx1 > w - 20 || cy1 < 20 || cy1 > h - 20) continue;
      const tw = targetCtx.measureText(cl.l).width + 14;
      targetCtx.fillStyle = 'rgba(255, 255, 255, 0.82)';
      targetCtx.strokeStyle = 'rgba(203, 213, 225, 0.85)';
      targetCtx.lineWidth = 1;
      targetCtx.beginPath(); targetCtx.roundRect(cx1 - tw / 2, cy1 - 11, tw, 22, 11); targetCtx.fill(); targetCtx.stroke();
      targetCtx.fillStyle = COLORS[cl.c] || '#334155';
      targetCtx.fillText(cl.l, cx1 - tw / 2 + 7, cy1 + 4);
    }}
    targetCtx.restore();
  }}

  // 7. Automatic collision-free LOD labels when zoomed in
  if (autoLabels && (scale >= 2.2 || visibleOnScreen.length <= 150)) {{
    targetCtx.font = '500 11px Inter, sans-serif';
    const placed = [];
    for (let j = visibleOnScreen.length - 1; j >= 0 && placed.length < 75; j--) {{
      const [i, sx, sy] = visibleOnScreen[j];
      if (i === selectedIdx || (selNbrSet && selNbrSet.has(i)) || (bridgeSet && bridgeSet.has(i))) continue;
      if (selectedIdx >= 0 && gravityOn) continue;
      const lbl = corpusSizeMode && POINTS[i].f > 0 ? `${{POINTS[i].t}} (${{POINTS[i].f}})` : POINTS[i].t;
      const tw = targetCtx.measureText(lbl).width + 10;
      const box = [sx + 7, sy - 9, sx + 7 + tw, sy + 8];
      let overlaps = false;
      for (const b of placed) {{
        if (!(box[2] < b[0] || box[0] > b[2] || box[3] < b[1] || box[1] > b[3])) {{ overlaps = true; break; }}
      }}
      if (overlaps) continue;
      placed.push(box);
      targetCtx.fillStyle = 'rgba(255, 255, 255, 0.88)';
      targetCtx.strokeStyle = '#e2e8f0';
      targetCtx.lineWidth = 1;
      targetCtx.beginPath(); targetCtx.roundRect(box[0], box[1], tw, 17, 5); targetCtx.fill(); targetCtx.stroke();
      targetCtx.fillStyle = '#334155';
      targetCtx.fillText(lbl, sx + 12, sy + 3);
    }}
  }}

  // 8. Foreground labels for Bridge & Selected + Neighbors
  const fgList = [];
  if (bridgePath.length) bridgePath.forEach(idx => fgList.push([idx, null, 'bridge']));
  if (selectedIdx >= 0) {{
    fgList.push([selectedIdx, 1.0, 'sel']);
    selSlice.forEach(([ni, sim]) => fgList.push([ni, sim, 'nbr']));
  }}
  if (fgList.length) {{
    targetCtx.font = '600 11.5px Inter, sans-serif';
    for (const [idx, sim, kind] of fgList) {{
      const pt = POINTS[idx];
      const lx = scrX[idx], ly = scrY[idx];
      const lbl = (kind === 'nbr' && showSimValues && sim !== null) ? `${{pt.t}} (${{Math.round(sim * 100)}}%)` : pt.t;
      const tw = targetCtx.measureText(lbl).width + 12;
      targetCtx.fillStyle = kind === 'sel' ? '#4f46e5' : (kind === 'bridge' ? '#f97316' : 'rgba(255,255,255,0.95)');
      targetCtx.strokeStyle = kind === 'sel' ? '#4f46e5' : (kind === 'bridge' ? '#ea580c' : '#cbd5e1');
      targetCtx.lineWidth = 1;
      targetCtx.beginPath(); targetCtx.roundRect(lx + 8, ly - 10, tw, 20, 6); targetCtx.fill(); targetCtx.stroke();
      targetCtx.fillStyle = (kind === 'sel' || kind === 'bridge') ? '#ffffff' : '#0f172a';
      targetCtx.fillText(lbl, lx + 14, ly + 4);
    }}
  }}
}}

function draw() {{ renderScene(ctx, canvas.clientWidth, canvas.clientHeight, false); }}

function exportRetinaPng() {{
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const off = document.createElement('canvas');
  off.width = w * 2; off.height = h * 2;
  const octx = off.getContext('2d');
  octx.setTransform(2, 0, 0, 2, 0, 0);
  renderScene(octx, w, h, true);
  const a = document.createElement('a');
  a.download = `hector_semantic_space_${{mode3D ? '3d' : '2d'}}.png`;
  a.href = off.toDataURL('image/png');
  a.click();
}}

// Shortest semantic path (Dijkstra on -log(sim))
function findSemanticBridge(startIdx, endIdx) {{
  const n = POINTS.length;
  const dist = new Float32Array(n).fill(Infinity);
  const prev = new Int32Array(n).fill(-1);
  const used = new Uint8Array(n);
  dist[startIdx] = 0;
  for (let step = 0; step < 600; step++) {{
    let u = -1, best = Infinity;
    for (let i = 0; i < n; i++) if (!used[i] && dist[i] < best) {{ best = dist[i]; u = i; }}
    if (u === -1 || u === endIdx) break;
    used[u] = 1;
    for (const [v, sim] of adj[u]) {{
      const w = Math.max(0.01, 1.0 - sim);
      if (dist[u] + w < dist[v]) {{ dist[v] = dist[u] + w; prev[v] = u; }}
    }}
  }}
  if (prev[endIdx] === -1 && startIdx !== endIdx) return [];
  const path = [];
  for (let cur = endIdx; cur !== -1; cur = prev[cur]) path.push(cur);
  return path.reverse();
}}

function renderBridgePanel() {{
  if (!bridgeMode) {{ bridgeEl.style.display = 'none'; return; }}
  bridgeEl.style.display = 'block';
  const aTxt = bridgeA >= 0 ? `<strong>${{POINTS[bridgeA].t}}</strong>` : '<em>1. Begriff anklicken…</em>';
  const bTxt = bridgeB >= 0 ? `<strong>${{POINTS[bridgeB].t}}</strong>` : '<em>2. Begriff anklicken…</em>';
  let h = `<div style="font-weight:700;color:#3730a3;margin-bottom:4px;">🌉 Semantische Brücke</div>`;
  h += `<div style="font-size:11.5px;">A: ${{aTxt}} &nbsp;→&nbsp; B: ${{bTxt}}</div>`;
  if (bridgePath.length >= 2) {{
    h += `<div style="margin-top:6px;font-size:11.5px;color:#1e1b4b;line-height:1.5;"><strong>Pfad (${{bridgePath.length - 1}} Schritte):</strong><br>${{bridgePath.map(i => POINTS[i].t).join(' → ')}}</div>`;
  }} else if (bridgeA >= 0 && bridgeB >= 0) {{
    h += `<div style="margin-top:5px;font-size:11px;color:#b91c1c;">Kein direkter Top-25-Pfad verbunden.</div>`;
  }}
  bridgeEl.innerHTML = h;
}}

// Controls
function zoomAtPoint(factor, mx, my) {{
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const oldScale = scale, newScale = Math.max(0.45, Math.min(180, scale * factor));
  const ratio = newScale / oldScale;
  panX = (mx - w / 2) - (mx - w / 2 - panX) * ratio;
  panY = (my - h / 2) - (my - h / 2 - panY) * ratio;
  scale = newScale; draw();
}}
function toggleMode3D() {{
  mode3D = !mode3D;
  const b = document.getElementById('btnMode3D'); b.innerText = mode3D ? '🧊 3D' : '🗺️ 2D'; b.classList.toggle('active', mode3D);
  draw();
}}
function toggleGravity() {{
  gravityOn = !gravityOn;
  const b = document.getElementById('btnGravity'); b.classList.toggle('active', gravityOn);
  if (gravityOn && selectedIdx < 0) {{
    const tsIdx = POINTS.findIndex(p => p.t.toLowerCase() === 'terra sigillata');
    selectPoint(tsIdx >= 0 ? tsIdx : 0, true); return;
  }}
  if (gravityOn) {{ panX = 0; panY = 0; scale = Math.max(scale, 1.5); }}
  computeGravityTargets();
}}
function toggleGlobalNet() {{ showGlobalNet = !showGlobalNet; document.getElementById('btnGlobalNet').classList.toggle('active', showGlobalNet); draw(); }}
function toggleSkosTree() {{ showSkosTree = !showSkosTree; document.getElementById('btnSkosTree').classList.toggle('active', showSkosTree); draw(); }}
function toggleCorpusSize() {{ corpusSizeMode = !corpusSizeMode; document.getElementById('btnCorpus').classList.toggle('active', corpusSizeMode); draw(); }}
function toggleBridgeMode() {{
  bridgeMode = !bridgeMode;
  document.getElementById('btnBridge').classList.toggle('active', bridgeMode);
  if (!bridgeMode) {{ bridgeA = -1; bridgeB = -1; bridgePath = []; }}
  renderBridgePanel(); draw();
}}
function toggleOptikPopover() {{
  const el = document.getElementById('optikPopover');
  const open = el.style.display === 'flex';
  el.style.display = open ? 'none' : 'flex';
  document.getElementById('btnOptik').classList.toggle('active', !open);
}}
function toggleAutoOrbit() {{
  autoOrbit = !autoOrbit; document.getElementById('btnOrbit').classList.toggle('active', autoOrbit);
  if (autoOrbit && !mode3D) toggleMode3D();
  if (autoOrbit) startAnim();
}}
function setPointSize(v) {{ pointSizeMul = v / 100; document.getElementById('lblPtSize').innerText = pointSizeMul.toFixed(1) + '×'; draw(); }}
function setPointAlpha(v) {{ pointAlphaMul = v / 100; document.getElementById('lblPtAlpha').innerText = v + '%'; draw(); }}
function setDepthFog(v) {{ depthFogStrength = v / 100; document.getElementById('lblFog').innerText = v + '%'; draw(); }}
function setNetThresh(v) {{ globalNetThresh = v / 100; document.getElementById('lblNetThresh').innerText = v + '%'; draw(); }}
function setTopK(v) {{ topKCount = parseInt(v, 10); document.getElementById('lblTopK').innerText = v; if (gravityOn) computeGravityTargets(); else draw(); }}

function selectPoint(idx, centerOn = true) {{
  if (bridgeMode) {{
    if (bridgeA < 0 || bridgeB >= 0) {{ bridgeA = idx; bridgeB = -1; bridgePath = []; }}
    else {{ bridgeB = idx; bridgePath = findSemanticBridge(bridgeA, bridgeB); }}
    renderBridgePanel();
  }}
  selectedIdx = idx;
  const p = POINTS[idx];
  if (gravityOn) {{ panX = 0; panY = 0; scale = Math.max(scale, 1.6); computeGravityTargets(); }}
  else if (centerOn && !mode3D) {{
    const w = canvas.clientWidth, h = canvas.clientHeight;
    scale = Math.max(scale, 3.8);
    const s = Math.min(w, h) * 0.42 * scale;
    panX = -p.x * s; panY = p.y * s;
  }}
  const skosUrl = 'https://vocabs.bcdh.uni-bonn.de/hector/de/page/?uri=' + encodeURIComponent(p.u);
  const freqTxt = p.f > 0 ? ` · <strong style="color:#0d9488">${{p.f}}× in BJB</strong>` : '';
  let html = `<div style="font-weight:700;font-size:14px;color:var(--text);">${{p.t}}</div>`;
  if (p.p) html += `<div style="font-size:10.5px;color:#475569;margin-top:2px;line-height:1.35;">${{p.p}}</div>`;
  html += `<div style="font-size:11px;color:var(--muted);margin:4px 0 9px;display:flex;justify-content:space-between;align-items:center;"><span>${{p.c}}${{freqTxt}}</span><a href="${{skosUrl}}" target="_blank" style="color:var(--accent);font-weight:600;text-decoration:none;">HECTOR ↗</a></div>`;
  html += `<div style="font-weight:600;font-size:10.5px;text-transform:uppercase;letter-spacing:0.04em;color:var(--muted);margin-bottom:4px;">Top-${{topKCount}} Nachbarn (3.072-D Cosine)</div>`;
  for (const [ni, sim] of p.n.slice(0, topKCount)) {{
    const np = POINTS[ni];
    html += `<div class="nbr-row" onclick="selectPoint(${{ni}}, true)"><span>${{np.t}} <small style="color:var(--muted)">(${{np.c}})</small></span><span class="sim-pill">${{Math.round(sim*100)}}%</span></div>`;
  }}
  detailEl.innerHTML = html;
  detailEl.style.display = 'block';
  draw();
}}

function findNearestScreen(mx, my) {{
  let best = -1, bestD = 169;
  for (let i = 0; i < POINTS.length; i++) {{
    if (!visibleCats.has(POINTS[i].c)) continue;
    const d = (scrX[i] - mx) ** 2 + (scrY[i] - my) ** 2;
    if (d < bestD) {{ bestD = d; best = i; }}
  }}
  return best;
}}

canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('mousedown', e => {{
  dragging = true; movedDuringDrag = false;
  panMode = (!mode3D || e.button === 2 || e.shiftKey);
  lastX = e.clientX; lastY = e.clientY;
}});
window.addEventListener('mouseup', () => dragging = false);
canvas.addEventListener('mousemove', e => {{
  const rect = canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  if (dragging) {{
    const dx = e.clientX - lastX, dy = e.clientY - lastY;
    if (Math.abs(dx) + Math.abs(dy) > 2) movedDuringDrag = true;
    if (panMode) {{ panX += dx; panY += dy; }}
    else {{ rotY += dx * 0.007; rotX = Math.max(-1.45, Math.min(1.45, rotX + dy * 0.007)); }}
    lastX = e.clientX; lastY = e.clientY;
    draw(); return;
  }}
  const hit = findNearestScreen(mx, my);
  if (hit !== hoveredIdx) {{ hoveredIdx = hit; draw(); }}
  if (hit >= 0) {{
    const p = POINTS[hit];
    const fStr = p.f > 0 ? ` · ${{p.f}}× in BJB` : '';
    tooltip.style.display = 'block';
    tooltip.style.left = (mx + 14) + 'px';
    tooltip.style.top = (my - 10) + 'px';
    tooltip.innerHTML = `<div style="font-weight:700;">${{p.t}}</div><div style="font-size:11px;color:var(--muted);margin-top:2px;">${{p.c}}${{fStr}}${{p.p ? ' · ' + p.p : ''}}</div>`;
  }} else {{ tooltip.style.display = 'none'; }}
}});
canvas.addEventListener('click', e => {{
  if (movedDuringDrag) return;
  const rect = canvas.getBoundingClientRect();
  const hit = findNearestScreen(e.clientX - rect.left, e.clientY - rect.top);
  if (hit >= 0) selectPoint(hit, false);
}});
canvas.addEventListener('dblclick', e => {{
  const rect = canvas.getBoundingClientRect();
  zoomAtPoint(1.9, e.clientX - rect.left, e.clientY - rect.top);
}});
canvas.addEventListener('wheel', e => {{
  e.preventDefault();
  const rect = canvas.getBoundingClientRect();
  zoomAtPoint(e.deltaY < 0 ? 1.2 : 0.83, e.clientX - rect.left, e.clientY - rect.top);
}}, {{ passive: false }});

function resetView() {{
  scale = 1.0; panX = 0; panY = 0; rotY = 0.42; rotX = 0.24;
  selectedIdx = -1; detailEl.style.display = 'none';
  bridgeA = -1; bridgeB = -1; bridgePath = []; renderBridgePanel();
  if (gravityOn) toggleGravity();
  draw();
}}

document.querySelectorAll('.filters input').forEach(cb => cb.addEventListener('change', () => {{
  if (cb.checked) visibleCats.add(cb.dataset.cat); else visibleCats.delete(cb.dataset.cat);
  draw();
}}));

function renderSearch() {{
  const q = searchBox.value.trim().toLowerCase();
  resultsEl.innerHTML = '';
  const matches = [];
  for (let i = 0; i < POINTS.length; i++) {{
    if (!q || POINTS[i].t.toLowerCase().includes(q) || (POINTS[i].p || '').toLowerCase().includes(q)) matches.push(i);
    if (matches.length >= 60) break;
  }}
  for (const idx of matches) {{
    const p = POINTS[idx];
    const div = document.createElement('div');
    div.className = 'item' + (idx === selectedIdx ? ' sel' : '');
    const fTag = p.f > 0 ? ` <span style="color:#0d9488;font-weight:600;">· ${{p.f}}×</span>` : '';
    div.innerHTML = `<div style="font-weight:600;">${{p.t}}${{fTag}}</div><div class="item-cat">${{p.c}}${{p.p ? ' · ' + p.p : ''}}</div>`;
    div.onclick = () => selectPoint(idx, true);
    resultsEl.appendChild(div);
  }}
}}
searchBox.addEventListener('input', renderSearch);
renderSearch();
resize();
</script>
</body>
</html>"""

    out_html.write_text(html_tpl, encoding="utf-8")
    return out_html, saved_png
