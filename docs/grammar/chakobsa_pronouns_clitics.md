# Chakobsa Pronouns & Clitics

Chakobsa attaches possessive pronouns to nouns and prepositions, and object pronouns to verbs and prepositions. These productive affixes are **not** expanded in `wiki.languageinvention.com`'s Lua paradigm tables, so `affix_peeler.py` must peel them cleanly before paradigm lookup and de-inflection.

---

## 1. Pronoun Paradigm Table

| Person / Number | Independent | Dependent (Possessive / Prepositional / Subject) | Non-Final Object (Verb / Prep) | Final Object (Verb / Prep) |
| :--- | :--- | :--- | :--- | :--- |
| **1SG** ("I / me / my") | `nii` / `yi` | `-yi` (after V), `-ii` (after C) | `-ni` | `-nii` |
| **2SG** ("you / your") | `she` | `-sh` (after V), `-ash` (after C) | `-sha` | `-shii` |
| **3SG** ("he/she/it / him/her/its") | `ha` / `ho` | `-ha` (after V), `-aha` (after C) | `-la` | `-ho` |
| **1PL** ("we / us / our") | `mem` | `-m` (after V), `-im` (after C) | `-ma` | `-ma` |
| **2/3PL** ("you pl. / they / them / their") | `kaah` | `-k` (after V), `-ak` (after C) | `-ga` | `-kaa` |
| **REL.SG** ("who / which / that") | `bit` | `-bit` | `-bi` | `-bit` |
| **REL.PL** ("who / which / that pl.") | `bet` | `-bet` | `-ba` | `-bet` |

### Notes on Allomorphy & Usage
* **Dependent pronouns on nouns (possessives):**
  * Vowel-final noun + `-yi`, `-sh`, `-ha`, `-m`, `-k`, `-bit`, `-bet`:
    * `ekkeri` + `-m` → `ekkerim` ("our water")
    * `rudhi` + `-yi` → `rudhiyi` ("my hand")
    * `ukairi` + `-bii` / `ukairibii` ("my promise")
    * `un-raudhi` + `-ha` → `un-raudhiha`
    * `kalha` + `-ha` → `kalhaha` ("his/her heritage")
  * Consonant-final noun + `-ii`, `-ash`, `-aha`, `-im`, `-ak`, `-bit`, `-bet`:
    * `kalag` + `-ash` → `kalagash` ("your grandmother")
    * `kaali` + `-k` → `kaalik` ("their mothers")
* **Dependent pronouns on prepositions:**
  * `ru` ("to/for") → `ruyi`/`ruu`, `rush`, `ruha`, `rum`, `ruk`
  * `o` ("on") → `onii`, `oshii`, ...
  * `sa` ("by/with") → `sanii`, `sashii`, `saho`, `sama`, `sakaa`, `sabit`
* **Object pronouns on verbs:**
  * Single object uses the **Final** form:
    * `tasa` + `-ho` → `tasaho` ("strike him/it")
    * `zaiha` + `-ho` → `zaihaho` ("drink it")
    * `ghassu` + `-nii` → `ghassunii` ("free me")
    * `ghassu` + `-ma` → `ghassuma` ("free us")
    * `heshiigii` + `-shii` → `heshiigiishii` ("I ... you")
    * `uzzulluth` + `-ho` → `uzzulluth-ho` ("kill him")
  * Stacked objects use **Non-Final + Final**:
    * `dhika` + `-la` + `-nii` → `dhiklanii` ("give it to me")

---

## 2. Proclitics & Prepositional Prefixes

| Prefix | Variants | Function | Examples |
| :--- | :--- | :--- | :--- |
| `un-` | `um-`, `n-` (V-initial) | Locative case ("in, at, on, for") | `un-lishi`, `un-leki`, `un-sich`, `nukri` |
| `a-` | `h-` (V-initial) | Allative case ("to, towards, into") | `a-redh`, `a-lek`, `a-scha`, `hukir` |
| `is-` | `iz-`, `ish-`, `s-` (V-initial) | Ablative case ("from, out of") | `is-redha`, `iz-zama`, `is-kaifa`, `sukra` |
| `sa-` | `sah-` | Preposition proclitic ("with, by") | `sa-garga`, `sah-ifir` |
| `h'-` | | Elided `hi` ("and") before vowel/prefix | `h'is-nata` |

---

## 3. Affix Peeling Precedence (For `affix_peeler.py`)

To avoid over-stripping real root consonants (e.g., mistaking a root ending in `-ha` or `-sh` for a pronoun), always evaluate candidates in strict precedence order:
1. **Tier 0 (Unpeeled):** Exact match against harvested wiki paradigm tables.
2. **Tier 1 (Single Clitic Prefix):** Peel `h'-`, `sa-`/`sah-`, or hyphenated case prefixes (`un-`/`um-`, `a-`, `is-`/`iz-`/`ish-`).
3. **Tier 2 (Single Suffix):** Peel one final object pronoun (`-nii`, `-shii`, `-ho`, `-ma`, `-kaa`, `-bit`, `-bet`) or one dependent possessive pronoun (`-yi`/`-ii`, `-sh`/`-ash`, `-ha`/`-aha`, `-m`/`-im`, `-k`/`-ak`).
4. **Tier 3 (Stacked Suffixes):** Peel non-final + final object pronoun (e.g., `-la` + `-nii`, `-sha` + `-ho`).
5. **Tier 4 (Prefix + Suffix):** Combine Tier 1 prefix peeling with Tier 2/3 suffix peeling.