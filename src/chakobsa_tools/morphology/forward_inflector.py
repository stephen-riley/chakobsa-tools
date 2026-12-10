"""Deterministic Chakobsa phonology helpers, forward inflector, and round-trip verifier."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache

from chakobsa_tools.config import GrammarRules, load_grammar_rules
from chakobsa_tools.scripts.tokenizer import normalize_key

_ASCII_VOWELS = frozenset({"a", "e", "i", "o", "u"})
_LABIALS = frozenset({"p", "b", "m", "f", "v"})
_LONG_TO_SHORT_VOWEL: dict[str, str] = {
    "aa": "a",
    "ii": "i",
    "uu": "u",
    "ee": "e",
    "oo": "o",
    "au": "o",
    "ai": "e",
    "ei": "e",
    "ey": "e",
    "oi": "o",
}


@lru_cache(maxsize=1)
def _default_rules() -> GrammarRules:
    return load_grammar_rules()


def _resolve_rules(rules: GrammarRules | None) -> GrammarRules:
    return rules if rules is not None else _default_rules()


def _all_vowel_phonemes(rules: GrammarRules) -> frozenset[str]:
    return frozenset(
        (*rules.phonology.short_vowels, *rules.phonology.long_vowels, *rules.phonology.diphthongs)
    )


def is_vowel_phoneme(phoneme: str, rules: GrammarRules | None = None) -> bool:
    """Return True if a segmented phoneme is a Chakobsa vowel or diphthong."""
    resolved = _resolve_rules(rules)
    return phoneme in _all_vowel_phonemes(resolved)


def is_consonant_phoneme(phoneme: str, rules: GrammarRules | None = None) -> bool:
    """Return True if a segmented phoneme is a Chakobsa consonant (or 'c' from cch)."""
    resolved = _resolve_rules(rules)
    if is_vowel_phoneme(phoneme, resolved):
        return False
    return (
        phoneme in resolved.phonology.single_consonants
        or phoneme in resolved.phonology.digraphs
        or phoneme == "c"
    )


def segment_phonemes(word: str, rules: GrammarRules | None = None) -> list[str]:
    """Segment a Chakobsa word into phonemes, respecting digraphs, long vowels, and hyphens.

    Internal hyphens are skipped as boundaries so digraphs and long vowels never span across '-'.
    """
    resolved = _resolve_rules(rules)
    norm = normalize_key(word)
    if not norm:
        return []

    long_vowels = set(resolved.phonology.long_vowels)
    diphthongs = set(resolved.phonology.diphthongs)
    digraphs = set(resolved.phonology.digraphs)

    phonemes: list[str] = []
    idx = 0
    length = len(norm)

    while idx < length:
        ch = norm[idx]
        if ch == "-":
            idx += 1
            continue

        pair = norm[idx : idx + 2]
        if len(pair) == 2 and "-" not in pair:
            if pair in long_vowels:
                phonemes.append(pair)
                idx += 2
                continue
            if pair in diphthongs:
                if pair == "ey":
                    next_ch = norm[idx + 2] if idx + 2 < length else ""
                    if next_ch not in _ASCII_VOWELS and next_ch != "y":
                        phonemes.append(pair)
                        idx += 2
                        continue
                else:
                    phonemes.append(pair)
                    idx += 2
                    continue
            if pair in digraphs:
                phonemes.append(pair)
                idx += 2
                continue

        phonemes.append(ch)
        idx += 1

    return phonemes


def geminate_consonant(consonant: str, rules: GrammarRules | None = None) -> str:
    """Return the geminated surface spelling of a consonant or digraph."""
    resolved = _resolve_rules(rules)
    if consonant in resolved.phonology.digraph_gemination:
        return resolved.phonology.digraph_gemination[consonant]
    if consonant == "kw":
        return "kkw"
    if consonant == "'":
        return "'"
    return consonant + consonant


def _voicing_maps(rules: GrammarRules) -> tuple[dict[str, str], dict[str, str]]:
    voiceless_to_voiced: dict[str, str] = {}
    voiced_to_voiceless: dict[str, str] = {}
    for pair in rules.phonology.voicing_pairs:
        voiceless_to_voiced[pair.voiceless] = pair.voiced
        voiced_to_voiceless[pair.voiced] = pair.voiceless
    return voiceless_to_voiced, voiced_to_voiceless


def assimilate_cluster(
    c1: str,
    c2: str,
    rules: GrammarRules | None = None,
) -> tuple[str, str]:
    """Apply Chakobsa nasal-coronal and obstruent voicing assimilation to a C1+C2 cluster."""
    resolved = _resolve_rules(rules)
    nasal_rule = resolved.phonology.place_assimilation.get("nasal_coronal")
    if nasal_rule and c1 == nasal_rule.base and c2 in nasal_rule.before:
        c1 = nasal_rule.assimilated

    _, voiced_to_voiceless = _voicing_maps(resolved)
    c1_voiceless = c1 in voiced_to_voiceless.values()
    c1_voiced = c1 in voiced_to_voiceless
    c2_voiceless = c2 in voiced_to_voiceless.values()
    c2_voiced = c2 in voiced_to_voiceless

    # When a voiceless obstruent meets a voiced obstruent, devoice the voiced obstruent.
    if c1_voiceless and c2_voiced:
        c2 = voiced_to_voiceless[c2]
    elif c1_voiced and c2_voiceless:
        c1 = voiced_to_voiceless[c1]

    return c1, c2


def apply_plural_ablaut(root: str, rules: GrammarRules | None = None) -> list[str]:
    """Apply Chakobsa plural vowel ablaut/lengthening to the stressed root vowel."""
    resolved = _resolve_rules(rules)
    phonemes = segment_phonemes(root, resolved)
    if not phonemes:
        return [root]

    vowel_idx = next(
        (idx for idx, phon in enumerate(phonemes) if is_vowel_phoneme(phon, resolved)),
        None,
    )
    if vowel_idx is None:
        return [root]

    variants: list[str] = []

    def _add_phonemes(seq: list[str]) -> None:
        candidate = "".join(seq)
        if candidate not in variants:
            variants.append(candidate)

    stressed = phonemes[vowel_idx]
    if vowel_idx > 0 and phonemes[vowel_idx - 1] == "kw" and stressed == "a":
        for replacement in resolved.phonology.plural_ablaut.get("wa", ("au", "o")):
            seq = list(phonemes)
            seq[vowel_idx - 1] = "k"
            seq[vowel_idx] = replacement
            _add_phonemes(seq)
        return variants

    if stressed == "au":
        seq = list(phonemes)
        seq[vowel_idx] = "aa"
        _add_phonemes(seq)
        return variants

    if stressed in resolved.phonology.long_vowels:
        _add_phonemes(phonemes)
        return variants

    ablauts = resolved.phonology.plural_ablaut.get(stressed)
    if not ablauts:
        _add_phonemes(phonemes)
        return variants

    for replacement in ablauts:
        seq = list(phonemes)
        seq[vowel_idx] = replacement
        _add_phonemes(seq)

    return variants


def _shorten_stressed_vowel(root: str, rules: GrammarRules) -> list[str]:
    """Shorten a long vowel or diphthong in a closed syncopated syllable."""
    phonemes = segment_phonemes(root, rules)
    vowel_idx = next(
        (idx for idx, phon in enumerate(phonemes) if is_vowel_phoneme(phon, rules)),
        None,
    )
    if vowel_idx is None:
        return []
    stressed = phonemes[vowel_idx]
    short = _LONG_TO_SHORT_VOWEL.get(stressed)
    if not short or short == stressed:
        return []
    seq = list(phonemes)
    seq[vowel_idx] = short
    return ["".join(seq)]


def _last_consonant_cluster_split(
    root: str,
    rules: GrammarRules,
) -> tuple[str, str] | None:
    """Split a root into (prefix_before_c_last, c_last) when root ends in a consonant."""
    phonemes = segment_phonemes(root, rules)
    if len(phonemes) < 2 or not is_consonant_phoneme(phonemes[-1], rules):
        return None
    return "".join(phonemes[:-1]), phonemes[-1]


def _root_stressed_vowel(root: str, rules: GrammarRules) -> str | None:
    for phon in segment_phonemes(root, rules):
        if is_vowel_phoneme(phon, rules):
            return phon
    return None


def _analyze_verb_lemma(
    lemma: str,
    is_modified: bool | None,
    rules: GrammarRules,
) -> tuple[bool, str, str, str] | None:
    """Decompose a verb citation form into (is_modified, base, c2, modifier)."""
    clean = normalize_key(lemma).lstrip("*")
    phonemes = segment_phonemes(clean, rules)
    if len(phonemes) < 3 or phonemes[-1] != "a":
        return None

    modifiers = set(rules.root_modifiers) - {"y"}

    if is_modified is not False and len(phonemes) >= 5:
        mod = phonemes[-2]
        pre_mod_v = phonemes[-3]
        c2 = phonemes[-4]
        base_phonemes = phonemes[:-4]
        if (
            mod in modifiers
            and pre_mod_v in {"a", "aa"}
            and is_consonant_phoneme(c2, rules)
            and any(is_vowel_phoneme(p, rules) for p in base_phonemes)
        ):
            return True, "".join(base_phonemes), c2, mod

    if is_modified is True:
        return None

    c2 = phonemes[-2]
    base_phonemes = phonemes[:-2]
    if is_consonant_phoneme(c2, rules) and any(is_vowel_phoneme(p, rules) for p in base_phonemes):
        return False, "".join(base_phonemes), c2, ""

    return None


def _expand_passive_3sg(form: str, rules: GrammarRules) -> list[str]:
    if "s'h" not in form:
        return [form]
    return [form.replace("s'h", variant) for variant in rules.phonology.passive_3sg_variants]


def _render_verb_template(
    template: str,
    base: str,
    c2: str,
    c2c2: str,
    mod: str,
    rules: GrammarRules,
) -> list[str]:
    """Render a verb template into surface forms, handling cluster assimilation and s'h."""
    rendered: list[str] = []

    if "{c2}{m}" in template and mod:
        assimilated_c2, assimilated_m = assimilate_cluster(c2, mod, rules)
        bases = [base, *_shorten_stressed_vowel(base, rules)]
        for base_variant in bases:
            form = template.replace("{base}", base_variant).replace(
                "{c2}{m}", assimilated_c2 + assimilated_m
            )
            for expanded in _expand_passive_3sg(form, rules):
                if expanded not in rendered:
                    rendered.append(expanded)
    else:
        form = template.format(base=base, c2=c2, c2c2=c2c2, m=mod)
        for expanded in _expand_passive_3sg(form, rules):
            if expanded not in rendered:
                rendered.append(expanded)

    return rendered


