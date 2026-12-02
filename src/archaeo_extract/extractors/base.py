"""Base types and interface for extraction profiles."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ExtractionResult:
    profile: str
    source_pdf: Path
    records: list[dict[str, Any]]
    raw_text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseExtractor(ABC):
    name: str = ""
    label: str = ""
    description: str = ""

    @abstractmethod
    def extract(
        self,
        pdf_path: str | Path,
        start_page: int = 1,
        end_page: int | None = None,
        **kwargs: Any,
    ) -> ExtractionResult:
        """Run extraction on a PDF and return structured records."""

    @abstractmethod
    def save_outputs(self, result: ExtractionResult, out_dir: str | Path) -> dict[str, Path]:
        """Persist extracted records and companion artifacts to disk."""
