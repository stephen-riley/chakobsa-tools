# `chakobsa-tools` — Phase 2 Implementation Plan (Milestones 0–5)

**High-Level Goals:** [PHASE2_MILESTONES.md](PHASE2_MILESTONES.md)  
**Architecture Spec:** [ARCHITECTURE_PHASE2.md](../ARCHITECTURE_PHASE2.md)  
**Phase 1 Baseline:** 107 passing offline tests (`uv run pytest`), Python 3.11+ (`uv`), 100% deterministic (zero runtime LLM calls).

---

## 1. Live Wiki Discovery Findings

Before designing the file-level plan, two read-only discovery checks were executed against `https://wiki.languageinvention.com` to ground `config/sources.toml`, the category crawler, and the wikitext generator in live wiki reality.

### 1.1 Discovery Check 1 — `Category:Chakobsa_language` Subcategory Tree

Querying `api.php?action=query&list=categorymembers&cmtitle=Category:Chakobsa_language&cmtype=subcat|page&cmlimit=500&format=json` and traversing key subcategories revealed four critical structural facts:

1. **Direct `ns=0` pages on the root category are all non-lexical articles (4 pages):**
   - `Chakobsa language`
   - `Chakobsa Grammar`
   - `Dune: Part One dialogue`
   - `Dune: Part Two dialogue`
   - **Action:** Set `skip_root_pages = true` and `exclude_pages = ["Chakobsa language", "Chakobsa Grammar", "Dune: Part One dialogue", "Dune: Part Two dialogue"]` in `config/sources.toml` so the crawler never wastes HTTP fetches on overview or dialogue articles.

2. **All 18 direct subcategories of `Category:Chakobsa_language`:**
   - **Lexical (keep):** `Category:Chakobsa lemmas` (286 direct pages + 14 POS subcats), `Category:Chakobsa terms with sponsorship` (12), `Category:Chakobsa shortenings` (`clippings`), `Category:Chakobsa terms by lexical property`, `Category:Chakobsa terms by semantic function` (`names`, `pro-forms`), `Category:Chakobsa terms by usage` (`informal terms`), `Category:Chakobsa terms with creation and usage notes` (4 — notably contains `Sisha`, outside `Category:Chakobsa lemmas`), `Category:Chakobsa words not created by David J. Peterson or Jessie Peterson` (`words created by Frank Herbert`).
   - **Non-lexical / Maintenance / Non-lemma / High-fan-out cross-index (exclude):**
     - `Category:Chakobsa non-lemma forms` (203 direct pages + 5 subcats: `adjective forms`, `noun forms`, `preposition forms`, `pronoun forms`, `verb forms`).
     - `Category:Chakobsa dialogue` (dialogue pages).
     - `Category:Chakobsa texts` (`Litany Against Fear` + `Category:Chakobsa dialogue`).
     - `Category:Chakobsa appendices` (non-lexical).
     - `Category:Chakobsa templates` (`headword-line templates`, `inflection-table templates`).
     - `Category:Chakobsa entry maintenance` (contains `Category:Chakobsa terms with IPA pronunciation` with **477 pages** — pulling in both lemmas AND non-lemma form-of stubs!).
     - `Category:Rhymes:Chakobsa` (**187** rhyme subcategories!).
     - `Category:Chak:All topics` (14+ nested semantic topic subcats) and `Category:Chak:All sets` (5+ nested set subcats).
     - `Category:Chakobsa terms by etymology` (150+ subcats across `terms by root` [124], `terms by root modifier` [19], `terms by prefix` [2], `terms by suffix` [5], `compound terms`).

3. **Critical Nested-Subcategory Traps Caught Live:**
   - **Trap A:** `Category:Chakobsa noun forms`, `Category:Chakobsa verb forms`, `Category:Chakobsa adjective forms`, `Category:Chakobsa preposition forms`, and `Category:Chakobsa pronoun forms` are linked **both** under `Category:Chakobsa non-lemma forms` **and** directly inside POS subcategories (`Category:Chakobsa nouns`, `Category:Chakobsa verbs`, etc.)! Excluding only `Category:Chakobsa non-lemma forms` would still crawl all non-lemma stubs via `Category:Chakobsa lemmas` → POS subcats. Adding the glob `"Category:Chakobsa * forms"` closes this hole completely.
   - **Trap B:** `Category:Chakobsa terms by root` (124 subcats) is linked **both** under `Category:Chakobsa terms by etymology` **and** directly under `Category:Chakobsa roots`. Explicitly listing `"Category:Chakobsa terms by root"` avoids 124 redundant API calls when visiting `Category:Chakobsa roots`.

4. **Verified Pruned Crawl Yield:**
   - With the exact `exclude_categories` list below, BFS traverses **49** categories (down from 400+) and yields **306** unique `ns=0` lexical pages (304 from `Category:Chakobsa lemmas` + 2 additional entries `Ama` and `Sisha` discovered in sibling categories) including **27** multi-word lexical wiki titles (`Lisaan al-gayib`, `Sich Tabir`, `Ekkerim a-kairash`, `Fadilii ruk`, `Sa fadla`, `Zaad hi ...`, etc.).

#### Exact Pre-Populated `config/sources.toml` `[wiki]` Exclusions

```toml
[wiki.environments]
prod = "https://wiki.languageinvention.com"
sandbox = "https://sandbox.languageinvention.com"

[wiki]
default_env = "prod"
base_url = "https://wiki.languageinvention.com"
root_category = "Category:Chakobsa_language"
skip_root_pages = true
exclude_pages = [
    "Chakobsa language",
    "Chakobsa Grammar",
    "Dune: Part One dialogue",
    "Dune: Part Two dialogue",
]
exclude_categories = [
    # Non-lemma inflected stubs (top-level AND nested under POS subcats)
    "Category:Chakobsa non-lemma forms",
    "Category:Chakobsa * forms",
    # Non-lexical articles, texts, appendices, and MediaWiki templates
    "Category:Chakobsa dialogue",
    "Category:Chakobsa texts",
    "Category:Chakobsa appendices",
    "Category:Chakobsa templates",
    # Maintenance categories (IPA pronunciation category pulls in non-lemma stubs)
    "Category:Chakobsa entry maintenance",
    # Redundant high-fan-out cross-index trees
    "Category:Rhymes:Chakobsa*",
    "Category:Chak:All topics",
    "Category:Chak:All sets",
    "Category:Chakobsa terms by etymology",
    "Category:Chakobsa terms by root",
    "Category:Chakobsa terms by root modifier",
    "Category:Chakobsa terms by prefix",
    "Category:Chakobsa terms by suffix",
]
```

