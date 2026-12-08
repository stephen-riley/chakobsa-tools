"""Chakobsa-aware tokenization, normalization, orthographic variants, and corpus indexing."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from chakobsa_tools.models import ScriptCue, SurfaceOccurrence

_CLAUSE_SPLIT_RE = re.compile(r"(?:--+|…|\.\.\.|[.!?;:,—–])+")
_INNER_SPLIT_RE = re.compile(r'[\s/()\[\]{}"“”«»]+')


@dataclass(frozen=True)
class ChakobsaToken:
    """A single tokenized Chakobsa word preserving surface form and clause metadata."""

    surface: str
    normalized: str
    token_index: int
    clause_index: int = 0
    position_in_clause: int = 0


def normalize_key(surface: str) -> str:
    """Normalize a Chakobsa surface form into a canonical lowercase lookup key."""
    return surface.replace("\u2019", "'").replace("\u2018", "'").strip().lower()


def tokenize_chakobsa(text: str) -> list[ChakobsaToken]:
    """Tokenize Chakobsa dialogue text while preserving apostrophes and internal hyphens."""
    normalized_text = text.replace("\u2019", "'").replace("\u2018", "'")
    tokens: list[ChakobsaToken] = []
    token_index = 0
    clause_index = 0

    for clause_chunk in _CLAUSE_SPLIT_RE.split(normalized_text):
        pos_in_clause = 0
        for raw_piece in _INNER_SPLIT_RE.split(clause_chunk):
            cleaned = raw_piece.strip("-")
            if not cleaned or not any(ch.isalnum() for ch in cleaned):
                continue
            tokens.append(
                ChakobsaToken(
                    surface=cleaned,
                    normalized=normalize_key(cleaned),
                    token_index=token_index,
                    clause_index=clause_index,
                    position_in_clause=pos_in_clause,
                )
            )
            token_index += 1
            pos_in_clause += 1
        if pos_in_clause > 0:
            clause_index += 1

    return tokens


def orthographic_variants(key: str) -> list[str]:
    """Generate ordered secondary lookup variants (passive s'h/s-h/sh and hyphenless)."""
    base = normalize_key(key)
    if not base:
        return []

    variants: list[str] = []
    seen: set[str] = {base}

    def _add(candidate: str) -> None:
        if candidate and candidate not in seen:
            seen.add(candidate)
            variants.append(candidate)

    if "s'h" in base:
        _add(base.replace("s'h", "s-h"))
        _add(base.replace("s'h", "sh"))

    if "s-h" in base:
        _add(base.replace("s-h", "s'h"))
        _add(base.replace("s-h", "sh"))

    # Scan non-initial `sha` occurrences right-to-left so word-initial `sh` digraphs
    # (e.g. `shunaasha`, `shenaazasha`) are never split into `s'h` / `s-h`.
    for idx in range(len(base) - 3, 0, -1):
        if base[idx : idx + 3] == "sha":
            _add(f"{base[:idx]}s'h{base[idx + 2 :]}")
            _add(f"{base[:idx]}s-h{base[idx + 2 :]}")

    if "-" in base:
        hyphenless = base.replace("-", "")
        _add(hyphenless)
        if "s'h" in hyphenless:
            _add(hyphenless.replace("s'h", "s-h"))
            _add(hyphenless.replace("s'h", "sh"))

    return variants


@dataclass
class CorpusIndex:
    """Indexed Chakobsa surface occurrences keyed by primary and secondary normalized keys."""

    cues: list[ScriptCue] = field(default_factory=list)
    primary: dict[str, list[SurfaceOccurrence]] = field(default_factory=dict)
    secondary: dict[str, list[SurfaceOccurrence]] = field(default_factory=dict)
    total_tokens: int = 0

    @property
    def unique_tokens(self) -> int:
        """Number of distinct primary normalized surface forms in the index."""
        return len(self.primary)

    def has_exact(self, token: str) -> bool:
        """Return True if the exact normalized key exists in primary occurrences."""
        return normalize_key(token) in self.primary

    def lookup(self, token: str, *, include_variants: bool = True) -> list[SurfaceOccurrence]:
        """Look up occurrences by exact normalized key, falling back to orthographic variants."""
        key = normalize_key(token)
        if not key:
            return []
        if key in self.primary:
            return list(self.primary[key])
        if not include_variants:
            return []

        results: list[SurfaceOccurrence] = []
        seen: set[tuple[str, int, int]] = set()

        def _extend(occurrences: Sequence[SurfaceOccurrence]) -> None:
            for occ in occurrences:
                dedup_key = (occ.cue.cue_id, occ.line_index, occ.token_index)
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    results.append(occ)

        _extend(self.secondary.get(key, ()))
        for variant in orthographic_variants(key):
            _extend(self.primary.get(variant, ()))
            _extend(self.secondary.get(variant, ()))

        return results

    def __contains__(self, token: str) -> bool:
        return bool(self.lookup(token))


def build_corpus_index(cues: Sequence[ScriptCue]) -> CorpusIndex:
    """Build a CorpusIndex mapping normalized Chakobsa tokens to ScriptCue occurrences."""
    primary: dict[str, list[SurfaceOccurrence]] = {}
    secondary: dict[str, list[SurfaceOccurrence]] = {}
    total_tokens = 0

    for cue in cues:
        for line_index, line in enumerate(cue.translation_lines):
            tokens = tokenize_chakobsa(line)
            for idx, tok in enumerate(tokens):
                occ = SurfaceOccurrence(
                    surface=tok.surface,
                    normalized=tok.normalized,
                    cue=cue,
                    line_index=line_index,
                    token_index=tok.token_index,
                    clause_index=tok.clause_index,
                    position_in_clause=tok.position_in_clause,
                    preceding_token=tokens[idx - 1].normalized if idx > 0 else None,
                    following_token=(
                        tokens[idx + 1].normalized if idx + 1 < len(tokens) else None
                    ),
                )
                primary.setdefault(tok.normalized, []).append(occ)
                for variant in orthographic_variants(tok.normalized):
                    secondary.setdefault(variant, []).append(occ)
                total_tokens += 1

    return CorpusIndex(
        cues=list(cues),
        primary=primary,
        secondary=secondary,
        total_tokens=total_tokens,
    )
