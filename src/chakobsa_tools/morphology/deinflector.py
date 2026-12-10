"""Deterministic Chakobsa de-inflector with round-trip verification and scoring."""

from __future__ import annotations

import re

from chakobsa_tools.config import GrammarRules
from chakobsa_tools.models import MorphHypothesis, PeeledCandidate
from chakobsa_tools.morphology.affix_peeler import peel_affixes
from chakobsa_tools.morphology.forward_inflector import (
    _resolve_rules,
    _voicing_maps,
    inflect_noun,
    is_consonant_phoneme,
    is_vowel_phoneme,
    segment_phonemes,
    verify_round_trip,
)
from chakobsa_tools.morphology.root_modifiers import decompose_lemma
from chakobsa_tools.scripts.tokenizer import normalize_key

_CASE_PREFIX_TO_CASE = {"LOC": "loc", "ALL": "all", "ABL": "abl"}
_BASE_CASE_FOR_OBLIQUE = {"loc": "nom", "all": "acc", "abl": "gen"}
_SUBORDINATORS = frozenset({"sish", "wa", "hu"})
_PARTICLES = frozenset({"sish", "wa", "hu", "so", "e"})

_SHORT_TO_LONG_VOWELS: dict[str, tuple[str, ...]] = {
    "a": ("aa",),
    "e": ("ee", "ai", "ei"),
    "i": ("ii",),
    "o": ("oo", "au"),
    "u": ("uu",),
}

_NON_PLURAL_S_WORDS = frozenset(
    {
        "his",
        "its",
        "us",
        "is",
        "was",
        "as",
        "has",
        "this",
        "yes",
        "thus",
        "less",
        "does",
        "goes",
        "lass",
    }
)
_ADJECTIVES_ENDING_IN_LY = frozenset(
    {
        "holy",
        "lovely",
        "friendly",
        "lonely",
        "ugly",
        "silly",
        "jolly",
        "likely",
        "early",
        "daily",
        "weekly",
        "monthly",
        "yearly",
        "deadly",
        "lively",
        "chilly",
        "godly",
        "manly",
        "kingly",
    }
)

_NOUN_POSS_GLOSS_WORDS: dict[str, tuple[str, ...]] = {
    "POSS:1SG": ("my",),
    "POSS:2SG": ("your",),
    "POSS:3SG": ("his", "her", "its"),
    "POSS:1PL": ("our",),
    "POSS:2_3PL": ("their", "your"),
    "POSS:REL_SG": ("who", "which", "that"),
    "POSS:REL_PL": ("who", "which", "that"),
}

_PREP_POSS_GLOSS_WORDS: dict[str, tuple[str, ...]] = {
    "POSS:1SG": ("my", "i"),
    "POSS:2SG": ("your", "you"),
    "POSS:3SG": ("his", "her", "its", "he", "she", "it"),
    "POSS:1PL": ("our", "we"),
    "POSS:2_3PL": ("their", "they", "your"),
    "POSS:REL_SG": ("who", "which", "that"),
    "POSS:REL_PL": ("who", "which", "that"),
}

_OBJ_GLOSS_WORDS: dict[str, tuple[str, ...]] = {
    "OBJ:1SG": ("me", "i"),
    "OBJ:2SG": ("you", "thee"),
    "OBJ:3SG": ("him", "her", "it"),
    "OBJ:1PL": ("us", "we"),
    "OBJ:2_3PL": ("them", "you"),
    "OBJ:REL_SG": ("who", "which", "that", "whom"),
    "OBJ:REL_PL": ("who", "which", "that", "whom"),
}

_VOWEL_INITIAL_PREFIXES = frozenset({"n-", "h-", "s-"})

_CASE_GLOSS_WORDS: dict[str, tuple[str, ...]] = {
    "LOC": ("in", "at", "on", "for"),
    "ALL": ("to", "into", "toward", "towards"),
    "ABL": ("from", "out", "by", "of"),
    "PREP": ("with", "by"),
    "CONJ": ("and",),
}

_UNMODIFIED_VERB_SUFFIXES: tuple[tuple[str, str], ...] = (
    # Standard IPFV
    ("aaha", "STD.IPFV.3SG"),
    ("aash", "STD.IPFV.2SG"),
    ("iim", "STD.IPFV.1PL"),
    ("aak", "STD.IPFV.2_3PL"),
    ("aabit", "STD.IPFV.REL_SG"),
    ("aabet", "STD.IPFV.REL_PL"),
    ("ii", "STD.IPFV.1SG"),
    ("a", "STD.IPFV.INF"),
    ("a", "STD.IPFV.IMP"),
    # Standard PFV (geminated)
    ("asha", "STD.PFV.2SG"),
    ("aha", "STD.PFV.3SG"),
    ("aha", "STD.PFV.INF"),
    ("imi", "STD.PFV.1PL"),
    ("aka", "STD.PFV.2_3PL"),
    ("abit", "STD.PFV.REL_SG"),
    ("abet", "STD.PFV.REL_PL"),
    ("ii", "STD.PFV.1SG"),
    ("a", "STD.PFV.INF"),
    # Causative IPFV (geminated)
    ("uuyi", "CAUS.IPFV.1SG"),
    ("uush", "CAUS.IPFV.2SG"),
    ("uuha", "CAUS.IPFV.3SG"),
    ("uum", "CAUS.IPFV.1PL"),
    ("uuk", "CAUS.IPFV.2_3PL"),
    ("uubit", "CAUS.IPFV.REL_SG"),
    ("uubet", "CAUS.IPFV.REL_PL"),
    ("u", "CAUS.IPFV.INF"),
    ("u", "CAUS.IPFV.IMP"),
    # Causative PFV (geminated)
    ("uvu", "CAUS.PFV.INF"),
    ("uyi", "CAUS.PFV.1SG"),
    ("ushu", "CAUS.PFV.2SG"),
    ("uha", "CAUS.PFV.3SG"),
    ("umu", "CAUS.PFV.1PL"),
    ("uku", "CAUS.PFV.2_3PL"),
    ("ubit", "CAUS.PFV.REL_SG"),
    ("ubet", "CAUS.PFV.REL_PL"),
    # Passive IPFV
    ("aasii", "PASS.IPFV.1SG"),
    ("aasash", "PASS.IPFV.2SG"),
    ("aas'ha", "PASS.IPFV.3SG"),
    ("aas-ha", "PASS.IPFV.3SG"),
    ("aasha", "PASS.IPFV.3SG"),
    ("aasim", "PASS.IPFV.1PL"),
    ("aasak", "PASS.IPFV.2_3PL"),
    ("aasabit", "PASS.IPFV.REL_SG"),
    ("aasabet", "PASS.IPFV.REL_PL"),
    ("as", "PASS.IPFV.INF"),
    ("as", "PASS.IPFV.IMP"),
    # Passive PFV (geminated)
    ("asii", "PASS.PFV.1SG"),
    ("asash", "PASS.PFV.2SG"),
    ("as'ha", "PASS.PFV.3SG"),
    ("as-ha", "PASS.PFV.3SG"),
    ("asha", "PASS.PFV.3SG"),
    ("asim", "PASS.PFV.1PL"),
    ("asak", "PASS.PFV.2_3PL"),
    ("asbit", "PASS.PFV.REL_SG"),
    ("asbet", "PASS.PFV.REL_PL"),
    ("asa", "PASS.PFV.INF"),
)

