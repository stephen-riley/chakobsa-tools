"""Pluggable exporter protocol for audit todo list and attestation outputs."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from chakobsa_tools.models import AttestationRecord, TodoListEntry


@runtime_checkable
class Exporter(Protocol):
    """Protocol implemented by audit output writers (CSV, MediaWiki, etc.)."""

    def export(
        self,
        entries: Sequence[TodoListEntry],
        attestations: Sequence[AttestationRecord],
        output_dir: Path,
    ) -> list[Path]:
        """Write todo list entries and attestations under `output_dir` and return file paths."""
        ...