---

### 1.2 Discovery Check 2 — `Dune:_Part_Two_dialogue?action=raw` Wikitext Conventions

Fetching the 954-line live raw wikitext of `https://wiki.languageinvention.com/Dune:_Part_Two_dialogue?action=raw` confirmed the exact markup conventions:

1. **Header & Footer Boilerplate:**
   ```wikitext
   {{DISPLAYTITLE:''Dune: Part Two'' dialogue}}
   {{DuneDialogue}}
   In ''[[Dune_(film)|Dune: Part Two]]'', {{lpl|Chakobsa}} spoken dialogue was featured and is shown below.

   ==Dialogue==
   <screenplay>
   ...
   </screenplay>

   <noinclude>
   [[Category:Chakobsa language|Dialogue]][[Category:Dune dialogue]][[Category:Chakobsa dialogue]]
   </noinclude>
   ```
   *(Discovery: the live page includes the `<noinclude>` category footer — `generate-wiki` will emit this footer by default so generated pages are drop-in ready.)*

2. **Exact Cue Parity:** Live `Dune:_Part_Two_dialogue` contains **155** `TRANSLATION` blocks — matching the **155** retained cues extracted by `pdf_parser.py` from `docs/scripts/master_dune2_dialogue.pdf`.

3. **Cue Layout & Stage Directions:**
   - Uppercase speaker line (e.g., `STILGAR`, `SENTINELS LEADER`, `PAUL/WHOLE FREMEN ARMY`), with qualifiers like `(CONT'D)` stripped.
   - English line immediately below speaker (no blank line). Parenthetical stage directions in English are italicized **inside** parentheses: `(When handing something to someone.)` → `(''When handing something to someone.'')`.
   - Blank line, then `TRANSLATION`, then the Chakobsa line wrapped in `''...''` (6 cues wrap across two `''...''` lines; `diff-wiki` normalizes whitespace across wrapped translation lines).
   - **Inline Stage Directions inside `TRANSLATION` (Live Edge Case):** In `SHISHAKLI_DUNE2_205`, `(off Chani’s look)` appears *inside* the Chakobsa `TRANSLATION` line:
     ```wikitext
     ''[[Ruha]] [[ledaga]] [[geftha]] [[resham]]. [[Minaazii]] [[ho]] [[a-cheshhe]]. ''(off Chani’s look)'' [[Ru-che]]? [[Abraachashho]] [[vadzih]]?''
     ```
     Because the outer line is italic (`''...''`), wrapping `(off Chani’s look)` in `''(...)''` toggles italics **off** for the stage direction and prevents its English words from being wikilinked. Both `generate-wiki` (M4) and `audit-pdf`/`preflight` (M2–M3) must recognize and isolate inline `(...)` stage directions inside `TRANSLATION`.

4. **Link Formatting & MediaWiki Case-Sensitivity Rule:**
   - Live page currently has 756 links: 742 unpiped surface links (e.g., `[[Marraka]]`, `[[ekkera]]`, `[[unaarahashii]]`) and 14 piped links (13 ALL-CAPS like `[[Chifthit|CHIFTHIT]]`, `[[Lisaan al-gayib|LISAAN AL-GAYIB]]`, `[[a-zaanta|A-ZAANTA]]`, plus 1 mixed-case emphasis `[[ashidhgim|aSHIDHGIM]]`).
   - **MediaWiki Rule:** MediaWiki only case-folds the **first character** of a page title; characters after index 0 are case-sensitive. Therefore, `generate-wiki` may omit the pipe (`[[surface]]`) **only** when `surface.lower() == target.lower()` **and** `surface[1:] == target[1:]` (so `[[Zih]]`, `[[zih]]`, `[[Sah]]` omit the pipe, whereas `[[Chifthit|CHIFTHIT]]`, `[[Lisaan al-gayib|Lisaan al-Gayib]]`, and `[[ashidhgim|aSHIDHGIM]]` preserve the pipe).
   - **Punctuation:** `.`, `!`, `?`, `:`, `,`, `;`, `—`, `...`, `!!!`, `!!!!`, and quotes always remain **outside** `[[...]]`.
   - **Multi-word links observed on live page:** `Ekkeri Eddema`, `Kwisats Haderach`, `Kwisats Haderak`, `Lisaan al-Gayib` / `Lisaan al-gayib`, `Sahtha reshme noqadhakaa`, `Shai Huluud`, `Sich Tabr`.

5. **Real-PDF Orthography Calibration (Dune 1 & Dune 2):**
   - Inspecting all 214 raw cues across `master_dune1_dialogue.pdf` (47 raw) and `master_dune2_dialogue.pdf` (167 raw) confirmed that **zero** native Chakobsa words use `p`, `x`, standalone `c` (outside `ch` or geminated `cch`), digits, or non-ASCII diacritics.
   - On `master_dune1_dialogue.pdf`, this rule flags exactly 3 raw cues: `SPRIEST_DUNE_8` (Sardaukar Priest: `å`, `ö`, `ü`, `p`) and `GROUP_DUNE_40`/`41` (`Paul` / `Paul Atreidis`). On `master_dune2_dialogue.pdf`, it produces **0** false-positive warnings.

---

## 2. Backward-Compatibility & Design Decisions

To keep all 107 existing Phase 1 tests passing while implementing Phase 2 cleanly:

1. **`config/sources.toml` & `WikiConfig` Compatibility:**
   - Retain `base_url = "https://wiki.languageinvention.com"` alongside `[wiki.environments]` and `default_env = "prod"`.
   - Make all new `WikiConfig` fields (`default_env`, `environments`, `root_category`, `skip_root_pages`, `exclude_pages`, `exclude_categories`) optional with defaults in `load_sources_config()` so minimal test `sources.toml` fixtures continue to load unchanged.
