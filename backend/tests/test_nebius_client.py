from types import SimpleNamespace

import httpx
import openai
import pytest

from src.resources.clients import nebius_client
from src.resources.errors import UpstreamError

FAKE_KEY = "nebius-test-key-1234567890"
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


def _response(content, finish_reason="stop"):
    message = SimpleNamespace(content=content)
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=finish_reason)])


def _bad_request():
    request = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    return openai.BadRequestError("unsupported", response=httpx.Response(400, request=request), body=None)


class FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, tuple):
            return _response(*outcome)
        return _response(outcome)


@pytest.fixture
def fake_sdk(monkeypatch):
    monkeypatch.setenv("NEBIUS_API_KEY", FAKE_KEY)
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://nebius.test/v1/")
    monkeypatch.setenv("NEBIUS_MODEL", "test-model")
    holder = SimpleNamespace(completions=None, init_kwargs=None)

    def factory(**kwargs):
        holder.init_kwargs = kwargs
        return SimpleNamespace(chat=SimpleNamespace(completions=holder.completions))

    monkeypatch.setattr(nebius_client, "AsyncOpenAI", factory)
    return holder


async def test_returns_valid_json(fake_sdk):
    fake_sdk.completions = FakeCompletions(['{"ok": true}'])

    result = await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert result == {"ok": True}
    assert fake_sdk.init_kwargs == {"api_key": FAKE_KEY, "base_url": "https://nebius.test/v1/"}
    call = fake_sdk.completions.calls[0]
    assert call["model"] == "test-model"
    assert call["response_format"] == {"type": "json_object"}
    assert "JSON schema" in call["messages"][0]["content"]
    assert call["messages"][0]["content"].startswith("sys")


async def test_retries_in_schema_mode_after_invalid_json(fake_sdk):
    fake_sdk.completions = FakeCompletions(["not json", '{"ok": false}'])

    result = await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert result == {"ok": False}
    calls = fake_sdk.completions.calls
    assert [call["response_format"]["type"] for call in calls] == ["json_object", "json_schema"]
    assert calls[1]["response_format"]["json_schema"]["name"] == "verdict"
    assert calls[1]["response_format"]["json_schema"]["schema"] == SCHEMA


async def test_two_invalid_responses_raise_upstream_error(fake_sdk):
    fake_sdk.completions = FakeCompletions(["nope", "[1, 2]"])

    with pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert exc_info.value.service == "nebius"
    assert len(fake_sdk.completions.calls) == 2


async def test_falls_back_to_schema_when_json_object_rejected(fake_sdk):
    fake_sdk.completions = FakeCompletions([_bad_request(), '{"ok": true}'])

    result = await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert result == {"ok": True}
    calls = fake_sdk.completions.calls
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert calls[1]["response_format"]["type"] == "json_schema"


async def test_both_formats_rejected_raise_upstream_error(fake_sdk):
    fake_sdk.completions = FakeCompletions([_bad_request(), _bad_request()])

    with pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert exc_info.value.service == "nebius"
    assert len(fake_sdk.completions.calls) == 2


async def test_sdk_failure_raises_upstream_error(fake_sdk):
    request = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    fake_sdk.completions = FakeCompletions([openai.APIConnectionError(request=request)])

    with pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert exc_info.value.service == "nebius"


async def test_missing_key_raises_without_leaking_values(monkeypatch):
    monkeypatch.setenv("NEBIUS_API_KEY", "")
    monkeypatch.setenv("TAVILY_API_KEY", FAKE_KEY)

    with pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    message = str(exc_info.value)
    assert "NEBIUS_API_KEY" in message
    assert FAKE_KEY not in message

async def test_requests_default_max_tokens_and_temperature(fake_sdk, monkeypatch):
    monkeypatch.delenv("NEBIUS_MAX_TOKENS", raising=False)
    fake_sdk.completions = FakeCompletions(['{"ok": true}'])

    await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    call = fake_sdk.completions.calls[0]
    assert call["max_tokens"] == 4096
    assert call["temperature"] == 0.2


