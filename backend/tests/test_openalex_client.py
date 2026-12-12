"""OpenAlex Works tests using fixture responses and an in-process HTTP transport."""

from collections.abc import Callable

import httpx
import pytest

from src.resources.clients import openalex_client
from src.resources.errors import UpstreamError

FIXTURE_KEY = "fixture-key"
FIXTURE_QUERY = "signal strength on overcast days"


@pytest.fixture
def mock_works(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", FIXTURE_KEY)
    async_client = httpx.AsyncClient
    requests = []

    def install(handler: Callable[[httpx.Request], httpx.Response]):
        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return handler(request)

        transport = httpx.MockTransport(respond)
        monkeypatch.setattr(
            openalex_client.httpx, "AsyncClient", lambda **kwargs: async_client(transport=transport, **kwargs)
        )
        return requests

    return install


def _work(number, **changes):
    return {
        "id": f"https://openalex.org/W{number}",
        "title": f"Work {number}",
        "type": "article",
        "publication_year": 2024,
        "abstract_inverted_index": {"signal": [2], "Measured": [0], "the": [1], "at": [3], "noon.": [4]},
        **changes,
    }


async def test_search_ranks_relevance_then_publication_type_and_deduplicates_doi(mock_works):
    works = [
        _work(1, relevance_score=20, type="preprint"),
        _work(2, relevance_score=10, type="preprint", doi="http://dx.doi.org/10.1000/ALPHA"),
        _work(3, relevance_score=10, doi="DOI:10.1000/alpha"),
        _work(4, relevance_score=10, type="preprint"),
        _work(5, relevance_score=5, abstract_inverted_index=None),
        _work(6, relevance_score=50, is_retracted=True),
        _work(7, relevance_score=50, is_pulled=True),
        _work(8, relevance_score=50, title="Withdrawn: Preliminary results"),
        _work(9, relevance_score=4, doi="10.1000/alpha"),
        _work(10, relevance_score=1),
    ]
    works[2]["primary_location"] = {
        "landing_page_url": "https://www.journal.example/paper",
        "source": {"display_name": "Example Journal"},
    }
    requests = mock_works(lambda _: httpx.Response(200, json={"results": works}))

    results = await openalex_client.search(FIXTURE_QUERY, max_results=3)

    assert len(requests) == 1
    request = requests[0]
    assert request.method == "GET"
    assert str(request.url.copy_with(query=None)) == "https://api.openalex.org/works"
    assert request.url.params["search"] == FIXTURE_QUERY
    assert request.headers["Authorization"] == f"Bearer {FIXTURE_KEY}"
    assert FIXTURE_KEY not in str(request.url)
    assert {"is_retracted", "is_pulled", "abstract_inverted_index", "relevance_score"}.issubset(
        request.url.params["select"].split(",")
    )
    assert [item["title"] for item in results] == ["Work 1", "Work 3", "Work 4"]
    assert results[0]["publication_type"] == "preprint"
    assert results[1] == {
        "title": "Work 3",
        "doi": "10.1000/alpha",
        "url": "https://doi.org/10.1000/alpha",
        "domain": "doi.org",
        "publication_year": 2024,
        "publication_type": "article",
        "venue": "Example Journal",
        "snippet": "Measured the signal at noon.",
        "evidence_level": "abstract",
    }


async def test_search_normalizes_landing_page_urls_and_falls_back_to_openalex_id(mock_works):
    works = [
        _work(1, primary_location={"landing_page_url": "http://WWW.journal.example:80/paper#abstract"}),
        _work(2, primary_location={"landing_page_url": "https://www.journal.example/paper#full-text"}),
        _work(3, primary_location={"landing_page_url": "https://www.journal.example/private?token=opaque"}),
        _work(4, id="javascript:alert(1)", primary_location={"landing_page_url": "https://127.0.0.1/paper"}),
    ]
    mock_works(lambda _: httpx.Response(200, json={"results": works}))

    results = await openalex_client.search(FIXTURE_QUERY)

    assert [(item["url"], item["domain"]) for item in results] == [
        ("https://www.journal.example/paper", "journal.example"),
        ("https://openalex.org/W3", "openalex.org"),
    ]


@pytest.mark.parametrize("doi_ranks_first", [True, False])
async def test_search_deduplicates_doi_and_doi_less_records_with_the_same_landing_page(mock_works, doi_ranks_first):
    works = [
        _work(
            1,
            doi="10.1000/alpha",
            relevance_score=2 if doi_ranks_first else 1,
            primary_location={"landing_page_url": "http://WWW.journal.example:80/paper#abstract"},
        ),
        _work(
            2,
            relevance_score=1 if doi_ranks_first else 2,
            primary_location={"landing_page_url": "https://www.journal.example/paper"},
        ),
        _work(3, relevance_score=0),
    ]
    mock_works(lambda _: httpx.Response(200, json={"results": works}))

    results = await openalex_client.search(FIXTURE_QUERY)

    assert [item["title"] for item in results] == [f"Work {1 if doi_ranks_first else 2}", "Work 3"]
    assert results[0]["url"] == (
        "https://doi.org/10.1000/alpha" if doi_ranks_first else "https://www.journal.example/paper"
    )


async def test_search_limits_abstract_words_and_chars_and_handles_malformed_indices(mock_works):
    works = [
        None,
        _work(1, abstract_inverted_index={"x": list(range(1_000)), "ignored": [1_000_000, -1, True, "0"]}),
        _work(2, abstract_inverted_index={"longword": list(range(300))}),
        _work(3, abstract_inverted_index={"Beginning": [0], "later": [2]}),
        _work(4, abstract_inverted_index={"unusable": [99], "broken": None}),
        _work(5, abstract_inverted_index={".": [0]}),
    ]
    requests = mock_works(lambda _: httpx.Response(200, json={"results": works}))

    results = await openalex_client.search("x" * 5_000, max_results=500)

    assert len(requests[0].url.params["search"]) == 500
    assert requests[0].url.params["per_page"] == "50"
    assert [item["title"] for item in results] == ["Work 1", "Work 2", "Work 3"]
    assert results[0]["snippet"] == " ".join(["x"] * 300)
    assert results[1]["snippet"].endswith("longword")
    assert len(results[1]["snippet"]) <= 1_500
    assert results[2]["snippet"] == "Beginning"


async def test_search_empty_requests_do_not_call_openalex(mock_works):
    requests = mock_works(lambda _: pytest.fail("Unexpected provider request"))

    assert await openalex_client.search("   ") == []
    assert await openalex_client.search(FIXTURE_QUERY, max_results=0) == []
    assert requests == []


async def test_search_defaults_to_five_results_and_supports_empty_page(mock_works):
    mock_works(lambda _: httpx.Response(200, json={"results": [_work(n) for n in range(6)]}))
    assert len(await openalex_client.search(FIXTURE_QUERY)) == 5

    mock_works(lambda _: httpx.Response(200, json={"results": []}))
    assert await openalex_client.search(FIXTURE_QUERY) == []


async def test_missing_key_raises_without_calling_openalex(mock_works, monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY")
    mock_works(lambda _: pytest.fail("Unexpected provider request"))

    with pytest.raises(UpstreamError, match="OPENALEX_API_KEY") as error:
        await openalex_client.search(FIXTURE_QUERY)

    assert error.value.service == "openalex"


@pytest.mark.parametrize("status", [403, 429, 502, 200])
async def test_provider_failures_hide_credential_query_and_response_body(mock_works, caplog, status):
    mock_works(lambda _: httpx.Response(status, text=f"{FIXTURE_KEY} {FIXTURE_QUERY} opaque provider body"))

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError) as error:
        await openalex_client.search(FIXTURE_QUERY)

    assert error.value.service == "openalex"
    assert error.value.__context__ is None
    for value in (FIXTURE_KEY, FIXTURE_QUERY, "opaque provider body"):
        assert value not in str(error.value)
        assert value not in caplog.text


async def test_search_surfaces_transport_failure(mock_works):
    def timeout(request):
        raise httpx.ReadTimeout("Request details are private", request=request)

    mock_works(timeout)
    with pytest.raises(UpstreamError, match="temporarily unavailable"):
        await openalex_client.search(FIXTURE_QUERY)
