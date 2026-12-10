"""Deterministic literal-gloss alignment and dictionary meaning extraction."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from chakobsa_tools.models import AlignedGloss, ScriptCue, SurfaceOccurrence
from chakobsa_tools.scripts.tokenizer import normalize_key, orthographic_variants, tokenize_chakobsa
from chakobsa_tools.wiki.entry_parser import WikiParadigmIndex

_CLAUSE_SPLIT_RE = re.compile(r"(?:--+|…|\.\.\.|[.!?;:,—–])+")
_PAREN_RE = re.compile(r"\([^)]*\)")
_GLOSS_TOKEN_SPLIT_RE = re.compile(r'[\s/()\[\]{}"“”«»,.!?;:…—–]+')
_WHITESPACE_RE = re.compile(r"\s+")

_WIKI_DEF_STOP_WORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "to",
        "of",
        "be",
        "and",
        "or",
        "in",
        "on",
        "at",
        "for",
        "by",
        "with",
        "from",
        "is",
        "are",
        "was",
        "were",
        "plural",
        "singular",
        "genitive",
        "accusative",
        "nominative",
        "locative",
        "allative",
        "ablative",
        "inflection",
        "form",
        "case",
        "person",
        "first",
        "second",
        "third",
    }
)

_PROPER_NAME_PAIRS: tuple[tuple[frozenset[str], frozenset[str]], ...] = (
    (frozenset({"stilgar", "stilgara"}), frozenset({"stilgar"})),
    (frozenset({"usul", "usla", "usli"}), frozenset({"usul"})),
    (frozenset({"jamis", "jamsa"}), frozenset({"jamis"})),
    (frozenset({"liiyet", "liet"}), frozenset({"liet", "liyet"})),
    (frozenset({"mahdi", "mahda"}), frozenset({"mahdi", "the-mahdi"})),
    (frozenset({"sich", "saich", "sietch"}), frozenset({"sietch"})),
    (frozenset({"tabr", "tabra"}), frozenset({"tabr"})),
    (frozenset({"chani"}), frozenset({"chani"})),
    (frozenset({"jeske", "jessica"}), frozenset({"jeske", "jessica"})),
    (frozenset({"atreidis", "atreides"}), frozenset({"atreides", "atreidis"})),
    (frozenset({"fremnii", "fremin", "fremen"}), frozenset({"fremen"})),
    (frozenset({"shai", "shaya", "shayi"}), frozenset({"shai", "shai-hulud"})),
    (frozenset({"huluud", "hulud"}), frozenset({"hulud", "huluud", "shai-hulud"})),
    (frozenset({"lisaan", "lisan"}), frozenset({"lisan", "lisaan"})),
    (
        frozenset(
            {
                "gaib",
                "gayib",
                "ghaib",
                "khaib",
                "al-gaib",
                "al-gayib",
                "al-ghaib",
                "al-khaib",
            }
        ),
        frozenset(
            {
                "gaib",
                "gayib",
                "ghaib",
                "khaib",
                "al-gaib",
                "al-gayib",
                "al-ghaib",
                "al-khaib",
            }
        ),
    ),
    (frozenset({"mwaddib", "mwad", "muad'dib"}), frozenset({"muad'dib", "desert-mouse"})),
    (frozenset({"sayyadina"}), frozenset({"sayyadina"})),
)

_FUNCTION_ANCHORS: dict[str, frozenset[str]] = {
    "so": frozenset({"not", "no"}),
    "hi": frozenset({"and", "with"}),
    "e": frozenset({"o"}),
    "vii": frozenset({"do", "does", "is", "are", "is-it", "is-it-that"}),
    "shi": frozenset({"maybe", "perhaps"}),
    "ne": frozenset({"i"}),
    "she": frozenset({"you"}),
    "ho": frozenset({"he", "she", "it", "it-was", "it-is"}),
    "kaah": frozenset({"they", "them"}),
    "zih": frozenset({"here"}),
    "zihi": frozenset({"this"}),
    "ziha": frozenset({"these"}),
    "nat": frozenset({"there"}),
    "chos": frozenset({"yonder", "there"}),
    "o": frozenset({"in", "during", "at", "on", "of"}),
    "ru": frozenset({"will", "shall", "for", "she-will", "he-will"}),
    "ru-che": frozenset({"for-what", "why", "why-should", "what"}),
    "is-nata": frozenset({"but", "however"}),
    "h'is-nata": frozenset({"but", "however"}),
    "hu": frozenset({"when", "if", "that"}),
    "sa": frozenset({"with", "by", "in"}),
}

_SKIPPABLE_CHAKOBSA = frozenset({"e", "o", "sa", "wa", "ru"})
_SKIPPABLE_GLOSS = frozenset({"the", "a", "an", "is", "are", "do", "does", "to", "of"})

_NOUN_LEADING_PREPS = frozenset(
    {
        "of",
        "to",
        "into",
        "toward",
        "towards",
        "in",
        "at",
        "on",
        "upon",
        "for",
        "from",
        "by",
        "with",
        "until",
        "during",
    }
)
_NOUN_LEADING_DETS = frozenset(
    {"the", "a", "an", "my", "your", "his", "her", "its", "our", "their"}
)
_NOUN_TRAILING_PRONOUNS = frozenset(
    {
        "my",
        "your",
        "his",
        "her",
        "its",
        "our",
        "their",
        "me",
        "you",
        "him",
        "us",
        "them",
        "who",
        "which",
        "that",
    }
)

_VERB_SUBJECTS = frozenset(
    {"i", "you", "he", "she", "it", "we", "they", "one", "who", "which", "that"}
)
_VERB_COPULAS = frozenset({"am", "is", "are", "was", "were", "be", "been", "being"})
_VERB_AUXILIARIES = frozenset(
    {
        *_VERB_COPULAS,
        "have",
        "has",
        "had",
        "will",
        "shall",
        "would",
        "should",
        "can",
        "could",
        "may",
        "might",
        "do",
        "does",
        "did",
        "must",
        "not",
    }
)
_VERB_TRAILING_OBJECTS = frozenset(
    {
        "me",
        "you",
        "him",
        "her",
        "it",
        "us",
        "them",
        "myself",
        "yourself",
        "himself",
        "herself",
        "itself",
        "ourselves",
        "themselves",
        "i",
        "he",
        "she",
        "we",
        "they",
        "who",
        "which",
        "that",
    }
)
_PREDICATE_ADJECTIVES = frozenset(
    {"ready", "afraid", "able", "fit", "dead", "alive", "young", "old", "true", "real", "good"}
)

_SINGULAR_INVARIANT_NOUNS = frozenset(
    {
        "heritage",
        "peace",
        "chaos",
        "darkness",
        "witness",
        "news",
        "species",
        "series",
        "less",
        "focus",
    }
)
_IRREGULAR_NOUN_SINGULARS: dict[str, str] = {
    "men": "man",
    "women": "woman",
    "children": "child",
    "people": "person",
    "feet": "foot",
    "teeth": "tooth",
    "mice": "mouse",
    "lives": "life",
    "knives": "knife",
    "wives": "wife",
    "wolves": "wolf",
}

_IRREGULAR_VERB_LEMMAS: dict[str, str] = {
    "saw": "see",
    "seen": "see",
    "lost": "lose",
    "losing": "lose",
    "died": "die",
    "dying": "die",
    "said": "say",
    "told": "tell",
    "spoke": "speak",
    "spoken": "speak",
    "came": "come",
    "went": "go",
    "gone": "go",
    "knew": "know",
    "known": "know",
    "found": "find",
    "took": "take",
    "taken": "take",
    "gave": "give",
    "given": "give",
    "made": "make",
    "held": "hold",
    "kept": "keep",
    "fled": "flee",
    "had": "have",
    "did": "do",
    "done": "do",
    "ran": "run",
    "thought": "think",
    "heard": "hear",
    "brought": "bring",
    "caught": "catch",
    "taught": "teach",
    "fought": "fight",
    "slept": "sleep",
    "wept": "weep",
    "felt": "feel",
    "left": "leave",
    "met": "meet",
    "led": "lead",
    "read": "read",
    "sent": "send",
    "built": "build",
    "born": "bear",
    "broken": "break",
    "broke": "break",
    "chosen": "choose",
    "chose": "choose",
    "written": "write",
    "wrote": "write",
    "drank": "drink",
    "drunk": "drink",
    "began": "begin",
    "begun": "begin",
    "is": "be",
    "are": "be",
    "am": "be",
    "was": "be",
    "were": "be",
}
_SILENT_E_VERB_STEMS = frozenset(
    {
        "fad",
        "mak",
        "tak",
        "giv",
        "liv",
        "lov",
        "mov",
        "us",
        "chang",
        "decid",
        "believ",
        "leav",
        "com",
        "car",
        "hop",
        "sav",
        "los",
        "choos",
        "wak",
        "shad",
        "shap",
        "guid",
        "rid",
        "hid",
        "prov",
        "caus",
        "serv",
        "observ",
        "promis",
        "deserv",
        "prepar",
        "star",
        "dar",
        "nam",
        "tame",
    }
)
_NON_S_DROP_VERBS = frozenset(
    {"is", "was", "has", "does", "goes", "pass", "cross", "bless", "less"}
)


def strip_gloss_parentheticals(text: str) -> str:
    """Normalize quotes and strip parenthetical scaffolding from a script literal gloss."""
    normalized = text.replace("\u2019", "'").replace("\u2018", "'")
    without_parens = _PAREN_RE.sub(" ", normalized)
    return _WHITESPACE_RE.sub(" ", without_parens).strip()


def tokenize_literal_gloss(text: str) -> list[str]:
    """Tokenize a literal gloss line into alignment units, preserving internal hyphens."""
    cleaned = strip_gloss_parentheticals(text)
    tokens: list[str] = []
    for raw_piece in _GLOSS_TOKEN_SPLIT_RE.split(cleaned):
        piece = raw_piece.strip("-")
        if piece.startswith("'") or piece.endswith("'"):
            piece = piece.strip("'")
        if piece and any(ch.isalnum() for ch in piece):
            tokens.append(piece)
    return tokens


def build_known_gloss_map(paradigm_index: WikiParadigmIndex | None) -> dict[str, set[str]]:
    """Build a normalized surface/lemma -> English gloss content-word map from wiki entries."""
    if paradigm_index is None:
        return {}
    gloss_map: dict[str, set[str]] = {}
    for entry in paradigm_index.entries.values():
        if not entry.exists_in_chakobsa:
            continue
        words: set[str] = set()
        for section in entry.pos_sections:
            for defn in section.definitions:
                for tok in re.split(r"[^a-z0-9]+", defn.lower()):
                    if len(tok) >= 2 and tok not in _WIKI_DEF_STOP_WORDS:
                        words.add(tok)
        if not words:
            continue
        keys: set[str] = {entry.canonical_lemma}
        for section in entry.pos_sections:
            for form in section.paradigm_forms:
                keys.add(form.normalized)
                keys.update(orthographic_variants(form.normalized))
        for key in keys:
            if key:
                gloss_map.setdefault(key, set()).update(words)
    return gloss_map


def _split_gloss_words(gloss_text: str) -> list[str]:
    return [tok for tok in re.split(r"[^a-z0-9']+", gloss_text.lower()) if tok]


def _is_proper_name_match(
    ch_norm: str, gl_norm: str, ch_parts: Sequence[str], gl_parts: Sequence[str]
) -> bool:
    for ch_set, gl_set in _PROPER_NAME_PAIRS:
        if (ch_norm in ch_set or any(p in ch_set for p in ch_parts)) and (
            gl_norm in gl_set or any(p in gl_set for p in gl_parts)
        ):
            return True
    return len(ch_norm) >= 2 and ch_norm == gl_norm


def _morphosyntactic_bonus(ch_norm: str, gl_parts: set[str]) -> float:
    bonus = 0.0
    if ch_norm.startswith(("un-", "um-")) and gl_parts & {"in", "at", "on", "for", "upon"}:
        bonus += 0.45
    if ch_norm.startswith("a-") and gl_parts & {"to", "into", "toward", "towards", "until"}:
        bonus += 0.45
    if ch_norm.startswith(("is-", "iz-", "ish-")) and gl_parts & {"from", "by", "out", "of", "in"}:
        bonus += 0.45
    if ch_norm.startswith(("sa-", "sah-")) and gl_parts & {"by", "with", "in"}:
        bonus += 0.45

    if ch_norm.endswith(("sh", "ash", "aash")) and gl_parts & {"your", "you"}:
        bonus += 0.45
    if ch_norm.endswith(("ha", "aha", "aaha")) and gl_parts & {
        "his",
        "her",
        "he",
        "she",
        "it",
        "its",
        "one",
    }:
        bonus += 0.45
    if ch_norm.endswith(("yi", "ii")) and gl_parts & {"my", "i"}:
        bonus += 0.45
    if ch_norm.endswith(("k", "ak", "aak")) and gl_parts & {"their", "they", "your"}:
        bonus += 0.45
    if ch_norm.endswith(("m", "im", "iim")) and gl_parts & {"our", "we"}:
        bonus += 0.45
    if ch_norm.endswith(("ho", "hao")) and gl_parts & {"him", "it", "her"}:
        bonus += 0.45
    if ch_norm.endswith("nii") and "me" in gl_parts:
        bonus += 0.45
    if ch_norm.endswith("shii") and "you" in gl_parts:
        bonus += 0.45
    if ch_norm.endswith("kaa") and "them" in gl_parts:
        bonus += 0.45
    if ch_norm.endswith("ma") and "us" in gl_parts:
        bonus += 0.45
    if ch_norm.endswith(("bit", "bet")) and gl_parts & {"who", "which", "that", "what"}:
        bonus += 0.45

    return min(1.0, bonus)


def _pair_anchor_bonus(
    ch_surface: str,
    gl_surface: str,
    *,
    is_clause_start: bool,
    known_glosses: Mapping[str, set[str]] | None,
) -> float:
    ch_parts = [normalize_key(p) for p in ch_surface.split() if p]
    ch_name_parts = [normalize_key(p) for p in re.split(r"[\s\-]+", ch_surface) if p]
    ch_norm = normalize_key(ch_surface)
    gl_norm = normalize_key(gl_surface)
    gl_word_list = _split_gloss_words(gl_surface)
    gl_words = set(gl_word_list)
    gl_hyphen_parts = {gl_norm, *gl_word_list}

    bonus = 0.0

    # 1. Known wiki gloss overlap (checking both raw and lemmatized/singularized English words)
    if known_glosses:
        lookup_keys = [ch_norm, *orthographic_variants(ch_norm), *ch_parts]
        gl_expanded = set(gl_words)
        for gw in gl_word_list:
            gl_expanded.add(_lemmatize_english_verb(gw))
            gl_expanded.add(_singularize_english_noun(gw))
        if any(k in known_glosses and (known_glosses[k] & gl_expanded) for k in lookup_keys):
            bonus += 1.5

    # 2. Proper-name / exact-token identity
    if _is_proper_name_match(ch_norm, gl_norm, ch_name_parts, gl_word_list):
        bonus += 1.6

    # 3. Closed-class function word anchors
    anchor_targets = _FUNCTION_ANCHORS.get(ch_norm)
    if (anchor_targets and (gl_hyphen_parts & anchor_targets)) or (
        len(ch_parts) == 2
        and f"{ch_parts[0]} {ch_parts[1]}" == "is-kiftha chaiya"
        and "how" in gl_hyphen_parts
    ):
        bonus += 1.4

    # 4. Morphosyntactic affix cues
    morph = 0.0
    for ch_part in ch_parts:
        morph = max(morph, _morphosyntactic_bonus(ch_part, gl_words))
    bonus += morph

    # 5. Mid-clause capitalization agreement
    if (
        not is_clause_start
        and ch_surface
        and gl_surface
        and ch_surface[0].isupper()
        and gl_surface[0].isupper()
    ):
        bonus += 0.15

    return bonus


def _pair_score(
    ch_surface: str,
    gl_surface: str,
    *,
    i_mid: float,
    j_mid: float,
    n: int,
    m: int,
    is_clause_start: bool,
    known_glosses: Mapping[str, set[str]] | None,
) -> tuple[float, float]:
    pos_diff = abs((i_mid / max(n, 1)) - (j_mid / max(m, 1)))
    anchor_bonus = _pair_anchor_bonus(
        ch_surface,
        gl_surface,
        is_clause_start=is_clause_start,
        known_glosses=known_glosses,
    )
    score = (1.0 - 0.35 * pos_diff) + anchor_bonus
    return score, anchor_bonus


def _compute_confidence(
    *,
    step_kind: str,
    n: int,
    m: int,
    anchor_bonus: float,
    clause_matched: bool,
) -> float:
    if step_kind == "1:0":
        return 0.0
    if clause_matched:
        if step_kind == "1:1":
            base = 0.78 if n == m else 0.65
        elif step_kind == "1:2":
            base = 0.62
        else:
            base = 0.50
    else:
        base = 0.45 if step_kind == "1:1" else 0.38

    length_penalty = (abs(n - m) / max(n, m, 1)) * 0.25
    conf = base + min(0.20, anchor_bonus * 0.12) - length_penalty
    return round(min(0.99, max(0.0, conf)), 4)


def align_clause(
    chakobsa_tokens: Sequence[str],
    gloss_tokens: Sequence[str],
    *,
    known_glosses: Mapping[str, set[str]] | None = None,
    clause_matched: bool = True,
) -> list[tuple[str, float]]:
    """Run deterministic monotonic DP alignment inside a single clause."""
    n = len(chakobsa_tokens)
    m = len(gloss_tokens)
    if n == 0:
        return []
    if m == 0:
        return [("", 0.0) for _ in range(n)]

    neg_inf = float("-inf")
    dp: list[list[float]] = [[neg_inf] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[int, int, str, float] | None]] = [
        [None] * (m + 1) for _ in range(n + 1)
    ]
    dp[0][0] = 0.0

    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue

            best_score = neg_inf
            best_step: tuple[int, int, str, float] | None = None

            def _try_candidate(
                prev_i: int, prev_j: int, cand_score: float, kind: str, anchor: float
            ) -> None:
                nonlocal best_score, best_step
                if round(cand_score, 6) > round(best_score, 6):
                    best_score = cand_score
                    best_step = (prev_i, prev_j, kind, anchor)

            # Evaluate transitions in deterministic tie-break order: 1:1, 1:2, 2:1, 1:0, 0:1
            if i >= 1 and j >= 1 and dp[i - 1][j - 1] != neg_inf:
                s, anchor = _pair_score(
                    chakobsa_tokens[i - 1],
                    gloss_tokens[j - 1],
                    i_mid=i - 0.5,
                    j_mid=j - 0.5,
                    n=n,
                    m=m,
                    is_clause_start=(i == 1 and j == 1),
                    known_glosses=known_glosses,
                )
                _try_candidate(i - 1, j - 1, dp[i - 1][j - 1] + s, "1:1", anchor)

            if i >= 1 and j >= 2 and dp[i - 1][j - 2] != neg_inf:
                combined_gloss = f"{gloss_tokens[j - 2]} {gloss_tokens[j - 1]}"
                s, anchor = _pair_score(
                    chakobsa_tokens[i - 1],
                    combined_gloss,
                    i_mid=i - 0.5,
                    j_mid=j - 1.0,
                    n=n,
                    m=m,
                    is_clause_start=(i == 1 and j == 2),
                    known_glosses=known_glosses,
                )
                _try_candidate(i - 1, j - 2, dp[i - 1][j - 2] + s - 0.15, "1:2", anchor)

            if i >= 2 and j >= 1 and dp[i - 2][j - 1] != neg_inf:
                combined_ch = f"{chakobsa_tokens[i - 2]} {chakobsa_tokens[i - 1]}"
                s, anchor = _pair_score(
                    combined_ch,
                    gloss_tokens[j - 1],
                    i_mid=i - 1.0,
                    j_mid=j - 0.5,
                    n=n,
                    m=m,
                    is_clause_start=(i == 2 and j == 1),
                    known_glosses=known_glosses,
                )
                _try_candidate(i - 2, j - 1, dp[i - 2][j - 1] + s - 0.15, "2:1", anchor)

            if i >= 1 and dp[i - 1][j] != neg_inf:
                ch_norm = normalize_key(chakobsa_tokens[i - 1])
                skip_penalty = 0.10 if ch_norm in _SKIPPABLE_CHAKOBSA else 0.35
                _try_candidate(i - 1, j, dp[i - 1][j] - skip_penalty, "1:0", 0.0)

            if j >= 1 and dp[i][j - 1] != neg_inf:
                gl_norm = normalize_key(gloss_tokens[j - 1])
                skip_penalty = 0.10 if gl_norm in _SKIPPABLE_GLOSS else 0.35
                _try_candidate(i, j - 1, dp[i][j - 1] - skip_penalty, "0:1", 0.0)

            dp[i][j] = best_score
            back[i][j] = best_step

    aligned: list[tuple[str, float]] = [("", 0.0) for _ in range(n)]
    cur_i, cur_j = n, m
    while cur_i > 0 or cur_j > 0:
        step = back[cur_i][cur_j]
        if step is None:
            break
        prev_i, prev_j, kind, anchor = step
        conf = _compute_confidence(
            step_kind=kind,
            n=n,
            m=m,
            anchor_bonus=anchor,
            clause_matched=clause_matched,
        )
        if kind == "1:1":
            aligned[prev_i] = (gloss_tokens[prev_j], conf)
        elif kind == "1:2":
            aligned[prev_i] = (f"{gloss_tokens[prev_j]} {gloss_tokens[prev_j + 1]}", conf)
        elif kind == "2:1":
            aligned[prev_i] = (gloss_tokens[prev_j], conf)
            aligned[prev_i + 1] = (gloss_tokens[prev_j], conf)
        elif kind == "1:0":
            aligned[prev_i] = ("", 0.0)
        cur_i, cur_j = prev_i, prev_j

    return aligned


def align_cue(
    cue: ScriptCue,
    *,
    known_glosses: Mapping[str, set[str]] | None = None,
) -> list[AlignedGloss]:
    """Align every Chakobsa token in a ScriptCue to its literal gloss span."""
    token_records: list[tuple[int, int, str, int]] = []
    ch_clauses: list[list[tuple[int, int, str]]] = []

    for line_index, line in enumerate(cue.translation_lines):
        tokens = tokenize_chakobsa(line)
        clause_groups: dict[int, list[tuple[int, int, str]]] = {}
        for tok in tokens:
            token_records.append((line_index, tok.token_index, tok.surface, tok.clause_index))
            clause_groups.setdefault(tok.clause_index, []).append(
                (line_index, tok.token_index, tok.surface)
            )
        for clause_idx in sorted(clause_groups):
            ch_clauses.append(clause_groups[clause_idx])

    if not token_records:
        return []

    if not cue.literal_gloss.strip():
        return [
            AlignedGloss(
                surface_token=surface,
                aligned_literal_gloss="",
                cleaned_meaning="",
                confidence=0.0,
                cue_id=cue.cue_id,
                alignment_method="none",
            )
            for _, _, surface, _ in token_records
        ]

    cleaned_gloss = strip_gloss_parentheticals(cue.literal_gloss)
    gl_clauses = [
        toks
        for chunk in _CLAUSE_SPLIT_RE.split(cleaned_gloss)
        if (toks := tokenize_literal_gloss(chunk))
    ]

    results: list[AlignedGloss] = []
    if ch_clauses and len(ch_clauses) == len(gl_clauses):
        for ch_group, gl_group in zip(ch_clauses, gl_clauses, strict=True):
            ch_surfaces = [item[2] for item in ch_group]
            pairs = align_clause(
                ch_surfaces,
                gl_group,
                known_glosses=known_glosses,
                clause_matched=True,
            )
            for (_, _, surface), (aligned_span, conf) in zip(ch_group, pairs, strict=True):
                results.append(
                    AlignedGloss(
                        surface_token=surface,
                        aligned_literal_gloss=aligned_span,
                        cleaned_meaning=clean_dictionary_gloss(aligned_span, ""),
                        confidence=conf,
                        cue_id=cue.cue_id,
                        alignment_method="monotonic_dp",
                    )
                )
        return results

    # Fallback: whole-cue alignment
    all_ch = [item[2] for item in token_records]
    all_gl = [tok for chunk in gl_clauses for tok in chunk]
    pairs = align_clause(
        all_ch,
        all_gl,
        known_glosses=known_glosses,
        clause_matched=False,
    )
    for (_, _, surface), (aligned_span, conf) in zip(token_records, pairs, strict=True):
        results.append(
            AlignedGloss(
                surface_token=surface,
                aligned_literal_gloss=aligned_span,
                cleaned_meaning=clean_dictionary_gloss(aligned_span, ""),
                confidence=conf,
                cue_id=cue.cue_id,
                alignment_method="monotonic_dp_fallback",
            )
        )
    return results


def align_occurrence(
    occurrence: SurfaceOccurrence,
    *,
    known_glosses: Mapping[str, set[str]] | None = None,
    cue_cache: dict[str, dict[tuple[int, int], AlignedGloss]] | None = None,
) -> AlignedGloss:
    """Align a SurfaceOccurrence, reusing a per-cue alignment cache when provided."""
    cue = occurrence.cue
    if cue_cache is not None and cue.cue_id in cue_cache:
        cached = cue_cache[cue.cue_id].get((occurrence.line_index, occurrence.token_index))
        if cached is not None:
            return cached

    aligned_list = align_cue(cue, known_glosses=known_glosses)
    per_cue_map: dict[tuple[int, int], AlignedGloss] = {}

    idx = 0
    for line_index, line in enumerate(cue.translation_lines):
        for tok in tokenize_chakobsa(line):
            if idx < len(aligned_list):
                per_cue_map[(line_index, tok.token_index)] = aligned_list[idx]
            idx += 1

    if cue_cache is not None:
        cue_cache[cue.cue_id] = per_cue_map

    found = per_cue_map.get((occurrence.line_index, occurrence.token_index))
    if found is not None:
        return found

    return AlignedGloss(
        surface_token=occurrence.surface,
        aligned_literal_gloss="",
        cleaned_meaning="",
        confidence=0.0,
        cue_id=cue.cue_id,
        alignment_method="none",
    )


def _singularize_english_noun(word: str) -> str:
    lower = word.lower()
    if lower in _IRREGULAR_NOUN_SINGULARS:
        return _IRREGULAR_NOUN_SINGULARS[lower]
    if lower in _SINGULAR_INVARIANT_NOUNS:
        return word
    if len(lower) <= 3:
        return word
    if lower.endswith(("ss", "us", "is", "ness", "ous", "ics")):
        return word
    if lower.endswith("ies") and len(lower) > 4:
        return word[:-3] + "y"
    if lower.endswith("ves") and len(lower) > 4:
        stem = word[:-3]
        if stem.lower().endswith(("li", "wi", "kni")):
            return stem + "fe"
        return stem + "f"
    if lower.endswith(("ches", "shes", "xes", "zes", "sses")) and len(lower) > 4:
        return word[:-2]
    if lower.endswith("s"):
        return word[:-1]
    return word


def _lemmatize_english_verb(word: str) -> str:
    lower = word.lower()
    if lower in _IRREGULAR_VERB_LEMMAS:
        return _IRREGULAR_VERB_LEMMAS[lower]

    if lower.endswith("ing") and len(lower) > 5:
        stem = lower[:-3]
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in {"s", "l", "z", "f"}:
            return stem[:-1]
        if stem in _SILENT_E_VERB_STEMS:
            return stem + "e"
        return stem

    if lower.endswith("ied") and len(lower) > 4:
        if lower[:-3] in {"d"}:
            return "die"
        return lower[:-3] + "y"

    if lower.endswith("ed") and len(lower) > 4:
        stem = lower[:-2]
        if len(stem) >= 3 and stem[-1] == stem[-2] and stem[-1] not in {"s", "l", "z", "f"}:
            # e.g. occurred -> occur, stopped -> stop; keep double-l like killed -> kill
            return stem[:-1]
        if stem in _SILENT_E_VERB_STEMS or stem.endswith(("iv", "id", "ov", "ak", "ic")):
            return stem + "e"
        return stem

    if lower.endswith("ies") and len(lower) > 4:
        return lower[:-3] + "y"

    if lower.endswith(("ches", "shes", "xes", "zes", "sses")) and len(lower) > 4:
        return lower[:-2]

    if (
        lower.endswith("s")
        and len(lower) > 3
        and lower not in _NON_S_DROP_VERBS
        and not lower.endswith("ss")
    ):
        return lower[:-1]

    return lower


def _clean_noun_gloss(tokens: list[str]) -> str:
    leading_all = _NOUN_LEADING_PREPS | _NOUN_LEADING_DETS
    while len(tokens) > 1 and tokens[0].lower() in leading_all:
        tokens = tokens[1:]

    while len(tokens) > 1 and tokens[-1].lower() in _NOUN_TRAILING_PRONOUNS:
        tokens = tokens[:-1]

    if not tokens:
        return ""

    singular_tokens = [*tokens[:-1], _singularize_english_noun(tokens[-1])]
    if len(singular_tokens) >= 2 and all(w[0].isupper() for w in singular_tokens if w):
        return " ".join(singular_tokens)
    return " ".join(w.lower() for w in singular_tokens)


def _clean_verb_gloss(tokens: list[str]) -> str:
    stripped_copula = False
    leading_verb_noise = {"to", *_VERB_SUBJECTS, *_VERB_AUXILIARIES}
    while len(tokens) > 1 and tokens[0].lower() in leading_verb_noise:
        if tokens[0].lower() in _VERB_COPULAS:
            stripped_copula = True
        tokens = tokens[1:]

    while len(tokens) > 1:
        last = tokens[-1].lower()
        if last in _VERB_TRAILING_OBJECTS or last == "to":
            tokens = tokens[:-1]
        else:
            break

    if not tokens:
        return ""

    lower_words = [w.lower() for w in tokens]
    if len(lower_words) == 1 and stripped_copula and lower_words[0] in _PREDICATE_ADJECTIVES:
        return f"to be {lower_words[0]}"

    lemmatized_head = _lemmatize_english_verb(lower_words[0])
    if lemmatized_head == "to" and len(lower_words) > 1:
        return f"to {' '.join(lower_words[1:])}"
    return f"to {' '.join([lemmatized_head, *lower_words[1:]])}"


def clean_dictionary_gloss(aligned_gloss: str, pos: str) -> str:
    """Strip pronominal and inflectional scaffolding to yield a dictionary-style English gloss."""
    cleaned = strip_gloss_parentheticals(aligned_gloss)
    cleaned = cleaned.strip(" \t\n\r.,!?;:\"'`“”‘’—–-")
    if not cleaned:
        return ""

    raw_tokens = [
        tok for tok in re.split(r"[\s\-]+", cleaned) if tok and any(c.isalnum() for c in tok)
    ]
    if not raw_tokens:
        return ""

    pos_norm = pos.strip().lower()
    if pos_norm in {"noun", "proper noun"}:
        return _clean_noun_gloss(raw_tokens)
    if pos_norm == "verb":
        return _clean_verb_gloss(raw_tokens)
    if pos_norm in {"adjective", "adverb"}:
        words = list(raw_tokens)
        while len(words) > 1 and words[0].lower() in (*_VERB_COPULAS, "the", "a", "an"):
            words = words[1:]
        return " ".join(w.lower() for w in words)
    if pos_norm == "interjection" and len(raw_tokens) == 1 and raw_tokens[0].upper() == "O":
        return "O"
    return " ".join(w.lower() for w in raw_tokens)


def aggregate_glosses(aligned_glosses: Sequence[AlignedGloss], pos: str) -> tuple[str, float]:
    """Aggregate cleaned meanings across attestations weighted by confidence * count."""
    if not aligned_glosses:
        return "", 0.0

    groups: dict[str, list[tuple[str, float]]] = {}
    for gloss in aligned_glosses:
        cleaned = clean_dictionary_gloss(gloss.aligned_literal_gloss, pos)
        if not cleaned:
            continue
        groups.setdefault(cleaned.lower(), []).append((cleaned, gloss.confidence))

    if not groups:
        return "", 0.0

    ranked_groups: list[tuple[float, int, str, float]] = []
    for _lower_key, items in groups.items():
        count = len(items)
        total_weight = sum(conf for _, conf in items)
        mean_conf = total_weight / count
        surface_weights: dict[str, float] = {}
        for surface, conf in items:
            surface_weights[surface] = surface_weights.get(surface, 0.0) + conf
        rep_surface = min(
            surface_weights.items(),
            key=lambda kv: (-round(kv[1], 6), kv[0]),
        )[0]
        ranked_groups.append((total_weight, count, rep_surface, mean_conf))

    ranked_groups.sort(key=lambda item: (-round(item[0], 6), -item[1], item[2].lower()))
    _, _, best_meaning, best_mean_conf = ranked_groups[0]
    return best_meaning, round(best_mean_conf, 4)