_MODIFIED_OPEN_VERB_SPECS: tuple[tuple[str, str, str, bool], ...] = (
    # (post_modifier_suffix, pre_modifier_vowel, slot_tag, degeminate_c2)
    ("a", "a", "STD.IPFV.INF", False),
    ("a", "a", "STD.IPFV.IMP", False),
    ("ii", "aa", "STD.IPFV.1SG", False),
    ("ash", "aa", "STD.IPFV.2SG", False),
    ("aha", "aa", "STD.IPFV.3SG", False),
    ("im", "aa", "STD.IPFV.1PL", False),
    ("ak", "aa", "STD.IPFV.2_3PL", False),
    ("abit", "aa", "STD.IPFV.REL_SG", False),
    ("abet", "aa", "STD.IPFV.REL_PL", False),
    # Causative IPFV
    ("", "u", "CAUS.IPFV.INF", True),
    ("", "u", "CAUS.IPFV.IMP", True),
    ("", "uu", "CAUS.IPFV.INF", True),
    ("ii", "uu", "CAUS.IPFV.1SG", True),
    ("ash", "uu", "CAUS.IPFV.2SG", True),
    ("aha", "uu", "CAUS.IPFV.3SG", True),
    ("im", "uu", "CAUS.IPFV.1PL", True),
    ("ak", "uu", "CAUS.IPFV.2_3PL", True),
    ("abit", "uu", "CAUS.IPFV.REL_SG", True),
    ("abet", "uu", "CAUS.IPFV.REL_PL", True),
    # Causative PFV
    ("u", "u", "CAUS.PFV.INF", True),
    ("ii", "u", "CAUS.PFV.1SG", True),
    ("ash", "u", "CAUS.PFV.2SG", True),
    ("ha", "u", "CAUS.PFV.3SG", True),
    ("im", "u", "CAUS.PFV.1PL", True),
    ("ak", "u", "CAUS.PFV.2_3PL", True),
    ("bit", "u", "CAUS.PFV.REL_SG", True),
    ("bet", "u", "CAUS.PFV.REL_PL", True),
    # Passive IPFV
    ("as", "aa", "PASS.IPFV.INF", False),
    ("as", "a", "PASS.IPFV.INF", False),
    ("as", "aa", "PASS.IPFV.IMP", False),
    ("as", "a", "PASS.IPFV.IMP", False),
    ("asii", "aa", "PASS.IPFV.1SG", False),
    ("asash", "aa", "PASS.IPFV.2SG", False),
    ("as'ha", "aa", "PASS.IPFV.3SG", False),
    ("as-ha", "aa", "PASS.IPFV.3SG", False),
    ("asha", "aa", "PASS.IPFV.3SG", False),
    ("asim", "aa", "PASS.IPFV.1PL", False),
    ("asak", "aa", "PASS.IPFV.2_3PL", False),
    ("asbit", "aa", "PASS.IPFV.REL_SG", False),
    ("asbet", "aa", "PASS.IPFV.REL_PL", False),
)

_MODIFIED_SYNCOPATED_VERB_SPECS: tuple[tuple[str, str], ...] = (
    # Standard PFV (+ syncopated IMP)
    ("a", "STD.PFV.INF"),
    ("a", "STD.IPFV.IMP"),
    ("aha", "STD.PFV.INF"),
    ("aha", "STD.PFV.3SG"),
    ("ii", "STD.PFV.1SG"),
    ("ash", "STD.PFV.2SG"),
    ("asha", "STD.PFV.2SG"),
    ("im", "STD.PFV.1PL"),
    ("imi", "STD.PFV.1PL"),
    ("ak", "STD.PFV.2_3PL"),
    ("aka", "STD.PFV.2_3PL"),
    ("abit", "STD.PFV.REL_SG"),
    ("abet", "STD.PFV.REL_PL"),
    # Passive PFV (+ syncopated Passive IMP)
    ("as", "PASS.PFV.INF"),
    ("as", "PASS.IPFV.IMP"),
    ("asa", "PASS.PFV.INF"),
    ("asii", "PASS.PFV.1SG"),
    ("asash", "PASS.PFV.2SG"),
    ("as'ha", "PASS.PFV.3SG"),
    ("as-ha", "PASS.PFV.3SG"),
    ("asha", "PASS.PFV.3SG"),
    ("asim", "PASS.PFV.1PL"),
    ("asak", "PASS.PFV.2_3PL"),
    ("asbit", "PASS.PFV.REL_SG"),
    ("asbet", "PASS.PFV.REL_PL"),
)


def _deassimilate_cluster(
    c1: str,
    c2: str,
    rules: GrammarRules,
) -> list[tuple[str, str]]:
    """Reverse nasal-coronal and obstruent voicing assimilation on a surface C1+C2 cluster."""
    candidates: list[tuple[str, str]] = [(c1, c2)]

    def _add(p1: str, p2: str) -> None:
        if (p1, p2) not in candidates:
            candidates.append((p1, p2))

    nasal_rule = rules.phonology.place_assimilation.get("nasal_coronal")
    if nasal_rule and c1 == nasal_rule.assimilated and c2 in nasal_rule.before:
        _add(nasal_rule.base, c2)

    voiceless_to_voiced, voiced_to_voiceless = _voicing_maps(rules)
    if c1 in voiceless_to_voiced and c2 in voiceless_to_voiced:
        _add(voiceless_to_voiced[c1], c2)
        _add(c1, voiceless_to_voiced[c2])
    elif c1 in voiced_to_voiceless and c2 in voiced_to_voiceless:
        _add(voiced_to_voiceless[c1], c2)
        _add(c1, voiced_to_voiceless[c2])

    return candidates