2. **Hostname-Isolated Disk Cache:**
   - `WikiClient.cache_path_for(url, kind="pages")` resolves `<cache_dir>/<url_hostname>/<kind>/<sha256>.json` (`kind` ∈ `{"pages", "api", "raw"}`), and `WikiClient.host_cache_dir` returns `<cache_dir>/<self.hostname>` (storing `paradigm_index.json`). Because all existing tests inspect paths via `client.cache_path_for(...)`, existing Phase 1 tests pass unchanged.
3. **`CsvExporter` Schema & Filenames (Phase 1 `run` vs. Phase 2 `audit-pdf`):**
   - Phase 1 `run` tests assert the 7-file default output (`master_todo_list.csv`, `master_attestations.csv`, + 5 split CSVs).
   - Add optional constructor parameters to `CsvExporter(todo_filename="master_todo_list.csv", attestations_filename="master_attestations.csv", include_splits=True, include_likely_proper_nouns_split=False)`.
   - Phase 1 `run` uses default `CsvExporter()` (100% unchanged).
   - Phase 2 `audit-pdf` uses `CsvExporter(todo_filename="todo_list.csv", attestations_filename="attestations.csv", include_splits=False)` by default (matching `ARCHITECTURE_PHASE2.md` §4.4 and `PHASE2_MILESTONES.md` M3 with updated `todo_list.csv` naming), with an optional `--split-csvs` flag to also emit the 6 status split CSVs including `likely_proper_nouns.csv`.
4. **Shared Token Resolution Engine (M3 & M4):**
   - Factor a reusable `resolve_corpus_tokens(...)` / `TokenResolution` layer inside `pipeline/pdf_auditor.py` (building on `pipeline/matcher.py`) so `audit-pdf` (M3) and `generate-wiki` (M4) produce 100% identical lemma, POS, status, and confidence decisions for every token.

---

## 3. Milestone-by-Milestone Implementation Plan

### Milestone 0: Documentation Housekeeping & Multi-Environment Wiki Client

**Goal:** Rename Phase 1 architecture docs, update `README.md` with the Phase 1/2/3 roadmap, and make `WikiConfig`, `WikiClient`, and existing CLI commands environment-aware (`prod` vs. `sandbox`) with hostname-isolated disk caching and MediaWiki `api.php` support.

#### Files to Create / Rename / Edit

| Action | File | Changes |
| :--- | :--- | :--- |
| **RENAME** | `docs/ARCHITECTURE.md` → `docs/ARCHITECTURE_PHASE1.md` | `git mv docs/ARCHITECTURE.md docs/ARCHITECTURE_PHASE1.md`. |
| **EDIT** | `docs/ARCHITECTURE_PHASE2.md`, `docs/plans/PHASE2_MILESTONES.md` | Replace any remaining `punch_list.csv` / `punch list` references with `todo_list.csv` / `todo list` for consistency across Phase 2 docs. |
| **EDIT** | `README.md` | Add clear sections summarizing **Phase 1** (Wiki Red-Link Audit: `run`, `inspect`, `parse-scripts`), **Phase 2** (Full Wiki Sync `sync-wiki`, Pre-Flight `inspect-pdf`, PDF-Only Audit `audit-pdf`, Dialogue Generator `generate-wiki`, Diff Benchmark `diff-wiki`, multi-env `prod`/`sandbox`), and **Phase 3 Roadmap** (Automated Sandbox Page Creation). Update doc links (`docs/ARCHITECTURE_PHASE1.md`, `docs/ARCHITECTURE_PHASE2.md`). |
| **EDIT** | `config/sources.toml` | Add `[wiki.environments]` (`prod`, `sandbox`), `default_env = "prod"`, `root_category = "Category:Chakobsa_language"`, `skip_root_pages = true`, `exclude_pages`, and the live-verified `exclude_categories` list from §1.1. |
| **EDIT** | `src/chakobsa_tools/config.py` | Extend `WikiConfig` with `default_env: str = "prod"`, `environments: dict[str, str] = ...`, `root_category: str = "Category:Chakobsa_language"`, `skip_root_pages: bool = True`, `exclude_pages: tuple[str, ...] = ()`, `exclude_categories: tuple[str, ...] = ()`. Add `WikiConfig.resolve_base_url(wiki_env: str | None = None, base_url: str | None = None) -> str` (raising `ValueError` on unknown env names). Ensure backward compatibility when `[wiki.environments]` is absent. |
| **EDIT** | `src/chakobsa_tools/wiki/client.py` | Add `wiki_env: str | None = None` to `WikiClient.__init__` (precedence: explicit `base_url` > `wiki_env` > `cfg.resolve_base_url()`). Compute `self.hostname` and `self.host_cache_dir = self.cache_dir / self.hostname`. Update `cache_path_for(url, kind: str = "pages") -> Path` to store under `self.cache_dir / <url_hostname> / kind / <sha256>.json`. Add `fetch_api_json(params: Mapping[str, str], *, offline=None, refresh_cache=None) -> dict[str, Any]` querying `{self.base_url}/api.php` with deterministically sorted query parameters, rate-limiting, retry/backoff, and caching under `<hostname>/api/`. |
| **EDIT** | `src/chakobsa_tools/pipeline/orchestrator.py` | Thread optional `wiki_env: str | None = None` and `base_url: str | None = None` through `_make_wiki_client`, `run_audit`, `run_audit_and_export`, and `inspect_token`. |
| **EDIT** | `src/chakobsa_tools/cli.py` | Add `--wiki-env` (`prod|sandbox`) and `--base-url` options to `run` and `inspect` (with shared helper `_validate_wiki_env_or_exit`). |
| **EDIT** | `tests/test_config_and_grammar.py` | Assert `[wiki.environments]` (`prod`, `sandbox`), `default_env`, `root_category`, `exclude_categories`, `resolve_base_url()` precedence and unknown-env error, and legacy minimal TOML compatibility. |
| **EDIT** | `tests/test_wiki_parser.py` | Add unit tests verifying strict disk-cache isolation between `wiki.languageinvention.com` (`prod`) and `sandbox.languageinvention.com` (`sandbox`), `host_cache_dir` paths, and `fetch_api_json` (caching, deterministic param ordering, offline `CacheMissError`, 429/5xx retry). |