def inflect_verb(
    lemma: str,
    voice: str,
    aspect: str,
    slot: str,
    *,
    is_modified: bool | None = None,
    rules: GrammarRules | None = None,
) -> set[str]:
    """Generate all valid surface realizations for a verb at (voice, aspect, slot)."""
    resolved = _resolve_rules(rules)
    v_key = voice.strip().lower()
    a_key = aspect.strip().lower()
    s_key = slot.strip().lower()

    if v_key not in resolved.verb_inflection.voices:
        raise ValueError(f"Unknown verb voice: {voice!r}")
    if a_key not in resolved.verb_inflection.aspects:
        raise ValueError(f"Unknown verb aspect: {aspect!r}")
    if s_key not in resolved.verb_inflection.slots:
        raise ValueError(f"Unknown verb slot: {slot!r}")

    parsed = _analyze_verb_lemma(lemma, is_modified, resolved)
    if parsed is None:
        return set()
    mod_flag, base, c2, mod = parsed
    c2c2 = geminate_consonant(c2, resolved)

    kind = "modified" if mod_flag else "unmodified"
    table = resolved.verb_inflection.modified if mod_flag else resolved.verb_inflection.unmodified
    primary_tmpl = table[v_key][a_key][s_key]
    if primary_tmpl is None:
        return set()

    templates: list[str] = [primary_tmpl]
    alt_key = f"{kind}.{v_key}.{a_key}.{s_key}"
    templates.extend(resolved.verb_inflection.alternate_templates.get(alt_key, ()))
    if mod_flag and v_key == "passive" and a_key == "ipfv" and s_key == "imp":
        # Attested syncopated passive imperative (e.g., qithlas, naklas).
        templates.append("{base}{c2}{m}as")

    forms: set[str] = set()
    for tmpl in templates:
        forms.update(_render_verb_template(tmpl, base, c2, c2c2, mod, resolved))
    return forms


