"""Tests for Chakobsa phonology, root modifiers, forward inflection, and de-inflection."""

from __future__ import annotations

from pathlib import Path

import pytest

from chakobsa_tools.config import load_grammar_rules
from chakobsa_tools.morphology import (
    analyze_token,
    apply_plural_ablaut,
    assimilate_cluster,
    decompose_lemma,
    deinflect_noun_stem,
    deinflect_verb_stem,
    geminate_consonant,
    inflect_noun,
    inflect_verb,
    list_modifiers,
    segment_phonemes,
    verify_round_trip,
)
from chakobsa_tools.wiki.entry_parser import parse_entry_html

WIKI_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "wiki_html"

# ---------------------------------------------------------------------------
# Phonology & Root Modifier Tests
# ---------------------------------------------------------------------------


def test_phonology_segmentation_gemination_assimilation_and_ablaut() -> None:
    assert segment_phonemes("qithala") == ["q", "i", "th", "a", "l", "a"]
    assert segment_phonemes("qitthul") == ["q", "i", "t", "th", "u", "l"]
    assert segment_phonemes("jaraamas-ha") == ["j", "a", "r", "aa", "m", "a", "s", "h", "a"]
    assert segment_phonemes("zeyasha") == ["z", "e", "y", "a", "sh", "a"]
    assert segment_phonemes("veyzish") == ["v", "ey", "z", "i", "sh"]
    assert segment_phonemes("kwadi") == ["kw", "a", "d", "i"]
    assert segment_phonemes("haraadhas'ha") == ["h", "a", "r", "aa", "dh", "a", "s", "'", "h", "a"]

    assert geminate_consonant("th") == "tth"
    assert geminate_consonant("dh") == "ddh"
    assert geminate_consonant("sh") == "ssh"
    assert geminate_consonant("kh") == "kkh"
    assert geminate_consonant("ch") == "cch"
    assert geminate_consonant("gh") == "ggh"
    assert geminate_consonant("zh") == "zzh"
    assert geminate_consonant("n") == "nn"

    assert assimilate_cluster("m", "t") == ("n", "t")
    assert assimilate_cluster("d", "f") == ("t", "f")
    assert assimilate_cluster("f", "dh") == ("f", "th")
    assert assimilate_cluster("sh", "dh") == ("sh", "th")
    assert assimilate_cluster("s", "j") == ("s", "ch")

    assert apply_plural_ablaut("zam") == ["zaam"]
    assert apply_plural_ablaut("lek") == ["laik", "liik"]
    assert apply_plural_ablaut("kwad") == ["kaud", "kod"]
    assert apply_plural_ablaut("dum") == ["daum", "daim", "dom"]


def test_root_modifiers_catalog_and_decomposition() -> None:
    rules = load_grammar_rules()
    assert len(list_modifiers(rules)) == 18

    # Digraph modifiers must match atomically (never mis-split as -h)
    kalidh_guesses = decompose_lemma("kalidh", "Noun", rules)
    assert [(g.modifier, g.bare_root, g.noun_root) for g in kalidh_guesses] == [
        ("dh", "kal", "kali")
    ]
    uzz_guesses = decompose_lemma("uzzulatha", "Verb", rules)
    assert [(g.modifier, g.bare_root, g.verb_root) for g in uzz_guesses] == [
        ("th", "uzzul", "uzzula")
    ]
    ezlish_guesses = decompose_lemma("ezlish", "Noun", rules)
    assert [(g.modifier, g.bare_root) for g in ezlish_guesses] == [("sh", "ezl")]

    # Gold-standard modified stems
    assert decompose_lemma("*jaraga", "Verb", rules)[0].modifier == "g"
    assert decompose_lemma("*jaraga", "Verb", rules)[0].verb_root == "jara"
    assert decompose_lemma("*kalig", "Noun", rules)[0].modifier == "g"
    assert decompose_lemma("*kalig", "Noun", rules)[0].noun_root == "kali"
    assert decompose_lemma("*kalih", "Noun", rules)[0].modifier == "h"
    assert decompose_lemma("*kalih", "Noun", rules)[0].noun_root == "kali"

    # Doubly-modified nouns
    leksit_guesses = decompose_lemma("leksit", "Noun", rules)
    assert leksit_guesses[0].modifier == "t"
    assert leksit_guesses[0].secondary_modifier == "s"
    assert leksit_guesses[0].bare_root == "lek"

    vizdhik_guesses = decompose_lemma("vizdhik", "Noun", rules)
    assert vizdhik_guesses[0].modifier == "k"
    assert vizdhik_guesses[0].secondary_modifier == "dh"
    assert vizdhik_guesses[0].bare_root == "viz"

    # Adjectives (-ii, -aiz)
    assert [(g.modifier, g.bare_root) for g in decompose_lemma("ezlii", "Adjective", rules)] == [
        ("y", "ezl")
    ]
    ludhaiz = decompose_lemma("ludhaiz", "Adjective", rules)
    assert [(g.modifier, g.secondary_modifier, g.bare_root) for g in ludhaiz] == [
        ("z", "y", "ludh")
    ]

    # Unmodified lemmas yield []
    assert decompose_lemma("shuna", "Verb", rules) == []
    assert decompose_lemma("leki", "Noun", rules) == []
    assert decompose_lemma("zama", "Verb", rules) == []


