# `chakobsa-tools` — Architecture & Design Specification

## 1. Overview & Goals

`chakobsa-tools` is a deterministic, repeatable Python CLI toolset that audits Chakobsa dialogue from *Dune: Part One* and *Dune: Part Two* against `wiki.languageinvention.com` to produce an actionable **punch-list** of undocumented Chakobsa vocabulary.

### Primary Objectives
1. **Harvest Red Links from Wiki Dialogue Pages:** Fetch configured dialogue pages on `wiki.languageinvention.com` (starting with `https://wiki.languageinvention.com/Dune:_Part_Two_dialogue`, plus any additional seed URLs) and extract all red-linked (missing) Chakobsa words alongside existing blue-linked entries.
2. **Leverage Live Wiki Paradigm Tables:** Fetch rendered HTML pages for existing wiki entries so that dynamically Lua-generated declension and conjugation tables are parsed directly from the site, strictly scoped to the `Chakobsa` language section.
3. **Cross-Reference Official Dialogue Scripts:** Parse `docs/scripts/master_dune1_dialogue.pdf` and `docs/scripts/master_dune2_dialogue.pdf` (Chakobsa lines only) to locate every attestation of each red-linked word along with its English dialogue, Chakobsa transcription, phonetic rendering, and literal word-for-word gloss.
4. **Deterministic Reverse-Engineering & Root Resolution:** Strip productive pronominal/clitic affixes, de-inflect verbs to their imperfective infinitives and nouns to their nominative singulars (plus adjectives, adverbs, prepositions, particles, and interjections), identify suspected base roots and root modifiers, and verify candidates against `wiki.languageinvention.com` to isolate **truly missing roots** (`MISSING_ROOT`), **missing derived modifier stems** (`MISSING_DERIVED_LEMMA`), **part-of-speech collisions** (`POS_COLLISION`), and **already-documented inflections** (`EXISTING_LEMMA_INFLECTION`).
5. **Emit Curator-Ready Outputs:** Generate two structured master CSV files (`master_punch_list.csv` and `master_attestations.csv`) plus task-focused split CSVs via a pluggable exporter architecture designed to support a future MediaWiki wikitext generator without touching core pipeline code.

### Non-Goals (Phase 1)
* No runtime LLM or external AI API calls; the entire pipeline is deterministic and reproducible.
* No automated writes/edits to `wiki.languageinvention.com` (read-only scraping + local output generation).
* No analysis of non-Chakobsa languages (Sardaukar, Atreides Battle Language, Harkonnen/Giedi Prime), Part 1 `VOICE COMMANDS`, proper names, or Herbert/Arabic loanwords.

---

## 2. High-Level System Architecture

