"""Standalone English SKOS Embedding & Hierarchy Viewer Builder.

Compiles a zero-dependency, single-file Bright-Mode 3D HTML5 application
(`skos_embedding_viewer.html`) preloaded with the official HECTOR 3D semantic
space (4,558 concepts, gemini-embedding-001 -> PCA(50) + 3D t-SNE) and capable
of loading ANY external Skosmos REST URL or local SKOS Turtle (.ttl) file
directly in the browser.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np

from .config import get_project_root
from .embeddings import DEFAULT_EMBEDDING_MODEL, get_embeddings_cache_path


def _prepare_preloaded_dataset(
    npz_path: Path,
    root: Path,
    perplexity: float = 35.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Compute 3D t-SNE coordinates, Top-25 cosine neighbors, SKOS parent links, BJB frequencies, and cluster centroids."""
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE

    data = np.load(npz_path, allow_pickle=True)
    vecs = data["vectors"].astype(np.float32)
    terms = [str(t) for t in data["terms"]]
    cats = [str(c) for c in data["categories"]]
    uris = [str(u) for u in data["uris"]]
    paths = [str(p) for p in data["paths"]] if "paths" in data else [""] * len(terms)
    model_name = str(data["model"][0]) if "model" in data else DEFAULT_EMBEDDING_MODEL
    n = len(terms)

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

    c_min, c_max = coords3d.min(axis=0), coords3d.max(axis=0)
    span = np.where((c_max - c_min) == 0, 1.0, c_max - c_min)
    norm_xyz = 2.0 * (coords3d - c_min) / span - 1.0

    sim_mat = vecs @ vecs.T
    np.fill_diagonal(sim_mat, -1.0)
    top_k = min(25, max(1, n - 1))
    top_idx = np.argpartition(-sim_mat, top_k, axis=1)[:, :top_k]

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

    term_to_idx = {t.lower(): i for i, t in enumerate(terms)}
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
            cand = term_to_idx.get(seg.lower())
            if cand is not None and cand != i:
                parent_idx = cand
                break
        if p_parts:
            c_lbl = p_parts[1] if len(p_parts) >= 2 else p_parts[0]
            cluster_buckets.setdefault(c_lbl, []).append(i)

        points.append({
            "t": terms[i],
            "c": cats[i],
            "u": uris[i],
            "p": paths[i],
            "x": round(float(norm_xyz[i, 0]), 4),
            "y": round(float(norm_xyz[i, 1]), 4),
            "z": round(float(norm_xyz[i, 2]), 4),
            "h": parent_idx,
            "f": bjb_freq.get(terms[i].lower(), 0),
            "n": nbrs,
        })

    clusters: list[dict[str, Any]] = []
    for lbl, idxs in sorted(cluster_buckets.items(), key=lambda kv: -len(kv[1]))[:16]:
        if len(idxs) < 35:
            continue
        ctr = norm_xyz[idxs].mean(axis=0)
        clusters.append({
            "l": lbl,
            "c": cats[idxs[0]],
            "k": len(idxs),
            "x": round(float(ctr[0]), 4),
            "y": round(float(ctr[1]), 4),
            "z": round(float(ctr[2]), 4),
        })

    return points, clusters, model_name


def build_skos_viewer(
    npz_path: str | Path | None = None,
    html_out: str | Path | None = None,
    *,
    perplexity: float = 35.0,
) -> Path:
    """Build the standalone English SKOS Embedding & Hierarchy Viewer HTML application."""
    root = get_project_root()
    src = Path(npz_path) if npz_path else get_embeddings_cache_path(root)
    if not src.is_file():
        raise FileNotFoundError(f"Embedding index not found: {src}. Run `build-embeddings` first.")

    out_path = Path(html_out) if html_out else (root / "skos_embedding_viewer.html")
    points, clusters, model_name = _prepare_preloaded_dataset(src, root, perplexity=perplexity)

    points_json = json.dumps(points, ensure_ascii=False, separators=(",", ":"))
    clusters_json = json.dumps(clusters, ensure_ascii=False, separators=(",", ":"))
    n_concepts = len(points)

    html = _VIEWER_TEMPLATE
    html = html.replace("__POINTS_JSON__", points_json)
    html = html.replace("__CLUSTERS_JSON__", clusters_json)
    html = html.replace("__MODEL_NAME__", model_name)
    html = html.replace("__CONCEPT_COUNT__", f"{n_concepts:,}")

    out_path.write_text(html, encoding="utf-8")
    return out_path