#### Exit Criteria (M0)
- `docs/ARCHITECTURE_PHASE1.md` exists and `docs/ARCHITECTURE.md` is removed.
- `uv run pytest` passes 100% offline (all existing 107 tests + new M0 cache-isolation and config tests).
- `uv run ruff check src tests` exits 0.

---

### Milestone 1: Recursive `Category:Chakobsa_language` Crawler & Full Paradigm Index (Option C — Hybrid)

**Goal:** Recursively crawl `Category:Chakobsa_language` with cycle safety and pagination, exclude non-lexical/non-lemma categories, filter `form-of` stubs, compile and persist `.cache/wiki/<hostname>/paradigm_index.json`, and expose `chakobsa-audit sync-wiki` while preserving Option C on-demand wiki probing.

#### Files to Create / Edit

| Action | File | Changes |
| :--- | :--- | :--- |
| **NEW** | `src/chakobsa_tools/wiki/category_crawler.py` | Implement `CategoryCrawlResult` dataclass and `crawl_category_tree(client, root_category=None, *, exclude_categories=None, exclude_pages=None, skip_root_pages=None, refresh_cache=False, progress_callback=None) -> CategoryCrawlResult`. Cycle-safe BFS using `visited_categories: set[str]`, `fnmatch` exact+glob matching for `exclude_categories` and `exclude_pages`, MediaWiki `continue` pagination loop (`cmcontinue`), strict `ns == 0` filtering, deterministic sorted `page_titles` and `multiword_titles` (titles containing whitespace). |
| **EDIT** | `src/chakobsa_tools/wiki/entry_parser.py` | Add `is_pure_form_of_stub(entry: WikiEntry) -> bool` (True when `exists_in_chakobsa` and all lexical `pos_sections` have `form_of_target` and none have independent non-form-of definitions/tables). Enhance `WikiParadigmIndex` with `canonical_lemmas: set[str]`, `multiword_titles: set[str]`, `form_of_redirects: dict[str, str]`, and `add_entry(entry)` logic so pure `form-of` stubs record `form_of_redirects[stub] = parent_lemma` and map their surface form to `parent_lemma` without adding the stub to `canonical_lemmas`. Hybrid entries (e.g., `Zama`: Verb lemma + Noun form-of `Zami`) register `zama` in `canonical_lemmas` for Verb while indexing its Noun form-of link to `zami`. |
| **NEW** | `src/chakobsa_tools/wiki/index_builder.py` | Implement `ParadigmIndexMetadata` and `build_full_paradigm_index(client, *, wiki_config=None, refresh_index=False, progress_callback=None) -> tuple[WikiParadigmIndex, ParadigmIndexMetadata]`. Crawls `Category:Chakobsa_language`, fetches/parses rendered HTML for every `ns=0` title, skips `exists_in_chakobsa=False`, recursively follows `form_of_targets` (up to `form_of_max_depth`) so parent lemmas (e.g., `Ekkeri`) are always indexed even if missed in crawl, and atomically writes `.cache/wiki/<hostname>/paradigm_index.json` (`schema_version = 1`, `hostname`, `base_url`, `synced_at`, `page_count`, `total_forms`, `multiword_titles`, `canonical_lemmas`, `form_of_redirects`, serialized `entries`). Implement `save_paradigm_index(index, metadata, path)`, `load_paradigm_index(path) -> tuple[WikiParadigmIndex, ParadigmIndexMetadata]`, and `load_or_build_paradigm_index(client, *, refresh_index=False, offline=False, progress_callback=None)` (raises clear `CacheMissError` in `--offline` if `paradigm_index.json` does not exist). |
| **EDIT** | `src/chakobsa_tools/wiki/__init__.py` | Export `CategoryCrawlResult`, `crawl_category_tree`, `ParadigmIndexMetadata`, `build_full_paradigm_index`, `load_paradigm_index`, `save_paradigm_index`, `load_or_build_paradigm_index`, `is_pure_form_of_stub`. |
| **EDIT** | `src/chakobsa_tools/cli.py` | Add `sync-wiki` command: `uv run chakobsa-audit sync-wiki [--wiki-env prod|sandbox] [--base-url <url>] [--refresh-index] [--offline] [--config <path>] [--quiet]`. Displays Rich summary table (hostname, categories visited/skipped, lexical pages indexed, canonical lemmas, total paradigm forms, multi-word titles, `paradigm_index.json` path). |
| **NEW** | `tests/test_category_crawler.py` | 100% offline mocked tests using `pytest-httpx` + existing HTML fixtures (`ekkera.html`, `leki.html`, `zama.html`, `shuna.html`, `kali.html`): (1) cycle safety (`CatA -> CatB -> CatA`); (2) `continue` pagination across multiple API pages; (3) `exclude_categories` exact + glob patterns (`Category:Chakobsa * forms`, `Category:Rhymes:Chakobsa*`) and `skip_root_pages`; (4) `ns != 0` filtering; (5) pure `form-of` stub (`ekkera` → canonical `ekkeri`, not registered as canonical lemma) vs. hybrid (`zama` Verb canonical + Noun form-of `zami`); (6) `paradigm_index.json` save/reload round-trip & `--offline` instant load; (7) `sync-wiki` CLI command test. |

#### Exit Criteria (M1)
- `uv run pytest tests/test_category_crawler.py -v` and full `uv run pytest` pass 100% offline.
- Live verification: `uv run chakobsa-audit sync-wiki` against `prod` completes cleanly (~306 pages), writes `.cache/wiki/wiki.languageinvention.com/paradigm_index.json`, and `uv run chakobsa-audit sync-wiki --offline` reloads it instantaneously.
- Verified: `index.lookup("ekkera")` resolves to canonical lemma `ekkeri` (not `ekkera`), and `"ekkera"` is absent from `index.canonical_lemmas`.
- `uv run ruff check src tests` exits 0.

---

### Milestone 2: PDF Pre-Flight Inspector (`inspect-pdf`) & Multi-Word Phrase Matcher

