import pytest

from src.resources.errors import UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.pipelines import explain_pipeline, library_context

REAL_COLLECT = library_context.collect


def library_hit(url: str) -> dict:
    return {"title": "Lib", "url": url, "domain": "lib.org", "snippet": f"From your library (KAT-004): {url}"}


@pytest.fixture(autouse=True)
def no_library(monkeypatch):
    """By default the library has nothing related; tests that need library sources override this."""

    async def empty(texts, limit_cards=2, limit_citations=4):
        return []

    monkeypatch.setattr(library_context, "collect", empty)

def make_source() -> ExtractedSource:
    return ExtractedSource(text="Photosynthesis turns light into sugar.", label="notes.txt", source_type="text")


def hit(url: str, title: str = "T") -> dict:
    return {"title": title, "url": url, "domain": "example.org", "snippet": f"snippet for {url}"}


def synthesis(**overrides) -> dict:
    data = {
        "title": "Photosynthesis",
        "tags": ["Biology", "PLANTS"],
        "summary": "Plants make sugar from light [1].",
        "explanation_sections": {
            "mental_model": "A solar kitchen [1].",
            "deep_dive": "Chlorophyll absorbs light [2].",
            "nuances_and_misconceptions": "Not only leaves [1].",
            "curiosity_prompt": "What about algae?",
        },
    }
    data.update(overrides)
    return data


class Recorder:
    def __init__(self):
        self.calls: list[tuple] = []


@pytest.fixture
def patched(monkeypatch):
    """Patch both clients; returns state with recorded calls and settable results."""
    state = Recorder()
    state.topic = {"topic": "Photosynthesis", "search_queries": ["q1", "q2"]}
    state.synthesis = synthesis()
    state.search_results = {"q1": [hit("https://a.org/1"), hit("https://b.org/2")], "q2": [hit("https://c.org/3")]}
    state.events = []

    async def fake_chat_json(system, user, schema_name, schema):
        state.calls.append(("chat", schema_name, user))
        state.events.append(schema_name)
        return state.topic if schema_name == "explain_topic" else state.synthesis

    async def fake_search(query, max_results=5):
        state.calls.append(("search", query, max_results))
        return state.search_results.get(query, [])

    monkeypatch.setattr(explain_pipeline.nebius_client, "chat_json", fake_chat_json)
    monkeypatch.setattr(explain_pipeline.tavily_client, "search", fake_search)
    return state


async def test_builds_explain_draft(patched):
    steps: list[str] = []

    async def report(step):
        steps.append(step)
        patched.events.append(step)

    draft = await explain_pipeline.run(make_source(), report)

    assert draft.mode == "explain"
    assert draft.source_type == "text"
    assert draft.source_label == "notes.txt"
    assert draft.title == "Photosynthesis"
    assert draft.explanation_sections is not None
    assert draft.explanation_sections.deep_dive == "Chlorophyll absorbs light [2]."
    assert draft.verification_report is None
    assert [c.id for c in draft.citations] == [1, 2, 3]
    assert [c.url for c in draft.citations] == ["https://a.org/1", "https://b.org/2", "https://c.org/3"]
    assert draft.tags == ["biology", "plants"]
    assert ("search", "q1", 5) in patched.calls
    assert ("search", "q2", 5) in patched.calls
    assert steps == ["consulting_archives", "drafting_specimen"]
    # Steps are reported between the two LLM calls.
    assert patched.events == [
        "explain_topic",
        "consulting_archives",
        "drafting_specimen",
        "explain_synthesis",
    ]


async def test_sync_report_step_is_supported(patched):
    steps: list[str] = []
    await explain_pipeline.run(make_source(), steps.append)
    assert steps == ["consulting_archives", "drafting_specimen"]


async def test_duplicate_urls_are_collapsed(patched):
    patched.search_results = {
        "q1": [hit("https://a.org/1"), hit("https://b.org/2")],
        "q2": [hit("https://b.org/2"), hit("https://a.org/1"), hit("https://c.org/3")],
    }
    draft = await explain_pipeline.run(make_source(), lambda step: None)
    assert [c.url for c in draft.citations] == ["https://a.org/1", "https://b.org/2", "https://c.org/3"]
    assert [c.id for c in draft.citations] == [1, 2, 3]


async def test_synthesis_prompt_uses_citation_order(patched):
    await explain_pipeline.run(make_source(), lambda step: None)
    user = next(call[2] for call in patched.calls if call[:2] == ("chat", "explain_synthesis"))
    assert user.index("[1] ") < user.index("[2] ") < user.index("[3] ")
    assert user.index("https://a.org/1") < user.index("https://b.org/2") < user.index("https://c.org/3")


async def test_no_results_raises_upstream_error(patched):
    patched.search_results = {}
    steps: list[str] = []
    with pytest.raises(UpstreamError) as exc_info:
        await explain_pipeline.run(make_source(), steps.append)
    assert exc_info.value.service == "tavily"
    assert exc_info.value.message == "No sources found"
    assert steps == ["consulting_archives"]


