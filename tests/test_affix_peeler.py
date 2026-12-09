"""Tests for productive Chakobsa pronoun and clitic affix peeling."""

from __future__ import annotations

import pytest

from chakobsa_tools.morphology.affix_peeler import peel_affixes


def _find_peel(
    token: str,
    *,
    stem: str | None = None,
    prefixes: list[str] | None = None,
    suffixes: list[str] | None = None,
    tier: int | None = None,
):
    cands = peel_affixes(token)
    for cand in cands:
        if stem is not None and cand.stem != stem:
            continue
        if prefixes is not None and cand.prefixes != prefixes:
            continue
        if suffixes is not None and cand.suffixes != suffixes:
            continue
        if tier is not None and cand.tier != tier:
            continue
        return cand
    return None


@pytest.mark.parametrize(
    ("token", "expected_stem", "expected_prefixes", "expected_suffixes", "expected_tier", "tag"),
    [
        # Dependent possessive pronouns on nouns (post-V and post-C)
        ("ekkerim", "ekkeri", [], ["-m"], 2, "POSS:1PL"),
        ("rudhiyi", "rudhi", [], ["-yi"], 2, "POSS:1SG"),
        ("kalhaha", "kalha", [], ["-ha"], 2, "POSS:3SG"),
        ("kalagash", "kalag", [], ["-ash"], 2, "POSS:2SG"),
        ("kaalik", "kaali", [], ["-k"], 2, "POSS:2_3PL"),
        # Object pronouns on verbs (single final)
        ("tasaho", "tasa", [], ["-ho"], 2, "OBJ:3SG"),
        ("zaihaho", "zaiha", [], ["-ho"], 2, "OBJ:3SG"),
        ("ghassunii", "ghassu", [], ["-nii"], 2, "OBJ:1SG"),
        ("ghassuma", "ghassu", [], ["-ma"], 2, "OBJ:1PL"),
        ("heshiigiishii", "heshiigii", [], ["-shii"], 2, "OBJ:2SG"),
        ("uzzulluth-ho", "uzzulluth", [], ["-ho"], 2, "OBJ:3SG"),
        # Stacked object pronouns (non-final + final) with vowel restoration
        ("dhiklanii", "dhika", [], ["-la", "-nii"], 3, "OBJ:3SG"),
        ("dhiklanii", "dhika", [], ["-la", "-nii"], 3, "OBJ:1SG"),
        # Proclitics & stacked proclitics
        ("h'is-nata", "is-nata", ["h'-"], [], 1, "CONJ"),
        ("h'is-nata", "nata", ["h'-", "is-"], [], 1, "ABL"),
        ("sa-garga", "garga", ["sa-"], [], 1, "PREP"),
        ("sah-ifir", "ifir", ["sah-"], [], 1, "PREP"),
        # V-initial non-hyphenated case prefixes
        ("nukri", "ukri", ["n-"], [], 1, "LOC"),
        ("hukir", "ukir", ["h-"], [], 1, "ALL"),
        ("sukra", "ukra", ["s-"], [], 1, "ABL"),
        # Tier 4: Prefix + Suffix
        ("un-raudhiha", "raudhi", ["un-"], ["-ha"], 4, "LOC"),
        ("un-raudhiha", "raudhi", ["un-"], ["-ha"], 4, "POSS:3SG"),
        ("a-kairash", "kair", ["a-"], ["-ash"], 4, "ALL"),
        ("a-kairash", "kair", ["a-"], ["-ash"], 4, "POSS:2SG"),
        ("is-thanaha", "thana", ["is-"], ["-ha"], 4, "ABL"),
        ("is-thanaha", "thana", ["is-"], ["-ha"], 4, "POSS:3SG"),
        # Prepositions + pronouns
        ("ruyi", "ru", [], ["-yi"], 2, "POSS:1SG"),
        ("rush", "ru", [], ["-sh"], 2, "POSS:2SG"),
        ("onii", "o", [], ["-nii"], 2, "OBJ:1SG"),
        ("sanii", "sa", [], ["-nii"], 2, "OBJ:1SG"),
        ("sakaa", "sa", [], ["-kaa"], 2, "OBJ:2_3PL"),
    ],
)
def test_peel_affixes_examples(
    token: str,
    expected_stem: str,
    expected_prefixes: list[str],
    expected_suffixes: list[str],
    expected_tier: int,
    tag: str,
) -> None:
    match = _find_peel(
        token,
        stem=expected_stem,
        prefixes=expected_prefixes,
        suffixes=expected_suffixes,
        tier=expected_tier,
    )
    assert match is not None, f"Expected peel not found for {token!r}: {peel_affixes(token)}"
    assert tag in match.morph_tags


def test_strict_tier_precedence_and_post_v_post_c_guardrails() -> None:
    # Tier 0 is always first, and overall tiers are non-decreasing.
    cands = peel_affixes("un-raudhiha")
    assert cands[0].tier == 0
    assert cands[0].stem == "un-raudhiha"
    tiers = [c.tier for c in cands]
    assert tiers == sorted(tiers)

    # Post-V possessive -ha MUST NOT peel from C-final stem `kal` in `kalha`.
    assert _find_peel("kalha", stem="kal", suffixes=["-ha"]) is None
    # Post-V possessive -k MUST NOT peel from C-final stem `dal` in `dalk`.
    assert _find_peel("dalk", stem="dal", suffixes=["-k"]) is None
    # Non-hyphenated V-initial prefix s- MUST NOT peel before consonant h in `shuna`.
    assert _find_peel("shuna", prefixes=["s-"]) is None

    # Guardrails: never peel below 2 phonemes or leave vowelless stem.
    for short_tok in ("sh", "ha", "k", "ash", "shak"):
        for cand in peel_affixes(short_tok):
            if cand.tier > 0:
                assert len(cand.stem) >= 2
                assert any(ch in cand.stem for ch in "aeiou")
