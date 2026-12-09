"""Extractor for red and blue Chakobsa links on wiki dialogue pages."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup, Tag

from chakobsa_tools.config import load_sources_config
from chakobsa_tools.models import DialogueLink, DialogueScrapeResult
from chakobsa_tools.scripts.tokenizer import normalize_key, tokenize_chakobsa
from chakobsa_tools.wiki.client import WikiClient, WikiClientError, capitalize_first_only

EXCLUDED_NAMESPACES = frozenset(
    {
        "category:",
        "file:",
        "special:",
        "template:",
        "help:",
        "appendix:",
        "project:",
        "user:",
        "talk:",
        "mediawiki:",
        "module:",
        "wikipedia:",
        "wiktionary:",
    }
)

_BIDI_RE = re.compile(r"[\u200b-\u200f\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class RedLinkToken:
    """An individual tokenized Chakobsa word derived from a dialogue red link."""

    surface: str
    normalized: str
    redlink_title: str
    display_text: str
    source_url: str
    line_context: str = ""


def _clean_text(text: str) -> str:
    cleaned = _BIDI_RE.sub("", text).replace("\xa0", " ")
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _is_excluded_title(title: str) -> bool:
    lowered = title.strip().lower()
    if not lowered:
        return True
    return any(lowered.startswith(ns) for ns in EXCLUDED_NAMESPACES)


def _is_excluded_ancestor(tag: Tag) -> bool:
    for parent in tag.parents:
        if not isinstance(parent, Tag):
            continue
        if parent.get("id") == "toc":
            return True
        classes = parent.get("class") or []
        if any(
            cls in classes for cls in ("toc", "navbox", "catlinks", "mw-editsection", "NavFrame")
        ):
            return True
    return False


def _line_context_for_link(link: Tag, scope_root: Tag | None = None) -> str:
    if scope_root is not None:
        return _clean_text(scope_root.get_text(" ", strip=False))
    for parent in link.parents:
        if isinstance(parent, Tag) and parent.name in ("p", "li", "dd", "div", "td"):
            return _clean_text(parent.get_text(" ", strip=False))
    return _clean_text(link.get_text(" ", strip=False))


def _is_external_href(href: str, classes: list[str], source_netloc: str) -> bool:
    if any(cls in classes for cls in ("external", "extiw")):
        return True
    parsed = urlparse(href)
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        return True
    return bool(parsed.netloc and source_netloc and parsed.netloc.lower() != source_netloc)


def _extract_redlink_title(link: Tag, href: str, display_text: str) -> str:
    parsed = urlparse(href)
    query_title = parse_qs(parsed.query).get("title", [""])[0]
    if query_title:
        return _clean_text(query_title.replace("_", " "))
    title_attr = link.get("title")
    if isinstance(title_attr, str) and title_attr.strip():
        cleaned_attr = re.sub(r"\s*\(page does not exist\)\s*$", "", title_attr.strip())
        if cleaned_attr:
            return _clean_text(cleaned_attr.replace("_", " "))
    return display_text


def _extract_bluelink_title(href: str) -> str:
    parsed = urlparse(href)
    path = parsed.path or ""
    if not path or path == "/" or "index.php" in path:
        return ""
    if path.startswith("/images/") or path.startswith("/api.php"):
        return ""
    raw_slug = path.lstrip("/").split("#", 1)[0]
    decoded = unquote(raw_slug).replace("_", " ")
    return capitalize_first_only(_clean_text(decoded))


def parse_dialogue_html(html: str, source_url: str) -> DialogueScrapeResult:
    """Parse red and blue Chakobsa links from a MediaWiki dialogue page HTML string."""
    soup = BeautifulSoup(html, "lxml")
    parser_output = (
        soup.select_one("#mw-content-text .mw-parser-output")
        or soup.select_one("#mw-content-text")
        or soup.body
        or soup
    )

    source_netloc = urlparse(source_url).netloc.lower()
    translation_blocks = parser_output.select(".sp-line-translation")

    containers: list[tuple[Tag, bool]] = []
    if translation_blocks:
        for block in translation_blocks:
            dialogues = block.select(".sp-dialogue")
            if dialogues:
                for dialogue in dialogues:
                    containers.append((dialogue, True))
            else:
                containers.append((block, True))
    else:
        containers.append((parser_output, False))

    red_links: list[DialogueLink] = []
    blue_links: list[DialogueLink] = []
    seed_blue_titles: list[str] = []
    seen_blue_titles: set[str] = set()

    for container, is_scoped_dialogue in containers:
        for anchor in container.find_all("a", href=True):
            if not is_scoped_dialogue and _is_excluded_ancestor(anchor):
                continue

            href = str(anchor.get("href", "")).strip()
            if not href or href.startswith("#"):
                continue

            classes = list(anchor.get("class") or [])
            if _is_external_href(href, classes, source_netloc):
                continue

            display_text = _clean_text(anchor.get_text(" ", strip=False))
            is_red = "new" in classes or ("index.php" in href and "redlink=1" in href)

            if is_red:
                target_title = _extract_redlink_title(anchor, href, display_text)
                if _is_excluded_title(target_title):
                    continue
                tokens = [tok.surface for tok in tokenize_chakobsa(target_title)]
                if not tokens and display_text:
                    tokens = [display_text]
                context = _line_context_for_link(
                    anchor, scope_root=container if is_scoped_dialogue else None
                )
                red_links.append(
                    DialogueLink(
                        target_title=target_title,
                        display_text=display_text,
                        is_redlink=True,
                        source_url=source_url,
                        line_context=context,
                        tokens=tokens,
                    )
                )
                continue

            if "index.php" in href:
                continue
            target_title = _extract_bluelink_title(href)
            if _is_excluded_title(target_title):
                continue

            tokens = [tok.surface for tok in tokenize_chakobsa(target_title)]
            if not tokens and display_text:
                tokens = [display_text]
            context = _line_context_for_link(
                anchor, scope_root=container if is_scoped_dialogue else None
            )
            blue_links.append(
                DialogueLink(
                    target_title=target_title,
                    display_text=display_text,
                    is_redlink=False,
                    source_url=source_url,
                    line_context=context,
                    tokens=tokens,
                )
            )
            if target_title not in seen_blue_titles:
                seen_blue_titles.add(target_title)
                seed_blue_titles.append(target_title)

    return DialogueScrapeResult(
        source_url=source_url,
        red_links=red_links,
        blue_links=blue_links,
        seed_blue_titles=seed_blue_titles,
    )


def expand_redlink_tokens(red_links: Sequence[DialogueLink]) -> list[RedLinkToken]:
    """Split multi-word red links into constituent tokens linked back to redlink_title."""
    expanded: list[RedLinkToken] = []
    for link in red_links:
        if not link.is_redlink:
            continue
        surfaces = list(link.tokens) or [
            tok.surface for tok in tokenize_chakobsa(link.target_title)
        ]
        if not surfaces and link.display_text:
            surfaces = [link.display_text]
        for surface in surfaces:
            normalized = normalize_key(surface)
            if not normalized:
                continue
            expanded.append(
                RedLinkToken(
                    surface=surface,
                    normalized=normalized,
                    redlink_title=link.target_title,
                    display_text=link.display_text,
                    source_url=link.source_url,
                    line_context=link.line_context,
                )
            )
    return expanded


def scrape_dialogue_page(client: WikiClient, url: str) -> DialogueScrapeResult:
    """Fetch and parse a single wiki dialogue page using the supplied WikiClient."""
    result = client.fetch_url(url)
    if not result.ok:
        raise WikiClientError(
            f"Dialogue page {url} returned HTTP {result.status_code}"
        )
    return parse_dialogue_html(result.html, result.final_url or result.url)


def scrape_configured_dialogue_pages(
    client: WikiClient, urls: Sequence[str] | None = None
) -> list[DialogueScrapeResult]:
    """Fetch and parse all configured wiki dialogue pages."""
    target_urls = list(urls) if urls is not None else list(load_sources_config().wiki.dialogue_urls)
    return [scrape_dialogue_page(client, url) for url in target_urls]