async def test_unknown_citation_markers_are_removed(patched):
    patched.search_results = {"q1": [hit("https://a.org/1"), hit("https://b.org/2"), hit("https://c.org/3")]}
    patched.synthesis = synthesis(
        title="Photosynthesis [7]",
        summary="Plants use light [9] to make sugar [1].",
        explanation_sections={
            "mental_model": "Kitchen [2][9].",
            "deep_dive": "Light [3] and [4] matter.",
            "nuances_and_misconceptions": "Only leaves [0]?",
            "curiosity_prompt": "Why green?",
        },
    )
    draft = await explain_pipeline.run(make_source(), lambda step: None)
    assert len(draft.citations) == 3
    assert draft.title == "Photosynthesis"
    assert draft.summary == "Plants use light to make sugar [1]."
    sections = draft.explanation_sections
    assert sections.mental_model == "Kitchen [2]."
    assert sections.deep_dive == "Light [3] and matter."
    assert sections.nuances_and_misconceptions == "Only leaves?"


async def test_tags_are_lowercase_unique_and_bounded(patched):
    patched.synthesis = synthesis(tags=["A", "a", "B", "C", "D", "E", "F", "G"])
    draft = await explain_pipeline.run(make_source(), lambda step: None)
    assert draft.tags == ["a", "b", "c", "d", "e", "f"]


async def test_too_few_tags_are_padded(patched):
    patched.synthesis = synthesis(tags=["Biology"])
    draft = await explain_pipeline.run(make_source(), lambda step: None)
    assert len(draft.tags) == 2
    assert all(tag == tag.lower() for tag in draft.tags)


async def test_queries_are_capped_at_three(patched):
    patched.topic = {"topic": "T", "search_queries": ["q1", "q2", "q3", "q4"]}
    patched.search_results = {"q1": [hit("https://a.org/1")]}
    await explain_pipeline.run(make_source(), lambda step: None)
    searched = [call[1] for call in patched.calls if call[0] == "search"]
    assert searched == ["q1", "q2", "q3"]


async def test_lowercase_title_is_capitalized(patched):
    patched.synthesis = synthesis(title="how mRNA vaccines teach your body")
    draft = await explain_pipeline.run(make_source(), [].append)
    assert draft.title == "How mRNA vaccines teach your body"


async def test_library_sources_follow_web_sources_and_tavily_still_runs(patched, monkeypatch):
    seen_texts = []

    async def collect(texts, limit_cards=2, limit_citations=4):
        seen_texts.append(texts)
        return [library_hit("https://a.org/1"), library_hit("https://lib.org/9")]

    monkeypatch.setattr(library_context, "collect", collect)

    draft = await explain_pipeline.run(make_source(), lambda step: None)

    assert seen_texts == [["Photosynthesis"]]
    assert ("search", "q1", 5) in patched.calls
    assert ("search", "q2", 5) in patched.calls
    assert [c.id for c in draft.citations] == [1, 2, 3, 4]
    assert [c.url for c in draft.citations] == [
        "https://a.org/1",
        "https://b.org/2",
        "https://c.org/3",
        "https://lib.org/9",
    ]
    assert draft.citations[3].snippet.startswith("From your library (KAT-004)")
    synthesis_prompt = [call for call in patched.calls if call[:2] == ("chat", "explain_synthesis")][0][2]
    assert "[4] Lib" in synthesis_prompt


async def test_library_failure_does_not_break_the_run(patched, monkeypatch):
    async def explode(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(library_context, "collect", REAL_COLLECT)
    monkeypatch.setattr(library_context.card_repository, "find_related_for_text", explode)

    draft = await explain_pipeline.run(make_source(), lambda step: None)

    assert [c.url for c in draft.citations] == ["https://a.org/1", "https://b.org/2", "https://c.org/3"]

async def test_library_sources_alone_do_not_replace_missing_web_sources(patched, monkeypatch):
    async def collect(texts, limit_cards=2, limit_citations=4):
        return [library_hit("https://lib.org/9")]

    monkeypatch.setattr(library_context, "collect", collect)
    patched.search_results = {}

    with pytest.raises(UpstreamError):
        await explain_pipeline.run(make_source(), lambda step: None)


async def test_note_reaches_both_explain_prompts(patched):
    await explain_pipeline.run(make_source(), lambda step: None, note="Why does it need light?")
    users = [call[2] for call in patched.calls if call[0] == "chat"]
    assert len(users) == 2
    assert all("<note>\nWhy does it need light?\n</note>" in user for user in users)


async def test_no_note_leaves_explain_prompts_without_a_note_block(patched):
    await explain_pipeline.run(make_source(), lambda step: None)
    users = [call[2] for call in patched.calls if call[0] == "chat"]
    assert all("<note>" not in user for user in users)