**Goal:** Enable curators to inspect any brand-new dialogue PDF (`inspect-pdf`) for speakers, scenes, skipped cues, and non-Chakobsa orthography warnings, and implement longest-match multi-word phrase grouping combining `config/phrases.toml` with synced wiki multi-word titles.

#### Files to Create / Edit

| Action | File | Changes |
| :--- | :--- | :--- |
| **NEW** | `config/phrases.toml` | Curated multi-word phrase registry with canonical wiki target titles and categories (seeded from live discovery & `ignore_words.toml`: `Sich Tabr`, `Lisaan al-Gayib` → `Lisaan al-gayib`, `Lisan al Gaib` → `Lisaan al-gayib`, `Shai Huluud`, `Kwisats Haderach`, `Kwisats Haderak`, `Mwad Dib`, `Paul Atreidis`, `Ekkeri Eddema`, `Sahtha reshme noqadhakaa`, etc.). Keep `config/ignore_words.toml` unchanged for Phase 1 compatibility. |
| **EDIT** | `src/chakobsa_tools/config.py` | Add `PhraseConfigEntry(surface: str, target_title: str, category: str = "phrase")` and `PhrasesConfig` dataclass + `load_phrases_config(path: Path | str | None = None) -> PhrasesConfig`. |
| **NEW** | `src/chakobsa_tools/scripts/preflight.py` | Implement `OrthographyWarning(cue_id, speaker, scene, flags, sample_text)` and `PreflightReport(pdf_path, total_blocks, retained_cues, skipped_placeholder_cues, excluded_by_reason, cues_by_scene, cues_by_speaker, orthography_warnings)`. Add `strip_inline_stage_directions(text: str) -> str` (strips `(...)` stage directions like `(off Chani’s look)` before orthography checking). Implement `check_chakobsa_orthography(text: str) -> list[str]` flagging `p`, `x`, standalone `c` (allowing `ch` and geminated `cch`), ASCII digits `0-9`, and non-ASCII letters/diacritics (allowing typographic quotes/dashes/ellipsis). Implement `inspect_script_pdf(pdf_path, *, exclusions=None, apply_exclusions=False) -> PreflightReport` (defaults to inspecting raw/unfiltered cues while reporting which cues match `(Please see video.)`/`N/A` and configured exclusions so non-Chakobsa speakers like Sardaukar Priest are caught immediately). |
| **NEW** | `src/chakobsa_tools/scripts/phrase_matcher.py` | Implement `PhraseSpan(tokens, surface, normalized, target_title, start_index, end_index, is_phrase, category)` and `PhraseMatcher`. Built from `PhrasesConfig` + `wiki_multiword_titles: Iterable[str]` (from `paradigm_index.multiword_titles`), with `config/phrases.toml` target-title overrides taking precedence when normalized keys match. Uses a normalized word-sequence trie for deterministic **longest-match-first** grouping across `Sequence[ChakobsaToken]` (preventing matches across clause boundaries via `clause_index`). |
| **EDIT** | `src/chakobsa_tools/scripts/__init__.py` | Export `OrthographyWarning`, `PreflightReport`, `check_chakobsa_orthography`, `inspect_script_pdf`, `strip_inline_stage_directions`, `PhraseMatcher`, `PhraseSpan`. |
| **EDIT** | `src/chakobsa_tools/cli.py` | Add `inspect-pdf` command: `uv run chakobsa-audit inspect-pdf <pdf_path> [--config <path>] [--apply-exclusions]`. Renders Rich tables for Summary, Cues by Speaker, Cues by Scene, and Orthography Warnings. |
| **NEW** | `tests/test_preflight.py` | Offline unit & PDF integration tests covering: (1) `check_chakobsa_orthography` for `p`, `x`, standalone `c`, valid `ch`/`cch` (`robbuuchkaa`, `nich-nich`), digits, diacritics (`å`/`ö`/`ü`), and inline stage directions; (2) `PhraseMatcher` longest-match grouping (`Sich Tabr`, `Lisaan al-Gayib` → `Lisaan al-gayib`, overlapping 2-word vs. 3-word phrases, clause-boundary non-crossing, wiki multi-word title merge); (3) `inspect-pdf` CLI against both `master_dune1_dialogue.pdf` (flags `SPRIEST_DUNE_8` Sardaukar diacritics + `GROUP_DUNE_40`/`41` `Paul`) and `master_dune2_dialogue.pdf` (0 orthography warnings, 155 retained cues). |

#### Exit Criteria (M2)
- `uv run pytest tests/test_preflight.py -v` and full `uv run pytest` pass 100% offline.
- `uv run chakobsa-audit inspect-pdf docs/scripts/master_dune1_dialogue.pdf` and `uv run chakobsa-audit inspect-pdf docs/scripts/master_dune2_dialogue.pdf` run cleanly and accurately report speakers, scenes, skipped placeholders, and orthography warnings.
- `uv run ruff check src tests` exits 0.

---

### Milestone 3: PDF-Only Audit Mode (`audit-pdf`) & Proper Noun Auto-Bucketing

**Goal:** Audit one or more dialogue PDFs directly against the Full Paradigm Index + Option C fallback (no wiki dialogue page required), automatically bucketing probable new proper nouns as `LIKELY_PROPER_NOUN`, emitting `todo_list.csv` + `attestations.csv`, and printing a Rich coverage funnel summary.

#### Files to Create / Edit

