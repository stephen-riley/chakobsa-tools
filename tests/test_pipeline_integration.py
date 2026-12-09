"""100% offline end-to-end integration tests for Milestone 5 classification pipeline."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from pytest_httpx import HTTPXMock

from chakobsa_tools.models import ClassificationStatus, ScriptCue
from chakobsa_tools.pipeline import (
    STATUS_PRIORITY,
    inspect_token,
    run_audit,
)
from chakobsa_tools.scripts.pdf_parser import parse_configured_scripts
from chakobsa_tools.scripts.tokenizer import build_corpus_index
from chakobsa_tools.wiki import WikiClient

BASE_URL = "https://wiki.languageinvention.com"
WIKI_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "wiki_html"


def _read_fixture(name: str) -> str:
    return (WIKI_FIXTURES / name).read_text(encoding="utf-8")


def _wrap_chakobsa_page(body_html: str) -> str:
    return (
        '<html><body><div id="mw-content-text"><div class="mw-parser-output">'
        '<div class="mw-heading mw-heading2"><h2 id="Chakobsa">Chakobsa</h2></div>'
        f"{body_html}"
        "</div></div></body></html>"
    )


_JARA_HTML = _wrap_chakobsa_page(
    '<div class="mw-heading mw-heading3"><h3 id="Etymology">Etymology</h3></div>'
    "<p>From the root jar.</p>"
    '<div class="mw-heading mw-heading4"><h4 id="Verb">Verb</h4></div>'
    "<ol><li>to tell, to speak</li></ol>"
)

_EKKERI_HTML = _wrap_chakobsa_page(
    '<div class="mw-heading mw-heading4"><h4 id="Noun">Noun</h4></div>'
    "<ol><li>water</li></ol>"
    '<div class="mw-heading mw-heading5"><h5 id="Inflection">Inflection</h5></div>'
    '<table class="mw-collapsible">'
    '<tr><th colspan="3">Declension of ekkeri</th></tr>'
    "<tr><th></th><th>Singular</th><th>Plural</th></tr>"
    "<tr><td>Nominative</td><td>ekkeri</td><td>akkaari</td></tr>"
    "<tr><td>Genitive</td><td>ekkera</td><td>akkaara</td></tr>"
    "</table>"
)

# Synthetic existing Verb page discovered via Probe #1 for "zeyasha" / "zeyaashaha"
_ZEYASHA_HTML = _wrap_chakobsa_page(
    '<div class="mw-heading mw-heading4"><h4 id="Verb">Verb</h4></div>'
    "<ol><li>to fade</li></ol>"
    '<div class="mw-heading mw-heading5"><h5 id="Conjugation">Conjugation</h5></div>'
    '<table class="mw-collapsible">'
    '<tr><th colspan="4">Conjugation of zeyasha</th></tr>'
    "<tr><th>Slot</th><th>Standard</th><th>Causative</th><th>Passive</th></tr>"
    "<tr><td>3SG.IPFV</td><td>zeyaashaha</td><td>zeyyuushaha</td><td>zeyaashas'ha</td></tr>"
    "</table>"
)

# Synthetic POS collision page discovered via Probe #1: /Tammashi exists only as Noun,
# while script has "tammashabit" (Verb 2SG.IPFV + REL_SG "you-have-waited-for-which")
_TAMMASHA_NOUN_HTML = _wrap_chakobsa_page(
    '<div class="mw-heading mw-heading4"><h4 id="Noun">Noun</h4></div>'
    "<ol><li>a wait, patience</li></ol>"
)

_DIALOGUE_HTML = """
<div id="mw-content-text"><div class="mw-parser-output">
  <div class="sp-line sp-line-translation"><div class="sp-dialogue"><i>
    <a href="/Ekkera">ekkera</a>
    <a href="/Leki">leki</a>
    <a href="/Shuna">shuna</a>
    <a href="/Zama">zama</a>
    <a class="new" href="/index.php?title=Jaraagaha&action=edit&redlink=1">jaraagaha</a>
    <a class="new" href="/index.php?title=Hajaagaha&action=edit&redlink=1">hajaagaha</a>
    <a class="new" href="/index.php?title=Hajaga&action=edit&redlink=1">hajaga</a>
    <a class="new" href="/index.php?title=Kala&action=edit&redlink=1">kala</a>
    <a class="new" href="/index.php?title=Kaalik&action=edit&redlink=1">kaalik</a>
    <a class="new" href="/index.php?title=Kalidh&action=edit&redlink=1">kalidh</a>
    <a class="new" href="/index.php?title=Kalagash&action=edit&redlink=1">kalagash</a>
    <a class="new" href="/index.php?title=Kalhaha&action=edit&redlink=1">kalhaha</a>
    <a class="new" href="/index.php?title=Ekkerim&action=edit&redlink=1">ekkerim</a>
    <a class="new" href="/index.php?title=Zeyaashaha&action=edit&redlink=1">zeyaashaha</a>
    <a class="new" href="/index.php?title=Zama&action=edit&redlink=1">zama</a>
    <a class="new" href="/index.php?title=Lek&action=edit&redlink=1">lek</a>
    <a class="new" href="/index.php?title=Sahtha_reshme_noqadhakaa&action=edit&redlink=1">
      Sahtha reshme noqadhakaa
    </a>
    <a class="new" href="/index.php?title=Stilgar&action=edit&redlink=1">Stilgar</a>
    <a class="new" href="/index.php?title=Sich_Tabr&action=edit&redlink=1">Sich Tabr</a>
    <a class="new" href="/index.php?title=A-Sich&action=edit&redlink=1">a-Sich</a>
    <a class="new" href="/index.php?title=Tabra&action=edit&redlink=1">Tabra</a>
    <a class="new" href="/index.php?title=Mahdi&action=edit&redlink=1">Mahdi</a>
    <a class="new" href="/index.php?title=Hann&action=edit&redlink=1">Hann</a>
    <a class="new" href="/index.php?title=Qelzzor&action=edit&redlink=1">qelzzor</a>
    <a class="new" href="/index.php?title=Ru-che&action=edit&redlink=1">ru-che</a>
    <a class="new" href="/index.php?title=Bellaha&action=edit&redlink=1">bellaha</a>
  </i></div></div>
