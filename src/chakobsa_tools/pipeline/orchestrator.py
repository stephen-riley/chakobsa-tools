"""End-to-end deterministic Chakobsa audit orchestrator and single-token inspector."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from chakobsa_tools.config import (
    GrammarRules,
    IgnoreWordsConfig,
    SourcesConfig,
    load_grammar_rules,
    load_ignore_words,
    load_sources_config,
)
from chakobsa_tools.exporters import CsvExporter, Exporter
from chakobsa_tools.models import (
    AttestationRecord,
    AuditRunStats,
    ClassificationStatus,
    DialogueScrapeResult,
    MorphHypothesis,
    PeeledCandidate,
    PunchListEntry,
    RootModifierGuess,
    ScriptCue,
    ScriptParseStats,
    WikiParadigmForm,
)
from chakobsa_tools.morphology.affix_peeler import peel_affixes
from chakobsa_tools.morphology.root_modifiers import decompose_lemma
from chakobsa_tools.pipeline.matcher import (
    AMBIGUITY_SCORE_MARGIN,
    LEXICAL_POS,
    LOW_ALIGNMENT_CONFIDENCE,
    TokenAttestationDetail,
    TokenWikiProbeResult,
    _lookup_corpus_occurrences,
    _pos_compatible,
    analyze_occurrences,
    check_ignored_token,
    classify_redlink_batch,
    harvest_dialogue_paradigms,
    infer_script_pos,
    match_paradigm_index,
    probe_base_roots,
    probe_wiki_entry,
)
from chakobsa_tools.scripts.gloss_aligner import (
    aggregate_glosses,
    align_occurrence,
    build_known_gloss_map,
)
from chakobsa_tools.scripts.pdf_parser import parse_configured_scripts
from chakobsa_tools.scripts.tokenizer import CorpusIndex, build_corpus_index, normalize_key
from chakobsa_tools.wiki.client import WikiClient
from chakobsa_tools.wiki.dialogue_scraper import scrape_configured_dialogue_pages
from chakobsa_tools.wiki.entry_parser import WikiParadigmIndex

STATUS_PRIORITY: dict[ClassificationStatus, int] = {
    ClassificationStatus.MISSING_ROOT: 0,
    ClassificationStatus.MISSING_DERIVED_LEMMA: 1,
    ClassificationStatus.POS_COLLISION: 2,
    ClassificationStatus.NEEDS_REVIEW: 3,
    ClassificationStatus.UNATTESTED_IN_SCRIPTS: 4,
    ClassificationStatus.EXISTING_LEMMA_INFLECTION: 5,
}


@dataclass
class TokenInspection:
    """Detailed single-token diagnostic produced by `inspect_token`."""

    surface: str
    normalized: str
    ignored_category: str | None = None
    peeled_candidates: list[PeeledCandidate] = field(default_factory=list)
    paradigm_matches: list[WikiParadigmForm] = field(default_factory=list)
    hypotheses: list[MorphHypothesis] = field(default_factory=list)
    root_modifier_guesses: list[RootModifierGuess] = field(default_factory=list)
    wiki_probes: list[TokenWikiProbeResult] = field(default_factory=list)
    attestations: list[TokenAttestationDetail] = field(default_factory=list)
    inferred_meaning: str = ""
    proposed_entry: PunchListEntry | None = None


def _resolve_configs(
    sources_config: SourcesConfig | None,
    ignore_words: IgnoreWordsConfig | None,
    grammar_rules: GrammarRules | None,
) -> tuple[SourcesConfig, IgnoreWordsConfig, GrammarRules]:
    return (
        sources_config if sources_config is not None else load_sources_config(),
        ignore_words if ignore_words is not None else load_ignore_words(),
        grammar_rules if grammar_rules is not None else load_grammar_rules(),
    )


def _load_corpus(
    *,
    sources_cfg: SourcesConfig,
    cues: Sequence[ScriptCue] | None,
    script_stats: Sequence[ScriptParseStats] | None,
    base_dir: Path | None,
    use_script_cache: bool,
) -> tuple[CorpusIndex, list[ScriptParseStats]]:
    if cues is not None:
        resolved_cues = list(cues)
        resolved_stats = list(script_stats) if script_stats is not None else []
    else:
        resolved_cues, resolved_stats = parse_configured_scripts(
            sources_cfg.scripts,
            base_dir=base_dir,
            use_cache=use_script_cache,
        )
    return build_corpus_index(resolved_cues), resolved_stats


def _make_wiki_client(
    sources_cfg: SourcesConfig,
    *,
    offline: bool,
    refresh_cache: bool,
    base_dir: Path | None,
) -> WikiClient:
    raw_cache = Path(sources_cfg.wiki.cache_dir)
    if not raw_cache.is_absolute() and base_dir is not None:
        raw_cache = base_dir / raw_cache
    return WikiClient(
        sources_cfg.wiki,
        cache_dir=raw_cache,
        offline=offline,
        refresh_cache=refresh_cache,
    )


def run_audit(
    *,
    sources_config: SourcesConfig | None = None,
    ignore_words: IgnoreWordsConfig | None = None,
    grammar_rules: GrammarRules | None = None,
    dialogue_urls: Sequence[str] | None = None,
    offline: bool = False,
    refresh_cache: bool = False,
    wiki_client: WikiClient | None = None,
    cues: Sequence[ScriptCue] | None = None,
    script_stats: Sequence[ScriptParseStats] | None = None,
    scrape_results: Sequence[DialogueScrapeResult] | None = None,
    paradigm_index: WikiParadigmIndex | None = None,
    base_dir: Path | None = None,
    use_script_cache: bool = True,
    allow_probe_cache_miss: bool = False,
    progress_callback: Callable[[str], None] | None = None,
) -> tuple[list[PunchListEntry], list[AttestationRecord], AuditRunStats]:
    """Run the full deterministic Chakobsa audit pipeline and return sorted entries & stats."""
    def _emit(msg: str) -> None:
        if progress_callback is not None:
            progress_callback(msg)

    sources_cfg, ignore_cfg, rules = _resolve_configs(
        sources_config, ignore_words, grammar_rules
    )
    _emit("[1/5] Loading and parsing configured scripts...")
    corpus_index, parsed_stats = _load_corpus(
        sources_cfg=sources_cfg,
        cues=cues,
        script_stats=script_stats,
        base_dir=base_dir,
        use_script_cache=use_script_cache,
    )
    _emit(
        f"[1/5] Loaded {len(corpus_index.cues)} cues "
        f"({len(corpus_index.primary)} unique surface keys)."
    )

    owns_client = wiki_client is None
    client = (
        wiki_client
        if wiki_client is not None
        else _make_wiki_client(
            sources_cfg,
            offline=offline,
            refresh_cache=refresh_cache,
            base_dir=base_dir,
        )
    )

    try:
        target_urls = (
            list(dialogue_urls)
            if dialogue_urls is not None
            else list(sources_cfg.wiki.dialogue_urls)
        )
        _emit(f"[2/5] Scraping {len(target_urls)} dialogue page(s)...")
        resolved_scrapes = (
            list(scrape_results)
            if scrape_results is not None
            else scrape_configured_dialogue_pages(client, target_urls)
        )
        _emit(
            f"[2/5] Found {sum(len(s.red_links) for s in resolved_scrapes)} red links and "
            f"{len({t for s in resolved_scrapes for t in s.seed_blue_titles})} seed blue pages."
        )
        _emit("[3/5] Harvesting seed blue wiki pages and form-of targets...")
        p_idx, seed_blue_count = harvest_dialogue_paradigms(
            client,
            resolved_scrapes,
            form_of_max_depth=sources_cfg.wiki.form_of_max_depth,
            index=paradigm_index,
            progress_callback=progress_callback,
        )

        _emit("[4/5] Classifying red-linked tokens and probing wiki candidates...")
        classified, ignored_by_category, total_red_links, unique_red_tokens = (
            classify_redlink_batch(
                resolved_scrapes,
                corpus_index,
                p_idx,
                client,
                ignore_cfg,
                rules,
                allow_probe_cache_miss=allow_probe_cache_miss or offline,
                progress_callback=progress_callback,
            )
        )
    finally:
        if owns_client:
            client.close()

    classified.sort(
        key=lambda pair: (
            STATUS_PRIORITY[pair[0].status],
            -pair[0].attestation_count,
            pair[0].lemma.lstrip("*").lower(),
            pair[0].lemma.lower(),
            pair[0].pos.lower(),
        )
    )

    entries: list[PunchListEntry] = []
    attestations: list[AttestationRecord] = []
    status_counts: dict[str, int] = {}

    for idx, (entry, entry_atts) in enumerate(classified, start=1):
        entry_id = f"CHK-{idx:04d}"
        entry.entry_id = entry_id
        entries.append(entry)
        status_counts[entry.status.value] = status_counts.get(entry.status.value, 0) + 1

        sorted_atts = sorted(
            entry_atts,
            key=lambda att: (att.script_id, att.cue_id, att.surface_token.lower()),
        )
        for att in sorted_atts:
            att.entry_id = entry_id
            att.lemma = entry.lemma
            attestations.append(att)

    _emit(
        f"[4/5] Classified {len(entries)} punch-list entries "
        f"({len(attestations)} attestations)."
    )

    run_stats = AuditRunStats(
        total_red_links=total_red_links,
        unique_red_tokens=unique_red_tokens,
        seed_blue_pages=seed_blue_count,
        harvested_paradigm_forms=p_idx.total_forms,
        ignored_by_category=dict(sorted(ignored_by_category.items())),
        status_counts=status_counts,
        wiki_cache_hits=client.cache_hits,
        wiki_cache_misses=client.cache_misses,
        script_stats=parsed_stats,
    )
    return entries, attestations, run_stats


def run_audit_and_export(
    output_dir: Path | str,
    *,
    exporter: Exporter | None = None,
    sources_config: SourcesConfig | None = None,
    ignore_words: IgnoreWordsConfig | None = None,
    grammar_rules: GrammarRules | None = None,
    dialogue_urls: Sequence[str] | None = None,
    offline: bool = False,
    refresh_cache: bool = False,
    wiki_client: WikiClient | None = None,
    cues: Sequence[ScriptCue] | None = None,
    script_stats: Sequence[ScriptParseStats] | None = None,
    scrape_results: Sequence[DialogueScrapeResult] | None = None,
    paradigm_index: WikiParadigmIndex | None = None,
    base_dir: Path | None = None,
    use_script_cache: bool = True,
    allow_probe_cache_miss: bool = False,
    progress_callback: Callable[[str], None] | None = None,
) -> tuple[list[PunchListEntry], list[AttestationRecord], AuditRunStats, list[Path]]:
    """Run the full audit pipeline and write outputs via a pluggable `Exporter`."""
    entries, attestations, run_stats = run_audit(
        sources_config=sources_config,
        ignore_words=ignore_words,
        grammar_rules=grammar_rules,
        dialogue_urls=dialogue_urls,
        offline=offline,
        refresh_cache=refresh_cache,
        wiki_client=wiki_client,
        cues=cues,
        script_stats=script_stats,
        scrape_results=scrape_results,
        paradigm_index=paradigm_index,
        base_dir=base_dir,
        use_script_cache=use_script_cache,
        allow_probe_cache_miss=allow_probe_cache_miss,
        progress_callback=progress_callback,
    )
    out_path = Path(output_dir)
    if progress_callback is not None:
        progress_callback(f"[5/5] Exporting results to {out_path}...")
    active_exporter: Exporter = exporter if exporter is not None else CsvExporter()
    written_paths = active_exporter.export(entries, attestations, out_path)
    if progress_callback is not None:
        progress_callback(f"[5/5] Exported {len(written_paths)} file(s) to {out_path}.")
    return entries, attestations, run_stats, written_paths


def inspect_token(
    surface: str,
    *,
    sources_config: SourcesConfig | None = None,
    ignore_words: IgnoreWordsConfig | None = None,
    grammar_rules: GrammarRules | None = None,
    offline: bool = False,
    refresh_cache: bool = False,
    wiki_client: WikiClient | None = None,
    cues: Sequence[ScriptCue] | None = None,
    corpus_index: CorpusIndex | None = None,
    paradigm_index: WikiParadigmIndex | None = None,
    harvest_dialogue: bool = False,
    base_dir: Path | None = None,
    use_script_cache: bool = True,
) -> TokenInspection:
    """Run a full single-token morphological, gloss, and wiki-probe diagnostic."""
    sources_cfg, ignore_cfg, rules = _resolve_configs(
        sources_config, ignore_words, grammar_rules
    )
    norm = normalize_key(surface)
    ignored_cat = check_ignored_token(norm, ignore_cfg, rules)
    peeled_candidates = peel_affixes(norm, rules)

    if corpus_index is None:
        corpus_index, _ = _load_corpus(
            sources_cfg=sources_cfg,
            cues=cues,
            script_stats=None,
            base_dir=base_dir,
            use_script_cache=use_script_cache,
        )

    p_idx = paradigm_index if paradigm_index is not None else WikiParadigmIndex()

    owns_client = wiki_client is None
    client = (
        wiki_client
        if wiki_client is not None
        else _make_wiki_client(
            sources_cfg,
            offline=offline,
            refresh_cache=refresh_cache,
            base_dir=base_dir,
        )
    )

    wiki_probes: list[TokenWikiProbeResult] = []
    paradigm_matches: list[WikiParadigmForm] = []
    attestations: list[TokenAttestationDetail] = []
    hypotheses: list[MorphHypothesis] = []
    root_guesses: list[RootModifierGuess] = []
    proposed_entry: PunchListEntry | None = None
    inferred_meaning = ""

    try:
        if harvest_dialogue:
            scrapes = scrape_configured_dialogue_pages(client, sources_cfg.wiki.dialogue_urls)
            harvest_dialogue_paradigms(
                client,
                scrapes,
                form_of_max_depth=sources_cfg.wiki.form_of_max_depth,
                index=p_idx,
            )

        known_glosses = build_known_gloss_map(p_idx)
        occurrences = _lookup_corpus_occurrences(norm, corpus_index)
        cue_cache: dict[str, dict[tuple[int, int], object]] = {}
        aligned_glosses = [
            align_occurrence(
                occ,
                known_glosses=known_glosses,
                cue_cache=cue_cache,  # type: ignore[arg-type]
            )
            for occ in occurrences
        ]
        attestations = [
            TokenAttestationDetail(occurrence=occ, aligned_gloss=aligned)
            for occ, aligned in zip(occurrences, aligned_glosses, strict=True)
        ]

        hypotheses = analyze_occurrences(
            norm,
            occurrences,
            aligned_glosses,
            corpus_index,
            p_idx,
            rules,
            cue_cache=cue_cache,  # type: ignore[arg-type]
        )

        paradigm_hit = match_paradigm_index(norm, p_idx, rules)
        if paradigm_hit is not None:
            paradigm_matches = list(paradigm_hit[1])

        if paradigm_hit is not None:
            matched_form = paradigm_matches[0]
            script_pos = infer_script_pos(occurrences, aligned_glosses, p_idx, rules)
            compat = [f for f in paradigm_matches if _pos_compatible(f.pos, script_pos)]
            if compat:
                chosen = compat[0]
                wiki_entry = p_idx.get_entry(chosen.lemma)
                has_wiki_defs = bool(
                    wiki_entry
                    and wiki_entry.pos_sections
                    and wiki_entry.pos_sections[0].definitions
                )
                from_wiki = bool(has_wiki_defs and wiki_entry is not None)
                inferred_meaning = (
                    "; ".join(wiki_entry.pos_sections[0].definitions[:2])
                    if from_wiki and wiki_entry is not None
                    else aggregate_glosses(aligned_glosses, chosen.pos)[0]
                )
                proposed_entry = PunchListEntry(
                    entry_id="INSPECT",
                    status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
                    lemma=chosen.lemma,
                    is_reconstructed=False,
                    pos=chosen.pos,
                    inferred_meaning=inferred_meaning,
                    meaning_from_wiki=from_wiki,
                    attested_forms=[norm],
                    attestation_count=len(occurrences),
                    confidence=0.95,
                    sample_cue_ids=sorted({o.cue.cue_id for o in occurrences})[:5],
                )
            else:
                inferred_meaning, _ = aggregate_glosses(
                    aligned_glosses, script_pos or matched_form.pos
                )
                is_reconstructed = not corpus_index.has_exact(matched_form.lemma)
                proposed_entry = PunchListEntry(
                    entry_id="INSPECT",
                    status=ClassificationStatus.POS_COLLISION,
                    lemma=f"*{matched_form.lemma}" if is_reconstructed else matched_form.lemma,
                    is_reconstructed=is_reconstructed,
                    pos=script_pos or matched_form.pos,
                    inferred_meaning=inferred_meaning,
                    meaning_from_wiki=False,
                    collision_wiki_page=matched_form.source_url,
                    attested_forms=[norm],
                    attestation_count=len(occurrences),
                    confidence=0.80,
                    sample_cue_ids=sorted({o.cue.cue_id for o in occurrences})[:5],
                )
        elif not occurrences:
            if hypotheses:
                top_h = hypotheses[0]
                root_guesses = list(top_h.root_modifier_guesses)
            proposed_entry = PunchListEntry(
                entry_id="INSPECT",
                status=ClassificationStatus.UNATTESTED_IN_SCRIPTS,
                lemma=norm,
                is_reconstructed=False,
                pos="",
                meaning_from_wiki=False,
                attestation_count=0,
                confidence=0.0,
            )
        else:
            top_h = hypotheses[0] if hypotheses else None
            bare_lemma = top_h.lemma if top_h is not None else norm
            pos = top_h.pos if top_h is not None else ""
            root_guesses = (
                list(top_h.root_modifier_guesses)
                if top_h is not None
                else decompose_lemma(bare_lemma, pos, rules)
            )
            is_reconstructed = not corpus_index.has_exact(bare_lemma)
            display_lemma = f"*{bare_lemma}" if is_reconstructed else bare_lemma
            inferred_meaning, gloss_conf = aggregate_glosses(aligned_glosses, pos)

            lemma_entry, lemma_missed = probe_wiki_entry(
                client,
                bare_lemma,
                p_idx,
                allow_cache_miss=offline,
                follow_form_of=True,
            )
            wiki_probes.append(
                TokenWikiProbeResult(
                    queried_title=bare_lemma,
                    role="candidate_lemma",
                    entry=lemma_entry,
                    cache_miss=lemma_missed,
                )
            )

            if lemma_entry is not None and lemma_entry.exists_in_chakobsa:
                lexical_secs = [
                    sec for sec in lemma_entry.pos_sections if sec.pos in LEXICAL_POS
                ]
                compat_secs = [
                    sec for sec in lexical_secs if _pos_compatible(sec.pos, pos or None)
                ]
                if compat_secs:
                    sec = compat_secs[0]
                    resolved_lemma = (
                        normalize_key(sec.form_of_target)
                        if sec.form_of_target
                        else lemma_entry.canonical_lemma
                    )
                    from_wiki = bool(sec.definitions and not sec.form_of_target)
                    if from_wiki:
                        inferred_meaning = "; ".join(sec.definitions[:2])
                    proposed_entry = PunchListEntry(
                        entry_id="INSPECT",
                        status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
                        lemma=resolved_lemma,
                        is_reconstructed=False,
                        pos=sec.pos,
                        inferred_meaning=inferred_meaning,
                        meaning_from_wiki=from_wiki,
                        attested_forms=[norm],
                        attestation_count=len(occurrences),
                        confidence=max(top_h.score if top_h else 0.0, 0.85),
                        sample_cue_ids=sorted({o.cue.cue_id for o in occurrences})[:5],
                    )
                elif lexical_secs:
                    proposed_entry = PunchListEntry(
                        entry_id="INSPECT",
                        status=ClassificationStatus.POS_COLLISION,
                        lemma=display_lemma,
                        is_reconstructed=is_reconstructed,
                        pos=pos or lexical_secs[0].pos,
                        inferred_meaning=inferred_meaning,
                        meaning_from_wiki=False,
                        collision_wiki_page=lemma_entry.source_url,
                        attested_forms=[norm],
                        attestation_count=len(occurrences),
                        confidence=top_h.score if top_h else 0.0,
                        sample_cue_ids=sorted({o.cue.cue_id for o in occurrences})[:5],
                    )

            if proposed_entry is None:
                suspected_root, root_mod, base_on_wiki, base_gloss, root_probes = (
                    probe_base_roots(
                        client,
                        bare_lemma,
                        pos,
                        p_idx,
                        rules,
                        allow_cache_miss=offline,
                    )
                )
                wiki_probes.extend(root_probes)

                top_score = top_h.score if top_h else 0.0
                alt_hyps = [
                    h for h in hypotheses[1:] if (h.lemma, h.pos) != (bare_lemma, pos)
                ]
                is_ambig = bool(
                    alt_hyps and round(top_score - alt_hyps[0].score, 4) <= AMBIGUITY_SCORE_MARGIN
                )
                mean_align = (
                    sum(g.confidence for g in aligned_glosses) / len(aligned_glosses)
                    if aligned_glosses
                    else 0.0
                )
                is_low_conf = (top_h is None or not top_h.round_trip_verified) and (
                    mean_align < LOW_ALIGNMENT_CONFIDENCE
                )
                if is_ambig or is_low_conf:
                    status = ClassificationStatus.NEEDS_REVIEW
                elif base_on_wiki:
                    status = ClassificationStatus.MISSING_DERIVED_LEMMA
                else:
                    status = ClassificationStatus.MISSING_ROOT

                proposed_entry = PunchListEntry(
                    entry_id="INSPECT",
                    status=status,
                    lemma=display_lemma,
                    is_reconstructed=is_reconstructed,
                    pos=pos,
                    inferred_meaning=inferred_meaning,
                    meaning_from_wiki=False,
                    suspected_base_root=suspected_root,
                    root_modifier=root_mod,
                    base_root_on_wiki=base_on_wiki,
                    base_root_wiki_gloss=base_gloss,
                    attested_forms=[norm],
                    alternate_hypotheses=sorted(
                        f"{h.lemma} ({h.pos}, {h.score:.2f})" for h in alt_hyps[:3]
                    ),
                    attestation_count=len(occurrences),
                    confidence=round(0.6 * top_score + 0.4 * gloss_conf, 4)
                    if top_h and top_h.round_trip_verified
                    else round(mean_align, 4),
                    sample_cue_ids=sorted({o.cue.cue_id for o in occurrences})[:5],
                )
    finally:
        if owns_client:
            client.close()

    return TokenInspection(
        surface=surface,
        normalized=norm,
        ignored_category=ignored_cat,
        peeled_candidates=peeled_candidates,
        paradigm_matches=paradigm_matches,
        hypotheses=hypotheses,
        root_modifier_guesses=root_guesses,
        wiki_probes=wiki_probes,
        attestations=attestations,
        inferred_meaning=inferred_meaning,
        proposed_entry=proposed_entry,
    )