def _degeminate_tail(stem_part: str, rules: GrammarRules) -> list[str]:
    """Collapse a final geminated consonant (CC -> C or CCh -> Ch)."""
    phonemes = segment_phonemes(stem_part, rules)
    if len(phonemes) < 3:
        return []
    last, prev = phonemes[-1], phonemes[-2]

    for digraph, gem in rules.phonology.digraph_gemination.items():
        if prev + last == gem:
            return ["".join(phonemes[:-2]) + digraph]

    if prev == "k" and last == "kw":
        return ["".join(phonemes[:-2]) + "kw"]

    if prev == last and is_consonant_phoneme(last, rules):
        return ["".join(phonemes[:-1])]

    return []


def _lengthen_stressed_vowel(prefix: str, rules: GrammarRules) -> list[str]:
    """Restore closed-syllable shortened vowel (a->aa, o->au, etc.)."""
    phonemes = segment_phonemes(prefix, rules)
    v_idx = next(
        (idx for idx, p in enumerate(phonemes) if is_vowel_phoneme(p, rules)),
        None,
    )
    if v_idx is None:
        return []
    v = phonemes[v_idx]
    results: list[str] = []
    for long_v in _SHORT_TO_LONG_VOWELS.get(v, ()):
        seq = list(phonemes)
        seq[v_idx] = long_v
        cand = "".join(seq)
        if cand not in results:
            results.append(cand)
    return results


def _reverse_plural_ablaut(root_pl: str, rules: GrammarRules) -> list[str]:
    """Invert Chakobsa plural vowel ablaut/lengthening back to singular root candidates."""
    phonemes = segment_phonemes(root_pl, rules)
    if not phonemes:
        return []
    v_idx = next(
        (idx for idx, p in enumerate(phonemes) if is_vowel_phoneme(p, rules)),
        None,
    )
    if v_idx is None:
        return []

    stressed = phonemes[v_idx]
    results: list[str] = []

    def _add(seq: list[str]) -> None:
        cand = "".join(seq)
        if cand != root_pl and cand not in results:
            results.append(cand)

    # Reverse wa-stem plural ablaut: k + (au|o) -> kw + a
    if v_idx > 0 and phonemes[v_idx - 1] == "k" and stressed in {"au", "o"}:
        seq = list(phonemes)
        seq[v_idx - 1] = "kw"
        seq[v_idx] = "a"
        _add(seq)

    # Reverse general ablaut table
    for sg_v, pl_vs in rules.phonology.plural_ablaut.items():
        if sg_v == "wa":
            continue
        if stressed in pl_vs:
            seq = list(phonemes)
            seq[v_idx] = sg_v
            _add(seq)

    # Reverse au -> aa (e.g. chaasij -> chausij)
    if stressed == "aa":
        seq = list(phonemes)
        seq[v_idx] = "au"
        _add(seq)

    # Reverse V-initial cluster ablaut: V C1 (ai|e) C2 -> V C1 C2 (ukairi/uker -> ukr)
    if (
        v_idx == 0
        and len(phonemes) == 4
        and phonemes[-2] in {"ai", "e"}
        and is_consonant_phoneme(phonemes[-3], rules)
        and is_consonant_phoneme(phonemes[-1], rules)
    ):
        seq = [*phonemes[:-2], phonemes[-1]]
        _add(seq)

    return results


def _split_base_and_c2(stem_part: str, rules: GrammarRules) -> tuple[str, str] | None:
    """Split a verb stem into (base, c2), allowing 'ey' to split into ('e', 'y')."""
    phonemes = segment_phonemes(stem_part, rules)
    if len(phonemes) < 2:
        return None
    if phonemes[-1] == "ey":
        base_phonemes = [*phonemes[:-1], "e"]
        c2 = "y"
    else:
        c2 = phonemes[-1]
        base_phonemes = phonemes[:-1]

    if not is_consonant_phoneme(c2, rules):
        return None
    if not any(is_vowel_phoneme(p, rules) for p in base_phonemes):
        return None
    return "".join(base_phonemes), c2


def deinflect_verb_stem(
    stem: str,
    *,
    rules: GrammarRules | None = None,
) -> list[tuple[str, list[str], str]]:
    """Reverse-engineer a verb stem into round-trip-verified (lemma, [slot_tag], note) tuples."""
    resolved = _resolve_rules(rules)
    norm = normalize_key(stem)
    if not norm:
        return []

    raw_candidates: list[tuple[str, str, str]] = []
    modifiers = set(resolved.root_modifiers) - {"y"}

    # 1. Unmodified verbs ({base}{c2}a, where base ends in a vowel phoneme)
    for sfx, slot_tag in _UNMODIFIED_VERB_SUFFIXES:
        if not norm.endswith(sfx):
            continue
        rem = norm[: -len(sfx)]
        if not rem:
            continue
        is_geminated = ".PFV." in slot_tag or slot_tag.startswith("CAUS.")
        stem_bases = _degeminate_tail(rem, resolved) if is_geminated else [rem]
        note = "degeminated" if is_geminated else "unmodified"

        for cand_stem in stem_bases:
            phons = segment_phonemes(cand_stem, resolved)
            if (
                len(phons) >= 2
                and is_consonant_phoneme(phons[-1], resolved)
                and is_vowel_phoneme(phons[-2], resolved)
            ):
                lemma = f"{cand_stem}a"
                raw_candidates.append((lemma, slot_tag, note))

    # 2. Modified open-stem verbs ({base}{c2}a{m}a)
    for sfx, pre_v, slot_tag, degeminate in _MODIFIED_OPEN_VERB_SPECS:
        if sfx:
            if not norm.endswith(sfx):
                continue
            rem = norm[: -len(sfx)]
        else:
            rem = norm
        if not rem:
            continue

        # Check each modifier at the end of `rem`
        for mod in sorted(modifiers, key=len, reverse=True):
            if not rem.endswith(mod):
                continue
            before_mod = rem[: -len(mod)]
            if not before_mod.endswith(pre_v):
                continue
            stem_c2 = before_mod[: -len(pre_v)]
            if not stem_c2:
                continue

            c2_stems = _degeminate_tail(stem_c2, resolved) if degeminate else [stem_c2]
            note = f"modified -{mod}" + (" degeminated" if degeminate else "")
            for cand_stem_c2 in c2_stems:
                split = _split_base_and_c2(cand_stem_c2, resolved)
                if split is None:
                    continue
                base, c2 = split
                lemma = f"{base}{c2}a{mod}a"
                raw_candidates.append((lemma, slot_tag, note))

    # 3. Modified syncopated-stem verbs ({base}{c2}{m}...)
    for sfx, slot_tag in _MODIFIED_SYNCOPATED_VERB_SPECS:
        if not norm.endswith(sfx):
            continue
        rem = norm[: -len(sfx)]
        if not rem:
            continue
        phons = segment_phonemes(rem, resolved)
        if len(phons) < 3:
            continue
        surf_c1, surf_c2 = phons[-2], phons[-1]
        if not (
            is_consonant_phoneme(surf_c1, resolved)
            and is_consonant_phoneme(surf_c2, resolved)
        ):
            continue
        base_raw = "".join(phons[:-2])
        if not any(is_vowel_phoneme(p, resolved) for p in phons[:-2]):
            continue

        bases = [
            (base_raw, False),
            *((b, True) for b in _lengthen_stressed_vowel(base_raw, resolved)),
        ]
        for orig_c1, orig_m in _deassimilate_cluster(surf_c1, surf_c2, resolved):
            if orig_m not in modifiers:
                continue
            deassim = (orig_c1, orig_m) != (surf_c1, surf_c2)
            for base, changed_v in bases:
                lemma = f"{base}{orig_c1}a{orig_m}a"
                note = f"modified -{orig_m} syncopated"
                if deassim:
                    note += " deassimilated"
                if changed_v:
                    note += " vowel-restored"
                raw_candidates.append((lemma, slot_tag, note))

    verified: list[tuple[str, list[str], str]] = []
    seen: set[tuple[str, str]] = set()
    for lemma, slot_tag, note in raw_candidates:
        if (lemma, slot_tag) in seen:
            continue
        if verify_round_trip(lemma, "Verb", [slot_tag], norm, rules=resolved):
            seen.add((lemma, slot_tag))
            verified.append((lemma, [slot_tag], note))

    return verified


