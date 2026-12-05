"""Extract the text of a web article through Tavily."""

import ipaddress
from urllib.parse import urlparse

from src.resources.clients import tavily_client
from src.resources.errors import ExtractionError
from src.resources.extractors import ExtractedSource, truncate

SOURCE_TYPE = "url"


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


async def extract(url: str) -> ExtractedSource:
    """Validate the url, then read the page through Tavily (the server never fetches it)."""
    _validate_url(url)
    clean_url = url.strip()
    page = await tavily_client.extract(clean_url)
    text = (page.get("text") or "").strip()
    if not text:
        raise ExtractionError("No readable text was found at that link.")
    label = (page.get("title") or "").strip() or clean_url
    return ExtractedSource(text=truncate(text), label=label, source_type=SOURCE_TYPE)