```text
  ┌─────────────────────────────────────────┐     ┌────────────────────────────────────────┐
  │  Seed Wiki Dialogue URLs                │     │  Local Dialogue PDFs (docs/scripts/)   │
  │  (e.g., Dune:_Part_Two_dialogue)        │     │  - master_dune1_dialogue.pdf           │
  └───────────────────┬─────────────────────┘     │  - master_dune2_dialogue.pdf           │
                      │                           └───────────────────┬────────────────────┘
                      ▼                                               ▼
  ┌─────────────────────────────────────────┐     ┌────────────────────────────────────────┐
  │ 1. Wiki Dialogue Scraper (Cached HTTP)  │     │ 2. PDF Script Parser & Corpus Indexer  │
  │    - Extract red links (a.new)          │     │    - Parse cue blocks & strip headers  │
  │    - Extract blue links (seed lemmas)   │     │    - Exclude ABL, N/A, Sardaukar,      │
  └─────────┬──────────────────┬────────────┘     │      and Part 1 VOICE COMMANDS         │
            │                  │                  │    - Index surface tokens -> cues      │
            ▼                  ▼                  └───────────────────┬────────────────────┘
  ┌───────────────────┐ ┌───────────────────────────┐                 │
  │ 3. Wiki Paradigm  │ │ 4. Ignore Filter &        │                 │
  │    Harvester      │ │    Normalizer             │                 │
  │    - Fetch blue   │ │    - Skip proper nouns &  │                 │
  │      pages (HTML) │ │      loanwords            │                 │
  │    - Parse Lua    │ │    - Orthography variants │                 │
  │      tables under │ │      (s'h/sh, case, etc.) │                 │
  │      ==Chakobsa== │ └─────────────┬─────────────┘                 │
  └─────────┬─────────┘               │                               │
            │                         ▼                               │
            │           ┌───────────────────────────────────────────┐ │
            └──────────►│ 5. Affix Peeler & Paradigm Matcher        │◄┘
                        │    - Strip object/possessive/clitic affixes
                        │    - Match against harvested Lua tables   │
                        └─────────────────────┬─────────────────────┘
                                              │ (unmatched red links)
                                              ▼
                        ┌───────────────────────────────────────────┐
                        │ 6. Deterministic Morphological Analyzer   │
                        │    - Reverse-engineer verb INF / noun NOM │
                        │    - Identify base root + 18 modifiers    │
                        │    - Forward-inflect to verify round-trip │
                        │    - Probe wiki for candidate lemmas &    │
                        │      base roots (detect POS collisions)   │
                        └─────────────────────┬─────────────────────┘
                                              │
                                              ▼
                        ┌───────────────────────────────────────────┐
                        │ 7. Literal-Gloss Aligner & Classifier     │
                        │    - Align TRANSLATION <-> *Literal*      │
                        │    - Aggregate glosses & compute score    │
                        │    - Mark attested vs. *reconstructed     │
                        └─────────────────────┬─────────────────────┘
                                              │
                                              ▼
                        ┌───────────────────────────────────────────┐
                        │ 8. Exporter Layer (Pluggable)             │
                        │    - CsvExporter: master_punch_list.csv   │
                        │                   master_attestations.csv │
                        │    - (Future) MediaWikiExporter           │
                        └───────────────────────────────────────────┘
```

---

## 3. Repository & Directory Structure

The project uses **Python 3.11+** managed by **`uv`** (`pyproject.toml` + `uv.lock`).

```text
chakobsa-tools/
├── pyproject.toml                   # uv project config, dependencies, CLI entrypoint
├── uv.lock
├── README.md
├── config/
│   ├── sources.toml                 # Seed wiki dialogue URLs, rate limits, cache TTL
│   └── ignore_words.toml            # Proper names, Herbert/Arabic loanwords, noise tokens
├── docs/
│   ├── ARCHITECTURE.md              # This design specification
│   ├── scripts/
│   │   ├── master_dune1_dialogue.pdf
│   │   └── master_dune2_dialogue.pdf
│   └── grammar/                     # Authoritative Chakobsa grammar reference
│       ├── phonology_and_orthography.md
│       ├── pronouns_and_clitics.md
│       ├── noun_inflection.md
│       ├── verb_inflection.md
│       ├── root_modifiers.md
│       └── grammar_rules.json       # Machine-readable tables generated/used by analyzer
├── src/
│   └── chakobsa_tools/
│       ├── __init__.py
│       ├── cli.py                   # Typer/Click CLI entrypoints
│       ├── config.py                # TOML config loaders
│       ├── models.py                # Typed dataclasses for cues, wiki entries, analyses
│       ├── wiki/
│       │   ├── client.py            # Disk-cached, rate-limited httpx client
│       │   ├── dialogue_scraper.py  # Red-link & blue-link extractor for dialogue pages
│       │   └── entry_parser.py      # Chakobsa-scoped HTML & Lua-table parser
│       ├── scripts/
│       │   ├── pdf_parser.py        # pdfplumber cue block extractor & filters
│       │   ├── tokenizer.py         # Chakobsa-aware tokenization & normalization
│       │   └── gloss_aligner.py     # TRANSLATION <-> *Literal gloss* token aligner
│       ├── morphology/
│       │   ├── affix_peeler.py      # Productive pronoun & clitic prefix/suffix stripper
│       │   ├── deinflector.py       # Rule-based verb/noun/modifier reverse-engineer
│       │   ├── forward_inflector.py # Forward paradigm generator for round-trip validation
│       │   └── root_modifiers.py    # 18 root-modifier catalog & semantic hints
│       ├── pipeline/
│       │   ├── matcher.py           # Wiki lookup, probe, collision & root classification
│       │   └── orchestrator.py      # End-to-end audit runner
│       └── exporters/
│           ├── base.py              # Exporter Protocol
│           ├── csv_exporter.py      # master_punch_list.csv + master_attestations.csv writer
│           └── mediawiki_exporter.py# Stub/interface placeholder for Phase 2
├── tests/
│   ├── fixtures/
│   │   ├── wiki_html/               # Saved HTML snapshots (dialogue page, noun, verb, multi-lang)
│   │   └── script_snippets/         # Extracted PDF text edge cases
│   ├── test_pdf_parser.py
│   ├── test_wiki_parser.py
│   ├── test_affix_peeler.py
│   ├── test_morphology.py
│   ├── test_gloss_aligner.py
│   └── test_pipeline_integration.py
├── .cache/                          # Git-ignored HTTP HTML cache & parsed PDF cache
└── output/                          # Generated master_punch_list.csv & master_attestations.csv
```