def deinflect_noun_stem(
    stem: str,
    *,
    forced_case: str | None = None,
    rules: GrammarRules | None = None,
) -> list[tuple[str, list[str], str]]:
    """Reverse-engineer a noun stem into round-trip-verified (lemma, [case.num], note) tuples."""
    resolved = _resolve_rules(rules)
    norm = normalize_key(stem)
    if not norm:
        return []

    target_base_case = _BASE_CASE_FOR_OBLIQUE.get(forced_case, forced_case)
    out_case_prefix = (forced_case or "").upper()
    modifiers = set(resolved.root_modifiers) - {"y"}
    phons = segment_phonemes(norm, resolved)

    raw_candidates: list[tuple[str, str, str, str]] = []
    # Tuple: (lemma, verify_case, number, note)

    def _add(lemma: str, base_case: str, number: str, note: str) -> None:
        raw_candidates.append((lemma, base_case, number, note))

    # --- NOM ---
    if target_base_case in {None, "nom"}:
        # Class 1 NOM (-i)
        if norm.endswith("i") and not norm.endswith("ii") and len(phons) >= 2:
            root = norm[:-1]
            if any(is_vowel_phoneme(p, resolved) for p in segment_phonemes(root, resolved)):
                _add(f"{root}i", "nom", "sg", "class1 exact")
                for root_sg in _reverse_plural_ablaut(root, resolved):
                    note_tag = (
                        "class1 rare plural ablaut"
                        if "aa" in root and "au" in root_sg
                        else "class1 plural ablaut"
                    )
                    _add(f"{root_sg}i", "nom", "pl", note_tag)

        # Class 2 NOM (-iM)
        if len(phons) >= 4 and phons[-2] == "i" and phons[-1] in modifiers:
            mod = phons[-1]
            root = "".join(phons[:-2])
            if is_consonant_phoneme(phons[-3], resolved) and any(
                is_vowel_phoneme(p, resolved) for p in phons[:-2]
            ):
                _add(f"{root}i{mod}", "nom", "sg", f"class2 -{mod} exact")
                for root_sg in _reverse_plural_ablaut(root, resolved):
                    _add(f"{root_sg}i{mod}", "nom", "pl", f"class2 -{mod} plural ablaut")

                # Doubly-modified e -> i raising in NOM.PL (liksit -> leksit)
                root_phons = segment_phonemes(root, resolved)
                v_idx = next(
                    (i for i, p in enumerate(root_phons) if is_vowel_phoneme(p, resolved)),
                    None,
                )
                if v_idx is not None and root_phons[v_idx] == "i":
                    lowered = list(root_phons)
                    lowered[v_idx] = "e"
                    _add(f"{''.join(lowered)}i{mod}", "nom", "pl", f"class2 -{mod} doubly-modified")

    # --- GEN ---
    if target_base_case in {None, "gen"}:
        # Class 1 GEN (-a)
        if norm.endswith("a") and len(phons) >= 2:
            root = norm[:-1]
            if any(is_vowel_phoneme(p, resolved) for p in segment_phonemes(root, resolved)):
                _add(f"{root}i", "gen", "sg", "class1 gen")
                for root_sg in _reverse_plural_ablaut(root, resolved):
                    _add(f"{root_sg}i", "gen", "pl", "class1 gen plural ablaut")

        # Class 2 GEN (-aM)
        if len(phons) >= 4 and phons[-2] == "a" and phons[-1] in modifiers:
            mod = phons[-1]
            root = "".join(phons[:-2])
            if is_consonant_phoneme(phons[-3], resolved) and any(
                is_vowel_phoneme(p, resolved) for p in phons[:-2]
            ):
                _add(f"{root}i{mod}", "gen", "sg", f"class2 -{mod} gen")
                for root_sg in _reverse_plural_ablaut(root, resolved):
                    _add(f"{root_sg}i{mod}", "gen", "pl", f"class2 -{mod} gen plural ablaut")

                # Doubly-modified GEN.PL vowel restoration (liikasat -> leksit)
                root_phons = segment_phonemes(root, resolved)
                if (
                    len(root_phons) >= 4
                    and root_phons[-2] == "a"
                    and root_phons[-1] in modifiers
                    and is_consonant_phoneme(root_phons[-3], resolved)
                ):
                    sync_root = "".join([*root_phons[:-2], root_phons[-1]])
                    for sync_sg in _reverse_plural_ablaut(sync_root, resolved):
                        _add(f"{sync_sg}i{mod}", "gen", "pl", f"class2 -{mod} doubly-modified gen")

    # --- ACC ---
    if target_base_case in {None, "acc"}:
        # Class 1 ACC (zero ending, ablaut, V-initial epenthesis, -vi -> -o)
        if len(phons) >= 2 and any(is_vowel_phoneme(p, resolved) for p in phons):
            _add(f"{norm}i", "acc", "sg", "class1 acc")
            _add(f"{norm}i", "acc", "pl", "class1 acc unablauted pl")
            for root_sg in _reverse_plural_ablaut(norm, resolved):
                _add(f"{root_sg}i", "acc", "pl", "class1 acc plural ablaut")

            # Glide-final -vi -> -o (shado -> shadvi)
            if phons[-1] == "o" and len(phons) >= 3:
                pre_o = "".join(phons[:-1])
                _add(f"{pre_o}vi", "acc", "sg", "class1 -vi->-o")
                for pre_sg in _reverse_plural_ablaut(pre_o, resolved):
                    _add(f"{pre_sg}vi", "acc", "pl", "class1 -vi->-o pl")

            # V-initial epenthesis reversal (ukir -> ukri, uker -> ukri)
            if (
                is_vowel_phoneme(phons[0], resolved)
                and len(phons) == 4
                and is_consonant_phoneme(phons[-3], resolved)
                and is_consonant_phoneme(phons[-1], resolved)
            ):
                if phons[-2] == "i":
                    collapsed = "".join([*phons[:-2], phons[-1]])
                    _add(f"{collapsed}i", "acc", "sg", "class1 epenthesis")
                elif phons[-2] == "e":
                    collapsed = "".join([*phons[:-2], phons[-1]])
                    _add(f"{collapsed}i", "acc", "pl", "class1 epenthesis pl")

        # Doubly-modified Class 2 ACC.SG (-eM: lekset -> leksit)
        if len(phons) >= 4 and phons[-2] == "e" and phons[-1] in modifiers:
            mod = phons[-1]
            root = "".join(phons[:-2])
            if is_consonant_phoneme(phons[-3], resolved):
                _add(f"{root}i{mod}", "acc", "sg", f"class2 -{mod} doubly-modified acc")

        # Syncopated Class 2 ACC (CVCM+V: aftha, zanta, reshma, dumnu, domna, kalha, vashtha)
        if len(phons) >= 4 and phons[-1] in {"a", "e", "i", "o", "u"}:
            surf_c1, surf_c2 = phons[-3], phons[-2]
            if is_consonant_phoneme(surf_c1, resolved) and is_consonant_phoneme(
                surf_c2, resolved
            ):
                pref_raw = "".join(phons[:-3])
                if any(is_vowel_phoneme(p, resolved) for p in phons[:-3]):
                    pref_candidates = [
                        (pref_raw, False),
                        *((p, True) for p in _reverse_plural_ablaut(pref_raw, resolved)),
                        *((p, True) for p in _lengthen_stressed_vowel(pref_raw, resolved)),
                    ]
                    for orig_c1, orig_m in _deassimilate_cluster(surf_c1, surf_c2, resolved):
                        if orig_m not in modifiers:
                            continue
                        deassim = (orig_c1, orig_m) != (surf_c1, surf_c2)
                        for pref, changed_v in pref_candidates:
                            lemma = f"{pref}{orig_c1}i{orig_m}"
                            note = f"class2 -{orig_m} syncopated"
                            if deassim:
                                note += " deassimilated"
                            if changed_v:
                                note += " vowel-restored"
                            _add(lemma, "acc", "sg", note)
                            if phons[-1] == "a":
                                _add(lemma, "acc", "pl", note)

    verified: list[tuple[str, list[str], str]] = []
    seen: set[tuple[str, str]] = set()
    for lemma, base_case, number, note in raw_candidates:
        out_case = out_case_prefix or base_case.upper()
        slot_tag = f"{out_case}.{number.upper()}"
        if (lemma, slot_tag) in seen:
            continue
        if verify_round_trip(lemma, "Noun", [base_case, number], norm, rules=resolved):
            seen.add((lemma, slot_tag))
            verified.append((lemma, [slot_tag], note))

    return verified