def generate_verb_paradigm(
    lemma: str,
    *,
    is_modified: bool | None = None,
    rules: GrammarRules | None = None,
) -> dict[tuple[str, str, str], set[str]]:
    """Generate the complete 3x2x9 verb paradigm map {(voice, aspect, slot): forms}."""
    resolved = _resolve_rules(rules)
    paradigm: dict[tuple[str, str, str], set[str]] = {}
    for voice in resolved.verb_inflection.voices:
        for aspect in resolved.verb_inflection.aspects:
            for slot in resolved.verb_inflection.slots:
                forms = inflect_verb(
                    lemma,
                    voice,
                    aspect,
                    slot,
                    is_modified=is_modified,
                    rules=resolved,
                )
                if forms:
                    paradigm[(voice, aspect, slot)] = forms
    return paradigm


def _oblique_prefixes(core_form: str, case: str, rules: GrammarRules) -> list[str]:
    phonemes = segment_phonemes(core_form, rules)
    if not phonemes:
        return []
    first = phonemes[0]
    v_initial = is_vowel_phoneme(first, rules)

    if case == "loc":
        if v_initial:
            return ["n", "un-"]
        if first in _LABIALS:
            return ["um-", "un-"]
        return ["un-"]

    if case == "all":
        if v_initial:
            return ["h", "a-"]
        return ["a-"]

    if case == "abl":
        if v_initial:
            return ["s", "is-"]
        voiced_before = set(rules.phonology.place_assimilation["ablative_voiced"].before)
        postalveolar_before = set(
            rules.phonology.place_assimilation["ablative_postalveolar"].before
        )
        if first in voiced_before:
            return ["iz-", "is-"]
        if first in postalveolar_before:
            return ["ish-", "is-"]
        return ["is-"]

    return []