| Action | File | Changes |
| :--- | :--- | :--- |
| **EDIT** | `src/chakobsa_tools/models.py` | Add `LIKELY_PROPER_NOUN = "LIKELY_PROPER_NOUN"` to `ClassificationStatus`. Add `PdfAuditStats` dataclass (`pdf_paths`, `total_cues`, `total_token_occurrences`, `unique_tokens`, `grouped_phrases`, `ignored_by_category`, `documented_on_wiki`, `likely_proper_nouns`, `actionable_entries`, `status_counts`, `wiki_coverage_pct`, `wiki_cache_hits`, `wiki_cache_misses`, `script_stats`). |
| **NEW** | `src/chakobsa_tools/pipeline/proper_noun_detector.py` | Implement deterministic `normalized_edit_similarity(a: str, b: str) -> float` (pure Python Levenshtein distance) and `detect_likely_proper_noun(norm: str, occurrences: Sequence[SurfaceOccurrence], rules: GrammarRules, *, min_similarity: float = 0.65) -> ProperNounDetection | None`. Checks: (a) token is capitalized mid-sentence (`position_in_clause > 0`, `surface[0].isupper()`, not ALL-CAPS shouting unless also title-cased elsewhere) OR consistently title-cased across all occurrences (≥ 2 occurrences, or 1 occurrence with exact English match); AND (b) normalized token (or oblique-prefix / `-a`/`-i` stripped stem, e.g., `Arraksa` → `arraks` vs `Arrakis`, `Jamsa` → `jams` vs `Jamis`) achieves similarity ≥ `min_similarity` against a capitalized non-sentence-initial (or proper-name) token in the cue's `english_line` or `literal_gloss`. |
| **NEW** | `src/chakobsa_tools/pipeline/pdf_auditor.py` | Implement `ResolvedToken` dataclass (capturing `normalized`, `status`, `canonical_lemma`, `is_reconstructed`, `pos`, `inferred_meaning`, `meaning_from_wiki`, `confidence`, `documented_on_wiki`, `ignored_category`, `notes`, `needs_review_flag`) and `resolve_pdf_corpus(...)` + `run_pdf_audit(...)` + `run_pdf_audit_and_export(...)`. Implements the 6-step funnel from `ARCHITECTURE_PHASE2.md` §4.4: (1) parse PDF(s) with `parse_script_pdf` (stripping inline stage directions from `TRANSLATION` before tokenizing); (2) group phrases via `PhraseMatcher`; (3) merge `config/ignore_words.toml` + optional `--ignore-file` (supports TOML matching `ignore_words.toml` schema OR newline-delimited plain-text word list); (4) lookup in `WikiParadigmIndex` (Tier 0–4 affix peeling) → **Documented on Wiki** (or `POS_COLLISION` if script POS conflicts); (5) run `detect_likely_proper_noun` → `LIKELY_PROPER_NOUN` (emitted to `todo_list.csv` with `redlink_source_url` set to PDF filename/script ID); (6) run Phase 1 de-inflector, batch corroboration, Option C on-demand wiki probe (`/<CandidateLemma>` & `/<SuspectedBaseRoot>`), and gloss aligner → `MISSING_ROOT`, `MISSING_DERIVED_LEMMA`, `POS_COLLISION`, `NEEDS_REVIEW`, or **Documented on Wiki** (if Option C probe resolves an uncategorized wiki entry). |
| **EDIT** | `src/chakobsa_tools/pipeline/orchestrator.py` | Add `ClassificationStatus.LIKELY_PROPER_NOUN: 4` (before `UNATTESTED_IN_SCRIPTS` / `EXISTING_LEMMA_INFLECTION`) to `STATUS_PRIORITY`. |
| **EDIT** | `src/chakobsa_tools/pipeline/__init__.py` | Export `ProperNounDetection`, `detect_likely_proper_noun`, `ResolvedToken`, `resolve_pdf_corpus`, `run_pdf_audit`, `run_pdf_audit_and_export`. |
| **EDIT** | `src/chakobsa_tools/exporters/csv_exporter.py` | Add `ClassificationStatus.LIKELY_PROPER_NOUN` to `_STATUS_ORDER` and optional `LIKELY_PROPER_NOUN_SPLIT_SPEC` (`likely_proper_nouns.csv`). Update `CsvExporter.__init__` with optional `todo_filename="master_todo_list.csv"`, `attestations_filename="master_attestations.csv"`, `include_splits=True`, `include_likely_proper_nouns_split=False` so default `CsvExporter()` remains 100% identical for Phase 1 `run`, while `audit-pdf` writes `todo_list.csv` + `attestations.csv` (exact 18-col / 13-col schemas) and optionally `--split-csvs`. |
| **EDIT** | `src/chakobsa_tools/cli.py` | Add `audit-pdf` command: `uv run chakobsa-audit audit-pdf <pdf_paths...> [--output-dir output/] [--wiki-env prod|sandbox] [--base-url <url>] [--ignore-file <path>] [--offline] [--refresh-index] [--split-csvs] [--config <path>] [--quiet]`. Renders Rich Coverage Funnel Summary (total unique tokens, documented on wiki & coverage %, ignored by category, likely proper nouns, actionable status breakdown, written files). |
| **EDIT** | `tests/test_config_and_grammar.py` | Update `ClassificationStatus` enum-values assertion to include `LIKELY_PROPER_NOUN`. |
| **NEW** | `tests/test_pdf_auditor.py` | Offline unit & integration tests covering: (1) `detect_likely_proper_noun` positive cases (`Arraksa`/`Arrakis`, `Leto`/`Leto`, `Alia`/`Alia`, `Scytale`/`Scytale`) and negative cases (clause-initial common Chakobsa verb/noun, ALL-CAPS shouted word without name match); (2) Full Paradigm Index exact & affix-peeled hits counted as Documented on Wiki; (3) Option C on-demand fallback probe discovering an uncategorized wiki lemma; (4) `POS_COLLISION` detection; (5) custom `--ignore-file` (both TOML and plain-text); (6) `audit-pdf` end-to-end dry-run on `docs/scripts/master_dune2_dialogue.pdf` with fixture paradigm index confirming `todo_list.csv` + `attestations.csv` schema, `redlink_source_url` set to PDF filename/script ID, Phase 1 regression benchmarks (`*jaraga`, `hajaga`, `*kali`, `kalidh`, `*kalig`, `*kalih`), and byte-for-byte determinism under `--offline`. |

#### Exit Criteria (M3)
- `uv run pytest tests/test_pdf_auditor.py -v` and full `uv run pytest` pass 100% offline.
- Dry-run `uv run chakobsa-audit audit-pdf docs/scripts/master_dune2_dialogue.pdf --offline` (against synced `paradigm_index.json`) emits valid `todo_list.csv` + `attestations.csv`, prints the Rich coverage funnel, reproduces `*jaraga`, `hajaga`, `*kali`, `kalidh`, `*kalig`, `*kalih`, and is 100% deterministic under `--offline`.
- `uv run ruff check src tests` exits 0.