def deinflect_other_pos(
    stem: str,
    *,
    gloss_hint: str | None = None,
    peeled: PeeledCandidate | None = None,
    rules: GrammarRules | None = None,
) -> list[tuple[str, str, list[str], str]]:
    """Identify prepositions, pronouns, -ii/-aiz adjectives/adverbs, and particles."""
    resolved = _resolve_rules(rules)
    norm = normalize_key(stem)
    if not norm:
        return []

    results: list[tuple[str, str, list[str], str]] = []
    phons = segment_phonemes(norm, resolved)
    has_case_prefix = bool(
        peeled and any(tag in _CASE_PREFIX_TO_CASE for tag in peeled.morph_tags)
    )
    has_poss_or_obj = bool(
        peeled and any(tag.startswith(("POSS:", "OBJ:")) for tag in peeled.morph_tags)
    )

    if not has_case_prefix:
        # 1. Prepositions (e.g., ru, o, sa, hiy, un and attested inflected forms like ruyi, ruu)
        if norm in resolved.pronouns_and_clitics.preposition_stems:
            results.append((norm, "Preposition", ["PREP"], "preposition stem"))
        elif not has_poss_or_obj:
            for prep_lemma, prep_rule in resolved.pronouns_and_clitics.preposition_stems.items():
                if norm in prep_rule.forms:
                    results.append(
                        (prep_lemma, "Preposition", ["PREP"], "attested preposition form")
                    )
                    break

        # 2. Independent pronouns
        if not has_poss_or_obj:
            for person, forms in resolved.pronouns_and_clitics.independent.items():
                if norm in forms:
                    results.append((norm, "Pronoun", [f"PRON:{person.upper()}"], "independent"))

        # 3. Subordinators, particles, and conjunctions
        if not has_poss_or_obj and norm == "hi":
            results.append(("hi", "Conjunction", ["CONJ"], "known conjunction"))
        if not has_poss_or_obj and norm in _PARTICLES:
            results.append((norm, "Particle", ["PART"], "known particle/subordinator"))

        # 4. -aiz augmentative / comparative / inflected -ii adjectives
        if not has_poss_or_obj and len(phons) >= 4 and phons[-2:] == ["ai", "z"]:
            bare_phons = phons[:-2]
            if is_consonant_phoneme(bare_phons[-1], resolved) and any(
                is_vowel_phoneme(p, resolved) for p in bare_phons
            ):
                results.append((norm, "Adjective", ["ADJ.AUG"], "-aiz augmentative"))

        if not has_poss_or_obj and len(phons) >= 5 and phons[-3:] == ["ai", "z", "a"]:
            bare_phons = phons[:-3]
            if is_consonant_phoneme(bare_phons[-1], resolved) and any(
                is_vowel_phoneme(p, resolved) for p in bare_phons
            ):
                bare = "".join(bare_phons)
                results.append((f"{bare}ii", "Adjective", ["ADJ.SUP.ACC"], "-aiza superlative"))
                for sg_bare in _reverse_plural_ablaut(bare, resolved):
                    results.append(
                        (f"{sg_bare}ii", "Adjective", ["ADJ.SUP.ACC"], "-aiza superlative")
                    )

        if not has_poss_or_obj and len(phons) >= 5 and phons[-3:] == ["ii", "y", "a"]:
            bare_phons = phons[:-3]
            if is_consonant_phoneme(bare_phons[-1], resolved) and any(
                is_vowel_phoneme(p, resolved) for p in bare_phons
            ):
                bare = "".join(bare_phons)
                results.append((f"{bare}ii", "Adjective", ["ADJ.GEN"], "-iiya genitive adjective"))

        if not has_poss_or_obj and (
            (len(phons) >= 4 and phons[-2:] == ["ii", "r"])
            or (len(phons) >= 5 and phons[-3:] == ["ii", "r", "i"])
            or (len(phons) >= 6 and phons[-4:] == ["ii", "y", "a", "r"])
        ):
            eq_cut = (
                2
                if phons[-2:] == ["ii", "r"]
                else (3 if phons[-3:] == ["ii", "r", "i"] else 4)
            )
            bare_phons = phons[:-eq_cut]
            if (
                bare_phons
                and is_consonant_phoneme(bare_phons[-1], resolved)
                and any(is_vowel_phoneme(p, resolved) for p in bare_phons)
            ):
                bare = "".join(bare_phons)
                results.append(
                    (f"{bare}ii", "Adjective", ["ADJ.EQ"], "-iir equative adjective")
                )

        # 5. -ii qualitative adjectives / adverbs (ezlii, ludhii, fashii)
        if not has_poss_or_obj and len(phons) >= 3 and phons[-1] == "ii":
            bare_phons = phons[:-1]
            if len(bare_phons) >= 2 and is_consonant_phoneme(bare_phons[-1], resolved) and any(
                is_vowel_phoneme(p, resolved) for p in bare_phons
            ):
                gloss_lower = (gloss_hint or "").strip().lower()
                if gloss_lower.endswith("ly") and gloss_lower not in _ADJECTIVES_ENDING_IN_LY:
                    results.append((norm, "Adverb", ["ADV"], "-ii adverb"))
                    results.append((norm, "Adjective", ["ADJ"], "-ii adjective"))
                else:
                    results.append((norm, "Adjective", ["ADJ"], "-ii adjective"))
                    results.append((norm, "Adverb", ["ADV"], "-ii adverb"))

    return results


