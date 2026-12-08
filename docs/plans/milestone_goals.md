# `chakobsa-tools` — Milestone `/goal` Prompts (Phase 1)

> [!NOTE]
> Build-phase execution prompts for Milestones 1–7. This file is **not** runtime documentation or an authoritative design specification — it is safe to archive or delete once Milestone 7 is complete.

## How to Use

Execute **one milestone at a time** in order (Milestone 1 → Milestone 7), ideally each in a fresh conversation so context stays sharp:

- **Option A (Copy-paste):** Copy the entire fenced prompt block under a milestone (`\`\`\`\`markdown ... \`\`\`\``) starting with `/goal ` and paste it into a new chat.
- **Option B (By reference):** In a new chat, invoke `/goal Execute Milestone N from docs/plans/milestone_goals.md` (where `N` is `1`–`7`).

---

## Global Invariants & Locked-In Decisions (Reference)

Every milestone prompt below is self-contained and repeats the relevant invariants, summarized here for quick reference:

- **Language & Tooling:** Python 3.11+ managed strictly with `uv` (`requires-python = ">=3.11"`, `.python-version` pinned to `3.13` for prebuilt macOS arm64 wheels of `lxml`, `pdfplumber`, `cryptography`, `pillow`, and `pypdfium2`; `pyproject.toml`, `uv.lock`, `uv run chakobsa-audit ...`, `uv run pytest`, `uv run ruff check src tests`).
- **100% Deterministic:** Zero runtime LLM or external AI API calls.
- **Authoritative Inputs:**
  - `docs/ARCHITECTURE.md`
  - `docs/grammar/chakobsa_phonology_orthography.md`
  - `docs/grammar/chakobsa_pronouns_clitics.md`
  - `docs/grammar/chakobsa_noun_inflection.md`
  - `docs/grammar/chakobsa_verb_inflection.md`
  - `docs/grammar/chakobsa_root_modifiers.md`
  - `docs/scripts/master_dune1_dialogue.pdf`
  - `docs/scripts/master_dune2_dialogue.pdf`
- **Decision 1 (`ADR VOICE COMMANDS` boundary):** In `docs/scripts/master_dune1_dialogue.pdf` (pp. 10–16), exclude cues under `ADR VOICE COMMANDS` only when `speaker == "GROUP"` (`GROUP_DUNE_27.mp3`–`GROUP_DUNE_41.mp3`), preserving the 5 genuine revised Chakobsa Fremen ADR cues (`FREMEN1_DUNE_42.mp3`–`FREMEN2_DUNE_46.mp3`, speakers `FREMEN 1`/`FREMEN 2`/`FREMEN 3`) that follow on pp. 14–16 without a new scene heading.
- **Decision 2 (Multi-word red links):** Split multi-word wiki red links (e.g., `Sahtha reshme noqadhakaa`, `Sich Tabr`) into constituent Chakobsa tokens for morphological analysis while preserving the full original link title in `punch_list.csv`'s `redlink_titles` column.
- **Decision 3 (Reconstructed lemma formatting):** Prefix reconstructed citation forms with `*` in `punch_list.csv`'s `lemma` column (e.g., `*jaraga`, `*kali`, `*kalig`, `*kalih`) **and** set `is_reconstructed = true` (attested citation forms like `hajaga`, `kalidh` have no `*` and `is_reconstructed = false`).

---

## Milestone 1: Project Bootstrap, Configs, Models & `grammar_rules.json`

Initializes the `uv`-managed Python 3.11+ package, TOML configuration files, typed domain models, and machine-readable `docs/grammar/grammar_rules.json` compiled from all five grammar specs.

````markdown
/goal Execute Milestone 1 of chakobsa-tools: Project Bootstrap, Configs, Models & grammar_rules.json.

### Objective
Bootstrap the `uv`-managed Python 3.11+ repository layout (`src/chakobsa_tools/`), create the runtime configuration files (`config/sources.toml`, `config/ignore_words.toml`), compile `docs/grammar/grammar_rules.json` faithfully from all five `docs/grammar/chakobsa_*.md` specifications (plus verified live-wiki Lua conjugation variants), and implement typed configuration loaders and domain dataclasses (`config.py`, `models.py`).

### Read First
Read these files completely before writing any code:
- `docs/ARCHITECTURE.md`
- `docs/grammar/chakobsa_phonology_orthography.md`
- `docs/grammar/chakobsa_pronouns_clitics.md`
- `docs/grammar/chakobsa_noun_inflection.md`
- `docs/grammar/chakobsa_verb_inflection.md`
- `docs/grammar/chakobsa_root_modifiers.md`

### Scope (Files to Create / Edit)
Create ONLY the following files:
- `pyproject.toml`
- `.python-version`
- `.gitignore`
- `README.md`
- `uv.lock` (generated via `uv sync`)
- `config/sources.toml`
- `config/ignore_words.toml`
- `docs/grammar/grammar_rules.json`
- `src/chakobsa_tools/__init__.py`
- `src/chakobsa_tools/config.py`
- `src/chakobsa_tools/models.py`
- `tests/test_config_and_grammar.py`

### Out of Scope (Do Not Touch)
- Do NOT implement PDF script parsing or tokenization (`scripts/` — Milestone 2).
- Do NOT implement wiki HTTP client, dialogue scraper, or Lua entry parser (`wiki/` — Milestone 3).
- Do NOT implement affix peeling, de-inflection, forward inflection, or root-modifier algorithms (`morphology/` — Milestone 4).
- Do NOT implement gloss alignment, pipeline matching, CSV/MediaWiki exporters, or Typer CLI commands (`gloss_aligner.py`, `pipeline/`, `exporters/`, `cli.py` — Milestones 5–6).

