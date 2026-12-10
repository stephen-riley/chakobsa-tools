# `chakobsa-tools` — Phase 2 Architecture & Design Specification

**Builds on:** `docs/ARCHITECTURE_PHASE1.md` (Phase 1: Wiki Red-Link Audit Pipeline)

## 1. Overview & Goals

Phase 1 relied on an existing wiki dialogue page (such as `Dune:_Part_Two_dialogue`) to supply red links as the starting list of words to investigate. Phase 2 removes that dependency so `chakobsa-tools` can process brand-new official dialogue PDFs (e.g., *Dune: Part Three*) on day one—before any wiki dialogue page exists—and even **generate** the wiki dialogue page itself.

### Primary Objectives
1. **Multi-Environment Wiki Support (`prod` & `sandbox`):** Support targeting either `https://wiki.languageinvention.com` or `https://sandbox.languageinvention.com` via named environments in `config/sources.toml` and CLI flags (`--wiki-env`), with strict hostname-isolated disk caches (laying the groundwork for Phase 3 automated page creation on sandbox).
2. **Full Chakobsa Paradigm Index (Option C — Hybrid):** Recursively crawl `Category:Chakobsa_language` via the MediaWiki API to build a complete, disk-cached local index of all documented Chakobsa lemmas and their Lua-rendered inflection tables, paired with on-demand wiki probing as a fallback.
3. **PDF Pre-Flight Inspection (`inspect-pdf`):** Quickly analyze any new dialogue PDF to list speakers, scenes, and flag non-Chakobsa orthography/diacritics so curators can configure exclusion rules in seconds.
4. **PDF-Only Audit Mode (`audit-pdf`):** Audit one or more dialogue PDFs directly against the full Chakobsa Paradigm Index—no wiki dialogue page required—with automatic `LIKELY_PROPER_NOUN` bucketing for new film names and a coverage summary funnel.
5. **Wiki Dialogue Page Generator (`generate-wiki`):** Generate MediaWiki `<screenplay>` wikitext from a dialogue PDF with lemma-piped links (`[[lemma|surface]]`), ALL-CAPS preservation (`[[Chifthit|CHIFTHIT]]`), multi-word phrase grouping, verbatim proper-noun/loanword linking, and `<!-- NEEDS_REVIEW -->` comments on low-confidence reconstructed words.
6. **Wiki Diff Benchmark (`diff-wiki`):** Fetch live raw wikitext (e.g., `Dune:_Part_Two_dialogue?action=raw`) and compare it against our generated output, separating structural diffs from link-resolution diffs to validate the entire pipeline against *Dune: Part Two* before *Dune: Part Three* arrives.

---

## 2. High-Level Phase 2 Architecture

```text
  ┌──────────────────────────────────────────────┐    ┌────────────────────────────────────┐
  │  MediaWiki API (prod or sandbox)             │    │  New Dialogue PDF(s)               │
  │  Category:Chakobsa_language (recursive BFS)  │    │  (e.g., master_dune3_dialogue.pdf) │
  └──────────────────────┬───────────────────────┘    └─────────────────┬──────────────────┘
                         │                                              │
                         ▼                                              ▼
  ┌──────────────────────────────────────────────┐    ┌────────────────────────────────────┐
  │ 1. Category Crawler & Paradigm Indexer       │    │ 2. PDF Pre-Flight & Cue Parser     │
  │    - Cycle-safe subcategory traversal        │    │    - inspect-pdf: speakers/scenes  │
  │    - Exclude non-lexical & form-of stubs     │    │      + non-Chakobsa char flags     │
  │    - Fetch rendered HTML (Lua tables)        │    │    - Parse Chakobsa cues & tokens  │
  │    - Hostname-isolated cache + refresh       │    │    - Multi-word phrase matcher     │
  └──────────────────────┬───────────────────────┘    └─────────────────┬──────────────────┘
                         │                                              │
                         └──────────────────────┬───────────────────────┘
                                                ▼
                         ┌──────────────────────────────────────────────┐
                         │ 3. Unified Token Resolution Engine           │
                         │    - Tier 0: Full Paradigm Index lookup      │
                         │    - Tier 1-4: Affix Peeler + Index lookup   │
                         │    - Fallback: De-inflector + Round-trip     │
                         │      + On-demand wiki probe (Option C)       │
                         │    - Proper-noun & loanword heuristic        │
                         │    - Literal-gloss alignment & scoring       │
                         └───────────┬───────────────────────┬──────────┘
                                     │                       │
                    ┌────────────────▼────────┐   ┌──────────▼──────────────────┐
                    │ 4A. audit-pdf Mode      │   │ 4B. generate-wiki Mode      │
                    │  - punch_list.csv       │   │  - <screenplay> wikitext    │
                    │  - attestations.csv     │   │  - Lemma-piped [[l|s]]      │
                    │  - Coverage funnel CLI  │   │  - <!-- NEEDS_REVIEW -->    │
                    └─────────────────────────┘   └──────────┬──────────────────┘
                                                             │
                                                  ┌──────────▼──────────────────┐
                                                  │ 4C. diff-wiki Benchmark     │
                                                  │  - Fetch live ?action=raw   │
                                                  │  - Structural vs. Link diff │
                                                  └─────────────────────────────┘
```