# ---------------------------------------------------------------------------
# Exhaustive Forward & Round-Trip Verb Paradigm Matrices
# ---------------------------------------------------------------------------

_SHUNA_TABLE: dict[tuple[str, str, str], str] = {
    ("standard", "ipfv", "1sg"): "shunii",
    ("standard", "ipfv", "2sg"): "shunaash",
    ("standard", "ipfv", "3sg"): "shunaaha",
    ("standard", "ipfv", "1pl"): "shuniim",
    ("standard", "ipfv", "2_3pl"): "shunaak",
    ("standard", "ipfv", "rel_sg"): "shunaabit",
    ("standard", "ipfv", "rel_pl"): "shunaabet",
    ("standard", "ipfv", "inf"): "shuna",
    ("standard", "ipfv", "imp"): "shuna",
    ("standard", "pfv", "1sg"): "shunnii",
    ("standard", "pfv", "2sg"): "shunnasha",
    ("standard", "pfv", "3sg"): "shunnaha",
    ("standard", "pfv", "1pl"): "shunnimi",
    ("standard", "pfv", "2_3pl"): "shunnaka",
    ("standard", "pfv", "rel_sg"): "shunnabit",
    ("standard", "pfv", "rel_pl"): "shunnabet",
    ("standard", "pfv", "inf"): "shunna",
    ("causative", "ipfv", "1sg"): "shunnuuyi",
    ("causative", "ipfv", "2sg"): "shunnuush",
    ("causative", "ipfv", "3sg"): "shunnuuha",
    ("causative", "ipfv", "1pl"): "shunnuum",
    ("causative", "ipfv", "2_3pl"): "shunnuuk",
    ("causative", "ipfv", "rel_sg"): "shunnuubit",
    ("causative", "ipfv", "rel_pl"): "shunnuubet",
    ("causative", "ipfv", "inf"): "shunnu",
    ("causative", "ipfv", "imp"): "shunnu",
    ("causative", "pfv", "1sg"): "shunnuyi",
    ("causative", "pfv", "2sg"): "shunnushu",
    ("causative", "pfv", "3sg"): "shunnuha",
    ("causative", "pfv", "1pl"): "shunnumu",
    ("causative", "pfv", "2_3pl"): "shunnuku",
    ("causative", "pfv", "rel_sg"): "shunnubit",
    ("causative", "pfv", "rel_pl"): "shunnubet",
    ("causative", "pfv", "inf"): "shunnuvu",
    ("passive", "ipfv", "1sg"): "shunaasii",
    ("passive", "ipfv", "2sg"): "shunaasash",
    ("passive", "ipfv", "3sg"): "shunaas'ha",
    ("passive", "ipfv", "1pl"): "shunaasim",
    ("passive", "ipfv", "2_3pl"): "shunaasak",
    ("passive", "ipfv", "rel_sg"): "shunaasabit",
    ("passive", "ipfv", "rel_pl"): "shunaasabet",
    ("passive", "ipfv", "inf"): "shunas",
    ("passive", "ipfv", "imp"): "shunas",
    ("passive", "pfv", "1sg"): "shunnasii",
    ("passive", "pfv", "2sg"): "shunnasash",
    ("passive", "pfv", "3sg"): "shunnas'ha",
    ("passive", "pfv", "1pl"): "shunnasim",
    ("passive", "pfv", "2_3pl"): "shunnasak",
    ("passive", "pfv", "rel_sg"): "shunnasbit",
    ("passive", "pfv", "rel_pl"): "shunnasbet",
    ("passive", "pfv", "inf"): "shunnasa",
}

