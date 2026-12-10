"""Offline unit tests for Milestone 5 literal-gloss aligner and gloss cleaner."""

from __future__ import annotations

from pathlib import Path

import pytest

from chakobsa_tools.models import AlignedGloss, ScriptCue
from chakobsa_tools.scripts.gloss_aligner import (
    aggregate_glosses,
    align_clause,
    align_cue,
    align_occurrence,
    build_known_gloss_map,
    clean_dictionary_gloss,
    strip_gloss_parentheticals,
    tokenize_literal_gloss,
)
from chakobsa_tools.scripts.pdf_parser import parse_configured_scripts
from chakobsa_tools.scripts.tokenizer import build_corpus_index
from chakobsa_tools.wiki.entry_parser import WikiParadigmIndex, parse_entry_html

WIKI_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "wiki_html"


def test_strip_parentheticals_and_tokenize_preserves_hyphens() -> None:
    raw = (
        "(It is) on-us to-reach to-Sietch Tabr. "
        "Zeyaashaha is-fading; of-strangers; knows-how-he; get-him-killed; "
        "Desert-mouse; (off Chani’s look) (Expression) (lit. water-drop) your-grandmother."
    )
    stripped = strip_gloss_parentheticals(raw)
    assert "(It is)" not in stripped
    assert "(off Chani's look)" not in stripped
    assert "(Expression)" not in stripped
    assert "(lit. water-drop)" not in stripped

    tokens = tokenize_literal_gloss(raw)
    for expected in (
        "on-us",
        "to-reach",
        "to-Sietch",
        "Tabr",
        "is-fading",
        "of-strangers",
        "knows-how-he",
        "get-him-killed",
        "Desert-mouse",
        "your-grandmother",
    ):
        assert expected in tokens


def test_align_clause_supports_1to1_1to2_2to1_and_anchors() -> None:
    # 1:1 with morphosyntactic + proper-name anchors
    aligned_1 = align_clause(
        ["Vizdhaha", "Jamsa", "o", "zanla", "vejii"],
        ["He-killed", "Jamis", "in", "fight", "fair"],
    )
    assert [g for g, _ in aligned_1] == ["He-killed", "Jamis", "in", "fight", "fair"]
    assert aligned_1[1][1] >= 0.9  # proper-name anchor Jamis <-> Jamsa

    # 1:2 step ("Hu zaihaash" <-> "If you drink")
    aligned_12 = align_clause(["Hu", "zaihaash"], ["If", "you", "drink"])
    assert aligned_12[0][0] == "If"
    assert aligned_12[1][0] == "you drink"

    # 2:1 step ("Is-kiftha chaiya anzagas-ha" <-> "How it-accomplished")
    aligned_21 = align_clause(
        ["Is-kiftha", "chaiya", "anzagaas-ha"],
        ["How", "it-accomplished"],
    )
    assert aligned_21[0][0] == "How"
    assert aligned_21[1][0] == "How"
    assert aligned_21[2][0] == "it-accomplished"

    # Known wiki gloss bonus disambiguation
    idx = WikiParadigmIndex()
    idx.add_entry(
        parse_entry_html(
            (WIKI_FIXTURES / "shuna.html").read_text(encoding="utf-8"),
            "Shuna",
            "https://wiki.languageinvention.com/Shuna",
        )
    )
    known = build_known_gloss_map(idx)
    assert "sleep" in known["shuna"]
    aligned_wiki = align_clause(
        ["shunaaha", "zih"],
        ["he-sleeps", "here"],
        known_glosses=known,
    )
    assert aligned_wiki[0][0] == "he-sleeps"
    assert aligned_wiki[0][1] > 0.85

    # Empty literal gloss & determinism
    cue_no_gloss = ScriptCue(
        cue_id="EMPTY_GLOSS",
        script_id="test",
        scene_heading="TEST",
        translation_lines=["Jaraagaha sa kyurhum."],
        literal_gloss="",
    )
    empty_res = align_cue(cue_no_gloss)
    assert all(g.aligned_literal_gloss == "" and g.confidence == 0.0 for g in empty_res)


