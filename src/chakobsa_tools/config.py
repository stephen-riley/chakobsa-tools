"""Typed configuration and grammar-rules loaders for chakobsa-tools."""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SOURCES_PATH = _REPO_ROOT / "config" / "sources.toml"
_DEFAULT_IGNORE_WORDS_PATH = _REPO_ROOT / "config" / "ignore_words.toml"
_DEFAULT_GRAMMAR_RULES_PATH = _REPO_ROOT / "docs" / "grammar" / "grammar_rules.json"


def _resolve_path(path: Path | str | None, default: Path) -> Path:
    if path is None:
        return default
    return Path(path)


@dataclass(frozen=True)
class WikiConfig:
    """Wiki HTTP scraping, rate-limiting, and disk-cache settings."""

    base_url: str
    dialogue_urls: tuple[str, ...]
    user_agent: str
    requests_per_second: float
    max_retries: int
    cache_dir: str
    cache_ttl_hours: int
    form_of_max_depth: int


@dataclass(frozen=True)
class ScriptFileConfig:
    """Configured local dialogue PDF source."""

    id: str
    path: str


@dataclass(frozen=True)
class SceneSpeakerExclusionRule:
    """Rule excluding a cue when both scene substring and speaker match."""

    scene_substring: str
    speaker: str


@dataclass(frozen=True)
class ScriptExclusionsConfig:
    """Chakobsa-filtering exclusion rules for script PDF parsing."""

    translation_exact: tuple[str, ...]
    speakers: tuple[str, ...]
    scene_substrings: tuple[str, ...]
    scene_speaker_rules: tuple[SceneSpeakerExclusionRule, ...]


@dataclass(frozen=True)
class ScriptsConfig:
    """Local script PDF parsing and caching configuration."""

    cache_dir: str
    files: tuple[ScriptFileConfig, ...]
    exclusions: ScriptExclusionsConfig


@dataclass(frozen=True)
class SourcesConfig:
    """Top-level runtime source configuration loaded from config/sources.toml."""

    wiki: WikiConfig
    scripts: ScriptsConfig


@dataclass(frozen=True)
class IgnoreWordsConfig:
    """Categorized lowercase ignore sets loaded from config/ignore_words.toml."""

    proper_nouns: frozenset[str]
    loanwords: frozenset[str]
    non_lexical: frozenset[str]
    phrases: frozenset[str]

    @property
    def all_single_words(self) -> frozenset[str]:
        """Return the union of single-token ignore sets."""
        return self.proper_nouns | self.loanwords | self.non_lexical

    def category_for(self, token: str) -> str | None:
        """Return the ignore category name for a token or phrase, or None if not ignored."""
        normalized = token.strip().lower()
        if not normalized:
            return None
        if normalized in self.proper_nouns:
            return "proper_nouns"
        if normalized in self.loanwords:
            return "loanwords"
        if normalized in self.non_lexical:
            return "non_lexical"
        if normalized in self.phrases:
            return "phrases"
        return None

    def is_ignored(self, token: str) -> bool:
        """Return True when the normalized token or phrase is in any ignore category."""
        return self.category_for(token) is not None


@dataclass(frozen=True)
class VoicingPair:
    """A voiceless/voiced consonant pair participating in assimilation."""

    voiceless: str
    voiced: str


@dataclass(frozen=True)
class AssimilationRule:
    """A consonant or prefix place/voicing assimilation rule."""

    base: str
    assimilated: str
    before: tuple[str, ...]


@dataclass(frozen=True)
class PhonologyRules:
    """Chakobsa orthographic inventory and phonological alternation rules."""

    single_consonants: tuple[str, ...]
    digraphs: tuple[str, ...]
    digraph_ipa: dict[str, str]
    digraph_gemination: dict[str, str]
    short_vowels: tuple[str, ...]
    long_vowels: tuple[str, ...]
    diphthongs: tuple[str, ...]
    voicing_pairs: tuple[VoicingPair, ...]
    place_assimilation: dict[str, AssimilationRule]
    plural_ablaut: dict[str, tuple[str, ...]]
    passive_3sg_variants: tuple[str, ...]


@dataclass(frozen=True)
class ProcliticRule:
    """A proclitic or prepositional prefix with its surface variants."""

    canonical: str
    variants: tuple[str, ...]
    v_initial_variant: str | None
    function: str
    gloss: str
    examples: tuple[str, ...]


@dataclass(frozen=True)
class DependentPronounForms:
    """Post-vocalic and post-consonantal allomorphs of a dependent pronoun."""

    post_v: str
    post_c: str


@dataclass(frozen=True)
class PrepositionStemRule:
    """A preposition stem that accepts attached pronominal suffixes."""

    stem: str
    gloss: str
    pronominal_type: str
    forms: tuple[str, ...]