### Detailed Requirements & Ground-Truth Constraints
1. **`pyproject.toml` & Environment:**
   - Use `hatchling` build backend with `src/` layout (`packages = ["src/chakobsa_tools"]`).
   - Set `requires-python = ">=3.11"` and pin `.python-version` to `3.13` so binary wheels (`lxml`, `pdfplumber`, `cryptography`, `pillow`, `pypdfium2`) resolve cleanly on macOS arm64.
   - Runtime dependencies: `httpx>=0.27`, `beautifulsoup4>=4.12`, `lxml>=5.0`, `pdfplumber>=0.11`, `typer>=0.12`, `rich>=13.7`.
   - `[dependency-groups] dev`: `pytest>=8.0`, `pytest-httpx>=0.30`, `ruff>=0.6`.
   - Console script entrypoint: `[project.scripts]` -> `chakobsa-audit = "chakobsa_tools.cli:app"`.
   - Include clean `[tool.pytest.ini_options]` (`testpaths = ["tests"]`) and `[tool.ruff]` (`target-version = "py311"`, `line-length = 100`).
   - `.gitignore` must ignore `.cache/`, `output/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `*.egg-info`, `.DS_Store`.
   - `README.md` should concisely document `uv` setup, directory layout, deterministic guarantee, and planned `chakobsa-audit` CLI usage.

2. **`config/sources.toml`:**
   - `[wiki]`:
     - `base_url = "https://wiki.languageinvention.com"`
     - `dialogue_urls = ["https://wiki.languageinvention.com/Dune:_Part_Two_dialogue"]`
     - `user_agent = "chakobsa-tools/0.1 (wiki.languageinvention.com audit; read-only)"`
     - `requests_per_second = 3.0`
     - `max_retries = 3`
     - `cache_dir = ".cache/wiki"`
     - `cache_ttl_hours = 168`
     - `form_of_max_depth = 2`
   - `[scripts]`:
     - `cache_dir = ".cache/scripts"`
     - `files`: `[{ id = "dune1", path = "docs/scripts/master_dune1_dialogue.pdf" }, { id = "dune2", path = "docs/scripts/master_dune2_dialogue.pdf" }]`
   - `[scripts.exclusions]` (Locked-In Decision 1 for Part 1 `ADR VOICE COMMANDS`):
     - `translation_exact = ["(Please see video.)", "N/A"]`
     - `speakers = ["SARDAUKAR PRIEST"]`
     - `scene_substrings = ["SALUSA SECUNDUS"]`
     - `scene_speaker_rules = [{ scene_substring = "VOICE COMMANDS", speaker = "GROUP" }]` (excludes `GROUP_DUNE_27.mp3`–`GROUP_DUNE_41.mp3` while preserving `FREMEN 1`/`FREMEN 2`/`FREMEN 3` cues `FREMEN1_DUNE_42.mp3`–`FREMEN2_DUNE_46.mp3` on pp. 14–16).

3. **`config/ignore_words.toml`:**
   - Categorized lowercase ignore sets (`proper_nouns`, `loanwords`, `non_lexical`, `phrases`) seeded with every example from `docs/ARCHITECTURE.md` §4.3 (`paul`, `atreidis`, `stilgar`, `jamis`, `liiyet`, `chani`, `tabr`, `jeske`, `sardaakra`, `usla`, `arrakis`, `lisan`, `lisaan`, `al`, `gaib`, `gayib`, `ghaib`, `mahdi`, `mahda`, `mwad`, `mwaddib`, `dib`, `shai`, `huluud`, `shaya`, `sayyadina`, `kwisats`, `khaderach`, `sihaya`, `fedaikin`, `sietch`, `sich`, `saich`, `he`, `hann`) plus Dune 1/2 names (`ramallo`, `shishakli`, `feyd`, `rabban`, `duncan`, `kynes`, `mapes`, `harkonnen`) and multi-word phrases (`sich tabr`, `lisaan al-gayib`, `lisan al gaib`, `paul atreidis`, `shai huluud`, `mwad dib`).

4. **`docs/grammar/grammar_rules.json`:**
   - Versioned, deterministic JSON compiled from all 5 `docs/grammar/chakobsa_*.md` specs:
     - `phonology`: `single_consonants`, `digraphs` (`ch`, `dh`, `gh`, `kh`, `sh`, `th`, `zh`, `kw`), `digraph_gemination` (all 7 `Ch` -> `CCh` pairs: `ch`->`cch`, `dh`->`ddh`, `gh`->`ggh`, `kh`->`kkh`, `sh`->`ssh`, `th`->`tth`, `zh`->`zzh`), `short_vowels`, `long_vowels`, `diphthongs`, `voicing_pairs` (all 8 pairs: `p`/`b`, `t`/`d`, `k`/`g`, `f`/`v`, `th`/`dh`, `s`/`z`, `sh`/`zh`, `ch`/`j`), `place_assimilation` (`un-`->`um-`, `m`->`n` before coronals `t`/`d`/`s`/`z`, `is-`->`iz-`/`ish-`), `plural_ablaut` (`a`->`aa`, `e`->`ai`/`ii`, `i`->`ii`, `o`->`au`, `u`->`au`/`ai`/`o`, `wa`->`au`/`o`), and `passive_3sg_variants` (`["s'h", "s-h", "sh"]`).
     - `pronouns_and_clitics`: `proclitics` (`un-`/`um-`/`n-`, `a-`/`h-`, `is-`/`iz-`/`ish-`/`s-`, `sa-`/`sah-`, `h'-`), `independent`, `dependent_possessive` (both post-V and post-C allomorphs), `non_final_object`, `final_object`, and `preposition_stems` (`ru`, `o`, `sa`, `hiy`, `un`).
     - `verb_inflection`: full slot templates for `unmodified` (`C1VC2a` / `VC2a`) and `modified` (`C1VC2aMa` / `VC2aMa`) across all 3 voices (`standard`, `causative`, `passive`) x 2 aspects (`ipfv`, `pfv`) x 9 slots (`1sg`, `2sg`, `3sg`, `1pl`, `2_3pl`, `rel_sg`, `rel_pl`, `inf`, `imp`) — PLUS `alternate_templates` encoding live-wiki Lua variants observed on `/shuna`, `/zama`, and `/nakala` (`INF.PFV` `-aha` like `shunnaha`/`naklaha`, modified `PFV` `2SG -asha`, `1PL -imi`, `2/3PL -aka`, modified `IMP` `nakla`, `CAUS.IPFV.INF` `nakkuul`, `PASS.IPFV.INF` `nakalas`, `PASS.PFV.INF` `naklasa`).
     - `noun_inflection`: `class1_unmodified` (6 cases x 2 numbers + `wa`-stem, V-initial epenthesis & non-hyphenated prefixes, `-vi`->`-o`), `class2_modified` (`-iM`, syncopated `CVCM+V`, `-aM` + doubly-modified `-s-t`), and `other_pos_suffixes` (`-ii` adjective/adverb, `-aiz` augmentative/comparative).
     - `root_modifiers`: all 18 modifiers (`b`, `ch`, `dh`, `f`, `g`, `h`, `j`, `k`, `l`, `m`, `n`, `r`, `s`, `sh`, `t`, `th`, `y`, `z`) with semantic category, gloss hints, and examples from `chakobsa_root_modifiers.md`.

5. **`src/chakobsa_tools/config.py` & `src/chakobsa_tools/models.py`:**
   - `config.py`: `tomllib` + `json` typed loaders (`load_sources_config`, `load_ignore_words`, `load_grammar_rules`, returning dataclasses).
   - `models.py`: `ClassificationStatus` `StrEnum` with exact values `MISSING_ROOT`, `MISSING_DERIVED_LEMMA`, `POS_COLLISION`, `EXISTING_LEMMA_INFLECTION`, `UNATTESTED_IN_SCRIPTS`, `NEEDS_REVIEW`, plus typed dataclasses for `ScriptCue`, `SurfaceOccurrence`, `DialogueLink`, `DialogueScrapeResult`, `WikiParadigmForm`, `WikiPosSection`, `WikiEntry`, `PeeledCandidate`, `MorphHypothesis`, `RootModifierGuess`, `AlignedGloss`, `PunchListEntry`, `AttestationRecord`, `ScriptParseStats`, `AuditRunStats`.

### Required Tests & Fixtures
Create `tests/test_config_and_grammar.py` testing:
- Loading `config/sources.toml` and `config/ignore_words.toml` with expected values and types.
- Loading `docs/grammar/grammar_rules.json` and asserting completeness:
  - Exactly 18 root modifiers (`b`, `ch`, `dh`, `f`, `g`, `h`, `j`, `k`, `l`, `m`, `n`, `r`, `s`, `sh`, `t`, `th`, `y`, `z`).
  - All 7 geminating digraphs + `kw`, all 8 voicing pairs, all plural ablaut entries.
  - All 7 pronoun persons/numbers across independent, dependent (post-V & post-C), non-final object, and final object.
  - All 6 noun cases x 2 numbers for Class 1 and Class 2.
  - All 3 voices x 2 aspects x 9 verb slots (including `IMP` null in PFV) for unmodified and modified verbs, plus live Lua alternate templates.
- Instantiating every `ClassificationStatus` and core model dataclass in `models.py`.

### Exit Criteria (All Must Pass Before Finishing)
Run and verify all of the following succeed with 0 errors:
```bash
uv sync
uv run pytest tests/test_config_and_grammar.py -v
uv run ruff check src tests
uv run python -c "import chakobsa_tools; from chakobsa_tools.config import load_sources_config, load_ignore_words, load_grammar_rules"
```
````

---

## Milestone 2: PDF Script Parser & Chakobsa Tokenizer

Implements deterministic `pdfplumber`-based cue extraction for Dune 1 & 2 scripts with Final Draft font disambiguation, strict Chakobsa filtering, and Chakobsa-aware tokenization.

````markdown
/goal Execute Milestone 2 of chakobsa-tools: PDF Script Parser & Chakobsa Tokenizer.

### Objective
Implement `src/chakobsa_tools/scripts/pdf_parser.py` and `src/chakobsa_tools/scripts/tokenizer.py` to deterministically extract, clean, and filter Chakobsa dialogue cues from `docs/scripts/master_dune1_dialogue.pdf` and `docs/scripts/master_dune2_dialogue.pdf` and build a normalized surface-token `CorpusIndex`.

### Read First
- `docs/ARCHITECTURE.md` (§4.2, §4.3)
- `docs/grammar/chakobsa_phonology_orthography.md`
- `docs/grammar/grammar_rules.json`
- `src/chakobsa_tools/config.py`
- `src/chakobsa_tools/models.py`
- `config/sources.toml`