---

### Milestone 4: Wiki Dialogue Page Generator (`generate-wiki`)

**Goal:** Generate complete, valid MediaWiki `<screenplay>` wikitext directly from a dialogue PDF using the unified Phase 2 token resolution engine, following all live-verified formatting and lemma-piping rules.

#### Files to Create / Edit

| Action | File | Changes |
| :--- | :--- | :--- |
| **NEW** | `src/chakobsa_tools/exporters/mediawiki_dialogue.py` | Implement `DialogueGeneratorOptions(film_title, film_wiki_link="Dune_(film)", include_footer=True, review_confidence_threshold=0.55)`, `GeneratedDialogueResult(wikitext, cue_count, total_links, piped_links, phrase_links, review_flagged_count, review_flagged_tokens)`, and `generate_dialogue_wikitext(cues, resolutions, phrase_matcher, ignore_words, paradigm_index, options) -> GeneratedDialogueResult`. Key formatting routines: (1) **Header & Footer** matching §1.2 (`{{DISPLAYTITLE:''<Film Title>'' dialogue}}`, `{{DuneDialogue}}`, intro sentence, `==Dialogue==`, `<screenplay>...</screenplay>`, `<noinclude>` categories); (2) **English Stage Directions:** regex replacing `(...)` stage directions with `(''...'')`; (3) **Chakobsa Line Renderer:** splits line into alternating segments of inline `(...)` stage directions (rendered as `''(...)''` without wikilinking) and Chakobsa text segments; scans Chakobsa text preserving exact surrounding whitespace and leading/trailing punctuation outside `[[...]]`; runs `PhraseMatcher` longest-first on token spans; formats each link via `format_wikilink(target_lemma, surface, *, needs_review=False)`: strips leading `*`, applies MediaWiki case-sensitivity rule (omit pipe iff `surface.lower() == target.lower() and surface[1:] == target[1:]`; capitalize target only for proper nouns/ALL-CAPS title targets like `[[Chifthit|CHIFTHIT]]` or keep canonical lemma lowercase `[[ekkeri|ekkera]]` / `[[marra|Marraka]]` / `[[reshim|un-reshim]]`), appends `<!-- NEEDS_REVIEW -->` immediately after `]]` when status is `NEEDS_REVIEW` or confidence `< review_confidence_threshold`. |
| **EDIT** | `src/chakobsa_tools/exporters/__init__.py` | Export `DialogueGeneratorOptions`, `GeneratedDialogueResult`, `format_wikilink`, `format_english_stage_directions`, `generate_dialogue_wikitext`. |
| **EDIT** | `src/chakobsa_tools/cli.py` | Add `generate-wiki` command: `uv run chakobsa-audit generate-wiki <pdf_path> --film-title "..." [--output <path>] [--wiki-env prod|sandbox] [--base-url <url>] [--ignore-file <path>] [--offline] [--refresh-index] [--config <path>] [--quiet]`. Writes wikitext atomically to `--output` (or prints to stdout when `--output` is omitted) and displays a Rich generation summary panel (cues, total links, lemma-piped links, phrase links, `<!-- NEEDS_REVIEW -->` count). |
| **NEW** | `tests/test_mediawiki_dialogue.py` | Offline unit & CLI tests covering every rule in `ARCHITECTURE_PHASE2.md` §4.5 and live discovery §1.2: (1) header + `<noinclude>` footer boilerplate; (2) speaker uppercase & qualifier stripping; (3) English parenthetical stage directions (`(''When handing something to someone.'')`); (4) inline `TRANSLATION` stage directions (`''(off Chani’s look)''` unlinked); (5) omission of `.mp3`, scene headings, `PHONETIC`, `*Literal*`; (6) punctuation outside `[[...]]` (`.`, `!`, `?`, `:`, `,`, `—`, `!!!`, quotes); (7) omitted redundant pipes (`[[Zih]]`, `[[zih]]`, `[[Sah]]`); (8) lemma-piped inflected/affixed forms (`[[ekkeri|ekkera]]`, `[[marra|Marraka]]`, `[[reshim|un-reshim]]`, `[[unara|unaarahashii]]`); (9) ALL-CAPS (`[[Chifthit|CHIFTHIT]]`, `[[Raabjil|RAABJIL]]`, `[[Lisaan al-gayib|LISAAN AL-GAYIB]]`) and mixed-case (`[[ashidhgim|aSHIDHGIM]]`); (10) multi-word phrases (`[[Sich Tabr]]`, `[[Lisaan al-gayib|Lisaan al-Gayib]]`); (11) verbatim proper nouns & loanwords (`[[Stilgar]]`, `[[Mahdi]]`); (12) un-starred red-link target (`[[jaraga|jaraagaha]]`) and `<!-- NEEDS_REVIEW -->` placement before punctuation; (13) `generate-wiki` CLI test on `master_dune2_dialogue.pdf` offline. |

#### Exit Criteria (M4)
- `uv run pytest tests/test_mediawiki_dialogue.py -v` and full `uv run pytest` pass 100% offline.
- `uv run chakobsa-audit generate-wiki docs/scripts/master_dune2_dialogue.pdf --film-title "Dune: Part Two" --output output/dune2_dialogue.wiki --offline` produces a complete 155-cue MediaWiki `<screenplay>` document with zero leaked `.mp3`/`PHONETIC`/`*Literal*` artifacts and zero `*` inside `[[...]]` targets.
- `uv run ruff check src tests` exits 0.

---

### Milestone 5: Wiki Diff Benchmark (`diff-wiki`) & End-to-End Validation

**Goal:** Fetch live raw wikitext (`?action=raw`) and compare it against generated `<screenplay>` wikitext, cleanly separating structural diffs from link-resolution diffs (lemma-pipe upgrades vs. disagreements vs. `<!-- NEEDS_REVIEW -->` flags) to benchmark the entire Phase 2 pipeline on *Dune: Part Two*.

#### Files to Create / Edit

