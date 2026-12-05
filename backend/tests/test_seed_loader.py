import json
import tempfile
from pathlib import Path

import pytest

from src.models.card_models import ExplanationSections, LibraryCardDraft
from src.resources.db import card_repository
from src.resources.seed import seed_loader


@pytest.fixture(autouse=True)
def database(monkeypatch):
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        yield Path(directory)


def make_draft(title):
    return LibraryCardDraft(
        mode="explain",
        source_type="text",
        source_label="Pasted text",
        title=title,
        tags=["biology", "plants"],
        summary="Plants make sugar.",
        explanation_sections=ExplanationSections(
            mental_model="A solar kitchen.",
            deep_dive="Light reactions then the Calvin cycle.",
            nuances_and_misconceptions="Plants also respire.",
            curiosity_prompt="Why are leaves green?",
        ),
    )


def write_seed(directory: Path, entries: list) -> Path:
    path = directory / "seed_cards.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def seed_entries(*titles):
    return [make_draft(title).model_dump(mode="json") for title in titles]


async def test_empty_library_gets_seed_entries(database):
    path = write_seed(database, seed_entries("One", "Two"))

    inserted = await seed_loader.load_if_empty(path)

    assert inserted == 2
    titles = {card.title for card in await card_repository.list_cards()}
    assert titles == {"One", "Two"}


async def test_non_empty_library_is_unchanged(database):
    await card_repository.insert_card(make_draft("Existing"))
    path = write_seed(database, seed_entries("One", "Two"))

    inserted = await seed_loader.load_if_empty(path)

    assert inserted == 0
    cards = await card_repository.list_cards()
    assert [card.title for card in cards] == ["Existing"]


async def test_invalid_entry_is_skipped_and_valid_ones_load(database):
    entries = seed_entries("One") + [{"title": "Broken"}] + seed_entries("Two")
    path = write_seed(database, entries)

    inserted = await seed_loader.load_if_empty(path)

    assert inserted == 2
    titles = {card.title for card in await card_repository.list_cards()}
    assert titles == {"One", "Two"}


async def test_missing_or_malformed_file_loads_nothing(database):
    bad = database / "bad.json"
    bad.write_text("{not json", encoding="utf-8")

    assert await seed_loader.load_if_empty(database / "missing.json") == 0
    assert await seed_loader.load_if_empty(bad) == 0
    assert await card_repository.count() == 0


async def test_bundled_seed_file_is_valid():
    entries = json.loads(seed_loader.SEED_FILE.read_text(encoding="utf-8"))

    assert isinstance(entries, list)
    for entry in entries:
        LibraryCardDraft.model_validate(entry)
