"""Chakobsa 18 root-modifier catalog and deterministic base-root decomposition."""

from __future__ import annotations

from chakobsa_tools.config import GrammarRules, RootModifierRule
from chakobsa_tools.models import RootModifierGuess
from chakobsa_tools.morphology.forward_inflector import (
    _resolve_rules,
    is_consonant_phoneme,
    is_vowel_phoneme,
    segment_phonemes,
)
from chakobsa_tools.scripts.tokenizer import normalize_key


def get_modifier_rule(
    modifier: str,
    rules: GrammarRules | None = None,
) -> RootModifierRule | None:
    """Look up a RootModifierRule by modifier symbol (with or without leading '-')."""
    resolved = _resolve_rules(rules)
    key = normalize_key(modifier).lstrip("-")
    return resolved.root_modifiers.get(key)


def list_modifiers(rules: GrammarRules | None = None) -> list[RootModifierRule]:
    """Return all 18 RootModifierRule definitions in canonical grammar order."""
    resolved = _resolve_rules(rules)
    return list(resolved.root_modifiers.values())


def _is_valid_bare_root(phonemes: list[str], rules: GrammarRules) -> bool:
    if len(phonemes) < 2:
        return False
    if not is_consonant_phoneme(phonemes[-1], rules):
        return False
    return any(is_vowel_phoneme(phon, rules) for phon in phonemes)


def decompose_lemma(
    lemma: str,
    pos: str,
    rules: GrammarRules | None = None,
) -> list[RootModifierGuess]:
    """Decompose a lemma into candidate (modifier, bare_root, verb_root, noun_root) guesses."""
    resolved = _resolve_rules(rules)
    clean = normalize_key(lemma).lstrip("*")
    if not clean:
        return []

    phonemes = segment_phonemes(clean, resolved)
    pos_norm = pos.strip().lower()
    modifiers = set(resolved.root_modifiers) - {"y"}
    guesses: list[RootModifierGuess] = []

    if pos_norm == "verb":
        # Modified verb: {bare} + ("a"|"aa") + M + "a"
        if len(phonemes) >= 5 and phonemes[-1] == "a":
            mod = phonemes[-2]
            pre_v = phonemes[-3]
            bare_phonemes = phonemes[:-3]
            if mod in modifiers and pre_v in {"a", "aa"} and _is_valid_bare_root(
                bare_phonemes, resolved
            ):
                rule = resolved.root_modifiers[mod]
                bare = "".join(bare_phonemes)
                guesses.append(
                    RootModifierGuess(
                        modifier=mod,
                        category=rule.category,
                        bare_root=bare,
                        verb_root=f"{bare}a",
                        noun_root=f"{bare}i",
                        gloss_hints=list(rule.gloss_hints),
                    )
                )
        return guesses

    if pos_norm == "noun":
        # Modified noun: {bare} + "i" + M
        if len(phonemes) >= 4 and phonemes[-2] == "i":
            mod = phonemes[-1]
            bare_phonemes = phonemes[:-2]
            if mod in modifiers and _is_valid_bare_root(bare_phonemes, resolved):
                rule = resolved.root_modifiers[mod]
                bare = "".join(bare_phonemes)

                # Check doubly-modified noun (e.g. leksit -> lek + s + t, vizdhik -> viz + dh + k).
                if len(bare_phonemes) >= 4:
                    m1 = bare_phonemes[-1]
                    inner_phonemes = bare_phonemes[:-1]
                    if (
                        m1 in modifiers
                        and len(inner_phonemes) >= 3
                        and _is_valid_bare_root(inner_phonemes, resolved)
                    ):
                        inner_bare = "".join(inner_phonemes)
                        guesses.append(
                            RootModifierGuess(
                                modifier=mod,
                                category=rule.category,
                                bare_root=inner_bare,
                                verb_root=f"{inner_bare}a",
                                noun_root=f"{inner_bare}i",
                                secondary_modifier=m1,
                                gloss_hints=list(rule.gloss_hints),
                            )
                        )

                guesses.append(
                    RootModifierGuess(
                        modifier=mod,
                        category=rule.category,
                        bare_root=bare,
                        verb_root=f"{bare}a",
                        noun_root=f"{bare}i",
                        gloss_hints=list(rule.gloss_hints),
                    )
                )
        return guesses

    if pos_norm in {"adjective", "adverb"}:
        # Augmentative/comparative -aiz (from -y + -z)
        if len(phonemes) >= 4 and phonemes[-2:] == ["ai", "z"]:
            bare_phonemes = phonemes[:-2]
            if _is_valid_bare_root(bare_phonemes, resolved):
                rule_z = resolved.root_modifiers["z"]
                bare = "".join(bare_phonemes)
                guesses.append(
                    RootModifierGuess(
                        modifier="z",
                        category=rule_z.category,
                        bare_root=bare,
                        verb_root=f"{bare}a",
                        noun_root=f"{bare}i",
                        secondary_modifier="y",
                        gloss_hints=list(rule_z.gloss_hints),
                    )
                )
        # Qualitative -ii (from root + -i + -y)
        elif len(phonemes) >= 3 and phonemes[-1] == "ii":
            bare_phonemes = phonemes[:-1]
            if _is_valid_bare_root(bare_phonemes, resolved):
                rule_y = resolved.root_modifiers["y"]
                bare = "".join(bare_phonemes)
                guesses.append(
                    RootModifierGuess(
                        modifier="y",
                        category=rule_y.category,
                        bare_root=bare,
                        verb_root=f"{bare}a",
                        noun_root=f"{bare}i",
                        gloss_hints=list(rule_y.gloss_hints),
                    )
                )
        return guesses

    return guesses