### Scope (Files to Create / Edit)
Create ONLY:
- `src/chakobsa_tools/scripts/__init__.py`
- `src/chakobsa_tools/scripts/pdf_parser.py`
- `src/chakobsa_tools/scripts/tokenizer.py`
- `tests/fixtures/script_snippets/` (text/JSON snippet fixtures for unit tests)
- `tests/test_pdf_parser.py`

### Out of Scope (Do Not Touch)
- Do NOT modify `docs/grammar/grammar_rules.json` or Milestone 1 models unless a small backward-compatible field addition is strictly required.
- Do NOT implement wiki HTTP scraping, Lua-table parsing, gloss alignment, morphology, exporters, or CLI commands (Milestones 3–6).

### Detailed Requirements & Ground-Truth Constraints
1. **Actual PDF Quirks (Confirmed by Inspection — Must Handle All):**
   - **Double-struck faux-bold glyphs:** Final Draft PDF headers, `CONTINUED:` wraps, and `(CONTINUED)` footers draw each character twice (`DDuunnee:: PPaarrtt TTwwoo...`, `((CCOONNTTIINNUUEEDD))`, `BBGG CCOONNTTIINNUUEEDD:: BBGG`). Always run `page.dedupe_chars(tolerance=1)` before extracting lines.
   - **Visual vs. PDF stream order:** `extract_text_lines(extra_attrs=["fontname"])` can yield lines out of visual y-order (e.g., `(CONTINUED)` at `y=742.6` before `y=119.6`). Sort extracted lines on every page by `(round(line["top"], 1), line["x0"])`.
   - **Final Draft font metadata:**
     - `CourierFinalDraft-Bold`: audio file tags (`(STILGAR_DUNE2_19.mp3)`), scene headings, and Chakobsa `TRANSLATION` text.
     - `CourierFinalDraft-Italic`: English dialogue lines **and** literal gloss lines (the PDFs use italic styling rather than ASCII `*...*` asterisks!).
     - `CourierFinalDraft` (regular): running headers/footers, dividers (`---...---`), speaker names, `TRANSLATION` / `PHONETIC` labels, and `PHONETIC` text.
     - Implement a clean plain-text fallback when font metadata is absent (for unit-testing snippet fixtures).
   - **Revision `*` markers:** Revised pages (Dune 1 pp. 14–16, Dune 2 pp. 53–54) place `*` in the right margin, including standalone `*` lines between `PHONETIC` and the literal gloss and flush `*` touching text (`dimala.*`, `XXX*`, `you-*`). Filter right-margin `*` chars (`char["text"] == "*"` and `char["x0"] >= 520`), strip trailing `\s*\*$`, and drop bare `*` lines.
   - **Boilerplate & page-break continuity:** Drop the page-1 title/`KEY:` block prior to the first `----...` divider, running headers (`^Dune(?:: Part Two)? Language Translations\b.*`), `^\(CONTINUED\)$`, and `^[A-Z0-9]+\s+CONTINUED:(?:\s*\(\d+\))?\s*[A-Z0-9]*$`. Flatten cleaned lines across all pages BEFORE running the `^-{10,}$` divider state machine so mid-cue page breaks (between audio/speaker, English/`TRANSLATION`, `TRANSLATION`/`PHONETIC`, and `PHONETIC`/literal gloss) merge seamlessly.
   - **Multi-line audio tags & hyphenated wraps:** Parse comma/`&`-joined audio filenames across consecutive lines (e.g. `SPRIEST_DUNE_8`). When joining wrapped multi-line fields, if the previous line ends with `-` (and not `--`), concatenate without a space (`To-` + `prove-to-us` -> `To-prove-to-us`); otherwise join with `" "`.
   - **Strict Chakobsa exclusions (`config/sources.toml`):**
     - Drop `(Please see video.)` and `N/A`.
     - Drop `SARDAUKAR PRIEST` / `SALUSA SECUNDUS` cues.
     - **Locked-In Decision 1 (`ADR VOICE COMMANDS` boundary):** Exclude `VOICE COMMANDS` cues only when `speaker == "GROUP"` (dropping `GROUP_DUNE_27.mp3`–`GROUP_DUNE_41.mp3`), while **preserving** the 5 genuine revised Chakobsa Fremen ADR cues (`FREMEN1_DUNE_42.mp3`–`FREMEN2_DUNE_46.mp3`, speakers `FREMEN 1`/`FREMEN 2`/`FREMEN 3`) that follow on pp. 14–16 with no new scene heading.
     - Normalize `speaker` (strip `(CONT'D)`, `(O.S.)`, `(V.O.)` into `speaker_qualifier`), assign deterministic `cue_id` (primary audio stem or `{script_id}_cue_{idx:04d}`), and record drop counts per reason in `ScriptParseStats`.
   - **Disk cache:** Cache parsed cues under `.cache/scripts/` keyed by `(pdf_path, mtime, size)`.

2. **Chakobsa Tokenizer (`tokenizer.py`):**
   - `tokenize_chakobsa(text: str)`:
     - **Preserve apostrophes (`'` / `’` normalized to `'`) as consonant letters** (glottal stop: `lis'hi`, `h'is-nata`, `haraadhas'ha`). Never split on `'`.
     - **Preserve internal hyphens** (`a-reshme`, `uzzulluth-ho`, `jaraamas-ha`, `nich-nich`, `ru-che`).
     - Strip external sentence punctuation (`,`, `.`, `!`, `?`, `:`, `;`, `"`, `“`, `”`, `…`, `...`, `—`, `--`, parentheses), keeping original surface spelling and token index.
   - `normalize_key(surface: str) -> str`: lowercase, normalize curly apostrophe to `'`.
   - `orthographic_variants(key: str) -> list[str]`: generate secondary lookup variants (`s'h` <-> `s-h` <-> `sh` for passive boundary disambiguation, plus hyphenless `sa-garga` <-> `sagarga` as secondary fallback only).
   - `build_corpus_index(cues: Sequence[ScriptCue]) -> CorpusIndex`: maps primary normalized keys (and secondary variants) to `list[SurfaceOccurrence]`.

### Required Tests & Fixtures
Create `tests/fixtures/script_snippets/` and `tests/test_pdf_parser.py` covering:
- Snippet unit tests: faux-bold deduped headers, page-break splits at every field boundary, revision `*` markers (`dimala.*`, standalone `*`), wrapped hyphenated glosses (`To-\nprove-to-us`), multi-file audio cues, `(Please see video.)`, `N/A`, Sardaukar chant, and the `ADR VOICE COMMANDS` -> `FREMEN 1` transition.
- Tokenizer unit tests: `lis'hi`, `h'is-nata`, `haraadhas'ha`, `a-reshme`, `uzzulluth-ho`, `jaraamas-ha`, `Nich-nich!`, `Hann...`, and `s'h`/`s-h`/`sh` variant lookup.
- Real PDF integration tests on `docs/scripts/master_dune1_dialogue.pdf` and `docs/scripts/master_dune2_dialogue.pdf`:
  - Zero leaked `(Please see video.)`, `N/A`, Sardaukar (`Ts'om`), `GROUP` Voice Commands (`Khura`, `Chiveldhanii`), `CONTINUED:`, or trailing `*`.
  - Retained Dune 1 `FREMEN` tokens (`minaazashaho`, `shiidhiz`) present.
  - All gold-standard Dune 2 tokens (`jaraagaha`, `hajaagaha`, `hajaga`, `kala`, `kaalik`, `kalidh`, `kalagash`, `kalhaha`) indexed with non-empty `english_line`, `phonetic_lines`, and `literal_gloss`.

### Exit Criteria (All Must Pass Before Finishing)
```bash
uv run pytest tests/test_config_and_grammar.py tests/test_pdf_parser.py -v
uv run ruff check src tests
```
Both commands must exit 0 with 100% passing tests.
````

---

## Milestone 3: Cached Wiki Client, Dialogue Scraper & Chakobsa Lua-Table Parser

Implements the rate-limited disk-cached HTTP client, dialogue page red/blue-link extractor, and strict `Chakobsa`-scoped HTML + Lua inflection table parser with recursive form-of resolution.

````markdown
/goal Execute Milestone 3 of chakobsa-tools: Cached Wiki Client, Dialogue Scraper & Chakobsa Lua-Table Parser.