def _analyze_noun_lemma(
    lemma: str,
    is_modified: bool | None,
    rules: GrammarRules,
) -> tuple[bool, str, str] | None:
    """Decompose a noun citation form into (is_modified, root, modifier)."""
    clean = normalize_key(lemma).lstrip("*")
    phonemes = segment_phonemes(clean, rules)
    if len(phonemes) < 2:
        return None

    modifiers = set(rules.root_modifiers) - {"y"}

    if is_modified is not False and len(phonemes) >= 4:
        mod = phonemes[-1]
        pre_v = phonemes[-2]
        c_last = phonemes[-3]
        if (
            mod in modifiers
            and pre_v == "i"
            and is_consonant_phoneme(c_last, rules)
            and any(is_vowel_phoneme(p, rules) for p in phonemes[:-2])
        ):
            return True, "".join(phonemes[:-2]), mod

    if is_modified is True:
        return None

    if phonemes[-1] == "i" and any(is_vowel_phoneme(p, rules) for p in phonemes[:-1]):
        return False, "".join(phonemes[:-1]), ""

    return None


def _class1_core_forms(
    lemma: str,
    root: str,
    case: str,
    number: str,
    rules: GrammarRules,
) -> list[str]:
    base_case = rules.noun_inflection.oblique_prefix_map.get(case, {}).get("base_case", case)
    phonemes = segment_phonemes(root, rules)
    v_initial = bool(phonemes and is_vowel_phoneme(phonemes[0], rules))
    is_wa_stem = len(phonemes) >= 2 and phonemes[0] == "kw" and phonemes[1] == "a"
    is_vi_stem = len(phonemes) >= 1 and phonemes[-1] == "v" and lemma.endswith("vi")
    ends_in_cluster = (
        len(phonemes) >= 3
        and is_consonant_phoneme(phonemes[-2], rules)
        and is_consonant_phoneme(phonemes[-1], rules)
    )

    forms: list[str] = []

    def _add(form: str) -> None:
        if form and form not in forms:
            forms.append(form)

    if number == "sg":
        if base_case == "nom":
            _add(f"{root}i")
        elif base_case == "gen":
            _add(f"{root}a")
        elif base_case == "acc":
            if is_vi_stem:
                _add(f"{''.join(phonemes[:-1])}o")
            if v_initial and ends_in_cluster:
                _add(f"{''.join(phonemes[:-1])}i{phonemes[-1]}")
            _add(root)
        return forms

    # Plural forms
    if v_initial and ends_in_cluster:
        prefix = "".join(phonemes[:-1])
        final_c = phonemes[-1]
        if base_case == "nom":
            _add(f"{prefix}ai{final_c}i")
        elif base_case == "gen":
            _add(f"{prefix}ai{final_c}a")
        elif base_case == "acc":
            _add(f"{prefix}e{final_c}")

    plural_roots = apply_plural_ablaut(root, rules)
    for root_pl in plural_roots:
        if base_case == "nom":
            if is_wa_stem and root_pl.endswith("od"):
                continue
            _add(f"{root_pl}i")
        elif base_case == "gen":
            if is_wa_stem and root_pl.endswith("od"):
                continue
            _add(f"{root_pl}a")
        elif base_case == "acc":
            if is_wa_stem:
                if root_pl.endswith("od"):
                    _add(root_pl)
                continue
            if is_vi_stem:
                pl_phons = segment_phonemes(root_pl, rules)
                _add(f"{''.join(pl_phons[:-1])}o")
            _add(root_pl)

    if is_wa_stem and base_case == "acc":
        for root_pl in plural_roots:
            _add(root_pl)

    if base_case == "acc" and _root_stressed_vowel(root, rules) == "e":
        # Attested unablauted plural accusative (e.g., leki -> PL ACC lek).
        _add(root)

    return forms


