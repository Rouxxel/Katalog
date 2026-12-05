import httpx
import pytest

from src.resources.clients import elevenlabs_client
from src.resources.errors import UpstreamError

SECRET = "secret-key-value"


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", SECRET)
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice123")
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "tts-model")
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "stt-model")


def mock_http(monkeypatch, handler):
    """Route the client's httpx traffic to handler and return the list of captured requests."""
    captured: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return handler(request)

    real_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        return real_client(*args, transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(elevenlabs_client.httpx, "AsyncClient", factory)
    return captured


async def test_synthesize_posts_text_and_returns_audio(monkeypatch):
    captured = mock_http(monkeypatch, lambda request: httpx.Response(200, content=b"mp3-bytes"))

    audio = await elevenlabs_client.synthesize("Hello there")

    assert audio == b"mp3-bytes"
    request = captured[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.elevenlabs.io/v1/text-to-speech/voice123"
    assert request.headers["xi-api-key"] == SECRET
    assert request.headers["accept"] == "audio/mpeg"
    assert request.read() == b'{"text":"Hello there","model_id":"tts-model"}'


async def test_synthesize_uses_default_model_when_unset(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_TTS_MODEL")
    captured = mock_http(monkeypatch, lambda request: httpx.Response(200, content=b"x"))

    await elevenlabs_client.synthesize("Hi")

    assert b'"model_id":"eleven_multilingual_v2"' in captured[0].read()


async def test_synthesize_missing_key_names_the_variable_only(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "  ")

    with pytest.raises(UpstreamError) as error:
        await elevenlabs_client.synthesize("Hi")

    assert isinstance(error.value, elevenlabs_client.MissingConfigError)
    assert error.value.service == "elevenlabs"
    assert "ELEVENLABS_API_KEY" in error.value.message


async def test_synthesize_missing_voice_id_names_the_variable(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_VOICE_ID")

    with pytest.raises(elevenlabs_client.MissingConfigError) as error:
        await elevenlabs_client.synthesize("Hi")

    assert "ELEVENLABS_VOICE_ID" in error.value.message


async def test_synthesize_http_error_raises_upstream_error_without_secrets(monkeypatch):
    mock_http(monkeypatch, lambda request: httpx.Response(401, json={"detail": f"bad key {SECRET}"}))

    with pytest.raises(UpstreamError) as error:
        await elevenlabs_client.synthesize("Hi")

    assert "401" in error.value.message
    assert SECRET not in str(error.value)
    assert not isinstance(error.value, elevenlabs_client.MissingConfigError)


async def test_synthesize_network_failure_raises_upstream_error(monkeypatch):
    def fail(request):
        raise httpx.ConnectError("boom")

    mock_http(monkeypatch, fail)

    with pytest.raises(UpstreamError) as error:
        await elevenlabs_client.synthesize("Hi")

    assert error.value.service == "elevenlabs"
    assert "ConnectError" in error.value.message


async def test_synthesize_empty_audio_raises_upstream_error(monkeypatch):
    mock_http(monkeypatch, lambda request: httpx.Response(200, content=b""))

    with pytest.raises(UpstreamError):
        await elevenlabs_client.synthesize("Hi")


async def test_transcribe_posts_multipart_and_returns_text(monkeypatch):
    captured = mock_http(monkeypatch, lambda request: httpx.Response(200, json={"text": "  hello world "}))

    transcript = await elevenlabs_client.transcribe(b"audio-data", "clip.webm")

    assert transcript == "hello world"
    request = captured[0]
    assert str(request.url) == "https://api.elevenlabs.io/v1/speech-to-text"
    assert request.headers["xi-api-key"] == SECRET
    assert request.headers["content-type"].startswith("multipart/form-data")
    body = request.read()
    assert b'name="model_id"' in body and b"stt-model" in body
    assert b'name="file"; filename="clip.webm"' in body and b"audio-data" in body


async def test_transcribe_missing_key_raises(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY")

    with pytest.raises(elevenlabs_client.MissingConfigError) as error:
        await elevenlabs_client.transcribe(b"x", "clip.webm")

    assert "ELEVENLABS_API_KEY" in error.value.message


async def test_transcribe_http_error_raises_upstream_error(monkeypatch):
    mock_http(monkeypatch, lambda request: httpx.Response(500, text="server error"))

    with pytest.raises(UpstreamError) as error:
        await elevenlabs_client.transcribe(b"x", "clip.webm")

    assert "500" in error.value.message


@pytest.mark.parametrize("response", [httpx.Response(200, text="not json"), httpx.Response(200, json={"words": []})])
async def test_transcribe_unusable_response_raises_upstream_error(monkeypatch, response):
    mock_http(monkeypatch, lambda request: response)

    with pytest.raises(UpstreamError):
        await elevenlabs_client.transcribe(b"x", "clip.webm")


async def test_http_failure_logs_status_without_secret_or_text(monkeypatch, caplog):
    mock_http(monkeypatch, lambda request: httpx.Response(401, json={"detail": f"bad key {SECRET}"}))

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError) as error:
        await elevenlabs_client.synthesize("narration words")

    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "service=elevenlabs" in errors[0] and "status=401" in errors[0] and "action=narration" in errors[0]
    assert "ELEVENLABS_API_KEY" in error.value.message
    assert SECRET not in caplog.text and "narration words" not in caplog.text


async def test_network_failure_logs_exception_type(monkeypatch, caplog):
    def fail(request):
        raise httpx.ConnectError("boom")

    mock_http(monkeypatch, fail)

    with caplog.at_level("DEBUG"), pytest.raises(UpstreamError):
        await elevenlabs_client.transcribe(b"x", "clip.webm")

    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "error=ConnectError" in errors[0] and "action=transcription" in errors[0]