### Objective
Implement `src/chakobsa_tools/wiki/client.py`, `src/chakobsa_tools/wiki/dialogue_scraper.py`, and `src/chakobsa_tools/wiki/entry_parser.py` to fetch/cache live rendered HTML from `wiki.languageinvention.com`, extract red and blue links from dialogue pages, resolve form-of stubs, and parse Lua-generated paradigm tables strictly scoped to the `Chakobsa` language section.

### Read First
- `docs/ARCHITECTURE.md` (§4.1, §4.4–4.5)
- `config/sources.toml`
- `src/chakobsa_tools/config.py`
- `src/chakobsa_tools/models.py`
- `src/chakobsa_tools/scripts/tokenizer.py` (for consistent key normalization / `s'h`↔`sh` variants)

### Scope (Files to Create / Edit)
Create ONLY:
- `src/chakobsa_tools/wiki/__init__.py`
- `src/chakobsa_tools/wiki/client.py`
- `src/chakobsa_tools/wiki/dialogue_scraper.py`
- `src/chakobsa_tools/wiki/entry_parser.py`
- `tests/fixtures/wiki_html/` (saved trimmed real HTML snapshots from `wiki.languageinvention.com`)
- `tests/test_wiki_parser.py`

### Out of Scope (Do Not Touch)
- Do NOT implement affix peeling, de-inflection, or forward inflection (`morphology/` — Milestone 4).
- Do NOT implement gloss alignment, pipeline matching, exporters, or CLI commands (`gloss_aligner.py`, `pipeline/`, `exporters/`, `cli.py` — Milestones 5–6).

### Detailed Requirements & Ground-Truth Constraints
1. **Cached HTTP Client (`wiki/client.py`):**
   - Use synchronous `httpx.Client` with `follow_redirects=True`, configurable `User-Agent`, token-bucket/sleep rate limiter (default 3.0 req/s), and exponential backoff on HTTP 429 / 5xx / transport timeouts.
   - Disk cache under `.cache/wiki/` keyed by SHA-256 of canonical URL/title, storing `{status_code, final_url, fetched_at, html}` — **including negative 404 caching** so repeated probes for missing roots/lemmas never re-hit the network.
   - Support `ttl_hours`, `offline: bool` (returns cached entry or raises/returns clean `CacheMissError` / `WikiFetchResult` without any network call), and `refresh_cache: bool` (bypasses TTL).
   - Provide `encode_wiki_title(title: str)` handling spaces->`_`, apostrophes (`Haraadhas'ha` -> `Haraadhas%27ha`), colons, and MediaWiki first-letter capitalization (`capitalize_first_only`).

2. **Dialogue Page Scraper (`wiki/dialogue_scraper.py`):**
   - Primary DOM scope: `.sp-line-translation .sp-dialogue` inside `#mw-content-text .mw-parser-output` (captures 100% of dialogue red/blue links on `Dune:_Part_Two_dialogue` while excluding prose links like `/Dune_(film)`). Fallback to `#mw-content-text .mw-parser-output` (excluding `#toc`, `.navbox`, `.catlinks`, `.mw-editsection`) only if no `.sp-line-translation` blocks exist.
   - **Red links (`a.new`):** Extract `target_title` from `parse_qs(urlparse(href).query)["title"][0]` (URL-decoded, `_`->space), `display_text`, and surrounding `line_context`.
   - **Locked-In Decision 2 (Multi-word red links):** For multi-word red links (e.g., `Sahtha reshme noqadhakaa`, `Sich Tabr`), retain the original `redlink_title` AND emit constituent tokenized words linked back to that `redlink_title`.
   - **Blue links:** Extract internal links (not `.new`, not `.external`), excluding namespaces (`Category:`, `File:`, `Special:`, `Template:`, `Help:`, `Appendix:`, `index.php`, `#...`), returning deduplicated `seed_blue_titles`.

3. **Chakobsa-Scoped Entry & Lua-Table Parser (`wiki/entry_parser.py`):**
   - **Strict `Chakobsa` language slicing:** MediaWiki wraps headings in `<div class="mw-heading mw-heading2"><h2 id="Chakobsa">Chakobsa</h2></div>` (and `mw-heading3`/`4`/`5`), while `#toc` has `<h2 id="mw-toc-heading">`. Iterate direct children of `#mw-content-text .mw-parser-output` and slice **only** from the `Chakobsa` `h2` up to the next sibling language `h2`. Pages returning HTTP 200 without a `Chakobsa` section (e.g., `/Kali`, `/Kal`) MUST return `WikiEntry(exists_in_chakobsa=False, ...)`.
   - **Multiple etymologies & metadata:** Support multiple `Etymology 1`/`Etymology 2` blocks inside one `Chakobsa` section (e.g. `/zama` has `Verb` under `Etymology 1` and `Noun` under `Etymology 2`). Extract etymology root/modifier hints (`From (?:the root )?<root>(?:\s*\+\s*<modifier>)*`), all POS sections (`Noun`, `Verb`, `Adjective`, `Adverb`, `Preposition`, `Pronoun`, `Particle`, `Conjunction`, `Interjection`, `Root`, `Root Modifier`, `Affix`, `Suffix`, `Prefix`, etc.), and `<ol><li>` definitions (cleaning inline qualifier span whitespace).
   - **Form-of stubs (`span.form-of-definition`):** Pages like `/Ofmak`, `/Ekkera`, `/Haraadhas'ha`, and `/Zama` Etymology 2 link to parent lemmas via `<span class="form-of-definition-link"><i lang="chak"><a href="/Ekkeri#Chakobsa">ekkeri</a></i></span>`. Extract `form_of_target` so the harvester helper can recursively fetch parent lemma pages (up to `form_of_max_depth = 2`) and also record the direct form->lemma mapping.
   - **General `rowspan`/`colspan` Lua Table Parser:**
     - Target `<table class="mw-collapsible ...">` (not `table.inflection-table`!) appearing under `Inflection`/`Declension`/`Conjugation` headings or whose first header matches `^(Declension|Conjugation|Forms|Inflection) of\b`.
     - **Explicitly skip** `<div class="NavFrame">` (sponsorship banners, phrasebook notices, `h5 Translations` cross-conlang tables) and `h5 Derived Terms`.
     - **Strip `<sup>` footnote markers** before extracting cell text (e.g. `shunaas'ha 1` -> `shunaas'ha`) and ignore bottom `td[colspan >= 3]` footnote rows.
     - Expand `rowspan` and `colspan` into a 2D logical grid so every value cell inherits its exact column header stack (e.g. `Standard > Imperfect`, `Singular` / `Plural`) and row label (`Nominative`, `3rd Singular`, `Second Person` — handling `<th>` row labels and `rowspan="2"` shared cells like `sakaa` on `/sa`).
     - Split multi-variant cells separated by `/` or `,` (e.g., `nukri / un-ukri`) and populate `WikiParadigmIndex` (indexing both exact normalized keys and `s'h`↔`sh` variants).

### Required Tests & Fixtures
1. Fetch (once, politely) and save trimmed real HTML snapshots into `tests/fixtures/wiki_html/` for offline testing:
   - `dialogue_part2_snippet.html` (slice of `Dune:_Part_Two_dialogue` with red links incl. multi-word & ALL-CAPS, blue links, and prose links outside `.sp-line-translation`)
   - `leki.html` (noun + Irathient multi-lang)
   - `zamit.html` (modified noun + sponsorship `NavFrame`)
   - `shuna.html` (unmodified verb + Irathient + `<sup>1</sup>` footnote)
   - `nakala.html` (modified verb + Irathient)
   - `zama.html` (dual Etymology Verb + Noun form-of)
   - `sa.html` (multi-lang where Chakobsa is 3rd + `rowspan="2"` preposition table)
   - `ekkera.html` (form-of stub linking to `Ekkeri`)
   - `zam.html` (`Noun` form-of + `Root`)
   - `kali.html` (HTTP 200 multi-lang page with NO `Chakobsa` section)