def test_align_real_dune_cues_and_gold_standard_words() -> None:
    cues, _ = parse_configured_scripts(use_cache=True)
    corpus = build_corpus_index(cues)
    cue_cache: dict[str, dict[tuple[int, int], AlignedGloss]] = {}

    expected_alignments = {
        "jaraagaha": ("He-speaks", "Verb", "to speak"),
        "hajaagaha": ("He-is-learning", "Verb", "to learn"),
        "hajaga": ("to-learn", "Verb", "to learn"),
        "kala": ("Mother", "Noun", "mother"),
        "kaalik": ("mothers-your", "Noun", "mother"),
        "kalidh": ("Reverend-Mother", "Noun", "Reverend Mother"),
        "kalagash": ("to-your-grandmother", "Noun", "grandmother"),
        "kalhaha": ("her-heritage", "Noun", "heritage"),
    }

    for token, (exp_span, pos, exp_clean) in expected_alignments.items():
        occs = corpus.lookup(token)
        assert occs, f"Missing {token} in real Dune scripts"
        aligned = [align_occurrence(occ, cue_cache=cue_cache) for occ in occs]
        assert any(a.aligned_literal_gloss == exp_span for a in aligned), (token, aligned)
        meaning, mean_conf = aggregate_glosses(aligned, pos)
        assert meaning == exp_clean
        assert mean_conf >= 0.70

    # Multi-clause cue STILGAR_DUNE_7A ("is-fading", "of-strangers", "to-Sietch")
    stilgar_7a = next(c for c in cues if c.cue_id == "STILGAR_DUNE_7A")
    aligned_7a = align_cue(stilgar_7a)
    by_tok = {g.surface_token.lower(): g.aligned_literal_gloss for g in aligned_7a}
    assert by_tok["zeyaashaha"] == "Is-fading"
    assert by_tok["liikasat"] == "of-strangers"
    assert by_tok["a-sich"] == "to-Sietch"
    assert by_tok["tabra"] == "Tabr"


@pytest.mark.parametrize(
    ("aligned_span", "pos", "expected"),
    [
        ("He-speaks", "Verb", "to speak"),
        ("He-is-learning", "Verb", "to learn"),
        ("to-learn", "Verb", "to learn"),
        ("It-appears-to-me", "Verb", "to appear"),
        ("I-am-ready", "Verb", "to be ready"),
        ("You-have-waited-for-which", "Verb", "to wait for"),
        ("He-killed", "Verb", "to kill"),
        ("Is-fading", "Verb", "to fade"),
        ("Mother", "Noun", "mother"),
        ("mothers-your", "Noun", "mother"),
        ("Reverend-Mother", "Noun", "Reverend Mother"),
        ("to-your-grandmother", "Noun", "grandmother"),
        ("her-heritage", "Noun", "heritage"),
        ("of-strangers", "Noun", "stranger"),
        ("in-hands-his", "Noun", "hand"),
        ("Silently", "Adverb", "silently"),
        ("is-young", "Adjective", "young"),
    ],
)
def test_clean_dictionary_gloss(aligned_span: str, pos: str, expected: str) -> None:
    assert clean_dictionary_gloss(aligned_span, pos) == expected


def test_aggregate_glosses_weights_by_confidence_and_count() -> None:
    glosses = [
        AlignedGloss(
            surface_token="hajaga",
            aligned_literal_gloss="to-learn",
            cleaned_meaning="to learn",
            confidence=0.80,
            cue_id="C1",
        ),
        AlignedGloss(
            surface_token="hajaagaha",
            aligned_literal_gloss="He-is-learning",
            cleaned_meaning="to learn",
            confidence=0.83,
            cue_id="C2",
        ),
        AlignedGloss(
            surface_token="hajaga",
            aligned_literal_gloss="to-study",
            cleaned_meaning="to study",
            confidence=0.90,
            cue_id="C3",
        ),
    ]
    meaning, mean_conf = aggregate_glosses(glosses, "Verb")
    assert meaning == "to learn"
    assert mean_conf == pytest.approx(0.815)


def test_stilgar_dune2_138_al_gayib_anchor_and_huratha_gloss() -> None:
    cue = ScriptCue(
        cue_id="STILGAR_DUNE2_138",
        script_id="dune2",
        scene_heading="SIETCH TABR",
        speaker="STILGAR",
        translation_lines=[
            "Ru vaija ho Chausij. Ru Lisaan al-Gayib huratha a-chem jillaha so redhi a-bit."
        ],
        phonetic_lines=["..."],
        literal_gloss=(
            "Because he (is) the-One. "
            "Should Lisan al-Gaib find-his-way to-where has-gone no man to-there."
        ),
        english_line="Because he's the One.",
    )
    known_glosses = {
        "ru": {"benefactive", "should", "will"},
        "ho": {"he", "it"},
        "chausij": {"chosen", "one"},
        "jillaha": {"go", "move"},
        "so": {"no", "not"},
        "redhi": {"man"},
    }
    aligned = align_cue(cue, known_glosses=known_glosses)
    by_surface = {a.surface_token: a for a in aligned}
    assert by_surface["al-Gayib"].aligned_literal_gloss == "al-Gaib"
    assert by_surface["huratha"].aligned_literal_gloss == "find-his-way"
    assert clean_dictionary_gloss(by_surface["huratha"].aligned_literal_gloss, "Verb") == (
        "to find his way"
    )
