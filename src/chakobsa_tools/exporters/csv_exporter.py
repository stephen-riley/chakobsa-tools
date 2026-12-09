"""Deterministic CSV exporter for punch_list.csv and attestations.csv."""

from __future__ import annotations

import csv
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path

from chakobsa_tools.models import (
    AttestationRecord,
    ClassificationStatus,
    PunchListEntry,
)

PUNCH_LIST_COLUMNS: tuple[str, ...] = (
    "entry_id",
    "status",
    "lemma",
    "is_reconstructed",
    "pos",
    "inferred_meaning",
    "suspected_base_root",
    "root_modifier",
    "base_root_on_wiki",
    "base_root_wiki_gloss",
    "collision_wiki_page",
    "attested_forms",
    "redlink_titles",
    "morphological_notes",
    "alternate_hypotheses",
    "attestation_count",
    "confidence",
    "sample_cue_ids",
)

ATTESTATIONS_COLUMNS: tuple[str, ...] = (
    "entry_id",
    "lemma",
    "surface_token",
    "redlink_source_url",
    "script_id",
    "scene",
    "cue_id",
    "speaker",
    "aligned_literal_gloss",
    "chakobsa_line",
    "phonetic_line",
    "literal_line",
    "english_line",
)

_STATUS_ORDER: dict[ClassificationStatus, int] = {
    ClassificationStatus.MISSING_ROOT: 0,
    ClassificationStatus.MISSING_DERIVED_LEMMA: 1,
    ClassificationStatus.POS_COLLISION: 2,
    ClassificationStatus.NEEDS_REVIEW: 3,
    ClassificationStatus.UNATTESTED_IN_SCRIPTS: 4,
    ClassificationStatus.EXISTING_LEMMA_INFLECTION: 5,
}


def _format_bool(value: bool) -> str:
    return "true" if value else "false"


def _format_lemma(lemma: str, is_reconstructed: bool) -> str:
    bare = lemma.lstrip("*").strip()
    if not bare:
        return ""
    return f"*{bare}" if is_reconstructed else bare


def _format_multi_value(values: Sequence[str]) -> str:
    cleaned = sorted({v.strip() for v in values if v and v.strip()})
    return "; ".join(cleaned)


def _format_confidence(value: float) -> str:
    return f"{round(float(value), 4):.4f}"


def _write_csv_atomic(
    target_path: Path,
    fieldnames: Sequence[str],
    rows: Sequence[dict[str, str | int]],
) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(target_path.parent),
        prefix=f".{target_path.stem}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(
                fh,
                fieldnames=list(fieldnames),
                lineterminator="\n",
                extrasaction="raise",
            )
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp_name, target_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


class CsvExporter:
    """Writes deterministic, UTF-8 LF-delimited punch_list.csv and attestations.csv files."""

    def export(
        self,
        entries: Sequence[PunchListEntry],
        attestations: Sequence[AttestationRecord],
        output_dir: Path,
    ) -> list[Path]:
        """Serialize sorted entries and attestations to `output_dir` and return both paths."""
        resolved_dir = Path(output_dir)
        resolved_dir.mkdir(parents=True, exist_ok=True)

        sorted_entries = sorted(
            entries,
            key=lambda e: (
                _STATUS_ORDER.get(e.status, 99),
                -e.attestation_count,
                e.lemma.lstrip("*").lower(),
                e.lemma.lower(),
                e.pos.lower(),
                e.entry_id,
            ),
        )

        entry_rank: dict[str, int] = {}
        entry_lemma_map: dict[str, str] = {}
        punch_rows: list[dict[str, str | int]] = []

        for idx, entry in enumerate(sorted_entries):
            formatted_lemma = _format_lemma(entry.lemma, entry.is_reconstructed)
            if entry.entry_id not in entry_rank:
                entry_rank[entry.entry_id] = idx
            if entry.entry_id not in entry_lemma_map:
                entry_lemma_map[entry.entry_id] = formatted_lemma

            punch_rows.append(
                {
                    "entry_id": entry.entry_id,
                    "status": entry.status.value,
                    "lemma": formatted_lemma,
                    "is_reconstructed": _format_bool(entry.is_reconstructed),
                    "pos": entry.pos,
                    "inferred_meaning": entry.inferred_meaning,
                    "suspected_base_root": entry.suspected_base_root,
                    "root_modifier": entry.root_modifier,
                    "base_root_on_wiki": _format_bool(entry.base_root_on_wiki),
                    "base_root_wiki_gloss": entry.base_root_wiki_gloss,
                    "collision_wiki_page": entry.collision_wiki_page,
                    "attested_forms": _format_multi_value(entry.attested_forms),
                    "redlink_titles": _format_multi_value(entry.redlink_titles),
                    "morphological_notes": entry.morphological_notes,
                    "alternate_hypotheses": _format_multi_value(entry.alternate_hypotheses),
                    "attestation_count": entry.attestation_count,
                    "confidence": _format_confidence(entry.confidence),
                    "sample_cue_ids": _format_multi_value(entry.sample_cue_ids),
                }
            )

        sorted_attestations = sorted(
            attestations,
            key=lambda a: (
                entry_rank.get(a.entry_id, len(sorted_entries)),
                a.entry_id,
                a.script_id,
                a.cue_id,
                a.surface_token.lower(),
                a.chakobsa_line,
                a.aligned_literal_gloss,
            ),
        )

        att_rows: list[dict[str, str | int]] = [
            {
                "entry_id": att.entry_id,
                "lemma": entry_lemma_map.get(att.entry_id, att.lemma),
                "surface_token": att.surface_token,
                "redlink_source_url": att.redlink_source_url,
                "script_id": att.script_id,
                "scene": att.scene,
                "cue_id": att.cue_id,
                "speaker": att.speaker,
                "aligned_literal_gloss": att.aligned_literal_gloss,
                "chakobsa_line": att.chakobsa_line,
                "phonetic_line": att.phonetic_line,
                "literal_line": att.literal_line,
                "english_line": att.english_line,
            }
            for att in sorted_attestations
        ]

        punch_list_path = resolved_dir / "punch_list.csv"
        attestations_path = resolved_dir / "attestations.csv"
        _write_csv_atomic(punch_list_path, PUNCH_LIST_COLUMNS, punch_rows)
        _write_csv_atomic(attestations_path, ATTESTATIONS_COLUMNS, att_rows)
        return [punch_list_path, attestations_path]
