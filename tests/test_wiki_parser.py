"""Offline tests for WikiClient, dialogue scraper, and Chakobsa Lua-table entry parser."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pytest_httpx import HTTPXMock

from chakobsa_tools.wiki import (
    CacheMissError,
    WikiClient,
    WikiClientError,
    build_page_url,
    capitalize_first_only,
    encode_wiki_title,
    expand_redlink_tokens,
    harvest_entries,
    parse_dialogue_html,
    parse_entry_html,
    scrape_dialogue_page,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "wiki_html"
BASE_URL = "https://wiki.languageinvention.com"


def _read_fixture(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Dialogue scraper tests
# ---------------------------------------------------------------------------


def test_dialogue_scraper_red_and_blue_links_and_multiword_splitting() -> None:
    html = _read_fixture("dialogue_part2_snippet.html")
    source_url = f"{BASE_URL}/Dune:_Part_Two_dialogue"
    result = parse_dialogue_html(html, source_url)

    red_titles = [link.target_title for link in result.red_links]
    red_displays = [link.display_text for link in result.red_links]

    # Single-word, hyphenated, and multi-word red links captured inside .sp-dialogue
    assert "Sich Tabr" in red_titles
    assert "Sahtha reshme noqadhakaa" in red_titles
    assert "Ru-che" in red_titles
    assert "A-noqchom" in red_titles
    assert "Chifthit" in red_titles
    # ALL-CAPS display text preserved while target title retains wiki title
    assert "CHIFTHIT" in red_displays
    assert "A-NOQCHOM" in red_displays

    # Multi-word red links retain original redlink_title AND emit constituent tokens
    multi_link = next(
        link for link in result.red_links if link.target_title == "Sahtha reshme noqadhakaa"
    )
    assert multi_link.tokens == ["Sahtha", "reshme", "noqadhakaa"]

    sich_link = next(link for link in result.red_links if link.target_title == "Sich Tabr")
    assert sich_link.tokens == ["Sich", "Tabr"]

    expanded = expand_redlink_tokens(result.red_links)
    sahtha_tokens = [
        tok for tok in expanded if tok.redlink_title == "Sahtha reshme noqadhakaa"
    ]
    assert [(tok.surface, tok.normalized) for tok in sahtha_tokens] == [
        ("Sahtha", "sahtha"),
        ("reshme", "reshme"),
        ("noqadhakaa", "noqadhakaa"),
    ]
    assert any(
        tok.normalized == "sich" and tok.redlink_title == "Sich Tabr" for tok in expanded
    )
    assert any(
        tok.normalized == "tabr" and tok.redlink_title == "Sich Tabr" for tok in expanded
    )

    # Blue links deduplicated in seed_blue_titles, prose links excluded
    assert "Zih" in result.seed_blue_titles
    assert "Ekkera" in result.seed_blue_titles
    assert "Haraadhas'ha" in result.seed_blue_titles
    assert "Kaah" in result.seed_blue_titles
    assert "Ofmak" in result.seed_blue_titles
    assert len(result.seed_blue_titles) == len(set(result.seed_blue_titles))

    # Prose links outside .sp-line-translation must NOT be included
    assert "Dune (film)" not in result.seed_blue_titles
    assert "Dune: Part One dialogue" not in result.seed_blue_titles
    assert "Chakobsa language" not in result.seed_blue_titles

    # Line context populated
    assert any("Sahtha reshme noqadhakaa" in link.line_context for link in result.red_links)


def test_dialogue_scraper_fallback_dom_scope_filters_chrome() -> None:
    html = """
    <div id="mw-content-text">
      <div class="mw-parser-output">
        <div id="toc">
          <h2 id="mw-toc-heading">Contents</h2>
          <a href="/Toc_should_be_ignored">TOC</a>
        </div>
        <div class="mw-editsection"><a href="/index.php?title=Edit&action=edit">edit</a></div>
        <p>
          <a href="/Zih">zih</a>
          <a class="new" href="/index.php?title=Jaraagaha&action=edit&redlink=1">jaraagaha</a>
          <a href="/Category:Chakobsa_nouns">Category</a>
          <a href="/File:Sand.png">File</a>
          <a href="/Special:Search">Special</a>
          <a href="/Appendix:Chakobsa">Appendix</a>
          <a class="external" href="https://example.org/foo">External</a>
          <a href="#Notes">Fragment</a>
        </p>
        <div class="navbox"><a href="/Navbox_link">nav</a></div>
        <div class="catlinks"><a href="/Category:Dune">Dune</a></div>
      </div>
    </div>
    """
    result = parse_dialogue_html(html, f"{BASE_URL}/Custom_dialogue")
    assert [link.target_title for link in result.red_links] == ["Jaraagaha"]
    assert result.seed_blue_titles == ["Zih"]


# ---------------------------------------------------------------------------
# Entry & Lua paradigm table parser tests
# ---------------------------------------------------------------------------


def test_chakobsa_scoping_missing_section_and_multilang_isolation() -> None:
    kali = parse_entry_html(_read_fixture("kali.html"), "Kali", f"{BASE_URL}/Kali")
    assert kali.exists_in_chakobsa is False
    assert kali.pos_sections == []
    assert kali.form_of_targets == []

    # Leki has Chakobsa + Irathient; ensure Irathient and Translations NavFrame are excluded
    leki = parse_entry_html(_read_fixture("leki.html"), "Leki", f"{BASE_URL}/Leki")
    assert leki.exists_in_chakobsa is True
    assert len(leki.pos_sections) == 1
    assert leki.pos_sections[0].pos == "Noun"
    assert leki.pos_sections[0].definitions == ["sand"]
    assert leki.pos_sections[0].etymology_root == "lek"
    assert len(leki.pos_sections[0].paradigm_forms) == 12
    leki_surfaces = {f.surface for f in leki.pos_sections[0].paradigm_forms}
    assert "rizera" not in leki_surfaces
    assert "qeshah" not in leki_surfaces

    # Zamit has sponsorship NavFrame at top of Chakobsa section; ensure it's skipped
    zamit = parse_entry_html(_read_fixture("zamit.html"), "Zamit", f"{BASE_URL}/Zamit")
    assert zamit.exists_in_chakobsa is True
    assert len(zamit.pos_sections) == 1
    assert zamit.pos_sections[0].etymology_root == "zam"
    assert zamit.pos_sections[0].etymology_modifiers == ["-t"]
    assert zamit.pos_sections[0].definitions == ["fighter"]
    assert len(zamit.pos_sections[0].paradigm_forms) == 12


def test_verb_tables_strip_footnotes_and_match_exact_counts() -> None:
    shuna = parse_entry_html(_read_fixture("shuna.html"), "Shuna", f"{BASE_URL}/Shuna")
    assert shuna.exists_in_chakobsa is True
    assert len(shuna.pos_sections) == 1
    shuna_sec = shuna.pos_sections[0]
    assert shuna_sec.pos == "Verb"
    assert shuna_sec.etymology_root == "shun"
    assert shuna_sec.definitions == ["to sleep"]
    # 9 rows x 6 columns minus 3 empty Perfect Imperative cells = 51
    assert len(shuna_sec.paradigm_forms) == 51
    shuna_surfaces = {f.surface for f in shuna_sec.paradigm_forms}
    assert "shunaas'ha" in shuna_surfaces
    assert "shunnas'ha" in shuna_surfaces
    assert "shunaas'ha 1" not in shuna_surfaces
    assert "shunnas'ha 1" not in shuna_surfaces
    assert not any("apostrophe" in f.surface.lower() for f in shuna_sec.paradigm_forms)

    nakala = parse_entry_html(_read_fixture("nakala.html"), "Nakala", f"{BASE_URL}/Nakala")
    assert nakala.exists_in_chakobsa is True
    assert len(nakala.pos_sections) == 1
    nak_sec = nakala.pos_sections[0]
    assert nak_sec.pos == "Verb"
    assert nak_sec.etymology_root == "nak"
    assert nak_sec.etymology_modifiers == ["-l"]
    assert nak_sec.definitions == ["to measure"]
    assert len(nak_sec.paradigm_forms) == 51
    nak_surfaces = {f.surface for f in nak_sec.paradigm_forms}
    assert "nakaalas'ha" in nak_surfaces
    assert "naklas'ha" in nak_surfaces
    # Verify live-wiki Lua forms for modified verbs
    for expected in (
        "naklaha",
        "naklasha",
        "naklimi",
        "naklaka",
        "nakla",
        "nakkuul",
        "nakalas",
        "naklasa",
    ):
        assert expected in nak_surfaces


def test_dual_etymology_form_of_root_pos_and_rowspan_preposition() -> None:
    zama = parse_entry_html(_read_fixture("zama.html"), "Zama", f"{BASE_URL}/Zama")
    assert zama.exists_in_chakobsa is True
    assert len(zama.pos_sections) == 2
    v_sec, n_sec = zama.pos_sections
    assert v_sec.pos == "Verb"
    assert v_sec.etymology_index == 1
    assert v_sec.etymology_root == "zam"
    assert v_sec.definitions == ["to fight"]
    assert len(v_sec.paradigm_forms) == 51
    assert n_sec.pos == "Noun"
    assert n_sec.etymology_index == 2
    assert n_sec.form_of_target == "Zami"
    assert n_sec.definitions == ["genitive singular of zami"]
    assert zama.form_of_targets == ["Zami"]

    sa = parse_entry_html(_read_fixture("sa.html"), "Sa", f"{BASE_URL}/Sa")
    assert sa.exists_in_chakobsa is True
    assert len(sa.pos_sections) == 1
    sa_sec = sa.pos_sections[0]
    assert sa_sec.pos == "Preposition"
    assert sa_sec.etymology_root == "sah"
    assert len(sa_sec.paradigm_forms) == 8
    sakaa_slots = {
        f.grammatical_slot for f in sa_sec.paradigm_forms if f.surface == "sakaa"
    }
    assert sakaa_slots == {"Plural | Second Person", "Plural | Third Person"}
    # Derived Terms (`sa fadla`) and Phrasebook NavFrame must be excluded
    assert "sa fadla" not in {f.surface for f in sa_sec.paradigm_forms}

    ekkera = parse_entry_html(_read_fixture("ekkera.html"), "Ekkera", f"{BASE_URL}/Ekkera")
    assert ekkera.exists_in_chakobsa is True
    assert len(ekkera.pos_sections) == 1
    assert ekkera.pos_sections[0].pos == "Noun"
    assert ekkera.pos_sections[0].form_of_target == "Ekkeri"
    assert ekkera.form_of_targets == ["Ekkeri"]

    zam = parse_entry_html(_read_fixture("zam.html"), "Zam", f"{BASE_URL}/Zam")
    assert zam.exists_in_chakobsa is True
    assert [sec.pos for sec in zam.pos_sections] == ["Noun", "Root"]
    assert zam.pos_sections[0].form_of_target == "Zami"
    assert zam.pos_sections[1].definitions == [
        "forms related to a fist, and, by extension, fighting"
    ]


def test_table_splits_slash_and_comma_variants_and_handles_toc_heading() -> None:
    html = """
    <div id="mw-content-text"><div class="mw-parser-output">
      <div id="toc"><h2 id="mw-toc-heading">Contents</h2></div>
      <div class="mw-heading mw-heading2"><h2 id="Chakobsa">Chakobsa</h2></div>
      <div class="mw-heading mw-heading4"><h4 id="Noun">Noun</h4></div>
      <ol><li>heart</li></ol>
      <div class="mw-heading mw-heading5"><h5 id="Inflection">Inflection</h5></div>
      <table class="mw-collapsible">
        <tr><th colspan="3">Declension of ukri</th></tr>
        <tr><th></th><th>Singular</th><th>Plural</th></tr>
        <tr><td>Locative</td><td>nukri / un-ukri</td><td>nukairi, un-ukairi</td></tr>
      </table>
    </div></div>
    """
    entry = parse_entry_html(html, "Ukri", f"{BASE_URL}/Ukri")
    assert entry.exists_in_chakobsa is True
    surfaces = [f.surface for f in entry.pos_sections[0].paradigm_forms]
    assert surfaces == ["nukri", "un-ukri", "nukairi", "un-ukairi"]


def test_paradigm_index_variants_and_recursive_form_of_harvest(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    ekkeri_html = """
    <div id="mw-content-text"><div class="mw-parser-output">
      <div class="mw-heading mw-heading2"><h2 id="Chakobsa">Chakobsa</h2></div>
      <div class="mw-heading mw-heading4"><h4 id="Noun">Noun</h4></div>
      <ol><li>water</li></ol>
      <div class="mw-heading mw-heading5"><h5 id="Inflection">Inflection</h5></div>
      <table class="mw-collapsible">
        <tr><th colspan="3">Declension of ekkeri</th></tr>
        <tr><th></th><th>Singular</th><th>Plural</th></tr>
        <tr><td>Nominative</td><td>ekkeri</td><td>akkaari</td></tr>
        <tr><td>Genitive</td><td>ekkera</td><td>akkaara</td></tr>
      </table>
    </div></div>
    """
    httpx_mock.add_response(url=f"{BASE_URL}/Ekkera", text=_read_fixture("ekkera.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Ekkeri", text=ekkeri_html)
    httpx_mock.add_response(url=f"{BASE_URL}/Shuna", text=_read_fixture("shuna.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Kali", text=_read_fixture("kali.html"))

    with WikiClient(cache_dir=tmp_path / "cache", requests_per_second=0) as client:
        index = harvest_entries(
            client,
            ["Ekkera", "Shuna", "Kali"],
            form_of_max_depth=2,
        )

    assert index.get_entry("Kali") is not None
    assert index.get_entry("Kali").exists_in_chakobsa is False  # type: ignore[union-attr]
    # Ekkera followed form_of_target -> Ekkeri
    assert index.get_entry("Ekkeri") is not None
    assert "akkaari" in index
    assert any(f.lemma == "ekkeri" for f in index.lookup("ekkera"))
    # Orthographic s'h <-> sh lookup works on harvested Shuna verb
    sh_matches = index.lookup("shunaasha")
    assert any(f.lemma == "shuna" and f.surface == "shunaas'ha" for f in sh_matches)

    # Idempotency check on WikiParadigmIndex.add_entry
    before = index.total_forms
    ekkeri_entry = index.get_entry("Ekkeri")
    assert ekkeri_entry is not None
    assert index.add_entry(ekkeri_entry) == 0
    assert index.total_forms == before


def test_harvest_entries_respects_max_depth_and_cycles(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    def _form_of_page(title: str, target: str) -> str:
        return (
            '<div id="mw-content-text"><div class="mw-parser-output">'
            '<div class="mw-heading mw-heading2"><h2 id="Chakobsa">Chakobsa</h2></div>'
            '<div class="mw-heading mw-heading4"><h4 id="Noun">Noun</h4></div>'
            '<ol><li><span class="form-of-definition">inflection of '
            '<span class="form-of-definition-link">'
            f'<a href="/{target}#Chakobsa">{target.lower()}</a>'
            "</span></span></li></ol></div></div>"
        )

    httpx_mock.add_response(url=f"{BASE_URL}/NodeA", text=_form_of_page("NodeA", "NodeB"))
    httpx_mock.add_response(url=f"{BASE_URL}/NodeB", text=_form_of_page("NodeB", "NodeA"))
    # NodeC at depth 2 would point to NodeD, which must NOT be fetched when max_depth=1
    httpx_mock.add_response(url=f"{BASE_URL}/NodeC", text=_form_of_page("NodeC", "NodeD"))
    httpx_mock.add_response(url=f"{BASE_URL}/NodeD", text=_form_of_page("NodeD", "NodeE"))

    with WikiClient(cache_dir=tmp_path / "cache", requests_per_second=0) as client:
        idx = harvest_entries(client, ["NodeA", "NodeC"], form_of_max_depth=1)
        # NodeA -> NodeB (cycle ignored); NodeC -> NodeD (depth 1 stop, NodeE not fetched)
        assert client.network_requests == 4
        assert idx.get_entry("NodeB") is not None
        assert idx.get_entry("NodeD") is not None
        assert idx.get_entry("NodeE") is None


# ---------------------------------------------------------------------------
# WikiClient caching, offline, refresh, rate-limiting & retry tests
# ---------------------------------------------------------------------------


def test_wiki_title_encoding_and_capitalization() -> None:
    assert capitalize_first_only("haraadhas'ha") == "Haraadhas'ha"
    assert capitalize_first_only("Dune: Part Two dialogue") == "Dune: Part Two dialogue"
    assert encode_wiki_title("Haraadhas'ha") == "Haraadhas%27ha"
    assert encode_wiki_title("haraadhas'ha#Chakobsa") == "Haraadhas%27ha"
    assert encode_wiki_title("Dune: Part Two dialogue") == "Dune:_Part_Two_dialogue"
    assert encode_wiki_title("-t") == "-t"
    assert build_page_url(BASE_URL, "Haraadhas'ha") == f"{BASE_URL}/Haraadhas%27ha"


def test_wiki_client_cache_hit_and_negative_404_caching(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        url=f"{BASE_URL}/Leki", text=_read_fixture("leki.html"), status_code=200
    )
    httpx_mock.add_response(url=f"{BASE_URL}/MissingRoot", text="Not Found", status_code=404)

    cache_dir = tmp_path / "wiki_cache"
    with WikiClient(cache_dir=cache_dir, requests_per_second=0) as client:
        res1 = client.fetch_page("Leki")
        res2 = client.fetch_page("Leki")
        assert res1.from_cache is False
        assert res1.ok is True
        assert res2.from_cache is True
        assert res2.html == res1.html

        miss1 = client.fetch_page("MissingRoot")
        miss2 = client.fetch_page("MissingRoot")
        assert miss1.status_code == 404
        assert miss1.ok is False
        assert miss1.from_cache is False
        assert miss2.status_code == 404
        assert miss2.from_cache is True
        assert client.network_requests == 2
        assert client.cache_hits == 2
        assert client.cache_misses == 2


def test_wiki_client_offline_refresh_and_ttl(tmp_path: Path, httpx_mock: HTTPXMock) -> None:
    now = [datetime(2026, 1, 1, 12, 0, tzinfo=UTC)]
    httpx_mock.add_response(url=f"{BASE_URL}/Zam", text="v1", status_code=200)
    httpx_mock.add_response(url=f"{BASE_URL}/Zam", text="v2", status_code=200)
    httpx_mock.add_response(url=f"{BASE_URL}/Zam", text="v3", status_code=200)

    cache_dir = tmp_path / "wiki_cache"
    with WikiClient(
        cache_dir=cache_dir,
        cache_ttl_hours=24,
        requests_per_second=0,
        now_fn=lambda: now[0],
    ) as client:
        r1 = client.fetch_page("Zam")
        assert r1.html == "v1"

        # Refresh bypasses fresh cache
        r2 = client.fetch_page("Zam", refresh_cache=True)
        assert r2.html == "v2"
        assert r2.from_cache is False

        # Advance past TTL -> online refetches v3
        now[0] = now[0] + timedelta(hours=25)
        r3 = client.fetch_page("Zam")
        assert r3.html == "v3"
        assert r3.from_cache is False

    # Offline client serves expired cache with zero network calls, raises on miss
    now[0] = now[0] + timedelta(hours=500)
    with WikiClient(
        cache_dir=cache_dir,
        cache_ttl_hours=24,
        offline=True,
        now_fn=lambda: now[0],
    ) as offline_client:
        cached = offline_client.fetch_page("Zam")
        assert cached.from_cache is True
        assert cached.html == "v3"
        assert offline_client.network_requests == 0

        with pytest.raises(CacheMissError):
            offline_client.fetch_page("UncachedPage")


def test_wiki_client_429_and_5xx_retry_backoff_and_rate_limit(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    sleeps: list[float] = []
    clock = [100.0]

    def _sleep(delay: float) -> None:
        sleeps.append(delay)
        clock[0] += delay

    httpx_mock.add_response(
        url=f"{BASE_URL}/Shuna", status_code=429, headers={"Retry-After": "1.5"}
    )
    httpx_mock.add_response(url=f"{BASE_URL}/Shuna", status_code=503)
    httpx_mock.add_response(
        url=f"{BASE_URL}/Shuna", status_code=200, text=_read_fixture("shuna.html")
    )
    httpx_mock.add_response(url=f"{BASE_URL}/Leki", status_code=200, text="ok")

    with WikiClient(
        cache_dir=tmp_path / "wiki_cache",
        requests_per_second=2.0,
        max_retries=3,
        backoff_base_seconds=0.5,
        sleep_fn=_sleep,
        monotonic_fn=lambda: clock[0],
    ) as client:
        res = client.fetch_page("Shuna")
        assert res.ok is True
        # First retry used Retry-After=1.5 (> 0.5), second used 0.5 * 2^1 = 1.0
        assert sleeps == [1.5, 1.0]

        # Immediate second page triggers rate-limit sleep of 0.5s (1 / 2.0 req/s)
        sleeps.clear()
        res2 = client.fetch_page("Leki")
        assert res2.ok is True
        assert sleeps == [pytest.approx(0.5)]


def test_wiki_client_exhausted_retries_raises_and_does_not_cache(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(url=f"{BASE_URL}/Broken", status_code=502)
    httpx_mock.add_response(url=f"{BASE_URL}/Broken", status_code=502)
    httpx_mock.add_exception(httpx.ReadTimeout("timed out"), url=f"{BASE_URL}/Broken")

    cache_dir = tmp_path / "wiki_cache"
    with WikiClient(
        cache_dir=cache_dir,
        requests_per_second=0,
        max_retries=2,
        backoff_base_seconds=0.01,
        sleep_fn=lambda _: None,
    ) as client:
        with pytest.raises(WikiClientError):
            client.fetch_page("Broken")
        assert client.network_requests == 3
        assert not client.cache_path_for(f"{BASE_URL}/Broken").exists()


def test_scrape_dialogue_page_via_client(tmp_path: Path, httpx_mock: HTTPXMock) -> None:
    dialogue_url = f"{BASE_URL}/Dune:_Part_Two_dialogue"
    httpx_mock.add_response(
        url=dialogue_url, text=_read_fixture("dialogue_part2_snippet.html"), status_code=200
    )

    with WikiClient(cache_dir=tmp_path / "wiki_cache", requests_per_second=0) as client:
        scraped = scrape_dialogue_page(client, dialogue_url)
        assert len(scraped.red_links) > 0
        assert "Ekkera" in scraped.seed_blue_titles