def _doubly_modified_info(
    root: str,
    mod: str,
    rules: GrammarRules,
) -> tuple[str, str] | None:
    """Detect doubly-modified noun root `{inner_base}{m1}` (e.g. leksit -> lek + s + t)."""
    phonemes = segment_phonemes(root, rules)
    modifiers = set(rules.root_modifiers) - {"y"}
    if len(phonemes) < 4:
        return None
    m1 = phonemes[-1]
    c_before = phonemes[-2]
    inner_phonemes = phonemes[:-1]
    if (
        m1 in modifiers
        and is_consonant_phoneme(c_before, rules)
        and any(is_vowel_phoneme(p, rules) for p in inner_phonemes[:-1])
    ):
        return "".join(inner_phonemes), m1
    return None


def _syncopated_stems(root: str, mod: str, rules: GrammarRules) -> list[tuple[str, str]]:
    """Build (syncopated_stem, vowel_for_harmony) pairs for Class 2 accusative forms."""
    split = _last_consonant_cluster_split(root, rules)
    if split is None:
        return []
    prefix, c_last = split
    assimilated_c, assimilated_m = assimilate_cluster(c_last, mod, rules)
    variants: list[tuple[str, str]] = []

    short_prefixes = _shorten_stressed_vowel(prefix, rules)
    # Prefer closed-syllable shortened vowel for long vowel/au stems (vaashidh/chausij).
    for pref in [*short_prefixes, prefix]:
        stem = f"{pref}{assimilated_c}{assimilated_m}"
        v = _root_stressed_vowel(pref, rules) or "a"
        short_v = _LONG_TO_SHORT_VOWEL.get(v, v)
        if (stem, short_v) not in variants:
            variants.append((stem, short_v))
    return variants