_NAKALA_TABLE: dict[tuple[str, str, str], str] = {
    ("standard", "ipfv", "1sg"): "nakaalii",
    ("standard", "ipfv", "2sg"): "nakaalash",
    ("standard", "ipfv", "3sg"): "nakaalaha",
    ("standard", "ipfv", "1pl"): "nakaalim",
    ("standard", "ipfv", "2_3pl"): "nakaalak",
    ("standard", "ipfv", "rel_sg"): "nakaalabit",
    ("standard", "ipfv", "rel_pl"): "nakaalabet",
    ("standard", "ipfv", "inf"): "nakala",
    ("standard", "ipfv", "imp"): "nakala",
    ("standard", "pfv", "1sg"): "naklii",
    ("standard", "pfv", "2sg"): "naklash",
    ("standard", "pfv", "3sg"): "naklaha",
    ("standard", "pfv", "1pl"): "naklim",
    ("standard", "pfv", "2_3pl"): "naklak",
    ("standard", "pfv", "rel_sg"): "naklabit",
    ("standard", "pfv", "rel_pl"): "naklabet",
    ("standard", "pfv", "inf"): "nakla",
    ("causative", "ipfv", "1sg"): "nakkuulii",
    ("causative", "ipfv", "2sg"): "nakkuulash",
    ("causative", "ipfv", "3sg"): "nakkuulaha",
    ("causative", "ipfv", "1pl"): "nakkuulim",
    ("causative", "ipfv", "2_3pl"): "nakkuulak",
    ("causative", "ipfv", "rel_sg"): "nakkuulabit",
    ("causative", "ipfv", "rel_pl"): "nakkuulabet",
    ("causative", "ipfv", "inf"): "nakkul",
    ("causative", "ipfv", "imp"): "nakkul",
    ("causative", "pfv", "1sg"): "nakkulii",
    ("causative", "pfv", "2sg"): "nakkulash",
    ("causative", "pfv", "3sg"): "nakkulha",
    ("causative", "pfv", "1pl"): "nakkulim",
    ("causative", "pfv", "2_3pl"): "nakkulak",
    ("causative", "pfv", "rel_sg"): "nakkulbit",
    ("causative", "pfv", "rel_pl"): "nakkulbet",
    ("causative", "pfv", "inf"): "nakkulu",
    ("passive", "ipfv", "1sg"): "nakaalasii",
    ("passive", "ipfv", "2sg"): "nakaalasash",
    ("passive", "ipfv", "3sg"): "nakaalas'ha",
    ("passive", "ipfv", "1pl"): "nakaalasim",
    ("passive", "ipfv", "2_3pl"): "nakaalasak",
    ("passive", "ipfv", "rel_sg"): "nakaalasbit",
    ("passive", "ipfv", "rel_pl"): "nakaalasbet",
    ("passive", "ipfv", "inf"): "nakaalas",
    ("passive", "ipfv", "imp"): "nakaalas",
    ("passive", "pfv", "1sg"): "naklasii",
    ("passive", "pfv", "2sg"): "naklasash",
    ("passive", "pfv", "3sg"): "naklas'ha",
    ("passive", "pfv", "1pl"): "naklasim",
    ("passive", "pfv", "2_3pl"): "naklasak",
    ("passive", "pfv", "rel_sg"): "naklasbit",
    ("passive", "pfv", "rel_pl"): "naklasbet",
    ("passive", "pfv", "inf"): "naklas",
}

