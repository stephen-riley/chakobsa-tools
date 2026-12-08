"""Tests for Milestone 1 configuration loaders, grammar_rules.json, and domain models."""

from __future__ import annotations

from pathlib import Path

import pytest

from chakobsa_tools.config import (
    IgnoreWordsConfig,
    SourcesConfig,
    load_grammar_rules,
    load_ignore_words,
    load_sources_config,
)
from chakobsa_tools.models import (
    AlignedGloss,
    AttestationRecord,
    AuditRunStats,
    ClassificationStatus,
    DialogueLink,
    DialogueScrapeResult,
    MorphHypothesis,
    PeeledCandidate,
    PunchListEntry,
    RootModifierGuess,
    ScriptCue,
    ScriptParseStats,
    SurfaceOccurrence,
    WikiEntry,
    WikiParadigmForm,
    WikiPosSection,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_load_sources_config() -> None:
    cfg = load_sources_config()
    assert isinstance(cfg, SourcesConfig)

    assert cfg.wiki.base_url == "https://wiki.languageinvention.com"
    assert cfg.wiki.dialogue_urls == ("https://wiki.languageinvention.com/Dune:_Part_Two_dialogue",)
    assert cfg.wiki.requests_per_second == 3.0
    assert cfg.wiki.max_retries == 3
    assert cfg.wiki.cache_dir == ".cache/wiki"
    assert cfg.wiki.cache_ttl_hours == 168
    assert cfg.wiki.form_of_max_depth == 2

    assert cfg.scripts.cache_dir == ".cache/scripts"
    assert [(f.id, f.path) for f in cfg.scripts.files] == [
        ("dune1", "docs/scripts/master_dune1_dialogue.pdf"),
        ("dune2", "docs/scripts/master_dune2_dialogue.pdf"),
    ]
    for script_file in cfg.scripts.files:
        assert (REPO_ROOT / script_file.path).is_file()

    assert cfg.scripts.exclusions.translation_exact == ("(Please see video.)", "N/A")
    assert cfg.scripts.exclusions.speakers == ("SARDAUKAR PRIEST",)
    assert cfg.scripts.exclusions.scene_substrings == ("SALUSA SECUNDUS",)
    assert len(cfg.scripts.exclusions.scene_speaker_rules) == 1
    rule = cfg.scripts.exclusions.scene_speaker_rules[0]
    assert rule.scene_substring == "VOICE COMMANDS"
    assert rule.speaker == "GROUP"


def test_load_ignore_words() -> None:
    cfg = load_ignore_words()
    assert isinstance(cfg, IgnoreWordsConfig)

    expected_proper = {
        "paul",
        "atreidis",
        "stilgar",
        "jamis",
        "liiyet",
        "chani",
        "tabr",
        "jeske",
        "sardaakra",
        "usla",
        "arrakis",
        "ramallo",
        "shishakli",
        "feyd",
        "rabban",
        "duncan",
        "kynes",
        "mapes",
        "harkonnen",
    }
    expected_loanwords = {
        "lisan",
        "lisaan",
        "al",
        "gaib",
        "gayib",
        "ghaib",
        "mahdi",
        "mahda",
        "mwad",
        "mwaddib",
        "dib",
        "shai",
        "huluud",
        "shaya",
        "sayyadina",
        "kwisats",
        "khaderach",
        "sihaya",
        "fedaikin",
        "sietch",
        "sich",
        "saich",
    }
    expected_non_lexical = {"he", "hann"}
    expected_phrases = {
        "sich tabr",
        "lisaan al-gayib",
        "lisan al gaib",
        "paul atreidis",
        "shai huluud",
        "mwad dib",
    }

    assert expected_proper.issubset(cfg.proper_nouns)
    assert expected_loanwords.issubset(cfg.loanwords)
    assert expected_non_lexical.issubset(cfg.non_lexical)
    assert expected_phrases.issubset(cfg.phrases)

    for group in (cfg.proper_nouns, cfg.loanwords, cfg.non_lexical, cfg.phrases):
        assert all(item == item.lower() for item in group)

    assert cfg.category_for("Stilgar") == "proper_nouns"
    assert cfg.category_for("LISAAN") == "loanwords"
    assert cfg.category_for("Hann") == "non_lexical"
    assert cfg.category_for("Sich Tabr") == "phrases"
    assert cfg.category_for("jaraagaha") is None
    assert cfg.is_ignored("Paul") is True
    assert cfg.is_ignored("jaraagaha") is False
    assert "paul" in cfg.all_single_words


def test_grammar_rules_phonology_and_root_modifiers() -> None:
    rules = load_grammar_rules()
    assert rules.version == "1.0.0"
    assert len(rules.sources) >= 5

    phon = rules.phonology
    assert len(phon.single_consonants) == 20
    assert "'" in phon.single_consonants
    assert phon.digraphs == ("ch", "dh", "gh", "kh", "sh", "th", "zh", "kw")
    assert phon.digraph_gemination == {
        "ch": "cch",
        "dh": "ddh",
        "gh": "ggh",
        "kh": "kkh",
        "sh": "ssh",
        "th": "tth",
        "zh": "zzh",
    }
    assert "kw" not in phon.digraph_gemination
    assert phon.short_vowels == ("a", "e", "i", "o", "u")
    assert set(phon.long_vowels) >= {"aa", "ii", "uu"}
    assert set(phon.diphthongs) >= {"ai", "au", "ei", "oi"}

    assert len(phon.voicing_pairs) == 8
    assert {(p.voiceless, p.voiced) for p in phon.voicing_pairs} == {
        ("p", "b"),
        ("t", "d"),
        ("k", "g"),
        ("f", "v"),
        ("th", "dh"),
        ("s", "z"),
        ("sh", "zh"),
        ("ch", "j"),
    }

    assert set(phon.place_assimilation) == {
        "locative_labial",
        "nasal_coronal",
        "ablative_voiced",
        "ablative_postalveolar",
    }
    for sonorant in ("l", "r", "m", "n"):
        assert sonorant not in phon.place_assimilation["ablative_voiced"].before

    assert set(phon.plural_ablaut) == {"a", "e", "i", "o", "u", "wa"}
    assert phon.passive_3sg_variants == ("s'h", "s-h", "sh")

    expected_modifiers = {
        "b",
        "ch",
        "dh",
        "f",
        "g",
        "h",
        "j",
        "k",
        "l",
        "m",
        "n",
        "r",
        "s",
        "sh",
        "t",
        "th",
        "y",
        "z",
    }
    assert set(rules.root_modifiers) == expected_modifiers
    assert len(rules.root_modifiers) == 18
    for mod_key, mod in rules.root_modifiers.items():
        assert mod.modifier == mod_key
        assert mod.category
        assert len(mod.gloss_hints) >= 1
        assert len(mod.examples) >= 1


def test_grammar_rules_pronouns_and_nouns() -> None:
    rules = load_grammar_rules()
    pron = rules.pronouns_and_clitics

    expected_persons = ("1sg", "2sg", "3sg", "1pl", "2_3pl", "rel_sg", "rel_pl")
    assert pron.persons == expected_persons
    assert len(pron.proclitics) == 5
    assert {p.canonical for p in pron.proclitics} == {"un-", "a-", "is-", "sa-", "h'-"}
    assert set(pron.preposition_stems) == {"ru", "o", "sa", "hiy", "un"}

    for person in expected_persons:
        assert person in pron.independent
        assert len(pron.independent[person]) >= 1
        assert person in pron.dependent_possessive
        assert pron.dependent_possessive[person].post_v
        assert pron.dependent_possessive[person].post_c
        assert pron.non_final_object[person]
        assert pron.final_object[person]

    noun = rules.noun_inflection
    expected_cases = ("nom", "acc", "gen", "loc", "all", "abl")
    assert noun.cases == expected_cases
    assert noun.numbers == ("sg", "pl")
    assert set(noun.class1_unmodified["cases"]) == set(expected_cases)
    assert set(noun.class2_modified["cases"]) == set(expected_cases)
    for case_name in expected_cases:
        assert set(noun.class1_unmodified["cases"][case_name]) == {"sg", "pl"}
        assert set(noun.class2_modified["cases"][case_name]) == {"sg", "pl"}

    assert set(noun.class1_unmodified["special_rules"]) >= {
        "wa_stem",
        "v_initial",
        "glide_final_vi",
    }
    assert {item["suffix"] for item in noun.other_pos_suffixes} == {"-ii", "-aiz"}


def test_grammar_rules_verb_inflection_and_lua_variants() -> None:
    rules = load_grammar_rules()
    verb = rules.verb_inflection

    expected_voices = ("standard", "causative", "passive")
    expected_aspects = ("ipfv", "pfv")
    expected_slots = ("inf", "imp", "1sg", "2sg", "3sg", "1pl", "2_3pl", "rel_sg", "rel_pl")

    assert verb.voices == expected_voices
    assert verb.aspects == expected_aspects
    assert verb.slots == expected_slots

    for paradigm in (verb.unmodified, verb.modified):
        assert set(paradigm) == set(expected_voices)
        for voice in expected_voices:
            assert set(paradigm[voice]) == set(expected_aspects)
            for aspect in expected_aspects:
                slots = paradigm[voice][aspect]
                assert set(slots) == set(expected_slots)
                for slot in expected_slots:
                    if aspect == "pfv" and slot == "imp":
                        assert slots[slot] is None
                    else:
                        assert isinstance(slots[slot], str) and slots[slot]

    # Verify unmodified template expansion against shuna ("to sleep")
    shuna_ctx = {"base": "shu", "c2": "n", "c2c2": "nn"}
    assert verb.unmodified["standard"]["ipfv"]["inf"].format(**shuna_ctx) == "shuna"
    assert verb.unmodified["standard"]["pfv"]["3sg"].format(**shuna_ctx) == "shunnaha"
    assert verb.unmodified["causative"]["ipfv"]["inf"].format(**shuna_ctx) == "shunnu"
    assert verb.unmodified["passive"]["pfv"]["3sg"].format(**shuna_ctx) == "shunnas'ha"

    # Verify modified template expansion against nakala ("to measure")
    nakala_ctx = {"base": "na", "c2": "k", "c2c2": "kk", "m": "l"}
    assert verb.modified["standard"]["ipfv"]["inf"].format(**nakala_ctx) == "nakala"
    assert verb.modified["standard"]["ipfv"]["3sg"].format(**nakala_ctx) == "nakaalaha"
    assert verb.modified["standard"]["pfv"]["3sg"].format(**nakala_ctx) == "naklaha"
    assert verb.modified["causative"]["ipfv"]["inf"].format(**nakala_ctx) == "nakkul"
    assert verb.modified["passive"]["pfv"]["inf"].format(**nakala_ctx) == "naklas"

    # Verify all live-wiki Lua alternate templates
    alts = verb.alternate_templates
    assert alts["unmodified.standard.pfv.inf"][0].format(**shuna_ctx) == "shunnaha"
    assert alts["modified.standard.ipfv.imp"][0].format(**nakala_ctx) == "nakla"
    assert alts["modified.standard.pfv.inf"][0].format(**nakala_ctx) == "naklaha"
    assert alts["modified.standard.pfv.2sg"][0].format(**nakala_ctx) == "naklasha"
    assert alts["modified.standard.pfv.1pl"][0].format(**nakala_ctx) == "naklimi"
    assert alts["modified.standard.pfv.2_3pl"][0].format(**nakala_ctx) == "naklaka"
    assert alts["modified.causative.ipfv.inf"][0].format(**nakala_ctx) == "nakkuul"
    assert alts["modified.passive.ipfv.inf"][0].format(**nakala_ctx) == "nakalas"
    assert alts["modified.passive.pfv.inf"][0].format(**nakala_ctx) == "naklasa"


def test_models_and_classification_status() -> None:
    assert [s.value for s in ClassificationStatus] == [
        "MISSING_ROOT",
        "MISSING_DERIVED_LEMMA",
        "POS_COLLISION",
        "EXISTING_LEMMA_INFLECTION",
        "UNATTESTED_IN_SCRIPTS",
        "NEEDS_REVIEW",
    ]
    assert ClassificationStatus.MISSING_ROOT == "MISSING_ROOT"

    cue1 = ScriptCue(cue_id="STILGAR_DUNE2_19", script_id="dune2", scene_heading="SIETCH TABR")
    cue2 = ScriptCue(cue_id="STILGAR_DUNE2_20", script_id="dune2", scene_heading="DESERT")
    cue1.audio_files.append("STILGAR_DUNE2_19.mp3")
    assert cue2.audio_files == []

    occ = SurfaceOccurrence(surface="Jaraagaha", normalized="jaraagaha", cue=cue1)
    link = DialogueLink(
        target_title="Jaraagaha",
        display_text="jaraagaha",
        is_redlink=True,
        source_url="https://wiki.languageinvention.com/Dune:_Part_Two_dialogue",
        tokens=["jaraagaha"],
    )
    scrape = DialogueScrapeResult(
        source_url=link.source_url,
        red_links=[link],
        blue_links=[],
        seed_blue_titles=["Jara"],
    )
    pform = WikiParadigmForm(
        surface="jaraaha",
        normalized="jaraaha",
        lemma="jara",
        pos="Verb",
        grammatical_slot="3SG.IPFV",
    )
    pos_sec = WikiPosSection(pos="Verb", definitions=["to tell"], paradigm_forms=[pform])
    entry = WikiEntry(
        title="Jara",
        canonical_lemma="jara",
        source_url="https://wiki.languageinvention.com/Jara",
        status_code=200,
        exists_in_chakobsa=True,
        pos_sections=[pos_sec],
    )
    peeled = PeeledCandidate(stem="jaraagaha", tier=0)
    mod_guess = RootModifierGuess(
        modifier="g",
        category="Extensive",
        bare_root="jar",
        verb_root="jara",
        noun_root="jari",
    )
    hyp = MorphHypothesis(
        lemma="jaraga",
        pos="Verb",
        morph_tags=["3SG.IPFV"],
        peeled=peeled,
        round_trip_verified=True,
        score=0.95,
        root_modifier_guesses=[mod_guess],
    )
    gloss = AlignedGloss(
        surface_token="jaraagaha",
        aligned_literal_gloss="he-speaks",
        cleaned_meaning="to speak",
        confidence=0.9,
        cue_id=cue1.cue_id,
    )
    punch = PunchListEntry(
        entry_id="CHK-0001",
        status=ClassificationStatus.MISSING_DERIVED_LEMMA,
        lemma="*jaraga",
        is_reconstructed=True,
        pos="Verb",
        inferred_meaning="to speak",
        suspected_base_root="jara",
        root_modifier="g",
        base_root_on_wiki=True,
        confidence=pytest.approx(0.95).expected,
    )
    att = AttestationRecord(
        entry_id="CHK-0001",
        lemma="*jaraga",
        surface_token="Jaraagaha",
        redlink_source_url=link.source_url,
        script_id="dune2",
        scene=cue1.scene_heading,
        cue_id=cue1.cue_id,
        speaker="STILGAR",
    )
    sstats = ScriptParseStats(
        script_id="dune2",
        pdf_path="docs/scripts/master_dune2_dialogue.pdf",
        total_blocks=100,
        retained_cues=95,
    )
    rstats = AuditRunStats(total_red_links=1, unique_red_tokens=1, script_stats=[sstats])

    assert occ.normalized == "jaraagaha"
    assert scrape.seed_blue_titles == ["Jara"]
    assert entry.exists_in_chakobsa is True
    assert hyp.round_trip_verified is True
    assert gloss.cleaned_meaning == "to speak"
    assert punch.status == ClassificationStatus.MISSING_DERIVED_LEMMA
    assert att.entry_id == punch.entry_id
    assert rstats.script_stats[0].retained_cues == 95