---

## 3. Repository Additions & Changes

```text
chakobsa-tools/
├── README.md                             # Updated with Phase 1 / Phase 2 / Phase 3 overview
├── config/
│   ├── sources.toml                      # Named wiki envs (prod, sandbox), category crawl exclusions
│   ├── ignore_words.toml                 # Proper nouns & loanwords (unchanged + Dune 3 ready)
│   └── phrases.toml                      # Multi-word phrases (e.g., "Sich Tabr", "Lisaan al-Gayib")
├── docs/
│   ├── ARCHITECTURE_PHASE1.md            # Renamed from docs/ARCHITECTURE.md
│   ├── ARCHITECTURE_PHASE2.md            # This specification
│   └── plans/
│       └── PHASE2_MILESTONES.md          # Phase 2 milestone breakdown & exit criteria
├── src/chakobsa_tools/
│   ├── wiki/
│   │   ├── client.py                     # Updated: env-aware base URL, MediaWiki API helper, host-isolated cache
│   │   ├── category_crawler.py           # NEW: Recursive Category:Chakobsa_language BFS crawler
│   │   ├── index_builder.py              # NEW: Full Chakobsa Paradigm Index + form-of stub filter
│   │   └── raw_fetcher.py                # NEW: Fetch live raw wikitext (?action=raw / API revisions)
│   ├── scripts/
│   │   ├── preflight.py                  # NEW: inspect-pdf speaker/scene/orthography analyzer
│   │   └── phrase_matcher.py             # NEW: Longest-match multi-word phrase grouping
│   ├── pipeline/
│   │   ├── proper_noun_detector.py       # NEW: Mid-sentence capitalization + English/literal similarity
│   │   └── pdf_auditor.py                # NEW: Script-first audit orchestrator (audit-pdf)
│   └── exporters/
│       ├── mediawiki_dialogue.py         # NEW: <screenplay> wikitext generator (generate-wiki)
│       └── wiki_diff.py                  # NEW: Structural & link-resolution diff report (diff-wiki)
└── tests/
    ├── test_category_crawler.py
    ├── test_preflight.py
    ├── test_pdf_auditor.py
    ├── test_mediawiki_dialogue.py
    └── test_wiki_diff.py
```

---

## 4. Component Design

### 4.1 Multi-Environment Wiki Client (`wiki/client.py` & `config/sources.toml`)

* `config/sources.toml` defines named environments:
  ```toml
  [wiki.environments]
  prod = "https://wiki.languageinvention.com"
  sandbox = "https://sandbox.languageinvention.com"

  [wiki]
  default_env = "prod"
  root_category = "Category:Chakobsa_language"
  exclude_categories = [
    # Populated during discovery from live Category:Chakobsa_language tree
    # e.g., dialogue pages, grammar articles, non-lemma forms, maintenance categories
  ]
  ```
* All CLI commands accept `--wiki-env prod|sandbox` (or `--base-url <url>`).
* Disk cache is isolated by hostname: `.cache/wiki/<hostname>/pages/` and `.cache/wiki/<hostname>/api/`.
* Supports `--offline` (never hits network) and `--refresh-index` (re-queries category membership and refreshes stale/modified pages).