_ATTESTED_VERB_EXAMPLES: list[tuple[str, str, str, str, str]] = [
    ("aga", "standard", "ipfv", "1pl", "agiim"),
    ("aga", "standard", "pfv", "1pl", "aggimi"),
    ("aga", "standard", "ipfv", "2_3pl", "agaak"),
    ("aga", "standard", "pfv", "2_3pl", "aggaka"),
    ("aga", "causative", "ipfv", "3sg", "agguuha"),
    ("aga", "causative", "pfv", "3sg", "agguha"),
    ("aga", "passive", "ipfv", "3sg", "agaasha"),
    ("aga", "passive", "ipfv", "1pl", "agaasim"),
    ("aga", "passive", "pfv", "1pl", "aggasim"),
    ("jila", "standard", "ipfv", "1sg", "jilii"),
    ("jila", "standard", "pfv", "1sg", "jillii"),
    ("jila", "causative", "ipfv", "1sg", "jilluuyi"),
    ("hura", "standard", "ipfv", "3sg", "huraaha"),
    ("hura", "standard", "ipfv", "2_3pl", "huraak"),
    ("hura", "passive", "ipfv", "imp", "huras"),
    ("hura", "passive", "pfv", "inf", "hurrasa"),
    ("tasa", "causative", "ipfv", "imp", "tassu"),
    ("tasa", "causative", "pfv", "inf", "tassuvu"),
    ("tasa", "passive", "ipfv", "imp", "tasas"),
    ("tasa", "passive", "pfv", "inf", "tassasa"),
    ("qula", "standard", "pfv", "3sg", "qullaha"),
    ("shenaza", "standard", "ipfv", "3sg", "shenaazaha"),
    ("shenaza", "standard", "pfv", "3sg", "shenzaha"),
    ("shenaza", "standard", "ipfv", "1pl", "shenaazim"),
    ("shenaza", "causative", "ipfv", "3sg", "shennuuzaha"),
    ("shenaza", "causative", "pfv", "3sg", "shennuzha"),
    ("shenaza", "passive", "ipfv", "3sg", "shenaazasha"),
    ("shenaza", "passive", "pfv", "2sg", "shenzasash"),
    ("qithala", "causative", "ipfv", "imp", "qitthul"),
    ("qithala", "passive", "ipfv", "imp", "qithlas"),
    ("qithala", "passive", "pfv", "3sg", "qithlasha"),
    ("uzzulatha", "standard", "ipfv", "1sg", "uzzulaathii"),
    ("uzzulatha", "standard", "pfv", "1sg", "uzzulthii"),
    ("uzzulatha", "causative", "ipfv", "1sg", "uzzulluuthii"),
    ("qirasha", "standard", "pfv", "1sg", "qirshii"),
    ("qirasha", "causative", "ipfv", "1sg", "qirruushii"),
    ("jaraga", "standard", "ipfv", "3sg", "jaraagaha"),
    ("jarama", "passive", "ipfv", "3sg", "jaraamas-ha"),
    ("hajaga", "standard", "ipfv", "3sg", "hajaagaha"),
    ("hajaga", "standard", "ipfv", "inf", "hajaga"),
    ("zeyasha", "standard", "ipfv", "3sg", "zeyaashaha"),
    ("isadha", "standard", "pfv", "inf", "isthaha"),
]


def test_forward_and_round_trip_verb_matrices() -> None:
    for (voice, aspect, slot), surface in _SHUNA_TABLE.items():
        assert surface in inflect_verb("shuna", voice, aspect, slot)
        hyps = deinflect_verb_stem(surface)
        assert any(lemma == "shuna" for lemma, _, _ in hyps), (surface, hyps)

    assert inflect_verb("shuna", "standard", "pfv", "imp") == set()
    assert inflect_verb("shuna", "causative", "pfv", "imp") == set()
    assert inflect_verb("shuna", "passive", "pfv", "imp") == set()

    for (voice, aspect, slot), surface in _NAKALA_TABLE.items():
        assert surface in inflect_verb("nakala", voice, aspect, slot)
        hyps = deinflect_verb_stem(surface)
        assert any(lemma == "nakala" for lemma, _, _ in hyps), (surface, hyps)

    for lemma, voice, aspect, slot, surface in _ATTESTED_VERB_EXAMPLES:
        assert surface in inflect_verb(lemma, voice, aspect, slot), (lemma, surface)
        hyps = deinflect_verb_stem(surface)
        assert any(cand == lemma for cand, _, _ in hyps), (lemma, surface, hyps)


def test_live_wiki_lua_verb_fixtures_forward_and_reverse() -> None:
    for filename, target_lemma in (
        ("shuna.html", "shuna"),
        ("zama.html", "zama"),
        ("nakala.html", "nakala"),
    ):
        entry = parse_entry_html(
            (WIKI_FIXTURES / filename).read_text(encoding="utf-8"),
            target_lemma.capitalize(),
            f"https://wiki.languageinvention.com/{target_lemma.capitalize()}",
        )
        verb_sec = next(sec for sec in entry.pos_sections if sec.pos == "Verb")
        assert len(verb_sec.paradigm_forms) == 51

        all_generated: set[str] = set()
        for voice in ("standard", "causative", "passive"):
            for aspect in ("ipfv", "pfv"):
                for slot in (
                    "inf",
                    "imp",
                    "1sg",
                    "2sg",
                    "3sg",
                    "1pl",
                    "2_3pl",
                    "rel_sg",
                    "rel_pl",
                ):
                    all_generated.update(inflect_verb(target_lemma, voice, aspect, slot))

        for form in verb_sec.paradigm_forms:
            assert form.normalized in all_generated, (filename, form)
            hyps = deinflect_verb_stem(form.normalized)
            assert any(cand == target_lemma for cand, _, _ in hyps), (filename, form, hyps)


