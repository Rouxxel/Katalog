"""Apply versioned SQL or preview/import explicitly selected local SQLite books.

From backend/: python -m scripts.migrate apply
              python -m scripts.migrate preview /path/to/library.db [--id UUID ...]
              python -m scripts.migrate import /path/to/library.db --id UUID [--id UUID ...]
Apply migrations, preview and import selected books BEFORE the first API startup.
Startup recognizes matching imported samples and fills missing samples automatically.
If a previously published KAT number collides, the importer rolls back without renumbering books.
The preview prints public card fields locally. Review before selecting IDs to publish.
"""

import argparse
import hashlib
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from pydantic import ValidationError

from src.models.card_models import LibraryCard
from src.resources.db.postgres import as_card, connection_options, write_card
from src.resources.pipelines.publication import sanitize

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / "migrations"


def migrate(db):
    """Serialize concurrent runners; record each file and its digest in the same transaction."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(307192, 1)")
        db.execute("CREATE SCHEMA IF NOT EXISTS katalog")
        db.execute("""CREATE TABLE IF NOT EXISTS katalog.schema_migrations (
                   version text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())""")
        recorded = {
            row["version"]: row["checksum"]
            for row in db.execute("SELECT version, checksum FROM katalog.schema_migrations")
        }
        files = sorted(MIGRATIONS.glob("*.sql"))
        versions = [f.name for f in files]
        if not versions or not set(recorded).issubset(versions):
            raise ValueError("Missing migration files")
        for file in files:
            sql = file.read_text(encoding="utf-8-sig")
            digest = hashlib.sha256(sql.encode()).hexdigest()
            if file.name in recorded:
                if digest != recorded[file.name]:
                    raise ValueError(f"Changed migration: {file.name}")
                continue
            db.execute(sql)
            db.execute("INSERT INTO katalog.schema_migrations (version, checksum) VALUES (%s,%s)", (file.name, digest))


def public_legacy_book(book: LibraryCard) -> LibraryCard:
    # The preview must match what the approved import will actually publish.
    public = sanitize(book)
    return LibraryCard(**public.model_dump(), id=book.id, call_number=book.call_number, created_at=book.created_at)


def read_legacy(path, ids):
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    ids = list(dict.fromkeys(ids))
    with closing(sqlite3.connect(uri, uri=True)) as db:
        query = "SELECT data FROM cards"
        if ids:
            query += " WHERE id IN (" + ",".join("?" for _ in ids) + ")"
        books = [LibraryCard.model_validate_json(row[0]) for row in db.execute(query + " ORDER BY seq", ids)]
    if ids and set(ids) != {book.id for book in books}:
        raise ValueError("One or more selected IDs are missing")
    for book in books:
        if not re.fullmatch(r"KAT-[0-9]+", book.call_number) or datetime.fromisoformat(book.created_at).tzinfo is None:
            raise ValueError("Invalid legacy catalogue number or creation time")
    return [public_legacy_book(book) for book in books]


def import_books(db, books):
    inserted = 0
    with db.transaction():
        db.execute("LOCK TABLE katalog.cards IN EXCLUSIVE MODE")
        for original in books:
            book = public_legacy_book(original)
            existing = as_card(db.execute("SELECT * FROM katalog.cards WHERE id=%s", (book.id,)).fetchone())
            if existing:
                # Normalize timestamp spelling ('Z' versus '+00:00') for the comparison.
                displayed = {"created_at", "audio_url"}
                if datetime.fromisoformat(book.created_at) != datetime.fromisoformat(existing.created_at) or (
                    book.model_dump(exclude=displayed) != existing.model_dump(exclude=displayed)
                ):
                    raise ValueError(f"Conflicting data for {book.call_number}; import rolled back")
                continue
            seq = int(book.call_number.removeprefix("KAT-"))
            if db.execute("SELECT id FROM katalog.cards WHERE seq=%s", (seq,)).fetchone():
                raise ValueError(
                    f"{book.call_number} already belongs to another public book. Import rolled back. "
                    "On a new deployment, import approved books before the first API startup."
                )
            write_card(db, book, legacy=book)
            inserted += 1
        if inserted:
            db.execute("""SELECT setval('katalog.cards_seq_seq',
                greatest((SELECT max(seq) FROM katalog.cards),
                         (SELECT last_value FROM katalog.cards_seq_seq)), true)""")
    return inserted


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("apply")
    for name in ("preview", "import"):
        command = commands.add_parser(name)
        command.add_argument("file", type=Path)
        command.add_argument("--id", action="append", default=[], required=name == "import")
    args = parser.parse_args()
    if args.command != "apply":
        books = read_legacy(args.file, args.id)
        if args.command == "preview":
            for book in books:
                print(book.model_dump_json(indent=2))
            return
    load_dotenv(ROOT / "backend" / ".env")
    url = os.getenv("MIGRATION_DATABASE_URL")
    if not url:
        parser.error("MIGRATION_DATABASE_URL is required")
    with psycopg.connect(**connection_options(url), row_factory=dict_row) as db:
        if args.command == "apply":
            migrate(db)
            print("Migrations are current.")
        else:
            print(f"Inserted {import_books(db, books)} of {len(books)} reviewed books.")


if __name__ == "__main__":
    try:
        main()
    except (psycopg.Error, ValidationError):
        # Driver/validation details may contain credentials or unpublished legacy output.
        raise SystemExit("Database operation failed. Check the migration settings and selected books.") from None