| Action | File | Changes |
| :--- | :--- | :--- |
| **NEW** | `src/chakobsa_tools/wiki/raw_fetcher.py` | Implement `RawWikiLink(target, display, raw_markup, needs_review)` and `ParsedScreenplayCue(index, speaker, english_line, translation_text, links)`. Implement `fetch_raw_wikitext(client, page_url_or_title, *, offline=None, refresh_cache=None) -> str` fetching `<url>?action=raw` (cached under `.cache/wiki/<hostname>/raw/`) with automatic MediaWiki API `prop=revisions&rvprop=content&rvslots=main` fallback if `?action=raw` is unavailable. Implement `parse_screenplay_wikitext(wikitext: str) -> list[ParsedScreenplayCue]` extracting `<screenplay>...</screenplay>` cues, normalizing multi-line `''...''` translations, and parsing every `[[target|display]]` / `[[target]]` + trailing `<!-- NEEDS_REVIEW -->` comment. |
| **EDIT** | `src/chakobsa_tools/wiki/__init__.py` | Export `RawWikiLink`, `ParsedScreenplayCue`, `fetch_raw_wikitext`, `parse_screenplay_wikitext`. |
| **NEW** | `src/chakobsa_tools/exporters/wiki_diff.py` | Implement `StructuralDiff`, `LinkDiff` (`kind` ∈ `{"upgrade", "disagreement", "live_only", "generated_only"}`), `WikiDiffReport`, and `compare_dialogue_wikitext(generated_wikitext, live_wikitext, *, compare_url="") -> WikiDiffReport`. Uses deterministic cue-level DP/sequence alignment (scored on speaker + normalized English + Chakobsa token overlap) so inserted/deleted cues never cascade. Separates: (1) **Structural Diffs** (PDF-only cues, wiki-only cues, speaker mismatches, English/stage-direction diffs, Chakobsa punctuation/text diffs); (2) **Link-Resolution Diffs** (exact matches, *lemma-pipe upgrades* where live linked surface `[[Marraka]]` and generator resolved `[[marra|Marraka]]`, *disagreements* where canonical targets differ, phrase-boundary diffs, and total/per-cue `<!-- NEEDS_REVIEW -->` summary). Add `render_diff_markdown(report) -> str` and `render_diff_json(report) -> str`. |
| **EDIT** | `src/chakobsa_tools/exporters/__init__.py` | Export `StructuralDiff`, `LinkDiff`, `WikiDiffReport`, `compare_dialogue_wikitext`, `render_diff_markdown`, `render_diff_json`. |
| **EDIT** | `src/chakobsa_tools/cli.py` | Add `diff-wiki` command: `uv run chakobsa-audit diff-wiki <pdf_path> --compare-url <url> [--film-title "..."] [--report <path>] [--wiki-env prod|sandbox] [--base-url <url>] [--ignore-file <path>] [--offline] [--refresh-index] [--config <path>] [--quiet]`. Prints Rich Structural Diff + Link-Resolution Diff summary tables and writes Markdown (`.md`) or JSON (`.json`) report when `--report` is provided. |
| **NEW** | `tests/fixtures/wiki_raw/dune_part2_raw_snippet.wiki` | Trimmed real raw wikitext snapshot from `Dune:_Part_Two_dialogue?action=raw` covering stage directions, multi-line translation, ALL-CAPS links, multi-word phrases, and unpiped inflected links. |
| **NEW** | `tests/test_wiki_diff.py` | Offline unit & CLI tests covering: (1) `fetch_raw_wikitext` caching, hostname isolation, offline `CacheMissError`, and API revisions fallback; (2) `parse_screenplay_wikitext` on `dune_part2_raw_snippet.wiki` (stage directions, multi-line translations, piped/unpiped links, `<!-- NEEDS_REVIEW -->`); (3) `compare_dialogue_wikitext` separating structural diffs (PDF-only, wiki-only, speaker, English, punctuation) from link-resolution diffs (exact match, lemma-pipe upgrade, target disagreement, `<!-- NEEDS_REVIEW -->` count); (4) Markdown & JSON report serialization; (5) `diff-wiki` CLI offline end-to-end test. |

#### Exit Criteria (M5)
- `uv run pytest tests/test_wiki_diff.py -v` and full `uv run pytest` pass 100% offline with zero network calls.
- Live benchmark: `uv run chakobsa-audit diff-wiki docs/scripts/master_dune2_dialogue.pdf --compare-url https://wiki.languageinvention.com/Dune:_Part_Two_dialogue --report output/dune2_diff_report.md` runs cleanly and outputs a clear breakdown of structural diffs, lemma-pipe upgrades, link disagreements, and `<!-- NEEDS_REVIEW -->` flags (and replays deterministically under `--offline`).
- `uv run ruff check src tests` exits 0.

---

## 4. Verification & Testing Strategy

### Automated Offline Verification (Required at Every Milestone)
```bash
uv run pytest -v
uv run ruff check src tests
```
All unit and integration tests MUST run 100% offline via `pytest-httpx` mocks and local HTML/raw-wikitext fixtures with zero live HTTP calls.

### End-to-End Live Smoke Suite (Run Once After M1, M3, M4, M5)
```bash
# M1: Sync full prod paradigm index & verify offline reload
uv run chakobsa-audit sync-wiki --wiki-env prod
uv run chakobsa-audit sync-wiki --wiki-env prod --offline

# M2: Pre-flight inspect Dune 1 & Dune 2 PDFs
uv run chakobsa-audit inspect-pdf docs/scripts/master_dune1_dialogue.pdf
uv run chakobsa-audit inspect-pdf docs/scripts/master_dune2_dialogue.pdf

# M3: PDF-only audit dry-run (online -> offline reproducibility)
uv run chakobsa-audit audit-pdf docs/scripts/master_dune2_dialogue.pdf --offline

# M4: Generate Dune: Part Two dialogue wikitext
uv run chakobsa-audit generate-wiki docs/scripts/master_dune2_dialogue.pdf \
  --film-title "Dune: Part Two" --output output/dune2_dialogue.wiki --offline

# M5: Benchmark generated wikitext against live Dune:_Part_Two_dialogue
uv run chakobsa-audit diff-wiki docs/scripts/master_dune2_dialogue.pdf \
  --compare-url https://wiki.languageinvention.com/Dune:_Part_Two_dialogue \
  --report output/dune2_diff_report.md
```
