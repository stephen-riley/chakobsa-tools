"""Wiki HTTP client, dialogue link scraper, and Chakobsa Lua-table entry parser."""

from chakobsa_tools.wiki.client import (
    CacheMissError,
    WikiClient,
    WikiClientError,
    WikiFetchResult,
    build_page_url,
    canonicalize_url,
    capitalize_first_only,
    encode_wiki_title,
)
from chakobsa_tools.wiki.dialogue_scraper import (
    EXCLUDED_NAMESPACES,
    RedLinkToken,
    expand_redlink_tokens,
    parse_dialogue_html,
    scrape_configured_dialogue_pages,
    scrape_dialogue_page,
)
from chakobsa_tools.wiki.entry_parser import (
    INFLECTION_HEADINGS,
    POS_HEADINGS,
    SKIPPED_SUBSECTIONS,
    WikiParadigmIndex,
    fetch_and_parse_entry,
    harvest_entries,
    parse_entry_html,
)

__all__ = [
    "EXCLUDED_NAMESPACES",
    "INFLECTION_HEADINGS",
    "POS_HEADINGS",
    "SKIPPED_SUBSECTIONS",
    "CacheMissError",
    "RedLinkToken",
    "WikiClient",
    "WikiClientError",
    "WikiFetchResult",
    "WikiParadigmIndex",
    "build_page_url",
    "canonicalize_url",
    "capitalize_first_only",
    "encode_wiki_title",
    "expand_redlink_tokens",
    "fetch_and_parse_entry",
    "harvest_entries",
    "parse_dialogue_html",
    "parse_entry_html",
    "scrape_configured_dialogue_pages",
    "scrape_dialogue_page",
]
