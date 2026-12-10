# Chakobsa Wiki Audit — Editor How-To Guide

This guide explains how to generate the Chakobsa audit spreadsheets, what each output file is for, and what to do with each task file when updating the Chakobsa pages at [`wiki.languageinvention.com`](https://wiki.languageinvention.com).

---

## How to Generate the Output Files

1. Open a terminal in the project folder (`chakobsa-tools`).
2. Run:

```bash
uv run chakobsa-audit run
```

As it runs, you will see live `[1/5]` through `[5/5]` progress updates:
- **First run:** Takes a few minutes while downloading dialogue and dictionary pages from `wiki.languageinvention.com`.
- **Later runs:** Finish in a few seconds using locally cached wiki pages.

When it finishes, all 7 spreadsheets are saved in the `output/` folder. You can open any of them in Excel, Google Sheets, or Apple Numbers.

---

## Quick Guide to Reading the Spreadsheets

Columns appear in a left-to-right reading order for editors:

- **`entry_id`** (for example, `CHK-0001`): A tracking ID connecting each row in the task files to its exact movie script lines in `master_attestations.csv`.
- **`redlink_titles`**: The exact broken red-link word(s) currently appearing on the wiki dialogue page.
- **`attested_forms`**: The word(s) exactly as written in the movie script.
- **`lemma`**: The base/dictionary form of the word (the headword a wiki dictionary page uses). If it starts with `*` and `is_reconstructed` is `true`, that bare dictionary form never appeared directly in the script—the tool worked backward from an inflected form in the script.
- **`pos`**: Suggested part of speech (`Noun`, `Verb`, `Adjective`, etc.).
- **`inferred_meaning`**: The English meaning of the word.
  - **Starts with `*`** (for example, `*way` or `*prophecy`): This meaning is **not on the wiki yet**—it was guessed from the script's literal word-for-word gloss.
  - **No `*`** (for example, `and` or `to see`): This meaning already exists on a wiki page.
- **`suspected_base_root`** and **`root_modifier`**: When a word looks built from a simpler root plus a modifier ending (such as `-b`, `-g`, `-h`, `-l`, `-dh`, or `-sh`), these show the base root and modifier.
- **`morphological_notes`**: Short notes showing how the tool matched or broke down each script word.

---

## What Each Output File Is For

### Master Reference Files (2)

| File | Purpose |
| :--- | :--- |
| **`output/master_punch_list.csv`** | Combines every red-link finding from all five task categories into one spreadsheet, sorted by category and then by how often the word appears (`attestation_count`). Best for searching across everything or tracking overall progress. |
| **`output/master_attestations.csv`** | Shows every movie script occurrence for every `entry_id`, including `script_id`, `scene`, `cue_id`, `speaker`, `aligned_literal_gloss`, `chakobsa_line`, `phonetic_line`, `literal_line`, `english_line`, and `redlink_source_url`. **Keep this open alongside whichever task file you are working on** so you can read the full context for any `entry_id`. |

### Task Files (5)

| File | What's in it |
| :--- | :--- |
| **`output/existing_lemma_inflections.csv`** | Red links whose dictionary page **already exists** on the wiki—the word on the dialogue page just appeared in a conjugated, declined, or differently capitalized form. |
| **`output/pos_collisions.csv`** | Red links whose base word matches an existing wiki page, **but** the movie script seems to use it as a different part of speech (for example, a Noun in the script vs. a Verb on the wiki). |
| **`output/missing_derived_lemmas.csv`** | Missing words that appear to be derived from a base root that **already has a wiki page** (listed in `suspected_base_root` with its wiki definition in `base_root_wiki_gloss`). |
| **`output/missing_roots.csv`** | Missing words where neither the word itself nor a known base root is on the wiki yet. |
| **`output/needs_review.csv`** | Uncertain or ambiguous cases where multiple explanations are possible and a human editor needs to decide what the word actually is. |

---

## What to Do With Each Task File

A practical order is to clear quick link fixes first (`existing_lemma_inflections.csv`, `pos_collisions.csv`), then create new dictionary pages (`missing_derived_lemmas.csv`, `missing_roots.csv`), and finish with manual judgment calls (`needs_review.csv`).

### 1. `existing_lemma_inflections.csv` *(Quickest wins — fix links, no new pages needed)*

**Columns in this file:** `entry_id`, `redlink_titles`, `attested_forms`, `lemma`, `pos`, `inferred_meaning`, `morphological_notes`, `attestation_count`, `sample_cue_ids`

1. Check `redlink_titles` and `lemma`, then glance at `morphological_notes` (and `inferred_meaning`, which has no `*` because it came from the wiki) to confirm the red link really is an inflected or capitalized form of the existing wiki page `lemma`.
2. If you want to double-check the script context, look up `entry_id` in `master_attestations.csv` (which also gives the dialogue page link in `redlink_source_url`).
3. Open the dialogue page on the wiki and update the red link to point to the existing `lemma` page (for example, using a piped link like `[[Lemma|RedlinkText]]`, or adding a redirect if that is your wiki's convention).
4. If a row looks like a false match and is actually a different word, treat it as a missing word instead.

### 2. `pos_collisions.csv` *(Short list — resolve part-of-speech mismatches)*

**Columns in this file:** `entry_id`, `redlink_titles`, `attested_forms`, `lemma`, `pos`, `inferred_meaning`, `collision_wiki_page`, `morphological_notes`, `is_reconstructed`, `attestation_count`, `confidence`, `sample_cue_ids`

1. Open `collision_wiki_page` in your browser to see what the wiki currently says.
2. Look up `entry_id` in `master_attestations.csv` to read the script line and literal gloss.
3. Read `morphological_notes` to compare what the wiki has against what the script suggests (`pos` and `inferred_meaning`), then pick the right fix:
   - **Same root, missing part of speech:** Add the new part-of-speech section to the existing page and fix the link on the dialogue page.
   - **Unrelated homograph / different headword:** Create a separate page (or separate section per wiki rules) and link the dialogue page to it.
   - **The wiki's part of speech was right all along:** Just fix the red link on the dialogue page to point to the existing entry.

### 3. `missing_derived_lemmas.csv` *(Create new pages connected to an existing root)*

**Columns in this file:** `entry_id`, `redlink_titles`, `attested_forms`, `lemma`, `is_reconstructed`, `pos`, `inferred_meaning`, `suspected_base_root`, `root_modifier`, `base_root_wiki_gloss`, `morphological_notes`, `alternate_hypotheses`, `attestation_count`, `confidence`, `sample_cue_ids`

1. Look up `entry_id` in `master_attestations.csv` to check how the word is used and glossed in the script.
2. Open the existing wiki page for `suspected_base_root` and compare `base_root_wiki_gloss` and `root_modifier` against `inferred_meaning` (remembering that `*` means the meaning is a draft from the script). Check `alternate_hypotheses` if something looks off.
3. Verify the exact dictionary headword in `lemma`—pay extra attention when `is_reconstructed` is `true` (and `lemma` starts with `*`), because that bare base form did not appear directly in the script.
4. Create the new derived word's wiki page, link `suspected_base_root` in its etymology section, and update the red link(s) listed in `redlink_titles` on the dialogue page.

### 4. `missing_roots.csv` *(Create brand-new dictionary pages)*

**Columns in this file:** `entry_id`, `redlink_titles`, `attested_forms`, `lemma`, `is_reconstructed`, `pos`, `inferred_meaning`, `suspected_base_root`, `root_modifier`, `morphological_notes`, `alternate_hypotheses`, `attestation_count`, `confidence`, `sample_cue_ids`

1. Work roughly from top to bottom: rows with a higher `attestation_count` appear more often in the scripts, give you more context clues, and clear more red links per page created.
2. Look up `entry_id` in `master_attestations.csv` to read every matching line (`chakobsa_line`, `literal_line`, `english_line`, `aligned_literal_gloss`).
3. Confirm the headword (`lemma`—check carefully when `is_reconstructed` is `true`), part of speech (`pos`), and draft meaning (`inferred_meaning`, marked with `*`), using `morphological_notes` and `alternate_hypotheses` as clues.
4. Create the new wiki page for the verified headword and meaning, then update the red link(s) in `redlink_titles` on the dialogue page.

### 5. `needs_review.csv` *(Human judgment calls)*

**Columns in this file:** `entry_id`, `redlink_titles`, `attested_forms`, `lemma`, `pos`, `inferred_meaning`, `alternate_hypotheses`, `suspected_base_root`, `root_modifier`, `base_root_on_wiki`, `base_root_wiki_gloss`, `morphological_notes`, `is_reconstructed`, `attestation_count`, `confidence`, `sample_cue_ids`

1. Always start by looking up `entry_id` in `master_attestations.csv` to read the full movie dialogue and literal gloss.
2. Compare the top guess (`lemma`, `pos`, `inferred_meaning`) against `alternate_hypotheses`, `morphological_notes`, and (if `base_root_on_wiki` is `true`) `suspected_base_root` / `base_root_wiki_gloss`.
3. Decide which bucket the word belongs to:
   - **It already exists on the wiki** (just misparsed or spelled/inflected oddly) → fix the link on the dialogue page to point to the existing entry.
   - **It is a real missing Chakobsa word** → determine the right headword, part of speech, and definition, create the wiki page, and update the dialogue page link.
   - **It shouldn't have a dictionary page** (for example, a proper name, loanword, exclamation, or script typo) → unlink it on the dialogue page or leave it unlinked according to wiki policy.