def _verify_oblique_prefix(
    lemma: str,
    forced_case: str,
    case_num_tag: str,
    peeled: PeeledCandidate,
    stem: str,
    rules: GrammarRules,
) -> bool:
    """Verify the oblique case prefix form reproduces the peeled prefix + stem."""
    case_prefix = next(
        (
            pref
            for pref, tag in zip(peeled.prefixes, peeled.morph_tags, strict=False)
            if _CASE_PREFIX_TO_CASE.get(tag) == forced_case
        ),
        None,
    )
    if case_prefix is None:
        return True
    surface_prefix = (
        case_prefix.rstrip("-") if case_prefix in _VOWEL_INITIAL_PREFIXES else case_prefix
    )
    oblique_surface = f"{surface_prefix}{stem}"
    number = case_num_tag.split(".")[-1].lower()
    return oblique_surface in inflect_noun(lemma, forced_case, number, rules=rules)


def _peeled_affix_compatible(peeled: PeeledCandidate, pos: str) -> bool:
    """Enforce morphological POS compatibility with peeled prefixes and suffixes."""
    has_case = any(tag in _CASE_PREFIX_TO_CASE for tag in peeled.morph_tags)
    has_poss = any(tag.startswith("POSS:") for tag in peeled.morph_tags)
    has_obj = any(tag.startswith("OBJ:") for tag in peeled.morph_tags)

    if has_case:
        return pos == "Noun"
    if has_poss and not has_obj:
        return pos in {"Noun", "Preposition"}
    if has_obj and not has_poss:
        return pos in {"Verb", "Preposition"}
    if has_poss and has_obj:
        return pos in {"Noun", "Verb", "Preposition"}
    return True


def _canonical_shape_adjustment(lemma: str, pos: str, rules: GrammarRules) -> float:
    """Score structural canonicality of a reconstructed lemma."""
    phons = segment_phonemes(lemma, rules)
    modifiers = set(rules.root_modifiers) - {"y"}

    if pos == "Verb":
        vowel_count = sum(1 for p in phons if is_vowel_phoneme(p, rules))
        # Canonical unmodified verb: {C1?V}{C2}a (2 syllables)
        if len(phons) in {3, 4} and phons[-1] == "a" and is_consonant_phoneme(phons[-2], rules):
            return 0.06
        # Canonical modified verb: {C1?V}{C2}a{M}a with short 'a' before M
        if (
            len(phons) >= 5
            and phons[-1] == "a"
            and phons[-2] in modifiers
            and is_consonant_phoneme(phons[-4], rules)
        ):
            if phons[-3] == "aa":
                return -0.06
            # Penalize 4+ syllable pseudo-lemmas (e.g. *jaraagaha, *hajaagaha) unless geminated
            if vowel_count >= 4 and not any(
                phons[i] == phons[i + 1] for i in range(len(phons) - 1)
            ):
                return -0.12
            if phons[-3] == "a":
                return 0.06
        if vowel_count >= 3:
            return -0.12
        return 0.02

    if pos == "Noun":
        # Canonical Class 2 modified noun: ...C i M
        if (
            len(phons) >= 4
            and phons[-2] == "i"
            and phons[-1] in modifiers
            and is_consonant_phoneme(phons[-3], rules)
        ):
            # Penalize unsyncopated double-modifier stems like *kalagish
            if len(phons) >= 6 and phons[-3] in modifiers and phons[-4] == "a":
                return -0.08
            return 0.06

        # Class 1 noun: ...i
        if phons and phons[-1] == "i":
            vowel_count = sum(1 for p in phons if is_vowel_phoneme(p, rules))
            is_v_geminate = (
                vowel_count == 3
                and len(phons) >= 5
                and is_vowel_phoneme(phons[0], rules)
                and phons[1] == phons[2]
                and is_consonant_phoneme(phons[1], rules)
            )
            # Penalize 3+ syllable Class 1 stems (e.g. *kalagi, *jaraagahi),
            # except V-initial geminated roots like ekkeri / eddemi.
            if vowel_count >= 3 and not is_v_geminate:
                return -0.08
            # Penalize C-initial stems with heavy medial cluster (e.g. *kalhi, *fadli, *vashthi)
            if (
                len(phons) >= 5
                and is_consonant_phoneme(phons[0], rules)
                and is_consonant_phoneme(phons[-2], rules)
                and is_consonant_phoneme(phons[-3], rules)
                and not (phons[0] == "kw" or phons[-3] == "r")
            ):
                return -0.06
            return 0.06

    if pos in {"Adjective", "Adverb"}:
        return 0.04
    if pos in {"Preposition", "Pronoun", "Particle", "Conjunction"}:
        return 0.10
    return 0.0


