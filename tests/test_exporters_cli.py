"""Offline unit and integration tests for exporters and the chakobsa-audit CLI."""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from pathlib import Path

import httpx
import pytest
from pytest_httpx import HTTPXMock
from typer.testing import CliRunner

from chakobsa_tools.cli import app
from chakobsa_tools.exporters import (
    ATTESTATIONS_COLUMNS,
    PUNCH_LIST_COLUMNS,
    SPLIT_STATUS_SPECS,
    CsvExporter,
    Exporter,
    MediaWikiExporter,
)
from chakobsa_tools.models import (
    AttestationRecord,
    ClassificationStatus,
    PunchListEntry,
    ScriptCue,
    ScriptParseStats,
)
from chakobsa_tools.pipeline import run_audit_and_export
from chakobsa_tools.scripts.pdf_parser import parse_configured_scripts
from chakobsa_tools.wiki import WikiClient

BASE_URL = "https://wiki.languageinvention.com"
REPO_ROOT = Path(__file__).resolve().parent.parent
WIKI_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "wiki_html"

EXPECTED_PUNCH_LIST_COLUMNS = [
    "entry_id",
    "status",
    "redlink_titles",
    "attested_forms",
    "lemma",
    "pos",
    "inferred_meaning",
    "suspected_base_root",
    "root_modifier",
    "morphological_notes",
    "is_reconstructed",
    "base_root_on_wiki",
    "base_root_wiki_gloss",
    "collision_wiki_page",
    "alternate_hypotheses",
    "attestation_count",
    "confidence",
    "sample_cue_ids",
]

EXPECTED_SPLIT_FILES = [
    "missing_roots.csv",
    "missing_derived_lemmas.csv",
    "pos_collisions.csv",
    "needs_review.csv",
    "existing_lemma_inflections.csv",
]
EXPECTED_ALL_EXPORTED_FILES = [
    "master_punch_list.csv",
    "master_attestations.csv",
    *EXPECTED_SPLIT_FILES,
]

EXPECTED_ATTESTATIONS_COLUMNS = [
    "entry_id",
    "lemma",
    "surface_token",
    "redlink_source_url",
    "script_id",
    "scene",
    "cue_id",
    "speaker",
    "aligned_literal_gloss",
    "chakobsa_line",
    "phonetic_line",
    "literal_line",
    "english_line",
]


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
    <a class="new" href="/index.php?title=Sahtha_reshme_noqadhakaa&action=edit&redlink=1">
      Sahtha reshme noqadhakaa
    </a>
    <a class="new" href="/index.php?title=Stilgar&action=edit&redlink=1">Stilgar</a>
    <a class="new" href="/index.php?title=Sich_Tabr&action=edit&redlink=1">Sich Tabr</a>
    <a class="new" href="/index.php?title=Mahdi&action=edit&redlink=1">Mahdi</a>
    <a class="new" href="/index.php?title=Hann&action=edit&redlink=1">Hann</a>
    <a class="new" href="/index.php?title=Qelzzor&action=edit&redlink=1">qelzzor</a>
  </i></div></div>
</div></div>
"""


def _write_temp_sources_toml(tmp_path: Path, wiki_cache_dir: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "sources.toml"
    dune1_pdf = REPO_ROOT / "docs" / "scripts" / "master_dune1_dialogue.pdf"
    dune2_pdf = REPO_ROOT / "docs" / "scripts" / "master_dune2_dialogue.pdf"
    script_cache = tmp_path / "script_cache"
    cfg_path.write_text(
        f"""[wiki]
base_url = "{BASE_URL}"
dialogue_urls = ["{BASE_URL}/Dune:_Part_Two_dialogue"]
user_agent = "chakobsa-tools-test/0.1"
requests_per_second = 0.0
max_retries = 1
cache_dir = "{wiki_cache_dir.as_posix()}"
cache_ttl_hours = 168
form_of_max_depth = 2

