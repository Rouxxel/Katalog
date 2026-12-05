from types import SimpleNamespace

import pytest
from tavily.errors import InvalidAPIKeyError

from src.resources.clients import tavily_client
from src.resources.errors import UpstreamError

FAKE_KEY = "tavily-test-key-1234567890"


class FakeTavily:
    def __init__(self, search_result=None, extract_result=None, error=None):
        self.search_result = search_result
        self.extract_result = extract_result
        self.error = error
        self.calls = []

    async def search(self, **kwargs):
        self.calls.append(("search", kwargs))
        if self.error:
            raise self.error
        return self.search_result

    async def extract(self, **kwargs):
        self.calls.append(("extract", kwargs))
        if self.error:
            raise self.error
        return self.extract_result


@pytest.fixture
def install(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", FAKE_KEY)
    holder = SimpleNamespace(init_kwargs=None)

    def _install(fake):
        def factory(**kwargs):
            holder.init_kwargs = kwargs
            return fake

        monkeypatch.setattr(tavily_client, "AsyncTavilyClient", factory)
        return holder

    return _install


async def test_search_maps_fields_and_derives_domain(install):
    fake = FakeTavily(
        search_result={
            "results": [
                {"title": "A", "url": "https://www.example.org/path?q=1", "content": "snippet a"},
                {"title": "B", "url": "https://docs.sub.test:8080/x", "content": "snippet b"},
            ]
        }
    )
    holder = install(fake)

    results = await tavily_client.search("kaizen", max_results=2)

    assert results == [
        {"title": "A", "url": "https://www.example.org/path?q=1", "domain": "example.org", "snippet": "snippet a"},
        {"title": "B", "url": "https://docs.sub.test:8080/x", "domain": "docs.sub.test", "snippet": "snippet b"},
    ]
    assert holder.init_kwargs == {"api_key": FAKE_KEY}
    assert fake.calls == [("search", {"query": "kaizen", "max_results": 2})]


async def test_search_defaults_to_five_results_and_handles_empty(install):
    fake = FakeTavily(search_result={"results": []})
    install(fake)

    assert await tavily_client.search("nothing") == []
    assert fake.calls[0][1]["max_results"] == 5


async def test_extract_maps_fields(install):
    fake = FakeTavily(extract_result={"results": [{"url": "https://a.test", "title": "T", "raw_content": "body text"}]})
    install(fake)

    result = await tavily_client.extract("https://a.test")

    assert result == {"title": "T", "text": "body text"}
    assert fake.calls == [("extract", {"urls": ["https://a.test"]})]


async def test_extract_without_results_raises(install):
    install(FakeTavily(extract_result={"results": [], "failed_results": [{"url": "https://a.test"}]}))

    with pytest.raises(UpstreamError) as exc_info:
        await tavily_client.extract("https://a.test")

    assert exc_info.value.service == "tavily"


async def test_sdk_failures_raise_upstream_error(install):
    install(FakeTavily(error=RuntimeError("boom")))

    with pytest.raises(UpstreamError) as search_error:
        await tavily_client.search("q")
    with pytest.raises(UpstreamError) as extract_error:
        await tavily_client.extract("https://a.test")

    assert search_error.value.service == "tavily"
    assert extract_error.value.service == "tavily"


async def test_missing_key_raises_without_leaking_values(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    monkeypatch.setenv("NEBIUS_API_KEY", FAKE_KEY)

    with pytest.raises(UpstreamError) as exc_info:
        await tavily_client.search("q")

    message = str(exc_info.value)
    assert "TAVILY_API_KEY" in message
    assert FAKE_KEY not in message


async def test_failure_is_logged_at_error_without_the_query(install, caplog):
    install(FakeTavily(error=RuntimeError("boom")))

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError):
        await tavily_client.search("private query words")

    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "service=tavily" in errors[0] and "error=RuntimeError" in errors[0] and "action=search" in errors[0]
    assert "private query words" not in caplog.text
    assert FAKE_KEY not in caplog.text


async def test_empty_extract_result_is_logged_as_warning(install, caplog):
    install(FakeTavily(extract_result={"results": []}))

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError):
        await tavily_client.extract("https://a.test")

    records = [record for record in caplog.records if "service=tavily" in record.getMessage()]
    assert [record.levelname for record in records] == ["WARNING"]
    assert "error=NoContent" in records[0].getMessage()


async def test_genuine_extract_failure_is_still_logged_as_error(install, caplog):
    install(FakeTavily(error=RuntimeError("boom")))

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError):
        await tavily_client.extract("https://a.test")

    records = [record for record in caplog.records if "service=tavily" in record.getMessage()]
    assert [record.levelname for record in records] == ["ERROR"]


async def test_rejected_key_names_the_variable(install, caplog):
    install(FakeTavily(error=InvalidAPIKeyError("Unauthorized: invalid API key")))

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError) as exc_info:
        await tavily_client.extract("https://a.test")

    assert "TAVILY_API_KEY" in exc_info.value.message
    assert FAKE_KEY not in exc_info.value.message
    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert "error=InvalidAPIKeyError" in errors[0]


async def test_search_passes_include_domains_when_given(install):
    fake = FakeTavily(search_result={"results": []})
    install(fake)

    await tavily_client.search("eli5 esotericism", include_domains=["reddit.com"])

    assert fake.calls == [
        ("search", {"query": "eli5 esotericism", "max_results": 5, "include_domains": ["reddit.com"]})
    ]


async def test_search_without_include_domains_sends_no_domain_filter(install):
    fake = FakeTavily(search_result={"results": []})
    install(fake)

    await tavily_client.search("kaizen")

    assert "include_domains" not in fake.calls[0][1]
