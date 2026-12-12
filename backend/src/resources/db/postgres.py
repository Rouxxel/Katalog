"""Postgres operations for the public library. Every connection is transaction scoped."""

import os
from datetime import UTC
from threading import Lock
from uuid import UUID, uuid4

from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from src.models.card_models import LibraryCard, LibraryCardDraft

from .search import escape_like, terms

_pool = None
_pool_url = None
_pool_lock = Lock()


def runtime_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url and os.getenv("RENDER", "").lower() == "true":
        raise RuntimeError("DATABASE_URL is required on Render")
    return url


def connection_options(url):
    try:
        options = conninfo_to_dict(url)
    except Exception:
        # libpq may echo portions of malformed credentials in its parse diagnostics.
        raise ValueError("Invalid PostgreSQL connection settings") from None
    if options.get("host") not in (None, "", "localhost", "127.0.0.1", "::1"):
        if options.get("sslmode", "require") not in ("require", "verify-ca", "verify-full"):
            raise ValueError("Remote PostgreSQL connections require TLS")
        options.setdefault("sslmode", "require")
    return options


def connection():
    global _pool, _pool_url
    url = runtime_url()
    with _pool_lock:
        if _pool is None or _pool_url != url:
            if _pool:
                _pool.close()
            _pool = ConnectionPool(
                kwargs={**connection_options(url), "row_factory": dict_row},
                min_size=0,
                max_size=5,
                timeout=10,
                open=True,
            )
            _pool_url = url
        return _pool.connection()


def identifier(value):
    try:
        return UUID(str(value))
    except ValueError:
        return None


def as_card(row):
    if row is None:
        return None
    return LibraryCard.model_validate(
        {
            **row,
            "id": str(row["id"]),
            "call_number": f"KAT-{row['seq']:03d}",
            "created_at": row["created_at"].astimezone(UTC).isoformat(),
        }
    )


def write_card(db, draft: LibraryCardDraft, legacy: LibraryCard | None = None):
    columns = [
        "id",
        "mode",
        "research_depth",
        "source_type",
        "source_label",
        "title",
        "summary",
        "tags",
        "explanation_sections",
        "verification_report",
        "citations",
        "audio_url",
        "head_terms",
        "summary_terms",
        "folded_tags",
    ]
    record = draft.model_dump(mode="json")
    citation_ids = {c.id for c in draft.citations}
    if len(citation_ids) != len(draft.citations) or any(
        set(claim.citation_ids) - citation_ids for claim in getattr(draft.verification_report, "claims", [])
    ):
        raise ValueError("Invalid citation references")
    values = [
        UUID(legacy.id) if legacy else uuid4(),
        draft.mode,
        draft.research_depth,
        draft.source_type,
        draft.source_label,
        draft.title,
        draft.summary,
        draft.tags,
        Jsonb(record["explanation_sections"]) if draft.explanation_sections else None,
        Jsonb(record["verification_report"]) if draft.verification_report else None,
        Jsonb(record["citations"]),
        draft.audio_url,
        sorted(terms(draft.title + " " + " ".join(draft.tags))),
        sorted(terms(draft.summary)),
        sorted({tag.lower() for tag in draft.tags}),
    ]
    if legacy:
        columns.extend(("seq", "created_at"))
        values.extend((int(legacy.call_number.removeprefix("KAT-")), legacy.created_at))
    row = db.execute(
        f"INSERT INTO katalog.cards ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(values))}) RETURNING *",
        values,
    ).fetchone()
    return as_card(row)


def insert_card(draft, parent_id=None):
    with connection() as db:
        card = write_card(db, draft)
        if parent_id is not None:
            link(db, parent_id, card.id)
        return card


def get_card(card_id):
    with connection() as db:
        return as_card(db.execute("SELECT * FROM katalog.cards WHERE id=%s", (identifier(card_id),)).fetchone())


def list_cards(mode, source_type, q, limit, offset):
    filters, values = [], []
    for column, value in (("mode", mode), ("source_type", source_type)):
        if value:
            filters.append(f"{column}=%s")
            values.append(value)
    if q and q.strip():
        pattern = "%" + escape_like(q.strip()) + "%"
        filters.append("(title ILIKE %s OR summary ILIKE %s OR array_to_string(tags, ' ') ILIKE %s)")
        values.extend([pattern] * 3)
    where = (" WHERE " + " AND ".join(filters)) if filters else ""
    with connection() as db:
        rows = db.execute(
            "SELECT * FROM katalog.cards" + where + " ORDER BY created_at DESC, seq DESC LIMIT %s OFFSET %s",
            [*values, limit, offset],
        ).fetchall()
        return [as_card(row) for row in rows]


