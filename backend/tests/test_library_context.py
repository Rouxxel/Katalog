import pytest

from src.models.card_models import ExplanationSections, LibraryCard, SourceCitation
from src.resources.db import card_repository
from src.resources.pipelines import library_context


def make_card(call_number: str, urls: list[str], text: str = "GENERATED TEXT") -> LibraryCard:
    return LibraryCard(
        id=f"id-{call_number}",
        call_number=call_number,
        created_at="2026-12-05T10:00:00+00:00",
        mode="explain",
        source_type="text",
        source_label="Pasted text",
        title="Hydrofluoric acid",
        tags=["hydrofluoric acid", "toxicity"],
        summary=text,
        explanation_sections=ExplanationSections(
            mental_model=text, deep_dive=text, nuances_and_misconceptions=text, curiosity_prompt=text
        ),
        citations=[
            SourceCitation(id=i, title=f"Title {i}", url=url, domain="example.org", snippet=f"Snippet {i}")
            for i, url in enumerate(urls, start=1)
        ],
    )


@pytest.fixture
def lookup(monkeypatch):
    state = type("State", (), {})()
    state.cards = {}
    state.calls = []

    async def fake_find(text, limit=2, exclude_id=None):
        state.calls.append((text, limit))
        return state.cards.get(text, [])

    monkeypatch.setattr(card_repository, "find_related_for_text", fake_find)
    return state


async def test_citations_get_library_prefix(lookup):
    lookup.cards["topic"] = [make_card("KAT-007", ["https://a.org/1"])]

    result = await library_context.collect(["topic"])

    assert result == [
        {
            "title": "Title 1",
            "url": "https://a.org/1",
            "domain": "example.org",
            "snippet": "From your library (KAT-007): Snippet 1",
        }
    ]


async def test_never_returns_generated_text(lookup):
    lookup.cards["topic"] = [make_card("KAT-001", ["https://a.org/1"], text="SECRET VERDICT TEXT")]

    result = await library_context.collect(["topic"])

    assert "SECRET VERDICT TEXT" not in repr(result)


async def test_deduplicates_by_url_across_cards_and_texts(lookup):
    lookup.cards["one"] = [make_card("KAT-001", ["https://a.org/1", "https://b.org/2"])]
    lookup.cards["two"] = [make_card("KAT-002", ["https://b.org/2", "https://c.org/3"])]

    result = await library_context.collect(["one", "two"])

    assert [item["url"] for item in result] == ["https://a.org/1", "https://b.org/2", "https://c.org/3"]
    assert result[1]["snippet"].startswith("From your library (KAT-001): ")


async def test_citations_are_capped(lookup):
    lookup.cards["topic"] = [make_card("KAT-001", [f"https://a.org/{i}" for i in range(10)])]

    assert len(await library_context.collect(["topic"])) == 4
    assert len(await library_context.collect(["topic"], limit_citations=2)) == 2


async def test_cards_are_capped_and_the_same_card_is_used_once(lookup):
    cards = [make_card(f"KAT-00{i}", [f"https://s{i}.org/x"]) for i in range(1, 5)]
    lookup.cards["one"] = cards[:3]
    lookup.cards["two"] = [cards[0], cards[3]]

    result = await library_context.collect(["one", "two"], limit_cards=2)

    assert [item["url"] for item in result] == ["https://s1.org/x", "https://s2.org/x"]


async def test_lookup_error_returns_empty_list(monkeypatch):
    async def broken(text, limit=2, exclude_id=None):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(card_repository, "find_related_for_text", broken)

    assert await library_context.collect(["topic"]) == []


async def test_blank_texts_are_skipped(lookup):
    assert await library_context.collect(["", "   "]) == []
    assert lookup.calls == []
