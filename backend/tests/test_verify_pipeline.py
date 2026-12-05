import pytest

from src.resources.clients import nebius_client, tavily_client
from src.resources.errors import UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.pipelines import library_context, verify_pipeline

REAL_COLLECT = library_context.collect


@pytest.fixture(autouse=True)
def no_library(monkeypatch):
    """By default the library has nothing related; tests that need library sources override this."""

    async def empty(texts, limit_cards=2, limit_citations=4):
        return []

    monkeypatch.setattr(library_context, "collect", empty)


SOURCE = ExtractedSource(text="Some text with claims.", label="notes.txt", source_type="text")


def _result(n: int) -> dict:
    return {
        "title": f"Title {n}",
        "url": f"https://site{n}.org/page",
        "domain": f"site{n}.org",
        "snippet": f"Snippet {n}",
    }


def _judgment(claims: list[dict], overall: str = "VERIFIED") -> dict:
    return {
        "title": "Card title",
        "tags": ["alpha", "beta"],
        "summary": "A summary.",
        "verification_report": {
            "overall_verdict": overall,
            "confidence_note": "Fairly sure.",
            "claims": claims,
            "missing_context": "Nothing major.",
        },
    }


def _claim(text: str, verdict: str, ids: list[int]) -> dict:
    return {"claim": text, "verdict": verdict, "explanation": "because", "citation_ids": ids}


class Fakes:
    def __init__(self, monkeypatch, claims, judgment, search):
        self.chat_calls: list[tuple] = []
        self.search_calls: list[tuple] = []
        self._claims = claims
        self._judgment = judgment
        self._search = search
        monkeypatch.setattr(nebius_client, "chat_json", self.chat_json)
        monkeypatch.setattr(tavily_client, "search", self.search)

    async def chat_json(self, system, user, schema_name, schema):
        self.chat_calls.append((schema_name, user))
        if schema_name == "verify_claims":
            return {"claims": self._claims}
        return self._judgment

    async def search(self, query, max_results=5):
        self.search_calls.append((query, max_results))
        return self._search(query)


async def test_claims_are_capped_at_five(monkeypatch):
    claims = [f"claim {i}" for i in range(6)]
    fakes = Fakes(monkeypatch, claims, _judgment([_claim("claim 0", "VERIFIED", [1])]), lambda q: [_result(1)])
    await verify_pipeline.run(SOURCE, lambda step: None)
    assert [q for q, _ in fakes.search_calls] == claims[:5]
    assert all(max_results == 5 for _, max_results in fakes.search_calls)
    judgment_prompt = fakes.chat_calls[-1][1]
    assert "5. claim 4" in judgment_prompt
    assert "claim 5" not in judgment_prompt


async def test_cited_ids_that_exist_are_kept(monkeypatch):
    judgment = _judgment([_claim("c1", "VERIFIED", [1, 2]), _claim("c2", "DISPUTED", [2])], overall="DISPUTED")
    Fakes(monkeypatch, ["c1", "c2"], judgment, lambda q: [_result(1), _result(2)])
    draft = await verify_pipeline.run(SOURCE, lambda step: None)
    report = draft.verification_report
    assert [c.citation_ids for c in report.claims] == [[1, 2], [2]]
    assert [c.verdict for c in report.claims] == ["VERIFIED", "DISPUTED"]
    assert report.overall_verdict == "DISPUTED"
    assert [c.id for c in draft.citations] == [1, 2]


async def test_nonexistent_citation_id_makes_claim_unverified(monkeypatch):
    judgment = _judgment([_claim("c1", "VERIFIED", [9])])
    Fakes(monkeypatch, ["c1"], judgment, lambda q: [_result(1)])
    draft = await verify_pipeline.run(SOURCE, lambda step: None)
    claim = draft.verification_report.claims[0]
    assert claim.verdict == "UNVERIFIED"
    assert claim.citation_ids == []
    assert draft.verification_report.overall_verdict == "UNVERIFIED"


async def test_zero_search_results_gives_unverified_card(monkeypatch):
    # Even if the model claims otherwise, no evidence means UNVERIFIED with no citations.
    judgment = _judgment([_claim("c1", "VERIFIED", [1])], overall="VERIFIED")
    Fakes(monkeypatch, ["c1", "c2"], judgment, lambda q: [])
    draft = await verify_pipeline.run(SOURCE, lambda step: None)
    report = draft.verification_report
    assert draft.citations == []
    assert report.overall_verdict == "UNVERIFIED"
    assert [c.claim for c in report.claims] == ["c1", "c2"]
    assert all(c.verdict == "UNVERIFIED" and c.citation_ids == [] for c in report.claims)


async def test_urls_are_deduplicated_and_numbered_from_one(monkeypatch):
    shared = _result(1)
    results = {"c1": [shared, _result(2)], "c2": [dict(shared), _result(3)]}
    fakes = Fakes(monkeypatch, ["c1", "c2"], _judgment([_claim("c1", "VERIFIED", [3])]), lambda q: results[q])
    draft = await verify_pipeline.run(SOURCE, lambda step: None)
    assert [(c.id, c.url) for c in draft.citations] == [
        (1, "https://site1.org/page"),
        (2, "https://site2.org/page"),
        (3, "https://site3.org/page"),
    ]
    prompt = fakes.chat_calls[-1][1]
    assert prompt.index("[3] Title 3") > prompt.index("[2] Title 2") > prompt.index("[1] Title 1")


