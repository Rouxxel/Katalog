import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import pytest

from src.models.card_models import ExplanationSections, LibraryCardDraft, SourceCitation
from src.resources.db import card_repository


@pytest.fixture(autouse=True)
def database(monkeypatch):
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        yield Path(directory) / "katalog.db"


def make_draft(title="Photosynthesis", tags=None, mode="explain", source_type="text", summary="Plants make sugar."):
    return LibraryCardDraft(
        mode=mode,
        source_type=source_type,
        source_label="Pasted text",
        title=title,
        tags=["biology", "plants"] if tags is None else tags,
        summary=summary,
        explanation_sections=ExplanationSections(
            mental_model="A solar kitchen.",
            deep_dive="Light reactions then the Calvin cycle.",
            nuances_and_misconceptions="Plants also respire.",
            curiosity_prompt="Why are leaves green?",
        ),
        citations=[
            SourceCitation(id=1, title="Source", url="https://example.org/a", domain="example.org", snippet="s")
        ],
    )


async def test_insert_assigns_sequential_call_numbers():
    first = await card_repository.insert_card(make_draft("One"))
    second = await card_repository.insert_card(make_draft("Two"))

    assert first.call_number == "KAT-001"
    assert second.call_number == "KAT-002"
    assert first.id != second.id
    assert first.created_at.endswith("+00:00")


async def test_round_trip_equality():
    stored = await card_repository.insert_card(make_draft())

    assert await card_repository.get_card(stored.id) == stored


async def test_get_card_unknown_id_returns_none():
    assert await card_repository.get_card("missing") is None


async def test_count():
    assert await card_repository.count() == 0
    await card_repository.insert_card(make_draft())
    assert await card_repository.count() == 1


async def test_list_cards_newest_first():
    first = await card_repository.insert_card(make_draft("One"))
    second = await card_repository.insert_card(make_draft("Two"))

    cards = await card_repository.list_cards()

    assert [card.id for card in cards] == [second.id, first.id]


async def test_filter_by_mode_and_source_type():
    explain_text = await card_repository.insert_card(make_draft("A", mode="explain", source_type="text"))
    verify_url = await card_repository.insert_card(make_draft("B", mode="verify", source_type="url"))
    explain_url = await card_repository.insert_card(make_draft("C", mode="explain", source_type="url"))

    assert {c.id for c in await card_repository.list_cards(mode="verify")} == {verify_url.id}
    assert {c.id for c in await card_repository.list_cards(source_type="url")} == {verify_url.id, explain_url.id}
    both = await card_repository.list_cards(mode="explain", source_type="text")
    assert [c.id for c in both] == [explain_text.id]


async def test_q_matches_title_summary_and_tag_case_insensitively():
    by_title = await card_repository.insert_card(make_draft("Quantum Computing", tags=["physics"], summary="x"))
    by_tag = await card_repository.insert_card(make_draft("Other", tags=["Cryptography"], summary="y"))
    by_summary = await card_repository.insert_card(make_draft("Third", tags=["misc"], summary="About volcanoes."))

    assert [c.id for c in await card_repository.list_cards(q="QUANTUM")] == [by_title.id]
    assert [c.id for c in await card_repository.list_cards(q="cryptography")] == [by_tag.id]
    assert [c.id for c in await card_repository.list_cards(q="Volcano")] == [by_summary.id]
    assert await card_repository.list_cards(q="nothing-matches") == []


async def test_q_with_quote_and_sql_characters_is_harmless():
    stored = await card_repository.insert_card(make_draft("It's fine"))

    for hostile in ["'", "'; DROP TABLE cards; --", '" OR 1=1 --', "%", "_", "\\"]:
        assert await card_repository.list_cards(q=hostile) in ([], [stored])

    assert [c.id for c in await card_repository.list_cards(q="it's")] == [stored.id]
    assert await card_repository.list_cards(q="%") == []
    assert await card_repository.count() == 1


