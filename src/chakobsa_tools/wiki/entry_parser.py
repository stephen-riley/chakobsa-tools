"""Chakobsa-scoped HTML entry parser, Lua paradigm table parser, and form-of harvester."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

from chakobsa_tools.models import WikiEntry, WikiParadigmForm, WikiPosSection
from chakobsa_tools.scripts.tokenizer import normalize_key, orthographic_variants
from chakobsa_tools.wiki.client import WikiClient, build_page_url, capitalize_first_only

_BIDI_RE = re.compile(r"[\u200b-\u200f\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")
_ETYMOLOGY_HEADING_RE = re.compile(r"^Etymology(?:\s+(\d+))?$", re.IGNORECASE)
_ETYMOLOGY_ROOT_RE = re.compile(
    r"\bFrom\s+(?:the\s+root\s+)?([A-Za-z'’-]+)((?:\s*\+\s*[A-Za-z'’-]+)*)",
    re.IGNORECASE,
)
_INFLECTION_TABLE_TITLE_RE = re.compile(
    r"^(?:Declension|Conjugation|Forms|Inflection)\s+(?:of|for)\b",
    re.IGNORECASE,
)

POS_HEADINGS: dict[str, str] = {
    "noun": "Noun",
    "proper noun": "Proper noun",
    "verb": "Verb",
    "adjective": "Adjective",
    "adverb": "Adverb",
    "preposition": "Preposition",
    "postposition": "Postposition",
    "pronoun": "Pronoun",
    "particle": "Particle",
    "conjunction": "Conjunction",
    "interjection": "Interjection",
    "determiner": "Determiner",
    "numeral": "Numeral",
    "root": "Root",
    "root modifier": "Root Modifier",
    "affix": "Affix",
    "suffix": "Suffix",
    "prefix": "Prefix",
    "phrase": "Phrase",
    "contraction": "Contraction",
    "proverb": "Proverb",
    "idiom": "Idiom",
    "symbol": "Symbol",
}

INFLECTION_HEADINGS = frozenset({"inflection", "declension", "conjugation", "forms"})
SKIPPED_SUBSECTIONS = frozenset(
    {
        "translations",
        "derived terms",
        "related terms",
        "synonyms",
        "antonyms",
        "see also",
        "references",
        "descendants",
        "pronunciation",
        "orthographic form",
        "usage notes",
        "alternative forms",
        "further reading",
        "anagrams",
    }
)


@dataclass(frozen=True)
class _GridCell:
    tag_name: str
    text: str


def _clean_text(text: str) -> str:
    cleaned = _BIDI_RE.sub("", text).replace("\xa0", " ")
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _extract_text_without_tags(
    node: Tag | NavigableString,
    *,
    skip_tags: tuple[str, ...] = ("sup", "style", "script"),
    br_sep: str = " / ",
) -> str:
    """Recursively collect text from a DOM subtree without mutating the soup."""
    parts: list[str] = []

    def _walk(cur: Tag | NavigableString) -> None:
        if isinstance(cur, NavigableString):
            parts.append(str(cur))
            return
        if cur.name in skip_tags:
            return
        if cur.name == "br":
            parts.append(br_sep)
            return
        for child in cur.children:
            _walk(child)

    _walk(node)
    return _clean_text("".join(parts))


def _extract_definition_text(li: Tag) -> str:
    """Extract clean single-item definition text from an <ol><li> element."""
    raw = _extract_text_without_tags(
        li,
        skip_tags=("ul", "ol", "dl", "sup", "style", "script"),
        br_sep=" ",
    )
    raw = re.sub(r"\(\s+", "(", raw)
    raw = re.sub(r"\s+\)", ")", raw)
    return _clean_text(raw)


def _extract_heading(el: Tag) -> tuple[int, str] | None:
    """Return (heading_level, heading_text) for mw-heading divs or bare h2-h6 tags."""
    heading_tag: Tag | None = None
    if el.name == "div" and any(
        cls == "mw-heading" or cls.startswith("mw-heading") for cls in (el.get("class") or [])
    ):
        heading_tag = el.find(["h2", "h3", "h4", "h5", "h6"])
    elif el.name in ("h2", "h3", "h4", "h5", "h6"):
        heading_tag = el

    if heading_tag is None:
        return None

    level = int(heading_tag.name[1])
    parts: list[str] = []
    for child in heading_tag.children:
        if isinstance(child, Tag) and "mw-editsection" in (child.get("class") or []):
            continue
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag):
            parts.append(_extract_text_without_tags(child, skip_tags=("style", "script")))
    return level, _clean_text("".join(parts))


def _extract_etymology_roots(text: str) -> tuple[str | None, list[str]]:
    match = _ETYMOLOGY_ROOT_RE.search(text)
    if not match:
        return None, []
    root = normalize_key(match.group(1))
    modifiers: list[str] = []
    tail = match.group(2) or ""
    if tail:
        for piece in tail.split("+"):
            mod = normalize_key(piece)
            if mod:
                modifiers.append(mod)
    return root or None, modifiers


def _decode_wiki_href_title(href: str) -> str:
    parsed = urlparse(href.strip())
    if "index.php" in parsed.path:
        q_title = parse_qs(parsed.query).get("title", [""])[0]
        return capitalize_first_only(_clean_text(q_title.replace("_", " ")))
    slug = parsed.path.lstrip("/").split("#", 1)[0]
    if not slug:
        return ""
    decoded = unquote(slug).replace("_", " ")
    return capitalize_first_only(_clean_text(decoded))


def _is_paradigm_table(table: Tag, in_inflection: bool) -> bool:
    if in_inflection:
        return True
    classes = table.get("class") or []
    if "inflection-table" in classes:
        return True
    first_tr = table.find("tr")
    if first_tr is None:
        return False
    first_th = first_tr.find("th")
    if first_th is None:
        return False
    header_text = _clean_text(first_th.get_text(" ", strip=True))
    return bool(_INFLECTION_TABLE_TITLE_RE.match(header_text))


def _parse_span_attr(value: object) -> int:
    if value is None:
        return 1
    try:
        parsed = int(str(value).strip())
    except ValueError:
        return 1
    return parsed if parsed >= 1 else 1


def _parse_paradigm_table(
    table: Tag,
    *,
    canonical_lemma: str,
    pos: str,
    source_url: str,
) -> list[WikiParadigmForm]:
    """Parse a Lua-rendered MediaWiki inflection table with arbitrary rowspan/colspan."""
    raw_rows = table.find_all("tr")
    if not raw_rows:
        return []

    filtered_rows: list[Tag] = []
    for idx, tr in enumerate(raw_rows):
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        # Skip Row 0 full-width table title banner (e.g. "Conjugation of shuna")
        if (
            idx == 0
            and len(cells) == 1
            and cells[0].name == "th"
            and _parse_span_attr(cells[0].get("colspan")) >= 2
        ):
            continue
        # Skip bottom full-width footnote rows (e.g. "1 The apostrophe is not pronounced...")
        if (
            len(cells) == 1
            and cells[0].name == "td"
            and _parse_span_attr(cells[0].get("colspan")) >= 3
        ):
            continue
        filtered_rows.append(tr)

    if not filtered_rows:
        return []

    grid: dict[tuple[int, int], _GridCell] = {}
    row_all_th: list[bool] = []
    max_col = 0

    for r_idx, tr in enumerate(filtered_rows):
        cells = tr.find_all(["th", "td"], recursive=False)
        row_all_th.append(all(cell.name == "th" for cell in cells))
        c_idx = 0
        for cell in cells:
            while (r_idx, c_idx) in grid:
                c_idx += 1
            rs = _parse_span_attr(cell.get("rowspan"))
            cs = _parse_span_attr(cell.get("colspan"))
            text = _extract_text_without_tags(cell)
            for dr in range(rs):
                for dc in range(cs):
                    grid[(r_idx + dr, c_idx + dc)] = _GridCell(tag_name=cell.name, text=text)
            c_idx += cs
            if c_idx > max_col:
                max_col = c_idx

    num_rows = len(filtered_rows)
    if max_col < 2:
        return []

    header_row_count = 0
    for is_th in row_all_th:
        if is_th:
            header_row_count += 1
        else:
            break

    col_headers: list[str] = []
    for c_idx in range(max_col):
        stack: list[str] = []
        for r_idx in range(header_row_count):
            cell = grid.get((r_idx, c_idx))
            if cell is None or not cell.text:
                continue
            if not stack or stack[-1] != cell.text:
                stack.append(cell.text)
        col_headers.append(" > ".join(stack))

    forms: list[WikiParadigmForm] = []
    for r_idx in range(header_row_count, num_rows):
        if row_all_th[r_idx]:
            continue
        row_cell = grid.get((r_idx, 0))
        row_label = row_cell.text if row_cell is not None else ""

        for c_idx in range(1, max_col):
            cell = grid.get((r_idx, c_idx))
            if cell is None:
                continue
            raw_val = cell.text.strip()
            if not raw_val or raw_val in {"-", "—", "–", "N/A", "n/a"}:
                continue

            col_header = col_headers[c_idx]
            if col_header and row_label:
                grammatical_slot = f"{col_header} | {row_label}"
            else:
                grammatical_slot = col_header or row_label

            for variant in re.split(r"[/,]", raw_val):
                surface = _clean_text(variant)
                norm = normalize_key(surface)
                if not norm:
                    continue
                forms.append(
                    WikiParadigmForm(
                        surface=surface,
                        normalized=norm,
                        lemma=canonical_lemma,
                        pos=pos,
                        grammatical_slot=grammatical_slot,
                        source_url=source_url,
                    )
                )

    return forms


def parse_entry_html(
    html: str,
    title: str,
    source_url: str,
    status_code: int = 200,
) -> WikiEntry:
    """Parse a wiki entry HTML page strictly scoped to the Chakobsa language section."""
    page_title = capitalize_first_only(title.split("#", 1)[0])
    canonical_lemma = normalize_key(page_title)

    if status_code >= 400 or not html.strip():
        return WikiEntry(
            title=page_title,
            canonical_lemma=canonical_lemma,
            source_url=source_url,
            status_code=status_code,
            exists_in_chakobsa=False,
        )

    soup = BeautifulSoup(html, "lxml")
    parser_output = (
        soup.select_one("#mw-content-text .mw-parser-output")
        or soup.select_one("#mw-content-text")
        or soup.body
        or soup
    )

    chakobsa_nodes: list[Tag] = []
    in_chakobsa = False

    for child in parser_output.find_all(recursive=False):
        if child.get("id") == "toc" or "toc" in (child.get("class") or []):
            continue
        heading = _extract_heading(child)
        if heading is not None and heading[0] == 2:
            if heading[1].lower() == "chakobsa":
                in_chakobsa = True
                continue
            if in_chakobsa:
                break
        if in_chakobsa:
            chakobsa_nodes.append(child)

    if not in_chakobsa:
        return WikiEntry(
            title=page_title,
            canonical_lemma=canonical_lemma,
            source_url=source_url,
            status_code=status_code,
            exists_in_chakobsa=False,
        )

    pos_sections: list[WikiPosSection] = []
    form_of_targets: list[str] = []
    seen_form_of_targets: set[str] = set()

    current_etymology_index = 1
    seen_etymology = False
    current_etymology_text = ""
    current_etymology_root: str | None = None
    current_etymology_modifiers: list[str] = []

    current_pos: WikiPosSection | None = None
    in_etymology = False
    in_inflection = False
    in_skipped_subsection = False

    for node in chakobsa_nodes:
        classes = node.get("class") or []
        if node.name == "div" and any(
            cls in classes for cls in ("NavFrame", "list-switcher", "derivedterms")
        ):
            continue

        heading = _extract_heading(node)
        if heading is not None:
            _, h_text = heading
            h_lower = h_text.lower()

            etym_match = _ETYMOLOGY_HEADING_RE.match(h_text)
            if etym_match:
                if etym_match.group(1):
                    current_etymology_index = int(etym_match.group(1))
                elif seen_etymology:
                    current_etymology_index += 1
                seen_etymology = True
                current_etymology_text = ""
                current_etymology_root = None
                current_etymology_modifiers = []
                current_pos = None
                in_etymology = True
                in_inflection = False
                in_skipped_subsection = False
                continue

            if h_lower in POS_HEADINGS:
                current_pos = WikiPosSection(
                    pos=POS_HEADINGS[h_lower],
                    etymology_index=current_etymology_index,
                    etymology_text=current_etymology_text,
                    etymology_root=current_etymology_root,
                    etymology_modifiers=list(current_etymology_modifiers),
                )
                pos_sections.append(current_pos)
                in_etymology = False
                in_inflection = False
                in_skipped_subsection = False
                continue

            if h_lower in INFLECTION_HEADINGS:
                in_inflection = True
                in_skipped_subsection = False
                in_etymology = False
                continue

            if h_lower in SKIPPED_SUBSECTIONS:
                in_skipped_subsection = True
                in_inflection = False
                in_etymology = False
                continue

            in_etymology = False
            in_inflection = False
            in_skipped_subsection = False
            continue

        if in_etymology and node.name == "p":
            etym_p = _extract_text_without_tags(node)
            if etym_p:
                current_etymology_text = (
                    f"{current_etymology_text} {etym_p}".strip()
                    if current_etymology_text
                    else etym_p
                )
                root, mods = _extract_etymology_roots(current_etymology_text)
                if root is not None:
                    current_etymology_root = root
                    current_etymology_modifiers = mods
            continue

        if in_skipped_subsection or current_pos is None:
            continue

        if node.name == "ol" and not in_inflection:
            for li in node.find_all("li", recursive=False):
                defn = _extract_definition_text(li)
                if defn:
                    current_pos.definitions.append(defn)
                form_span = li.select_one("span.form-of-definition")
                if form_span is not None:
                    form_desc = _extract_text_without_tags(form_span)
                    if form_desc and not current_pos.form_of_description:
                        current_pos.form_of_description = form_desc
                    link_el = form_span.select_one(
                        "span.form-of-definition-link a[href]"
                    ) or form_span.find("a", href=True)
                    if link_el is not None:
                        target = _decode_wiki_href_title(str(link_el.get("href", "")))
                        if target:
                            if current_pos.form_of_target is None:
                                current_pos.form_of_target = target
                            if target not in seen_form_of_targets:
                                seen_form_of_targets.add(target)
                                form_of_targets.append(target)
            continue

        if node.name == "table" and _is_paradigm_table(node, in_inflection):
            parsed_forms = _parse_paradigm_table(
                node,
                canonical_lemma=canonical_lemma,
                pos=current_pos.pos,
                source_url=source_url,
            )
            current_pos.paradigm_forms.extend(parsed_forms)

    return WikiEntry(
        title=page_title,
        canonical_lemma=canonical_lemma,
        source_url=source_url,
        status_code=status_code,
        exists_in_chakobsa=True,
        pos_sections=pos_sections,
        form_of_targets=form_of_targets,
    )


@dataclass
class WikiParadigmIndex:
    """In-memory lookup index of harvested Chakobsa wiki entries and paradigm forms."""

    entries: dict[str, WikiEntry] = field(default_factory=dict)
    primary: dict[str, list[WikiParadigmForm]] = field(default_factory=dict)
    secondary: dict[str, list[WikiParadigmForm]] = field(default_factory=dict)
    total_forms: int = 0
    _indexed_keys: set[tuple[str, str, str, str]] = field(
        default_factory=set, init=False, repr=False
    )

    def _index_form(self, form: WikiParadigmForm) -> bool:
        dedup_key = (form.normalized, form.lemma, form.pos, form.grammatical_slot)
        if dedup_key in self._indexed_keys:
            return False
        self._indexed_keys.add(dedup_key)
        self.primary.setdefault(form.normalized, []).append(form)
        for variant in orthographic_variants(form.normalized):
            self.secondary.setdefault(variant, []).append(form)
        self.total_forms += 1
        return True

    def add_entry(self, entry: WikiEntry) -> int:
        """Register a parsed WikiEntry and index all its Chakobsa paradigm forms."""
        self.entries[entry.canonical_lemma] = entry
        if not entry.exists_in_chakobsa:
            return 0

        added = 0
        for section in entry.pos_sections:
            for form in section.paradigm_forms:
                if self._index_form(form):
                    added += 1

            if section.form_of_target:
                target_lemma = normalize_key(section.form_of_target)
                slot = (
                    f"Form-of ({section.form_of_description})"
                    if section.form_of_description
                    else "Form-of"
                )
                form = WikiParadigmForm(
                    surface=entry.canonical_lemma,
                    normalized=entry.canonical_lemma,
                    lemma=target_lemma,
                    pos=section.pos,
                    grammatical_slot=slot,
                    source_url=entry.source_url,
                )
                if self._index_form(form):
                    added += 1
            elif not any(
                f.normalized == entry.canonical_lemma and f.pos == section.pos
                for f in section.paradigm_forms
            ):
                citation_form = WikiParadigmForm(
                    surface=entry.canonical_lemma,
                    normalized=entry.canonical_lemma,
                    lemma=entry.canonical_lemma,
                    pos=section.pos,
                    grammatical_slot="Citation",
                    source_url=entry.source_url,
                )
                if self._index_form(citation_form):
                    added += 1

        return added

    def get_entry(self, title: str) -> WikiEntry | None:
        """Retrieve a previously registered WikiEntry by title or normalized lemma."""
        return self.entries.get(normalize_key(title.split("#", 1)[0]))

    def lookup(
        self, surface: str, *, include_variants: bool = True
    ) -> list[WikiParadigmForm]:
        """Look up matching paradigm forms by exact key, falling back to orthographic variants."""
        key = normalize_key(surface)
        if not key:
            return []
        if key in self.primary:
            return list(self.primary[key])
        if not include_variants:
            return []

        results: list[WikiParadigmForm] = []
        seen: set[tuple[str, str, str, str]] = set()

        def _extend(forms: Sequence[WikiParadigmForm]) -> None:
            for form in forms:
                dedup_key = (form.normalized, form.lemma, form.pos, form.grammatical_slot)
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    results.append(form)

        _extend(self.secondary.get(key, ()))
        for variant in orthographic_variants(key):
            _extend(self.primary.get(variant, ()))
            _extend(self.secondary.get(variant, ()))

        return results

    def __contains__(self, surface: str) -> bool:
        return bool(self.lookup(surface))


def fetch_and_parse_entry(client: WikiClient, title: str) -> WikiEntry:
    """Fetch a single wiki page via WikiClient and parse its Chakobsa entry."""
    clean_title = capitalize_first_only(title.split("#", 1)[0])
    result = client.fetch_page(clean_title)
    target_url = result.final_url or build_page_url(client.base_url, clean_title)
    return parse_entry_html(
        result.html,
        title=clean_title,
        source_url=target_url,
        status_code=result.status_code,
    )


def harvest_entries(
    client: WikiClient,
    seed_titles: Sequence[str],
    *,
    form_of_max_depth: int | None = None,
    index: WikiParadigmIndex | None = None,
    progress_callback: Callable[[str], None] | None = None,
    progress_interval: int = 15,
) -> WikiParadigmIndex:
    """Harvest seed wiki entries and recursively follow form-of links up to max depth."""
    paradigm_index = index if index is not None else WikiParadigmIndex()
    depth_limit = (
        form_of_max_depth if form_of_max_depth is not None else client.config.form_of_max_depth
    )

    queue: deque[tuple[str, int]] = deque()
    visited: set[str] = set()

    for raw_title in seed_titles:
        clean = capitalize_first_only(raw_title.split("#", 1)[0])
        key = normalize_key(clean)
        if clean and key not in visited:
            visited.add(key)
            queue.append((clean, 0))

    processed = 0
    while queue:
        title, depth = queue.popleft()
        entry = fetch_and_parse_entry(client, title)
        paradigm_index.add_entry(entry)

        if depth < depth_limit and entry.exists_in_chakobsa:
            for target in entry.form_of_targets:
                clean_target = capitalize_first_only(target.split("#", 1)[0])
                target_key = normalize_key(clean_target)
                if clean_target and target_key not in visited:
                    visited.add(target_key)
                    queue.append((clean_target, depth + 1))

        processed += 1
        if progress_callback is not None and (
            processed % progress_interval == 0 or not queue
        ):
            progress_callback(
                f"  Harvested {processed}/{processed + len(queue)} wiki pages "
                f"({paradigm_index.total_forms} paradigm forms, "
                f"cache hits: {client.cache_hits}, network: {client.network_requests})"
            )

    return paradigm_index