2. Create `tests/test_wiki_parser.py` (100% offline using fixtures + `pytest-httpx`) asserting:
   - Dialogue scraper captures red/blue links inside `.sp-line-translation`, splits multi-word red links while keeping original title, and excludes prose links.
   - `kali.html` -> `exists_in_chakobsa=False`; `leki.html`/`shuna.html`/`sa.html` extract zero Irathient/Castithan/Translations data.
   - `<sup>1</sup>` stripped cleanly (`shunaas'ha`, not `shunaas'ha 1`).
   - Exact paradigm counts: 12 forms for `leki`/`zamit`, 51 forms for `shuna`/`nakala` (9×6 minus 3 empty PFV IMP cells), 8 forms for `sa` (with `sakaa` mapped to both 2PL and 3PL).
   - Dual etymology parsing on `zama.html`, `form_of_target == "Ekkeri"` on `ekkera.html`, `Root` POS on `zam.html`.
   - `WikiClient` cache hit (no second network request), negative 404 caching, `offline=True` behavior, `refresh_cache=True` bypass, and 429 retry/backoff.

### Exit Criteria (All Must Pass Before Finishing)
```bash
uv run pytest tests/test_config_and_grammar.py tests/test_pdf_parser.py tests/test_wiki_parser.py -v
uv run ruff check src tests
```
All tests pass 100% offline with zero network calls during `pytest`.
````

---

## Milestone 4: Affix Peeler & Deterministic Morphology Engine

Implements productive pronoun/clitic peeling, all 18 root modifiers, forward paradigm generation, and round-trip-verified reverse de-inflection.

````markdown
/goal Execute Milestone 4 of chakobsa-tools: Affix Peeler & Deterministic Morphology Engine.

### Objective
Implement `src/chakobsa_tools/morphology/` (`affix_peeler.py`, `root_modifiers.py`, `forward_inflector.py`, `deinflector.py`) driven by `docs/grammar/grammar_rules.json` so every productive clitic/pronoun can be peeled and every verb, noun, and modifier stem can be deterministically de-inflected and verified by forward-inflection round-trip checks.

### Read First
- `docs/ARCHITECTURE.md` (§4.4, §4.5, §6)
- `docs/grammar/chakobsa_phonology_orthography.md`
- `docs/grammar/chakobsa_pronouns_clitics.md`
- `docs/grammar/chakobsa_noun_inflection.md`
- `docs/grammar/chakobsa_verb_inflection.md`
- `docs/grammar/chakobsa_root_modifiers.md`
- `docs/grammar/grammar_rules.json`
- `src/chakobsa_tools/config.py`
- `src/chakobsa_tools/models.py`

### Scope (Files to Create / Edit)
Create ONLY:
- `src/chakobsa_tools/morphology/__init__.py`
- `src/chakobsa_tools/morphology/affix_peeler.py`
- `src/chakobsa_tools/morphology/root_modifiers.py`
- `src/chakobsa_tools/morphology/forward_inflector.py`
- `src/chakobsa_tools/morphology/deinflector.py`
- `tests/test_affix_peeler.py`
- `tests/test_morphology.py`

### Out of Scope (Do Not Touch)
- Do NOT implement gloss alignment, wiki probing/matching pipeline, exporters, or CLI commands (Milestones 5–6).
- Do NOT make any network calls or LLM calls.

### Detailed Requirements & Ground-Truth Constraints
1. **Affix Peeler (`morphology/affix_peeler.py`):**
   - Driven by `grammar_rules.json` (`pronouns_and_clitics`), emit ranked `PeeledCandidate(stem, prefixes, suffixes, tier, morph_tags)` in strict precedence order:
     - **Tier 0 (Unpeeled):** `(token, [], [], tier=0)`.
     - **Tier 1 (Single Clitic/Case Prefix):** `h'-` (elided `hi`, allowing stacked `h'is-nata` -> `h'-` + `is-` + `nata`), `sa-`/`sah-`, hyphenated `un-`/`um-` (`LOC`), `a-` (`ALL`), `is-`/`iz-`/`ish-` (`ABL`), plus V-initial non-hyphenated `n-`/`h-`/`s-` (only when followed by a vowel, e.g., `nukri`->`ukri`, `hukir`->`ukir`, `sukra`->`ukra`).
     - **Tier 2 (Single Suffix):** Final object pronouns on verbs/prepositions (`-nii`, `-shii`, `-ho`, `-ma`, `-kaa`, `-bit`, `-bet`, including optional hyphenated `-ho`/`-ha` like `uzzulluth-ho`) and dependent possessive pronouns (post-V `-yi`/`-sh`/`-ha`/`-m`/`-k`/`-bit`/`-bet`; post-C `-ii`/`-ash`/`-aha`/`-im`/`-ak`/`-bit`/`-bet`). Enforce post-V vs. post-C allomorph boundary checks!
     - **Tier 3 (Stacked Object Suffixes):** Non-final (`-ni`, `-sha`, `-la`, `-ma`, `-ga`, `-bi`, `-ba`) + Final (`-nii`, `-shii`, `-ho`, `-ma`, `-kaa`, `-bit`, `-bet`), including syncopated vowel restoration (`dhiklanii` -> `dhika` + `-la` + `-nii`).
     - **Tier 4 (Prefix + Suffix):** Combine Tier 1 prefix peeling with Tier 2/3 suffix peeling (e.g., `un-raudhiha`, `a-kairash`, `is-thanaha`).
   - **Guardrails:** Never peel if remaining stem has `< 2` phonemes or contains no vowel, so roots ending in `-ha`/`-sh`/`-k` aren't falsely truncated.

2. **Root Modifiers (`morphology/root_modifiers.py`):**
   - Load all 18 modifiers from `grammar_rules.json` (match digraphs `ch`, `dh`, `sh`, `th` before single-letter modifiers).
   - `decompose_lemma(lemma: str, pos: str) -> list[RootModifierGuess]`:
     - Modified verb (`CVCaMa`/`VCaMa`): strip `-a` + `M` + `-a`, proposing bare root (`CVC`), unmodified verb (`CVCa`), and unmodified noun (`CVCi`) — e.g. `*jaraga` -> `-g` (Extensive) + `jar`/`jara`/`jari`.
     - Modified noun (`CVCiM`/`VCiM`, plus doubly-modified `-s-t` like `leksit`): strip `M` + `-i`, proposing bare root, noun (`CVCi`), and verb (`CVCa`) — e.g. `kalidh` -> `-dh` + `kal`/`kali`/`kala`; `*kalig` -> `-g` + `kal`/`kali`/`kala`; `*kalih` -> `-h` + `kal`/`kali`/`kala`.
     - Adjective (`-ii` -> `-y`; `-aiz` -> `-z` on `-ii` stem).

3. **Forward Inflector (`morphology/forward_inflector.py`):**
   - Phoneme segmentation respecting digraphs (`ch`, `dh`, `gh`, `kh`, `sh`, `th`, `zh`, `kw`), `'`, long vowels (`aa`, `ii`, `uu`), and diphthongs.
   - Exact digraph gemination (`th`->`tth`, `dh`->`ddh`, `sh`->`ssh`, `kh`->`kkh`, `ch`->`cch`, `gh`->`ggh`, `zh`->`zzh`), voicing assimilation (`p`/`b`, `t`/`d`, `k`/`g`, `f`/`v`, `th`/`dh`, `s`/`z`, `sh`/`zh`, `ch`/`j`), place/nasal assimilation (`m+t`->`nt`, `un-`->`um-`, `is-`->`iz-`/`ish-`), plural vowel ablaut (`a`->`aa`, `e`->`ai`/`ii`, `i`->`ii`, `o`->`au`, `u`->`au`/`ai`/`o`, `wa`->`au`/`o`), and `s'h`/`s-h`/`sh` variants.
   - `inflect_verb(lemma, voice, aspect, slot, is_modified=None) -> set[str]`: covers all 6 voice x aspect x 9 slots for both unmodified and modified verbs, including both `chakobsa_verb_inflection.md` templates AND live-wiki Lua variants (`INF.PFV` `-aha`, modified PFV `-asha`/`-imi`/`-aka`, modified IMP `-a`, etc.).
   - `inflect_noun(lemma, case, number, is_modified=None) -> set[str]`: covers Class 1 (`-i`, zero, `-a` + oblique prefixes + `wa`-stems + V-initial epenthesis + `-vi`->`-o`) and Class 2 (`-iM`, syncope + voicing/place assimilation + harmony vowels `-a`/`-e`/`-i`/`-o`/`-u`, plus doubly-modified `-s-t`).
   - `verify_round_trip(lemma, pos, morph_tags, observed_stem) -> bool`.