# ---------------------------------------------------------------------------
# Exhaustive Forward & Round-Trip Noun Paradigm Matrices
# ---------------------------------------------------------------------------

_NOUN_PARADIGM_MATRICES: dict[str, dict[tuple[str, str], tuple[str, ...]]] = {
    "leki": {
        ("nom", "sg"): ("leki",),
        ("nom", "pl"): ("laiki",),
        ("acc", "sg"): ("lek",),
        ("acc", "pl"): ("laik", "lek"),
        ("gen", "sg"): ("leka",),
        ("gen", "pl"): ("laika",),
        ("loc", "sg"): ("un-leki",),
        ("loc", "pl"): ("un-laiki",),
        ("all", "sg"): ("a-lek",),
        ("all", "pl"): ("a-laik", "a-lek"),
        ("abl", "sg"): ("is-leka",),
        ("abl", "pl"): ("is-laika",),
    },
    "lishi": {
        ("nom", "sg"): ("lishi",),
        ("nom", "pl"): ("liishi",),
        ("acc", "sg"): ("lish",),
        ("acc", "pl"): ("liish",),
        ("gen", "sg"): ("lisha",),
        ("gen", "pl"): ("liisha",),
        ("loc", "sg"): ("un-lishi",),
        ("loc", "pl"): ("un-liishi",),
        ("all", "sg"): ("a-lish",),
        ("all", "pl"): ("a-liish",),
        ("abl", "sg"): ("is-lisha",),
        ("abl", "pl"): ("is-liisha",),
    },
    "zami": {
        ("nom", "sg"): ("zami",),
        ("nom", "pl"): ("zaami",),
        ("acc", "sg"): ("zam",),
        ("acc", "pl"): ("zaam",),
        ("gen", "sg"): ("zama",),
        ("gen", "pl"): ("zaama",),
        ("loc", "sg"): ("un-zami",),
        ("loc", "pl"): ("un-zaami",),
        ("all", "sg"): ("a-zam",),
        ("all", "pl"): ("a-zaam",),
        ("abl", "sg"): ("iz-zama",),
        ("abl", "pl"): ("iz-zaama",),
    },
    "kwadi": {
        ("nom", "sg"): ("kwadi",),
        ("nom", "pl"): ("kaudi",),
        ("acc", "sg"): ("kwad",),
        ("acc", "pl"): ("kod",),
        ("gen", "sg"): ("kwada",),
        ("gen", "pl"): ("kauda",),
        ("loc", "sg"): ("un-kwadi",),
        ("loc", "pl"): ("un-kaudi",),
        ("all", "sg"): ("a-kwad",),
        ("all", "pl"): ("a-kod",),
        ("abl", "sg"): ("is-kwada",),
        ("abl", "pl"): ("is-kauda",),
    },
    "ukri": {
        ("nom", "sg"): ("ukri",),
        ("nom", "pl"): ("ukairi",),
        ("acc", "sg"): ("ukir",),
        ("acc", "pl"): ("uker",),
        ("gen", "sg"): ("ukra",),
        ("gen", "pl"): ("ukaira",),
        ("loc", "sg"): ("nukri", "un-ukri"),
        ("loc", "pl"): ("nukairi", "un-ukairi"),
        ("all", "sg"): ("hukir", "a-ukir"),
        ("all", "pl"): ("huker", "a-uker"),
        ("abl", "sg"): ("sukra", "is-ukra"),
        ("abl", "pl"): ("sukaira", "is-ukaira"),
    },
    "lishik": {
        ("nom", "sg"): ("lishik",),
        ("nom", "pl"): ("liishik",),
        ("acc", "sg"): ("lishki",),
        ("acc", "pl"): ("lishka",),
        ("gen", "sg"): ("lishak",),
        ("gen", "pl"): ("liishak",),
        ("loc", "sg"): ("un-lishik",),
        ("loc", "pl"): ("un-liishik",),
        ("all", "sg"): ("a-lishki",),
        ("all", "pl"): ("a-lishka",),
        ("abl", "sg"): ("is-lishak",),
        ("abl", "pl"): ("is-liishak",),
    },
    "afidh": {
        ("nom", "sg"): ("afidh",),
        ("nom", "pl"): ("aafidh",),
        ("acc", "sg"): ("afthi",),
        ("acc", "pl"): ("aftha",),
        ("gen", "sg"): ("afadh",),
        ("gen", "pl"): ("aafadh",),
        ("loc", "sg"): ("nafidh",),
        ("loc", "pl"): ("naafidh",),
        ("all", "sg"): ("hafthi",),
        ("all", "pl"): ("haftha",),
        ("abl", "sg"): ("safadh",),
        ("abl", "pl"): ("saafadh",),
    },
    "reshim": {
        ("nom", "sg"): ("reshim",),
        ("nom", "pl"): ("riishim",),
        ("acc", "sg"): ("reshme",),
        ("acc", "pl"): ("reshma",),
        ("gen", "sg"): ("resham",),
        ("gen", "pl"): ("riisham",),
        ("loc", "sg"): ("un-reshim",),
        ("loc", "pl"): ("un-riishim",),
        ("all", "sg"): ("a-reshme",),
        ("all", "pl"): ("a-reshma",),
        ("abl", "sg"): ("is-resham",),
        ("abl", "pl"): ("is-riisham",),
    },
    "dumin": {
        ("nom", "sg"): ("dumin",),
        ("nom", "pl"): ("daumin",),
        ("acc", "sg"): ("dumnu",),
        ("acc", "pl"): ("domna",),
        ("gen", "sg"): ("duman",),
        ("gen", "pl"): ("dauman",),
        ("loc", "sg"): ("un-dumin",),
        ("loc", "pl"): ("un-daumin",),
        ("all", "sg"): ("a-dumnu",),
        ("all", "pl"): ("a-domna",),
        ("abl", "sg"): ("is-duman",),
        ("abl", "pl"): ("is-dauman",),
    },
    "zamit": {
        ("nom", "sg"): ("zamit",),
        ("nom", "pl"): ("zaamit",),
        ("acc", "sg"): ("zanta",),
        ("acc", "pl"): ("zaanta",),
        ("gen", "sg"): ("zamat",),
        ("gen", "pl"): ("zaamat",),
        ("loc", "sg"): ("un-zamit",),
        ("loc", "pl"): ("un-zaamit",),
        ("all", "sg"): ("a-zanta",),
        ("all", "pl"): ("a-zaanta",),
        ("abl", "sg"): ("iz-zamat",),
        ("abl", "pl"): ("iz-zaamat",),
    },
}