def _gloss_tokens(gloss_hint: str | None) -> list[str]:
    if not gloss_hint:
        return []
    return [tok for tok in re.split(r"[\s\-_/.,!?;:()]+", gloss_hint.lower()) if tok]


def _score_hypothesis(
    *,
    lemma: str,
    pos: str,
    morph_tags: list[str],
    peeled: PeeledCandidate,
    note: str,
    round_trip_verified: bool,
    gloss_hint: str | None,
    clause_pos: int | None,
    preceding_token: str | None,
    rules: GrammarRules,
) -> float:
    score = 0.10
    if round_trip_verified:
        score += 0.35

    # Tier precedence bonus
    if peeled.tier == 0:
        score += 0.14
    elif peeled.tier == 1:
        is_v_initial = any(p in _VOWEL_INITIAL_PREFIXES for p in peeled.prefixes)
        score += 0.09 if is_v_initial else 0.11
    elif peeled.tier == 2:
        score += 0.08
    elif peeled.tier == 3:
        score += 0.06
    else:
        score += 0.04

    # Canonicality & citation-form bonus
    score += _canonical_shape_adjustment(lemma, pos, rules)
    if peeled.tier == 0 and peeled.stem == lemma:
        score += 0.02

    # Derivation simplicity adjustment
    if "vowel-restored" in note or "rare plural ablaut" in note:
        score -= 0.03
    elif (
        "exact" in note
        or note in {"unmodified", "preposition stem", "attested preposition form", "independent"}
        or (
            note.startswith("modified -")
            and "degeminated" not in note
            and "syncopated" not in note
        )
    ):
        score += 0.03
    elif "deassimilated" in note or "doubly-modified" in note or "epenthesis" in note:
        score += 0.01
    elif "plural ablaut" in note or "syncopated" in note or "degeminated" in note:
        score += 0.02

    # Syntactic cues
    if clause_pos == 0 and pos == "Verb":
        score += 0.08
    if (
        preceding_token
        and normalize_key(preceding_token) in _SUBORDINATORS
        and pos == "Verb"
        and any(tag.endswith(".PFV.INF") for tag in morph_tags)
    ):
        score += 0.15

    # Gloss cues & peeled-affix alignment
    gloss_str = (gloss_hint or "").strip().lower()
    g_tokens = set(_gloss_tokens(gloss_hint))

    if g_tokens:
        # Match peeled possessive / object / case tags against gloss words
        poss_map = _PREP_POSS_GLOSS_WORDS if pos == "Preposition" else _NOUN_POSS_GLOSS_WORDS
        affix_words_map = {**poss_map, **_OBJ_GLOSS_WORDS, **_CASE_GLOSS_WORDS}
        affix_matched = any(
            tag in affix_words_map and any(w in g_tokens for w in affix_words_map[tag])
            for tag in peeled.morph_tags
        )
        if affix_matched:
            score += 0.14

        if gloss_str.startswith("of-") or gloss_str.startswith("of "):
            if pos == "Noun":
                score += 0.10
                if any("GEN." in t for t in morph_tags):
                    score += 0.05
            elif pos == "Verb":
                score -= 0.05

        if pos == "Noun":
            has_plural_noun_cue = any(
                len(w) > 3 and w.endswith("s") and w not in _NON_PLURAL_S_WORDS
                for w in g_tokens
            )
            if has_plural_noun_cue and any(".PL" in t for t in morph_tags):
                score += 0.06

        is_all_prefix = any(t == "ALL" for t in peeled.morph_tags)
        is_noun_to_phrase = bool(
            re.match(r"^to[- ](?:the|a|an|my|your|his|her|its|our|their)\b", gloss_str)
        )
        is_verb_gloss = (
            (gloss_str.startswith("to-") or gloss_str.startswith("to "))
            and not is_all_prefix
            and not is_noun_to_phrase
        ) or any(
            w in g_tokens
            for w in ("he", "she", "i", "we", "they", "will", "did", "is", "are", "was", "were")
        )
        is_noun_gloss = any(
            w in g_tokens for w in ("the", "a", "an", "my", "your", "his", "her", "our", "their")
        )
        has_explicit_poss = any(
            w in g_tokens for w in ("my", "your", "his", "her", "its", "our", "their")
        )
        has_poss_tag = any(t.startswith("POSS:") for t in morph_tags)

        if is_verb_gloss and not is_noun_gloss:
            if pos == "Verb":
                score += 0.10
            elif pos == "Noun":
                score -= 0.05
        elif is_noun_gloss and not is_verb_gloss and not affix_matched:
            if pos == "Noun":
                score += -0.04 if (has_explicit_poss and not has_poss_tag) else 0.04
            elif pos == "Verb":
                score -= 0.05

        is_adverb_ly = gloss_str.endswith("ly") and gloss_str not in _ADJECTIVES_ENDING_IN_LY
        if is_adverb_ly:
            if pos == "Adverb":
                score += 0.14
            elif pos == "Verb":
                score -= 0.05
        elif pos in {"Adjective", "Adverb"} and not is_verb_gloss and not is_noun_gloss:
            is_sup_cue = any(w in g_tokens for w in ("very", "too", "more", "most")) or any(
                w.endswith("est") and len(w) >= 5 for w in g_tokens
            )
            if is_sup_cue and (
                lemma.endswith("aiz") or any("ADJ.SUP" in t for t in morph_tags)
            ):
                score += 0.12
            elif lemma.endswith("ii"):
                score += 0.08 if pos == "Adjective" else 0.03

    return round(min(1.0, max(0.0, score)), 4)