_VIEWER_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SKOS Semantic &amp; Hierarchy Explorer</title>
<style>
  :root {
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
    --shadow-md: 0 12px 34px rgba(15, 23, 42, 0.10);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
  body { display: flex; height: 100vh; background: radial-gradient(circle at 58% 45%, #ffffff 0%, #f1f5f9 100%); color: var(--text); overflow: hidden; }
  #sidebar {
    width: 356px; background: var(--surface); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border-right: 1px solid var(--border); display: flex; flex-direction: column; padding: 18px 16px; gap: 11px; z-index: 10;
    box-shadow: 4px 0 24px rgba(15, 23, 42, 0.04);
  }
  .brand { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  h1 { font-size: 15px; font-weight: 700; letter-spacing: -0.02em; color: var(--text); display: flex; align-items: center; gap: 7px; }
  .badge-count { font-size: 11px; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 2px 8px; border-radius: 999px; white-space: nowrap; }
  .source-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 7px 10px;
    border-radius: 10px; background: #f8fafc; border: 1px solid var(--border); font-size: 11.5px;
  }
  .source-name { font-weight: 600; color: #334155; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .btn-mini {
    background: var(--surface-solid); color: var(--text); border: 1px solid var(--border-strong); border-radius: 7px;
    padding: 4px 8px; font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: all 0.12s ease;
  }
  .btn-mini:hover { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  input[type=text], input[type=password], select {
    width: 100%; padding: 8px 11px; border-radius: 9px; border: 1px solid var(--border-strong);
    background: var(--surface-solid); color: var(--text); font-size: 12.5px; outline: none; transition: all 0.15s ease;
    box-shadow: var(--shadow-sm);
  }
  input[type=text]:focus, input[type=password]:focus, select:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.12); }
  .filters { display: flex; flex-wrap: wrap; gap: 6px; font-size: 11.5px; }
  .pill {
    display: inline-flex; align-items: center; gap: 5px; padding: 4px 9px; border-radius: 999px;
    background: var(--surface-solid); border: 1px solid var(--border); cursor: pointer; font-weight: 500;
    transition: all 0.14s ease; box-shadow: var(--shadow-sm); user-select: none;
  }
  .pill:hover { border-color: var(--border-strong); background: #f8fafc; }
  .pill input { accent-color: var(--accent); }
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  #bridgePanel { display: none; background: #eef2ff; border: 1px solid #c7d2fe; border-radius: 11px; padding: 10px 12px; font-size: 12px; }
  #detail {
    background: var(--surface-solid); border: 1px solid var(--border); border-radius: 12px;
    padding: 11px 13px; font-size: 12px; display: none; box-shadow: var(--shadow-sm); max-height: 40vh; overflow-y: auto;
  }
  .nbr-row { display: flex; justify-content: space-between; align-items: center; padding: 4px 6px; border-radius: 6px; cursor: pointer; transition: background 0.12s ease; }
  .nbr-row:hover { background: var(--accent-soft); }
  .sim-pill { font-size: 10.5px; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 1px 6px; border-radius: 999px; }
  #results { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 5px; padding-right: 2px; }
  .item { padding: 8px 11px; border-radius: 9px; background: var(--surface-solid); border: 1px solid var(--border); cursor: pointer; font-size: 12.5px; transition: all 0.12s ease; }
  .item:hover { border-color: var(--border-strong); transform: translateY(-1px); box-shadow: var(--shadow-sm); }
  .item.sel { border-color: var(--accent); background: var(--accent-soft); }
  .item-cat { font-size: 10.5px; color: var(--muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  #canvasWrap { flex: 1; position: relative; }
  canvas { width: 100%; height: 100%; display: block; cursor: grab; }
  canvas:active { cursor: grabbing; }
  #tooltip {
    position: absolute; pointer-events: none; background: rgba(255, 255, 255, 0.96); backdrop-filter: blur(10px);
    border: 1px solid var(--border-strong); padding: 8px 12px; border-radius: 10px; font-size: 12px;
    color: var(--text); display: none; box-shadow: var(--shadow-md); max-width: 320px; z-index: 20;
  }
  .controls {
    position: absolute; top: 14px; right: 16px; display: flex; gap: 5px; flex-wrap: wrap; max-width: 72vw; justify-content: flex-end;
    background: var(--surface); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    padding: 6px; border-radius: 14px; border: 1px solid var(--border); box-shadow: var(--shadow-md); z-index: 15;
  }
  .ctrl-btn {
    background: var(--surface-solid); color: var(--text); border: 1px solid var(--border); border-radius: 8px;
    padding: 5px 9px; font-size: 11.5px; font-weight: 600; cursor: pointer; transition: all 0.14s ease;
    display: inline-flex; align-items: center; gap: 4px;
  }
  .ctrl-btn:hover { background: #f1f5f9; border-color: var(--border-strong); }
  .ctrl-btn.active { background: #0f172a; color: #ffffff; border-color: #0f172a; }
  #optikPopover {
    position: absolute; top: 62px; right: 16px; width: 292px; display: none; flex-direction: column; gap: 10px;
    background: rgba(255, 255, 255, 0.96); backdrop-filter: blur(18px); border: 1px solid var(--border-strong);
    border-radius: 14px; padding: 14px 15px; box-shadow: var(--shadow-md); z-index: 25; font-size: 12px;
  }
  .opt-row { display: flex; flex-direction: column; gap: 4px; }
  .opt-head { display: flex; justify-content: space-between; font-size: 11.5px; font-weight: 600; color: #334155; }
  .opt-row input[type=range] { width: 100%; accent-color: var(--accent); }
  .opt-toggles { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; padding-top: 6px; border-top: 1px solid var(--border); }
  .opt-chk { display: flex; align-items: center; gap: 6px; font-size: 11.5px; cursor: pointer; color: #334155; font-weight: 500; }
  .opt-chk input { accent-color: var(--accent); }
  .hint-bar {
    position: absolute; bottom: 14px; right: 16px; font-size: 11px; color: var(--muted);
    background: var(--surface); backdrop-filter: blur(10px); padding: 5px 12px; border-radius: 999px;
    border: 1px solid var(--border); box-shadow: var(--shadow-sm);
  }
  /* Modals */
  .modal-bg {
    position: fixed; inset: 0; background: rgba(15, 23, 42, 0.42); backdrop-filter: blur(5px);
    display: none; align-items: center; justify-content: center; z-index: 100; padding: 20px;
  }
  .modal-bg.open { display: flex; }
  .modal-box {
    background: #ffffff; border: 1px solid var(--border); border-radius: 16px; box-shadow: var(--shadow-md);
    width: 680px; max-width: 96vw; max-height: 88vh; display: flex; flex-direction: column; overflow: hidden;
  }
  .modal-hdr { padding: 16px 20px; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; }
  .modal-hdr h2 { font-size: 16px; font-weight: 700; }
  .modal-bdy { padding: 18px 20px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; font-size: 13px; line-height: 1.6; color: #334155; }
  .modal-bdy h3 { font-size: 14px; font-weight: 700; color: var(--text); margin-top: 8px; }
  .modal-bdy code { background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 12px; color: #0f172a; }
  .modal-ftr { padding: 12px 20px; border-top: 1px solid var(--border); display: flex; justify-content: flex-end; gap: 8px; background: #f8fafc; }
  .card-panel { border: 1px solid var(--border); border-radius: 12px; padding: 13px 15px; background: #f8fafc; display: flex; flex-direction: column; gap: 9px; }
  .btn-primary { background: #0f172a; color: #ffffff; border: none; border-radius: 9px; padding: 8px 14px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
  .btn-primary:hover { background: #1e293b; }
  .btn-secondary { background: #ffffff; color: var(--text); border: 1px solid var(--border-strong); border-radius: 9px; padding: 8px 14px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
  .btn-secondary:hover { background: #f1f5f9; }
  .status-log { font-size: 11.5px; color: var(--accent); background: var(--accent-soft); padding: 8px 10px; border-radius: 8px; display: none; }
</style>
</head>
<body>
<div id="sidebar">
  <div>
    <div class="brand">
      <h1>✨ SKOS Semantic Explorer</h1>
      <span class="badge-count" id="conceptCountBadge">__CONCEPT_COUNT__</span>
    </div>
    <div style="font-size:11.5px; color:var(--muted); margin-top:3px; line-height:1.45;">
      Interactive 3D semantic embedding space, gravity orbits &amp; SKOS taxonomy inspector.
    </div>
  </div>

  <div class="source-bar">
    <span class="source-name" id="activeSourceLabel" title="Preloaded HECTOR vocabulary">🌐 HECTOR (__MODEL_NAME__)</span>
    <div style="display:flex; gap:4px;">
      <button class="btn-mini" onclick="openModal('loaderModal')" title="Load a Skosmos URL or local .ttl file">📂 Load</button>
      <button class="btn-mini" onclick="openModal('manualModal')" title="Open scientific manual &amp; methodology">📖 Manual</button>
    </div>
  </div>

  <input type="text" id="searchBox" placeholder="Search concepts or hierarchy path (e.g. Alzei 27, Hypokaustum)...">

  <div class="filters" id="categoryFilters"></div>
  <div id="bridgePanel"></div>
  <div id="detail"></div>
  <div id="results"></div>
</div>

<div id="canvasWrap">
  <canvas id="mapCanvas"></canvas>
  <div id="tooltip"></div>

  <div class="controls">
    <button class="ctrl-btn active" onclick="toggleMode3D()" id="btnMode3D" title="Switch between 3D space and 2D projection">🧊 3D</button>
    <button class="ctrl-btn" onclick="toggleGravity()" id="btnGravity" title="Gravity Model: pull top semantic neighbors onto concentric 3D similarity orbits">🌌 Gravity</button>
    <button class="ctrl-btn active" onclick="toggleGlobalNet()" id="btnGlobalNet" title="Toggle semantic similarity constellation edges">🟣 AI Net</button>
    <button class="ctrl-btn" onclick="toggleSkosTree()" id="btnSkosTree" title="Overlay explicit SKOS broader/narrower hierarchy edges">🌳 SKOS Tree</button>
    <button class="ctrl-btn" onclick="toggleCorpusSize()" id="btnCorpus" title="Scale node size by empirical corpus frequency (when available)">📊 Corpus</button>
    <button class="ctrl-btn" onclick="toggleBridgeMode()" id="btnBridge" title="Find shortest semantic path between two concepts">🌉 Bridge</button>
    <button class="ctrl-btn" onclick="toggleOptikPopover()" id="btnOptik" title="Node size, opacity, depth fog, thresholds &amp; labels">⚙️ Display</button>
    <button class="ctrl-btn" onclick="toggleAutoOrbit()" id="btnOrbit" title="Smooth automatic 3D camera rotation">🔄 Orbit</button>
    <button class="ctrl-btn" onclick="exportRetinaPng()" title="Export clean 2x Retina PNG figure (no UI chrome)">📸 PNG</button>
    <button class="ctrl-btn" onclick="resetView()" title="Reset camera &amp; selection">⟲</button>
  </div>

  <!-- Display & Physics Settings Popover -->
  <div id="optikPopover">
    <div style="display:flex; justify-content:space-between; align-items:center; font-weight:700; font-size:13px;">
      <span>⚙️ Display &amp; Physics</span>
      <button type="button" onclick="toggleOptikPopover()" style="background:none;border:none;cursor:pointer;color:var(--muted);font-size:13px;">✕</button>
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>Node Size</span><span id="lblPtSize">1.0×</span></div>
      <input type="range" min="40" max="260" value="100" oninput="setPointSize(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>Node Opacity</span><span id="lblPtAlpha">88%</span></div>
      <input type="range" min="15" max="100" value="88" oninput="setPointAlpha(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>3D Depth Fog</span><span id="lblFog">65%</span></div>
      <input type="range" min="0" max="100" value="65" oninput="setDepthFog(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>AI Network Threshold</span><span id="lblNetThresh">83%</span></div>
      <input type="range" min="50" max="96" value="83" oninput="setNetThresh(this.value)">
    </div>
    <div class="opt-row">
      <div class="opt-head"><span>Neighbors / Orbit (Top-K)</span><span id="lblTopK">12</span></div>
      <input type="range" min="5" max="25" value="12" oninput="setTopK(this.value)">
    </div>
    <div class="opt-toggles">
      <label class="opt-chk"><input type="checkbox" checked onchange="showLines=this.checked;draw();"> 🔗 Edges</label>
      <label class="opt-chk"><input type="checkbox" checked onchange="showSimValues=this.checked;draw();"> % Scores</label>
      <label class="opt-chk"><input type="checkbox" checked onchange="autoLabels=this.checked;draw();"> 🏷️ Labels</label>
      <label class="opt-chk"><input type="checkbox" checked onchange="showClusters=this.checked;draw();"> 🧭 Clusters</label>
    </div>
  </div>

  <div class="hint-bar" id="hintBar">3D: Drag = Rotate · Right-Click / Shift+Drag = Pan · Scroll = Free Zoom · Click = Focus</div>
</div>

<!-- MODAL 1: Load Skosmos URL or Local .ttl File -->
<div class="modal-bg" id="loaderModal" onclick="if(event.target===this) closeModal('loaderModal')">
  <div class="modal-box">
    <div class="modal-hdr">
      <h2>📂 Load SKOS Vocabulary (Skosmos URL or Local .ttl)</h2>
      <button class="btn-mini" onclick="closeModal('loaderModal')">✕</button>
    </div>
    <div class="modal-bdy">
      <div class="card-panel">
        <div style="font-weight:700; color:var(--text);">🌐 Option A: Live Skosmos Server URL</div>
        <div style="font-size:12px; color:var(--muted);">
          Paste any Skosmos web page URL (e.g. <code>https://vocabs.bcdh.uni-bonn.de/hector/de/</code>) or REST v1 endpoint. Requires CORS enabled on the Skosmos server.
        </div>
        <div style="display:flex; gap:8px;">
          <input type="text" id="skosmosUrlInput" value="https://vocabs.bcdh.uni-bonn.de/hector/de/" placeholder="https://vocabs.example.org/vocab/en/" style="flex:1;">
          <select id="skosmosLangSelect" style="width:92px;">
            <option value="de" selected>de</option>
            <option value="en">en</option>
            <option value="nl">nl</option>
            <option value="fr">fr</option>
          </select>
        </div>
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <label style="font-size:11.5px; color:var(--muted);">Max concepts: <input type="number" id="skosmosMaxInput" value="1500" min="50" max="10000" style="width:74px; padding:3px 6px; border:1px solid var(--border-strong); border-radius:6px;"></label>
          <button class="btn-primary" onclick="loadFromSkosmosUrl()">🌐 Fetch from Skosmos &amp; Visualize</button>
        </div>
      </div>

      <div class="card-panel">
        <div style="font-weight:700; color:var(--text);">📄 Option B: Local SKOS Turtle (<code>.ttl</code>) File</div>
        <div style="font-size:12px; color:var(--muted);">
          Parse any standard RDF/Turtle SKOS thesaurus offline in your browser (supports <code>skos:Concept</code>, <code>skos:prefLabel</code>, <code>skos:altLabel</code>, <code>skos:broader</code>, <code>skos:narrower</code>).
        </div>
        <div style="display:flex; gap:8px; align-items:center; justify-content:space-between;">
          <input type="file" id="ttlFileInput" accept=".ttl,.turtle,.txt" style="font-size:12px;">
          <button class="btn-primary" onclick="loadFromLocalTtl()">📄 Parse .ttl &amp; Visualize</button>
        </div>
      </div>

      <div class="card-panel">
        <div style="font-weight:700; color:var(--text);">🧠 Similarity Engine for Loaded Vocabularies</div>
        <div style="font-size:12px; color:var(--muted);">
          By default, newly loaded vocabularies use an instant offline <strong>TF-IDF Character N-gram + Hierarchy Similarity</strong> engine (0 API key required). Optionally enter a Google Gemini API key (stored only in your browser's <code>localStorage</code>) to compute dense <code>gemini-embedding-001</code> vectors live:
        </div>
        <input type="password" id="geminiKeyInput" placeholder="Optional: Gemini API Key for live dense embeddings (leave empty for instant offline mode)">
      </div>

      <div class="status-log" id="loaderStatus"></div>
    </div>
    <div class="modal-ftr">
      <button class="btn-secondary" onclick="restorePreloadedHector()">⟲ Restore Preloaded HECTOR (__CONCEPT_COUNT__)</button>
      <button class="btn-secondary" onclick="closeModal('loaderModal')">Close</button>
    </div>
  </div>
</div>

<!-- MODAL 2: Scientific Manual & Methodology -->
<div class="modal-bg" id="manualModal" onclick="if(event.target===this) closeModal('manualModal')">
  <div class="modal-box" style="width: 780px;">
    <div class="modal-hdr">
      <h2>📖 Scientific Manual &amp; Methodology</h2>
      <button class="btn-mini" onclick="closeModal('manualModal')">✕</button>
    </div>
    <div class="modal-bdy">
      <h3>1. Purpose &amp; Scientific Motivation</h3>
      <p>
        Controlled vocabularies modeled in <strong>SKOS</strong> (Simple Knowledge Organization System) organize domain knowledge as strict hierarchical trees (<code>skos:broader</code> / <code>skos:narrower</code>). In contrast, <strong>dense neural text embeddings</strong> represent concepts as continuous vectors in a high-dimensional semantic space where proximity reflects contextual and functional similarity—even across separate branches of a taxonomy. This tool enables domain experts to visually compare both structures side-by-side in 3D.
      </p>

      <h3>2. Hierarchy-Augmented Dense Embeddings</h3>
      <p>
        For the preloaded <strong>HECTOR</strong> dataset (<code>__CONCEPT_COUNT__</code> archaeological concepts from <code>vocabs.bcdh.uni-bonn.de/hector</code>), each concept is serialized with its top-level category, its curated SKOS hierarchy path, and its alternative labels:
      </p>
      <p><code>"&lt;prefLabel&gt; (&lt;Facet&gt; · &lt;Broader Path&gt;) – Synonyms: &lt;altLabels&gt;"</code></p>
      <p>
        Each serialized concept is embedded using <code>__MODEL_NAME__</code> into a 3,072-dimensional vector <strong>v</strong> and L2-normalized onto the unit hypersphere (<code>v̂ = v / ‖v‖₂</code>). Semantic similarity between any two concepts is then exact cosine similarity <code>cos(θ) = û · v̂ ∈ [-1, 1]</code>. Including the SKOS hierarchy path prevents lexical-prefix drift (e.g., grouping <em>Alzei 27</em> and <em>Niederbieber 89</em> together under Roman ceramics rather than splitting them into isolated name-prefix islands).
      </p>

      <h3>3. 3D Dimensionality Reduction (PCA → t-SNE) &amp; Interpretation Caveats</h3>
      <p>
        To project 3,072 dimensions into an interactive 3D space, vectors are first denoised via <strong>PCA (50 components)</strong> and then embedded via <strong>Barnes-Hut 3D t-SNE</strong> (cosine metric, perplexity = 35, PCA initialization).
      </p>
      <p>
        <strong>Important methodological note:</strong> t-SNE excels at preserving <em>local neighborhoods</em>, but global Euclidean distances between separate clusters are nonlinear and not strictly metric. Therefore, all neighbor rankings, edge weights, Gravity Orbit radii, and Semantic Bridge paths in this tool are computed from the <strong>exact high-dimensional cosine similarities</strong>, never from the projected 3D screen distances.
      </p>

      <h3>4. Interactive Analytical Modes</h3>
      <ul style="padding-left:18px; display:flex; flex-direction:column; gap:5px;">
        <li><strong>🟣 AI Net vs. 🌳 SKOS Tree:</strong> Overlay semantic similarity edges (indigo) with explicit <code>skos:broader</code> hierarchy edges (emerald green) to audit taxonomy consistency and discover missing <code>skos:related</code> cross-links.</li>
        <li><strong>🌌 Gravity Model:</strong> Selecting a concept places it at the gravitational origin <code>(0, 0, 0)</code> and smoothly animates its Top-K semantic neighbors onto concentric 3D Fibonacci-sphere orbits with radius <code>r ∝ (1 − cos(θ))</code> (90%, 80%, 70% shells).</li>
        <li><strong>🌉 Semantic Bridge:</strong> Computes the shortest weighted semantic path between any two concepts via Dijkstra's algorithm with edge cost <code>w = 1 − cos(θ)</code> over the Top-25 neighbor graph.</li>
        <li><strong>📊 Corpus Overlay:</strong> Scales node radii logarithmically by empirical occurrence frequency in extracted field reports (e.g., <em>Bonner Jahrbücher</em> 1979–2010), revealing active domain hotspots vs. unused vocabulary branches.</li>
        <li><strong>📂 Custom Vocabularies:</strong> Load any live Skosmos endpoint or local <code>.ttl</code> file directly in the browser (using instant offline TF-IDF n-gram + hierarchy similarity, or optional live Gemini embeddings).</li>
      </ul>

      <h3>5. Controls &amp; Publication Export</h3>
      <p>
        <strong>3D Navigation:</strong> Drag to orbit · Right-click or <code>Shift+Drag</code> to pan · Mouse wheel or double-click to zoom freely toward the cursor (up to 180×). Use <strong>⚙️ Display</strong> to tune node size, opacity, depth fog, network threshold, and Top-K orbit count. Click <strong>📸 PNG</strong> to download a crisp 2× Retina white-background figure without UI chrome.
      </p>
    </div>
    <div class="modal-ftr">
      <button class="btn-primary" onclick="closeModal('manualModal')">Got it</button>
    </div>
  </div>
</div>

<script>
const PRELOADED_POINTS = __POINTS_JSON__;
const PRELOADED_CLUSTERS = __CLUSTERS_JSON__;
const PALETTE = ['#0d9488', '#e11d48', '#d97706', '#2563eb', '#7c3aed', '#059669', '#db2777', '#ea580c'];

let POINTS = PRELOADED_POINTS;
let CLUSTERS = PRELOADED_CLUSTERS;
let COLORS = { Datierung: '#d97706', Befund: '#e11d48', Fund: '#0d9488' };
let visibleCats = new Set(['Datierung', 'Befund', 'Fund']);
let activeSkosmosPageBase = 'https://vocabs.bcdh.uni-bonn.de/hector/de/page/?uri=';

const canvas = document.getElementById('mapCanvas');
const ctx = canvas.getContext('2d');
const tooltip = document.getElementById('tooltip');
const detailEl = document.getElementById('detail');
const bridgeEl = document.getElementById('bridgePanel');
const resultsEl = document.getElementById('results');
const searchBox = document.getElementById('searchBox');

let curX, curY, curZ, tgtX, tgtY, tgtZ, scrX, scrY, scrDepth, drawOrder, adj;
let mode3D = true, gravityOn = false, autoOrbit = false;
let showGlobalNet = true, showSkosTree = false, corpusSizeMode = false;
let showLines = true, showSimValues = true, autoLabels = true, showClusters = true;
let pointSizeMul = 1.0, pointAlphaMul = 0.88, depthFogStrength = 0.65, globalNetThresh = 0.83, topKCount = 12;
let rotY = 0.42, rotX = 0.24, scale = 1.0, panX = 0, panY = 0;
let dragging = false, panMode = false, movedDuringDrag = false, lastX = 0, lastY = 0;
let hoveredIdx = -1, selectedIdx = -1, animRunning = false;
let bridgeMode = false, bridgeA = -1, bridgeB = -1, bridgePath = [];

function initDataset(pts, cls, sourceLabel, pageBaseUrl) {
  POINTS = pts;
  CLUSTERS = cls || [];
  if (pageBaseUrl !== undefined) activeSkosmosPageBase = pageBaseUrl;
  document.getElementById('activeSourceLabel').innerText = sourceLabel;
  document.getElementById('activeSourceLabel').title = sourceLabel;
  document.getElementById('conceptCountBadge').innerText = POINTS.length.toLocaleString('en-US');

  // Dynamic category palette & checkboxes
  const catList = Array.from(new Set(POINTS.map(p => p.c || 'Concept')));
  COLORS = {};
  const presetCols = { Datierung: '#d97706', Befund: '#e11d48', Fund: '#0d9488' };
  catList.forEach((c, i) => { COLORS[c] = presetCols[c] || PALETTE[i % PALETTE.length]; });
  visibleCats = new Set(catList);
  const filtEl = document.getElementById('categoryFilters');
  filtEl.innerHTML = '';
  for (const c of catList.slice(0, 8)) {
    const lbl = document.createElement('label');
    lbl.className = 'pill';
    lbl.innerHTML = `<input type="checkbox" checked data-cat="${escapeHtml(c)}"><span class="dot" style="background:${COLORS[c]}"></span>${escapeHtml(c)}`;
    lbl.querySelector('input').addEventListener('change', (e) => {
      if (e.target.checked) visibleCats.add(c); else visibleCats.delete(c);
      draw();
    });
    filtEl.appendChild(lbl);
  }

  const n = POINTS.length;
  curX = new Float32Array(n); curY = new Float32Array(n); curZ = new Float32Array(n);
  tgtX = new Float32Array(n); tgtY = new Float32Array(n); tgtZ = new Float32Array(n);
  scrX = new Float32Array(n); scrY = new Float32Array(n); scrDepth = new Float32Array(n);
  drawOrder = new Int32Array(n);
  adj = Array.from({ length: n }, () => []);
  for (let i = 0; i < n; i++) {
    curX[i] = tgtX[i] = POINTS[i].x;
    curY[i] = tgtY[i] = POINTS[i].y;
    curZ[i] = tgtZ[i] = POINTS[i].z || 0;
    drawOrder[i] = i;
    for (const [j, sim] of (POINTS[i].n || [])) {
      if (j >= 0 && j < n) { adj[i].push([j, sim]); adj[j].push([i, sim]); }
    }
  }
  selectedIdx = -1; hoveredIdx = -1; bridgeA = -1; bridgeB = -1; bridgePath = [];
  gravityOn = false; document.getElementById('btnGravity').classList.remove('active');
  detailEl.style.display = 'none'; renderBridgePanel();
  scale = 1.0; panX = 0; panY = 0; rotY = 0.42; rotX = 0.24;
  renderSearch();
  draw();
}

function escapeHtml(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function openModal(id) { document.getElementById(id).classList.add('open'); }
function closeModal(id) { document.getElementById(id).classList.remove('open'); }
function restorePreloadedHector() {
  initDataset(PRELOADED_POINTS, PRELOADED_CLUSTERS, '🌐 HECTOR (__MODEL_NAME__)', 'https://vocabs.bcdh.uni-bonn.de/hector/de/page/?uri=');
  closeModal('loaderModal');
}

function resize() {
  canvas.width = canvas.clientWidth * devicePixelRatio;
  canvas.height = canvas.clientHeight * devicePixelRatio;
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  if (POINTS && POINTS.length) draw();
}
window.addEventListener('resize', resize);

function computeGravityTargets() {
  if (!gravityOn || selectedIdx < 0) {
    for (let i = 0; i < POINTS.length; i++) {
      tgtX[i] = POINTS[i].x; tgtY[i] = POINTS[i].y; tgtZ[i] = POINTS[i].z || 0;
    }
    startAnim(); return;
  }
  const p = POINTS[selectedIdx];
  const topSlice = (p.n || []).slice(0, topKCount);
  const nbrMap = new Map(topSlice);
  tgtX[selectedIdx] = 0; tgtY[selectedIdx] = 0; tgtZ[selectedIdx] = 0;
  let k = 0;
  const nLen = Math.max(1, topSlice.length);
  for (let i = 0; i < POINTS.length; i++) {
    if (i === selectedIdx) continue;
    if (nbrMap.has(i)) {
      const sim = nbrMap.get(i);
      const rOrbit = Math.max(0.14, (1.0 - sim) * 1.75);
      const phi = Math.acos(1 - 2 * (k + 0.5) / nLen);
      const theta = Math.PI * (1 + Math.sqrt(5)) * k;
      tgtX[i] = rOrbit * Math.sin(phi) * Math.cos(theta);
      tgtY[i] = rOrbit * Math.sin(phi) * Math.sin(theta);
      tgtZ[i] = rOrbit * Math.cos(phi);
      k++;
    } else {
      const dx = POINTS[i].x - p.x, dy = POINTS[i].y - p.y, dz = (POINTS[i].z || 0) - (p.z || 0);
      const len = Math.hypot(dx, dy, dz) || 1.0;
      const push = 0.88 + Math.min(0.65, len * 0.45);
      tgtX[i] = (dx / len) * push; tgtY[i] = (dy / len) * push; tgtZ[i] = (dz / len) * push;
    }
  }
  startAnim();
}

function startAnim() { if (animRunning) return; animRunning = true; requestAnimationFrame(tick); }
function tick() {
  let maxDelta = 0;
  for (let i = 0; i < POINTS.length; i++) {
    const dx = tgtX[i] - curX[i], dy = tgtY[i] - curY[i], dz = tgtZ[i] - curZ[i];
    if (Math.abs(dx) + Math.abs(dy) + Math.abs(dz) > 0.0008) {
      curX[i] += dx * 0.14; curY[i] += dy * 0.14; curZ[i] += dz * 0.14;
      maxDelta = Math.max(maxDelta, Math.abs(dx) + Math.abs(dy) + Math.abs(dz));
    } else {
      curX[i] = tgtX[i]; curY[i] = tgtY[i]; curZ[i] = tgtZ[i];
    }
  }
  if (autoOrbit && mode3D && !dragging) rotY += 0.0042;
  draw();
  if (maxDelta > 0.001 || (autoOrbit && mode3D)) requestAnimationFrame(tick);
  else animRunning = false;
}

function projectPoint(x0, y0, z0, w, h) {
  const baseS = Math.min(w, h) * 0.42 * scale;
  if (!mode3D) return [w / 2 + panX + x0 * baseS, h / 2 + panY - y0 * baseS, 1.0];
  const cy = Math.cos(rotY), sy = Math.sin(rotY), cx = Math.cos(rotX), sx = Math.sin(rotX);
  const x1 = x0 * cy - z0 * sy, z1 = x0 * sy + z0 * cy;
  const y2 = y0 * cx - z1 * sx, z2 = y0 * sx + z1 * cx;
  const persp = 3.2 / (3.2 + z2 + 1.5);
  return [w / 2 + panX + x1 * baseS * persp, h / 2 + panY - y2 * baseS * persp, persp];
}

function projectAll(w, h) {
  const baseS = Math.min(w, h) * 0.42 * scale;
  const cy = Math.cos(rotY), sy = Math.sin(rotY), cx = Math.cos(rotX), sx = Math.sin(rotX);
  for (let i = 0; i < POINTS.length; i++) {
    const x0 = curX[i], y0 = curY[i], z0 = mode3D ? curZ[i] : 0;
    if (!mode3D) {
      scrX[i] = w / 2 + panX + x0 * baseS; scrY[i] = h / 2 + panY - y0 * baseS; scrDepth[i] = 1.0;
    } else {
      const x1 = x0 * cy - z0 * sy, z1 = x0 * sy + z0 * cy;
      const y2 = y0 * cx - z1 * sx, z2 = y0 * sx + z1 * cx;
      const persp = 3.2 / (3.2 + z2 + 1.5);
      scrX[i] = w / 2 + panX + x1 * baseS * persp;
      scrY[i] = h / 2 + panY - y2 * baseS * persp;
      scrDepth[i] = persp;
    }
  }
}

function renderScene(targetCtx, w, h, solidWhiteBg = false) {
  if (solidWhiteBg) { targetCtx.fillStyle = '#ffffff'; targetCtx.fillRect(0, 0, w, h); }
  else targetCtx.clearRect(0, 0, w, h);
  projectAll(w, h);

  if (gravityOn && selectedIdx >= 0) {
    const cx0 = scrX[selectedIdx], cy0 = scrY[selectedIdx];
    const baseS = Math.min(w, h) * 0.42 * scale * (mode3D ? scrDepth[selectedIdx] : 1.0);
    targetCtx.save();
    targetCtx.setLineDash([4, 5]);
    targetCtx.strokeStyle = 'rgba(79, 70, 229, 0.20)';
    targetCtx.lineWidth = 1.1;
    for (const simRing of [0.90, 0.80, 0.70]) {
      const rad = Math.max(0.14, (1.0 - simRing) * 1.75) * baseS;
      targetCtx.beginPath(); targetCtx.arc(cx0, cy0, rad, 0, Math.PI * 2); targetCtx.stroke();
      if (showSimValues && rad > 26) {
        targetCtx.font = '600 10px Inter, sans-serif';
        targetCtx.fillStyle = 'rgba(79, 70, 229, 0.6)';
        targetCtx.fillText(`${Math.round(simRing * 100)}% Orbit`, cx0 + 6, cy0 - rad + 12);
      }
    }
    targetCtx.restore();
  }

  // 1. AI Similarity Network
  if (showLines && showGlobalNet) {
    for (let i = 0; i < POINTS.length; i++) {
      if (!visibleCats.has(POINTS[i].c)) continue;
      const sx = scrX[i], sy = scrY[i];
      if (sx < -25 || sx > w + 25 || sy < -25 || sy > h + 25) continue;
      const nbrs = POINTS[i].n || [];
      for (let m = 0; m < Math.min(6, nbrs.length); m++) {
        const [ni, sim] = nbrs[m];
        if (sim < globalNetThresh || ni < i || !visibleCats.has(POINTS[ni].c)) continue;
        const t = Math.min(1, (sim - globalNetThresh) / Math.max(0.05, 0.96 - globalNetThresh));
        targetCtx.strokeStyle = `rgba(99, 102, 241, ${(0.09 + t * 0.24).toFixed(3)})`;
        targetCtx.lineWidth = 0.6 + t * 1.1;
        targetCtx.beginPath(); targetCtx.moveTo(sx, sy); targetCtx.lineTo(scrX[ni], scrY[ni]); targetCtx.stroke();
      }
    }
  }

  // 2. SKOS Hierarchy Tree
  if (showLines && showSkosTree) {
    targetCtx.strokeStyle = 'rgba(16, 185, 129, 0.36)';
    targetCtx.lineWidth = 1.05;
    targetCtx.beginPath();
    for (let i = 0; i < POINTS.length; i++) {
      const hi = POINTS[i].h;
      if (hi === undefined || hi < 0 || hi >= POINTS.length || !visibleCats.has(POINTS[i].c) || !visibleCats.has(POINTS[hi].c)) continue;
      const sx = scrX[i], sy = scrY[i];
      if (sx < -25 || sx > w + 25 || sy < -25 || sy > h + 25) continue;
      targetCtx.moveTo(sx, sy); targetCtx.lineTo(scrX[hi], scrY[hi]);
    }
    targetCtx.stroke();
  }

  // 3. Selected Top-K neighbor lines
  const selSlice = selectedIdx >= 0 ? (POINTS[selectedIdx].n || []).slice(0, topKCount) : [];
  if (selectedIdx >= 0 && showLines) {
    const sx = scrX[selectedIdx], sy = scrY[selectedIdx];
    for (const [ni, sim] of selSlice) {
      const nx = scrX[ni], ny = scrY[ni];
      const isHov = (ni === hoveredIdx);
      targetCtx.strokeStyle = isHov ? 'rgba(79, 70, 229, 0.95)' : 'rgba(79, 70, 229, 0.52)';
      targetCtx.lineWidth = isHov ? 2.6 : 1.4;
      targetCtx.beginPath(); targetCtx.moveTo(sx, sy); targetCtx.lineTo(nx, ny); targetCtx.stroke();
      if (showSimValues) {
        const mx = (sx + nx) / 2, my = (sy + ny) / 2;
        const pct = `${Math.round(sim * 100)}%`;
        targetCtx.font = '700 9.5px Inter, sans-serif';
        const tw = targetCtx.measureText(pct).width + 8;
        targetCtx.fillStyle = 'rgba(255, 255, 255, 0.93)';
        targetCtx.strokeStyle = '#c7d2fe';
        targetCtx.lineWidth = 1;
        targetCtx.beginPath(); targetCtx.roundRect(mx - tw / 2, my - 7, tw, 14, 7); targetCtx.fill(); targetCtx.stroke();
        targetCtx.fillStyle = '#4f46e5';
        targetCtx.fillText(pct, mx - tw / 2 + 4, my + 3);
      }
    }
  }

  // 4. Semantic Bridge path
  if (bridgePath.length >= 2) {
    targetCtx.save();
    targetCtx.strokeStyle = '#f97316';
    targetCtx.lineWidth = 3.2;
    targetCtx.beginPath();
    for (let b = 0; b < bridgePath.length; b++) {
      const idx = bridgePath[b];
      if (b === 0) targetCtx.moveTo(scrX[idx], scrY[idx]); else targetCtx.lineTo(scrX[idx], scrY[idx]);
    }
    targetCtx.stroke();
    targetCtx.restore();
  }

  // 5. Depth-sorted nodes
  if (mode3D) drawOrder.sort((a, b) => scrDepth[a] - scrDepth[b]);
  const selNbrSet = selectedIdx >= 0 ? new Set(selSlice.map(x => x[0])) : null;
  const bridgeSet = bridgePath.length ? new Set(bridgePath) : null;
  const visibleOnScreen = [];
  const baseR = Math.max(2.0, Math.min(6.0, 2.25 * Math.sqrt(scale))) * pointSizeMul;

  for (let k = 0; k < drawOrder.length; k++) {
    const i = drawOrder[k];
    const p = POINTS[i];
    if (!visibleCats.has(p.c)) continue;
    const sx = scrX[i], sy = scrY[i];
    if (sx < -16 || sx > w + 16 || sy < -16 || sy > h + 16) continue;
    const d = scrDepth[i];
    let r = Math.max(1.3, baseR * (mode3D ? Math.pow(d, 1.08) : 1.0));
    if (corpusSizeMode) {
      r = (p.f || 0) > 0 ? Math.max(r * 1.15, (2.6 + Math.log2(p.f + 1) * 2.1) * pointSizeMul) : Math.max(1.1, r * 0.58);
    }
    visibleOnScreen.push([i, sx, sy, d]);

    const isSel = (i === selectedIdx);
    const isNbr = selNbrSet && selNbrSet.has(i);
    const isBr = bridgeSet && bridgeSet.has(i);
    const isDimmed = (selectedIdx >= 0 && !isSel && !isNbr && !isBr) || (corpusSizeMode && !(p.f > 0) && !isSel && !isNbr);
    const fogFactor = mode3D ? (1.0 - depthFogStrength) + depthFogStrength * Math.max(0.18, Math.min(1.0, (d - 0.35) * 1.25)) : 1.0;
    let alpha = pointAlphaMul * fogFactor;
    if (isDimmed) alpha *= (gravityOn ? 0.16 : 0.25);
    if (isSel || isNbr || isBr) alpha = 1.0;
    targetCtx.globalAlpha = Math.max(0.05, Math.min(1.0, alpha));

    targetCtx.beginPath();
    targetCtx.arc(sx, sy, isSel ? r + 4 : (isBr || isNbr || i === hoveredIdx ? r + 1.8 : r), 0, Math.PI * 2);
    targetCtx.fillStyle = isSel ? '#4f46e5' : (isBr ? '#f97316' : (COLORS[p.c] || '#64748b'));
    targetCtx.fill();
    if (isSel || isBr) { targetCtx.strokeStyle = '#ffffff'; targetCtx.lineWidth = 2.4; targetCtx.stroke(); }
    else if (isNbr) { targetCtx.strokeStyle = '#ffffff'; targetCtx.lineWidth = 1.3; targetCtx.stroke(); }
  }
  targetCtx.globalAlpha = 1.0;

  // 6. Floating Cluster Titles
  if (showClusters && !gravityOn && scale < 2.4 && CLUSTERS.length) {
    const cAlpha = Math.max(0, Math.min(0.85, (2.4 - scale) / 1.2));
    targetCtx.save();
    targetCtx.globalAlpha = cAlpha;
    targetCtx.font = '700 12px Inter, sans-serif';
    for (const cl of CLUSTERS) {
      if (!visibleCats.has(cl.c)) continue;
      const [cx1, cy1] = projectPoint(cl.x, cl.y, cl.z, w, h);
      if (cx1 < 20 || cx1 > w - 20 || cy1 < 20 || cy1 > h - 20) continue;
      const tw = targetCtx.measureText(cl.l).width + 14;
      targetCtx.fillStyle = 'rgba(255, 255, 255, 0.84)';
      targetCtx.strokeStyle = 'rgba(203, 213, 225, 0.88)';
      targetCtx.lineWidth = 1;
      targetCtx.beginPath(); targetCtx.roundRect(cx1 - tw / 2, cy1 - 11, tw, 22, 11); targetCtx.fill(); targetCtx.stroke();
      targetCtx.fillStyle = COLORS[cl.c] || '#334155';
      targetCtx.fillText(cl.l, cx1 - tw / 2 + 7, cy1 + 4);
    }
    targetCtx.restore();
  }

  // 7. Automatic LOD labels
  if (autoLabels && (scale >= 2.2 || visibleOnScreen.length <= 150)) {
    targetCtx.font = '500 11px Inter, sans-serif';
    const placed = [];
    for (let j = visibleOnScreen.length - 1; j >= 0 && placed.length < 75; j--) {
      const [i, sx, sy] = visibleOnScreen[j];
      if (i === selectedIdx || (selNbrSet && selNbrSet.has(i)) || (bridgeSet && bridgeSet.has(i))) continue;
      if (selectedIdx >= 0 && gravityOn) continue;
      const lbl = corpusSizeMode && POINTS[i].f > 0 ? `${POINTS[i].t} (${POINTS[i].f})` : POINTS[i].t;
      const tw = targetCtx.measureText(lbl).width + 10;
      const box = [sx + 7, sy - 9, sx + 7 + tw, sy + 8];
      let overlaps = false;
      for (const b of placed) if (!(box[2] < b[0] || box[0] > b[2] || box[3] < b[1] || box[1] > b[3])) { overlaps = true; break; }
      if (overlaps) continue;
      placed.push(box);
      targetCtx.fillStyle = 'rgba(255, 255, 255, 0.88)';
      targetCtx.strokeStyle = '#e2e8f0';
      targetCtx.lineWidth = 1;
      targetCtx.beginPath(); targetCtx.roundRect(box[0], box[1], tw, 17, 5); targetCtx.fill(); targetCtx.stroke();
      targetCtx.fillStyle = '#334155';
      targetCtx.fillText(lbl, sx + 12, sy + 3);
    }
  }

  // 8. Foreground labels
  const fgList = [];
  if (bridgePath.length) bridgePath.forEach(idx => fgList.push([idx, null, 'bridge']));
  if (selectedIdx >= 0) {
    fgList.push([selectedIdx, 1.0, 'sel']);
    selSlice.forEach(([ni, sim]) => fgList.push([ni, sim, 'nbr']));
  }
  if (fgList.length) {
    targetCtx.font = '600 11.5px Inter, sans-serif';
    for (const [idx, sim, kind] of fgList) {
      const pt = POINTS[idx];
      const lx = scrX[idx], ly = scrY[idx];
      const lbl = (kind === 'nbr' && showSimValues && sim !== null) ? `${pt.t} (${Math.round(sim * 100)}%)` : pt.t;
      const tw = targetCtx.measureText(lbl).width + 12;
      targetCtx.fillStyle = kind === 'sel' ? '#4f46e5' : (kind === 'bridge' ? '#f97316' : 'rgba(255,255,255,0.95)');
      targetCtx.strokeStyle = kind === 'sel' ? '#4f46e5' : (kind === 'bridge' ? '#ea580c' : '#cbd5e1');
      targetCtx.lineWidth = 1;
      targetCtx.beginPath(); targetCtx.roundRect(lx + 8, ly - 10, tw, 20, 6); targetCtx.fill(); targetCtx.stroke();
      targetCtx.fillStyle = (kind === 'sel' || kind === 'bridge') ? '#ffffff' : '#0f172a';
      targetCtx.fillText(lbl, lx + 14, ly + 4);
    }
  }
}

function draw() { renderScene(ctx, canvas.clientWidth, canvas.clientHeight, false); }

function exportRetinaPng() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const off = document.createElement('canvas');
  off.width = w * 2; off.height = h * 2;
  const octx = off.getContext('2d');
  octx.setTransform(2, 0, 0, 2, 0, 0);
  renderScene(octx, w, h, true);
  const a = document.createElement('a');
  a.download = `skos_semantic_space_${mode3D ? '3d' : '2d'}.png`;
  a.href = off.toDataURL('image/png');
  a.click();
}

function findSemanticBridge(startIdx, endIdx) {
  const n = POINTS.length;
  const dist = new Float32Array(n).fill(Infinity);
  const prev = new Int32Array(n).fill(-1);
  const used = new Uint8Array(n);
  dist[startIdx] = 0;
  for (let step = 0; step < Math.min(800, n); step++) {
    let u = -1, best = Infinity;
    for (let i = 0; i < n; i++) if (!used[i] && dist[i] < best) { best = dist[i]; u = i; }
    if (u === -1 || u === endIdx) break;
    used[u] = 1;
    for (const [v, sim] of adj[u]) {
      const w = Math.max(0.01, 1.0 - sim);
      if (dist[u] + w < dist[v]) { dist[v] = dist[u] + w; prev[v] = u; }
    }
  }
  if (prev[endIdx] === -1 && startIdx !== endIdx) return [];
  const path = [];
  for (let cur = endIdx; cur !== -1; cur = prev[cur]) path.push(cur);
  return path.reverse();
}

function renderBridgePanel() {
  if (!bridgeMode) { bridgeEl.style.display = 'none'; return; }
  bridgeEl.style.display = 'block';
  const aTxt = bridgeA >= 0 ? `<strong>${escapeHtml(POINTS[bridgeA].t)}</strong>` : '<em>Click concept A…</em>';
  const bTxt = bridgeB >= 0 ? `<strong>${escapeHtml(POINTS[bridgeB].t)}</strong>` : '<em>Click concept B…</em>';
  let h = `<div style="font-weight:700;color:#3730a3;margin-bottom:4px;">🌉 Semantic Bridge</div>`;
  h += `<div style="font-size:11.5px;">A: ${aTxt} &nbsp;→&nbsp; B: ${bTxt}</div>`;
  if (bridgePath.length >= 2) {
    h += `<div style="margin-top:6px;font-size:11.5px;color:#1e1b4b;line-height:1.5;"><strong>Shortest Path (${bridgePath.length - 1} hops):</strong><br>${bridgePath.map(i => escapeHtml(POINTS[i].t)).join(' → ')}</div>`;
  } else if (bridgeA >= 0 && bridgeB >= 0) {
    h += `<div style="margin-top:5px;font-size:11px;color:#b91c1c;">No connected Top-25 path found.</div>`;
  }
  bridgeEl.innerHTML = h;
}

// =========================================================================
// LIVE SKOSMOS URL & LOCAL .TTL LOADER + CLIENT-SIDE 3D SIMILARITY ENGINE
// =========================================================================
function setLoaderStatus(msg) {
  const el = document.getElementById('loaderStatus');
  el.style.display = 'block';
  el.innerText = msg;
}

function normalizeSkosmosApiUrl(raw) {
  let u = raw.trim().replace(/\/+$/, '');
  if (u.includes('/rest/v1/')) return u;
  const m = u.match(/^(https?:\/\/[^/]+)\/([^/]+)(?:\/([a-z]{2}))?(?:\/.*)?$/i);
  if (m) return `${m[1]}/rest/v1/${m[2]}`;
  return u;
}

async function computeGeminiBrowserEmbeddings(rawItems, apiKey) {
  const n = rawItems.length;
  const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:batchEmbedContents?key=${encodeURIComponent(apiKey)}`;
  const allVecs = [];
  const batchSize = 50;
  for (let start = 0; start < n; start += batchSize) {
    const slice = rawItems.slice(start, start + batchSize);
    setLoaderStatus(`Computing live Gemini embeddings (${Math.min(start + batchSize, n)} / ${n})...`);
    const requests = slice.map(it => {
      const ctx = it.p ? `${it.c || 'SKOS'} · ${it.p}` : (it.c || 'SKOS');
      const altTxt = (it.alts && it.alts.length) ? ` – Synonyms: ${it.alts.slice(0, 8).join(', ')}` : '';
      return {
        model: 'models/gemini-embedding-001',
        content: { parts: [{ text: `${it.t} (${ctx})${altTxt}` }] },
        taskType: 'SEMANTIC_SIMILARITY'
      };
    });
    let resp = null;
    for (let attempt = 0; attempt < 5; attempt++) {
      resp = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ requests })
      });
      if (resp.status === 429 && attempt < 4) {
        const waitSec = 10 * (attempt + 1);
        setLoaderStatus(`Gemini API rate limit (429) — retrying in ${waitSec}s (${start}/${n})...`);
        await new Promise(r => setTimeout(r, waitSec * 1000));
        continue;
      }
      break;
    }
    if (!resp || !resp.ok) {
      const txt = resp ? await resp.text() : 'Network error';
      throw new Error(`Gemini Embedding API HTTP ${resp ? resp.status : 'ERR'}: ${txt.slice(0, 160)}`);
    }
    const data = await resp.json();
    const embs = data.embeddings || [];
    for (const e of embs) {
      const vals = Float32Array.from(e.values || []);
      let normSq = 0;
      for (let d = 0; d < vals.length; d++) normSq += vals[d] * vals[d];
      const inv = 1.0 / (Math.sqrt(normSq) || 1.0);
      for (let d = 0; d < vals.length; d++) vals[d] *= inv;
      allVecs.push(vals);
    }
  }
  return allVecs;
}

function projectDenseTo3DPCA(vecs) {
  // Fast power-iteration 3D PCA on L2-normalized dense embeddings
  const n = vecs.length;
  const dim = vecs[0].length;
  const mean = new Float32Array(dim);
  for (let i = 0; i < n; i++) {
    const v = vecs[i];
    for (let d = 0; d < dim; d++) mean[d] += v[d];
  }
  for (let d = 0; d < dim; d++) mean[d] /= n;

  // Center copies
  const X = vecs.map(v => {
    const c = new Float32Array(dim);
    for (let d = 0; d < dim; d++) c[d] = v[d] - mean[d];
    return c;
  });

  const axes = [];
  for (let comp = 0; comp < 3; comp++) {
    let w = new Float32Array(dim);
    for (let d = 0; d < dim; d++) w[d] = Math.sin((d + 1) * (comp + 1) * 1.6180339);
    for (let it = 0; it < 14; it++) {
      // w_next = X^T (X w)
      const scores = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        let s = 0; const xi = X[i];
        for (let d = 0; d < dim; d++) s += xi[d] * w[d];
        scores[i] = s;
      }
      const wn = new Float32Array(dim);
      for (let i = 0; i < n; i++) {
        const sc = scores[i]; const xi = X[i];
        for (let d = 0; d < dim; d++) wn[d] += xi[d] * sc;
      }
      // Gram-Schmidt orthogonalize against previous axes
      for (const prev of axes) {
        let dot = 0;
        for (let d = 0; d < dim; d++) dot += wn[d] * prev[d];
        for (let d = 0; d < dim; d++) wn[d] -= dot * prev[d];
      }
      let nrm = 0;
      for (let d = 0; d < dim; d++) nrm += wn[d] * wn[d];
      const inv = 1.0 / (Math.sqrt(nrm) || 1.0);
      for (let d = 0; d < dim; d++) wn[d] *= inv;
      w = wn;
    }
    axes.push(w);
  }

  const posX = new Float32Array(n), posY = new Float32Array(n), posZ = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const xi = X[i];
    let x = 0, y = 0, z = 0;
    for (let d = 0; d < dim; d++) { x += xi[d] * axes[0][d]; y += xi[d] * axes[1][d]; z += xi[d] * axes[2][d]; }
    posX[i] = x; posY[i] = y; posZ[i] = z;
  }
  return [posX, posY, posZ];
}

async function buildClientSide3DSpace(rawItems, sourceLabel, pageBaseUrl) {
  // rawItems: [{ t, c, u, p, parentUri, alts }]
  const n = rawItems.length;
  const uriToIdx = new Map();
  rawItems.forEach((it, i) => uriToIdx.set(it.u, i));

  const geminiKey = (document.getElementById('geminiKeyInput').value || '').trim();
  if (geminiKey) {
    try { localStorage.setItem('skos_viewer_gemini_key', geminiKey); } catch (_e) {}
  }

  let topNbrs = Array.from({ length: n }, () => []);
  let posX = new Float32Array(n), posY = new Float32Array(n), posZ = new Float32Array(n);
  let usedDenseGemini = false;

  if (geminiKey) {
    const denseVecs = await computeGeminiBrowserEmbeddings(rawItems, geminiKey);
    if (denseVecs.length === n) {
      usedDenseGemini = true;
      setLoaderStatus(`Computing exact cosine Top-25 neighbors & 3D PCA for ${n} concepts...`);
      const dim = denseVecs[0].length;
      for (let i = 0; i < n; i++) {
        const vi = denseVecs[i];
        const sims = [];
        for (let j = 0; j < n; j++) {
          if (i === j) continue;
          const vj = denseVecs[j];
          let dot = 0;
          for (let d = 0; d < dim; d++) dot += vi[d] * vj[d];
          sims.push([j, dot]);
        }
        sims.sort((a, b) => b[1] - a[1]);
        topNbrs[i] = sims.slice(0, 25).map(([j, s]) => [j, Math.round(Math.max(0, Math.min(0.999, s)) * 1000) / 1000]);
      }
      [posX, posY, posZ] = projectDenseTo3DPCA(denseVecs);
    }
  }

  if (!usedDenseGemini) {
    // Build character 3-gram + word token TF-IDF vectors (fast, offline, hierarchy-aware!)
    const docFreq = new Map();
    const itemTokens = rawItems.map(it => {
      const str = `${it.t} ${it.p || ''} ${(it.alts || []).join(' ')}`.toLowerCase();
      const words = str.match(/[a-zäöüß0-9]{3,}/g) || [];
      const feats = new Map();
      for (const w of words) {
        feats.set('w:' + w, (feats.get('w:' + w) || 0) + 2.2);
        for (let k = 0; k <= w.length - 3; k++) {
          const g = w.slice(k, k + 3);
          feats.set(g, (feats.get(g) || 0) + 1.0);
        }
      }
      for (const k of feats.keys()) docFreq.set(k, (docFreq.get(k) || 0) + 1);
      return feats;
    });

    // Normalize TF-IDF vectors & inverted index for fast sparse cosine similarity
    const invIdx = new Map();
    const vecMaps = itemTokens.map((feats, i) => {
      let sumSq = 0;
      const weighted = new Map();
      for (const [k, tf] of feats.entries()) {
        const df = docFreq.get(k) || 1;
        if (df > n * 0.65) continue;
        const w = tf * (Math.log((n + 1) / (df + 1)) + 1.0);
        weighted.set(k, w);
        sumSq += w * w;
      }
      const norm = Math.sqrt(sumSq) || 1.0;
      for (const [k, w] of weighted.entries()) {
        const nw = w / norm;
        weighted.set(k, nw);
        if (!invIdx.has(k)) invIdx.set(k, []);
        invIdx.get(k).push([i, nw]);
      }
      return weighted;
    });

    // Compute Top-25 sparse cosine neighbors per concept
    for (let i = 0; i < n; i++) {
      const acc = new Map();
      for (const [k, w1] of vecMaps[i].entries()) {
        const postings = invIdx.get(k) || [];
        if (postings.length > 450) continue;
        for (const [j, w2] of postings) {
          if (j === i) continue;
          acc.set(j, (acc.get(j) || 0) + w1 * w2);
        }
      }
      const sorted = Array.from(acc.entries()).sort((a, b) => b[1] - a[1]).slice(0, 25);
      topNbrs[i] = sorted.map(([j, s]) => [j, Math.round(Math.min(0.99, s) * 1000) / 1000]);
    }

    // Build 3D spherical tree + spring-relaxed layout grouped by top category & parent
    const catNamesTmp = Array.from(new Set(rawItems.map(r => r.c || 'Concept')));
    const catAnchors = new Map();
    catNamesTmp.forEach((c, ci) => {
      const phi = Math.acos(1 - 2 * (ci + 0.5) / Math.max(1, catNamesTmp.length));
      const theta = Math.PI * (1 + Math.sqrt(5)) * ci;
      catAnchors.set(c, [0.58 * Math.sin(phi) * Math.cos(theta), 0.58 * Math.sin(phi) * Math.sin(theta), 0.58 * Math.cos(phi)]);
    });

    for (let i = 0; i < n; i++) {
      const anc = catAnchors.get(rawItems[i].c || 'Concept') || [0, 0, 0];
      const phi = Math.acos(1 - 2 * ((i * 2654435761 % n) + 0.5) / Math.max(1, n));
      const theta = i * 2.3999632;
      const rad = 0.28 + 0.16 * ((i % 7) / 7);
      posX[i] = anc[0] + rad * Math.sin(phi) * Math.cos(theta);
      posY[i] = anc[1] + rad * Math.sin(phi) * Math.sin(theta);
      posZ[i] = anc[2] + rad * Math.cos(phi);
    }
    // 28 fast spring iterations pulling semantic neighbors & SKOS children together in 3D
    for (let iter = 0; iter < 28; iter++) {
      for (let i = 0; i < n; i++) {
        let fx = 0, fy = 0, fz = 0;
        const pIdx = rawItems[i].parentUri ? uriToIdx.get(rawItems[i].parentUri) : undefined;
        if (pIdx !== undefined && pIdx !== i) {
          fx += (posX[pIdx] - posX[i]) * 0.18;
          fy += (posY[pIdx] - posY[i]) * 0.18;
          fz += (posZ[pIdx] - posZ[i]) * 0.18;
        }
        for (let k = 0; k < Math.min(5, topNbrs[i].length); k++) {
          const [j, sim] = topNbrs[i][k];
          if (sim < 0.25) continue;
          fx += (posX[j] - posX[i]) * sim * 0.08;
          fy += (posY[j] - posY[i]) * sim * 0.08;
          fz += (posZ[j] - posZ[i]) * sim * 0.08;
        }
        posX[i] += fx; posY[i] += fy; posZ[i] += fz;
      }
    }
  }

  const catNames = Array.from(new Set(rawItems.map(r => r.c || 'Concept')));
  // Normalize to [-1, 1]
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (let i = 0; i < n; i++) {
    if (posX[i] < minX) minX = posX[i]; if (posX[i] > maxX) maxX = posX[i];
    if (posY[i] < minY) minY = posY[i]; if (posY[i] > maxY) maxY = posY[i];
    if (posZ[i] < minZ) minZ = posZ[i]; if (posZ[i] > maxZ) maxZ = posZ[i];
  }
  const sx = (maxX - minX) || 1, sy = (maxY - minY) || 1, sz = (maxZ - minZ) || 1;

  const builtPts = rawItems.map((it, i) => ({
    t: it.t, c: it.c || 'Concept', u: it.u, p: it.p || '',
    x: Number((2 * (posX[i] - minX) / sx - 1).toFixed(4)),
    y: Number((2 * (posY[i] - minY) / sy - 1).toFixed(4)),
    z: Number((2 * (posZ[i] - minZ) / sz - 1).toFixed(4)),
    h: (it.parentUri && uriToIdx.has(it.parentUri)) ? uriToIdx.get(it.parentUri) : -1,
    f: 0,
    n: topNbrs[i]
  }));

  const builtClusters = catNames.slice(0, 12).map(c => {
    const idxs = builtPts.map((p, idx) => p.c === c ? idx : -1).filter(idx => idx >= 0);
    const mx = idxs.reduce((a, idx) => a + builtPts[idx].x, 0) / Math.max(1, idxs.length);
    const my = idxs.reduce((a, idx) => a + builtPts[idx].y, 0) / Math.max(1, idxs.length);
    const mz = idxs.reduce((a, idx) => a + builtPts[idx].z, 0) / Math.max(1, idxs.length);
    return { l: c, c, k: idxs.length, x: mx, y: my, z: mz };
  });

  // Set appropriate default threshold for dense Gemini vs. offline TF-IDF
  globalNetThresh = usedDenseGemini ? 0.80 : 0.55;
  document.getElementById('lblNetThresh').innerText = Math.round(globalNetThresh * 100) + '%';
  const modeTag = usedDenseGemini ? ' · Gemini 3072-D' : ' · Offline TF-IDF';
  initDataset(builtPts, builtClusters, sourceLabel + modeTag, pageBaseUrl);
}

async function loadFromSkosmosUrl() {
  const rawUrl = document.getElementById('skosmosUrlInput').value.trim();
  const lang = document.getElementById('skosmosLangSelect').value;
  const maxConcepts = Math.max(50, parseInt(document.getElementById('skosmosMaxInput').value || '1500', 10));
  if (!rawUrl) { alert('Please enter a Skosmos URL.'); return; }

  const apiBase = normalizeSkosmosApiUrl(rawUrl);
  const vocabId = apiBase.split('/').pop();
  const pageBase = apiBase.replace('/rest/v1/' + vocabId, '/' + vocabId + '/' + lang + '/page/?uri=');
  setLoaderStatus(`Fetching topConcepts from ${apiBase} (lang=${lang})...`);

  try {
    const tcResp = await fetch(`${apiBase}/topConcepts?lang=${lang}`, { headers: { Accept: 'application/json' } });
    if (!tcResp.ok) throw new Error(`HTTP ${tcResp.status} from ${apiBase}/topConcepts`);
    const tcJson = await tcResp.json();
    const topConcepts = tcJson.topconcepts || [];
    if (!topConcepts.length) throw new Error('No topConcepts returned by this Skosmos endpoint.');

    const items = [];
    const visited = new Set();
    let frontier = [];

    for (const tc of topConcepts) {
      const uri = tc.uri, lbl = tc.label || tc.prefLabel || uri;
      if (!uri || visited.has(uri)) continue;
      visited.add(uri);
      items.push({ t: lbl, c: lbl, u: uri, p: lbl, parentUri: null, alts: [] });
      if (tc.hasChildren) frontier.push({ uri, cat: lbl, path: lbl });
    }

    while (frontier.length > 0 && items.length < maxConcepts) {
      const batch = frontier.splice(0, 8);
      setLoaderStatus(`Traversing SKOS hierarchy: ${items.length} concepts loaded (${frontier.length} branches queued)...`);
      const results = await Promise.all(batch.map(async node => {
        try {
          const r = await fetch(`${apiBase}/children?uri=${encodeURIComponent(node.uri)}&lang=${lang}`, { headers: { Accept: 'application/json' } });
          if (!r.ok) return { node, kids: [] };
          const j = await r.json();
          return { node, kids: j.narrower || [] };
        } catch (_e) { return { node, kids: [] }; }
      }));
      for (const { node, kids } of results) {
        for (const k of kids) {
          if (items.length >= maxConcepts) break;
          const ku = k.uri, kl = k.prefLabel || ku;
          if (!ku || visited.has(ku)) continue;
          visited.add(ku);
          items.push({ t: kl, c: node.cat, u: ku, p: node.path, parentUri: node.uri, alts: [] });
          if (k.hasChildren) frontier.push({ uri: ku, cat: node.cat, path: `${node.path} › ${kl}` });
        }
      }
    }

    setLoaderStatus(`Computing 3D semantic space for ${items.length} concepts...`);
    await buildClientSide3DSpace(items, `🌐 Skosmos: ${vocabId} (${lang})`, pageBase);
    closeModal('loaderModal');
  } catch (err) {
    setLoaderStatus(`❌ Failed to load Skosmos URL: ${err.message}`);
  }
}

function loadFromLocalTtl() {
  const inp = document.getElementById('ttlFileInput');
  const file = inp.files && inp.files[0];
  if (!file) { alert('Please select a local .ttl file first.'); return; }

  setLoaderStatus(`Parsing ${file.name}...`);
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      const ttl = String(reader.result || '');
      const prefixes = {};
      for (const m of ttl.matchAll(/@prefix\s+([A-Za-z0-9_-]*):\s*<([^>]+)>\s*\./g)) {
        prefixes[m[1]] = m[2];
      }
      const expandUri = (tok) => {
        tok = tok.trim();
        if (tok.startsWith('<') && tok.endsWith('>')) return tok.slice(1, -1);
        const idx = tok.indexOf(':');
        if (idx >= 0) {
          const pre = tok.slice(0, idx), loc = tok.slice(idx + 1);
          if (prefixes[pre]) return prefixes[pre] + loc;
        }
        return tok;
      };

      // Split into subject blocks ending with " ."
      const concepts = new Map();
      const blocks = ttl.split(/\.\s*(?:\r?\n|$)/);
      for (const blk of blocks) {
        const clean = blk.replace(/^\s*#.*$/gm, '').trim();
        if (!clean || clean.startsWith('@prefix') || clean.startsWith('@base')) continue;
        if (!/skos:Concept|skos:prefLabel/i.test(clean)) continue;
        const sm = clean.match(/^(\S+)\s+([\s\S]+)$/);
        if (!sm) continue;
        const subj = expandUri(sm[1]);
        const body = sm[2];
        const prefM = body.match(/skos:prefLabel\s+"([^"]+)"(?:@(de|en|nl|fr))?/i);
        if (!prefM) continue;
        const alts = Array.from(body.matchAll(/skos:altLabel\s+"([^"]+)"/gi)).map(m => m[1]);
        const broadM = body.match(/skos:broader\s+([^;.\s,]+)/i);
        const parentUri = broadM ? expandUri(broadM[1]) : null;
        concepts.set(subj, { t: prefM[1], u: subj, parentUri, alts, c: 'SKOS', p: '' });
      }

      if (concepts.size === 0) throw new Error('No skos:Concept entries with skos:prefLabel found in this .ttl file.');

      // Resolve root category & hierarchy path per concept
      const resolvePath = (uri, depth = 0) => {
        const c = concepts.get(uri);
        if (!c || !c.parentUri || !concepts.has(c.parentUri) || depth > 12) return [];
        const p = concepts.get(c.parentUri);
        return [...resolvePath(c.parentUri, depth + 1), p.t];
      };
      const items = [];
      for (const [uri, obj] of concepts.entries()) {
        const pathArr = resolvePath(uri);
        obj.c = pathArr.length ? pathArr[0] : obj.t;
        obj.p = pathArr.join(' › ');
        items.push(obj);
      }

      setLoaderStatus(`Parsed ${items.length} SKOS concepts from ${file.name}. Building 3D space...`);
      await buildClientSide3DSpace(items, `📄 ${file.name}`, '');
      closeModal('loaderModal');
    } catch (err) {
      setLoaderStatus(`❌ Turtle parse error: ${err.message}`);
    }
  };
  reader.readAsText(file, 'utf-8');
}

// Controls
function zoomAtPoint(factor, mx, my) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const oldScale = scale, newScale = Math.max(0.45, Math.min(180, scale * factor));
  const ratio = newScale / oldScale;
  panX = (mx - w / 2) - (mx - w / 2 - panX) * ratio;
  panY = (my - h / 2) - (my - h / 2 - panY) * ratio;
  scale = newScale; draw();
}
function toggleMode3D() {
  mode3D = !mode3D;
  const b = document.getElementById('btnMode3D'); b.innerText = mode3D ? '🧊 3D' : '🗺️ 2D'; b.classList.toggle('active', mode3D);
  draw();
}
function toggleGravity() {
  gravityOn = !gravityOn;
  document.getElementById('btnGravity').classList.toggle('active', gravityOn);
  if (gravityOn && selectedIdx < 0) {
    const tsIdx = POINTS.findIndex(p => p.t.toLowerCase() === 'terra sigillata');
    selectPoint(tsIdx >= 0 ? tsIdx : 0, true); return;
  }
  if (gravityOn) { panX = 0; panY = 0; scale = Math.max(scale, 1.5); }
  computeGravityTargets();
}
function toggleGlobalNet() { showGlobalNet = !showGlobalNet; document.getElementById('btnGlobalNet').classList.toggle('active', showGlobalNet); draw(); }
function toggleSkosTree() { showSkosTree = !showSkosTree; document.getElementById('btnSkosTree').classList.toggle('active', showSkosTree); draw(); }
function toggleCorpusSize() { corpusSizeMode = !corpusSizeMode; document.getElementById('btnCorpus').classList.toggle('active', corpusSizeMode); draw(); }
function toggleBridgeMode() {
  bridgeMode = !bridgeMode;
  document.getElementById('btnBridge').classList.toggle('active', bridgeMode);
  if (!bridgeMode) { bridgeA = -1; bridgeB = -1; bridgePath = []; }
  renderBridgePanel(); draw();
}
function toggleOptikPopover() {
  const el = document.getElementById('optikPopover');
  const open = el.style.display === 'flex';
  el.style.display = open ? 'none' : 'flex';
  document.getElementById('btnOptik').classList.toggle('active', !open);
}
function toggleAutoOrbit() {
  autoOrbit = !autoOrbit; document.getElementById('btnOrbit').classList.toggle('active', autoOrbit);
  if (autoOrbit && !mode3D) toggleMode3D();
  if (autoOrbit) startAnim();
}
function setPointSize(v) { pointSizeMul = v / 100; document.getElementById('lblPtSize').innerText = pointSizeMul.toFixed(1) + '×'; draw(); }
function setPointAlpha(v) { pointAlphaMul = v / 100; document.getElementById('lblPtAlpha').innerText = v + '%'; draw(); }
function setDepthFog(v) { depthFogStrength = v / 100; document.getElementById('lblFog').innerText = v + '%'; draw(); }
function setNetThresh(v) { globalNetThresh = v / 100; document.getElementById('lblNetThresh').innerText = v + '%'; draw(); }
function setTopK(v) { topKCount = parseInt(v, 10); document.getElementById('lblTopK').innerText = v; if (gravityOn) computeGravityTargets(); else draw(); }

function selectPoint(idx, centerOn = true) {
  if (bridgeMode) {
    if (bridgeA < 0 || bridgeB >= 0) { bridgeA = idx; bridgeB = -1; bridgePath = []; }
    else { bridgeB = idx; bridgePath = findSemanticBridge(bridgeA, bridgeB); }
    renderBridgePanel();
  }
  selectedIdx = idx;
  const p = POINTS[idx];
  if (gravityOn) { panX = 0; panY = 0; scale = Math.max(scale, 1.6); computeGravityTargets(); }
  else if (centerOn && !mode3D) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    scale = Math.max(scale, 3.8);
    const s = Math.min(w, h) * 0.42 * scale;
    panX = -p.x * s; panY = p.y * s;
  }
  const linkHtml = activeSkosmosPageBase
    ? `<a href="${activeSkosmosPageBase + encodeURIComponent(p.u)}" target="_blank" style="color:var(--accent);font-weight:600;text-decoration:none;">Open URI ↗</a>`
    : `<span style="font-family:monospace;font-size:10px;color:var(--muted);">${escapeHtml(p.u.split('/').pop())}</span>`;
  const freqTxt = p.f > 0 ? ` · <strong style="color:#0d9488">${p.f}× in corpus</strong>` : '';
  let html = `<div style="font-weight:700;font-size:14px;color:var(--text);">${escapeHtml(p.t)}</div>`;
  if (p.p) html += `<div style="font-size:10.5px;color:#475569;margin-top:2px;line-height:1.35;">${escapeHtml(p.p)}</div>`;
  html += `<div style="font-size:11px;color:var(--muted);margin:4px 0 9px;display:flex;justify-content:space-between;align-items:center;"><span>${escapeHtml(p.c)}${freqTxt}</span>${linkHtml}</div>`;
  html += `<div style="font-weight:600;font-size:10.5px;text-transform:uppercase;letter-spacing:0.04em;color:var(--muted);margin-bottom:4px;">Top-${topKCount} Semantic Neighbors</div>`;
  for (const [ni, sim] of (p.n || []).slice(0, topKCount)) {
    const np = POINTS[ni];
    html += `<div class="nbr-row" onclick="selectPoint(${ni}, true)"><span>${escapeHtml(np.t)} <small style="color:var(--muted)">(${escapeHtml(np.c)})</small></span><span class="sim-pill">${Math.round(sim*100)}%</span></div>`;
  }
  detailEl.innerHTML = html;
  detailEl.style.display = 'block';
  draw();
}

function findNearestScreen(mx, my) {
  let best = -1, bestD = 169;
  for (let i = 0; i < POINTS.length; i++) {
    if (!visibleCats.has(POINTS[i].c)) continue;
    const d = (scrX[i] - mx) ** 2 + (scrY[i] - my) ** 2;
    if (d < bestD) { bestD = d; best = i; }
  }
  return best;
}

canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('mousedown', e => {
  dragging = true; movedDuringDrag = false;
  panMode = (!mode3D || e.button === 2 || e.shiftKey);
  lastX = e.clientX; lastY = e.clientY;
});
window.addEventListener('mouseup', () => dragging = false);
canvas.addEventListener('mousemove', e => {
  const rect = canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  if (dragging) {
    const dx = e.clientX - lastX, dy = e.clientY - lastY;
    if (Math.abs(dx) + Math.abs(dy) > 2) movedDuringDrag = true;
    if (panMode) { panX += dx; panY += dy; }
    else { rotY += dx * 0.007; rotX = Math.max(-1.45, Math.min(1.45, rotX + dy * 0.007)); }
    lastX = e.clientX; lastY = e.clientY;
    draw(); return;
  }
  const hit = findNearestScreen(mx, my);
  if (hit !== hoveredIdx) { hoveredIdx = hit; draw(); }
  if (hit >= 0) {
    const p = POINTS[hit];
    const fStr = p.f > 0 ? ` · ${p.f}× in corpus` : '';
    tooltip.style.display = 'block';
    tooltip.style.left = (mx + 14) + 'px';
    tooltip.style.top = (my - 10) + 'px';
    tooltip.innerHTML = `<div style="font-weight:700;">${escapeHtml(p.t)}</div><div style="font-size:11px;color:var(--muted);margin-top:2px;">${escapeHtml(p.c)}${fStr}${p.p ? ' · ' + escapeHtml(p.p) : ''}</div>`;
  } else { tooltip.style.display = 'none'; }
});
canvas.addEventListener('click', e => {
  if (movedDuringDrag) return;
  const rect = canvas.getBoundingClientRect();
  const hit = findNearestScreen(e.clientX - rect.left, e.clientY - rect.top);
  if (hit >= 0) selectPoint(hit, false);
});
canvas.addEventListener('dblclick', e => {
  const rect = canvas.getBoundingClientRect();
  zoomAtPoint(1.9, e.clientX - rect.left, e.clientY - rect.top);
});
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  const rect = canvas.getBoundingClientRect();
  zoomAtPoint(e.deltaY < 0 ? 1.2 : 0.83, e.clientX - rect.left, e.clientY - rect.top);
}, { passive: false });

function resetView() {
  scale = 1.0; panX = 0; panY = 0; rotY = 0.42; rotX = 0.24;
  selectedIdx = -1; detailEl.style.display = 'none';
  bridgeA = -1; bridgeB = -1; bridgePath = []; renderBridgePanel();
  if (gravityOn) toggleGravity();
  draw();
}

function renderSearch() {
  const q = searchBox.value.trim().toLowerCase();
  resultsEl.innerHTML = '';
  const matches = [];
  for (let i = 0; i < POINTS.length; i++) {
    if (!q || POINTS[i].t.toLowerCase().includes(q) || (POINTS[i].p || '').toLowerCase().includes(q)) matches.push(i);
    if (matches.length >= 60) break;
  }
  for (const idx of matches) {
    const p = POINTS[idx];
    const div = document.createElement('div');
    div.className = 'item' + (idx === selectedIdx ? ' sel' : '');
    const fTag = p.f > 0 ? ` <span style="color:#0d9488;font-weight:600;">· ${p.f}×</span>` : '';
    div.innerHTML = `<div style="font-weight:600;">${escapeHtml(p.t)}${fTag}</div><div class="item-cat">${escapeHtml(p.c)}${p.p ? ' · ' + escapeHtml(p.p) : ''}</div>`;
    div.onclick = () => selectPoint(idx, true);
    resultsEl.appendChild(div);
  }
}
searchBox.addEventListener('input', renderSearch);

// Restore saved Gemini key if present (strictly local in browser)
try {
  const savedKey = localStorage.getItem('skos_viewer_gemini_key');
  if (savedKey) document.getElementById('geminiKeyInput').value = savedKey;
} catch (_e) {}

// Initialize preloaded HECTOR space
initDataset(PRELOADED_POINTS, PRELOADED_CLUSTERS, '🌐 HECTOR (__MODEL_NAME__)', 'https://vocabs.bcdh.uni-bonn.de/hector/de/page/?uri=');
resize();
</script>
</body>
</html>"""