---

## 4. Component Design

### 4.1 Wiki Client & HTML Scrapers (`wiki/`)

* **HTTP Transport & Caching (`client.py`):**
  * Uses `httpx` with a polite, configurable rate limit (default: 3 requests/second), exponential backoff on 429/5xx, and a descriptive `User-Agent` header (e.g., `chakobsa-tools/0.1 (wiki.languageinvention.com audit)`).
  * Stores raw HTML responses and HTTP status codes (including 404s) in `.cache/wiki/` keyed by normalized page title/URL with configurable TTL and `--refresh-cache` / `--offline` CLI flags.
* **Dialogue Page Scraper (`dialogue_scraper.py`):**
  * Fetches each configured seed URL (starting with `https://wiki.languageinvention.com/Dune:_Part_Two_dialogue`).
  * Restricts DOM traversal to the MediaWiki main article body (`#mw-content-text .mw-parser-output`), ignoring navigation chrome, TOC, edit links, and categories.
  * Extracts:
    * **Red links:** `<a class="new" ...>` elements—capturing both the target page title (parsed from `title=` query param or `href`) and the displayed surface text, plus the surrounding dialogue line context on the wiki page.
    * **Blue links:** Standard internal wiki links (excluding `Category:`, `File:`, `Special:`, `Template:`, `Help:`, and external links)—forming the initial set of known wiki pages to harvest Lua inflection tables from.
* **Entry & Lua-Table Parser (`entry_parser.py`):**
  * Fetches live rendered HTML pages (`https://wiki.languageinvention.com/<Title>`) so all Lua-generated declension and conjugation tables are present in the DOM.
  * **Strict Language Scoping:** Because many pages on `wiki.languageinvention.com` document multiple conlangs (e.g., Castithan, Dothraki, High Valyrian, and Chakobsa on the same page), the parser locates the `Chakobsa` language heading (`h2` or equivalent section wrapper) and extracts content **only up to the next sibling language heading**. Pages that return HTTP 200 but lack a `Chakobsa` section are treated as *missing in Chakobsa*.
  * Extracts per Chakobsa entry:
    * Lemma title & canonical lowercase form.
    * Parts of speech present (headings such as `Noun`, `Verb`, `Adjective`, `Adverb`, `Preposition`, `Pronoun`, `Particle`, `Interjection`, `Root Modifier`).
    * English definitions (`<ol><li>` glosses under each POS).
    * Etymology root & modifier metadata (e.g., `"From the root zam + -t"` or `"From the root ddaim"`), when present.
    * **All inflected surface forms** from Lua-rendered declension/conjugation tables (`table.inflection-table` / collapsible wikitable blocks), mapping each normalized surface form → `(lemma, pos, grammatical_slot)`.

