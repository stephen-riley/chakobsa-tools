"""Rate-limited, disk-cached HTTP client for wiki.languageinvention.com."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlparse, urlunparse

import httpx

from chakobsa_tools.config import WikiConfig, load_sources_config

_REPO_ROOT = Path(__file__).resolve().parents[3]


class WikiClientError(RuntimeError):
    """Raised when a wiki HTTP request fails or exhausts retries."""


class CacheMissError(WikiClientError):
    """Raised in offline mode when a requested URL is not in the disk cache."""


@dataclass(frozen=True)
class WikiFetchResult:
    """Result returned by WikiClient for a single fetched or cached page."""

    url: str
    final_url: str
    status_code: int
    html: str
    fetched_at: str
    from_cache: bool

    @property
    def ok(self) -> bool:
        """Return True when the HTTP status code is 2xx."""
        return 200 <= self.status_code < 300


def capitalize_first_only(title: str) -> str:
    """Capitalize only the first character of a MediaWiki title, preserving the rest."""
    cleaned = title.strip()
    if not cleaned:
        return ""
    return cleaned[0].upper() + cleaned[1:]


def encode_wiki_title(title: str) -> str:
    """Encode a MediaWiki title into its canonical URL path segment."""
    base = title.split("#", 1)[0].strip()
    if not base:
        return ""
    capitalized = capitalize_first_only(base)
    slug = capitalized.replace(" ", "_")
    return quote(slug, safe="_:-()./")


def build_page_url(base_url: str, title: str) -> str:
    """Build the full canonical wiki URL for a page title."""
    encoded = encode_wiki_title(title)
    if not encoded:
        return base_url.rstrip("/")
    return f"{base_url.rstrip('/')}/{encoded}"


def canonicalize_url(url: str) -> str:
    """Normalize a wiki URL by lowercasing scheme/netloc and stripping fragments."""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    return urlunparse((scheme, netloc, path, parsed.params, parsed.query, ""))


def _parse_iso_timestamp(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        delay = float(header_value.strip())
    except ValueError:
        return None
    return delay if delay > 0 else None


class WikiClient:
    """Synchronous, polite, disk-cached HTTP client for MediaWiki HTML pages."""

    def __init__(
        self,
        config: WikiConfig | None = None,
        *,
        base_url: str | None = None,
        user_agent: str | None = None,
        requests_per_second: float | None = None,
        max_retries: int | None = None,
        cache_dir: Path | str | None = None,
        cache_ttl_hours: int | None = None,
        offline: bool = False,
        refresh_cache: bool = False,
        timeout: float = 20.0,
        backoff_base_seconds: float = 1.0,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        cfg = config or load_sources_config().wiki
        self.config = cfg
        self.base_url = (base_url if base_url is not None else cfg.base_url).rstrip("/")
        self.user_agent = user_agent if user_agent is not None else cfg.user_agent
        self.requests_per_second = (
            requests_per_second if requests_per_second is not None else cfg.requests_per_second
        )
        self.max_retries = max_retries if max_retries is not None else cfg.max_retries
        self.cache_ttl_hours = (
            cache_ttl_hours if cache_ttl_hours is not None else cfg.cache_ttl_hours
        )
        self.offline = offline
        self.refresh_cache = refresh_cache
        self.timeout = timeout
        self.backoff_base_seconds = backoff_base_seconds

        raw_cache_dir = Path(cache_dir if cache_dir is not None else cfg.cache_dir)
        self.cache_dir = (
            raw_cache_dir if raw_cache_dir.is_absolute() else (_REPO_ROOT / raw_cache_dir)
        )

        self._owns_http_client = http_client is None
        self._http_client = http_client
        self._sleep_fn = sleep_fn
        self._monotonic_fn = monotonic_fn
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        self._last_request_at: float | None = None

        self.cache_hits = 0
        self.cache_misses = 0
        self.network_requests = 0

    def __enter__(self) -> WikiClient:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx.Client if owned by this WikiClient."""
        if self._owns_http_client and self._http_client is not None:
            self._http_client.close()
            self._http_client = None

    def _get_http_client(self) -> httpx.Client:
        if self._http_client is None:
            self._http_client = httpx.Client(
                follow_redirects=True,
                headers={"User-Agent": self.user_agent},
                timeout=self.timeout,
            )
        return self._http_client

    def cache_path_for(self, url: str) -> Path:
        """Return the SHA-256 disk cache file path for a URL."""
        canonical = canonicalize_url(url)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _read_cache(self, cache_path: Path) -> dict[str, object] | None:
        if not cache_path.is_file():
            return None
        try:
            with cache_path.open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict) or "status_code" not in payload or "html" not in payload:
            return None
        return payload

    def _is_cache_fresh(self, payload: dict[str, object]) -> bool:
        if self.cache_ttl_hours <= 0:
            return False
        fetched_raw = payload.get("fetched_at")
        if not isinstance(fetched_raw, str):
            return False
        try:
            fetched_dt = _parse_iso_timestamp(fetched_raw)
        except ValueError:
            return False
        now_dt = self._now_fn()
        if now_dt.tzinfo is None:
            now_dt = now_dt.replace(tzinfo=UTC)
        age_seconds = (now_dt - fetched_dt).total_seconds()
        return age_seconds <= self.cache_ttl_hours * 3600

    def _write_cache(self, cache_path: Path, result: WikiFetchResult) -> None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "url": result.url,
            "final_url": result.final_url,
            "status_code": result.status_code,
            "fetched_at": result.fetched_at,
            "html": result.html,
        }
        fd, tmp_name = tempfile.mkstemp(
            dir=str(cache_path.parent), prefix=f".{cache_path.stem}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp_name, cache_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _respect_rate_limit(self) -> None:
        if self.requests_per_second <= 0:
            return
        min_interval = 1.0 / self.requests_per_second
        if self._last_request_at is not None:
            elapsed = self._monotonic_fn() - self._last_request_at
            remaining = min_interval - elapsed
            if remaining > 0:
                self._sleep_fn(remaining)
        self._last_request_at = self._monotonic_fn()

    def _retry_delay(self, attempt: int, retry_after_header: str | None = None) -> float:
        backoff = self.backoff_base_seconds * (2**attempt)
        retry_after = _parse_retry_after(retry_after_header)
        if retry_after is not None:
            return max(retry_after, backoff)
        return backoff

    def _payload_to_result(self, payload: dict[str, object], canonical_url: str) -> WikiFetchResult:
        return WikiFetchResult(
            url=str(payload.get("url", canonical_url)),
            final_url=str(payload.get("final_url", canonical_url)),
            status_code=int(payload["status_code"]),  # type: ignore[arg-type]
            html=str(payload["html"]),
            fetched_at=str(payload.get("fetched_at", "")),
            from_cache=True,
        )

    def fetch_url(
        self,
        url: str,
        *,
        offline: bool | None = None,
        refresh_cache: bool | None = None,
    ) -> WikiFetchResult:
        """Fetch a wiki URL using the disk cache, rate limiter, and retry policy."""
        effective_offline = self.offline if offline is None else offline
        effective_refresh = self.refresh_cache if refresh_cache is None else refresh_cache

        canonical_url = canonicalize_url(url)
        cache_path = self.cache_path_for(canonical_url)
        cached = self._read_cache(cache_path)

        if effective_offline:
            if cached is not None:
                self.cache_hits += 1
                return self._payload_to_result(cached, canonical_url)
            self.cache_misses += 1
            raise CacheMissError(f"Offline cache miss for {canonical_url}")

        if not effective_refresh and cached is not None and self._is_cache_fresh(cached):
            self.cache_hits += 1
            return self._payload_to_result(cached, canonical_url)

        self.cache_misses += 1
        client = self._get_http_client()
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            self._respect_rate_limit()
            self.network_requests += 1
            try:
                response = client.get(canonical_url)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    self._sleep_fn(self._retry_delay(attempt))
                    continue
                raise WikiClientError(
                    f"Transport error fetching {canonical_url} after "
                    f"{self.max_retries + 1} attempts: {exc}"
                ) from exc

            status = response.status_code
            if status == 429 or 500 <= status < 600:
                last_error = WikiClientError(f"HTTP {status} for {canonical_url}")
                if attempt < self.max_retries:
                    self._sleep_fn(
                        self._retry_delay(attempt, response.headers.get("Retry-After"))
                    )
                    continue
                raise WikiClientError(
                    f"HTTP {status} fetching {canonical_url} after "
                    f"{self.max_retries + 1} attempts"
                )

            now_dt = self._now_fn()
            if now_dt.tzinfo is None:
                now_dt = now_dt.replace(tzinfo=UTC)

            result = WikiFetchResult(
                url=canonical_url,
                final_url=str(response.url),
                status_code=status,
                html=response.text,
                fetched_at=now_dt.isoformat(),
                from_cache=False,
            )
            if (200 <= status < 300) or status == 404:
                self._write_cache(cache_path, result)
            return result

        raise WikiClientError(f"Failed fetching {canonical_url}: {last_error}")

    def fetch_page(
        self,
        title: str,
        *,
        offline: bool | None = None,
        refresh_cache: bool | None = None,
    ) -> WikiFetchResult:
        """Fetch a wiki page by title using encode_wiki_title and base_url."""
        page_url = build_page_url(self.base_url, title)
        return self.fetch_url(page_url, offline=offline, refresh_cache=refresh_cache)
