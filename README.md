# `chakobsa-tools`

Deterministic, repeatable Python 3.11+ CLI toolset that audits Chakobsa dialogue from *Dune: Part One* and *Dune: Part Two* against `wiki.languageinvention.com` to produce curator-ready vocabulary punch-lists (`output/master_punch_list.csv` and `output/master_attestations.csv`).

## Guarantees

- **100% Deterministic:** Zero runtime LLM or external AI API calls.
- **Read-Only Scraping:** Never writes or edits pages on `wiki.languageinvention.com`; uses polite rate-limited HTTP requests with local disk caching (`.cache/wiki/`).
- **Offline Replay:** Re-runs deterministically from cached HTML and parsed script caches.

## Setup (`uv`)

Requires Python 3.11+ (`.python-version` is pinned to `3.13` for prebuilt wheels on macOS arm64) and [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync
```

Run tests and linter:

```bash
uv run pytest
uv run ruff check src tests
```

## Planned CLI Usage (`chakobsa-audit`)

```bash
uv run chakobsa-audit run
uv run chakobsa-audit run --url https://wiki.languageinvention.com/Dune:_Part_Two_dialogue --output-dir output/
uv run chakobsa-audit run --offline
uv run chakobsa-audit inspect jaraagaha
uv run chakobsa-audit parse-scripts --stats
```

## Directory Layout

```text
chakobsa-tools/
├── pyproject.toml
├── uv.lock
├── config/
│   ├── sources.toml                 # Seed wiki URLs, rate limits, cache TTL, script exclusions
│   └── ignore_words.toml            # Proper nouns, Herbert/Arabic loanwords, non-lexical tokens
├── docs/
│   ├── ARCHITECTURE.md              # System architecture and design specification
│   ├── scripts/
│   │   ├── master_dune1_dialogue.pdf
│   │   └── master_dune2_dialogue.pdf
│   └── grammar/
│       ├── chakobsa_phonology_orthography.md
│       ├── chakobsa_pronouns_clitics.md
│       ├── chakobsa_noun_inflection.md
│       ├── chakobsa_verb_inflection.md
│       ├── chakobsa_root_modifiers.md
│       └── grammar_rules.json       # Compiled machine-readable grammar tables
├── src/
│   └── chakobsa_tools/
│       ├── __init__.py
│       ├── config.py                # Typed TOML & JSON configuration loaders
│       └── models.py                # Core domain dataclasses and ClassificationStatus enum
└── tests/
    └── test_config_and_grammar.py
```