</div></div>
"""


def _register_wiki_routes(httpx_mock: HTTPXMock) -> None:
    pages: dict[str, tuple[int, str]] = {
        f"{BASE_URL}/Dune:_Part_Two_dialogue": (200, _DIALOGUE_HTML),
        f"{BASE_URL}/Ekkera": (200, _read_fixture("ekkera.html")),
        f"{BASE_URL}/Ekkeri": (200, _EKKERI_HTML),
        f"{BASE_URL}/Leki": (200, _read_fixture("leki.html")),
        f"{BASE_URL}/Shuna": (200, _read_fixture("shuna.html")),
        f"{BASE_URL}/Zama": (200, _read_fixture("zama.html")),
        f"{BASE_URL}/Jara": (200, _JARA_HTML),
        f"{BASE_URL}/Kali": (200, _read_fixture("kali.html")),  # HTTP 200, NO Chakobsa section
        f"{BASE_URL}/Zeyasha": (200, _ZEYASHA_HTML),
        f"{BASE_URL}/Tammasha": (200, _TAMMASHA_NOUN_HTML),
    }

    def _callback(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in pages:
            status, body = pages[url]
            return httpx.Response(status_code=status, text=body)
        return httpx.Response(status_code=404, text="Not Found")

    httpx_mock.add_callback(_callback, is_reusable=True, is_optional=True)


def test_end_to_end_pipeline_gold_standards_statuses_and_offline_replay(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    _register_wiki_routes(httpx_mock)

    cues, script_stats = parse_configured_scripts(use_cache=True)
    cache_dir = tmp_path / "wiki_cache"

    with WikiClient(cache_dir=cache_dir, requests_per_second=0) as client:
        entries, attestations, stats = run_audit(
            wiki_client=client,
            cues=cues,
            script_stats=script_stats,
        )

    by_lemma = {(e.lemma, e.pos): e for e in entries}

    # --- 1. Gold-Standard Checkpoints (docs/ARCHITECTURE.md §6) ---

    # Checkpoint 1: jaraagaha -> *jaraga (Verb, MISSING_DERIVED_LEMMA from jara + -g, "to speak")
    jaraga = by_lemma[("*jaraga", "Verb")]
    assert jaraga.status == ClassificationStatus.MISSING_DERIVED_LEMMA
    assert jaraga.is_reconstructed is True
    assert jaraga.suspected_base_root == "jara"
    assert jaraga.root_modifier == "-g"
    assert jaraga.base_root_on_wiki is True
    assert "speak" in jaraga.base_root_wiki_gloss
    assert jaraga.inferred_meaning == "to speak"
    assert jaraga.attested_forms == ["jaraagaha"]
    assert jaraga.attestation_count == 1

    # Checkpoint 2: hajaagaha + hajaga -> hajaga (Verb, attested no '*', MISSING_ROOT, "to learn")
    hajaga = by_lemma[("hajaga", "Verb")]
    assert hajaga.status == ClassificationStatus.MISSING_ROOT
    assert hajaga.is_reconstructed is False
    assert hajaga.suspected_base_root == "haj"
    assert hajaga.root_modifier == "-g"
    assert hajaga.base_root_on_wiki is False
    assert hajaga.inferred_meaning == "to learn"
    assert hajaga.attested_forms == ["hajaagaha", "hajaga"]
    assert hajaga.attestation_count == 2

    # Checkpoint 3: kala + kaalik -> *kali (Noun, MISSING_ROOT, "mother"; /Kali has no Chakobsa)
    kali = by_lemma[("*kali", "Noun")]
    assert kali.status == ClassificationStatus.MISSING_ROOT
    assert kali.is_reconstructed is True
    assert kali.inferred_meaning == "mother"
    assert kali.attested_forms == ["kaalik", "kala"]
    assert kali.attestation_count == 2

    # Checkpoint 4: kalidh -> kalidh (Noun, attested, MISSING_ROOT, "Reverend Mother")
    kalidh = by_lemma[("kalidh", "Noun")]
    assert kalidh.status == ClassificationStatus.MISSING_ROOT
    assert kalidh.is_reconstructed is False
    assert kalidh.suspected_base_root == "kal"
    assert kalidh.root_modifier == "-dh"
    assert kalidh.base_root_on_wiki is False
    assert kalidh.inferred_meaning == "Reverend Mother"
    assert kalidh.attestation_count == 3

    # Checkpoint 5: kalagash -> *kalig (Noun, kal- + -g, MISSING_ROOT, "grandmother")
    kalig = by_lemma[("*kalig", "Noun")]
    assert kalig.status == ClassificationStatus.MISSING_ROOT
    assert kalig.is_reconstructed is True
    assert kalig.suspected_base_root == "kal"
    assert kalig.root_modifier == "-g"
    assert kalig.base_root_on_wiki is False
    assert kalig.inferred_meaning == "grandmother"
    assert kalig.attested_forms == ["kalagash"]

    # Checkpoint 6: kalhaha -> *kalih (Noun, kal- + -h, MISSING_ROOT, "heritage")
    kalih = by_lemma[("*kalih", "Noun")]
    assert kalih.status == ClassificationStatus.MISSING_ROOT
    assert kalih.is_reconstructed is True
    assert kalih.suspected_base_root == "kal"
    assert kalih.root_modifier == "-h"
    assert kalih.base_root_on_wiki is False
    assert kalih.inferred_meaning == "heritage"
    assert kalih.attested_forms == ["kalhaha"]

    # --- 2. Remaining Classification Statuses & Edge Cases ---

    # EXISTING_LEMMA_INFLECTION via harvested form-of paradigm (ekkerim -> ekkeri)
    ekkeri = by_lemma[("ekkeri", "Noun")]
    assert ekkeri.status == ClassificationStatus.EXISTING_LEMMA_INFLECTION
    assert ekkeri.is_reconstructed is False
    assert ekkeri.inferred_meaning == "water"
    assert "ekkerim" in ekkeri.attested_forms

    # EXISTING_LEMMA_INFLECTION via Live Wiki Probe #1 (zeyaashaha -> zeyasha)
    zeyasha = by_lemma[("zeyasha", "Verb")]
    assert zeyasha.status == ClassificationStatus.EXISTING_LEMMA_INFLECTION
    assert zeyasha.is_reconstructed is False
    assert zeyasha.inferred_meaning == "to fade"
    assert "zeyaashaha" in zeyasha.attested_forms

    # UNATTESTED_IN_SCRIPTS (qelzzor not in PDFs or wiki paradigms)
    qelzzor = by_lemma[("qelzzor", "")]
    assert qelzzor.status == ClassificationStatus.UNATTESTED_IN_SCRIPTS
    assert qelzzor.is_reconstructed is False
    assert qelzzor.attestation_count == 0

    # Multi-word red link splitting preserves full original title in redlink_titles
    reshme_matches = [e for e in entries if "reshme" in e.attested_forms]
    assert reshme_matches
    assert "Sahtha reshme noqadhakaa" in reshme_matches[0].redlink_titles

    # NEEDS_REVIEW via close competing hypotheses (bellaha: bellaha Verb 0.70 vs bailala Verb 0.67)
    bellaha_entries = [e for e in entries if "bellaha" in e.attested_forms]
    assert len(bellaha_entries) == 1
    assert bellaha_entries[0].status == ClassificationStatus.NEEDS_REVIEW
    assert len(bellaha_entries[0].alternate_hypotheses) >= 1

    # Ignore words filtered & counted by category (Stilgar, Sich Tabr, a-Sich, Tabra, Mahdi, Hann)
    for ignored_tok in ("stilgar", "sich", "tabr", "a-sich", "tabra", "mahdi", "hann"):
        assert all(ignored_tok not in e.attested_forms for e in entries)
    assert stats.ignored_by_category["proper_nouns"] >= 2  # stilgar, tabra
    assert stats.ignored_by_category["loanwords"] >= 2  # a-sich, mahdi
    assert stats.ignored_by_category["non_lexical"] == 1  # hann
    assert stats.ignored_by_category["phrases"] == 1  # Sich Tabr

    # Deterministic priority sorting & sequential CHK-0001.. IDs
    assert [e.entry_id for e in entries] == [f"CHK-{i:04d}" for i in range(1, len(entries) + 1)]
    priorities = [STATUS_PRIORITY[e.status] for e in entries]
    assert priorities == sorted(priorities)

    # Referential integrity between PunchListEntry and AttestationRecord
    entry_ids = {e.entry_id: e for e in entries}
    for att in attestations:
        assert att.entry_id in entry_ids
        assert att.lemma == entry_ids[att.entry_id].lemma
        assert att.aligned_literal_gloss

    # --- 3. Offline Replay Determinism (0 network requests) ---
    with WikiClient(cache_dir=cache_dir, offline=True) as offline_client:
        entries_off, atts_off, stats_off = run_audit(
            wiki_client=offline_client,
            cues=cues,
            script_stats=script_stats,
        )
        assert offline_client.network_requests == 0

    assert entries_off == entries
    assert atts_off == attestations
    assert stats_off.status_counts == stats.status_counts
    assert stats_off.ignored_by_category == stats.ignored_by_category


def test_pos_collision_and_needs_review_low_confidence_paths(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    # Test both POS_COLLISION branches and low-confidence NEEDS_REVIEW
    dialogue = """
    <div id="mw-content-text"><div class="mw-parser-output">
      <div class="sp-line sp-line-translation"><div class="sp-dialogue"><i>
        <a href="/Leki">leki</a>
        <a class="new" href="/index.php?title=Leka&action=edit&redlink=1">leka</a>
        <a class="new" href="/index.php?title=Tammashabit&action=edit&redlink=1">tammashabit</a>
        <a class="new" href="/index.php?title=Zorbxe&action=edit&redlink=1">zorbxe</a>
      </i></div></div>
    </div></div>
    """
    httpx_mock.add_response(url=f"{BASE_URL}/Dune:_Part_Two_dialogue", text=dialogue)
    httpx_mock.add_response(url=f"{BASE_URL}/Leki", text=_read_fixture("leki.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Tammasha", text=_TAMMASHA_NOUN_HTML)
    httpx_mock.add_response(url=f"{BASE_URL}/Zorbxe", status_code=404, text="Not Found")

    custom_cues = [
        ScriptCue(
            cue_id="SYNTH_POS_1",
            script_id="synth",
            scene_heading="TEST",
            speaker="STILGAR",
            translation_lines=["Leka tammashabit."],
            phonetic_lines=["LE-ka tam-ma-sha-bit"],
            literal_gloss="to-sand you-wait-for-which",
            english_line="Wait.",
        ),
        ScriptCue(
            cue_id="SYNTH_LOW_2",
            script_id="synth",
            scene_heading="TEST",
            speaker="STILGAR",
            translation_lines=["Zorbxe alpha beta gamma delta."],
            phonetic_lines=["ZOR-bkse"],
            literal_gloss="",
            english_line="Zorbxe.",
        ),
    ]

    with WikiClient(cache_dir=tmp_path / "cache", requests_per_second=0) as client:
        entries, _, _ = run_audit(wiki_client=client, cues=custom_cues)

    by_form = {e.attested_forms[0]: e for e in entries if e.attested_forms}

    # 1. POS_COLLISION via WikiParadigmIndex ("leka" is Noun in Leki, script gloss is Verb)
    lek_entry = by_form["leka"]
    assert lek_entry.status == ClassificationStatus.POS_COLLISION
    assert lek_entry.pos == "Verb"
    assert lek_entry.collision_wiki_page == f"{BASE_URL}/Leki"

    # 2. POS_COLLISION via Live Wiki Probe #1 ("tammashabit" -> Verb tammasha, wiki has Noun)
    tam_entry = by_form["tammashabit"]
    assert tam_entry.status == ClassificationStatus.POS_COLLISION
    assert tam_entry.pos == "Verb"
    assert tam_entry.collision_wiki_page == f"{BASE_URL}/Tammasha"

    # 3. NEEDS_REVIEW via low alignment confidence (< 0.35) and no round-trip verification
    zor_entry = by_form["zorbxe"]
    assert zor_entry.status == ClassificationStatus.NEEDS_REVIEW
    assert zor_entry.confidence == pytest.approx(0.0)


def test_inspect_token_gold_standards_and_offline_cache_miss(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    _register_wiki_routes(httpx_mock)

    cues, _ = parse_configured_scripts(use_cache=True)
    corpus = build_corpus_index(cues)
    cache_dir = tmp_path / "inspect_cache"

    with WikiClient(cache_dir=cache_dir, requests_per_second=0) as client:
        insp_jara = inspect_token("jaraagaha", wiki_client=client, corpus_index=corpus)
        assert insp_jara.proposed_entry is not None
        assert insp_jara.proposed_entry.lemma == "*jaraga"
        assert insp_jara.proposed_entry.is_reconstructed is True
        assert insp_jara.proposed_entry.status == ClassificationStatus.MISSING_DERIVED_LEMMA
        assert insp_jara.proposed_entry.suspected_base_root == "jara"
        assert insp_jara.proposed_entry.root_modifier == "-g"
        assert insp_jara.proposed_entry.base_root_on_wiki is True
        assert insp_jara.inferred_meaning == "to speak"
        assert len(insp_jara.attestations) == 1
        assert len(insp_jara.root_modifier_guesses) >= 1
        assert [p.queried_title for p in insp_jara.wiki_probes] == ["jaraga", "jar", "jara"]

        insp_kalidh = inspect_token("kalidh", wiki_client=client, corpus_index=corpus)
        assert insp_kalidh.proposed_entry is not None
        assert insp_kalidh.proposed_entry.lemma == "kalidh"
        assert insp_kalidh.proposed_entry.is_reconstructed is False
        assert insp_kalidh.proposed_entry.status == ClassificationStatus.MISSING_ROOT
        assert insp_kalidh.inferred_meaning == "Reverend Mother"
        assert len(insp_kalidh.attestations) == 3

        insp_kalagash = inspect_token("kalagash", wiki_client=client, corpus_index=corpus)
        assert insp_kalagash.proposed_entry is not None
        assert insp_kalagash.proposed_entry.lemma == "*kalig"
        assert insp_kalagash.inferred_meaning == "grandmother"

        insp_kalhaha = inspect_token("kalhaha", wiki_client=client, corpus_index=corpus)
        assert insp_kalhaha.proposed_entry is not None
        assert insp_kalhaha.proposed_entry.lemma == "*kalih"
        assert insp_kalhaha.inferred_meaning == "heritage"

        insp_ignored = inspect_token("Stilgar", wiki_client=client, corpus_index=corpus)
        assert insp_ignored.ignored_category == "proper_nouns"

    # Offline inspect on uncached token gracefully marks cache_miss=True instead of raising
    empty_cache = tmp_path / "empty_cache"
    with WikiClient(cache_dir=empty_cache, offline=True) as off_client:
        insp_off = inspect_token(
            "kalagash", wiki_client=off_client, corpus_index=corpus, offline=True
        )
        assert off_client.network_requests == 0
        assert any(p.cache_miss for p in insp_off.wiki_probes)
        assert insp_off.proposed_entry is not None
        assert insp_off.proposed_entry.lemma == "*kalig"