4. **Deterministic De-Inflector (`morphology/deinflector.py`):**
   - **Verbs:** Reconstruct imperfective infinitives (`-a` / `-aMa`) across all 6 voice x aspect x 9 slots (reversing gemination `CC`->`C` & `CCh`->`Ch`, syncopation + voicing/place de-assimilation, and `s'h`/`s-h`/`sh`).
   - **Nouns:** Reconstruct nominative singulars (`-i` / `-iM`) across 6 cases x 2 numbers, leveraging peeled case prefixes (`un-`->LOC, `a-`->ALL, `is-`->ABL), reversing plural vowel ablaut (`kaali`->`*kali`, `kaudi`/`kod`->`kwadi`), V-initial epenthesis (`ukir`->`ukri`), and Class 2 syncope+assimilation (`aftha`->`afidh`, `zanta`->`zamit`, `kalha`->`*kalih`, `vashtha`->`vaashidh`).
   - **Other POS:** Recognize `-ii` adjectives/adverbs, `-aiz` augmentatives/comparatives, prepositions (`ru`, `o`, `sa`, etc.), particles, and interjections using gloss/clause cues.
   - **Mandatory Round-Trip Gate & Scoring:** Verify every verb/noun hypothesis with `verify_round_trip`; rank hypotheses deterministically using round-trip verification (+0.40), affix-peel tier preference (Tier 0 > 1 > 2 > 3 > 4), gloss/syntactic cues (VSO clause-initial boost for verbs; `sish`/`wa`/`hu` preceding token boost for `INF.PFV`; `"to-..."` gloss -> verb; `"of-..."`/possessive -> noun), and structural simplicity.

### Required Tests & Fixtures
1. `tests/test_affix_peeler.py`:
   - Test every example in `docs/grammar/chakobsa_pronouns_clitics.md` (`ekkerim`, `rudhiyi`, `un-raudhiha`, `kalhaha`, `kalagash`, `kaalik`, `tasaho`, `ghassunii`, `ghassuma`, `uzzulluth-ho`, `dhiklanii`, `h'is-nata`, `sa-garga`, `sah-ifir`, `nukri`, `hukir`, `sukra`).
   - Test strict precedence (Tier 0 wins over Tier 1..4) and non-overstripping guardrails.
2. `tests/test_morphology.py`:
   - Exhaustive forward-inflection matrix against every table cell in `chakobsa_verb_inflection.md` (`shuna`, `aga`, `jila`, `hura`, `tasa`, `nakala`, `shenaza`, `qithala`, `uzzulatha`) and `chakobsa_noun_inflection.md` (`leki`, `lishi`, `zami`, `kwadi`, `ukri`, `lishik`, `afidh`, `reshim`, `dumin`, `zamit`, `chausij`, `fadil`).
   - Full round-trip de-inflection verification across those paradigms PLUS all 6 gold-standard words (`jaraagaha`->`jaraga`, `hajaagaha`/`hajaga`->`hajaga`, `kala`/`kaalik`->`kali`, `kalidh`->`kalidh`, `kalagash`->`kalig`, `kalhaha`->`kalih`) and homography cases (`zama`, `vashtha`).

### Exit Criteria (All Must Pass Before Finishing)
```bash
uv run pytest tests/test_affix_peeler.py tests/test_morphology.py -v
uv run pytest -v
uv run ruff check src tests
```
All tests pass 100% with 100% round-trip accuracy across every grammar table.
````

---

## Milestone 5: Literal-Gloss Aligner & Live Wiki Classification Pipeline

Implements monotonic literal-gloss alignment, live/cached wiki probing (lemma + base roots), collision detection, status classification, and end-to-end orchestration.

````markdown
/goal Execute Milestone 5 of chakobsa-tools: Literal-Gloss Aligner & Live Wiki Classification Pipeline.

### Objective
Implement `src/chakobsa_tools/scripts/gloss_aligner.py`, `src/chakobsa_tools/pipeline/matcher.py`, and `src/chakobsa_tools/pipeline/orchestrator.py` so red-linked Chakobsa tokens are aligned to script literal glosses, matched or de-inflected, verified via cached live-wiki probing, and classified into the six target statuses with all gold-standard checkpoints passing.

### Read First
- `docs/ARCHITECTURE.md` (§4.3–4.7, §6)
- `src/chakobsa_tools/models.py`
- `src/chakobsa_tools/config.py`
- `src/chakobsa_tools/scripts/pdf_parser.py`
- `src/chakobsa_tools/scripts/tokenizer.py`
- `src/chakobsa_tools/wiki/client.py`
- `src/chakobsa_tools/wiki/dialogue_scraper.py`
- `src/chakobsa_tools/wiki/entry_parser.py`
- `src/chakobsa_tools/morphology/affix_peeler.py`
- `src/chakobsa_tools/morphology/deinflector.py`
- `src/chakobsa_tools/morphology/root_modifiers.py`

### Scope (Files to Create / Edit)
Create ONLY:
- `src/chakobsa_tools/scripts/gloss_aligner.py`
- `src/chakobsa_tools/pipeline/__init__.py`
- `src/chakobsa_tools/pipeline/matcher.py`
- `src/chakobsa_tools/pipeline/orchestrator.py`
- `tests/test_gloss_aligner.py`
- `tests/test_pipeline_integration.py`

### Out of Scope (Do Not Touch)
- Do NOT implement `CsvExporter`, `MediaWikiExporter`, or the `typer` CLI (`exporters/`, `cli.py` — Milestone 6).
- Do NOT make live unmocked HTTP requests inside `pytest`.

### Detailed Requirements & Ground-Truth Constraints
1. **Literal-Gloss Aligner (`scripts/gloss_aligner.py`):**
   - Preprocess literal gloss lines by stripping implied English parentheticals (`(is)`, `(are)`, `(a)`, `(an)`, `(the)`, `(It is)`, `(that)`, `(Expression)`, `(lit. ...)`) while keeping hyphenated multi-word gloss units (`of-strangers`, `is-fading`, `knows-how-he`, `get-him-killed`, `Desert-mouse`, `your-grandmother`) intact as single alignment units.
   - Split matching clauses on punctuation (`.`, `!`, `?`, `,`, `...`) when clause counts align, then run deterministic monotonic DP alignment inside each clause.
   - Use deterministic anchor bonuses: known wiki glosses, identical proper names (`Stilgar`, `Usul`/`Usla`, `Jamis`, `Mahdi`), and morphosyntactic cues (`un-`/`um-`↔`in-`/`at-`/`on-`, `a-`↔`to-`, `is-`/`iz-`↔`from-`/`by-`, `-sh`/`-ash`↔`your`/`you`, `-ha`/`-aha`↔`his`/`her`/`he`/`she`, `-yi`/`-ii`↔`my`/`I`, `-k`/`-ak`↔`their`/`they`, `-m`/`-im`↔`our`/`we`, `-ho`↔`him`/`it`, `-nii`↔`me`, `so`↔`not`, `hi`↔`and`, `e`↔`O`). Support 1:1, 1:2 (`Sich Tabr` <-> `Sietch Tabr`), and 0:1 steps with deterministic tie-breaking.
   - `clean_dictionary_gloss(aligned_gloss, pos)` & `aggregate_glosses`: strip pronominal/inflectional scaffolding to produce clean dictionary meanings (`"to speak"`, `"to learn"`, `"mother"`, `"Reverend Mother"`, `"grandmother"`, `"heritage"`), aggregated across attestations by `confidence * count`.

