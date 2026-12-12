"""SQLite storage for local development and legacy data compatibility."""

# Native imports
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime

# Other files imports
from src.models.card_models import LibraryCard, LibraryCardDraft
from src.resources.db.database import connect
from src.resources.db.search import escape_like, terms

MAX_RELATED = 5
MIN_SHARED_TERMS = 2
TITLE_TAG_WEIGHT = 3
SUMMARY_WEIGHT = 1


def _call_number(seq: int) -> str:
    return f"KAT-{seq:03d}"


def _row_to_card(row) -> LibraryCard:
    return LibraryCard.model_validate_json(row["data"])


def _write_card(connection, draft: LibraryCardDraft) -> LibraryCard:
    card_id = str(uuid.uuid4())
    created_at = datetime.now(UTC).isoformat()
    tags = list(draft.tags)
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


def get_card(card_id: str) -> LibraryCard | None:
    with closing(connect()) as connection:
        row = connection.execute("SELECT data FROM cards WHERE id = ?", (card_id,)).fetchone()
    return _row_to_card(row) if row else None


def list_cards(mode, source_type, q, limit, offset) -> list[LibraryCard]:
    clauses: list[str] = []
    params: list[str] = []
    if mode:
        clauses.append("mode = ?")
        params.append(mode)
    if source_type:
        clauses.append("source_type = ?")
        params.append(source_type)
    if q and q.strip():
        pattern = f"%{escape_like(q.strip().lower())}%"
        clauses.append(
            "(lower(title) LIKE ? ESCAPE '\\' OR lower(summary) LIKE ? ESCAPE '\\' OR lower(tags) LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with closing(connect()) as connection:
        rows = connection.execute(
            f"SELECT data FROM cards{where} ORDER BY created_at DESC, seq DESC LIMIT ? OFFSET ?",
            [*params, -1 if limit is None else limit, offset],
        ).fetchall()
    return [_row_to_card(row) for row in rows]


def related_ids(card_id: str) -> list[str]:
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


def find_related_for_text(text: str, limit: int, exclude_id: str | None) -> list[LibraryCard]:
    query_terms = terms(text)
    if not query_terms or limit < 1:
        return []
    with closing(connect()) as connection:
        if exclude_id is None:
            rows = connection.execute("SELECT title, summary, tags, data, seq FROM cards ORDER BY seq DESC").fetchall()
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
        head_shared = query_terms & (terms(row["title"]) | terms(tag_text))
        summary_shared = (query_terms & terms(row["summary"])) - head_shared
        if not head_shared or len(head_shared) + len(summary_shared) < MIN_SHARED_TERMS:
            continue
        score = len(head_shared) * TITLE_TAG_WEIGHT + len(summary_shared) * SUMMARY_WEIGHT
        scored.append((score, row["seq"], row))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [_row_to_card(row) for _, _, row in scored[:limit]]


def count() -> int:
    with closing(connect()) as connection:
        return connection.execute("SELECT COUNT(*) FROM cards").fetchone()[0]


def set_audio_url(card_id: str, url: str) -> LibraryCard | None:
    with closing(connect()) as connection, connection:
        row = connection.execute("SELECT data FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            return None
        card = _row_to_card(row).model_copy(update={"audio_url": url})
        connection.execute("UPDATE cards SET data = ? WHERE id = ?", (card.model_dump_json(), card_id))
    return card


def insert_card(draft, parent_id=None):
    with closing(connect()) as db, db:
        card = _write_card(db, draft)
        if parent_id is not None:
            _link(db, parent_id, card.id)
        return card


def seed_if_empty(drafts):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM cards LIMIT 1").fetchone():
            return 0
        for draft in drafts:
            _write_card(db, draft)
        return len(drafts)


def _link(db, parent_id, result_id):
    if db.execute("SELECT count(*) FROM cards WHERE id IN (?,?)", (parent_id, result_id)).fetchone()[0] != 2:
        raise ValueError("Follow-ups require two different, existing books")
    cycle = db.execute(
        """
        WITH RECURSIVE descendants(id) AS (
            VALUES (?) UNION SELECT f.result_id FROM card_followups f JOIN descendants d ON f.parent_id=d.id
        ) SELECT 1 FROM descendants WHERE id=?
    """,
        (result_id, parent_id),
    ).fetchone()
    if cycle:
        raise ValueError("A follow-up cannot create a cycle")
    db.execute("INSERT OR IGNORE INTO card_followups (parent_id,result_id) VALUES (?,?)", (parent_id, result_id))


def link_followup(parent_id, result_id):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _link(db, parent_id, result_id)


def is_followup(parent_id, result_id):
    with closing(connect()) as db:
        return bool(
            db.execute(
                "SELECT 1 FROM card_followups WHERE parent_id=? AND result_id=?", (parent_id, result_id)
            ).fetchone()
        )


def list_followups(parent_id, limit, offset):
    with closing(connect()) as db:
        rows = db.execute(
            """
            SELECT data FROM card_followups f JOIN cards c ON c.id=f.result_id WHERE f.parent_id=?
            ORDER BY f.created_at, f.rowid LIMIT ? OFFSET ?
        """,
            (parent_id, limit, offset),
        ).fetchall()
        return [_row_to_card(row) for row in rows]
