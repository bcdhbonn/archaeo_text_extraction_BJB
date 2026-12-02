"""Profile registry for selectable archaeological extraction profiles (BJB, CVA, ...)."""

from __future__ import annotations

from .base import BaseExtractor, ExtractionResult
from .bjb import BjbExtractor
from .cva import CvaExtractor

PROFILE_REGISTRY: dict[str, type[BaseExtractor]] = {
    "bjb": BjbExtractor,
    "cva": CvaExtractor,
}


def get_extractor(profile: str, **kwargs) -> BaseExtractor:
    """Instantiate an extractor by profile name (case-insensitive)."""
    key = profile.strip().lower()
    if key not in PROFILE_REGISTRY:
        available = ", ".join(sorted(PROFILE_REGISTRY.keys()))
        raise ValueError(f"Unbekanntes Profil '{profile}'. Verfügbare Profile: {available}")
    return PROFILE_REGISTRY[key](**kwargs)


def list_profiles() -> list[dict[str, str]]:
    """Return metadata for all registered extraction profiles."""
    return [
        {"name": cls.name, "label": cls.label, "description": cls.description}
        for cls in PROFILE_REGISTRY.values()
    ]


__all__ = ["BaseExtractor", "ExtractionResult", "BjbExtractor", "CvaExtractor", "PROFILE_REGISTRY", "get_extractor", "list_profiles"]
