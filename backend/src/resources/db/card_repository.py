"""Library card storage. The only module that runs SQL.

sqlite3 is synchronous, so every public function runs it through asyncio.to_thread.
"""

# Native imports
import asyncio
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime

# Other files imports
from src.models.card_models import LibraryCard, LibraryCardDraft
from src.resources.db.database import connect

MAX_RELATED = 5
MIN_TERM_LENGTH = 4
MIN_SHARED_TERMS = 2
TITLE_TAG_WEIGHT = 3
SUMMARY_WEIGHT = 1
_STOPWORDS = frozenset(
    {
        "about", "also", "been", "does", "from", "have", "into", "just", "more", "most", "much", "only",
        "other", "over", "some", "such", "than", "that", "their", "them", "then", "there", "these",
        "they", "this", "those", "very", "were", "what", "when", "where", "which", "while", "will",
        "with", "would", "your",
    }
)
_TERM = re.compile("[a-z0-9]+")


def _call_number(seq: int) -> str:
    return f"KAT-{seq:03d}"


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _row_to_card(row) -> LibraryCard:
    return LibraryCard.model_validate_json(row["data"])


def _insert_card(draft: LibraryCardDraft) -> LibraryCard:
    card_id = str(uuid.uuid4())
    created_at = datetime.now(UTC).isoformat()
    tags = list(draft.tags)
    with closing(connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO cards (id, mode, source_type, title, summary, tags, created_at, data) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (card_id, draft.mode, draft.source_type, draft.title, draft.summary, json.dumps(tags), created_at, ""),
        )
        card = LibraryCard(
            **draft.model_dump(),
            id=card_id,
            call_number=_call_number(cursor.lastrowid),
            created_at=created_at,
        )
        connection.execute("UPDATE cards SET data = ? WHERE id = ?", (card.model_dump_json(), card_id))
        connection.executemany(
            "INSERT OR IGNORE INTO card_tags (card_id, tag) VALUES (?, ?)",
            [(card_id, tag.lower()) for tag in tags],
        )
    return card


def _get_card(card_id: str) -> LibraryCard | None:
    with closing(connect()) as connection:
        row = connection.execute("SELECT data FROM cards WHERE id = ?", (card_id,)).fetchone()
    return _row_to_card(row) if row else None


def _list_cards(mode: str | None, source_type: str | None, q: str | None) -> list[LibraryCard]:
    clauses: list[str] = []
    params: list[str] = []
    if mode:
        clauses.append("mode = ?")
        params.append(mode)
    if source_type:
        clauses.append("source_type = ?")
        params.append(source_type)
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip().lower())}%"
        clauses.append(
            "(lower(title) LIKE ? ESCAPE '\\' OR lower(summary) LIKE ? ESCAPE '\\' OR lower(tags) LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with closing(connect()) as connection:
        rows = connection.execute(
            f"SELECT data FROM cards{where} ORDER BY created_at DESC, seq DESC",
            params,
        ).fetchall()
    return [_row_to_card(row) for row in rows]


def _related_ids(card_id: str) -> list[str]:
    with closing(connect()) as connection:
        rows = connection.execute(
            "SELECT other.card_id AS id, COUNT(*) AS overlap "
            "FROM card_tags AS mine JOIN card_tags AS other ON other.tag = mine.tag "
            "JOIN cards ON cards.id = other.card_id "
            "WHERE mine.card_id = ? AND other.card_id <> ? "
            "GROUP BY other.card_id ORDER BY overlap DESC, cards.seq DESC LIMIT ?",
            (card_id, card_id, MAX_RELATED),
        ).fetchall()
    return [row["id"] for row in rows]


def _terms(text: str) -> set[str]:
    return {term for term in _TERM.findall(text.lower()) if len(term) >= MIN_TERM_LENGTH and term not in _STOPWORDS}


def _find_related_for_text(text: str, limit: int, exclude_id: str | None) -> list[LibraryCard]:
    query_terms = _terms(text)
    if not query_terms or limit < 1:
        return []
    with closing(connect()) as connection:
        if exclude_id is None:
            rows = connection.execute(
                "SELECT title, summary, tags, data, seq FROM cards ORDER BY seq DESC"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT title, summary, tags, data, seq FROM cards WHERE id <> ? ORDER BY seq DESC",
                (exclude_id,),
            ).fetchall()
    scored: list[tuple[int, int, sqlite3.Row]] = []
    for row in rows:
        try:
            tag_text = " ".join(str(tag) for tag in json.loads(row["tags"]))
        except (TypeError, ValueError):
            tag_text = ""
        head_shared = query_terms & (_terms(row["title"]) | _terms(tag_text))
        summary_shared = (query_terms & _terms(row["summary"])) - head_shared
        if not head_shared or len(head_shared) + len(summary_shared) < MIN_SHARED_TERMS:
            continue
        score = len(head_shared) * TITLE_TAG_WEIGHT + len(summary_shared) * SUMMARY_WEIGHT
        scored.append((score, row["seq"], row))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [_row_to_card(row) for _, _, row in scored[:limit]]


def _count() -> int:
    with closing(connect()) as connection:
        return connection.execute("SELECT COUNT(*) FROM cards").fetchone()[0]


def _set_audio_url(card_id: str, url: str) -> LibraryCard | None:
    with closing(connect()) as connection, connection:
        row = connection.execute("SELECT data FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            return None
        card = _row_to_card(row).model_copy(update={"audio_url": url})
        connection.execute("UPDATE cards SET data = ? WHERE id = ?", (card.model_dump_json(), card_id))
    return card


async def insert_card(draft: LibraryCardDraft) -> LibraryCard:
    """Store a draft and return the full card with its id, call number and creation time."""
    return await asyncio.to_thread(_insert_card, draft)


async def get_card(card_id: str) -> LibraryCard | None:
    return await asyncio.to_thread(_get_card, card_id)


async def list_cards(
    mode: str | None = None, source_type: str | None = None, q: str | None = None
) -> list[LibraryCard]:
    """Return cards newest first. q matches title, summary and tags, case-insensitively."""
    return await asyncio.to_thread(_list_cards, mode, source_type, q)


async def related_ids(card_id: str) -> list[str]:
    """Return up to 5 ids of other cards sharing a tag, most shared tags first."""
    return await asyncio.to_thread(_related_ids, card_id)


async def find_related_for_text(text: str, limit: int = 2, exclude_id: str | None = None) -> list[LibraryCard]:
    """Return up to ``limit`` cards about the same subject as ``text``, best match first.

    Terms are lowercase letters and digits of length 4 or more, minus common stopwords. A card
    qualifies when it shares at least 2 distinct terms with the text and at least one of them is in
    its title or tags. Title and tag terms score 3, summary terms 1.
    """
    return await asyncio.to_thread(_find_related_for_text, text, limit, exclude_id)


async def count() -> int:
    return await asyncio.to_thread(_count)


async def set_audio_url(card_id: str, url: str) -> LibraryCard | None:
    """Persist the narration URL. Returns the updated card, or None when the id is unknown."""
    return await asyncio.to_thread(_set_audio_url, card_id, url)
