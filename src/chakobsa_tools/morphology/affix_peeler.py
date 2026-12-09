"""Productive Chakobsa pronoun and clitic affix peeler with strict tier precedence."""

from __future__ import annotations

from chakobsa_tools.config import GrammarRules
from chakobsa_tools.models import PeeledCandidate
from chakobsa_tools.morphology.forward_inflector import (
    _resolve_rules,
    is_consonant_phoneme,
    is_vowel_phoneme,
    segment_phonemes,
)
from chakobsa_tools.scripts.tokenizer import normalize_key

_ASCII_VOWELS = frozenset({"a", "e", "i", "o", "u"})
_CASE_FUNCTIONS = frozenset({"LOC", "ALL", "ABL"})


def _is_valid_stem(stem: str, rules: GrammarRules) -> bool:
    """Guardrail preventing over-stripping below 2 phonemes or vowelless stems."""
    if not stem or stem.startswith("-") or stem.endswith("-"):
        return False
    if stem in rules.pronouns_and_clitics.preposition_stems:
        return True
    phonemes = segment_phonemes(stem, rules)
    if len(phonemes) < 2:
        return False
    return any(is_vowel_phoneme(phon, rules) for phon in phonemes)


def _peel_tier1_prefixes(
    norm: str,
    rules: GrammarRules,
) -> list[tuple[str, list[str], list[str], bool]]:
    """Return (stem, prefixes, morph_tags, is_v_initial) for Tier 1 prefix peels."""
    results: list[tuple[str, list[str], list[str], bool]] = []
    proclitics = rules.pronouns_and_clitics.proclitics

    # Sort hyphenated prefix variants longest-first within proclitic order.
    hyphenated: list[tuple[str, str]] = []
    for proc in proclitics:
        for var in sorted(proc.variants, key=len, reverse=True):
            hyphenated.append((var, proc.function))

    matched_hyphenated = False
    for var, func in hyphenated:
        if norm.startswith(var):
            rem = norm[len(var) :]
            if _is_valid_stem(rem, rules):
                matched_hyphenated = True
                results.append((rem, [var], [func], False))

                # Support stacked h'- + case/preposition proclitic (e.g. h'-is-nata).
                if var == "h'-":
                    for inner_var, inner_func in hyphenated:
                        if inner_var == "h'-":
                            continue
                        if rem.startswith(inner_var):
                            inner_rem = rem[len(inner_var) :]
                            if _is_valid_stem(inner_rem, rules):
                                results.append(
                                    (inner_rem, [var, inner_var], [func, inner_func], False)
                                )

        # Support elided h' without hyphen before vowel or proclitic (e.g. h'is-nata).
        if var == "h'-" and norm.startswith("h'") and not norm.startswith("h'-"):
            rem = norm[2:]
            if (
                rem
                and (rem[0] in _ASCII_VOWELS or any(rem.startswith(v) for v, _ in hyphenated))
                and _is_valid_stem(rem, rules)
            ):
                matched_hyphenated = True
                results.append((rem, ["h'-"], [func], False))
                for inner_var, inner_func in hyphenated:
                    if inner_var == "h'-":
                        continue
                    if rem.startswith(inner_var):
                        inner_rem = rem[len(inner_var) :]
                        if _is_valid_stem(inner_rem, rules):
                            results.append(
                                (inner_rem, ["h'-", inner_var], [func, inner_func], False)
                            )

    if not matched_hyphenated:
        # Non-hyphenated V-initial case prefixes (n-, h-, s-) only before a vowel.
        for proc in proclitics:
            v_var = proc.v_initial_variant
            if not v_var:
                continue
            bare = v_var.rstrip("-")
            if norm.startswith(bare) and len(norm) > len(bare):
                next_ch = norm[len(bare)]
                if next_ch in _ASCII_VOWELS:
                    rem = norm[len(bare) :]
                    if _is_valid_stem(rem, rules):
                        results.append((rem, [v_var], [proc.function], True))

    return results


