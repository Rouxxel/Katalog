"""Set TEST_DATABASE_URL to a local disposable *_test database with a CREATEDB test owner."""

import asyncio
import os
from contextlib import closing
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

from scripts.migrate import import_books, migrate, read_legacy
from src.models.card_models import LibraryCardDraft
from src.resources.db import card_repository as repo
from src.resources.db import database, postgres
from src.resources.seed import seed_loader


@pytest.fixture
def pg(monkeypatch):
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to opt into real Postgres tests")
    options = conninfo_to_dict(dsn)
    if options.get("host") not in {"localhost", "127.0.0.1", "::1"} or not options["dbname"].endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must name a local disposable *_test database")
    name = "katalog_test_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as maintenance:
        maintenance.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with psycopg.connect(**{**options, "dbname": name}, row_factory=dict_row, autocommit=True) as owner:
                migrate(owner)
                migrate(owner)
                monkeypatch.setenv("DATABASE_URL", make_conninfo(dsn, dbname=name, options="-c role=katalog_app"))
                yield owner
        finally:
            postgres.close_pool()
            maintenance.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def seed_draft(index=0):
    return LibraryCardDraft.model_validate(seed_loader._read_entries(seed_loader.SEED_FILE)[index])


async def test_public_card_contract_and_privileges(pg):
    loads = await asyncio.gather(seed_loader.load_if_empty(), seed_loader.load_if_empty())
    assert sorted(loads) == [0, 4]
    cards = await repo.list_cards()
    assert len(cards) == 4
    assert all(await asyncio.gather(*(exists(card) for card in cards)))
    assert await repo.get_card("invalid") is None
    assert await repo.list_cards(limit=2, offset=1) == cards[1:3]
    percent_matches = await repo.list_cards(q="%")
    assert percent_matches and len(percent_matches) < len(cards)
    assert all("%" in " ".join((c.title, c.summary, *c.tags)) for c in percent_matches)
    card = cards[-1]
    assert card in await repo.list_cards(mode=card.mode, q=card.title)
    assert card in await repo.find_related_for_text(card.title, limit=4)
    assert card.id not in await repo.related_ids(card.id)
    assert (await repo.set_audio_url(card.id, "/static/audio/test.mp3")).audio_url.endswith("test.mp3")
    assert not pg.execute("SELECT has_table_privilege('katalog_app','katalog.cards','DELETE') AS allowed").fetchone()[
        "allowed"
    ]
    with pytest.raises(psycopg.errors.InsufficientPrivilege), postgres.connection() as runtime:
        runtime.execute("UPDATE katalog.cards SET title='changed'")


async def exists(card):
    return card == await repo.get_card(card.id)


@pytest.mark.parametrize("dialect", ["sqlite", "postgres"])
async def test_transactional_followups(dialect, request, monkeypatch, tmp_path):
    if dialect == "postgres":
        request.getfixturevalue("pg")
    else:
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    parent = await repo.insert_card(seed_draft())
    children = await asyncio.gather(*(repo.insert_card(seed_draft(), parent.id) for _ in range(4)))
    assert len({c.call_number for c in children}) == 4
    await repo.link_followup(parent.id, children[0].id)
    assert await repo.is_followup(parent.id, children[0].id)
    page = await repo.list_followups(parent.id, 2)
    assert len(page) == 2
    assert len({c.id for c in page + await repo.list_followups(parent.id, 2, 2)}) == 4
    with pytest.raises(ValueError, match="cycle"):
        await repo.link_followup(children[0].id, parent.id)
    with pytest.raises(ValueError):
        await repo.insert_card(seed_draft(), "unknown")
    assert await repo.count() == 5


async def test_import_preserves_identity_and_sequence(pg, monkeypatch, tmp_path):
    file = tmp_path / "legacy.db"
    with monkeypatch.context() as local:
        local.setenv("DATABASE_URL", "")
        local.setenv("DATABASE_PATH", str(file))
        a = await repo.insert_card(seed_draft())
        b = await repo.insert_card(seed_draft(1))
        with closing(database.connect()) as db:
            assert db.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 2
    assert read_legacy(file, [b.id]) == [b]
    with pytest.raises(ValueError):
        read_legacy(file, ["missing"])
    books = read_legacy(file, [])
    assert import_books(pg, books) == 2
    assert import_books(pg, books) == 0
    assert await repo.get_card(a.id) == a
    assert await repo.get_card(b.id) == b
    assert (await repo.insert_card(seed_draft())).call_number == "KAT-003"
    with pytest.raises(ValueError, match="Conflicting"):
        import_books(pg, [b.model_copy(update={"title": "Different"})])


async def test_import_before_boot_fills_missing_seeds_and_protects_existing_numbers(pg, monkeypatch, tmp_path):
    with monkeypatch.context() as local:
        local.setenv("DATABASE_URL", "")
        local.setenv("DATABASE_PATH", str(tmp_path / "old.db"))
        old = await repo.insert_card(seed_draft())
    assert import_books(pg, [old]) == 1
    assert await seed_loader.load_if_empty() == 3
    assert await seed_loader.load_if_empty() == 0
    assert await repo.get_card(old.id) == old
    collision = old.model_copy(update={"id": str(uuid4())})
    with pytest.raises(ValueError, match="already belongs"):
        import_books(pg, [collision])
    assert await repo.count() == 4


async def test_hosted_startup_requires_database_url(monkeypatch):
    from main import app, lifespan

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        async with lifespan(app):
            pytest.fail("Hosted startup should require a database")


async def test_reject_dangling_claim_citation(pg):
    draft = next(seed_draft(i) for i in range(4) if seed_draft(i).verification_report)
    draft.verification_report.claims[0].citation_ids = [99999]
    with pytest.raises(ValueError, match="citation"):
        await repo.insert_card(draft)
    assert await repo.count() == 0
