"""Declarative JSON profile loader (`profiles/*.json`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import get_project_root


def get_profiles_dir(root_dir: Path | None = None) -> Path:
    return (root_dir or get_project_root()) / "profiles"


def load_all_profiles(root_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load all declarative extraction profiles from `profiles/*.json`."""
    pdir = get_profiles_dir(root_dir)
    profiles: dict[str, dict[str, Any]] = {}
    if not pdir.is_dir():
        return profiles
    for path in sorted(pdir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            pid = str(data.get("id") or path.stem).strip().lower()
            data["id"] = pid
            profiles[pid] = data
        except Exception as exc:
            print(f"⚠️ Konnte Profil {path.name} nicht laden: {exc}")
    return profiles


def save_profile(profile_data: dict[str, Any], root_dir: Path | None = None) -> Path:
    """Save a declarative JSON profile into `profiles/<id>.json`."""
    pid = str(profile_data.get("id", "")).strip().lower()
    if not pid:
        raise ValueError("Profil benötigt ein 'id'-Feld.")
    pdir = get_profiles_dir(root_dir)
    pdir.mkdir(parents=True, exist_ok=True)
    out = pdir / f"{pid}.json"
    out.write_text(json.dumps(profile_data, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