def _peel_single_suffixes(
    stem_in: str,
    rules: GrammarRules,
    *,
    allow_object: bool = True,
    allow_possessive: bool = True,
) -> list[tuple[str, list[str], list[str]]]:
    """Return (stem, suffixes, morph_tags) for Tier 2 single-suffix peels."""
    pron = rules.pronouns_and_clitics
    raw_matches: list[tuple[str, str, str, bool]] = []

    if allow_object:
        for person, sfx in pron.final_object.items():
            tag = f"OBJ:{person.upper()}"
            if stem_in.endswith(f"-{sfx}"):
                rem = stem_in[: -(len(sfx) + 1)]
                if _is_valid_stem(rem, rules):
                    raw_matches.append((rem, f"-{sfx}", tag, True))
            if stem_in.endswith(sfx):
                rem = stem_in[: -len(sfx)]
                if _is_valid_stem(rem, rules):
                    raw_matches.append((rem, f"-{sfx}", tag, False))

    if allow_possessive:
        for person, forms in pron.dependent_possessive.items():
            tag = f"POSS:{person.upper()}"
            # Check post-C allomorph (stem must end in a consonant phoneme).
            if stem_in.endswith(f"-{forms.post_c}"):
                rem = stem_in[: -(len(forms.post_c) + 1)]
                if _is_valid_stem(rem, rules):
                    phons = segment_phonemes(rem, rules)
                    if phons and is_consonant_phoneme(phons[-1], rules):
                        raw_matches.append((rem, f"-{forms.post_c}", tag, True))
            if stem_in.endswith(forms.post_c):
                rem = stem_in[: -len(forms.post_c)]
                if _is_valid_stem(rem, rules):
                    phons = segment_phonemes(rem, rules)
                    if phons and is_consonant_phoneme(phons[-1], rules):
                        raw_matches.append((rem, f"-{forms.post_c}", tag, False))

            # Check post-V allomorph (stem must end in a vowel phoneme).
            if stem_in.endswith(f"-{forms.post_v}"):
                rem = stem_in[: -(len(forms.post_v) + 1)]
                if _is_valid_stem(rem, rules):
                    phons = segment_phonemes(rem, rules)
                    if phons and is_vowel_phoneme(phons[-1], rules):
                        raw_matches.append((rem, f"-{forms.post_v}", tag, True))
            if stem_in.endswith(forms.post_v):
                rem = stem_in[: -len(forms.post_v)]
                if _is_valid_stem(rem, rules):
                    phons = segment_phonemes(rem, rules)
                    if phons and is_vowel_phoneme(phons[-1], rules):
                        raw_matches.append((rem, f"-{forms.post_v}", tag, False))

    # Order longest suffix first, hyphenated matches prioritized.
    raw_matches.sort(key=lambda item: (not item[3], -len(item[1]), item[1], item[0]))

    merged: dict[tuple[str, str], list[str]] = {}
    order: list[tuple[str, str]] = []
    for rem, sfx, tag, _ in raw_matches:
        key = (rem, sfx)
        if key not in merged:
            merged[key] = []
            order.append(key)
        if tag not in merged[key]:
            merged[key].append(tag)

    return [(rem, [sfx], merged[(rem, sfx)]) for rem, sfx in order]


