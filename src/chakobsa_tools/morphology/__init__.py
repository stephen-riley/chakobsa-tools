"""Deterministic Chakobsa morphology engine, affix peeler, and root-modifier analyzer."""

from __future__ import annotations

from chakobsa_tools.morphology.affix_peeler import peel_affixes
from chakobsa_tools.morphology.deinflector import (
    analyze_stem,
    analyze_token,
    deinflect_noun_stem,
    deinflect_other_pos,
    deinflect_verb_stem,
)
from chakobsa_tools.morphology.forward_inflector import (
    apply_plural_ablaut,
    assimilate_cluster,
    geminate_consonant,
    generate_noun_paradigm,
    generate_verb_paradigm,
    inflect_noun,
    inflect_verb,
    is_consonant_phoneme,
    is_vowel_phoneme,
    segment_phonemes,
    verify_round_trip,
)
from chakobsa_tools.morphology.root_modifiers import (
    decompose_lemma,
    get_modifier_rule,
    list_modifiers,
)

__all__ = [
    "analyze_stem",
    "analyze_token",
    "apply_plural_ablaut",
    "assimilate_cluster",
    "decompose_lemma",
    "deinflect_noun_stem",
    "deinflect_other_pos",
    "deinflect_verb_stem",
    "geminate_consonant",
    "generate_noun_paradigm",
    "generate_verb_paradigm",
    "get_modifier_rule",
    "inflect_noun",
    "inflect_verb",
    "is_consonant_phoneme",
    "is_vowel_phoneme",
    "list_modifiers",
    "peel_affixes",
    "segment_phonemes",
    "verify_round_trip",
]