def analyze_stem(
    peeled: PeeledCandidate,
    *,
    gloss_hint: str | None = None,
    clause_pos: int | None = None,
    preceding_token: str | None = None,
    rules: GrammarRules | None = None,
) -> list[MorphHypothesis]:
    """De-inflect a single PeeledCandidate into scored, round-trip-verified MorphHypotheses."""
    resolved = _resolve_rules(rules)
    forced_case = next(
        (
            _CASE_PREFIX_TO_CASE[tag]
            for tag in peeled.morph_tags
            if tag in _CASE_PREFIX_TO_CASE
        ),
        None,
    )

    raw_hyps: list[MorphHypothesis] = []
    affix_tags = list(peeled.morph_tags)

    # 1. Verbs (only if no case prefix and affix-compatible)
    if forced_case is None and _peeled_affix_compatible(peeled, "Verb"):
        for lemma, slot_tags, note in deinflect_verb_stem(peeled.stem, rules=resolved):
            combined_tags = [*slot_tags, *affix_tags]
            score = _score_hypothesis(
                lemma=lemma,
                pos="Verb",
                morph_tags=combined_tags,
                peeled=peeled,
                note=note,
                round_trip_verified=True,
                gloss_hint=gloss_hint,
                clause_pos=clause_pos,
                preceding_token=preceding_token,
                rules=resolved,
            )
            raw_hyps.append(
                MorphHypothesis(
                    lemma=lemma,
                    pos="Verb",
                    morph_tags=combined_tags,
                    peeled=peeled,
                    round_trip_verified=True,
                    score=score,
                    root_modifier_guesses=decompose_lemma(lemma, "Verb", rules=resolved),
                    notes=note,
                )
            )

    # 2. Nouns
    if _peeled_affix_compatible(peeled, "Noun"):
        for lemma, case_tags, note in deinflect_noun_stem(
            peeled.stem, forced_case=forced_case, rules=resolved
        ):
            if forced_case is not None and not _verify_oblique_prefix(
                lemma, forced_case, case_tags[0], peeled, peeled.stem, resolved
            ):
                continue
            combined_tags = [*case_tags, *affix_tags]
            score = _score_hypothesis(
                lemma=lemma,
                pos="Noun",
                morph_tags=combined_tags,
                peeled=peeled,
                note=note,
                round_trip_verified=True,
                gloss_hint=gloss_hint,
                clause_pos=clause_pos,
                preceding_token=preceding_token,
                rules=resolved,
            )
            raw_hyps.append(
                MorphHypothesis(
                    lemma=lemma,
                    pos="Noun",
                    morph_tags=combined_tags,
                    peeled=peeled,
                    round_trip_verified=True,
                    score=score,
                    root_modifier_guesses=decompose_lemma(lemma, "Noun", rules=resolved),
                    notes=note,
                )
            )

    # 3. Other POS (Prepositions, Pronouns, Adjectives, Adverbs, Particles)
    for lemma, pos, pos_tags, note in deinflect_other_pos(
        peeled.stem, gloss_hint=gloss_hint, peeled=peeled, rules=resolved
    ):
        if not _peeled_affix_compatible(peeled, pos):
            continue
        verified = verify_round_trip(lemma, pos, pos_tags, peeled.stem, rules=resolved)
        if not verified:
            continue
        combined_tags = [*pos_tags, *affix_tags]
        score = _score_hypothesis(
            lemma=lemma,
            pos=pos,
            morph_tags=combined_tags,
            peeled=peeled,
            note=note,
            round_trip_verified=True,
            gloss_hint=gloss_hint,
            clause_pos=clause_pos,
            preceding_token=preceding_token,
            rules=resolved,
        )
        raw_hyps.append(
            MorphHypothesis(
                lemma=lemma,
                pos=pos,
                morph_tags=combined_tags,
                peeled=peeled,
                round_trip_verified=True,
                score=score,
                root_modifier_guesses=decompose_lemma(lemma, pos, rules=resolved),
                notes=note,
            )
        )

    return raw_hyps


def analyze_token(
    token: str,
    *,
    gloss_hint: str | None = None,
    clause_pos: int | None = None,
    preceding_token: str | None = None,
    rules: GrammarRules | None = None,
) -> list[MorphHypothesis]:
    """Peel affixes, de-inflect, round-trip verify, and deterministically rank hypotheses."""
    resolved = _resolve_rules(rules)
    peeled_candidates = peel_affixes(token, rules=resolved)

    best_by_key: dict[tuple[str, str], MorphHypothesis] = {}
    alt_slots_by_key: dict[tuple[str, str], list[str]] = {}

    for peeled in peeled_candidates:
        hyps = analyze_stem(
            peeled,
            gloss_hint=gloss_hint,
            clause_pos=clause_pos,
            preceding_token=preceding_token,
            rules=resolved,
        )
        for hyp in hyps:
            key = (hyp.lemma, hyp.pos)
            slot_label = hyp.morph_tags[0] if hyp.morph_tags else ""
            if slot_label:
                slots = alt_slots_by_key.setdefault(key, [])
                if slot_label not in slots:
                    slots.append(slot_label)

            existing = best_by_key.get(key)
            if existing is None:
                best_by_key[key] = hyp
            else:
                hyp_tier = hyp.peeled.tier if hyp.peeled else 99
                ext_tier = existing.peeled.tier if existing.peeled else 99
                if (hyp.score, -hyp_tier) > (existing.score, -ext_tier):
                    best_by_key[key] = hyp

    ranked = list(best_by_key.values())
    for hyp in ranked:
        slots = alt_slots_by_key.get((hyp.lemma, hyp.pos), [])
        if len(slots) > 1:
            extra = ", ".join(slots[1:])
            hyp.notes = f"{hyp.notes}; alt slots: {extra}" if hyp.notes else f"alt slots: {extra}"

    ranked.sort(
        key=lambda h: (
            -h.score,
            h.peeled.tier if h.peeled is not None else 99,
            h.lemma,
            h.pos,
        )
    )
    return ranked