### 4.2 Recursive Category Crawler & Full Paradigm Index (`category_crawler.py`, `index_builder.py`)

* **Recursive BFS Traversal:**
  * Starts at `Category:Chakobsa_language` using `api.php?action=query&list=categorymembers&cmtype=subcat|page&cmlimit=500&format=json` (handling `continue` pagination).
  * Tracks `visited_categories` to prevent cycles.
  * Skips any subcategory matching `exclude_categories` (exact name or glob pattern).
  * Collects only main-namespace (`ns=0`) page titles.
* **Non-Lemma / `form-of` Stub Filtering:**
  * Excludes `non-lemma forms` subcategories during crawl *and* checks parsed Chakobsa sections for `form-of` stub entries (pages whose only Chakobsa definition is e.g. *"genitive singular of ekkeri"*).
  * When a `form-of` stub is detected, it is **not** registered as a canonical lemma target; instead, its surface form maps to the parent lemma so `generate-wiki` always links `[[ekkeri|ekkera]]` rather than `[[ekkera]]`.
* **Complete Paradigm Index & Persistence:**
  * Fetches rendered HTML for every collected lemma page (rate-limited, cached) and runs the existing Chakobsa-scoped `entry_parser.py` to extract all Lua-generated noun, verb, adjective, and preposition paradigm tables.
  * Persists a compiled JSON index snapshot at `.cache/wiki/<hostname>/paradigm_index.json` (recording sync timestamp, page count, total inflected forms, and multi-word wiki titles) so subsequent runs load in milliseconds.
* **Hybrid Fallback (Option C):**
  * If a token (raw or affix-peeled) is not in `paradigm_index.json`, the pipeline still runs the Phase 1 de-inflector + on-demand wiki probe (`/<CandidateLemma>` and `/<SuspectedBaseRoot>`). This catches any uncategorized wiki pages or bare root entries.

### 4.3 PDF Pre-Flight Inspector (`scripts/preflight.py` — `inspect-pdf`)

* Command: `uv run chakobsa-audit inspect-pdf <pdf_path>`
* Scans the PDF and prints a concise Rich table summary:
  * Total cues parsed, skipped `(Please see video.)` / `N/A` cues, and cue count by **scene** and **speaker**.
  * **Orthography Warning Report:** Flags any `TRANSLATION` cue containing characters outside the standard Chakobsa alphabet (e.g., `p`, `x`, standalone `c` not in `ch`, accented/diacritic letters, digits) so non-Chakobsa languages in *Dune: Part Three* are spotted immediately before auditing.

### 4.4 PDF-Only Audit Mode (`pipeline/pdf_auditor.py` — `audit-pdf`)

* Command: `uv run chakobsa-audit audit-pdf <pdf_path> [<pdf_path2> ...] [--wiki-env prod|sandbox] [--ignore-file <path>]`
* **Token Funnel:**
  1. Parse all Chakobsa cues from the target PDF(s).
  2. Group known multi-word phrases (from synced wiki multi-word titles + `config/phrases.toml`).
  3. Filter out explicit `ignore_words.toml` entries (plus optional `--ignore-file`).
  4. Resolve each unique surface token against the Full Paradigm Index (unpeeled → affix-peeled).
     * Matched tokens are counted as **Documented on Wiki** (unless literal-gloss POS cues conflict with all wiki POS entries, in which case flag `POS_COLLISION`).
  5. For unmatched tokens, run `proper_noun_detector.py`:
     * If a token is **capitalized mid-sentence** in `TRANSLATION` (or consistently capitalized across occurrences) **and** has high normalized edit-distance similarity (e.g., ≥ 0.65) to a capitalized token in the corresponding `ENGLISH` or `*Literal*` line → classify as **`LIKELY_PROPER_NOUN`** (still included in `punch_list.csv` for curator sanity-checking, but separated from `MISSING_ROOT`).
  6. For remaining unmatched tokens, run the Phase 1 deterministic de-inflector, forward-inflection round-trip check, root-modifier decomposition, on-demand wiki probe, and literal-gloss aligner → classify as `MISSING_ROOT`, `MISSING_DERIVED_LEMMA`, `POS_COLLISION`, or `NEEDS_REVIEW`.
