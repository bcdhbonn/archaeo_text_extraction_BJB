# SKOS Embedding & Hierarchy Viewer — Scientific Manual & User Guide

**Standalone Interactive 3D Semantic Space, Gravity-Orbit & SKOS Taxonomy Explorer**

The **SKOS Embedding & Hierarchy Viewer** (`skos_embedding_viewer.html`) is a zero-dependency, browser-based scientific visualization and inspection tool designed for controlled vocabularies encoded in **SKOS (Simple Knowledge Organization System, W3C Recommendation)**. It juxtaposes two fundamentally different representations of domain knowledge in a unified 3D interactive space:

1. **Curated Ontological Structure (SKOS Taxonomy)**: Explicit `skos:broader` / `skos:narrower` parent-child trees maintained by domain experts (e.g., archaeologists, archivists, museum curators).
2. **Distributional Semantic Space (Dense Neural Embeddings)**: Continuous high-dimensional vector representations capturing latent contextual, functional, and cross-branch semantic similarity.

Out of the box, the viewer ships preloaded with the live **HECTOR** archaeological vocabulary (`https://vocabs.bcdh.uni-bonn.de/hector/de/`, 4,558 concepts across *Datierung*, *Befund*, and *Fund*) embedded with `gemini-embedding-001` (3,072 dimensions). In addition, users can load **any live Skosmos endpoint** via URL or **any local SKOS Turtle (`.ttl`) file** directly inside the browser.

---

## Table of Contents