@dataclass(frozen=True)
class PronounsAndCliticsRules:
    """Complete pronoun, dependent possessive, object, and proclitic tables."""

    persons: tuple[str, ...]
    proclitics: tuple[ProcliticRule, ...]
    independent: dict[str, tuple[str, ...]]
    dependent_possessive: dict[str, DependentPronounForms]
    non_final_object: dict[str, str]
    final_object: dict[str, str]
    preposition_stems: dict[str, PrepositionStemRule]


@dataclass(frozen=True)
class VerbInflectionRules:
    """Verb conjugation templates and live-wiki Lua alternate templates."""

    voices: tuple[str, ...]
    aspects: tuple[str, ...]
    slots: tuple[str, ...]
    citation_slot: dict[str, str]
    subordinators_triggering_pfv_inf: tuple[str, ...]
    template_placeholders: dict[str, str]
    unmodified: dict[str, dict[str, dict[str, str | None]]]
    modified: dict[str, dict[str, dict[str, str | None]]]
    alternate_templates: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class NounInflectionRules:
    """Noun declension templates for Class 1, Class 2, and derived POS suffixes."""

    cases: tuple[str, ...]
    numbers: tuple[str, ...]
    citation_slot: dict[str, str]
    oblique_prefix_map: dict[str, dict[str, Any]]
    class1_unmodified: dict[str, Any]
    class2_modified: dict[str, Any]
    other_pos_suffixes: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class RootModifierRule:
    """Semantic metadata and examples for one of the 18 Chakobsa root modifiers."""

    modifier: str
    category: str
    description: str
    gloss_hints: tuple[str, ...]
    examples: tuple[str, ...]


@dataclass(frozen=True)
class GrammarRules:
    """Machine-readable Chakobsa grammar rules compiled from docs/grammar/."""

    version: str
    sources: tuple[str, ...]
    phonology: PhonologyRules
    pronouns_and_clitics: PronounsAndCliticsRules
    verb_inflection: VerbInflectionRules
    noun_inflection: NounInflectionRules
    root_modifiers: dict[str, RootModifierRule]


def load_sources_config(path: Path | str | None = None) -> SourcesConfig:
    """Load and validate config/sources.toml into a SourcesConfig dataclass."""
    resolved = _resolve_path(path, _DEFAULT_SOURCES_PATH)
    with resolved.open("rb") as fh:
        raw = tomllib.load(fh)

    wiki_raw = raw["wiki"]
    wiki = WikiConfig(
        base_url=str(wiki_raw["base_url"]),
        dialogue_urls=tuple(str(url) for url in wiki_raw["dialogue_urls"]),
        user_agent=str(wiki_raw["user_agent"]),
        requests_per_second=float(wiki_raw["requests_per_second"]),
        max_retries=int(wiki_raw["max_retries"]),
        cache_dir=str(wiki_raw["cache_dir"]),
        cache_ttl_hours=int(wiki_raw["cache_ttl_hours"]),
        form_of_max_depth=int(wiki_raw["form_of_max_depth"]),
    )

    scripts_raw = raw["scripts"]
    excl_raw = scripts_raw["exclusions"]
    exclusions = ScriptExclusionsConfig(
        translation_exact=tuple(str(item) for item in excl_raw["translation_exact"]),
        speakers=tuple(str(item) for item in excl_raw["speakers"]),
        scene_substrings=tuple(str(item) for item in excl_raw["scene_substrings"]),
        scene_speaker_rules=tuple(
            SceneSpeakerExclusionRule(
                scene_substring=str(rule["scene_substring"]),
                speaker=str(rule["speaker"]),
            )
            for rule in excl_raw["scene_speaker_rules"]
        ),
    )
    scripts = ScriptsConfig(
        cache_dir=str(scripts_raw["cache_dir"]),
        files=tuple(
            ScriptFileConfig(id=str(item["id"]), path=str(item["path"]))
            for item in scripts_raw["files"]
        ),
        exclusions=exclusions,
    )
    return SourcesConfig(wiki=wiki, scripts=scripts)


def load_ignore_words(path: Path | str | None = None) -> IgnoreWordsConfig:
    """Load config/ignore_words.toml into normalized lowercase frozensets."""
    resolved = _resolve_path(path, _DEFAULT_IGNORE_WORDS_PATH)
    with resolved.open("rb") as fh:
        raw = tomllib.load(fh)

    def _norm_set(key: str) -> frozenset[str]:
        return frozenset(str(item).strip().lower() for item in raw.get(key, []))

    return IgnoreWordsConfig(
        proper_nouns=_norm_set("proper_nouns"),
        loanwords=_norm_set("loanwords"),
        non_lexical=_norm_set("non_lexical"),
        phrases=_norm_set("phrases"),
    )


