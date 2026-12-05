"""Extract the text of a web article through Tavily."""

import ipaddress
import re
from urllib.parse import urlparse

from src.resources.clients import tavily_client
from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import ExtractedSource, truncate

SOURCE_TYPE = "url"
BLOCKED_MESSAGE = "This site does not allow automatic reading. Paste the text of the page instead."
_NO_CONTENT = "NoContent"
_MIN_WORD_LENGTH = 3
_MIN_ID_LENGTH = 6


def _validate_url(url: str) -> None:
    """Raise ExtractionError unless url is a plain public-looking http(s) address."""
    invalid = ExtractionError("Enter a valid http or https link.")
    if not isinstance(url, str) or not url.strip():
        raise invalid
    try:
        parsed = urlparse(url.strip())
        host = parsed.hostname
        _ = parsed.port
    except ValueError:
        raise invalid from None

    if parsed.scheme not in ("http", "https") or not host:
        raise invalid
    if parsed.username is not None or parsed.password is not None:
        raise ExtractionError("Links that contain a username or password are not supported.")

    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise ExtractionError("Links to this machine are not supported.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return
    raise ExtractionError("Links to IP addresses are not supported. Use the site's domain name.")


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").rstrip(".").lower().removeprefix("www.")


def _path_segments(url: str) -> list[str]:
    return [part for part in urlparse(url).path.lower().split("/") if part]


def _is_id(word: str) -> bool:
    """True for numeric tokens and long mixed letter-digit tokens such as post ids."""
    if word.isdigit():
        return True
    has_digit = any(char.isdigit() for char in word)
    has_letter = any(char.isalpha() for char in word)
    return has_digit and has_letter and len(word) >= _MIN_ID_LENGTH


def _search_query(url: str) -> str:
    """Build a search query from the words in the url path, dropping ids and short tokens."""
    words = re.split(r"[^A-Za-z0-9]+", urlparse(url).path)
    return " ".join(word for word in words if len(word) >= _MIN_WORD_LENGTH and not _is_id(word))


def _same_page(candidate: str, url: str) -> bool:
    """Compare two links ignoring scheme, www, query string and trailing slash; a cut-off last segment still matches."""
    if _host(candidate) != _host(url):
        return False
    wanted, found = _path_segments(url), _path_segments(candidate)
    if wanted == found:
        return True
    if not wanted or len(wanted) != len(found) or wanted[:-1] != found[:-1]:
        return False
    return wanted[-1].startswith(found[-1]) or found[-1].startswith(wanted[-1])


async def _search_excerpt(url: str) -> ExtractedSource:
    """Read a page the extractor cannot fetch from the excerpt a site-restricted search returns."""
    query = _search_query(url)
    if not query:
        raise ExtractionError(BLOCKED_MESSAGE)
    results = await tavily_client.search(query, include_domains=[_host(url)])
    for result in results:
        content = (result.get("snippet") or "").strip()
        if content and _same_page(result.get("url") or "", url):
            title = (result.get("title") or "").strip()
            text = f"{title}\n\n{content}" if title else content
            return ExtractedSource(text=truncate(text), label=f"{title or url} (excerpt)", source_type=SOURCE_TYPE)
    raise ExtractionError(BLOCKED_MESSAGE)


async def extract(url: str) -> ExtractedSource:
    """Validate the url, then read the page through Tavily (the server never fetches it).

    When Tavily cannot read the page, fall back to the excerpt a search restricted to the same site returns.
    """
    _validate_url(url)
    clean_url = url.strip()
    try:
        page = await tavily_client.extract(clean_url)
    except UpstreamError as exc:
        if getattr(exc, "cause_type", None) != _NO_CONTENT:
            raise
        return await _search_excerpt(clean_url)
    text = (page.get("text") or "").strip()
    if not text:
        raise ExtractionError("No readable text was found at that link.")
    label = (page.get("title") or "").strip() or clean_url
    return ExtractedSource(text=truncate(text), label=label, source_type=SOURCE_TYPE)