1. [Research Motivation](#1-research-motivation)
2. [Data Model & Supported Input Sources](#2-data-model--supported-input-sources)
3. [Mathematical & Algorithmic Foundations](#3-mathematical--algorithmic-foundations)
   - [3.1 Hierarchy-Augmented Concept Serialization](#31-hierarchy-augmented-concept-serialization)
   - [3.2 Dense Embedding Space & Exact Cosine Similarity](#32-dense-embedding-space--exact-cosine-similarity)
   - [3.3 Dimensionality Reduction: PCA(50) → 3D t-SNE & Interpretive Caveats](#33-dimensionality-reduction-pca50--3d-t-sne--interpretive-caveats)
   - [3.4 Gravity Orbit Mode (Fibonacci-Sphere Exact Similarity Mapping)](#34-gravity-orbit-mode-fibonacci-sphere-exact-similarity-mapping)
   - [3.5 Semantic Bridge (Dijkstra Shortest-Path Reasoning)](#35-semantic-bridge-dijkstra-shortest-path-reasoning)
   - [3.6 Client-Side Browser Modes: Live Gemini API vs. Offline TF-IDF Fallback](#36-client-side-browser-modes-live-gemini-api-vs-offline-tf-idf-fallback)
4. [Interactive Interface & Controls Reference](#4-interactive-interface--controls-reference)
5. [Loading Custom Vocabularies (Skosmos URL & Local `.ttl`)](#5-loading-custom-vocabularies-skosmos-url--local-ttl)
6. [CLI Reproducibility & Custom Pre-Built Exports](#6-cli-reproducibility--custom-pre-built-exports)
7. [Methodological Limitations & Best Practices](#7-methodological-limitations--best-practices)
8. [Citation](#8-citation)

---

## 1. Research Motivation

Controlled vocabularies in the Digital Humanities and Heritage Science (such as **HECTOR**, **Getty AAT**, **FISH Thesauri**, or **PACTOLS**) organize domain concepts into strict poly- or monohierarchical trees. While these trees guarantee unambiguous URI identifiers and taxonomic precision, they exhibit two structural limitations in automated text extraction and information retrieval:

- **Cross-Branch Blindness**: Functionally related concepts often reside in distant taxonomic branches (e.g., *Hypokaustum* under architectural features vs. *Tubulus* / *Suspensura* under ceramic building materials).
- **Lexical & Typological Opacity**: Specialist typological codes (e.g., *Alzei 27*, *Niederbieber 89*, *Drag. 37*) share little surface string similarity with their superordinate ware class (*Terra Sigillata*) or with each other, even though they co-occur in identical archaeological contexts.

By projecting **hierarchy-augmented neural embeddings** alongside the **curated SKOS tree** in one interactive canvas, researchers can:
- Audit embedding quality before deploying semantic retrieval or hybrid RAG/RRF entity linking.
- Detect missing `skos:related` associative links or inconsistent taxonomic placements.
- Contrast **expert-curated taxonomy** (`🌳 SKOS Tree` edges) with **AI-inferred semantic proximity** (`🕸️ AI Net` edges).
- Overlay **empirical corpus frequencies** (`📊 Corpus` mode) to identify over- or under-represented branches in a digitized excavation report corpus (e.g., *Bonner Jahrbücher*).

---

## 2. Data Model & Supported Input Sources

Every concept $i \in \{1, \dots, N\}$ in the viewer is represented as a node with:

| Field | Description |
| :--- | :--- |
| `t` (`prefLabel`) | Preferred human-readable label (e.g., `Terra Sigillata`, `Alzei 27`) |
| `c` (`facet` / `topConcept`) | Top-level SKOS facet or thematic category (drives node color & filter chips) |
| `u` (`URI`) | Persistent Linked Open Data identifier (e.g., `https://vocabs.bcdh.uni-bonn.de/hector/...`) |
| `p` (`broaderPath`) | Full ancestral lineage from top concept to immediate parent (e.g., `Fund › Gefäßkeramik › Terra Sigillata`) |
| `h` (`parentIdx`) | Index of the immediate `skos:broader` parent concept (`-1` for top concepts) |
| `f` (`corpusFreq`) | Optional empirical occurrence count across an annotated text corpus |
| `(x, y, z)` | Normalized 3D coordinates in $[-1, 1]^3$ |
| `n` (`topNeighbors`) | Precomputed list of Top-25 semantic neighbors $[(j, s_{ij})]$ with exact cosine similarity $s_{ij} \in [0, 1]$ |

### Supported Data Sources

1. **Preloaded HECTOR Snapshot (Default)**: 4,558 official concepts from the University of Bonn HECTOR Skosmos instance, pre-embedded with `gemini-embedding-001` (3,072-D) and projected via `PCA(50) → 3D t-SNE`.
2. **Any Live Skosmos Server (REST v1 API)**: Any public Skosmos instance with CORS enabled (`Access-Control-Allow-Origin: *`). The viewer automatically normalizes browser URLs (e.g. `https://vocabs.bcdh.uni-bonn.de/hector/de/`) to the Skosmos REST v1 endpoint (`/rest/v1/<vocabId>`), queries `/topConcepts?lang=<lang>`, and performs a parallel breadth-first traversal (BFS) over `/children?uri=...&lang=<lang>`.
3. **Any Local SKOS Turtle (`.ttl`) File**: Parsed entirely client-side via the browser `FileReader` API (no server upload). Extracts `@prefix` declarations, `skos:Concept` subjects, `skos:prefLabel`, `skos:altLabel`, and `skos:broader` links, and reconstructs full ancestry paths.

---

## 3. Mathematical & Algorithmic Foundations

### 3.1 Hierarchy-Augmented Concept Serialization

Embedding isolated concept labels (such as `"Alzei 27"` or `"Niederbieber 89"`) often fails because short archaeological type codes lack lexical cues for a general-purpose language model. To inject domain taxonomy into the neural representation, each concept $i$ is serialized into a **hierarchy-augmented context string** prior to embedding:

$$\text{text}(i) = \text{prefLabel}_i \; \Vert \; \text{`` (''} \; \Vert \; \text{facet}_i \; \Vert \; \text{`` · ''} \; \Vert \; \text{broaderPath}_i \; \Vert \; \text{``)''} \; \Vert \; \text{synonyms}_i$$

For example:
```text
Alzei 27 (Fund · Keramik › Gefäßkeramik › Terra Sigillata › Schüssel) – Synonyms: Alzey 27
```

**Empirical effect on HECTOR**:
Without hierarchy augmentation, *Alzei 27* and *Niederbieber 89* drift into separate regions of the embedding space. With hierarchy augmentation:
- $\cos(\text{Alzei 27}, \text{Niederbieber 89}) = 0.740$
- $\cos(\text{Niederbieber 89}, \text{Terra Sigillata}) = 0.745$
- $\cos(\text{Hypokaustum}, \text{Heizanlage}) = 0.799$

### 3.2 Dense Embedding Space & Exact Cosine Similarity

Each serialized concept string $\text{text}(i)$ is encoded by `gemini-embedding-001` (with `task_type="SEMANTIC_SIMILARITY"`) into a dense vector $\mathbf{v}_i \in \mathbb{R}^{3072}$. All vectors are $L_2$-normalized onto the unit hypersphere $\mathbb{S}^{3071}$:

$$\hat{\mathbf{v}}_i = \frac{\mathbf{v}_i}{\|\mathbf{v}_i\|_2}$$

Pairwise semantic similarity between concepts $i$ and $j$ is then given by the exact inner product (cosine similarity):

$$s_{ij} = \cos(\mathbf{v}_i, \mathbf{v}_j) = \hat{\mathbf{v}}_i^\top \hat{\mathbf{v}}_j \in [-1, 1]$$

Crucially, **all numerical similarity badges (%), AI Net edges, Top-$K$ neighbor lists, Gravity Orbit radii, and Semantic Bridge edge weights are computed from exact 3,072-D cosine similarities** — never from distorted 2D/3D screen distances.

### 3.3 Dimensionality Reduction: PCA(50) → 3D t-SNE & Interpretive Caveats

To render the 3,072-dimensional space on a 3D canvas, the CLI builder applies a two-stage pipeline:

1. **Linear Denoising via PCA(50)**: Reduces $\mathbb{R}^{3072} \to \mathbb{R}^{50}$ to suppress isotropic high-dimensional noise and accelerate neighborhood distance computation.
2. **Nonlinear 3D Manifold Projection via Barnes-Hut t-SNE**: Minimizes the Kullback-Leibler divergence $D_{\text{KL}}(P \,\|\, Q)$ between high-dimensional Gaussian neighborhood probabilities $p_{ij}$ (with perplexity $\approx 30$ and cosine metric) and low-dimensional Student-$t$ probabilities $q_{ij}$ in $\mathbb{R}^3$.

> **Scientific Caveat (Global vs. Local Distances)**: t-SNE faithfully preserves *local* neighborhood structure (dense clusters of closely related concepts), but **global distances between far-apart clusters and absolute cluster diameters are non-metric**. Researchers should never interpret raw Euclidean separation between distant clusters in t-SNE space as an exact similarity ratio. Whenever exact quantitative similarity to a focal concept is required, activate **Gravity Orbit Mode**.

### 3.4 Gravity Orbit Mode (Fibonacci-Sphere Exact Similarity Mapping)

When a concept $c$ is selected and **🧲 Gravity** is enabled, the viewer smoothly animates from the global t-SNE manifold into an **exact metric radial layout** centered on $c$:

- The focal concept $c$ moves to the origin $(0, 0, 0)$.
- Each of its Top-$K$ neighbors $j$ (with exact cosine similarity $s_{cj}$) is placed on a concentric 3D spherical shell whose radius is inversely proportional to exact similarity:

$$r(s_{cj}) = 0.20 + (1 - \text{clamp}(s_{cj}, 0.45, 0.99)) \times 1.15$$

- Angular coordinates $(\phi_k, \theta_k)$ are distributed uniformly across the sphere using the **Golden-Angle Fibonacci Spiral** to prevent visual overlap:

$$\phi_k = \arccos\!\left(1 - \frac{2(k + 0.5)}{K}\right), \qquad \theta_k = \pi(1 + \sqrt{5})\, k$$

- Concentric reference rings at **90%**, **80%**, and **70%** cosine similarity provide an immediate visual ruler, while non-neighbor concepts recede into a muted outer shell.

### 3.5 Semantic Bridge (Dijkstra Shortest-Path Reasoning)

The **🌉 Bridge** tool constructs an undirected weighted semantic graph $G = (V, E)$ from the union of all Top-25 neighbor lists. Each edge $(u, v) \in E$ is assigned a **semantic distance cost**:

$$w(u, v) = \max\!\big(0.01,\; 1 - s_{uv}\big)$$

Given any two user-selected concepts $A, B \in V$, **Dijkstra's algorithm** computes the minimum-cost path $A = v_0 \to v_1 \to \dots \to v_m = B$. This reveals conceptual "stepping stones" bridging distant domains (for example, how an architectural feature connects via material and functional terms to a specific ceramic vessel type).

### 3.6 Client-Side Browser Modes: Live Gemini API vs. Offline TF-IDF Fallback

When a user loads a custom vocabulary inside the browser (via **Skosmos URL** or **local `.ttl` file**), the viewer supports two computation engines:

1. **Live Dense Gemini Embeddings (Optional API Key)**:
   - If the user enters a Google Gemini API key in the *Load SKOS* modal (stored exclusively in browser `localStorage`, never sent to any third-party server), the browser calls `gemini-embedding-001:batchEmbedContents` directly in batches of 50 with automatic HTTP 429 rate-limit backoff.
   - Exact Top-25 cosine neighbors are computed in-browser, and the 3,072-D vectors are projected to 3D via **Gram-Schmidt orthogonalized Power-Iteration PCA(3)**.
2. **Instant Offline TF-IDF + SKOS Spring Layout (No API Key Required)**:
   - If no API key is provided, the browser constructs L2-normalized **word + character 3-gram TF-IDF vectors** over each concept's `prefLabel + broaderPath + altLabel` strings (combining lexical morphology with taxonomic ancestry).
   - Top-25 sparse cosine neighbors are computed via an inverted index in milliseconds, and 3D coordinates are initialized on Fibonacci category anchors followed by 28 iterations of 3D spring relaxation pulling SKOS children and semantic neighbors together.

---

## 4. Interactive Interface & Controls Reference

| Control | Function |
| :--- | :--- |
| **Left Drag** | Orbit in 3D mode / Pan in 2D mode |
| **Right Drag** or **Shift + Drag** | Pan the viewport in 3D mode |
| **Mouse Wheel** / **Double-Click** | Smooth zoom centered on the cursor (up to 180×) |
| **🧊 3D / 🗺️ 2D** | Toggle between perspective 3D orbit projection and flat 2D projection |
| **🧲 Gravity** | Toggle Gravity Orbit Mode around the selected concept (concentric 90% / 80% / 70% rings) |
| **🕸️ AI Net** | Toggle global semantic similarity edges above the configured cosine threshold |
| **🌳 SKOS Tree** | Toggle official curated `skos:broader` parent-child edges (dashed emerald lines) |
| **🌉 Bridge** | Click two concepts $A$ and $B$ to highlight the shortest semantic path in orange |
| **📊 Corpus** | Scale node radii logarithmically by empirical corpus frequency ($\log(1 + f)$) |
| **🎨 Display** | Opens the Display & Physics popover: **Node Size** (0.4×–2.6×), **Opacity** (25%–100%), **3D Depth Fog** (0%–100%), **AI Net Threshold** (50%–95%), **Top-K Neighbors** (5–25), **Show %**, and **Auto Labels** |
| **🔄 Orbit** | Toggle continuous smooth 3D rotation (ideal for live presentations) |
| **📸 PNG** | Export a crisp **2× Retina publication-ready PNG** directly from the canvas |
| **📂 Load SKOS** | Open the Data Source Loader modal (Skosmos URL, local `.ttl`, or reset to HECTOR) |
| **📖 Manual** | Open the embedded scientific quick-reference manual inside the viewer |

---

## 5. Loading Custom Vocabularies (Skosmos URL & Local `.ttl`)

### Option A: Live Skosmos Server URL
1. Click **📂 Load SKOS** in the top-left bar.
2. Paste any Skosmos vocabulary URL (e.g., `https://vocabs.bcdh.uni-bonn.de/hector/de/` or any `/rest/v1/<vocab>` endpoint).
3. Select the preferred language (`de`, `en`, `nl`, `fr`) and set the maximum concept limit (default `1,500`; increase if needed).
4. *(Optional)* Enter a Gemini API key if you want live 3,072-D neural embeddings; leave empty for instant offline TF-IDF + hierarchy layout.
5. Click **Load from Skosmos**.

> **CORS Note**: Browser security requires the target Skosmos server to send `Access-Control-Allow-Origin: *`. If a server blocks cross-origin requests, export its vocabulary as RDF/Turtle (`.ttl`) and use Option B below.

### Option B: Local SKOS Turtle (`.ttl`) File
1. Click **📂 Load SKOS** in the top-left bar.
2. Under **Option B — Load Local SKOS Turtle (`.ttl`) File**, select any `.ttl` file from disk.
3. Click **Parse & Visualize `.ttl`**. All parsing happens locally in your browser; no data leaves your machine.

---

## 6. CLI Reproducibility & Custom Pre-Built Exports

To pre-compute full 3,072-D Gemini embeddings and `PCA(50) → 3D t-SNE` coordinates offline and bake them into a standalone HTML file for sharing or archival:

```bash
# 1. Sync the live HECTOR vocabulary (or supply --ttl my_vocab.ttl)
python -m archaeo_extract sync-hector

# 2. Build hierarchy-augmented Gemini embeddings (requires GEMINI_API_KEY in .env)
python -m archaeo_extract build-embeddings --vocab vocabularies.json --out vocab_embeddings.npz

# 3. Generate the standalone English SKOS Embedding & Hierarchy Viewer
python -m archaeo_extract build-skos-viewer --npz vocab_embeddings.npz --out skos_embedding_viewer.html
```

The resulting `skos_embedding_viewer.html` is a single self-contained file that opens directly via `file://` in any modern browser (Chrome, Firefox, Edge, Safari) with no web server required.

---

## 7. Methodological Limitations & Best Practices

- **No Metric Interpretation of Global t-SNE Gaps**: Always verify apparent distances by clicking a concept (inspecting the exact cosine `%` in the sidebar) or enabling **🧲 Gravity**.
- **Comparing Tree vs. Space**: Activate both **🌳 SKOS Tree** (dashed emerald) and **🕸️ AI Net** (solid slate/indigo) simultaneously to spot where neural semantics transcend strict taxonomic boundaries.
- **API Key Privacy**: Never hardcode API keys into shared HTML files. The viewer never embeds any credentials in its HTML output; optional browser API keys stay strictly inside the user's local browser storage.

---

## 8. Citation

If you use the **SKOS Embedding & Hierarchy Viewer** or its hierarchy-augmented SKOS embedding methodology in academic research, please cite:

```bibtex
@software{bcdh_skos_embedding_viewer_2026,
  title        = {SKOS Embedding \& Hierarchy Viewer: Interactive 3D Semantic Space and Taxonomy Explorer for Archaeological Vocabularies},
  author       = {Bonn Center for Digital Humanities (BCDH) / ArchaeoExtract Project},
  year         = {2026},
  url          = {https://github.com/bcdhbonn/archaeo_text_extraction_BJB},
  note         = {Standalone HTML5 3D viewer with hierarchy-augmented dense embeddings, Gravity-Orbit inspection, Skosmos REST v1 and local SKOS Turtle (.ttl) support}
}
```