_ADDITIONAL_NOUN_FORMS: list[tuple[str, str, str, str]] = [
    ("shadvi", "acc", "sg", "shado"),
    ("fadil", "nom", "sg", "fadil"),
    ("fadil", "acc", "sg", "fadla"),
    ("chausij", "nom", "sg", "chausij"),
    ("chausij", "nom", "pl", "chaasij"),
    ("chausij", "acc", "sg", "choscho"),
    ("chausij", "acc", "pl", "chaascha"),
    ("kwadif", "nom", "pl", "kaudif"),
    ("kwadif", "acc", "pl", "kotfa"),
    ("leksit", "nom", "sg", "leksit"),
    ("leksit", "acc", "sg", "lekset"),
    ("leksit", "nom", "pl", "liksit"),
    ("leksit", "gen", "pl", "liikasat"),
]


def test_forward_and_round_trip_noun_matrices() -> None:
    for lemma, cells in _NOUN_PARADIGM_MATRICES.items():
        for (case, number), expected_surfaces in cells.items():
            generated = inflect_noun(lemma, case, number)
            for surf in expected_surfaces:
                assert surf in generated, (lemma, case, number, surf, generated)
                if case in {"nom", "acc", "gen"}:
                    hyps = deinflect_noun_stem(surf)
                else:
                    hyps = analyze_token(surf)
                assert any(
                    (h[0] if isinstance(h, tuple) else h.lemma) == lemma for h in hyps
                ), (lemma, surf, hyps)

    for lemma, case, number, surf in _ADDITIONAL_NOUN_FORMS:
        assert surf in inflect_noun(lemma, case, number), (lemma, surf)
        hyps = deinflect_noun_stem(surf)
        assert any(cand == lemma for cand, _, _ in hyps), (lemma, surf, hyps)