### 4.2 PDF Script Parser & Corpus Indexer (`scripts/pdf_parser.py`)

* Uses `pdfplumber` to extract layout-clean text from `docs/scripts/master_dune1_dialogue.pdf` and `docs/scripts/master_dune2_dialogue.pdf`.
* **State-Machine Cue Parser:**
  * Strips recurring page headers/footers (`Dune Language Translations ...`, `Dune: Part Two Language Translations ...`, `CONTINUED:`, `(CONTINUED)`, page numbers, and trailing revision `*` markers).
  * Segments on horizontal divider lines (`---...---`) into structured `ScriptCue` records:
    * `script_id` (`dune1` | `dune2`), `scene_heading`, `audio_files` (e.g., `STILGAR_DUNE2_19.mp3`), `speaker`, `english_line`, `translation_lines` (Chakobsa), `phonetic_lines`, and `literal_gloss` (`*...*`).
* **Strict Chakobsa Filtering:**
  * Drops cues where `TRANSLATION` is `(Please see video.)` (Atreides Battle Language) or `N/A` (Harkonnen / Giedi Prime).
  * Drops cues belonging to excluded scenes/sections:
    * Part 1 `SARDAUKAR PRIEST` / Salusa Secundus chant.
    * Part 1 `VOICE COMMANDS` section (excluded per project scope).
    * Configurable speaker/scene exclusion rules in `config/sources.toml`.
* **Chakobsa Tokenizer (`tokenizer.py`):**
  * Preserves internal hyphens for case-prefixed forms (`a-reshme`, `un-yuchkim`, `is-nata`, `sa-garga`, `uzzulluth-ho`, `jaraamas-ha`) while stripping external sentence punctuation (`,`, `.`, `!`, `?`, `:`, `—`, `--`, quotes).
  * **Preserves apostrophes (`'`) as consonant letters** (glottal stop in Chakobsa orthography), never splitting a word on `'`.
  * Normalizes lookup keys (case-folded, orthographic `s'h` ↔ `sh` equivalence checked alongside exact form) while retaining original script spelling and capitalization for display.

### 4.3 Ignore List & Normalization (`config/ignore_words.toml`)

* Maintains categorized skip lists loaded at runtime:
  * `proper_nouns`: e.g., `paul`, `atreidis`, `stilgar`, `jamis`, `liiyet`, `chani`, `tabr`, `jeske`, `sardaakra`, `usla`, `arrakis`, etc.
  * `loanwords`: e.g., `lisan`, `lisaan`, `al`, `gaib`, `gayib`, `ghaib`, `mahdi`, `mahda`, `mwad`, `mwaddib`, `dib`, `shai`, `huluud`, `shaya`, `sayyadina`, `kwisats`, `khaderach`, `sihaya`, `fedaikin`, `sietch`, `sich`, `saich`.
  * `non_lexical`: laughter/onomatopoeia/elongated interjections if desired (e.g., `he`, `hann`).
* Every ignored token is still counted in run summary metrics so nothing disappears silently.

### 4.4 Productive Affix Peeler (`morphology/affix_peeler.py`)

Because the wiki's Lua tables generate inflectional paradigms (noun cases/numbers and verb voice/aspect/person) but do **not** enumerate every attached pronoun or clitic combination, the affix peeler generates ranked candidate peelings before paradigm lookup and before de-inflection (see `docs/grammar/pronouns_and_clitics.md` for full tables):

1. **Proclitics / Prepositional Prefixes:** `sa-`/`sah-`, `h'-`, `a-`, `un-`/`um-`, `is-`/`iz-`/`ish-`, and non-hyphenated V-initial case prefixes (`n-`, `h-`, `s-`).
2. **Enclitic Object Pronouns (verbs & prepositions):** Non-final (`-ni`, `-sha`, `-la`, `-ma`, `-ga`, `-bi`, `-ba`) and final (`-nii`, `-shii`, `-ho`, `-ma`, `-kaa`, `-bit`, `-bet`), including stacked pronouns (`-la` + `-nii`).
3. **Dependent Possessive / Subject Pronouns (nouns & prepositions):** `-yi`/`-ii`, `-sh`/`-ash`, `-ha`/`-aha`, `-m`/`-im`, `-k`/`-ak`, `-bit`, `-bet`.
4. **Precedence Rule:** Always test the **unpeeled** token against the wiki paradigm index first, then single-affix peelings, then prefix+suffix peelings, ranking exact unpeeled matches highest to avoid false over-stripping.