2. **Wiki Classification Pipeline (`pipeline/matcher.py`):**
   - **Paradigm Harvesting:** Fetch all `seed_blue_titles` from scraped dialogue page(s), resolve `form_of_target` recursively up to `form_of_max_depth` (from `sources.toml`), and populate `WikiParadigmIndex`.
   - **Ignore Filtering:** Skip tokens matching `config/ignore_words.toml` (checking both raw normalized key and stem after case-prefix strip for proper nouns like `a-Sich`, `Tabra`), tracking counts per category in `AuditRunStats`.
   - **Token Resolution per Red-Linked Word (including split tokens from multi-word red links while retaining original `redlink_titles`):**
     1. Look up occurrences in `CorpusIndex` (primary key + `s'h`/`s-h`/`sh` + hyphenless variants).
     2. If absent from parsed scripts: still test `WikiParadigmIndex` (Tier 0–4) -> `EXISTING_LEMMA_INFLECTION` if matched, else **`UNATTESTED_IN_SCRIPTS`**.
     3. Run `affix_peeler` (Tier 0 -> Tier 4) against `WikiParadigmIndex`:
        - On hit: check POS compatibility with script gloss/context -> **`POS_COLLISION`** if incompatible (e.g., noun entry vs. verb script usage), else **`EXISTING_LEMMA_INFLECTION`**.
     4. On miss: run `deinflector.analyze_stem` with script `gloss_hint` and `clause_pos`; group surface tokens sharing the same top `(lemma, pos)` (e.g., `hajaagaha` + `hajaga` -> `hajaga`; `kala` + `kaalik` -> `*kali`).
     5. **Locked-In Decision 3 (Reconstructed flag & `*` prefix):** Set `is_reconstructed = True` (and prefix `lemma` with `*`, e.g., `*jaraga`, `*kali`, `*kalig`, `*kalih`) whenever the citation form never appears verbatim in the parsed Chakobsa scripts; `is_reconstructed = False` (no `*`) when attested verbatim (`hajaga`, `kalidh`).
     6. **Live Wiki Probe #1 (Candidate Lemma, cached):** Fetch `/<CandidateLemma>` (bare citation form without `*`).
        - If `exists_in_chakobsa` with compatible POS -> **`EXISTING_LEMMA_INFLECTION`** (and add its Lua tables to `WikiParadigmIndex` dynamically).
        - If `exists_in_chakobsa` with **different** POS -> **`POS_COLLISION`** (populate `collision_wiki_page`).
     7. **Live Wiki Probe #2 (Suspected Base Root, cached):** Run `root_modifiers.decompose_lemma` on the clean lemma; probe `[bare_root, verb_root, noun_root]` (checking `exists_in_chakobsa` since e.g. `/Jar` is 404 while `/Jara` is 200 `"From the root jar."`):
        - If any base root exists in Chakobsa -> **`MISSING_DERIVED_LEMMA`** (populate `suspected_base_root`, `root_modifier`, `base_root_on_wiki=True`, `base_root_wiki_gloss`).
        - Otherwise -> **`MISSING_ROOT`** (`base_root_on_wiki=False`).
     8. **Ambiguity / Low-Confidence Guard:** If top two competing hypotheses differ in lemma/POS and score within `0.10`, OR alignment confidence `< 0.35` with no round-trip verification -> classify **`NEEDS_REVIEW`** and record `alternate_hypotheses`.

3. **Orchestrator (`pipeline/orchestrator.py`):**
   - `run_audit(...) -> tuple[list[PunchListEntry], list[AttestationRecord], AuditRunStats]`:
     - Priority sort: `MISSING_ROOT` -> `MISSING_DERIVED_LEMMA` -> `POS_COLLISION` -> `NEEDS_REVIEW` -> `UNATTESTED_IN_SCRIPTS` -> `EXISTING_LEMMA_INFLECTION`, then descending `attestation_count`, then alphabetical `lemma`.
     - Assign deterministic `entry_id`s (`CHK-0001`, `CHK-0002`, ...).
   - `inspect_token(surface: str, ...)`: single-token diagnostic returning peeled candidates, paradigm matches, morphological hypotheses, root-modifier decomposition, wiki probe results, and script attestations.

### Required Tests & Fixtures
1. `tests/test_gloss_aligner.py`: Test multi-clause cues, parenthetical scaffolding removal, hyphenated gloss preservation, morphosyntactic anchoring, and dictionary-gloss cleaning on real Dune 1 & 2 cues.
2. `tests/test_pipeline_integration.py`: 100% offline end-to-end integration test using `pytest-httpx` + saved/mocked HTML fixtures + real PDFs verifying:
   - All 6 gold-standard checkpoints from `docs/ARCHITECTURE.md` §6:
     1. `jaraagaha` -> `*jaraga` (verb, `is_reconstructed=True`, `MISSING_DERIVED_LEMMA`, base root `jara` + `-g`, `base_root_on_wiki=True`, gloss `"to speak"`)
     2. `hajaagaha` + `hajaga` -> `hajaga` (verb, `is_reconstructed=False`, `MISSING_ROOT`, gloss `"to learn"`)
     3. `kala` + `kaalik` -> `*kali` (noun, `is_reconstructed=True`, `MISSING_ROOT`, gloss `"mother"`)
     4. `kalidh` -> `kalidh` (noun, `is_reconstructed=False`, `MISSING_ROOT`, base root `kal` + `-dh`, gloss `"Reverend Mother"`)
     5. `kalagash` -> `*kalig` (noun, `is_reconstructed=True`, `MISSING_ROOT`, base root `kal` + `-g`, gloss `"grandmother"`)
     6. `kalhaha` -> `*kalih` (noun, `is_reconstructed=True`, `MISSING_ROOT`, base root `kal` + `-h`, gloss `"heritage"`)
   - Coverage of `EXISTING_LEMMA_INFLECTION`, `POS_COLLISION`, `UNATTESTED_IN_SCRIPTS`, `NEEDS_REVIEW`, multi-word red links, and `ignore_words` metrics.

### Exit Criteria (All Must Pass Before Finishing)
```bash
uv run pytest tests/test_gloss_aligner.py tests/test_pipeline_integration.py -v
uv run pytest -v
uv run ruff check src tests
```
All tests pass 100% offline and deterministically.
````

---

## Milestone 6: Pluggable Exporter Layer, CSV Exporter, MediaWiki Stub & CLI

Implements the `Exporter` protocol, `CsvExporter`, the Phase 2 `MediaWikiExporter` stub, and the `chakobsa-audit` CLI (`run`, `inspect`, `parse-scripts`).

````markdown
/goal Execute Milestone 6 of chakobsa-tools: Pluggable Exporter Layer, CSV Exporter, MediaWiki Stub & CLI.

### Objective
Implement `src/chakobsa_tools/exporters/` (`base.py`, `csv_exporter.py`, `mediawiki_exporter.py`) and `src/chakobsa_tools/cli.py`, wiring the pluggable `Exporter` layer into the `chakobsa-audit` console script with `typer` and `rich`.

### Read First
- `docs/ARCHITECTURE.md` (§4.8, §5)
- `pyproject.toml`
- `src/chakobsa_tools/models.py`
- `src/chakobsa_tools/pipeline/orchestrator.py`
- `src/chakobsa_tools/scripts/pdf_parser.py`

### Scope (Files to Create / Edit)
Create:
- `src/chakobsa_tools/exporters/__init__.py`
- `src/chakobsa_tools/exporters/base.py`
- `src/chakobsa_tools/exporters/csv_exporter.py`
- `src/chakobsa_tools/exporters/mediawiki_exporter.py`
- `src/chakobsa_tools/cli.py`
- `tests/test_exporters_cli.py`

Edit only if needed to pass an `Exporter` cleanly from CLI:
- `src/chakobsa_tools/pipeline/orchestrator.py`

### Out of Scope (Do Not Touch)
- Do NOT implement Phase 2 MediaWiki wikitext generation logic (keep `MediaWikiExporter` as a clean stub conforming to `Exporter`).
- Do NOT perform live wiki scraping or output triage yet (Milestone 7).

### Detailed Requirements & Ground-Truth Constraints
1. **Exporter Protocol (`exporters/base.py`):**
   ```python
   @runtime_checkable
   class Exporter(Protocol):
       def export(
           self,
           entries: Sequence[PunchListEntry],
           attestations: Sequence[AttestationRecord],
           output_dir: Path,
       ) -> list[Path]: ...
   ```