* **Outputs:**
  * Emits the exact same two-file CSV schema (`output/punch_list.csv` + `output/attestations.csv`, with `redlink_source_url` set to the PDF filename/script ID) plus a Rich CLI coverage summary (total unique tokens, % documented on wiki, ignored count, breakdown by status).

### 4.5 Wiki Dialogue Page Generator (`exporters/mediawiki_dialogue.py` — `generate-wiki`)

* Command: `uv run chakobsa-audit generate-wiki <pdf_path> --film-title "Dune: Part Three" [--output output/dune3_dialogue.wiki] [--wiki-env prod|sandbox]`
* **Page Boilerplate:**
  ```wikitext
  {{DISPLAYTITLE:''<Film Title>'' dialogue}}
  {{DuneDialogue}}
  In ''[[Dune_(film)|<Film Title>]]'', {{lpl|Chakobsa}} spoken dialogue was featured and is shown below.

  ==Dialogue==
  <screenplay>
  ...
  </screenplay>
  ```
* **Cue Formatting Rules:**
  * Speaker line in uppercase (`STILGAR`, `GROUP`, `SENTINELS LEADER`).
  * English line with any parenthetical stage directions italicized inside parentheses: `(When handing something to someone.)` → `(''When handing something to someone.'')`.
  * Blank line, then `TRANSLATION`, then the Chakobsa line wrapped in italics (`''...''`).
  * Omit `.mp3` filenames, scene headings, `PHONETIC`, and `*Literal*` lines.
* **Wiki-Linking Rules (Lemma-Piped):**
  * **Punctuation:** Trailing/leading punctuation (`.`, `!`, `?`, `:`, `,`, `—`, quotes) always stays **outside** `[[...]]`.
  * **Multi-word phrases:** Matched longest-first from synced wiki titles + `config/phrases.toml` and wrapped as a single link (`[[Sich Tabr]]`, `[[Lisaan al-Gayib]]`).
  * **Proper nouns & loanwords:** Linked verbatim (`[[Stilgar]]`, `[[Mahdi]]`).
  * **Documented Chakobsa words:**
    * Resolve to canonical wiki lemma.
    * If `surface.lower() == lemma.lower()` and not ALL-CAPS → `[[Surface]]` (omit redundant pipe, e.g., `[[Zih]]`, `[[zih]]`, `[[Sah]]`).
    * If ALL-CAPS shouting (length > 1 and `surface.isupper()`) → `[[Lemma|SURFACE]]` (e.g., `[[Chifthit|CHIFTHIT]]`, `[[Raabjil|RAABJIL]]`).
    * If inflected or affixed (`surface.lower() != lemma.lower()`) → `[[lemma|surface]]` (e.g., `[[ekkeri|ekkera]]`, `[[marra|Marraka]]`, `[[reshim|un-reshim]]`, `[[unara|unaarahashii]]`).
  * **Undocumented / Reconstructed Chakobsa words:**
    * Strip any leading `*` from the candidate lemma so the red link points directly to the future dictionary page: `[[jaraga|jaraagaha]]`.
    * If the token's status is `NEEDS_REVIEW` (or confidence is `low`), append an invisible MediaWiki HTML comment immediately after the link: `[[foo|bar]]<!-- NEEDS_REVIEW -->`.

### 4.6 Wiki Diff Benchmark (`exporters/wiki_diff.py` — `diff-wiki`)

* Command: `uv run chakobsa-audit diff-wiki <pdf_path> --compare-url https://wiki.languageinvention.com/Dune:_Part_Two_dialogue`
* Fetches the live raw wikitext via `?action=raw` (cached).
* Aligns generated `<screenplay>` cues against the live page's `<screenplay>` cues and produces a structured report (CLI summary + optional Markdown/JSON report in `output/`) split into:
  1. **Structural Diffs:** Cues present only in PDF or only on wiki, speaker mismatches, English/stage-direction formatting differences, punctuation differences.
  2. **Link-Resolution Diffs:** Side-by-side breakdown of:
     * *Upgrades:* Live page used a surface link (`[[Marraka]]`) while generator resolved a lemma-piped link (`[[marra|Marraka]]`).
     * *Disagreements:* Live page and generator point to different target lemmas (goldmine for catching morphology bugs!).
     * *Flagged `<!-- NEEDS_REVIEW -->` count* across the generated page.