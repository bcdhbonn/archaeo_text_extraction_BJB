"""Centralized configuration and path resolution for ArchaeoExtract."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def ensure_utf8_stdout() -> None:
    """Ensure UTF-8 output on Windows terminals to prevent UnicodeEncodeError."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def get_project_root() -> Path:
    """Return the repository root directory."""
    env_root = os.environ.get("ARCHAEO_PROJECT_ROOT")
    if env_root:
        return Path(env_root).resolve()
    # src/archaeo_extract/config.py -> repo root is 3 parents up
    return Path(__file__).resolve().parents[2]


def get_pdf_search_dirs() -> list[Path]:
    """Return ordered list of directories searched when resolving relative PDF filenames."""
    root = get_project_root()
    dirs: list[Path] = [Path.cwd(), root, root / "docs"]
    env_dir = os.environ.get("ARCHAEO_PDF_DIR")
    if env_dir:
        dirs.insert(0, Path(env_dir))
    return dirs


def find_pdf(filename: str | Path) -> Path | None:
    """Locate a PDF file by absolute path, workspace path, or ARCHAEO_PDF_DIR."""
    p = Path(filename)
    if p.is_file():
        return p.resolve()
    if p.suffix.lower() != ".pdf":
        p_pdf = p.with_suffix(".pdf")
        if p_pdf.is_file():
            return p_pdf.resolve()

    target_lower = p.name.lower()
    target_pdf_lower = target_lower if target_lower.endswith(".pdf") else f"{target_lower}.pdf"

    for base in get_pdf_search_dirs():
        if not base.exists():
            continue
        direct = base / p.name
        if direct.is_file():
            return direct.resolve()
        direct_pdf = base / target_pdf_lower
        if direct_pdf.is_file():
            return direct_pdf.resolve()
        # Recursive search for nested year folders
        for dirpath, _, files in os.walk(base):
            for fname in files:
                fl = fname.lower()
                if fl == target_lower or fl == target_pdf_lower:
                    return (Path(dirpath) / fname).resolve()
    return None


def get_vocab_ttl_path() -> Path:
    """Resolve path to arch_vocab_rhineland.ttl."""
    env_vocab = os.environ.get("ARCHAEO_VOCAB_TTL")
    if env_vocab and Path(env_vocab).is_file():
        return Path(env_vocab).resolve()
    return get_project_root() / "arch_vocab_rhineland.ttl"


def get_vocab_json_path() -> Path:
    """Resolve path to vocabularies.json."""
    return get_project_root() / "vocabularies.json"


def get_gazetteer_path() -> Path:
    """Resolve path to gaz_rheinland.csv."""
    return get_project_root() / "gaz_rheinland.csv"


def get_google_api_key() -> str | None:
    """Resolve Gemini API key from environment or local google_API.txt."""
    key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if key:
        return key.strip()
    key_file = get_project_root() / "google_API.txt"
    if key_file.is_file():
        try:
            content = key_file.read_text(encoding="utf-8").strip()
            if content:
                return content
        except OSError:
            pass
    return None


DEFAULT_GEMINI_MODEL = os.environ.get("ARCHAEO_GEMINI_MODEL", "gemini-3.5-flash")