### 4.5 Deterministic Morphological Analyzer & Round-Trip Verifier (`morphology/`)

For any red-linked token that does not match an existing wiki paradigm after affix peeling, the analyzer applies rule-based Chakobsa morphology derived from `docs/grammar/`:

1. **Verb De-Inflection** (`docs/grammar/verb_inflection.md`): Reconstructs imperfective infinitives (`CVCa` / `VCa` for unmodified verbs; `CVCaMa` for modified verbs) across Standard, Causative, and Passive × Imperfective and Perfective, reversing digraph gemination and voicing assimilation.
2. **Noun De-Inflection** (`docs/grammar/noun_inflection.md`): Reconstructs nominative singulars (`-i` for unmodified nouns; `-iM` for modified nouns) across all 6 cases × 2 numbers, reversing plural vowel ablaut, consonant assimilation, and syncope.
3. **Other Parts of Speech:** Recognizes `-y` adjectives (`-ii`) and augmentative/comparative adjectives (`-aiz`), plus adverbs, prepositions, particles, and interjections via literal gloss + syntactic position.
4. **Forward-Inflection Round-Trip Check (`forward_inflector.py`):** Every candidate `(lemma, pos, morph_tags)` is forward-inflected to verify it reproduces the exact observed surface form.
5. **Base-Root Decomposition (`root_modifiers.py`):** Checks each candidate lemma against the 18 root modifiers (`docs/grammar/root_modifiers.md`) to hypothesize `(suspected_base_root, modifier, category)`.
6. **Live Wiki Verification (`pipeline/matcher.py`):**
   * Probes `https://wiki.languageinvention.com/<CandidateLemma>` (cached) to detect `EXISTING_LEMMA_INFLECTION` and `POS_COLLISION`.
   * Probes `https://wiki.languageinvention.com/<SuspectedBaseRoot>` (cached) to distinguish `MISSING_DERIVED_LEMMA` (base root exists on wiki) from **`MISSING_ROOT`** (base root also missing).

### 4.6 Literal-Gloss Aligner & Meaning Inference (`scripts/gloss_aligner.py`)

* Strips parenthetical implied English words (`(is)`, `(are)`, `(a)`, `(the)`, `(It is)`, `(Expression)`) from the script's `*Literal translation.*` line.
* Performs monotonic sequence alignment between Chakobsa `TRANSLATION` tokens and literal-gloss tokens, anchored by known wiki words, punctuation boundaries, and morphosyntactic cues (`to-`, `of-`, `in-`, `-me`, `-him`, etc.).
* Strips grammatical scaffolding to yield clean dictionary-style English glosses, aggregates across all attestations of a lemma, and marks reconstructed lemmas with `*` if the citation form never appears verbatim in the scripts.

### 4.7 Classification & Status Taxonomy

| Status | Meaning | Curator Action |
| :--- | :--- | :--- |
| `MISSING_ROOT` | Neither the lemma nor its underlying base root has a Chakobsa wiki entry. | **High priority:** Create root + lemma page(s). |
| `MISSING_DERIVED_LEMMA` | Underlying base root exists on the wiki, but this root-modifier derivative does not. | Create derived lemma page linked to existing root. |
| `POS_COLLISION` | Lemma page (or homograph) exists on wiki under a different POS than attested in script. | Add missing POS section (or separate verb/noun entry). |
| `EXISTING_LEMMA_INFLECTION` | Red-linked token is an inflected/suffixed form of an already-documented wiki lemma. | Fix red link on dialogue page to pipe to existing lemma (`[[lemma\|form]]`). |
| `UNATTESTED_IN_SCRIPTS` | Red link found on wiki dialogue page, but token not found in parsed PDF scripts. | Verify spelling on wiki dialogue page vs. PDF script. |
| `NEEDS_REVIEW` | Multiple competing lemma hypotheses with similar scores, or low gloss-alignment confidence. | Manual linguistic review required. |