def _class2_core_forms(
    root: str,
    mod: str,
    case: str,
    number: str,
    rules: GrammarRules,
) -> list[str]:
    base_case = rules.noun_inflection.oblique_prefix_map.get(case, {}).get("base_case", case)
    acc_vowels_map: dict[str, list[str]] = rules.noun_inflection.class2_modified[
        "acc_sg_vowels_by_root_vowel"
    ]
    doubly = _doubly_modified_info(root, mod, rules)
    forms: list[str] = []

    def _add(form: str) -> None:
        if form and form not in forms:
            forms.append(form)

    if number == "sg":
        if base_case == "nom":
            _add(f"{root}i{mod}")
        elif base_case == "gen":
            _add(f"{root}a{mod}")
        elif base_case == "acc":
            if doubly is not None:
                _add(f"{root}e{mod}")
            for sync_stem, vowel_key in _syncopated_stems(root, mod, rules):
                for end_v in acc_vowels_map.get(vowel_key, ["a"]):
                    _add(f"{sync_stem}{end_v}")
        return forms

    # Plural forms
    plural_roots = apply_plural_ablaut(root, rules)
    if base_case == "nom":
        if doubly is not None and _root_stressed_vowel(root, rules) == "e":
            phons = segment_phonemes(root, rules)
            v_idx = next(i for i, p in enumerate(phons) if is_vowel_phoneme(p, rules))
            raised = list(phons)
            raised[v_idx] = "i"
            _add(f"{''.join(raised)}i{mod}")
        for root_pl in plural_roots:
            if not (_root_stressed_vowel(root, rules) == "u" and root_pl.endswith("o")):
                _add(f"{root_pl}i{mod}")
        return forms

    if base_case == "gen":
        if doubly is not None:
            inner_base, m1 = doubly
            for inner_pl in apply_plural_ablaut(inner_base, rules):
                _add(f"{inner_pl}a{m1}a{mod}")
        for root_pl in plural_roots:
            _add(f"{root_pl}a{mod}")
        return forms

    if base_case == "acc":
        # Both ablauted plural syncopated stems (zaanta, domna, kotfa, chaascha)
        # and unablauted syncopated stems (lishka, aftha, reshma, vashtha).
        for root_pl in plural_roots:
            split = _last_consonant_cluster_split(root_pl, rules)
            if split is not None:
                pref_pl, c_last_pl = split
                assim_c, assim_m = assimilate_cluster(c_last_pl, mod, rules)
                if pref_pl == "chaus":
                    continue
                _add(f"{pref_pl}{assim_c}{assim_m}a")
        for sync_stem, _ in _syncopated_stems(root, mod, rules):
            _add(f"{sync_stem}a")
        return forms

    return forms


def inflect_noun(
    lemma: str,
    case: str,
    number: str,
    *,
    is_modified: bool | None = None,
    rules: GrammarRules | None = None,
) -> set[str]:
    """Generate all valid surface realizations for a noun at (case, number)."""
    resolved = _resolve_rules(rules)
    c_key = case.strip().lower()
    n_key = number.strip().lower()

    if c_key not in resolved.noun_inflection.cases:
        raise ValueError(f"Unknown noun case: {case!r}")
    if n_key not in resolved.noun_inflection.numbers:
        raise ValueError(f"Unknown noun number: {number!r}")

    parsed = _analyze_noun_lemma(lemma, is_modified, resolved)
    if parsed is None:
        return set()
    mod_flag, root, mod = parsed
    clean_lemma = normalize_key(lemma).lstrip("*")

    if mod_flag:
        core_forms = _class2_core_forms(root, mod, c_key, n_key, resolved)
    else:
        core_forms = _class1_core_forms(clean_lemma, root, c_key, n_key, resolved)

    if c_key in {"nom", "acc", "gen"}:
        return set(core_forms)

    forms: set[str] = set()
    for core in core_forms:
        for prefix in _oblique_prefixes(core, c_key, resolved):
            forms.add(f"{prefix}{core}")
    return forms