async def test_related_ids_orders_by_overlap_and_excludes_self():
    base = await card_repository.insert_card(make_draft("Base", tags=["a", "b", "c"]))
    one = await card_repository.insert_card(make_draft("One", tags=["a", "z"]))
    three = await card_repository.insert_card(make_draft("Three", tags=["a", "b", "c"]))
    two = await card_repository.insert_card(make_draft("Two", tags=["b", "c"]))
    await card_repository.insert_card(make_draft("Unrelated", tags=["q"]))

    assert await card_repository.related_ids(base.id) == [three.id, two.id, one.id]


async def test_related_ids_caps_at_five():
    base = await card_repository.insert_card(make_draft("Base", tags=["shared"]))
    for index in range(7):
        await card_repository.insert_card(make_draft(f"Other {index}", tags=["shared"]))

    assert len(await card_repository.related_ids(base.id)) == 5


async def test_related_ids_for_card_without_tags_is_empty():
    card = await card_repository.insert_card(make_draft(tags=[]))

    assert await card_repository.related_ids(card.id) == []


async def test_set_audio_url_persists():
    stored = await card_repository.insert_card(make_draft())
    assert stored.audio_url is None

    await card_repository.set_audio_url(stored.id, f"/static/audio/{stored.id}.mp3")

    reloaded = await card_repository.get_card(stored.id)
    assert reloaded.audio_url == f"/static/audio/{stored.id}.mp3"
    assert (await card_repository.list_cards())[0].audio_url == reloaded.audio_url


async def test_schema_creation_is_idempotent_and_data_survives_reconnect(database):
    stored = await card_repository.insert_card(make_draft())

    assert await card_repository.get_card(stored.id) == stored
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 1


async def _hf_card():
    return await card_repository.insert_card(
        make_draft(
            "Hydrofluoric acid",
            tags=["hydrofluoric acid", "toxicity"],
            summary="A corrosive solution of hydrogen fluoride in water.",
        )
    )


async def test_find_related_does_not_match_a_different_acid():
    await _hf_card()

    assert await card_repository.find_related_for_text("hydrochloric acid") == []
    assert await card_repository.find_related_for_text("Is hydrochloric acid dangerous to drink?") == []


async def test_find_related_matches_same_subject():
    card = await _hf_card()

    found = await card_repository.find_related_for_text("hydrofluoric acid burns")

    assert [c.id for c in found] == [card.id]


async def test_find_related_one_generic_word_never_qualifies():
    await card_repository.insert_card(make_draft("Plants", tags=["biology"], summary="Plants make sugar."))

    assert await card_repository.find_related_for_text("plants") == []
    assert await card_repository.find_related_for_text("Which plants are tallest") == []


async def test_find_related_needs_a_title_or_tag_term():
    await card_repository.insert_card(
        make_draft("Photosynthesis", tags=["biology"], summary="Chlorophyll absorbs sunlight in leaves.")
    )

    assert await card_repository.find_related_for_text("chlorophyll absorbs sunlight") == []
    assert len(await card_repository.find_related_for_text("photosynthesis chlorophyll")) == 1


async def test_find_related_orders_best_first_and_respects_limit():
    weak = await card_repository.insert_card(
        make_draft("Volcano", tags=["geology"], summary="Magma erupts and lava flows.")
    )
    strong = await card_repository.insert_card(
        make_draft("Volcano eruption", tags=["magma", "lava"], summary="Eruption of lava.")
    )

    found = await card_repository.find_related_for_text("volcano eruption magma lava")
    assert [c.id for c in found] == [strong.id, weak.id]
    assert [c.id for c in await card_repository.find_related_for_text("volcano eruption magma lava", limit=1)] == [
        strong.id
    ]


async def test_find_related_exclude_id():
    card = await _hf_card()

    assert await card_repository.find_related_for_text("hydrofluoric acid burns", exclude_id=card.id) == []


async def test_find_related_safe_with_special_characters():
    await _hf_card()

    for text in ["'; DROP TABLE cards; --", "100% hydro_fluoric\\ \" acid", "", "   "]:
        assert await card_repository.find_related_for_text(text) == []
    assert await card_repository.count() == 1