### 4.8 Exporter Layer (`exporters/`)

```python
class Exporter(Protocol):
    def export(
        self,
        entries: Sequence[PunchListEntry],
        attestations: Sequence[AttestationRecord],
        output_dir: Path,
    ) -> list[Path]: ...
```

#### Phase 1 Output: `CsvExporter` (Master Files + Task-Focused Split Files)

1. **`output/master_punch_list.csv`** (master punch list, one row per unique candidate lemma / finding, sorted by priority status → frequency → lemma):
   `entry_id`, `status`, `redlink_titles`, `attested_forms`, `lemma`, `pos`, `inferred_meaning`, `suspected_base_root`, `root_modifier`, `morphological_notes`, `is_reconstructed`, `base_root_on_wiki`, `base_root_wiki_gloss`, `collision_wiki_page`, `alternate_hypotheses`, `attestation_count`, `confidence`, `sample_cue_ids`.
2. **`output/master_attestations.csv`** (one row per script occurrence of every punch-list item):
   `entry_id`, `lemma`, `surface_token`, `redlink_source_url`, `script_id`, `scene`, `cue_id`, `speaker`, `aligned_literal_gloss`, `chakobsa_line`, `phonetic_line`, `literal_line`, `english_line`.
3. **Five task-focused split CSVs** (each projected to the columns relevant for that editor workflow):
   - `output/missing_roots.csv` (`MISSING_ROOT`)
   - `output/missing_derived_lemmas.csv` (`MISSING_DERIVED_LEMMA`)
   - `output/pos_collisions.csv` (`POS_COLLISION`)
   - `output/needs_review.csv` (`NEEDS_REVIEW`)
   - `output/existing_lemma_inflections.csv` (`EXISTING_LEMMA_INFLECTION`)

#### Phase 2 Extension Point: `MediaWikiExporter`
* Implements the same `Exporter` protocol to emit a MediaWiki punch-list page or per-lemma starter wikitext stubs.

---

## 5. CLI & Configuration Interface

Installed as a `uv`-managed console script (`uv run chakobsa-audit ...`):

```bash
uv run chakobsa-audit run
uv run chakobsa-audit run --url https://wiki.languageinvention.com/Dune:_Part_Two_dialogue --output-dir output/
uv run chakobsa-audit run --offline
uv run chakobsa-audit inspect jaraagaha
uv run chakobsa-audit parse-scripts --stats
```

### Key Dependencies (`pyproject.toml`)
* `httpx`, `beautifulsoup4`, `lxml`, `pdfplumber`, `typer`, `rich`, `pytest`, `pytest-httpx`.

---

## 6. Testing & Validation Strategy

* **Unit Tests (Offline & Fast):** `test_pdf_parser.py`, `test_wiki_parser.py` (with saved HTML fixtures including multi-language pages), `test_affix_peeler.py`, `test_morphology.py` (full round-trip across all grammar tables), and `test_gloss_aligner.py`.
* **Gold-Standard Integration Checkpoints:**
  * `jaraagaha` → `*jaraga` (verb, `MISSING_DERIVED_LEMMA` from `jara` + `-g`, gloss `"to speak"`)
  * `hajaagaha` + `hajaga` → `hajaga` (verb, attested—no `*`, `MISSING_ROOT`, gloss `"to learn"`)
  * `kala` + `kaalik` → `*kali` (noun, `MISSING_ROOT`, gloss `"mother"`)
  * `kalidh` → `kalidh` (noun, attested, gloss `"Reverend Mother"`)
  * `kalagash` → `*kalig` (noun, `kal-` + `-g`, gloss `"grandmother"`)
  * `kalhaha` → `*kalih` (noun, `kal-` + `-h`, gloss `"heritage"`)