def test_live_wiki_lua_noun_fixtures_forward_and_reverse() -> None:
    for filename, target_lemma in (("leki.html", "leki"), ("zamit.html", "zamit")):
        entry = parse_entry_html(
            (WIKI_FIXTURES / filename).read_text(encoding="utf-8"),
            target_lemma.capitalize(),
            f"https://wiki.languageinvention.com/{target_lemma.capitalize()}",
        )
        noun_sec = next(sec for sec in entry.pos_sections if sec.pos == "Noun")
        assert len(noun_sec.paradigm_forms) == 12

        all_generated: set[str] = set()
        for case in ("nom", "acc", "gen", "loc", "all", "abl"):
            for number in ("sg", "pl"):
                all_generated.update(inflect_noun(target_lemma, case, number))

        for form in noun_sec.paradigm_forms:
            assert form.normalized in all_generated, (filename, form)
            hyps = analyze_token(form.normalized)
            assert any(h.lemma == target_lemma and h.pos == "Noun" for h in hyps), (
                filename,
                form,
                hyps,
            )


# ---------------------------------------------------------------------------
# Gold-Standard End-to-End Analyzer, Homography & Other POS Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("surface", "gloss_hint", "expected_lemma", "expected_pos", "expected_mod"),
    [
        ("jaraagaha", "he-speaks", "jaraga", "Verb", "g"),
        ("hajaagaha", "he-learns", "hajaga", "Verb", "g"),
        ("hajaga", "to-learn", "hajaga", "Verb", "g"),
        ("kala", "of-mother", "kali", "Noun", None),
        ("kaalik", "their-mothers", "kali", "Noun", None),
        ("kalidh", "Reverend-Mother", "kalidh", "Noun", "dh"),
        ("kalagash", "your-grandmother", "kalig", "Noun", "g"),
        ("kalhaha", "his-heritage", "kalih", "Noun", "h"),
    ],
)
def test_gold_standard_morphology_checkpoints(
    surface: str,
    gloss_hint: str,
    expected_lemma: str,
    expected_pos: str,
    expected_mod: str | None,
) -> None:
    hyps = analyze_token(surface, gloss_hint=gloss_hint)
    assert hyps, f"No hypotheses produced for {surface}"
    top = hyps[0]
    assert top.lemma == expected_lemma
    assert top.pos == expected_pos
    assert top.round_trip_verified is True
    if expected_mod is not None:
        assert any(g.modifier == expected_mod for g in top.root_modifier_guesses)


def test_homography_subordinator_and_other_pos_disambiguation() -> None:
    # Homograph 1: zama (Verb INF vs Noun GEN.SG of zami)
    zama_verb = analyze_token("zama", gloss_hint="to-fight", clause_pos=0)
    assert zama_verb[0].lemma == "zama" and zama_verb[0].pos == "Verb"
    zama_noun = analyze_token("zama", gloss_hint="of-fist")
    assert zama_noun[0].lemma == "zami" and zama_noun[0].pos == "Noun"

    # Homograph 2: vashtha (Noun vaashidh vs Verb vaashadha)
    vashtha_neutral = analyze_token("vashtha")
    assert any(h.lemma == "vaashidh" and h.pos == "Noun" for h in vashtha_neutral)
    assert any(h.lemma == "vaashadha" and h.pos == "Verb" for h in vashtha_neutral)
    assert analyze_token("vashtha", gloss_hint="to-destroy", clause_pos=0)[0].pos == "Verb"

    # Subordinator sish triggers INF.PFV boost
    isthaha_hyps = analyze_token("isthaha", preceding_token="sish")
    assert isthaha_hyps[0].pos == "Verb"
    assert "STD.PFV.INF" in isthaha_hyps[0].morph_tags
    assert any(
        h.lemma == "isadha" and h.pos == "Verb" and "STD.PFV.INF" in h.morph_tags
        for h in isthaha_hyps
    )

    # Other POS: -ii adjectives/adverbs, -aiz augmentatives, prepositions, particles
    assert analyze_token("ezlii", gloss_hint="holy")[0].pos == "Adjective"
    assert analyze_token("fashii", gloss_hint="silently")[0].pos == "Adverb"
    assert analyze_token("ludhaiz", gloss_hint="very young")[0].pos == "Adjective"
    assert analyze_token("sanii", gloss_hint="by-me")[0].lemma == "sa"
    assert analyze_token("sanii", gloss_hint="by-me")[0].pos == "Preposition"
    assert analyze_token("ruyi")[0].lemma == "ru"
    assert analyze_token("ruyi")[0].pos == "Preposition"
    assert analyze_token("sish")[0].pos == "Particle"

    # verify_round_trip directly
    assert verify_round_trip("shuna", "Verb", ["PASS.PFV.3SG"], "shunnasha") is True
    assert verify_round_trip("zamit", "Noun", ["ABL.PL"], "iz-zaamat") is True
    assert verify_round_trip("shuna", "Verb", ["STD.PFV.IMP"], "shunna") is False