async def test_draft_is_verify_mode_with_report(monkeypatch):
    Fakes(monkeypatch, ["c1"], _judgment([_claim("c1", "VERIFIED", [1])]), lambda q: [_result(1)])
    draft = await verify_pipeline.run(SOURCE, lambda step: None)
    assert draft.mode == "verify"
    assert draft.verification_report is not None
    assert draft.explanation_sections is None
    assert draft.source_type == "text"
    assert draft.source_label == "notes.txt"
    assert draft.title == "Card title"
    assert draft.tags == ["alpha", "beta"]


async def test_steps_reported_in_order_with_sync_callback(monkeypatch):
    Fakes(monkeypatch, ["c1"], _judgment([_claim("c1", "VERIFIED", [1])]), lambda q: [_result(1)])
    steps: list[str] = []
    await verify_pipeline.run(SOURCE, steps.append)
    assert steps == ["extracting_claims", "consulting_archives", "weighing_evidence"]


async def test_steps_reported_in_order_with_async_callback(monkeypatch):
    Fakes(monkeypatch, ["c1"], _judgment([_claim("c1", "VERIFIED", [1])]), lambda q: [_result(1)])
    steps: list[str] = []

    async def report_step(step: str) -> None:
        steps.append(step)

    await verify_pipeline.run(SOURCE, report_step)
    assert steps == ["extracting_claims", "consulting_archives", "weighing_evidence"]


async def test_no_claims_raises_upstream_error(monkeypatch):
    Fakes(monkeypatch, [], _judgment([]), lambda q: [])
    steps: list[str] = []
    with pytest.raises(UpstreamError) as exc_info:
        await verify_pipeline.run(SOURCE, steps.append)
    assert exc_info.value.service == "nebius"
    assert exc_info.value.message == "No checkable claims found"
    assert steps == ["extracting_claims"]


async def test_invalid_judgment_raises_upstream_error(monkeypatch):
    Fakes(monkeypatch, ["c1"], {"title": "t", "tags": [], "summary": "s"}, lambda q: [_result(1)])
    with pytest.raises(UpstreamError):
        await verify_pipeline.run(SOURCE, lambda step: None)


def _library_hit(url: str) -> dict:
    return {"title": "Lib", "url": url, "domain": "lib.org", "snippet": f"From your library (KAT-004): {url}"}


async def test_library_sources_follow_web_sources_and_search_still_runs(monkeypatch):
    seen = []

    async def collect(texts, limit_cards=2, limit_citations=4):
        seen.append(texts)
        return [_library_hit("https://site1.org/page"), _library_hit("https://lib.org/9")]

    monkeypatch.setattr(library_context, "collect", collect)
    judgment = _judgment([_claim("c1", "VERIFIED", [1, 3])])
    fakes = Fakes(monkeypatch, ["c1", "c2"], judgment, lambda q: [_result(1) if q == "c1" else _result(2)])

    draft = await verify_pipeline.run(SOURCE, lambda step: None)

    assert seen == [["c1", "c2"]]
    assert [q for q, _ in fakes.search_calls] == ["c1", "c2"]
    assert [c.id for c in draft.citations] == [1, 2, 3]
    assert [c.url for c in draft.citations] == ["https://site1.org/page", "https://site2.org/page", "https://lib.org/9"]
    assert draft.citations[2].snippet.startswith("From your library (KAT-004)")
    assert "[3] Lib" in fakes.chat_calls[-1][1]


async def test_library_failure_does_not_break_the_run(monkeypatch):
    async def explode(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(library_context, "collect", REAL_COLLECT)
    monkeypatch.setattr(library_context.card_repository, "find_related_for_text", explode)
    Fakes(monkeypatch, ["c1"], _judgment([_claim("c1", "VERIFIED", [1])]), lambda q: [_result(1)])

    draft = await verify_pipeline.run(SOURCE, lambda step: None)

    assert [c.url for c in draft.citations] == ["https://site1.org/page"]
    assert draft.verification_report.claims[0].verdict == "VERIFIED"


async def test_library_sources_never_stand_in_for_missing_web_sources(monkeypatch):
    async def collect(texts, limit_cards=2, limit_citations=4):
        return [_library_hit("https://lib.org/9")]

    monkeypatch.setattr(library_context, "collect", collect)
    Fakes(monkeypatch, ["c1"], _judgment([_claim("c1", "VERIFIED", [1])]), lambda q: [])

    draft = await verify_pipeline.run(SOURCE, lambda step: None)

    assert draft.citations == []
    assert draft.verification_report.claims[0].verdict == "UNVERIFIED"


async def test_note_reaches_both_verify_prompts(monkeypatch):
    fakes = Fakes(monkeypatch, ["claim 0"], _judgment([_claim("claim 0", "VERIFIED", [1])]), lambda q: [_result(1)])
    await verify_pipeline.run(SOURCE, lambda step: None, note="Is the date right?")
    assert len(fakes.chat_calls) == 2
    assert all("<note>\nIs the date right?\n</note>" in user for _, user in fakes.chat_calls)


async def test_no_note_leaves_verify_prompts_without_a_note_block(monkeypatch):
    fakes = Fakes(monkeypatch, ["claim 0"], _judgment([_claim("claim 0", "VERIFIED", [1])]), lambda q: [_result(1)])
    await verify_pipeline.run(SOURCE, lambda step: None)
    assert all("<note>" not in user for _, user in fakes.chat_calls)