def related_ids(card_id):
    with connection() as db:
        rows = db.execute(
            """
            SELECT other.id FROM katalog.cards mine JOIN katalog.cards other
            ON mine.folded_tags && other.folded_tags AND mine.id <> other.id WHERE mine.id = %s
            ORDER BY cardinality(ARRAY(SELECT unnest(mine.folded_tags) INTERSECT
                SELECT unnest(other.folded_tags))) DESC,
                other.seq DESC LIMIT 5
        """,
            (identifier(card_id),),
        ).fetchall()
        return [str(row["id"]) for row in rows]


def find_related_for_text(text, limit, exclude_id):
    keys = sorted(terms(text))
    if len(keys) < 2 or limit <= 0:
        return []
    with connection() as db:
        rows = db.execute(
            """
            SELECT c.* FROM katalog.cards c
            CROSS JOIN LATERAL (SELECT cardinality(ARRAY(SELECT unnest(c.head_terms) INTERSECT
                SELECT unnest(%s::text[]))) AS head,
                cardinality(ARRAY(SELECT unnest(c.summary_terms) INTERSECT SELECT unnest(%s::text[])
                    EXCEPT SELECT unnest(c.head_terms))) AS body) matches
            WHERE c.head_terms && %s::text[] AND c.id IS DISTINCT FROM %s::uuid AND head + body >= 2
            ORDER BY head * 3 + body DESC, c.seq DESC LIMIT %s
        """,
            (keys, keys, keys, identifier(exclude_id), limit),
        ).fetchall()
        return [as_card(row) for row in rows]


def count():
    with connection() as db:
        return db.execute("SELECT count(*) AS n FROM katalog.cards").fetchone()["n"]


def set_audio_url(card_id, url):
    with connection() as db:
        return as_card(
            db.execute(
                "UPDATE katalog.cards SET audio_url=%s WHERE id=%s RETURNING *", (url, identifier(card_id))
            ).fetchone()
        )


def link(db, parent_id, result_id):
    parent, result = identifier(parent_id), identifier(result_id)
    # Serialize graph mutations so opposite edges cannot both pass the cycle check.
    db.execute("SELECT pg_advisory_xact_lock(307192, 2)")
    exists = db.execute("SELECT count(*) AS n FROM katalog.cards WHERE id IN (%s,%s)", (parent, result)).fetchone()
    if exists["n"] != 2:
        raise ValueError("Follow-ups require two different, existing books")
    cycle = db.execute(
        """
        WITH RECURSIVE descendants(id) AS (
            VALUES (%s::uuid) UNION SELECT f.result_id FROM katalog.card_followups f
                JOIN descendants d ON f.parent_id=d.id
        ) SELECT 1 FROM descendants WHERE id=%s
    """,
        (result, parent),
    ).fetchone()
    if cycle:
        raise ValueError("A follow-up cannot create a cycle")
    db.execute(
        "INSERT INTO katalog.card_followups (parent_id,result_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        (parent, result),
    )


def link_followup(parent_id, result_id):
    with connection() as db:
        link(db, parent_id, result_id)


def is_followup(parent_id, result_id):
    with connection() as db:
        return bool(
            db.execute(
                "SELECT 1 FROM katalog.card_followups WHERE parent_id=%s AND result_id=%s",
                (identifier(parent_id), identifier(result_id)),
            ).fetchone()
        )


def list_followups(parent_id, limit, offset):
    with connection() as db:
        rows = db.execute(
            """
            SELECT c.* FROM katalog.card_followups f JOIN katalog.cards c ON c.id=f.result_id
            WHERE parent_id=%s ORDER BY f.created_at, f.result_id LIMIT %s OFFSET %s
        """,
            (identifier(parent_id), limit, offset),
        ).fetchall()
        return [as_card(row) for row in rows]


def seed_if_empty(drafts):
    with connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(307192, 3)")
        if db.execute("SELECT 1 FROM katalog.cards LIMIT 1").fetchone():
            return 0
        for draft in drafts:
            write_card(db, draft)
        return len(drafts)


def ensure_public_seeds(drafts):
    """Fill missing bundled specimens, including after an opt-in historical import."""
    inserted = 0
    with connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(307192, 3)")
        for draft in drafts:
            rows = db.execute("SELECT * FROM katalog.cards WHERE title=%s AND mode=%s", (draft.title, draft.mode))
            public = draft.model_dump(exclude={"audio_url"})
            if any(as_card(row).model_dump(exclude={"audio_url", "id", "created_at", "call_number"}) == public
                   for row in rows):
                continue
            write_card(db, draft)
            inserted += 1
    return inserted


def close_pool():
    global _pool, _pool_url
    with _pool_lock:
        if _pool:
            _pool.close()
        _pool = _pool_url = None
