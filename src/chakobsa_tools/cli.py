"""Typer and Rich CLI entrypoint (`chakobsa-audit`) for chakobsa-tools."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from chakobsa_tools.config import SourcesConfig, load_sources_config
from chakobsa_tools.exporters import CsvExporter
from chakobsa_tools.models import WikiEntry
from chakobsa_tools.pipeline import (
    STATUS_PRIORITY,
    TokenInspection,
    inspect_token,
    run_audit_and_export,
)
from chakobsa_tools.scripts.pdf_parser import parse_configured_scripts
from chakobsa_tools.wiki.client import CacheMissError, WikiClientError

_DEFAULT_OUTPUT_DIR = Path("output")

app = typer.Typer(
    name="chakobsa-audit",
    help=(
        "Deterministic Chakobsa dialogue audit toolset for Dune scripts "
        "and wiki.languageinvention.com."
    ),
    no_args_is_help=True,
)


def _load_config_or_exit(config: Path | None, err_console: Console) -> SourcesConfig:
    try:
        return load_sources_config(config)
    except (FileNotFoundError, OSError, KeyError, ValueError) as exc:
        err_console.print(f"[red]Configuration error:[/red] {exc}")
        raise typer.Exit(code=1) from exc


def _summarize_wiki_entry(entry: WikiEntry | None, *, cache_miss: bool) -> tuple[str, str, str]:
    if cache_miss:
        return "cache_miss", "", ""
    if entry is None:
        return "none", "", ""
    if entry.status_code == 404:
        return "HTTP 404 (not found)", "", ""
    if not entry.exists_in_chakobsa:
        return f"HTTP {entry.status_code} (no Chakobsa section)", "", ""

    poses = ", ".join(sec.pos for sec in entry.pos_sections) if entry.pos_sections else "-"
    glosses: list[str] = []
    for sec in entry.pos_sections:
        if sec.form_of_target:
            glosses.append(f"form of {sec.form_of_target}")
        elif sec.definitions:
            glosses.append("; ".join(sec.definitions[:2]))
        if len(glosses) >= 2:
            break
    status_text = f"HTTP {entry.status_code} (Chakobsa)"
    return status_text, poses, " | ".join(glosses)


def _render_inspection(inspection: TokenInspection, console: Console) -> None:
    entry = inspection.proposed_entry
    raw_meaning = inspection.inferred_meaning.lstrip("*").strip()
    if raw_meaning and entry is not None and entry.meaning_from_wiki is False:
        display_meaning = f"*{raw_meaning}"
    else:
        display_meaning = raw_meaning or "-"
    summary_lines = [
        f"[bold]Surface:[/bold] {inspection.surface}",
        f"[bold]Normalized:[/bold] {inspection.normalized}",
        f"[bold]Ignored Category:[/bold] {inspection.ignored_category or 'none'}",
        f"[bold]Inferred Meaning:[/bold] {display_meaning}",
    ]
    if entry is not None:
        summary_lines.extend(
            [
                f"[bold]Proposed Status:[/bold] {entry.status.value}",
                f"[bold]Proposed Lemma:[/bold] {entry.lemma or '-'}",
                f"[bold]Reconstructed:[/bold] {'true' if entry.is_reconstructed else 'false'}",
                f"[bold]POS:[/bold] {entry.pos or '-'}",
                f"[bold]Confidence:[/bold] {entry.confidence:.4f}",
            ]
        )
        if entry.suspected_base_root or entry.root_modifier:
            summary_lines.append(
                f"[bold]Base Root / Modifier:[/bold] "
                f"{entry.suspected_base_root or '-'} ({entry.root_modifier or '-'}) "
                f"[on wiki: {'true' if entry.base_root_on_wiki else 'false'}]"
            )
        if entry.base_root_wiki_gloss:
            summary_lines.append(f"[bold]Base Root Gloss:[/bold] {entry.base_root_wiki_gloss}")
        if entry.collision_wiki_page:
            summary_lines.append(f"[bold]Collision Page:[/bold] {entry.collision_wiki_page}")
    console.print(Panel("\n".join(summary_lines), title=f"Inspect: {inspection.surface}"))

    peel_table = Table(title="Affix Peeling Candidates")
    peel_table.add_column("Tier", justify="right")
    peel_table.add_column("Stem")
    peel_table.add_column("Prefixes")
    peel_table.add_column("Suffixes")
    peel_table.add_column("Morph Tags")
    for cand in inspection.peeled_candidates:
        peel_table.add_row(
            str(cand.tier),
            cand.stem,
            ", ".join(cand.prefixes) or "-",
            ", ".join(cand.suffixes) or "-",
            ", ".join(cand.morph_tags) or "-",
        )
    console.print(peel_table)

    if inspection.paradigm_matches:
        para_table = Table(title="Wiki Paradigm Hits")
        para_table.add_column("Lemma")
        para_table.add_column("POS")
        para_table.add_column("Slot")
        para_table.add_column("Surface")
        para_table.add_column("Source URL")
        for form in inspection.paradigm_matches:
            para_table.add_row(
                form.lemma,
                form.pos,
                form.grammatical_slot,
                form.surface,
                form.source_url or "-",
            )
        console.print(para_table)
    else:
        console.print("[dim]Wiki Paradigm Hits: None[/dim]")

    hyp_table = Table(title="De-inflection Hypotheses (Top 10)")
    hyp_table.add_column("#", justify="right")
    hyp_table.add_column("Lemma")
    hyp_table.add_column("POS")
    hyp_table.add_column("Score", justify="right")
    hyp_table.add_column("Round-Trip")
    hyp_table.add_column("Morph Tags")
    hyp_table.add_column("Notes")
    if inspection.hypotheses:
        for idx, hyp in enumerate(inspection.hypotheses[:10], start=1):
            hyp_table.add_row(
                str(idx),
                hyp.lemma,
                hyp.pos,
                f"{hyp.score:.4f}",
                "yes" if hyp.round_trip_verified else "no",
                ", ".join(hyp.morph_tags) or "-",
                hyp.notes or "-",
            )
    else:
        hyp_table.add_row("-", "-", "-", "-", "-", "-", "No morphological hypotheses")
    console.print(hyp_table)

    if inspection.root_modifier_guesses:
        mod_table = Table(title="Root-Modifier Decomposition")
        mod_table.add_column("Modifier")
        mod_table.add_column("Category")
        mod_table.add_column("Bare Root")
        mod_table.add_column("Verb Root")
        mod_table.add_column("Noun Root")
        mod_table.add_column("Gloss Hints")
        for guess in inspection.root_modifier_guesses:
            mod_label = (
                f"-{guess.secondary_modifier}, -{guess.modifier}"
                if guess.secondary_modifier
                else f"-{guess.modifier}"
            )
            mod_table.add_row(
                mod_label,
                guess.category,
                guess.bare_root,
                guess.verb_root,
                guess.noun_root,
                ", ".join(guess.gloss_hints) or "-",
            )
        console.print(mod_table)

    if inspection.wiki_probes:
        probe_table = Table(title="Wiki Probe Results")
        probe_table.add_column("Role")
        probe_table.add_column("Queried Title")
        probe_table.add_column("Outcome")
        probe_table.add_column("Chakobsa POS")
        probe_table.add_column("Gloss Summary")
        for probe in inspection.wiki_probes:
            outcome, poses, gloss_summary = _summarize_wiki_entry(
                probe.entry, cache_miss=probe.cache_miss
            )
            probe_table.add_row(
                probe.role,
                probe.queried_title,
                outcome,
                poses or "-",
                gloss_summary or "-",
            )
        console.print(probe_table)

    if inspection.attestations:
        att_table = Table(title="Script Attestations & Aligned Glosses")
        att_table.add_column("Script")
        att_table.add_column("Cue ID")
        att_table.add_column("Speaker")
        att_table.add_column("Surface")
        att_table.add_column("Aligned Gloss")
        att_table.add_column("Conf", justify="right")
        att_table.add_column("Chakobsa Line")
        att_table.add_column("English Line")
        for detail in inspection.attestations:
            occ = detail.occurrence
            aligned = detail.aligned_gloss
            att_table.add_row(
                occ.cue.script_id,
                occ.cue.cue_id,
                occ.cue.speaker,
                occ.surface,
                aligned.aligned_literal_gloss or "-",
                f"{aligned.confidence:.2f}",
                " ".join(occ.cue.translation_lines),
                occ.cue.english_line,
            )
        console.print(att_table)
    else:
        console.print("[dim]Script Attestations: None found in parsed PDFs[/dim]")


@app.command("run")
def run_command(
    url: Annotated[
        list[str] | None,
        typer.Option(
            "--url",
            help="Seed wiki dialogue URL(s); repeatable. Defaults to config/sources.toml.",
        ),
    ] = None,
    output_dir: Annotated[
        Path,
        typer.Option("--output-dir", help="Directory for generated CSV output files."),
    ] = _DEFAULT_OUTPUT_DIR,
    offline: Annotated[
        bool,
        typer.Option("--offline", help="Use only cached wiki responses (zero network requests)."),
    ] = False,
    refresh_cache: Annotated[
        bool,
        typer.Option("--refresh-cache", help="Bypass wiki disk-cache TTL and re-fetch pages."),
    ] = False,
    config: Annotated[
        Path | None,
        typer.Option("--config", help="Path to sources.toml (default: config/sources.toml)."),
    ] = None,
    quiet: Annotated[
        bool,
        typer.Option("--quiet", "-q", help="Suppress live progress updates during the audit run."),
    ] = False,
) -> None:
    """Run the audit pipeline and export master_punch_list.csv + master_attestations.csv."""
    console = Console()
    err_console = Console(stderr=True)
    sources_cfg = _load_config_or_exit(config, err_console)

    def _report_progress(message: str) -> None:
        console.print(f"[dim]{message}[/dim]", highlight=False)
        console.file.flush()

    try:
        entries, attestations, stats, written_paths = run_audit_and_export(
            output_dir=output_dir,
            exporter=CsvExporter(),
            sources_config=sources_cfg,
            dialogue_urls=url or None,
            offline=offline,
            refresh_cache=refresh_cache,
            progress_callback=None if quiet else _report_progress,
        )
    except (CacheMissError, WikiClientError, FileNotFoundError, OSError) as exc:
        err_console.print(f"[red]Audit run failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    summary_table = Table(title="Chakobsa Audit Summary")
    summary_table.add_column("Metric")
    summary_table.add_column("Value", justify="right")
    summary_table.add_row("Total red links", str(stats.total_red_links))
    summary_table.add_row("Unique non-ignored red tokens", str(stats.unique_red_tokens))
    summary_table.add_row("Seed blue pages", str(stats.seed_blue_pages))
    summary_table.add_row("Harvested paradigm forms", str(stats.harvested_paradigm_forms))
    summary_table.add_row("Punch-list entries", str(len(entries)))
    summary_table.add_row("Attestation rows", str(len(attestations)))
    summary_table.add_row("Wiki cache hits", str(stats.wiki_cache_hits))
    summary_table.add_row("Wiki cache misses", str(stats.wiki_cache_misses))
    console.print(summary_table)

    ignored_table = Table(title="Ignored Tokens by Category", min_width=32)
    ignored_table.add_column("Category")
    ignored_table.add_column("Count", justify="right")
    if stats.ignored_by_category:
        for cat, count in sorted(stats.ignored_by_category.items()):
            ignored_table.add_row(cat, str(count))
    ignored_table.add_row("Total ignored", str(sum(stats.ignored_by_category.values())))
    console.print(ignored_table)

    status_table = Table(title="Classification Status Breakdown")
    status_table.add_column("Status")
    status_table.add_column("Count", justify="right")
    for status in sorted(STATUS_PRIORITY, key=lambda s: STATUS_PRIORITY[s]):
        status_table.add_row(status.value, str(stats.status_counts.get(status.value, 0)))
    console.print(status_table)

    out_lines = "\n".join(str(path) for path in written_paths)
    console.print(Panel(out_lines, title="Written Output Files"))


@app.command("inspect")
def inspect_command(
    token: Annotated[str, typer.Argument(help="Chakobsa surface token to diagnose.")],
    offline: Annotated[
        bool,
        typer.Option(
            "--offline",
            help="Do not make network requests; mark uncached wiki probes as cache_miss.",
        ),
    ] = False,
    refresh_cache: Annotated[
        bool,
        typer.Option("--refresh-cache", help="Bypass wiki disk-cache TTL."),
    ] = False,
    config: Annotated[
        Path | None,
        typer.Option("--config", help="Path to sources.toml (default: config/sources.toml)."),
    ] = None,
) -> None:
    """Inspect a single Chakobsa token across affix peeling, morphology, wiki, and scripts."""
    console = Console()
    err_console = Console(stderr=True)
    sources_cfg = _load_config_or_exit(config, err_console)

    try:
        inspection = inspect_token(
            token,
            sources_config=sources_cfg,
            offline=offline,
            refresh_cache=refresh_cache,
        )
    except (WikiClientError, FileNotFoundError, OSError) as exc:
        err_console.print(f"[red]Inspect failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    _render_inspection(inspection, console)


@app.command("parse-scripts")
def parse_scripts_command(
    stats: Annotated[
        bool,
        typer.Option("--stats", help="Display detailed per-script exclusion and token statistics."),
    ] = False,
    dump_json: Annotated[
        Path | None,
        typer.Option("--dump-json", help="Write parsed cues and stats to a JSON file."),
    ] = None,
    config: Annotated[
        Path | None,
        typer.Option("--config", help="Path to sources.toml (default: config/sources.toml)."),
    ] = None,
) -> None:
    """Parse Dune 1 & 2 dialogue PDFs and report retained/excluded cues and tokens."""
    console = Console()
    err_console = Console(stderr=True)
    sources_cfg = _load_config_or_exit(config, err_console)

    try:
        cues, script_stats = parse_configured_scripts(sources_cfg.scripts)
    except (FileNotFoundError, OSError) as exc:
        err_console.print(f"[red]Script parsing failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    summary_table = Table(title="Parsed Script Summary")
    summary_table.add_column("Script ID")
    summary_table.add_column("Total Blocks", justify="right")
    summary_table.add_column("Retained Cues", justify="right")
    summary_table.add_column("Excluded Cues", justify="right")
    summary_table.add_column("Total Tokens", justify="right")
    summary_table.add_column("Unique Tokens", justify="right")
    summary_table.add_column("Missing Phonetic", justify="right")
    summary_table.add_column("Missing Literal", justify="right")

    for s in script_stats:
        excluded_count = sum(s.excluded_by_reason.values())
        summary_table.add_row(
            s.script_id,
            str(s.total_blocks),
            str(s.retained_cues),
            str(excluded_count),
            str(s.total_tokens),
            str(s.unique_tokens),
            str(s.cues_missing_phonetic),
            str(s.cues_missing_literal),
        )
    console.print(summary_table)

    if stats or dump_json is None:
        excl_table = Table(title="Excluded Cues by Reason")
        excl_table.add_column("Script ID")
        excl_table.add_column("Exclusion Reason")
        excl_table.add_column("Count", justify="right")
        has_exclusions = False
        for s in script_stats:
            for reason, count in sorted(s.excluded_by_reason.items()):
                excl_table.add_row(s.script_id, reason, str(count))
                has_exclusions = True
        if not has_exclusions:
            excl_table.add_row("-", "None", "0")
        console.print(excl_table)

    missing_phonetic = [f"{c.script_id}:{c.cue_id}" for c in cues if not c.phonetic_lines]
    missing_literal = [f"{c.script_id}:{c.cue_id}" for c in cues if not c.literal_gloss]
    if missing_phonetic:
        console.print(
            "[yellow]Warning:[/yellow] Cues missing PHONETIC line(s): "
            + ", ".join(missing_phonetic)
        )
    if missing_literal:
        console.print(
            "[yellow]Warning:[/yellow] Cues missing literal gloss line(s): "
            + ", ".join(missing_literal)
        )

    if dump_json is not None:
        dump_json.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "stats": [asdict(s) for s in script_stats],
            "cues": [asdict(c) for c in cues],
        }
        dump_json.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        console.print(f"Wrote {len(cues)} parsed cues to {dump_json}")


if __name__ == "__main__":
    app()