def load_grammar_rules(path: Path | str | None = None) -> GrammarRules:
    """Load docs/grammar/grammar_rules.json into typed GrammarRules dataclasses."""
    resolved = _resolve_path(path, _DEFAULT_GRAMMAR_RULES_PATH)
    with resolved.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    phon_raw = raw["phonology"]
    phonology = PhonologyRules(
        single_consonants=tuple(phon_raw["single_consonants"]),
        digraphs=tuple(phon_raw["digraphs"]),
        digraph_ipa=dict(phon_raw["digraph_ipa"]),
        digraph_gemination=dict(phon_raw["digraph_gemination"]),
        short_vowels=tuple(phon_raw["short_vowels"]),
        long_vowels=tuple(phon_raw["long_vowels"]),
        diphthongs=tuple(phon_raw["diphthongs"]),
        voicing_pairs=tuple(
            VoicingPair(voiceless=pair["voiceless"], voiced=pair["voiced"])
            for pair in phon_raw["voicing_pairs"]
        ),
        place_assimilation={
            name: AssimilationRule(
                base=rule["base"],
                assimilated=rule["assimilated"],
                before=tuple(rule["before"]),
            )
            for name, rule in phon_raw["place_assimilation"].items()
        },
        plural_ablaut={
            vowel: tuple(variants) for vowel, variants in phon_raw["plural_ablaut"].items()
        },
        passive_3sg_variants=tuple(phon_raw["passive_3sg_variants"]),
    )

    pron_raw = raw["pronouns_and_clitics"]
    pronouns_and_clitics = PronounsAndCliticsRules(
        persons=tuple(pron_raw["persons"]),
        proclitics=tuple(
            ProcliticRule(
                canonical=item["canonical"],
                variants=tuple(item["variants"]),
                v_initial_variant=item["v_initial_variant"],
                function=item["function"],
                gloss=item["gloss"],
                examples=tuple(item["examples"]),
            )
            for item in pron_raw["proclitics"]
        ),
        independent={
            person: tuple(forms) for person, forms in pron_raw["independent"].items()
        },
        dependent_possessive={
            person: DependentPronounForms(post_v=forms["post_v"], post_c=forms["post_c"])
            for person, forms in pron_raw["dependent_possessive"].items()
        },
        non_final_object=dict(pron_raw["non_final_object"]),
        final_object=dict(pron_raw["final_object"]),
        preposition_stems={
            key: PrepositionStemRule(
                stem=stem["stem"],
                gloss=stem["gloss"],
                pronominal_type=stem["pronominal_type"],
                forms=tuple(stem["forms"]),
            )
            for key, stem in pron_raw["preposition_stems"].items()
        },
    )

    verb_raw = raw["verb_inflection"]
    verb_inflection = VerbInflectionRules(
        voices=tuple(verb_raw["voices"]),
        aspects=tuple(verb_raw["aspects"]),
        slots=tuple(verb_raw["slots"]),
        citation_slot=dict(verb_raw["citation_slot"]),
        subordinators_triggering_pfv_inf=tuple(verb_raw["subordinators_triggering_pfv_inf"]),
        template_placeholders=dict(verb_raw["template_placeholders"]),
        unmodified=verb_raw["unmodified"],
        modified=verb_raw["modified"],
        alternate_templates={
            key: tuple(templates)
            for key, templates in verb_raw["alternate_templates"].items()
        },
    )

    noun_raw = raw["noun_inflection"]
    noun_inflection = NounInflectionRules(
        cases=tuple(noun_raw["cases"]),
        numbers=tuple(noun_raw["numbers"]),
        citation_slot=dict(noun_raw["citation_slot"]),
        oblique_prefix_map=noun_raw["oblique_prefix_map"],
        class1_unmodified=noun_raw["class1_unmodified"],
        class2_modified=noun_raw["class2_modified"],
        other_pos_suffixes=tuple(noun_raw["other_pos_suffixes"]),
    )

    root_modifiers = {
        key: RootModifierRule(
            modifier=item["modifier"],
            category=item["category"],
            description=item["description"],
            gloss_hints=tuple(item["gloss_hints"]),
            examples=tuple(item["examples"]),
        )
        for key, item in raw["root_modifiers"].items()
    }

    return GrammarRules(
        version=str(raw["version"]),
        sources=tuple(raw["sources"]),
        phonology=phonology,
        pronouns_and_clitics=pronouns_and_clitics,
        verb_inflection=verb_inflection,
        noun_inflection=noun_inflection,
        root_modifiers=root_modifiers,
    )
