"""Reuse web sources that earlier library cards already cite.

Only the cited sources of related cards are returned, as independent evidence for a new question.
A card's generated text and verdicts are never passed on.
"""

# Other files imports
from src.resources.db import card_repository
from src.utils.custom_logger import log_handler

LIBRARY_PREFIX = "From your library"


async def collect(texts: list[str], limit_cards: int = 2, limit_citations: int = 4) -> list[dict]:
    """Return citation dicts (title, url, domain, snippet) from library cards related to ``texts``.

    ``texts`` is the topic (Explain) or the claims (Verify). URLs are de-duplicated, each snippet starts
    with ``From your library (KAT-0NN): ``, and any lookup failure yields an empty list.
    """
    try:
        cards = []
        seen_cards: set[str] = set()
        for text in texts:
            if len(cards) >= limit_cards:
                break
            if not text or not text.strip():
                continue
            for card in await card_repository.find_related_for_text(text, limit=limit_cards):
                if card.id not in seen_cards and len(cards) < limit_cards:
                    seen_cards.add(card.id)
                    cards.append(card)

        citations: list[dict] = []
        seen_urls: set[str] = set()
        used_cards: list[str] = []
        for card in cards:
            for citation in card.citations:
                if len(citations) >= limit_citations:
                    break
                url = citation.url.strip()
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                if card.call_number not in used_cards:
                    used_cards.append(card.call_number)
                citations.append(
                    {
                        "title": citation.title,
                        "url": url,
                        "domain": citation.domain,
                        "snippet": f"{LIBRARY_PREFIX} ({card.call_number}): {citation.snippet}",
                    }
                )
    except Exception as exc:
        log_handler.warning("Library source lookup failed and was skipped: %s", type(exc).__name__)
        return []

    if citations:
        log_handler.info("Added %d library source(s) from %s", len(citations), ", ".join(used_cards))
    return citations