def _peel_stacked_object_suffixes(
    stem_in: str,
    rules: GrammarRules,
) -> list[tuple[str, list[str], list[str]]]:
    """Return (stem, suffixes, morph_tags) for Tier 3 stacked non-final + final object peels."""
    pron = rules.pronouns_and_clitics
    raw_results: list[tuple[str, list[str], list[str]]] = []

    final_items = sorted(pron.final_object.items(), key=lambda kv: -len(kv[1]))
    non_final_items = sorted(pron.non_final_object.items(), key=lambda kv: -len(kv[1]))

    for f_person, f_sfx in final_items:
        after_final: list[str] = []
        if stem_in.endswith(f"-{f_sfx}"):
            after_final.append(stem_in[: -(len(f_sfx) + 1)])
        if stem_in.endswith(f_sfx):
            after_final.append(stem_in[: -len(f_sfx)])

        for mid in after_final:
            if not mid or mid.endswith("-"):
                continue
            for nf_person, nf_sfx in non_final_items:
                if not mid.endswith(nf_sfx):
                    continue
                base = mid[: -len(nf_sfx)]
                if not base or base.endswith("-"):
                    continue
                suffix_list = [f"-{nf_sfx}", f"-{f_sfx}"]
                tag_list = [f"OBJ:{nf_person.upper()}", f"OBJ:{f_person.upper()}"]

                # Syncopated vowel restoration (e.g. dhiklanii -> dhik + -la + -nii -> dhika).
                base_phons = segment_phonemes(base, rules)
                if base_phons and is_consonant_phoneme(base_phons[-1], rules):
                    restored = f"{base}a"
                    if _is_valid_stem(restored, rules):
                        raw_results.append((restored, suffix_list, tag_list))
                if _is_valid_stem(base, rules):
                    raw_results.append((base, suffix_list, tag_list))

    deduped: list[tuple[str, list[str], list[str]]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    for rem, sfxs, tags in raw_results:
        k = (rem, tuple(sfxs))
        if k not in seen:
            seen.add(k)
            deduped.append((rem, sfxs, tags))
    return deduped


def peel_affixes(token: str, rules: GrammarRules | None = None) -> list[PeeledCandidate]:
    """Emit ranked PeeledCandidate peelings for a normalized Chakobsa surface token."""
    resolved = _resolve_rules(rules)
    norm = normalize_key(token)
    if not norm:
        return []

    candidates: list[PeeledCandidate] = []
    seen: dict[tuple[str, tuple[str, ...], tuple[str, ...], int], PeeledCandidate] = {}

    def _add(cand: PeeledCandidate) -> None:
        key = (cand.stem, tuple(cand.prefixes), tuple(cand.suffixes), cand.tier)
        if key in seen:
            existing = seen[key]
            for tag in cand.morph_tags:
                if tag not in existing.morph_tags:
                    existing.morph_tags.append(tag)
            return
        seen[key] = cand
        candidates.append(cand)

    # Tier 0: Unpeeled token
    _add(PeeledCandidate(stem=norm, prefixes=[], suffixes=[], tier=0, morph_tags=[]))

    # Tier 1: Single proclitic / case prefix (plus stacked h'- + case/prep)
    tier1_peels = _peel_tier1_prefixes(norm, resolved)
    for stem1, prefixes1, tags1, _ in tier1_peels:
        _add(
            PeeledCandidate(
                stem=stem1,
                prefixes=prefixes1,
                suffixes=[],
                tier=1,
                morph_tags=list(tags1),
            )
        )

    # Tier 2: Single suffix (final object or dependent possessive)
    for stem2, suffixes2, tags2 in _peel_single_suffixes(norm, resolved):
        _add(
            PeeledCandidate(
                stem=stem2,
                prefixes=[],
                suffixes=suffixes2,
                tier=2,
                morph_tags=list(tags2),
            )
        )

    # Tier 3: Stacked object suffixes (non-final + final)
    for stem3, suffixes3, tags3 in _peel_stacked_object_suffixes(norm, resolved):
        _add(
            PeeledCandidate(
                stem=stem3,
                prefixes=[],
                suffixes=suffixes3,
                tier=3,
                morph_tags=list(tags3),
            )
        )

    # Tier 4: Combine Tier 1 prefix peeling with Tier 2 / Tier 3 suffix peelings
    for stem1, prefixes1, tags1, _ in tier1_peels:
        has_case = any(tag in _CASE_FUNCTIONS for tag in tags1)
        # Case prefixes combine with possessives; CONJ/PREP combine with both possessives & objects.
        for stem4, sfxs4, sfx_tags4 in _peel_single_suffixes(
            stem1,
            resolved,
            allow_object=not has_case,
            allow_possessive=True,
        ):
            _add(
                PeeledCandidate(
                    stem=stem4,
                    prefixes=list(prefixes1),
                    suffixes=sfxs4,
                    tier=4,
                    morph_tags=[*tags1, *sfx_tags4],
                )
            )

        if not has_case:
            for stem4, sfxs4, sfx_tags4 in _peel_stacked_object_suffixes(stem1, resolved):
                _add(
                    PeeledCandidate(
                        stem=stem4,
                        prefixes=list(prefixes1),
                        suffixes=sfxs4,
                        tier=4,
                        morph_tags=[*tags1, *sfx_tags4],
                    )
                )

    return candidates
