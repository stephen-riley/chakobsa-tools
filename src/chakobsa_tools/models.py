"""Core domain models and classification taxonomy for chakobsa-tools."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class ClassificationStatus(StrEnum):
    """Curator action status assigned to each audited vocabulary entry."""

    MISSING_ROOT = "MISSING_ROOT"
    MISSING_DERIVED_LEMMA = "MISSING_DERIVED_LEMMA"
    POS_COLLISION = "POS_COLLISION"
    EXISTING_LEMMA_INFLECTION = "EXISTING_LEMMA_INFLECTION"
    UNATTESTED_IN_SCRIPTS = "UNATTESTED_IN_SCRIPTS"
    NEEDS_REVIEW = "NEEDS_REVIEW"


@dataclass
class ScriptCue:
    """A single parsed dialogue cue block from a Dune script PDF."""

    cue_id: str
    script_id: str
    scene_heading: str
    audio_files: list[str] = field(default_factory=list)
    speaker: str = ""
    speaker_qualifier: str = ""
    english_line: str = ""
    translation_lines: list[str] = field(default_factory=list)
    phonetic_lines: list[str] = field(default_factory=list)
    literal_gloss: str = ""
    page_numbers: list[int] = field(default_factory=list)


@dataclass
class SurfaceOccurrence:
    """An occurrence of a tokenized Chakobsa surface form inside a ScriptCue."""

    surface: str
    normalized: str
    cue: ScriptCue
    line_index: int = 0
    token_index: int = 0
    clause_index: int = 0
    position_in_clause: int = 0
    preceding_token: str | None = None
    following_token: str | None = None


@dataclass
class DialogueLink:
    """An internal red or blue link extracted from a wiki dialogue page."""

    target_title: str
    display_text: str
    is_redlink: bool
    source_url: str
    line_context: str = ""
    tokens: list[str] = field(default_factory=list)


@dataclass
class DialogueScrapeResult:
    """All extracted links from a single wiki dialogue page."""

    source_url: str
    red_links: list[DialogueLink] = field(default_factory=list)
    blue_links: list[DialogueLink] = field(default_factory=list)
    seed_blue_titles: list[str] = field(default_factory=list)


@dataclass
class WikiParadigmForm:
    """A single inflected cell harvested from a Chakobsa Lua paradigm table."""

    surface: str
    normalized: str
    lemma: str
    pos: str
    grammatical_slot: str
    source_url: str = ""


@dataclass
class WikiPosSection:
    """A part-of-speech section inside a Chakobsa wiki entry."""

    pos: str
    etymology_index: int = 1
    etymology_text: str = ""
    etymology_root: str | None = None
    etymology_modifiers: list[str] = field(default_factory=list)
    definitions: list[str] = field(default_factory=list)
    form_of_target: str | None = None
    form_of_description: str = ""
    paradigm_forms: list[WikiParadigmForm] = field(default_factory=list)


@dataclass
class WikiEntry:
    """Parsed Chakobsa-scoped representation of a wiki.languageinvention.com page."""

    title: str
    canonical_lemma: str
    source_url: str
    status_code: int
    exists_in_chakobsa: bool
    pos_sections: list[WikiPosSection] = field(default_factory=list)
    form_of_targets: list[str] = field(default_factory=list)


@dataclass
class PeeledCandidate:
    """A stem candidate produced by peeling proclitic/enclitic affixes."""

    stem: str
    prefixes: list[str] = field(default_factory=list)
    suffixes: list[str] = field(default_factory=list)
    tier: int = 0
    morph_tags: list[str] = field(default_factory=list)


@dataclass
class RootModifierGuess:
    """A proposed base-root decomposition using one of the 18 root modifiers."""

    modifier: str
    category: str
    bare_root: str
    verb_root: str
    noun_root: str
    secondary_modifier: str | None = None
    gloss_hints: list[str] = field(default_factory=list)


@dataclass
class MorphHypothesis:
    """A ranked morphological de-inflection hypothesis for a surface token."""

    lemma: str
    pos: str
    morph_tags: list[str] = field(default_factory=list)
    peeled: PeeledCandidate | None = None
    round_trip_verified: bool = False
    score: float = 0.0
    root_modifier_guesses: list[RootModifierGuess] = field(default_factory=list)
    notes: str = ""


@dataclass
class AlignedGloss:
    """Monotonic literal-gloss alignment result for a single Chakobsa surface token."""

    surface_token: str
    aligned_literal_gloss: str
    cleaned_meaning: str
    confidence: float
    cue_id: str
    alignment_method: str = "monotonic_dp"


@dataclass
class PunchListEntry:
    """A single deduplicated row in output/master_punch_list.csv."""

    entry_id: str
    status: ClassificationStatus
    lemma: str
    is_reconstructed: bool
    pos: str
    inferred_meaning: str = ""
    meaning_from_wiki: bool | None = None
    suspected_base_root: str = ""
    root_modifier: str = ""
    base_root_on_wiki: bool = False
    base_root_wiki_gloss: str = ""
    collision_wiki_page: str = ""
    attested_forms: list[str] = field(default_factory=list)
    redlink_titles: list[str] = field(default_factory=list)
    morphological_notes: str = ""
    alternate_hypotheses: list[str] = field(default_factory=list)
    attestation_count: int = 0
    confidence: float = 0.0
    sample_cue_ids: list[str] = field(default_factory=list)


@dataclass
class AttestationRecord:
    """A single script attestation row in output/master_attestations.csv."""

    entry_id: str
    lemma: str
    surface_token: str
    redlink_source_url: str
    script_id: str
    scene: str
    cue_id: str
    speaker: str
    aligned_literal_gloss: str = ""
    chakobsa_line: str = ""
    phonetic_line: str = ""
    literal_line: str = ""
    english_line: str = ""


@dataclass
class ScriptParseStats:
    """Summary counts from parsing a single Dune script PDF."""

    script_id: str
    pdf_path: str
    total_blocks: int = 0
    retained_cues: int = 0
    excluded_by_reason: dict[str, int] = field(default_factory=dict)
    total_tokens: int = 0
    unique_tokens: int = 0
    cues_missing_phonetic: int = 0
    cues_missing_literal: int = 0


@dataclass
class AuditRunStats:
    """Aggregate run metrics reported at the end of an audit run."""

    total_red_links: int = 0
    unique_red_tokens: int = 0
    seed_blue_pages: int = 0
    harvested_paradigm_forms: int = 0
    ignored_by_category: dict[str, int] = field(default_factory=dict)
    status_counts: dict[str, int] = field(default_factory=dict)
    wiki_cache_hits: int = 0
    wiki_cache_misses: int = 0
    script_stats: list[ScriptParseStats] = field(default_factory=list)
