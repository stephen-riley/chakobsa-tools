# Phase 2 Milestones & Exit Criteria (`chakobsa-tools`)

This document tracks the implementation milestones for Phase 2 (`docs/ARCHITECTURE_PHASE2.md`). Work proceeds strictly in order; each milestone must pass `uv run pytest` before advancing.

---

## Milestone 0: Documentation Housekeeping & Multi-Environment Wiki Client
**Goal:** Organize phase documentation and make the wiki HTTP/API client environment-aware (`prod` vs. `sandbox`) with hostname-isolated caching.

* **Deliverables:**
  * Rename `docs/ARCHITECTURE.md` → `docs/ARCHITECTURE_PHASE1.md`.
  * Update `README.md` with a clear section summarizing Phase 1 (Wiki Red-Link Audit), Phase 2 (Full Wiki Sync, PDF-Only Audit, Wiki Dialogue Generator & Diff), and Phase 3 (Future: Automated Sandbox Page Creation).
  * Add `[wiki.environments]` (`prod`, `sandbox`) and `[wiki]` category settings to `config/sources.toml`.
  * Update `WikiClient` to support `--wiki-env prod|sandbox`, `--base-url`, MediaWiki `api.php` JSON queries, and hostname-isolated `.cache/wiki/<hostname>/` directories.
* **Exit Criteria:**
  * Existing Phase 1 tests pass unchanged under `uv run pytest`.
  * Unit tests verify cache isolation between `wiki.languageinvention.com` and `sandbox.languageinvention.com`.

---

## Milestone 1: Recursive `Category:Chakobsa_language` Crawler & Full Paradigm Index
**Goal:** Build the Option C (Hybrid) local Chakobsa Paradigm Index by recursively crawling `Category:Chakobsa_language` and parsing all Lua-rendered inflection tables while excluding non-lexical pages and `form-of` stubs.

* **Deliverables:**
  * `src/chakobsa_tools/wiki/category_crawler.py` (cycle-safe BFS, pagination, `ns=0` filtering, configurable `exclude_categories`).
  * `src/chakobsa_tools/wiki/index_builder.py` (fetches/caches rendered HTML, filters `form-of` non-lemma stubs, compiles `.cache/wiki/<hostname>/paradigm_index.json`).
  * CLI command `uv run chakobsa-audit sync-wiki [--wiki-env prod|sandbox] [--refresh-index]` with Rich progress output.
  * `tests/test_category_crawler.py` using mocked/fixture MediaWiki API responses (including cycles, pagination, excluded subcats, and `form-of` stubs).
* **Exit Criteria:**
  * Live `sync-wiki` against `prod` completes cleanly, populates `paradigm_index.json`, and `--offline` reloads it instantaneously.
  * Verified that inflected forms like `ekkera` resolve to canonical lemma `ekkeri` (not a `form-of` stub).

---

## Milestone 2: PDF Pre-Flight Inspector (`inspect-pdf`) & Multi-Word Phrase Matcher
**Goal:** Give curators a fast pre-flight tool for brand-new scripts (like *Dune: Part Three*) and support longest-match multi-word phrase grouping.

* **Deliverables:**
  * `src/chakobsa_tools/scripts/preflight.py` + CLI command `uv run chakobsa-audit inspect-pdf <pdf_path>`.
  * `config/phrases.toml` + `src/chakobsa_tools/scripts/phrase_matcher.py` (combines synced multi-word wiki titles with `config/phrases.toml`).
  * `tests/test_preflight.py` testing orthography warnings (non-Chakobsa letters/diacritics) and phrase grouping (`Sich Tabr`, `Lisaan al-Gayib`).
* **Exit Criteria:**
  * `inspect-pdf` runs cleanly on both `master_dune1_dialogue.pdf` and `master_dune2_dialogue.pdf`, accurately summarizing speakers, scenes, and any non-Chakobsa character flags.

---

## Milestone 3: PDF-Only Audit Mode (`audit-pdf`) & Proper Noun Auto-Bucketing
**Goal:** Audit any dialogue PDF purely against the Full Paradigm Index + Option C fallback without needing a wiki dialogue page.

* **Deliverables:**
  * `src/chakobsa_tools/pipeline/proper_noun_detector.py` (mid-sentence capitalization + English/literal similarity heuristic → `LIKELY_PROPER_NOUN`).
  * `src/chakobsa_tools/pipeline/pdf_auditor.py` + CLI command `uv run chakobsa-audit audit-pdf <pdf...> [--ignore-file ...]`.
  * Updated `CsvExporter` supporting `LIKELY_PROPER_NOUN` status and Rich CLI coverage funnel summary.
  * `tests/test_pdf_auditor.py` covering full index hits, affix-peeled hits, Option C fallback probes, `POS_COLLISION`, and `LIKELY_PROPER_NOUN`.
* **Exit Criteria:**
  * Dry-run `uv run chakobsa-audit audit-pdf docs/scripts/master_dune2_dialogue.pdf` succeeds end-to-end, emits valid `punch_list.csv` + `attestations.csv`, reproduces Phase 1 regression benchmarks (`*jaraga`, `hajaga`, `*kali`, `kalidh`, `*kalig`, `*kalih`), and is 100% reproducible under `--offline`.

---

## Milestone 4: Wiki Dialogue Page Generator (`generate-wiki`)
**Goal:** Generate clean MediaWiki `<screenplay>` dialogue pages directly from a PDF with lemma-piped links, ALL-CAPS handling, multi-word phrases, and `<!-- NEEDS_REVIEW -->` comments.

* **Deliverables:**
  * `src/chakobsa_tools/exporters/mediawiki_dialogue.py` + CLI command `uv run chakobsa-audit generate-wiki <pdf_path> --film-title "..." [--output ...]`.
  * Implements all `<screenplay>` formatting and lemma-piping rules from `docs/ARCHITECTURE_PHASE2.md` §4.5.
  * `tests/test_mediawiki_dialogue.py` verifying boilerplate, italicized stage directions, punctuation outside brackets, omitted redundant pipes (`[[Zih]]`), lemma piping (`[[ekkeri|ekkera]]`), ALL-CAPS (`[[Chifthit|CHIFTHIT]]`), phrase grouping, and `<!-- NEEDS_REVIEW -->` comments.
* **Exit Criteria:**
  * `generate-wiki` produces a complete, valid MediaWiki `<screenplay>` file for `master_dune2_dialogue.pdf`.

---

## Milestone 5: Wiki Diff Benchmark (`diff-wiki`) & End-to-End Validation
**Goal:** Compare generated *Dune: Part Two* wikitext against live `https://wiki.languageinvention.com/Dune:_Part_Two_dialogue` to validate accuracy and surface any remaining morphology or parsing gaps before *Dune: Part Three*.

* **Deliverables:**
  * `src/chakobsa_tools/wiki/raw_fetcher.py` (cached `?action=raw` / API revision fetcher).
  * `src/chakobsa_tools/exporters/wiki_diff.py` + CLI command `uv run chakobsa-audit diff-wiki <pdf_path> --compare-url <url> [--report <path>]`.
  * `tests/test_wiki_diff.py` with fixture raw wikitext vs. generated wikitext.
* **Exit Criteria:**
  * `uv run chakobsa-audit diff-wiki docs/scripts/master_dune2_dialogue.pdf --compare-url https://wiki.languageinvention.com/Dune:_Part_Two_dialogue` runs cleanly and outputs a clear breakdown of structural diffs, lemma-pipe upgrades, and link disagreements.
  * Full test suite (`uv run pytest`) passes 100% offline.