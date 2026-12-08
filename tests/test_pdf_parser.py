"""Unit and integration tests for Milestone 2 PDF script parser and Chakobsa tokenizer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chakobsa_tools.config import ScriptsConfig, load_sources_config
from chakobsa_tools.models import ScriptCue
from chakobsa_tools.scripts import pdf_parser
from chakobsa_tools.scripts.pdf_parser import (
    ExtractedLine,
    parse_configured_scripts,
    parse_script_lines,
    parse_script_pdf,
    parse_script_text,
)
from chakobsa_tools.scripts.tokenizer import (
    build_corpus_index,
    normalize_key,
    orthographic_variants,
    tokenize_chakobsa,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "script_snippets"
DUNE1_PDF = REPO_ROOT / "docs" / "scripts" / "master_dune1_dialogue.pdf"
DUNE2_PDF = REPO_ROOT / "docs" / "scripts" / "master_dune2_dialogue.pdf"


def test_parse_script_text_edge_cases() -> None:
    snippet = (FIXTURES_DIR / "edge_cases.txt").read_text(encoding="utf-8")
    exclusions = load_sources_config().scripts.exclusions

    cues, stats = parse_script_text(snippet, script_id="edge", exclusions=exclusions)

    assert stats.total_blocks == 14
    assert stats.retained_cues == 8
    assert stats.cues_missing_phonetic == 0
    assert stats.cues_missing_literal == 0
    assert stats.excluded_by_reason == {
        "translation_exact:(Please see video.)": 1,
        "translation_exact:N/A": 2,
        "speaker:SARDAUKAR PRIEST": 1,
        "scene_speaker:VOICE COMMANDS:GROUP": 2,
    }

    cue_by_id = {cue.cue_id: cue for cue in cues}
    assert list(cue_by_id) == [
        "MFREMEN_DUNE_18",
        "DIDAHO_DUNE_8",
        "STILGAR_DUNE2_170",
        "CHANI_DUNE2_203",
        "PAUL_DUNE2_154A",
        "FREMEN1_DUNE_42",
        "FREMEN1_DUNE_45",
        "FREMEN3_DUNE_44",
    ]

    # Page-break split between audio and speaker + faux-bold header collapse
    mfre = cue_by_id["MFREMEN_DUNE_18"]
    assert mfre.scene_heading == "EXT. ROCKY BASIN - NIGHT"
    assert mfre.speaker == "MALE FREMEN"
    assert mfre.speaker_qualifier == "O.S."
    assert mfre.translation_lines == ["Kaah so is-reshma!"]
    assert mfre.literal_gloss == "They (are) not from-desert!"

    # Page-break split between TRANSLATION and PHONETIC
    didaho = cue_by_id["DIDAHO_DUNE_8"]
    assert didaho.scene_heading == "EXT. ARRAKEEN LANDING - TARMAC - DAY"
    assert didaho.phonetic_lines == ["JI-la hi-yak sa FAD-la."]
    assert didaho.literal_gloss == "Go with-them in peace."

    # Page-break split between PHONETIC and literal gloss
    stilgar = cue_by_id["STILGAR_DUNE2_170"]
    assert stilgar.phonetic_lines == ["dho-NAA-shash! LEF-thas-ha LE-dib! HO CHAU-sij."]
    assert (
        stilgar.literal_gloss
        == "You-blaspheme! Has-been-accomplished (the) prophecy! He (is) the-One."
    )

    # Revision stars, standalone *, wrapped hyphenated gloss
    chani = cue_by_id["CHANI_DUNE2_203"]
    assert chani.scene_heading == "EXT. STILGAR ASKING PAUL TO CROSS AN ERG"
    assert chani.literal_gloss == (
        "Not knows-how-he to-cross! Is-about-to Stilgar get-him-killed. "
        "To-prove-to-us what? (Expression)"
    )

    # Multi-file audio cue + wrapped Chakobsa hyphenation (a-\nSHIDHGIM.)
    paul = cue_by_id["PAUL_DUNE2_154A"]
    assert paul.audio_files == ["PAUL_DUNE2_154A.mp3", "FREMENARMY_DUNE2_155A.mp3"]
    assert paul.translation_lines == [
        "E Rudhi Dina, heshidhanii: ne Lisaan al-Gayib. Ruyi dimala ruk a-SHIDHGIM."
    ]
    assert paul.literal_gloss == (
        "O Hand of-God, witness-me: I (am) Lisan al-Gaib. I-will lead you to-Paradise."
    )

    # ADR VOICE COMMANDS: GROUP cues excluded, FREMEN 1 & FREMEN 3 retained
    fremen1_42 = cue_by_id["FREMEN1_DUNE_42"]
    assert fremen1_42.scene_heading == "VOICE COMMANDS"
    assert fremen1_42.speaker == "FREMEN 1"
    assert fremen1_42.translation_lines == ["Vii minaazashaho vejii ho Mahdi?"]

    fremen1_45 = cue_by_id["FREMEN1_DUNE_45"]
    assert fremen1_45.translation_lines[0].endswith("dimala.")

    fremen3_44 = cue_by_id["FREMEN3_DUNE_44"]
    assert fremen3_44.literal_gloss.endswith("do you-believe?")

    # Verify zero leaked boilerplate or revision stars
    for cue in cues:
        combined = " ".join(
            [
                cue.scene_heading,
                cue.speaker,
                cue.english_line,
                *cue.translation_lines,
                *cue.phonetic_lines,
                cue.literal_gloss,
            ]
        )
        assert "*" not in combined
        assert "CONTINUED" not in combined
        assert "Language Translations" not in combined
        assert "KEY:" not in combined


def test_parse_script_lines_with_font_metadata() -> None:
    raw_items = json.loads((FIXTURES_DIR / "font_metadata_lines.json").read_text(encoding="utf-8"))
    lines = [ExtractedLine(**item) for item in raw_items]

    cues, stats = parse_script_lines(lines, script_id="dune2_meta")
    assert stats.total_blocks == 2
    assert stats.retained_cues == 2
    assert stats.cues_missing_phonetic == 0
    assert stats.cues_missing_literal == 0

    first, second = cues
    assert first.cue_id == "JESSICA_DUNE2_59"
    assert first.scene_heading == "INT. SIETCH TABR - JESSICA’S YALI"
    assert first.speaker == "JESSICA"
    assert first.speaker_qualifier == "CONT'D"
    assert first.phonetic_lines == ["E KWI-sats HA-de-rach, HESH-shyu-ma-ho GIF!"]
    assert first.literal_gloss == "O Kwisatz Haderach, show-us-it (the) way!"

    # ALTERNATE PRONUNCIATION does not clobber scene_heading; curly apostrophe normalizes
    assert second.cue_id == "JESSICA_DUNE2_59A"
    assert second.scene_heading == "INT. SIETCH TABR - JESSICA’S YALI"
    assert second.speaker == "JESSICA"
    assert second.speaker_qualifier == "CONT'D"
    assert second.translation_lines == ["E Kwisats Haderak, hesshyumaho gif!"]


def test_parse_script_pdf_disk_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache_dir = tmp_path / "script_cache"
    cues_first, stats_first = parse_script_pdf(
        DUNE1_PDF,
        script_id="dune1",
        cache_dir=cache_dir,
        use_cache=True,
    )
    cache_files = list(cache_dir.glob("dune1_*.json"))
    assert len(cache_files) == 1
    assert stats_first.retained_cues == 24

    def _fail_extract(_path: Path | str) -> list[ExtractedLine]:
        raise AssertionError("extract_pdf_lines should not be called on a cache hit")

    monkeypatch.setattr(pdf_parser, "extract_pdf_lines", _fail_extract)
    cues_cached, stats_cached = parse_script_pdf(
        DUNE1_PDF,
        script_id="dune1",
        cache_dir=cache_dir,
        use_cache=True,
    )
    assert cues_cached == cues_first
    assert stats_cached == stats_first

    # refresh_cache=True bypasses the cached file and calls extract_pdf_lines again
    called = False

    def _fake_extract(_path: Path | str) -> list[ExtractedLine]:
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(pdf_parser, "extract_pdf_lines", _fake_extract)
    cues_refreshed, stats_refreshed = parse_script_pdf(
        DUNE1_PDF,
        script_id="dune1",
        cache_dir=cache_dir,
        use_cache=True,
        refresh_cache=True,
    )
    assert called is True
    assert cues_refreshed == []
    assert stats_refreshed.retained_cues == 0


def test_tokenizer_apostrophes_hyphens_and_punctuation() -> None:
    assert normalize_key("H’is-nata") == "h'is-nata"

    toks1 = tokenize_chakobsa("lis'hi h’is-nata haraadhas'ha")
    assert [(t.surface, t.normalized) for t in toks1] == [
        ("lis'hi", "lis'hi"),
        ("h'is-nata", "h'is-nata"),
        ("haraadhas'ha", "haraadhas'ha"),
    ]

    toks2 = tokenize_chakobsa("a-reshme, uzzulluth-ho! jaraamas-ha? Nich-nich! Hann... Ru-che?")
    assert [t.normalized for t in toks2] == [
        "a-reshme",
        "uzzulluth-ho",
        "jaraamas-ha",
        "nich-nich",
        "hann",
        "ru-che",
    ]
    assert [(t.clause_index, t.position_in_clause) for t in toks2] == [
        (0, 0),
        (1, 0),
        (2, 0),
        (3, 0),
        (4, 0),
        (5, 0),
    ]

    # Inline em/double dashes and ellipses with no surrounding spaces must split cleanly
    toks3 = tokenize_chakobsa(
        "Ruqaazash vadzih--kalagash--uzzulthabit is-nata...ho “Ru Kala dhika ekker a-Kwad”!"
    )
    assert [t.normalized for t in toks3] == [
        "ruqaazash",
        "vadzih",
        "kalagash",
        "uzzulthabit",
        "is-nata",
        "ho",
        "ru",
        "kala",
        "dhika",
        "ekker",
        "a-kwad",
    ]


def test_orthographic_variants_and_corpus_index() -> None:
    assert orthographic_variants("haraadhas'ha") == ["haraadhas-ha", "haraadhasha"]
    assert orthographic_variants("haraadhas-ha") == [
        "haraadhas'ha",
        "haraadhasha",
        "haraadhasha",
    ][:2]
    assert orthographic_variants("haraadhasha") == ["haraadhas'ha", "haraadhas-ha"]
    assert orthographic_variants("sa-garga") == ["sagarga"]

    # Word-initial `sh` digraph must never be split into `s'h`
    assert "s'hunaasha" not in orthographic_variants("shunaasha")
    assert "shunaas'ha" in orthographic_variants("shunaasha")
    # Non-passive `lishi` (no `sha`) must not generate `lis'hi`
    assert orthographic_variants("lishi") == []

    cue_a = ScriptCue(
        cue_id="CUE_A",
        script_id="test",
        scene_heading="DESERT",
        translation_lines=["Haraadhas-ha sa-garga."],
    )
    cue_b = ScriptCue(
        cue_id="CUE_B",
        script_id="test",
        scene_heading="DESERT",
        translation_lines=["Haraadhas'ha sagarga."],
    )
    idx_a = build_corpus_index([cue_a])
    assert idx_a.has_exact("haraadhas-ha") is True
    assert idx_a.has_exact("haraadhas'ha") is False
    assert [occ.cue.cue_id for occ in idx_a.lookup("haraadhas'ha")] == ["CUE_A"]
    assert [occ.cue.cue_id for occ in idx_a.lookup("haraadhasha")] == ["CUE_A"]
    assert [occ.cue.cue_id for occ in idx_a.lookup("sagarga")] == ["CUE_A"]
    assert idx_a.lookup("haraadhas'ha", include_variants=False) == []

    # Exact primary match always wins over secondary variants
    idx_both = build_corpus_index([cue_a, cue_b])
    assert [occ.cue.cue_id for occ in idx_both.lookup("haraadhas'ha")] == ["CUE_B"]
    assert [occ.cue.cue_id for occ in idx_both.lookup("sa-garga")] == ["CUE_A"]
    assert [occ.cue.cue_id for occ in idx_both.lookup("sagarga")] == ["CUE_B"]

    # Context metadata
    occ_garga = idx_a.lookup("sa-garga")[0]
    assert occ_garga.preceding_token == "haraadhas-ha"
    assert occ_garga.following_token is None


def test_real_pdfs_integration_dune1_and_dune2(tmp_path: Path) -> None:
    src_cfg = load_sources_config()
    scripts_cfg = ScriptsConfig(
        cache_dir=str(tmp_path / "scripts_cache"),
        files=src_cfg.scripts.files,
        exclusions=src_cfg.scripts.exclusions,
    )

    all_cues, all_stats = parse_configured_scripts(
        scripts_cfg,
        base_dir=REPO_ROOT,
        use_cache=True,
    )
    stats_by_id = {st.script_id: st for st in all_stats}

    dune1_stats = stats_by_id["dune1"]
    assert dune1_stats.total_blocks == 47
    assert dune1_stats.retained_cues == 24
    assert dune1_stats.cues_missing_phonetic == 0
    assert dune1_stats.cues_missing_literal == 0
    assert dune1_stats.total_blocks == (
        dune1_stats.retained_cues + sum(dune1_stats.excluded_by_reason.values())
    )

    dune2_stats = stats_by_id["dune2"]
    assert dune2_stats.total_blocks == 167
    assert dune2_stats.retained_cues == 155
    assert dune2_stats.cues_missing_phonetic == 0
    assert dune2_stats.cues_missing_literal == 0
    assert dune2_stats.total_blocks == (
        dune2_stats.retained_cues + sum(dune2_stats.excluded_by_reason.values())
    )

    corpus = build_corpus_index(all_cues)
    assert corpus.total_tokens == dune1_stats.total_tokens + dune2_stats.total_tokens

    # Zero leaked boilerplate, excluded languages, or revision stars across every field
    cue_ids = {cue.cue_id for cue in all_cues}
    for cue in all_cues:
        assert cue.english_line
        assert cue.translation_lines
        assert cue.phonetic_lines
        assert cue.literal_gloss
        assert cue.translation_lines != ["(Please see video.)"]
        assert cue.translation_lines != ["N/A"]
        assert cue.speaker.upper() != "SARDAUKAR PRIEST"
        assert "SALUSA SECUNDUS" not in cue.scene_heading.upper()
        if "VOICE COMMANDS" in cue.scene_heading.upper():
            assert cue.speaker.upper() != "GROUP"
        for field_text in (
            cue.scene_heading,
            cue.speaker,
            cue.english_line,
            *cue.translation_lines,
            *cue.phonetic_lines,
            cue.literal_gloss,
        ):
            assert "*" not in field_text
            assert "CONTINUED:" not in field_text
            assert "(CONTINUED)" not in field_text

    # Excluded tokens must not appear in corpus
    for forbidden in ("ts'om", "khura", "chiveldhanii"):
        assert corpus.lookup(forbidden) == []
    for dropped_group_id in ("GROUP_DUNE_27", "GROUP_DUNE_35", "GROUP_DUNE_41"):
        assert dropped_group_id not in cue_ids

    # Retained Dune 1 FREMEN ADR cues & POSTPRODUCTION GROUP cues must be present
    for retained_id in ("GROUP_DUNE_22", "FREMEN1_DUNE_42", "FREMEN1_DUNE_45", "FREMEN2_DUNE_46"):
        assert retained_id in cue_ids
    for dune1_token in ("minaazashaho", "shiidhiz", "h'is-nata"):
        occs = corpus.lookup(dune1_token, include_variants=False)
        assert occs, f"Expected Dune 1 token {dune1_token!r} to be indexed"
        assert any(occ.cue.script_id == "dune1" for occ in occs)

    # All gold-standard Dune 2 tokens indexed with non-empty fields
    gold_tokens = (
        "jaraagaha",
        "hajaagaha",
        "hajaga",
        "kala",
        "kaalik",
        "kalidh",
        "kalagash",
        "kalhaha",
    )
    for token in gold_tokens:
        occs = corpus.lookup(token, include_variants=False)
        assert occs, f"Expected gold-standard token {token!r} in Dune 2 corpus"
        for occ in occs:
            assert occ.cue.english_line
            assert occ.cue.phonetic_lines
            assert occ.cue.literal_gloss

    # Wrapped hyphenation & variant lookup checks on real PDFs
    assert "STILGAR_DUNE2_198" in {occ.cue.cue_id for occ in corpus.lookup("haraadhas'ha")}
    assert "STILGAR_DUNE2_198" in {occ.cue.cue_id for occ in corpus.lookup("haraadhasha")}
    assert "PAUL_DUNE2_146B" in {occ.cue.cue_id for occ in corpus.lookup("jaraamas'ha")}
    assert "FREMEN_DUNE_9" in {occ.cue.cue_id for occ in corpus.lookup("sagarga")}
    assert corpus.has_exact("qels-shoq")
    assert corpus.has_exact("un-noqchim")
    assert corpus.has_exact("a-shidhgim")
    chani_203 = next(cue for cue in all_cues if cue.cue_id == "CHANI_DUNE2_203")
    assert "To-prove-to-us what?" in chani_203.literal_gloss
