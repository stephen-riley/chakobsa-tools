# Chakobsa Root Modifiers

Chakobsa derives new nouns, verbs, and adjectives from base roots using **18 productive root modifiers**. Each modifier is a single consonant (or digraph) appended to the root:
* **Modified Verbs:** `root` + `-a` + `M` + `-a` (e.g., `jara` + `-g` → `*jaraga`; `zama` + `-l` → `zamala`)
* **Modified Nouns:** `root` + `-i` + `M` (e.g., `zami` + `-t` → `zamit`; `leki` + `-s` + `-t` → `leksit`)
* **Modified Adjectives:** `root` + `-i` + `y` → `-ii` (e.g., `ezlii`, `ludhii`, `cheshii`)

---

## Complete Catalog of the 18 Root Modifiers

| Modifier | Semantic Category | Derived Examples (from `wiki.languageinvention.com` & scripts) |
| :--- | :--- | :--- |
| **`-b`** | Temporal / Unit / Partitive | `fizib` ("day", from `fizi` "sun") |
| **`-ch`** | Diminutive 2 / Small Unit | `ekkercha` ("drop", from `ekkeri` "water") |
| **`-dh`** | Reverential / Abstract / Transitivizing | `kalidh` ("Reverend Mother"), `isadha` ("leave"), `anzaadha`, `afidh` ("stack") |
| **`-f`** | Instrumental 1 / Transformative | `kwadif`, `jahafa` ("to change/transform") |
| **`-g`** | **Extensive** (broadening, generational, extended action) | `aahaga`, `anzaga`, `azaga`, `dimadhag`, `garig`, `uuthig`, `zamig`, `*jaraga` ("to speak", from `jara` "to tell/say"), `*kalig` ("grandmother", from `*kali` "mother") |
| **`-h`** | **Collective** (group, lineage, mass) | `huraha`, `kyurih`, `lis'hi`, `qumih` ("night"), `zamih`, `*kalih` ("heritage", from `*kali` "mother") |
| **`-j`** | **Animate** (living being, personified) | `chausij` ("the chosen one"), `noqij`, `qumaj` ("outsider") |
| **`-k`** | **Instrumental 2** (tool, means, projection) | `lishik` ("flame, jet of flame", from `lishi` "fire"), `vizdhik` |
| **`-l`** | **Iterated / Habitual / Applicative** | `nakala` ("to measure"), `qithala` ("to write"), `sahala`, `vizala`, `yazala`, `zamil`, `fadil` ("peace") |
| **`-m`** | **Place / Area** (location, domain) | `chaim`, `ofim`, `ruzim`, `reshim` ("desert"), `*jarama` |
| **`-n`** | **Diminutive 1** (small, gentle, lesser) | `abrana`, `biin`, `fremin`, `hurana`, `lijana` ("to nibble"), `lisana`, `dumin` |
| **`-r`** | **Existential / State / Resultative** | `unara` ("to exist, there is", from `una` "to be"), `fanar` ("fate") |
| **`-s`** | **Passive** (undergoer, resultant object) | `lekis` ("sand dune", from `leki` "sand"), `leksit` ("stranger", `leki` + `-s` + `-t`) |
| **`-sh`** | **Inceptive** (beginning, emerging, becoming) | `murasha`, `qirasha` ("to stand up"), `veyzish`, `zeyasha` ("to fade"), `ezlish` ("miracle") |
| **`-t`** | **Human** (person associated with root) | `bet`, `bit`, `leksit` ("stranger"), `zamit` ("warrior/fighter") |
| **`-th`** | **Terminative / Cessative / Telic** | `uzzulatha` ("to die") |
| **`-y`** | **Adjectival / Qualitative** (surfaces as `-ii`) | `ezlii` ("holy"), `ludhii` ("young"), `fashii` ("silently") |
| **`-z`** | **Augmentative** (large, intense, excessive) | `afiz`, `ithaza`, `minaza`, `shenaza` ("to create/make"), `shiidhiz`, `vaiyiz`, `veyzish`, `ludhaiz` ("very young"), `omaiz` ("too much"), `ardiz` ("agony") |

---

## Using Root Modifiers in `chakobsa-tools`

1. **Base-Root Probing:** Whenever the de-inflector reconstructs a modified lemma ending in `-aMa` (verb) or `-iM` (noun), `root_modifiers.py` strips `M` and proposes the unmodified base root (`CVCa` / `CVCi`).
2. **Wiki Classification:**
   * If the unmodified base root **exists** on `wiki.languageinvention.com` (e.g., `jara` exists when analyzing `*jaraga`), classify the entry as `MISSING_DERIVED_LEMMA` and pull `jara`'s English gloss alongside `-g (Extensive)`.
   * If the unmodified base root **does not exist** on `wiki.languageinvention.com` (e.g., `*kali` does not exist when analyzing `kalidh` / `*kalig` / `*kalih`), classify the entry as `MISSING_ROOT`.