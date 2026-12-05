import tempfile
from pathlib import Path

import pytest

from src.models.card_models import LibraryCardDraft
from src.resources.db import card_repository


@pytest.fixture(autouse=True)
def database(monkeypatch):
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        yield


def make_draft(title, mode="explain", source_type="text", tags=None, summary="A short summary."):
    return LibraryCardDraft(
        mode=mode,
        source_type=source_type,
        source_label="label",
        title=title,
        summary=summary,
        tags=tags or [],
    )


async def seed_cards():
    first = await card_repository.insert_card(make_draft("Black holes", tags=["space", "physics"]))
    second = await card_repository.insert_card(
        make_draft("Vaccine claims", mode="verify", source_type="url", tags=["health"])
    )
    third = await card_repository.insert_card(
        make_draft("Quantum basics", source_type="pdf", tags=["physics"], summary="Particles and waves.")
    )
    return first, second, third


async def test_list_is_empty_for_a_new_library(client):
    response = client.get("/api/library")

    assert response.status_code == 200
    assert response.json() == []


async def test_list_returns_cards_newest_first(client):
    first, second, third = await seed_cards()

    response = client.get("/api/library")

    assert response.status_code == 200
    assert [card["id"] for card in response.json()] == [third.id, second.id, first.id]
    assert response.json()[0]["call_number"] == "KAT-003"


async def test_list_filters_by_mode(client):
    _, second, _ = await seed_cards()

    response = client.get("/api/library", params={"mode": "verify"})

    assert [card["id"] for card in response.json()] == [second.id]


async def test_list_filters_by_source_type(client):
    _, _, third = await seed_cards()

    response = client.get("/api/library", params={"source_type": "pdf"})

    assert [card["id"] for card in response.json()] == [third.id]


async def test_list_filters_by_search_text(client):
    first, _, third = await seed_cards()

    by_tag = client.get("/api/library", params={"q": "physics"})
    by_summary = client.get("/api/library", params={"q": "WAVES"})

    assert [card["id"] for card in by_tag.json()] == [third.id, first.id]
    assert [card["id"] for card in by_summary.json()] == [third.id]


async def test_list_combines_filters(client):
    await seed_cards()

    response = client.get("/api/library", params={"mode": "verify", "q": "quantum"})

    assert response.json() == []


async def test_list_rejects_invalid_mode(client):
    assert client.get("/api/library", params={"mode": "summarize"}).status_code == 422


async def test_list_rejects_invalid_source_type(client):
    assert client.get("/api/library", params={"source_type": "video"}).status_code == 422


async def test_list_rejects_query_over_200_characters(client):
    assert client.get("/api/library", params={"q": "a" * 201}).status_code == 422


async def test_list_accepts_query_of_exactly_200_characters(client):
    assert client.get("/api/library", params={"q": "a" * 200}).status_code == 200


async def test_get_returns_card_and_related_ids(client):
    first, second, third = await seed_cards()

    response = client.get(f"/api/library/{first.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["card"]["id"] == first.id
    assert body["card"]["title"] == "Black holes"
    assert body["related_ids"] == [third.id]
    assert second.id not in body["related_ids"]


async def test_get_returns_empty_related_ids_when_nothing_is_shared(client):
    _, second, _ = await seed_cards()

    response = client.get(f"/api/library/{second.id}")

    assert response.status_code == 200
    assert response.json()["related_ids"] == []


async def test_get_unknown_id_returns_404(client):
    response = client.get("/api/library/does-not-exist")

    assert response.status_code == 404
    assert "detail" in response.json()
