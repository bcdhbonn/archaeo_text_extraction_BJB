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
    base = f"{item['term']} ({cat})"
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

    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        resp = client.models.embed_content(model=model_name, contents=batch)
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