async def test_max_tokens_env_override(fake_sdk, monkeypatch):
    monkeypatch.setenv("NEBIUS_MAX_TOKENS", "1000")
    fake_sdk.completions = FakeCompletions(['{"ok": true}'])

    await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert fake_sdk.completions.calls[0]["max_tokens"] == 1000


async def test_parses_fenced_json(fake_sdk):
    fake_sdk.completions = FakeCompletions(['```json\n{"ok": true}\n```'])

    result = await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert result == {"ok": True}
    assert len(fake_sdk.completions.calls) == 1


async def test_parses_json_with_surrounding_prose(fake_sdk):
    text = 'Here is the verdict: {"ok": true, "note": "a } brace and \\" quote {"} Hope it helps.'
    fake_sdk.completions = FakeCompletions([text])

    result = await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert result == {"ok": True, "note": 'a } brace and " quote {'}
    assert len(fake_sdk.completions.calls) == 1


async def test_truncated_response_retries_in_schema_mode_without_more_tokens(fake_sdk, monkeypatch):
    monkeypatch.setenv("NEBIUS_MAX_TOKENS", "500")
    fake_sdk.completions = FakeCompletions([('{"ok": tr', "length"), ('{"ok": true}', "stop")])

    result = await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert result == {"ok": True}
    calls = fake_sdk.completions.calls
    assert [call["max_tokens"] for call in calls] == [500, 500]
    assert [call["response_format"]["type"] for call in calls] == ["json_object", "json_schema"]


async def test_two_truncated_responses_raise_length_error(fake_sdk):
    fake_sdk.completions = FakeCompletions([('{"ok": tr', "length"), ('{"ok": tru', "length")])

    with pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert exc_info.value.service == "nebius"
    assert "length" in str(exc_info.value) or "too long" in str(exc_info.value)
    assert len(fake_sdk.completions.calls) == 2



def _status_error(error_class, status):
    request = httpx.Request("POST", "https://nebius.test/v1/chat/completions")
    return error_class("rejected", response=httpx.Response(status, request=request), body=None)


def _error_lines(caplog, level):
    return [record.getMessage() for record in caplog.records if record.levelname == level]


async def test_model_not_found_names_the_variable_and_logs_once(fake_sdk, monkeypatch, caplog):
    monkeypatch.setenv("NEBIUS_MODEL", "wrong/model")
    fake_sdk.completions = FakeCompletions([_status_error(openai.NotFoundError, 404)])

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert exc_info.value.message == 'The nebius model "wrong/model" was not found. Check NEBIUS_MODEL.'
    assert len(fake_sdk.completions.calls) == 1
    errors = _error_lines(caplog, "ERROR")
    assert len(errors) == 1
    for field in ("service=nebius", "error=NotFoundError", "status=404", "model=wrong/model"):
        assert field in errors[0]


async def test_rejected_key_names_the_variable_without_the_key(fake_sdk, caplog):
    fake_sdk.completions = FakeCompletions([_status_error(openai.AuthenticationError, 401)])

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError) as exc_info:
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert "NEBIUS_API_KEY" in exc_info.value.message
    assert FAKE_KEY not in exc_info.value.message
    assert FAKE_KEY not in caplog.text
    assert "status=401" in _error_lines(caplog, "ERROR")[0]


async def test_retry_logs_warning_and_giving_up_logs_error(fake_sdk, caplog):
    fake_sdk.completions = FakeCompletions([_bad_request(), _bad_request()])

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError):
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    warnings = _error_lines(caplog, "WARNING")
    errors = _error_lines(caplog, "ERROR")
    assert len(warnings) == 1 and len(errors) == 1
    for line in (warnings[0], errors[0]):
        assert "service=nebius" in line and "error=BadRequestError" in line
        assert "status=400" in line and "model=test-model" in line


async def test_invalid_json_retry_is_logged_without_the_answer(fake_sdk, caplog):
    fake_sdk.completions = FakeCompletions(["secret model answer", "more secret answer"])

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError):
        await nebius_client.chat_json("sys", "usr", "verdict", SCHEMA)

    assert len(_error_lines(caplog, "WARNING")) == 1
    assert len(_error_lines(caplog, "ERROR")) == 1
    assert "secret" not in caplog.text
