"""Phase 2 MediaWiki wikitext exporter stub conforming to the Exporter protocol."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from chakobsa_tools.models import AttestationRecord, PunchListEntry


class MediaWikiExporter:
    """Stub exporter reserved for Phase 2 MediaWiki wikitext generation.

    Phase 2 Design:
        1. Emit a MediaWiki-formatted curator punch-list summary page grouping
           ``PunchListEntry`` records by ``ClassificationStatus`` (``MISSING_ROOT``,
           ``MISSING_DERIVED_LEMMA``, ``POS_COLLISION``, ``NEEDS_REVIEW``,
           ``UNATTESTED_IN_SCRIPTS``, ``EXISTING_LEMMA_INFLECTION``), including links
           to suspected base roots and collision pages.
        2. Emit per-lemma starter wikitext stubs following ``wiki.languageinvention.com``
           conventions: ``==Chakobsa==`` language header, ``===Etymology===``
           derivation from ``suspected_base_root`` and ``root_modifier``, POS section
           (``====Noun====`` / ``====Verb====`` / etc.) with inferred definitions,
           Lua inflection template invocations (declension/conjugation), and
           script attestation citations drawn from ``AttestationRecord`` rows.
    """

    def export(
        self,
        entries: Sequence[PunchListEntry],
        attestations: Sequence[AttestationRecord],
        output_dir: Path,
    ) -> list[Path]:
        """Raise NotImplementedError; MediaWiki wikitext generation is deferred to Phase 2."""
        raise NotImplementedError("MediaWikiExporter is planned for Phase 2")
