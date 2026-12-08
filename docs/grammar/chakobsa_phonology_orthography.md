# Chakobsa Phonology & Orthography

Reference rules for tokenizing, normalizing, geminating, and assimilating Chakobsa words in `chakobsa-tools`.

---

## 1. Orthographic Inventory

### Consonants
* **Single-letter consonants:** `b`, `d`, `f`, `g`, `h`, `j`, `k`, `l`, `m`, `n`, `p`, `q`, `r`, `s`, `t`, `v`, `w`, `y`, `z`, `'` (glottal stop)
* **Digraph consonants (treated as single phonemes):**
  * `ch` `/tʃ/`
  * `dh` `/ð/`
  * `gh` `/ɣ/`
  * `kh` `/x/`
  * `sh` `/ʃ/`
  * `th` `/θ/`
  * `zh` `/ʒ/`
  * `kw` `/kʷ/` (labialized velar; behaves as a single onset in roots like `kwadi`, `kwadif`)

### Vowels & Diphthongs
* **Short vowels:** `a`, `e`, `i`, `o`, `u`
* **Long vowels (written doubled):** `aa`, `ii`, `uu` (plus `ee`, `oo` in rare/borrowed forms)
* **Diphthongs:** `ai`, `au`, `ei`/`ey`, `oi`

---

## 2. Critical Tokenization & Normalization Rules

1. **Apostrophe (`'`) is a consonant letter (glottal stop `/ʔ/`):**
   * Never split words on `'`.
   * Examples: `lis'hi`, `h'is-nata`, `haraadhas'ha`.
2. **`s'h` vs. `sh` Passive Boundary Disambiguation:**
   * When a passive stem ending in `-s` meets the 3SG suffix `-ha`, the `s` and `h` are separate phonemes `/s.h/`, not the digraph `sh` `/ʃ/`.
   * In scripts and wiki pages, this appears variously as `s'h` (`haraadhas'ha`), `s-h` (`jaraamas-ha`), or plain `sh` (`haraadhasha`, `qithlasha`, `shenaazasha`).
   * The matcher and de-inflector **must** treat `s'h`, `s-h`, and passive `sh` before `-a` as equivalent when analyzing passive verb forms.
3. **Hyphens (`-`):**
   * Internal hyphens separate case prefixes (`un-`, `um-`, `a-`, `is-`, `iz-`, `ish-`), prepositional proclitics (`sa-`, `sah-`), elided conjunctions (`h'-`), or occasionally final object pronouns (`-ho`, `-ha`).
   * Preserve internal hyphens during tokenization; normalize hyphenless variants (`sagarga` ↔ `sa-garga`) during secondary lookup.

---

## 3. Digraph Gemination Rules (Crucial for Perfective & Causative Verbs)

When a medial consonant is doubled (geminated) in Standard Perfective or Causative verb stems:
* **Single consonant:** doubles normally (`n` → `nn`, `l` → `ll`, `r` → `rr`, `s` → `ss`, `d` → `dd`, `g` → `gg`, `f` → `ff`).
* **Digraph consonant:** **only the first letter doubles** (never the `h`):

| Base Digraph | Geminated Form | Example |
| :--- | :--- | :--- |
| `ch` | `cch` | `ch` → `cch` |
| `dh` | `ddh` | `dh` → `ddh` |
| `gh` | `ggh` | `gh` → `ggh` |
| `kh` | `kkh` | `kh` → `kkh` |
| `sh` | `ssh` | `sh` → `ssh` |
| `th` | `tth` | `qithala` → `qitthul` |
| `zh` | `zzh` | `zh` → `zzh` |

* **Reverse rule (de-gemination):** When de-inflecting a geminated stem, collapse `CC` → `C` and `CCh` → `Ch` (e.g., `tth` → `th`, `ddh` → `dh`, `kkh` → `kh`).

---

## 4. Consonant Voicing Assimilation

When syncope brings two obstruents into direct contact (common in modified noun accusatives and modified verb perfectives/imperatives), **regressive or progressive voicing assimilation** occurs across these pairs:

| Voiceless | Voiced | Examples |
| :--- | :--- | :--- |
| `p` | `b` | |
| `t` | `d` | `kwadif` → `kwatfa` (`d` + `f` → `tf`) |
| `k` | `g` | |
| `f` | `v` | |
| `th` | `dh` | `afidh` → `aftha` (`f` + `dh` → `fth`); `*vaashadha` → `vashtha` (`sh` + `dh` → `shth`) |
| `s` | `z` | `is-zama` → `iz-zama` |
| `sh` | `zh` | `is-sh...` → `ish-sh...` |
| `ch` | `j` | `chausij` → `choscho` (`s` + `j` → `sch`) |

### Place Assimilation
* Nasal assimilation before labials/coronals:
  * `un-` → `um-` before `p`, `b`, `m`, `f`, `v`
  * `m` → `n` before `t`, `d`, `s`, `z` (e.g., `zamit` → ACC `zanta`)
* Sibilant assimilation on ablative `is-`:
  * `is-` → `iz-` before voiced consonants (e.g., `iz-zama`, `iz-zaama`)
  * `is-` → `ish-` before postalveolars (`sh`, `zh`, `ch`, `j`)

---

## 5. Plural Vowel Ablaut / Lengthening Patterns (Nouns)

When forming noun plurals, the stressed root vowel undergoes systematic lengthening or ablaut:

| Singular Vowel | Plural Vowel | Examples (SG → PL) |
| :--- | :--- | :--- |
| `a` | `aa` | `zami` → `zaami`, `afidh` → `aafidh`, `kali` → `kaali`, `sach` → `saach` |
| `e` | `ai` (or `ii`) | `leki` → `laiki`, `redhi` → `riidhi` (in `a-riidh`, `is-riidha`), `fremin` → `fraimin` |
| `i` | `ii` | `lishi` → `liishi`, `lishik` → `liishik` |
| `o` | `au` | |
| `u` | `au` / `ai` / `o` | `dumin` → `daumin` / `domna`, `ukri` → `ukairi` / `uker` |
| `wa` | `au` / `o` | `kwadi` → `kaudi` / `kod`, `kwadif` → `kaudif` / `kotfa` |