2. **CSV Exporter (`exporters/csv_exporter.py`):**
   - UTF-8, `\n` (LF) line endings, `csv.DictWriter`, deterministic ordering, returning `[punch_list_path, attestations_path]`.
   - **`output/punch_list.csv` exact 18 columns (in order):**
     `entry_id`, `status`, `lemma`, `is_reconstructed`, `pos`, `inferred_meaning`, `suspected_base_root`, `root_modifier`, `base_root_on_wiki`, `base_root_wiki_gloss`, `collision_wiki_page`, `attested_forms`, `redlink_titles`, `morphological_notes`, `alternate_hypotheses`, `attestation_count`, `confidence`, `sample_cue_ids`.
   - **`output/attestations.csv` exact 13 columns (in order):**
     `entry_id`, `lemma`, `surface_token`, `redlink_source_url`, `script_id`, `scene`, `cue_id`, `speaker`, `aligned_literal_gloss`, `chakobsa_line`, `phonetic_line`, `literal_line`, `english_line`.
   - **Formatting conventions:**
     - **Locked-In Decision 3:** Reconstructed lemmas are `*`-prefixed in `lemma` (e.g., `*jaraga`) with `is_reconstructed` serialized consistently as lowercase `"true"` / `"false"`.
     - **Locked-In Decision 2:** `redlink_titles` preserves the full original red-link text(s) (e.g., `Sahtha reshme noqadhakaa`), stably sorted and `; `-delimited.
     - All multi-value fields (`attested_forms`, `redlink_titles`, `alternate_hypotheses`, `sample_cue_ids`) must be stably sorted and `; `-joined so repeated exports are byte-for-byte identical.

3. **MediaWiki Exporter Stub (`exporters/mediawiki_exporter.py`):**
   - Implements `Exporter` signature and raises `NotImplementedError("MediaWikiExporter is planned for Phase 2")` with a clear docstring describing the Phase 2 wikitext punch-list & per-lemma starter template design.

4. **CLI (`cli.py`, registered as `chakobsa-audit`):**
   - Built with `typer` + `rich`:
     - `chakobsa-audit run [--url URL ...] [--output-dir output/] [--offline] [--refresh-cache] [--config config/sources.toml]`:
       - Runs full audit pipeline and `CsvExporter`, printing a `rich` summary table (total red links, unique tokens, ignored counts by category, status breakdown, cache hits/misses, output paths).
     - `chakobsa-audit inspect <token> [--offline] [--refresh-cache] [--config config/sources.toml]`:
       - Runs single-token diagnostics and renders a `rich` breakdown (affix peel candidates, paradigm hits, de-inflection + round-trip verification, root modifier, wiki probe results, script attestations + aligned glosses).
     - `chakobsa-audit parse-scripts [--stats] [--dump-json PATH] [--config config/sources.toml]`:
       - Parses Dune 1 & 2 PDFs, prints per-script retained/excluded cue counts (by exclusion reason), token counts, and warns on any cue missing phonetic or literal lines.

### Required Tests & Fixtures
Create `tests/test_exporters_cli.py` testing:
- Exact 18 headers in `punch_list.csv` and exact 13 headers in `attestations.csv`.
- Referential integrity: every `entry_id` in `attestations.csv` exists in `punch_list.csv`; `*`-prefixed `lemma` matches `is_reconstructed=true`; `redlink_titles` preserves multi-word titles.
- Byte-for-byte determinism across two independent `CsvExporter.export(...)` calls.
- `isinstance(MediaWikiExporter(), Exporter)` is `True` and `export(...)` raises `NotImplementedError`.
- `typer.testing.CliRunner` tests for `--help`, `parse-scripts --stats`, `inspect` (with offline/mocked client), and `run --offline` (using temp cache/fixtures).

### Exit Criteria (All Must Pass Before Finishing)
```bash
uv sync
uv run pytest -v
uv run ruff check src tests
uv run chakobsa-audit --help
uv run chakobsa-audit parse-scripts --stats
```
All commands exit 0 with 100% passing tests and clean `parse-scripts --stats` output.
````

---

## Milestone 7: Live End-to-End Verification & Quality Audit

Executes the full pipeline live against `wiki.languageinvention.com` and both dialogue PDFs, verifies `--offline` byte-identical replay, checks all gold-standard checkpoints on live output, and triages real-data edge cases.

````markdown
/goal Execute Milestone 7 of chakobsa-tools: Live End-to-End Verification & Quality Audit.

### Objective
Run `chakobsa-tools` end-to-end against live `https://wiki.languageinvention.com/Dune:_Part_Two_dialogue` and both local PDFs (`docs/scripts/master_dune1_dialogue.pdf`, `docs/scripts/master_dune2_dialogue.pdf`), verify offline replay determinism, confirm all 6 gold-standard checkpoints in `output/punch_list.csv`, and triage any real-data edge cases uncovered in `output/`.

### Read First
- `docs/ARCHITECTURE.md` (§6)
- `config/sources.toml`
- `config/ignore_words.toml`
- `src/chakobsa_tools/pipeline/matcher.py`
- `src/chakobsa_tools/scripts/gloss_aligner.py`
- `src/chakobsa_tools/morphology/deinflector.py`

### Scope (Files to Create / Edit)
- Run live CLI commands to populate `.cache/wiki/`, `.cache/scripts/`, `output/punch_list.csv`, and `output/attestations.csv`.
- Edit `config/ignore_words.toml` for any newly discovered proper nouns, Herbert/Arabic loanwords, or non-lexical noise tokens revealed by the live run.
- Fix any genuine parser, wiki-table, affix-peeler, morphology, or gloss-alignment bugs surfaced by real live data, adding **offline regression tests** under `tests/` for every fix.

### Out of Scope (Do Not Touch)
- Do NOT implement Phase 2 `MediaWikiExporter` or write/edit anything on `wiki.languageinvention.com`.
- Do NOT add runtime LLM or external AI API calls.

### Verification & Audit Procedure
1. **Corpus & Script Sanity Check:**
   - Run `uv run chakobsa-audit parse-scripts --stats` and confirm zero non-Chakobsa leaks (`(Please see video.)`, `N/A`, Sardaukar chant, `GROUP` Voice Commands) and zero `CONTINUED:` or revision `*` noise.
2. **Live Full Audit Run:**
   - Run `uv run chakobsa-audit run --output-dir output/` (verify polite <= 3 req/s rate limiting, `.cache/wiki/` caching, and clean generation of `output/punch_list.csv` and `output/attestations.csv`).
3. **Offline Determinism Replay:**
   - Run `uv run chakobsa-audit run --offline --output-dir /tmp/chakobsa_replay`
   - Verify `diff -u output/punch_list.csv /tmp/chakobsa_replay/punch_list.csv` and `diff -u output/attestations.csv /tmp/chakobsa_replay/attestations.csv` both exit 0 (byte-for-byte identical with zero network requests).
4. **Gold-Standard Checkpoint Verification (Live Output):**
   - Run `uv run chakobsa-audit inspect <w> --offline` for each of:
     `jaraagaha`, `hajaagaha`, `hajaga`, `kala`, `kaalik`, `kalidh`, `kalagash`, `kalhaha`
   - Verify all 6 checkpoints from `docs/ARCHITECTURE.md` §6 appear in `output/punch_list.csv` with expected `status`, `lemma` (`*`-prefixed when `is_reconstructed=true`), `pos`, `suspected_base_root`, `root_modifier`, `base_root_on_wiki`, and accurate `inferred_meaning`.
5. **Live Output Triage & Regression Hardening:**
   - Inspect summary status counts and review top `MISSING_ROOT`, `MISSING_DERIVED_LEMMA`, `POS_COLLISION`, `UNATTESTED_IN_SCRIPTS`, and `NEEDS_REVIEW` rows in `output/punch_list.csv`.
   - Add any legitimate proper nouns/loanwords surfaced to `config/ignore_words.toml`.
   - If real live data exposes any bug (e.g., unhandled Lua table layout, spelling/hyphen divergence, affix-peeling false positive, or gloss-alignment miss), fix it cleanly, add an offline unit test in `tests/`, and re-run Steps 2–4 until `output/punch_list.csv` and `output/attestations.csv` are clean and consistent.

### Exit Criteria (All Must Pass Before Finishing)
```bash
uv run chakobsa-audit parse-scripts --stats
uv run chakobsa-audit run --output-dir output/
uv run chakobsa-audit run --offline --output-dir /tmp/chakobsa_replay
diff -u output/punch_list.csv /tmp/chakobsa_replay/punch_list.csv
diff -u output/attestations.csv /tmp/chakobsa_replay/attestations.csv
uv run pytest -v
uv run ruff check src tests
```
All commands exit 0, all 6 gold-standard checkpoints verify against live output, and `output/punch_list.csv` + `output/attestations.csv` are freshly generated and clean.
````