def test_live_triage_morphology_regressions() -> None:
    # Short-vowel syncopated verbs rank ahead of vowel-restored/long-vowel homographs
    sahthimi_hyps = analyze_token("sahthimi", gloss_hint="We-have-done", clause_pos=0)
    assert sahthimi_hyps[0].lemma == "sahatha"
    assert sahthimi_hyps[0].pos == "Verb"

    qith_hyps = analyze_token("qithlas'ha", gloss_hint="It-was-written", clause_pos=0)
    assert qith_hyps[0].lemma == "qithala"
    assert qith_hyps[0].pos == "Verb"

    marza_hyps = analyze_token("marza", gloss_hint="Listen", clause_pos=0)
    assert marza_hyps[0].lemma == "maraza"
    assert marza_hyps[0].pos == "Verb"

    # 5-phoneme V-initial stems like eddem do not over-collapse into illegal *eddmi
    eddemash_hyps = analyze_token("eddemash", gloss_hint="life-your", clause_pos=1)
    assert all(h.lemma != "eddmi" for h in eddemash_hyps)
    assert eddemash_hyps[0].lemma == "eddemi"
    assert eddemash_hyps[0].pos == "Noun"

    eddemii_hyps = analyze_token("eddemii", gloss_hint="my-life", clause_pos=2)
    assert all(h.lemma != "eddmi" for h in eddemii_hyps)
    assert eddemii_hyps[0].lemma == "eddemi"
    assert eddemii_hyps[0].pos == "Noun"

    # 4-phoneme V-initial epenthesis (ukir/uker -> ukri) still works
    assert any(h.lemma == "ukri" and h.pos == "Noun" for h in analyze_token("ukir"))
    assert any(h.lemma == "ukri" and h.pos == "Noun" for h in analyze_token("uker"))

    # Verbal clauses with "it-occurred" do not boost Noun POSS:3SG over Verb
    vannaha_hyps = analyze_token("vannaha", gloss_hint="it-occurred", clause_pos=5)
    assert vannaha_hyps[0].pos == "Verb"
    assert vannaha_hyps[0].lemma in {"vana", "vannaha"}

    # Inflected -ii adjectives round-trip verify and rank as Adjective
    assert verify_round_trip("omii", "Adjective", ["ADJ.SUP.ACC"], "omaiza") is True
    assert verify_round_trip("birsii", "Adjective", ["ADJ.GEN"], "birsiiya") is True
    assert verify_round_trip("vahii", "Adjective", ["ADJ.SUP.ACC"], "vaahaiza") is True
    assert verify_round_trip("hi", "Conjunction", ["CONJ"], "hi") is True

    omaiza_hyps = analyze_token("omaiza", gloss_hint="too-much", clause_pos=1)
    assert omaiza_hyps[0].lemma == "omii"
    assert omaiza_hyps[0].pos == "Adjective"

    birsiiya_hyps = analyze_token("birsiiya", gloss_hint="own", clause_pos=3)
    assert birsiiya_hyps[0].lemma == "birsii"
    assert birsiiya_hyps[0].pos == "Adjective"

    vaahaiza_hyps = analyze_token("vaahaiza", gloss_hint="biggest", clause_pos=0)
    assert vaahaiza_hyps[0].pos == "Adjective"
    assert any(h.lemma == "vahii" and h.pos == "Adjective" for h in vaahaiza_hyps)

    hi_hyps = analyze_token("hi", gloss_hint="and", clause_pos=2)
    assert hi_hyps[0].lemma == "hi"
    assert hi_hyps[0].pos == "Conjunction"