[scripts]
cache_dir = "{script_cache.as_posix()}"
files = [
    {{ id = "dune1", path = "{dune1_pdf.as_posix()}" }},
    {{ id = "dune2", path = "{dune2_pdf.as_posix()}" }},
]

[scripts.exclusions]
translation_exact = ["(Please see video.)", "N/A"]
speakers = ["SARDAUKAR PRIEST"]
scene_substrings = ["SALUSA SECUNDUS"]
scene_speaker_rules = [
    {{ scene_substring = "VOICE COMMANDS", speaker = "GROUP" }},
]
""",
        encoding="utf-8",
    )
    return cfg_path


def _populate_offline_wiki_cache(wiki_cache_dir: Path, httpx_mock: HTTPXMock) -> None:
    pages: dict[str, tuple[int, str]] = {
        f"{BASE_URL}/Dune:_Part_Two_dialogue": (200, _DIALOGUE_HTML),
        f"{BASE_URL}/Ekkera": (200, _read_fixture("ekkera.html")),
        f"{BASE_URL}/Ekkeri": (200, _EKKERI_HTML),
        f"{BASE_URL}/Leki": (200, _read_fixture("leki.html")),
        f"{BASE_URL}/Shuna": (200, _read_fixture("shuna.html")),
        f"{BASE_URL}/Zama": (200, _read_fixture("zama.html")),
        f"{BASE_URL}/Jara": (200, _JARA_HTML),
        f"{BASE_URL}/Kali": (200, _read_fixture("kali.html")),
        f"{BASE_URL}/Zeyasha": (200, _ZEYASHA_HTML),
    }

    def _callback(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in pages:
            status, body = pages[url]
            return httpx.Response(status_code=status, text=body)
        return httpx.Response(status_code=404, text="Not Found")

    httpx_mock.add_callback(_callback, is_reusable=True, is_optional=True)

    cues, script_stats = parse_configured_scripts(use_cache=True)
    with WikiClient(cache_dir=wiki_cache_dir, requests_per_second=0) as client:
        run_audit_and_export(
            output_dir=wiki_cache_dir.parent / "seed_out",
            wiki_client=client,
            cues=cues,
            script_stats=script_stats,
        )


def test_exporter_protocol_and_mediawiki_stub(tmp_path: Path) -> None:
    assert list(PUNCH_LIST_COLUMNS) == EXPECTED_PUNCH_LIST_COLUMNS
    assert list(ATTESTATIONS_COLUMNS) == EXPECTED_ATTESTATIONS_COLUMNS
    assert len(PUNCH_LIST_COLUMNS) == 18
    assert len(ATTESTATIONS_COLUMNS) == 13

    csv_exp = CsvExporter()
    mw_exp = MediaWikiExporter()
    assert isinstance(csv_exp, Exporter)
    assert isinstance(mw_exp, Exporter)

    with pytest.raises(NotImplementedError, match="Phase 2"):
        mw_exp.export([], [], tmp_path)


def test_csv_exporter_schema_formatting_integrity_and_determinism(tmp_path: Path) -> None:
    entries = [
        PunchListEntry(
            entry_id="CHK-0002",
            status=ClassificationStatus.MISSING_ROOT,
            lemma="hajaga",
            is_reconstructed=False,
            pos="Verb",
            inferred_meaning="to learn",
            meaning_from_wiki=False,
            suspected_base_root="haj",
            root_modifier="-g",
            base_root_on_wiki=False,
            attested_forms=["hajaga", "hajaagaha"],
            redlink_titles=["Hajaga", "Hajaagaha"],
            morphological_notes='Verb: "to learn", 3SG.IPFV',
            attestation_count=2,
            confidence=0.91234,
            sample_cue_ids=["CUE_2", "CUE_1"],
        ),
        PunchListEntry(
            entry_id="CHK-0001",
            status=ClassificationStatus.MISSING_DERIVED_LEMMA,
            lemma="*jaraga",
            is_reconstructed=True,
            pos="Verb",
            inferred_meaning="to speak",
            meaning_from_wiki=False,
            suspected_base_root="jara",
            root_modifier="-g",
            base_root_on_wiki=True,
            base_root_wiki_gloss="to tell, to speak",
            attested_forms=["jaraagaha"],
            redlink_titles=["Jaraagaha", "Sahtha reshme noqadhakaa"],
            morphological_notes="jaraagaha: 3SG.IPFV",
            alternate_hypotheses=["jaraka (Verb, 0.40)", "jar (Noun, 0.35)"],
            attestation_count=1,
            confidence=0.875,
            sample_cue_ids=["CHANI_DUNE2_10"],
        ),
        PunchListEntry(
            entry_id="CHK-0003",
            status=ClassificationStatus.POS_COLLISION,
            lemma="anzaga",
            is_reconstructed=False,
            pos="Noun",
            inferred_meaning="work",
            meaning_from_wiki=False,
            collision_wiki_page=f"{BASE_URL}/Anzaga",
            attested_forms=["nazgaha"],
            redlink_titles=["Nazgaha"],
            morphological_notes="wiki Anzaga has Verb",
            attestation_count=1,
            confidence=0.8,
            sample_cue_ids=["DEV_91"],
        ),
        PunchListEntry(
            entry_id="CHK-0004",
            status=ClassificationStatus.NEEDS_REVIEW,
            lemma="*maraza",
            is_reconstructed=True,
            pos="Verb",
            inferred_meaning="to listen",
            meaning_from_wiki=False,
            suspected_base_root="mara",
            root_modifier="-z",
            base_root_on_wiki=True,
            base_root_wiki_gloss="to hear",
            attested_forms=["marza"],
            redlink_titles=["Marza"],
            alternate_hypotheses=["maaraza (Verb, 0.75)"],
            attestation_count=1,
            confidence=0.76,
            sample_cue_ids=["JES_111"],
        ),
        PunchListEntry(
            entry_id="CHK-0005",
            status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
            lemma="ekkeri",
            is_reconstructed=False,
            pos="Noun",
            inferred_meaning="water",
            meaning_from_wiki=True,
            attested_forms=["ekkerim"],
            redlink_titles=["Ekkerim"],
            attestation_count=1,
            confidence=0.95,
            sample_cue_ids=["PAUL_DUNE2_01"],
        ),
    ]
    attestations = [
        AttestationRecord(
            entry_id="CHK-0001",
            lemma="*jaraga",
            surface_token="jaraagaha",
            redlink_source_url=f"{BASE_URL}/Dune:_Part_Two_dialogue",
            script_id="dune2",
            scene="SIETCH TABR",
            cue_id="CHANI_DUNE2_10",
            speaker="CHANI",
            aligned_literal_gloss="she-speaks",
            chakobsa_line="Jaraagaha, sahtha reshme.",
            phonetic_line="ja-RAA-ga-ha",
            literal_line="she-speaks, in-peace",
            english_line='"She speaks," Chani said.',
        ),
        AttestationRecord(
            entry_id="CHK-0002",
            lemma="hajaga",
            surface_token="hajaagaha",
            redlink_source_url=f"{BASE_URL}/Dune:_Part_Two_dialogue",
            script_id="dune2",
            scene="DESERT",
            cue_id="CUE_2",
            speaker="STILGAR",
            aligned_literal_gloss="he-learns",
            chakobsa_line="Hajaagaha.",
            phonetic_line="ha-JAA-ga-ha",
            literal_line="he-learns.",
            english_line="He learns.",
        ),
    ]

    exporter = CsvExporter()
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"

    paths_a = exporter.export(entries, attestations, out_a)
    paths_b = exporter.export(list(reversed(entries)), list(reversed(attestations)), out_b)

    assert [p.name for p in paths_a] == EXPECTED_ALL_EXPORTED_FILES
    assert [p.name for p in paths_b] == EXPECTED_ALL_EXPORTED_FILES

    for p_a, p_b in zip(paths_a, paths_b, strict=True):
        bytes_a = p_a.read_bytes()
        bytes_b = p_b.read_bytes()
        assert bytes_a == bytes_b
        assert b"\r\n" not in bytes_a

    with paths_a[0].open("r", encoding="utf-8", newline="") as fh:
        pl_reader = csv.DictReader(fh)
        assert pl_reader.fieldnames == EXPECTED_PUNCH_LIST_COLUMNS
        pl_rows = list(pl_reader)

    with paths_a[1].open("r", encoding="utf-8", newline="") as fh:
        att_reader = csv.DictReader(fh)
        assert att_reader.fieldnames == EXPECTED_ATTESTATIONS_COLUMNS
        att_rows = list(att_reader)

    assert len(pl_rows) == 5
    assert [r["entry_id"] for r in pl_rows] == [
        "CHK-0002",
        "CHK-0001",
        "CHK-0003",
        "CHK-0004",
        "CHK-0005",
    ]

    for split_path, (status_val, filename, cols) in zip(
        paths_a[2:], SPLIT_STATUS_SPECS, strict=True
    ):
        assert split_path.name == filename
        with split_path.open("r", encoding="utf-8", newline="") as fh:
            split_reader = csv.DictReader(fh)
            assert split_reader.fieldnames == list(cols)
            split_rows = list(split_reader)
        expected_ids = [r["entry_id"] for r in pl_rows if r["status"] == status_val.value]
        assert [r["entry_id"] for r in split_rows] == expected_ids
        assert len(split_rows) == 1

    pl_by_id = {r["entry_id"]: r for r in pl_rows}
    for row in pl_rows:
        assert row["is_reconstructed"] in {"true", "false"}
        assert row["base_root_on_wiki"] in {"true", "false"}
        if row["is_reconstructed"] == "true":
            assert row["lemma"].startswith("*")
        else:
            assert not row["lemma"].startswith("*")

    assert pl_by_id["CHK-0001"]["redlink_titles"] == "Jaraagaha; Sahtha reshme noqadhakaa"
    assert pl_by_id["CHK-0001"]["alternate_hypotheses"] == "jar (Noun, 0.35); jaraka (Verb, 0.40)"
    assert pl_by_id["CHK-0001"]["confidence"] == "0.8750"
    assert pl_by_id["CHK-0001"]["inferred_meaning"] == "*to speak"
    assert pl_by_id["CHK-0002"]["inferred_meaning"] == "*to learn"
    assert pl_by_id["CHK-0003"]["inferred_meaning"] == "*work"
    assert pl_by_id["CHK-0004"]["inferred_meaning"] == "*to listen"
    assert pl_by_id["CHK-0005"]["inferred_meaning"] == "water"
    assert pl_by_id["CHK-0002"]["attested_forms"] == "hajaagaha; hajaga"
    assert pl_by_id["CHK-0002"]["sample_cue_ids"] == "CUE_1; CUE_2"

    for att in att_rows:
        assert att["entry_id"] in pl_by_id
        assert att["lemma"] == pl_by_id[att["entry_id"]]["lemma"]

    empty_dir = tmp_path / "empty"
    empty_paths = exporter.export([], [], empty_dir)
    assert [p.name for p in empty_paths] == EXPECTED_ALL_EXPORTED_FILES
    assert empty_paths[0].read_text(encoding="utf-8").strip() == ",".join(
        EXPECTED_PUNCH_LIST_COLUMNS
    )
    assert empty_paths[1].read_text(encoding="utf-8").strip() == ",".join(
        EXPECTED_ATTESTATIONS_COLUMNS
    )
    for split_path, (_status_val, _filename, cols) in zip(
        empty_paths[2:], SPLIT_STATUS_SPECS, strict=True
    ):
        assert split_path.read_text(encoding="utf-8").strip() == ",".join(cols)

    # Edge cases: EXISTING_LEMMA_INFLECTION without wiki gloss gets '*', empty stays ''
    edge_entries = [
        PunchListEntry(
            entry_id="CHK-0010",
            status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
            lemma="shuna",
            is_reconstructed=False,
            pos="Verb",
            inferred_meaning="to sing",
            meaning_from_wiki=False,
        ),
        PunchListEntry(
            entry_id="CHK-0011",
            status=ClassificationStatus.UNATTESTED_IN_SCRIPTS,
            lemma="qelzzor",
            is_reconstructed=False,
            pos="",
            inferred_meaning="",
            meaning_from_wiki=False,
        ),
    ]
    edge_paths = exporter.export(edge_entries, [], tmp_path / "edge")
    with edge_paths[0].open("r", encoding="utf-8", newline="") as fh:
        edge_rows = {r["entry_id"]: r for r in csv.DictReader(fh)}
    assert edge_rows["CHK-0010"]["inferred_meaning"] == "*to sing"
    assert edge_rows["CHK-0011"]["inferred_meaning"] == ""


def test_run_audit_and_export_accepts_custom_exporter(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    captured: dict[str, object] = {}

    class MemoryExporter:
        def export(
            self,
            entries: Sequence[PunchListEntry],
            attestations: Sequence[AttestationRecord],
            output_dir: Path,
        ) -> list[Path]:
            captured["entries"] = list(entries)
            captured["attestations"] = list(attestations)
            marker = output_dir / "custom.txt"
            output_dir.mkdir(parents=True, exist_ok=True)
            marker.write_text("ok\n", encoding="utf-8")
            return [marker]

    custom_exp = MemoryExporter()
    assert isinstance(custom_exp, Exporter)

    httpx_mock.add_response(url=f"{BASE_URL}/Dune:_Part_Two_dialogue", text=_DIALOGUE_HTML)
    httpx_mock.add_response(url=f"{BASE_URL}/Ekkera", text=_read_fixture("ekkera.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Ekkeri", text=_EKKERI_HTML)
    httpx_mock.add_response(url=f"{BASE_URL}/Leki", text=_read_fixture("leki.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Shuna", text=_read_fixture("shuna.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Zama", text=_read_fixture("zama.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Jara", text=_JARA_HTML)
    httpx_mock.add_response(url=f"{BASE_URL}/Kali", text=_read_fixture("kali.html"))
    httpx_mock.add_response(url=f"{BASE_URL}/Zeyasha", text=_ZEYASHA_HTML)
    httpx_mock.add_callback(
        lambda request: httpx.Response(status_code=404, text="Not Found"),
        is_reusable=True,
        is_optional=True,
    )

    cues, script_stats = parse_configured_scripts(use_cache=True)
    with WikiClient(cache_dir=tmp_path / "cache", requests_per_second=0) as client:
        entries, attestations, _, written = run_audit_and_export(
            output_dir=tmp_path / "custom_out",
            exporter=custom_exp,
            wiki_client=client,
            cues=cues,
            script_stats=script_stats,
        )

    assert written == [tmp_path / "custom_out" / "custom.txt"]
    assert captured["entries"] == entries
    assert captured["attestations"] == attestations


def test_cli_help_and_parse_scripts_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()

    help_res = runner.invoke(app, ["--help"])
    assert help_res.exit_code == 0
    for cmd in ("run", "inspect", "parse-scripts"):
        assert cmd in help_res.output

    stats_res = runner.invoke(app, ["parse-scripts", "--stats"])
    assert stats_res.exit_code == 0
    assert "dune1" in stats_res.output
    assert "dune2" in stats_res.output
    assert "24" in stats_res.output
    assert "155" in stats_res.output
    assert "VOICE COMMANDS" in stats_res.output

    dump_path = tmp_path / "nested" / "cues.json"
    dump_res = runner.invoke(app, ["parse-scripts", "--dump-json", str(dump_path)])
    assert dump_res.exit_code == 0
    assert dump_path.is_file()
    payload = json.loads(dump_path.read_text(encoding="utf-8"))
    assert len(payload["stats"]) == 2
    assert len(payload["cues"]) == 179

    # Warning path when a cue is missing phonetic or literal lines
    warn_cue = ScriptCue(
        cue_id="WARN_CUE_01",
        script_id="dune2",
        scene_heading="TEST",
        speaker="STILGAR",
        translation_lines=["Kala."],
        phonetic_lines=[],
        literal_gloss="",
        english_line="Mother.",
    )
    warn_stats = ScriptParseStats(
        script_id="dune2",
        pdf_path="test.pdf",
        total_blocks=1,
        retained_cues=1,
        total_tokens=1,
        unique_tokens=1,
        cues_missing_phonetic=1,
        cues_missing_literal=1,
    )
    monkeypatch.setattr(
        "chakobsa_tools.cli.parse_configured_scripts",
        lambda *_args, **_kwargs: ([warn_cue], [warn_stats]),
    )
    warn_res = runner.invoke(app, ["parse-scripts", "--stats"])
    assert warn_res.exit_code == 0
    assert "Warning:" in warn_res.output
    assert "dune2:WARN_CUE_01" in warn_res.output


def test_cli_inspect_offline_cached_and_uncached(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    runner = CliRunner()
    wiki_cache_dir = tmp_path / "wiki_cache"
    _populate_offline_wiki_cache(wiki_cache_dir, httpx_mock)
    cfg_path = _write_temp_sources_toml(tmp_path, wiki_cache_dir)

    res_cached = runner.invoke(
        app,
        ["inspect", "jaraagaha", "--offline", "--config", str(cfg_path)],
    )
    assert res_cached.exit_code == 0
    assert "*jaraga" in res_cached.output
    assert "MISSING_DERIVED_LEMMA" in res_cached.output
    assert "to speak" in res_cached.output
    assert "jara" in res_cached.output
    assert "-g" in res_cached.output

    empty_cache = tmp_path / "empty_wiki_cache"
    empty_cfg = _write_temp_sources_toml(tmp_path / "empty_cfg", empty_cache)
    res_uncached = runner.invoke(
        app,
        ["inspect", "jaraagaha", "--offline", "--config", str(empty_cfg)],
    )
    assert res_uncached.exit_code == 0
    assert "cache_miss" in res_uncached.output
    assert "jaraga" in res_uncached.output


def test_cli_run_offline_and_determinism(tmp_path: Path, httpx_mock: HTTPXMock) -> None:
    runner = CliRunner()
    wiki_cache_dir = tmp_path / "wiki_cache"
    _populate_offline_wiki_cache(wiki_cache_dir, httpx_mock)
    cfg_path = _write_temp_sources_toml(tmp_path, wiki_cache_dir)

    out_1 = tmp_path / "out_1"
    out_2 = tmp_path / "out_2"

    res_1 = runner.invoke(
        app,
        ["run", "--offline", "--config", str(cfg_path), "--output-dir", str(out_1)],
    )
    assert res_1.exit_code == 0
    norm_out_1 = " ".join(res_1.output.split())
    assert "Chakobsa Audit Summary" in norm_out_1
    assert "Classification Status Breakdown" in norm_out_1
    assert "Ignored Tokens by Category" in norm_out_1
    assert "Exported 7 file(s)" in norm_out_1
    for fname in EXPECTED_ALL_EXPORTED_FILES:
        assert (out_1 / fname).is_file()

    res_2 = runner.invoke(
        app,
        ["run", "--offline", "--config", str(cfg_path), "--output-dir", str(out_2)],
    )
    assert res_2.exit_code == 0

    for fname in EXPECTED_ALL_EXPORTED_FILES:
        assert (out_1 / fname).read_bytes() == (out_2 / fname).read_bytes()

    pl_1 = out_1 / "master_punch_list.csv"
    att_1 = out_1 / "master_attestations.csv"

    with pl_1.open("r", encoding="utf-8", newline="") as fh:
        pl_reader = csv.DictReader(fh)
        assert pl_reader.fieldnames == EXPECTED_PUNCH_LIST_COLUMNS
        pl_rows = list(pl_reader)

    with att_1.open("r", encoding="utf-8", newline="") as fh:
        att_reader = csv.DictReader(fh)
        assert att_reader.fieldnames == EXPECTED_ATTESTATIONS_COLUMNS
        att_rows = list(att_reader)

    by_lemma = {row["lemma"]: row for row in pl_rows}
    for expected_lemma in ("*jaraga", "hajaga", "*kali", "kalidh", "*kalig", "*kalih"):
        assert expected_lemma in by_lemma

    assert by_lemma["*jaraga"]["status"] == "MISSING_DERIVED_LEMMA"
    assert by_lemma["*jaraga"]["is_reconstructed"] == "true"
    assert by_lemma["*jaraga"]["inferred_meaning"].startswith("*")
    assert by_lemma["hajaga"]["status"] == "MISSING_ROOT"
    assert by_lemma["hajaga"]["is_reconstructed"] == "false"
    assert by_lemma["hajaga"]["inferred_meaning"].startswith("*")
    assert by_lemma["ekkeri"]["status"] == "EXISTING_LEMMA_INFLECTION"
    assert by_lemma["ekkeri"]["inferred_meaning"] == "water"
    assert any("Sahtha reshme noqadhakaa" in r["redlink_titles"] for r in pl_rows)

    pl_ids = {row["entry_id"]: row["lemma"] for row in pl_rows}
    for att in att_rows:
        assert att["entry_id"] in pl_ids
        assert att["lemma"] == pl_ids[att["entry_id"]]

    # Empty offline cache exits cleanly with exit code 1 and readable error
    empty_cfg_dir = tmp_path / "empty_run"
    empty_cfg_dir.mkdir(parents=True, exist_ok=True)
    empty_cfg = _write_temp_sources_toml(empty_cfg_dir, tmp_path / "missing_cache")
    err_res = runner.invoke(
        app,
        ["run", "--offline", "--config", str(empty_cfg), "--output-dir", str(tmp_path / "err_out")],
    )
    assert err_res.exit_code == 1
    assert "Audit run failed:" in err_res.output


def test_cli_run_progress_output_and_quiet_flag(
    tmp_path: Path, httpx_mock: HTTPXMock
) -> None:
    runner = CliRunner()
    wiki_cache_dir = tmp_path / "wiki_cache"
    _populate_offline_wiki_cache(wiki_cache_dir, httpx_mock)
    cfg_path = _write_temp_sources_toml(tmp_path, wiki_cache_dir)

    out_verbose = tmp_path / "out_verbose"
    out_quiet = tmp_path / "out_quiet"

    res_verbose = runner.invoke(
        app,
        ["run", "--offline", "--config", str(cfg_path), "--output-dir", str(out_verbose)],
    )
    assert res_verbose.exit_code == 0
    for marker in ("[1/5]", "[2/5]", "[3/5]", "[4/5]", "[5/5]"):
        assert marker in res_verbose.output
    assert "Harvested" in res_verbose.output
    assert "Probed" in res_verbose.output

    res_quiet = runner.invoke(
        app,
        [
            "run",
            "--offline",
            "--quiet",
            "--config",
            str(cfg_path),
            "--output-dir",
            str(out_quiet),
        ],
    )
    assert res_quiet.exit_code == 0
    for marker in ("[1/5]", "[2/5]", "[3/5]", "[4/5]", "[5/5]"):
        assert marker not in res_quiet.output
    assert "Chakobsa Audit Summary" in " ".join(res_quiet.output.split())

    for fname in EXPECTED_ALL_EXPORTED_FILES:
        assert (out_verbose / fname).read_bytes() == (out_quiet / fname).read_bytes()
