"""Wiki paradigm harvesting, morphological matching, live probing, and classification."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from chakobsa_tools.config import GrammarRules, IgnoreWordsConfig
from chakobsa_tools.models import (
    AlignedGloss,
    AttestationRecord,
    ClassificationStatus,
    DialogueScrapeResult,
    MorphHypothesis,
    PeeledCandidate,
    PunchListEntry,
    SurfaceOccurrence,
    WikiEntry,
    WikiParadigmForm,
)
from chakobsa_tools.morphology.affix_peeler import peel_affixes
from chakobsa_tools.morphology.deinflector import _peeled_affix_compatible, analyze_token
from chakobsa_tools.morphology.root_modifiers import decompose_lemma
from chakobsa_tools.scripts.gloss_aligner import (
    aggregate_glosses,
    align_cue,
    align_occurrence,
    build_known_gloss_map,
)
from chakobsa_tools.scripts.tokenizer import (
    CorpusIndex,
    normalize_key,
    tokenize_chakobsa,
)
from chakobsa_tools.wiki.client import CacheMissError, WikiClient, build_page_url
from chakobsa_tools.wiki.dialogue_scraper import RedLinkToken, expand_redlink_tokens
from chakobsa_tools.wiki.entry_parser import (
    WikiParadigmIndex,
    fetch_and_parse_entry,
    harvest_entries,
)

LEXICAL_POS = frozenset(
    {
        "Noun",
        "Proper noun",
        "Verb",
        "Adjective",
        "Adverb",
        "Preposition",
        "Postposition",
        "Pronoun",
        "Particle",
        "Conjunction",
        "Interjection",
        "Determiner",
        "Numeral",
        "Phrase",
        "Contraction",
    }
)

AMBIGUITY_SCORE_MARGIN = 0.10
LOW_ALIGNMENT_CONFIDENCE = 0.35

_EXPLICIT_POSS_WORDS = frozenset({"my", "your", "his", "her", "its", "our", "their"})
_NON_PLURAL_GLOSS_WORDS = frozenset(
    {
        "his",
        "its",
        "us",
        "is",
        "was",
        "as",
        "has",
        "this",
        "yes",
        "thus",
        "less",
        "does",
        "goes",
        "lass",
        "series",
        "species",
        "news",
        "chaos",
    }
)
_VERB_GLOSS_PREFIX_RE = re.compile(
    r"^(?:to|he|she|it|i|you|we|they|is|are|was|were|will|shall)[- ]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TokenAttestationDetail:
    """Paired script occurrence and its aligned literal gloss."""

    occurrence: SurfaceOccurrence
    aligned_gloss: AlignedGloss


@dataclass(frozen=True)
class TokenWikiProbeResult:
    """Outcome of probing a single candidate lemma or suspected base root on the wiki."""

    queried_title: str
    role: str
    entry: WikiEntry | None
    cache_miss: bool = False


@dataclass
class _PendingUnmatchedToken:
    norm: str
    redlink_tokens: list[RedLinkToken]
    occurrences: list[SurfaceOccurrence]
    aligned_glosses: list[AlignedGloss]
    hypotheses: list[MorphHypothesis]
    mean_align_conf: float


def check_ignored_token(
    token: str,
    ignore_words: IgnoreWordsConfig,
    rules: GrammarRules,
) -> str | None:
    """Return the ignore category for a token (checking Tier-1 prefix stems & -a/-i nouns)."""
    norm = normalize_key(token)
    if not norm:
        return None

    direct = ignore_words.category_for(norm)
    if direct is not None:
        return direct

    candidate_stems: list[str] = [norm]
    for peeled in peel_affixes(norm, rules):
        if peeled.tier == 1:
            cat = ignore_words.category_for(peeled.stem)
            if cat is not None:
                return cat
            if peeled.stem not in candidate_stems:
                candidate_stems.append(peeled.stem)

    for stem in candidate_stems:
        if len(stem) >= 4 and stem[-1] in {"a", "i"} and len(stem[:-1]) >= 3:
            root = stem[:-1]
            if root in ignore_words.proper_nouns:
                return "proper_nouns"
            if root in ignore_words.loanwords:
                return "loanwords"

    return None


def harvest_dialogue_paradigms(
    client: WikiClient,
    scrape_results: Sequence[DialogueScrapeResult],
    *,
    form_of_max_depth: int | None = None,
    index: WikiParadigmIndex | None = None,
    progress_callback: Callable[[str], None] | None = None,
) -> tuple[WikiParadigmIndex, int]:
    """Harvest all seed blue pages and recursive form-of targets from dialogue scrapes."""
    seed_titles: list[str] = []
    seen: set[str] = set()
    for scrape in scrape_results:
        for title in scrape.seed_blue_titles:
            key = normalize_key(title)
            if key and key not in seen:
                seen.add(key)
                seed_titles.append(title)

    paradigm_index = harvest_entries(
        client,
        seed_titles,
        form_of_max_depth=form_of_max_depth,
        index=index,
        progress_callback=progress_callback,
    )
    return paradigm_index, len(seed_titles)


def probe_wiki_entry(
    client: WikiClient,
    title: str,
    paradigm_index: WikiParadigmIndex,
    *,
    allow_cache_miss: bool = False,
    follow_form_of: bool = True,
) -> tuple[WikiEntry | None, bool]:
    """Fetch (or reuse cached) wiki entry for `title` and register it in `paradigm_index`."""
    existing = paradigm_index.get_entry(title)
    if existing is not None:
        return existing, False

    try:
        entry = fetch_and_parse_entry(client, title)
    except CacheMissError:
        if allow_cache_miss:
            return None, True
        raise

    paradigm_index.add_entry(entry)
    if follow_form_of and entry.exists_in_chakobsa and entry.form_of_targets:
        for target in entry.form_of_targets:
            if paradigm_index.get_entry(target) is None:
                try:
                    target_entry = fetch_and_parse_entry(client, target)
                except CacheMissError:
                    if allow_cache_miss:
                        continue
                    raise
                paradigm_index.add_entry(target_entry)

    return entry, False


_OBLIQUE_HYPHEN_PREFIXES = ("a-", "un-", "um-", "is-", "iz-", "ish-")


def match_paradigm_index(
    token: str,
    paradigm_index: WikiParadigmIndex,
    rules: GrammarRules,
) -> tuple[PeeledCandidate, list[WikiParadigmForm]] | None:
    """Look up a token in `paradigm_index` using strict Tier 0 -> Tier 4 affix peeling."""
    norm = normalize_key(token)
    if not norm:
        return None

    for peeled in peel_affixes(norm, rules):
        matches = paradigm_index.lookup(peeled.stem)
        if (
            peeled.tier == 0
            and peeled.stem.startswith(_OBLIQUE_HYPHEN_PREFIXES)
            and peeled.stem not in paradigm_index.primary
        ):
            matches = [
                form
                for form in matches
                if form.normalized == peeled.stem
                or any(
                    c in form.grammatical_slot.lower()
                    for c in ("allative", "locative", "ablative")
                )
            ]
        compatible = [
            form
            for form in matches
            if form.pos in LEXICAL_POS and _peeled_affix_compatible(peeled, form.pos)
        ]
        if compatible:
            return peeled, compatible

    return None


def _pos_compatible(wiki_pos: str, script_pos: str | None) -> bool:
    if script_pos is None or wiki_pos == script_pos:
        return True
    if {wiki_pos, script_pos} <= {"Adjective", "Adverb"}:
        return True
    if {wiki_pos, script_pos} <= {"Conjunction", "Particle"}:
        return True
    if {wiki_pos, script_pos} <= {"Noun", "Proper noun"}:
        return True
    return wiki_pos == "Pronoun" and script_pos == "Noun"


def _lookup_corpus_occurrences(norm: str, corpus_index: CorpusIndex) -> list[SurfaceOccurrence]:
    occs = corpus_index.lookup(norm, include_variants=True)
    if occs:
        return occs
    if "-" in norm:
        return corpus_index.lookup(norm.replace("-", ""), include_variants=True)
    return []


def infer_script_pos(
    occurrences: Sequence[SurfaceOccurrence],
    aligned_glosses: Sequence[AlignedGloss],
    paradigm_index: WikiParadigmIndex,
    rules: GrammarRules,
) -> str | None:
    """Infer the expected script POS for a token across its occurrences when confident."""
    if not occurrences:
        return None
    votes: dict[str, float] = {}
    for occ, aligned in zip(occurrences, aligned_glosses, strict=False):
        hyps = analyze_token(
            occ.normalized,
            gloss_hint=aligned.aligned_literal_gloss,
            clause_pos=occ.position_in_clause,
            preceding_token=occ.preceding_token,
            rules=rules,
        )
        if not hyps:
            continue
        top = hyps[0]
        if top.score >= 0.65 and (len(hyps) == 1 or (top.score - hyps[1].score) >= 0.05):
            votes[top.pos] = votes.get(top.pos, 0.0) + top.score

    if not votes:
        return None
    ranked = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(ranked) == 1 or (ranked[0][1] - ranked[1][1]) >= 0.05:
        return ranked[0][0]
    return None


def _following_token_is_verb(
    occ: SurfaceOccurrence,
    paradigm_index: WikiParadigmIndex,
    cue_cache: dict[str, dict[tuple[int, int], AlignedGloss]] | None,
) -> bool:
    nxt = occ.following_token
    if not nxt:
        return False
    forms = paradigm_index.lookup(nxt)
    if any(f.pos == "Verb" for f in forms):
        return True
    if not nxt.endswith("a"):
        return False

    cue = occ.cue
    per_cue = cue_cache.get(cue.cue_id) if cue_cache is not None else None
    if per_cue is None:
        aligned_list = align_cue(cue)
        per_cue = {}
        idx = 0
        for l_idx, line in enumerate(cue.translation_lines):
            for tok in tokenize_chakobsa(line):
                if idx < len(aligned_list):
                    per_cue[(l_idx, tok.token_index)] = aligned_list[idx]
                idx += 1
        if cue_cache is not None:
            cue_cache[cue.cue_id] = per_cue

    nxt_aligned = per_cue.get((occ.line_index, occ.token_index + 1))
    if nxt_aligned and nxt_aligned.aligned_literal_gloss:
        gl = nxt_aligned.aligned_literal_gloss.strip()
        if gl and not gl[0].isupper() and "-" not in gl:
            return True
    return False


def _contextually_adjust_hypotheses(
    norm: str,
    occ: SurfaceOccurrence,
    aligned: AlignedGloss,
    hyps: list[MorphHypothesis],
    corpus_index: CorpusIndex,
    paradigm_index: WikiParadigmIndex,
    cue_cache: dict[str, dict[tuple[int, int], AlignedGloss]] | None,
) -> list[MorphHypothesis]:
    """Apply corpus-aware & gloss-consistency scoring adjustments to hypotheses."""
    gloss_raw = aligned.aligned_literal_gloss.strip()
    gloss_words = [w for w in re.split(r"[^a-zA-Z]+", gloss_raw.lower()) if w]
    has_explicit_poss = any(w in _EXPLICIT_POSS_WORDS for w in gloss_words)
    has_explicit_plural = any(
        len(w) > 3
        and w.endswith("s")
        and w not in _NON_PLURAL_GLOSS_WORDS
        and not w.endswith(("ss", "us", "is"))
        for w in gloss_words
    )
    mid_clause_cap_noun = (
        occ.position_in_clause > 0
        and bool(occ.surface)
        and occ.surface[0].isupper()
        and bool(gloss_raw)
        and gloss_raw[0].isupper()
        and not _VERB_GLOSS_PREFIX_RE.match(gloss_raw)
    )
    vocative_e = occ.preceding_token == "e"
    future_subj_ru = occ.preceding_token == "ru" and _following_token_is_verb(
        occ, paradigm_index, cue_cache
    )

    adjusted: list[MorphHypothesis] = []
    for hyp in hyps:
        delta = 0.0
        has_poss_tag = any(t.startswith("POSS:") for t in hyp.morph_tags)
        has_obj_tag = any(t.startswith("OBJ:") for t in hyp.morph_tags)
        has_pl_tag = any(".PL" in t for t in hyp.morph_tags) or (".PL" in hyp.notes)

        if has_explicit_poss:
            if hyp.pos == "Noun" and not has_poss_tag:
                delta -= 0.08
            elif (
                hyp.pos == "Verb"
                and not has_poss_tag
                and not has_obj_tag
                and any(t.endswith((".INF", ".IMP")) for t in hyp.morph_tags)
            ):
                # Finite 3SG/etc. subject matches he/she/it; pure INF/IMP does not explain "her-X"
                delta -= 0.06

        if has_explicit_plural and hyp.pos == "Noun" and not has_pl_tag:
            delta -= 0.06

        if (
            "vowel-restored" in hyp.notes or "rare plural ablaut" in hyp.notes
        ) and not corpus_index.has_exact(hyp.lemma) and paradigm_index.get_entry(hyp.lemma) is None:
            delta -= 0.06

        if mid_clause_cap_noun:
            if hyp.pos == "Noun":
                delta += 0.08
            elif hyp.pos == "Verb":
                delta -= 0.04

        if vocative_e:
            if hyp.pos == "Noun":
                delta += 0.10
            elif hyp.pos == "Verb":
                delta -= 0.06

        if future_subj_ru and hyp.pos == "Noun":
            delta += 0.08

        if hyp.lemma != norm and corpus_index.has_exact(hyp.lemma):
            delta += 0.05

        new_score = round(min(1.0, max(0.0, hyp.score + delta)), 4)
        adjusted.append(
            MorphHypothesis(
                lemma=hyp.lemma,
                pos=hyp.pos,
                morph_tags=list(hyp.morph_tags),
                peeled=hyp.peeled,
                round_trip_verified=hyp.round_trip_verified,
                score=new_score,
                root_modifier_guesses=list(hyp.root_modifier_guesses),
                notes=hyp.notes,
            )
        )

    return adjusted


def analyze_occurrences(
    norm: str,
    occurrences: Sequence[SurfaceOccurrence],
    aligned_glosses: Sequence[AlignedGloss],
    corpus_index: CorpusIndex,
    paradigm_index: WikiParadigmIndex,
    rules: GrammarRules,
    *,
    cue_cache: dict[str, dict[tuple[int, int], AlignedGloss]] | None = None,
) -> list[MorphHypothesis]:
    """Run context-aware morphological de-inflection across all occurrences of `norm`."""
    if not occurrences:
        return analyze_token(norm, rules=rules)

    per_key_scores: dict[tuple[str, str], list[float]] = {}
    best_rep: dict[tuple[str, str], MorphHypothesis] = {}

    for occ, aligned in zip(occurrences, aligned_glosses, strict=True):
        occ_token = occ.normalized or norm
        raw_hyps = analyze_token(
            occ_token,
            gloss_hint=aligned.aligned_literal_gloss,
            clause_pos=occ.position_in_clause,
            preceding_token=occ.preceding_token,
            rules=rules,
        )
        adj_hyps = _contextually_adjust_hypotheses(
            occ_token, occ, aligned, raw_hyps, corpus_index, paradigm_index, cue_cache
        )
        for hyp in adj_hyps:
            key = (hyp.lemma, hyp.pos)
            per_key_scores.setdefault(key, []).append(hyp.score)
            prev = best_rep.get(key)
            if prev is None or hyp.score > prev.score:
                best_rep[key] = hyp

    merged: list[MorphHypothesis] = []
    for key, scores in per_key_scores.items():
        rep = best_rep[key]
        avg_score = round(sum(scores) / len(scores), 4)
        merged.append(
            MorphHypothesis(
                lemma=rep.lemma,
                pos=rep.pos,
                morph_tags=list(rep.morph_tags),
                peeled=rep.peeled,
                round_trip_verified=rep.round_trip_verified,
                score=avg_score,
                root_modifier_guesses=list(rep.root_modifier_guesses),
                notes=rep.notes,
            )
        )

    merged.sort(
        key=lambda h: (
            -h.score,
            h.peeled.tier if h.peeled is not None else 99,
            h.lemma,
            h.pos,
        )
    )
    return merged


def _format_modifier_label(modifier: str, secondary_modifier: str | None) -> str:
    if secondary_modifier:
        return f"-{secondary_modifier}, -{modifier}"
    return f"-{modifier}"


def _extract_wiki_gloss_summary(entry: WikiEntry) -> str:
    preferred = [
        sec for sec in entry.pos_sections if sec.pos == "Root" and sec.definitions
    ] + [
        sec
        for sec in entry.pos_sections
        if sec.pos in LEXICAL_POS and not sec.form_of_target and sec.definitions
    ] + [sec for sec in entry.pos_sections if sec.definitions]

    for sec in preferred:
        if sec.definitions:
            return "; ".join(sec.definitions[:2])
    return ""


def probe_base_roots(
    client: WikiClient,
    bare_lemma: str,
    pos: str,
    paradigm_index: WikiParadigmIndex,
    rules: GrammarRules,
    *,
    allow_cache_miss: bool = False,
) -> tuple[str, str, bool, str, list[TokenWikiProbeResult]]:
    """Probe suspected base roots (bare, verb, noun) on the wiki to distinguish derived stems."""
    guesses = decompose_lemma(bare_lemma, pos, rules)
    if not guesses:
        return "", "", False, "", []

    probes: list[TokenWikiProbeResult] = []
    seen_targets: set[str] = {normalize_key(bare_lemma)}

    for guess in guesses:
        mod_label = _format_modifier_label(guess.modifier, guess.secondary_modifier)
        candidates: list[str] = []
        for root_cand in (guess.bare_root, guess.verb_root, guess.noun_root):
            r_norm = normalize_key(root_cand)
            if r_norm and r_norm not in seen_targets and r_norm not in candidates:
                candidates.append(r_norm)

        for cand in candidates:
            seen_targets.add(cand)
            entry, missed = probe_wiki_entry(
                client,
                cand,
                paradigm_index,
                allow_cache_miss=allow_cache_miss,
                follow_form_of=False,
            )
            probes.append(
                TokenWikiProbeResult(
                    queried_title=cand,
                    role="base_root",
                    entry=entry,
                    cache_miss=missed,
                )
            )
            if entry is not None and entry.exists_in_chakobsa and entry.pos_sections:
                gloss = _extract_wiki_gloss_summary(entry)
                return entry.canonical_lemma, mod_label, True, gloss, probes

    first = guesses[0]
    first_mod = _format_modifier_label(first.modifier, first.secondary_modifier)
    return first.bare_root, first_mod, False, "", probes


def _build_attestation_records(
    *,
    entry_id: str,
    lemma: str,
    redlink_tokens: Sequence[RedLinkToken],
    occurrences: Sequence[SurfaceOccurrence],
    aligned_glosses: Sequence[AlignedGloss],
) -> list[AttestationRecord]:
    source_urls = sorted({rt.source_url for rt in redlink_tokens if rt.source_url})
    source_url = "; ".join(source_urls)
    records: list[AttestationRecord] = []
    for occ, aligned in zip(occurrences, aligned_glosses, strict=True):
        cue = occ.cue
        records.append(
            AttestationRecord(
                entry_id=entry_id,
                lemma=lemma,
                surface_token=occ.surface,
                redlink_source_url=source_url,
                script_id=cue.script_id,
                scene=cue.scene_heading,
                cue_id=cue.cue_id,
                speaker=cue.speaker,
                aligned_literal_gloss=aligned.aligned_literal_gloss,
                chakobsa_line=" ".join(cue.translation_lines),
                phonetic_line=" ".join(cue.phonetic_lines),
                literal_line=cue.literal_gloss,
                english_line=cue.english_line,
            )
        )
    return records


def _format_morph_note(hyp: MorphHypothesis) -> str:
    parts: list[str] = []
    if hyp.morph_tags:
        parts.append("+".join(hyp.morph_tags))
    if hyp.notes:
        parts.append(hyp.notes)
    return f"{hyp.peeled.stem if hyp.peeled else hyp.lemma}: {' '.join(parts)}".strip(": ")


def _apply_batch_corroboration(
    pending_tokens: list[_PendingUnmatchedToken],
) -> None:
    """Boost hypotheses corroborated by another clear token sharing (lemma, pos, meaning)."""
    anchors: dict[tuple[str, str], set[str]] = {}
    for item in pending_tokens:
        if not item.hypotheses:
            continue
        top = item.hypotheses[0]
        second_score = item.hypotheses[1].score if len(item.hypotheses) > 1 else 0.0
        if top.score >= 0.72 and (top.score - second_score) >= 0.08:
            meaning, _ = aggregate_glosses(item.aligned_glosses, top.pos)
            if meaning:
                anchors.setdefault((top.lemma, top.pos), set()).add(meaning.lower())

    if not anchors:
        return

    for item in pending_tokens:
        if not item.hypotheses:
            continue
        boosted = False
        new_hyps: list[MorphHypothesis] = []
        for hyp in item.hypotheses:
            anchor_meanings = anchors.get((hyp.lemma, hyp.pos))
            score = hyp.score
            if anchor_meanings and hyp.round_trip_verified:
                cand_meaning, _ = aggregate_glosses(item.aligned_glosses, hyp.pos)
                if cand_meaning and cand_meaning.lower() in anchor_meanings:
                    score = round(min(1.0, score + 0.08), 4)
                    boosted = True
            new_hyps.append(
                MorphHypothesis(
                    lemma=hyp.lemma,
                    pos=hyp.pos,
                    morph_tags=list(hyp.morph_tags),
                    peeled=hyp.peeled,
                    round_trip_verified=hyp.round_trip_verified,
                    score=score,
                    root_modifier_guesses=list(hyp.root_modifier_guesses),
                    notes=hyp.notes,
                )
            )
        if boosted:
            new_hyps.sort(
                key=lambda h: (
                    -h.score,
                    h.peeled.tier if h.peeled is not None else 99,
                    h.lemma,
                    h.pos,
                )
            )
            item.hypotheses = new_hyps


def _collect_redlink_tokens(
    scrape_results: Sequence[DialogueScrapeResult],
    ignore_words: IgnoreWordsConfig,
    rules: GrammarRules,
) -> tuple[dict[str, list[RedLinkToken]], dict[str, int], int]:
    tokens_by_norm: dict[str, list[RedLinkToken]] = {}
    ignored_by_category: dict[str, int] = {}
    seen_ignored: set[str] = set()
    total_red_links = 0

    for scrape in scrape_results:
        total_red_links += len(scrape.red_links)
        for link in scrape.red_links:
            if not link.is_redlink:
                continue
            phrase_cat = ignore_words.category_for(link.target_title)
            if phrase_cat == "phrases":
                phrase_key = normalize_key(link.target_title)
                if phrase_key not in seen_ignored:
                    seen_ignored.add(phrase_key)
                    ignored_by_category[phrase_cat] = ignored_by_category.get(phrase_cat, 0) + 1
                continue

            for rt in expand_redlink_tokens([link]):
                ign_cat = check_ignored_token(rt.normalized, ignore_words, rules)
                if ign_cat is not None:
                    if rt.normalized not in seen_ignored:
                        seen_ignored.add(rt.normalized)
                        ignored_by_category[ign_cat] = ignored_by_category.get(ign_cat, 0) + 1
                    continue
                tokens_by_norm.setdefault(rt.normalized, []).append(rt)

    return tokens_by_norm, ignored_by_category, total_red_links


def classify_redlink_batch(
    scrape_results: Sequence[DialogueScrapeResult],
    corpus_index: CorpusIndex,
    paradigm_index: WikiParadigmIndex,
    client: WikiClient,
    ignore_words: IgnoreWordsConfig,
    rules: GrammarRules,
    *,
    allow_probe_cache_miss: bool = False,
    progress_callback: Callable[[str], None] | None = None,
    progress_interval: int = 15,
) -> tuple[list[tuple[PunchListEntry, list[AttestationRecord]]], dict[str, int], int, int]:
    """Classify all non-ignored red-linked tokens into PunchListEntry + AttestationRecords."""
    tokens_by_norm, ignored_by_category, total_red_links = _collect_redlink_tokens(
        scrape_results, ignore_words, rules
    )
    unique_red_tokens = len(tokens_by_norm)
    if progress_callback is not None:
        progress_callback(
            f"  Collected {unique_red_tokens} unique non-ignored red tokens "
            f"({total_red_links} total red links, {sum(ignored_by_category.values())} ignored)"
        )

    known_glosses = build_known_gloss_map(paradigm_index)
    cue_cache: dict[str, dict[tuple[int, int], AlignedGloss]] = {}

    results: list[tuple[PunchListEntry, list[AttestationRecord]]] = []
    # Merge buckets for paradigm & probe-resolved existing lemmas by (status, bare_lemma, pos)
    merged_existing: dict[tuple[ClassificationStatus, str, str], dict[str, object]] = {}
    pending_unmatched: list[_PendingUnmatchedToken] = []

    def _add_merged_hit(
        *,
        status: ClassificationStatus,
        bare_lemma: str,
        pos: str,
        is_reconstructed: bool,
        collision_page: str,
        attested_form: str,
        redlink_tokens: Sequence[RedLinkToken],
        note: str,
        confidence: float,
        occurrences: Sequence[SurfaceOccurrence],
        aligned_glosses: Sequence[AlignedGloss],
    ) -> None:
        key = (status, bare_lemma, pos)
        bucket = merged_existing.get(key)
        if bucket is None:
            bucket = {
                "status": status,
                "bare_lemma": bare_lemma,
                "pos": pos,
                "is_reconstructed": is_reconstructed,
                "collision_page": collision_page,
                "attested_forms": set(),
                "redlink_titles": set(),
                "notes": [],
                "confidences": [],
                "occurrences": [],
                "aligned_glosses": [],
                "redlink_tokens": [],
            }
            merged_existing[key] = bucket
        attested_forms: set[str] = bucket["attested_forms"]  # type: ignore[assignment]
        attested_forms.add(attested_form)
        redlink_titles: set[str] = bucket["redlink_titles"]  # type: ignore[assignment]
        redlink_titles.update(rt.redlink_title for rt in redlink_tokens)
        notes: list[str] = bucket["notes"]  # type: ignore[assignment]
        if note and note not in notes:
            notes.append(note)
        confidences: list[float] = bucket["confidences"]  # type: ignore[assignment]
        confidences.append(confidence)
        occ_list: list[SurfaceOccurrence] = bucket["occurrences"]  # type: ignore[assignment]
        occ_list.extend(occurrences)
        gl_list: list[AlignedGloss] = bucket["aligned_glosses"]  # type: ignore[assignment]
        gl_list.extend(aligned_glosses)
        rt_list: list[RedLinkToken] = bucket["redlink_tokens"]  # type: ignore[assignment]
        rt_list.extend(redlink_tokens)

    def _record_paradigm_hit(
        *,
        norm_token: str,
        matched_forms: Sequence[WikiParadigmForm],
        occurrences: Sequence[SurfaceOccurrence],
        aligned_glosses: Sequence[AlignedGloss],
        redlink_tokens: Sequence[RedLinkToken],
    ) -> None:
        script_pos = infer_script_pos(occurrences, aligned_glosses, paradigm_index, rules)
        compatible_forms = [
            f for f in matched_forms if _pos_compatible(f.pos, script_pos)
        ]
        if compatible_forms:
            chosen = compatible_forms[0]
            note = (
                f"{norm_token}: matched wiki {chosen.lemma} "
                f"({chosen.pos}, {chosen.grammatical_slot})"
            )
            _add_merged_hit(
                status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
                bare_lemma=chosen.lemma,
                pos=chosen.pos,
                is_reconstructed=False,
                collision_page="",
                attested_form=norm_token,
                redlink_tokens=redlink_tokens,
                note=note,
                confidence=0.95,
                occurrences=occurrences,
                aligned_glosses=aligned_glosses,
            )
        else:
            chosen = matched_forms[0]
            collision_url = chosen.source_url or build_page_url(client.base_url, chosen.lemma)
            is_reconstructed = not corpus_index.has_exact(chosen.lemma)
            note = (
                f"{norm_token}: wiki has {chosen.lemma} as {chosen.pos} "
                f"({chosen.grammatical_slot}), script suggests {script_pos}"
            )
            _add_merged_hit(
                status=ClassificationStatus.POS_COLLISION,
                bare_lemma=chosen.lemma,
                pos=script_pos or chosen.pos,
                is_reconstructed=is_reconstructed,
                collision_page=collision_url,
                attested_form=norm_token,
                redlink_tokens=redlink_tokens,
                note=note,
                confidence=0.80,
                occurrences=occurrences,
                aligned_glosses=aligned_glosses,
            )

    # Phase 1: Match against CorpusIndex & harvested WikiParadigmIndex
    for norm in sorted(tokens_by_norm):
        rt_list = tokens_by_norm[norm]
        occurrences = _lookup_corpus_occurrences(norm, corpus_index)
        aligned_glosses = [
            align_occurrence(occ, known_glosses=known_glosses, cue_cache=cue_cache)
            for occ in occurrences
        ]

        paradigm_hit = match_paradigm_index(norm, paradigm_index, rules)
        if not occurrences:
            if paradigm_hit is not None:
                peeled, matched_forms = paradigm_hit
                form0 = matched_forms[0]
                note = f"{norm}: matched wiki paradigm {form0.lemma} ({form0.grammatical_slot})"
                _add_merged_hit(
                    status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
                    bare_lemma=form0.lemma,
                    pos=form0.pos,
                    is_reconstructed=False,
                    collision_page="",
                    attested_form=norm,
                    redlink_tokens=rt_list,
                    note=note,
                    confidence=0.95,
                    occurrences=[],
                    aligned_glosses=[],
                )
            else:
                entry = PunchListEntry(
                    entry_id="",
                    status=ClassificationStatus.UNATTESTED_IN_SCRIPTS,
                    lemma=norm,
                    is_reconstructed=False,
                    pos="",
                    meaning_from_wiki=False,
                    redlink_titles=sorted({rt.redlink_title for rt in rt_list}),
                    morphological_notes=(
                        "Red link not found in parsed Dune 1/2 scripts or wiki paradigms"
                    ),
                    attestation_count=0,
                    confidence=0.0,
                )
                results.append((entry, []))
            continue

        if paradigm_hit is not None:
            _peeled, matched_forms = paradigm_hit
            _record_paradigm_hit(
                norm_token=norm,
                matched_forms=matched_forms,
                occurrences=occurrences,
                aligned_glosses=aligned_glosses,
                redlink_tokens=rt_list,
            )
            continue

        hyps = analyze_occurrences(
            norm,
            occurrences,
            aligned_glosses,
            corpus_index,
            paradigm_index,
            rules,
            cue_cache=cue_cache,
        )
        mean_align_conf = (
            sum(g.confidence for g in aligned_glosses) / len(aligned_glosses)
            if aligned_glosses
            else 0.0
        )
        pending_unmatched.append(
            _PendingUnmatchedToken(
                norm=norm,
                redlink_tokens=rt_list,
                occurrences=occurrences,
                aligned_glosses=aligned_glosses,
                hypotheses=hyps,
                mean_align_conf=mean_align_conf,
            )
        )

    # Phase 2: Batch corroboration & grouping by top (lemma, pos)
    _apply_batch_corroboration(pending_unmatched)

    grouped_unmatched: dict[tuple[str, str], list[_PendingUnmatchedToken]] = {}
    for item in pending_unmatched:
        if item.hypotheses:
            top = item.hypotheses[0]
            group_key = (top.lemma, top.pos)
        else:
            group_key = (item.norm, "")
        grouped_unmatched.setdefault(group_key, []).append(item)

    # Phase 3A: Live Wiki Probe #1 (Candidate Lemma) per group
    sorted_groups = sorted(grouped_unmatched.items())
    if progress_callback is not None:
        progress_callback(
            f"  Matched {len(merged_existing)} existing lemma bucket(s); "
            f"probing {len(sorted_groups)} unmatched candidate group(s)..."
        )
    unresolved_after_probe1: list[tuple[str, str, list[_PendingUnmatchedToken]]] = []
    for group_idx, ((bare_lemma, pos), group_items) in enumerate(sorted_groups, start=1):
        all_occurrences: list[SurfaceOccurrence] = []
        all_aligned: list[AlignedGloss] = []
        all_redlink_tokens: list[RedLinkToken] = []
        attested_forms: set[str] = set()
        redlink_titles: set[str] = set()
        notes: list[str] = []
        top_scores: list[float] = []

        for item in group_items:
            attested_forms.add(item.norm)
            redlink_titles.update(rt.redlink_title for rt in item.redlink_tokens)
            all_occurrences.extend(item.occurrences)
            all_aligned.extend(item.aligned_glosses)
            all_redlink_tokens.extend(item.redlink_tokens)
            if item.hypotheses:
                top_h = item.hypotheses[0]
                top_scores.append(top_h.score)
                notes.append(_format_morph_note(top_h))
            else:
                top_scores.append(0.0)
                notes.append(f"{item.norm}: no round-trip morphological match")

        is_reconstructed = not corpus_index.has_exact(bare_lemma)
        group_top_score = round(sum(top_scores) / len(top_scores), 4) if top_scores else 0.0

        # Live Wiki Probe #1: Candidate Lemma
        lemma_entry, _ = probe_wiki_entry(
            client,
            bare_lemma,
            paradigm_index,
            allow_cache_miss=allow_probe_cache_miss,
            follow_form_of=True,
        )
        resolved_in_probe1 = False
        if lemma_entry is not None and lemma_entry.exists_in_chakobsa:
            lexical_secs = [sec for sec in lemma_entry.pos_sections if sec.pos in LEXICAL_POS]
            compat_secs = [sec for sec in lexical_secs if _pos_compatible(sec.pos, pos or None)]
            if compat_secs:
                sec = compat_secs[0]
                resolved_lemma = (
                    normalize_key(sec.form_of_target)
                    if sec.form_of_target
                    else lemma_entry.canonical_lemma
                )
                for item in group_items:
                    _add_merged_hit(
                        status=ClassificationStatus.EXISTING_LEMMA_INFLECTION,
                        bare_lemma=resolved_lemma,
                        pos=sec.pos,
                        is_reconstructed=False,
                        collision_page="",
                        attested_form=item.norm,
                        redlink_tokens=item.redlink_tokens,
                        note=f"{item.norm}: resolved via wiki probe on {lemma_entry.title}",
                        confidence=max(group_top_score, 0.85),
                        occurrences=item.occurrences,
                        aligned_glosses=item.aligned_glosses,
                    )
                resolved_in_probe1 = True
            elif lexical_secs:
                wiki_poses = ", ".join(sec.pos for sec in lexical_secs)
                display_lemma = f"*{bare_lemma}" if is_reconstructed else bare_lemma
                inferred_meaning, _ = aggregate_glosses(all_aligned, pos or lexical_secs[0].pos)
                entry = PunchListEntry(
                    entry_id="",
                    status=ClassificationStatus.POS_COLLISION,
                    lemma=display_lemma,
                    is_reconstructed=is_reconstructed,
                    pos=pos or lexical_secs[0].pos,
                    inferred_meaning=inferred_meaning,
                    meaning_from_wiki=False,
                    collision_wiki_page=lemma_entry.source_url,
                    attested_forms=sorted(attested_forms),
                    redlink_titles=sorted(redlink_titles),
                    morphological_notes="; ".join(notes)
                    + f"; wiki {lemma_entry.title} has POS: {wiki_poses}",
                    attestation_count=len(all_occurrences),
                    confidence=group_top_score,
                    sample_cue_ids=sorted({occ.cue.cue_id for occ in all_occurrences})[:5],
                )
                atts = _build_attestation_records(
                    entry_id="",
                    lemma=display_lemma,
                    redlink_tokens=all_redlink_tokens,
                    occurrences=all_occurrences,
                    aligned_glosses=all_aligned,
                )
                results.append((entry, atts))
                resolved_in_probe1 = True

        if not resolved_in_probe1:
            unresolved_after_probe1.append((bare_lemma, pos, group_items))

        if progress_callback is not None and (
            group_idx % progress_interval == 0 or group_idx == len(sorted_groups)
        ):
            progress_callback(
                f"  Probed {group_idx}/{len(sorted_groups)} candidate groups "
                f"(latest: {bare_lemma}, cache hits: {client.cache_hits}, "
                f"network: {client.network_requests})"
            )

    # Phase 3B: Re-check unresolved tokens against dynamically harvested wiki paradigms
    remaining_groups: list[tuple[str, str, list[_PendingUnmatchedToken]]] = []
    for bare_lemma, pos, group_items in unresolved_after_probe1:
        still_unmatched: list[_PendingUnmatchedToken] = []
        for item in group_items:
            dyn_hit = match_paradigm_index(item.norm, paradigm_index, rules)
            if (
                dyn_hit is None
                and item.occurrences
                and item.occurrences[0].normalized != item.norm
            ):
                dyn_hit = match_paradigm_index(
                    item.occurrences[0].normalized, paradigm_index, rules
                )
            if dyn_hit is not None:
                _peeled, matched_forms = dyn_hit
                _record_paradigm_hit(
                    norm_token=item.norm,
                    matched_forms=matched_forms,
                    occurrences=item.occurrences,
                    aligned_glosses=item.aligned_glosses,
                    redlink_tokens=item.redlink_tokens,
                )
            else:
                still_unmatched.append(item)
        if still_unmatched:
            remaining_groups.append((bare_lemma, pos, still_unmatched))

    # Phase 3C: Live Wiki Probe #2 (Suspected Base Root) & emit remaining entries
    for rem_idx, (bare_lemma, pos, group_items) in enumerate(remaining_groups, start=1):
        all_occurrences = []
        all_aligned = []
        all_redlink_tokens = []
        attested_forms = set()
        redlink_titles = set()
        notes = []
        top_scores = []
        alt_hyp_map: dict[tuple[str, str], float] = {}
        any_verified = False

        for item in group_items:
            attested_forms.add(item.norm)
            redlink_titles.update(rt.redlink_title for rt in item.redlink_tokens)
            all_occurrences.extend(item.occurrences)
            all_aligned.extend(item.aligned_glosses)
            all_redlink_tokens.extend(item.redlink_tokens)
            if item.hypotheses:
                top_h = item.hypotheses[0]
                top_scores.append(top_h.score)
                any_verified = any_verified or top_h.round_trip_verified
                notes.append(_format_morph_note(top_h))
                for alt in item.hypotheses[1:]:
                    if (alt.lemma, alt.pos) != (bare_lemma, pos):
                        k = (alt.lemma, alt.pos)
                        alt_hyp_map[k] = max(alt_hyp_map.get(k, 0.0), alt.score)
            else:
                top_scores.append(0.0)
                notes.append(f"{item.norm}: no round-trip morphological match")

        is_reconstructed = not corpus_index.has_exact(bare_lemma)
        group_top_score = round(sum(top_scores) / len(top_scores), 4) if top_scores else 0.0
        mean_align_conf = (
            sum(g.confidence for g in all_aligned) / len(all_aligned) if all_aligned else 0.0
        )

        suspected_base_root, root_modifier, base_on_wiki, base_root_gloss, _ = (
            probe_base_roots(
                client,
                bare_lemma,
                pos,
                paradigm_index,
                rules,
                allow_cache_miss=allow_probe_cache_miss,
            )
        )

        # Ambiguity / Low-Confidence Guard
        sorted_alts = sorted(
            alt_hyp_map.items(),
            key=lambda kv: (-kv[1], kv[0][0], kv[0][1]),
        )
        best_alt_score = sorted_alts[0][1] if sorted_alts else None
        is_ambiguous = (
            best_alt_score is not None
            and round(group_top_score - best_alt_score, 4) <= AMBIGUITY_SCORE_MARGIN
        )
        is_low_conf = (not any_verified) and (mean_align_conf < LOW_ALIGNMENT_CONFIDENCE)

        if is_ambiguous or is_low_conf:
            status = ClassificationStatus.NEEDS_REVIEW
        elif base_on_wiki:
            status = ClassificationStatus.MISSING_DERIVED_LEMMA
        else:
            status = ClassificationStatus.MISSING_ROOT

        alt_strs = sorted(
            f"{alt_lemma} ({alt_pos}, {alt_score:.2f})"
            for (alt_lemma, alt_pos), alt_score in sorted_alts[:3]
        )
        display_lemma = f"*{bare_lemma}" if is_reconstructed else bare_lemma
        inferred_meaning, gloss_conf = aggregate_glosses(all_aligned, pos)
        combined_conf = (
            round(0.6 * group_top_score + 0.4 * gloss_conf, 4)
            if any_verified
            else round(mean_align_conf, 4)
        )

        entry = PunchListEntry(
            entry_id="",
            status=status,
            lemma=display_lemma,
            is_reconstructed=is_reconstructed,
            pos=pos,
            inferred_meaning=inferred_meaning,
            meaning_from_wiki=False,
            suspected_base_root=suspected_base_root,
            root_modifier=root_modifier,
            base_root_on_wiki=base_on_wiki,
            base_root_wiki_gloss=base_root_gloss,
            attested_forms=sorted(attested_forms),
            redlink_titles=sorted(redlink_titles),
            morphological_notes="; ".join(notes),
            alternate_hypotheses=alt_strs,
            attestation_count=len(all_occurrences),
            confidence=combined_conf,
            sample_cue_ids=sorted({occ.cue.cue_id for occ in all_occurrences})[:5],
        )
        atts = _build_attestation_records(
            entry_id="",
            lemma=display_lemma,
            redlink_tokens=all_redlink_tokens,
            occurrences=all_occurrences,
            aligned_glosses=all_aligned,
        )
        results.append((entry, atts))

        if progress_callback is not None and (
            rem_idx % progress_interval == 0 or rem_idx == len(remaining_groups)
        ):
            progress_callback(
                f"  Checked roots for {rem_idx}/{len(remaining_groups)} remaining group(s) "
                f"(latest: {bare_lemma}, cache hits: {client.cache_hits}, "
                f"network: {client.network_requests})"
            )

    # Materialize merged paradigm & probe-resolved entries
    for bucket in merged_existing.values():
        status: ClassificationStatus = bucket["status"]  # type: ignore[assignment]
        bare_lemma: str = bucket["bare_lemma"]  # type: ignore[assignment]
        pos: str = bucket["pos"]  # type: ignore[assignment]
        is_reconstructed: bool = bucket["is_reconstructed"]  # type: ignore[assignment]
        collision_page: str = bucket["collision_page"]  # type: ignore[assignment]
        attested_forms: set[str] = bucket["attested_forms"]  # type: ignore[assignment]
        redlink_titles: set[str] = bucket["redlink_titles"]  # type: ignore[assignment]
        notes: list[str] = bucket["notes"]  # type: ignore[assignment]
        confidences: list[float] = bucket["confidences"]  # type: ignore[assignment]
        occurrences: list[SurfaceOccurrence] = bucket["occurrences"]  # type: ignore[assignment]
        aligned_glosses: list[AlignedGloss] = bucket["aligned_glosses"]  # type: ignore[assignment]
        rt_list: list[RedLinkToken] = bucket["redlink_tokens"]  # type: ignore[assignment]

        display_lemma = f"*{bare_lemma}" if is_reconstructed else bare_lemma
        wiki_entry = paradigm_index.get_entry(bare_lemma)
        wiki_gloss = _extract_wiki_gloss_summary(wiki_entry) if wiki_entry else ""
        inferred_meaning, _ = aggregate_glosses(aligned_glosses, pos)
        from_wiki = bool(
            status == ClassificationStatus.EXISTING_LEMMA_INFLECTION and wiki_gloss
        )
        if from_wiki:
            inferred_meaning = wiki_gloss

        mean_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
        entry = PunchListEntry(
            entry_id="",
            status=status,
            lemma=display_lemma,
            is_reconstructed=is_reconstructed,
            pos=pos,
            inferred_meaning=inferred_meaning,
            meaning_from_wiki=from_wiki,
            collision_wiki_page=collision_page,
            attested_forms=sorted(attested_forms),
            redlink_titles=sorted(redlink_titles),
            morphological_notes="; ".join(notes),
            attestation_count=len(occurrences),
            confidence=mean_conf,
            sample_cue_ids=sorted({occ.cue.cue_id for occ in occurrences})[:5],
        )
        atts = _build_attestation_records(
            entry_id="",
            lemma=display_lemma,
            redlink_tokens=rt_list,
            occurrences=occurrences,
            aligned_glosses=aligned_glosses,
        )
        results.append((entry, atts))

    return results, ignored_by_category, total_red_links, unique_red_tokens