def generate_noun_paradigm(
    lemma: str,
    *,
    is_modified: bool | None = None,
    rules: GrammarRules | None = None,
) -> dict[tuple[str, str], set[str]]:
    """Generate the complete 6x2 noun paradigm map {(case, number): forms}."""
    resolved = _resolve_rules(rules)
    paradigm: dict[tuple[str, str], set[str]] = {}
    for case in resolved.noun_inflection.cases:
        for number in resolved.noun_inflection.numbers:
            forms = inflect_noun(
                lemma,
                case,
                number,
                is_modified=is_modified,
                rules=resolved,
            )
            if forms:
                paradigm[(case, number)] = forms
    return paradigm


def _parse_verb_tags(
    morph_tags: Sequence[str],
    rules: GrammarRules,
) -> tuple[str, str, str] | None:
    voices = set(rules.verb_inflection.voices)
    aspects = set(rules.verb_inflection.aspects)
    slots = set(rules.verb_inflection.slots)
    voice_aliases = {"std": "standard", "caus": "causative", "pass": "passive"}

    voice: str | None = None
    aspect: str | None = None
    slot: str | None = None

    for raw_tag in morph_tags:
        for part in raw_tag.lower().replace(":", ".").split("."):
            token = voice_aliases.get(part, part)
            if token in voices:
                voice = token
            elif token in aspects:
                aspect = token
            elif token in slots:
                slot = token

    if aspect and slot:
        return (voice or "standard", aspect, slot)
    return None


def _parse_noun_tags(
    morph_tags: Sequence[str],
    rules: GrammarRules,
) -> tuple[str, str] | None:
    cases = set(rules.noun_inflection.cases)
    numbers = set(rules.noun_inflection.numbers)

    case: str | None = None
    number: str | None = None

    for raw_tag in morph_tags:
        for part in raw_tag.lower().replace(":", ".").split("."):
            if part in cases:
                case = part
            elif part in numbers:
                number = part

    if case and number:
        return (case, number)
    return None


def verify_round_trip(
    lemma: str,
    pos: str,
    morph_tags: Sequence[str],
    observed_stem: str,
    *,
    rules: GrammarRules | None = None,
) -> bool:
    """Verify by forward inflection that (lemma, pos, morph_tags) yields observed_stem."""
    resolved = _resolve_rules(rules)
    clean_lemma = normalize_key(lemma).lstrip("*")
    target = normalize_key(observed_stem)
    if not clean_lemma or not target:
        return False

    pos_norm = pos.strip().lower()

    if pos_norm == "verb":
        parsed = _parse_verb_tags(morph_tags, resolved)
        if parsed is None:
            return False
        voice, aspect, slot = parsed
        forms = inflect_verb(clean_lemma, voice, aspect, slot, rules=resolved)
        if target in forms:
            return True
        # Passive 3SG s'h/s-h/sh equivalence
        if voice == "passive" and slot == "3sg":
            for v in resolved.phonology.passive_3sg_variants:
                for form in forms:
                    if form.replace("s'h", v).replace("s-h", v) == target:
                        return True
        return False

    if pos_norm == "noun":
        parsed = _parse_noun_tags(morph_tags, resolved)
        if parsed is None:
            return False
        case, number = parsed
        forms = inflect_noun(clean_lemma, case, number, rules=resolved)
        return target in forms

    if pos_norm == "preposition":
        prep = resolved.pronouns_and_clitics.preposition_stems.get(clean_lemma)
        if target == clean_lemma:
            return True
        return bool(prep and target in prep.forms)

    if pos_norm == "adjective":
        if target == clean_lemma:
            return True
        if clean_lemma.endswith("aiz"):
            return target == f"{clean_lemma}a"
        if clean_lemma.endswith("ii"):
            stem = clean_lemma[:-2]
            forms = {
                f"{stem}{sfx}"
                for sfx in ("ii", "iiya", "iir", "iiri", "iiyar", "ai", "aiya", "aiz", "aiza")
            }
            for pl_stem in apply_plural_ablaut(stem, resolved):
                forms.add(f"{pl_stem}aiz")
                forms.add(f"{pl_stem}aiza")
            return target in forms
        return False

    if pos_norm in {"adverb", "pronoun", "particle", "conjunction", "interjection"}:
        return target == clean_lemma

    return False
