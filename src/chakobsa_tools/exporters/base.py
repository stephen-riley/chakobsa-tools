"""Pluggable exporter protocol for audit punch-list and attestation outputs."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from chakobsa_tools.models import AttestationRecord, PunchListEntry


@runtime_checkable
class Exporter(Protocol):
    """Protocol implemented by audit output writers (CSV, MediaWiki, etc.)."""

    def export(
        self,
        entries: Sequence[PunchListEntry],
        attestations: Sequence[AttestationRecord],
        output_dir: Path,
    ) -> list[Path]:
        """Write punch-list entries and attestations under `output_dir` and return file paths."""
        ...
