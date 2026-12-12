import tempfile
from pathlib import Path

import pytest

from src.api_endpoints.routers.audio import audio_router
from src.models.card_models import (
    ExplanationSections,
    FactClaimResult,
    LibraryCardDraft,
    VerificationReport,
)
from src.resources.clients import elevenlabs_client
from src.resources.db import card_repository
from src.resources.errors import UpstreamError


@pytest.fixture(autouse=True)
def storage(monkeypatch):
    """Temporary database and audio directory for every test."""
    with tempfile.TemporaryDirectory() as directory:
        monkeypatch.setenv("DATABASE_PATH", str(Path(directory) / "katalog.db"))
        audio_dir = Path(directory) / "audio"
        monkeypatch.setattr(audio_router, "AUDIO_DIR", audio_dir)
        yield audio_dir


@pytest.fixture
def synth_calls(monkeypatch):
    calls: list[str] = []

    async def fake_synthesize(text: str) -> bytes:
        calls.append(text)
        return b"fake-mp3"

    monkeypatch.setattr(elevenlabs_client, "synthesize", fake_synthesize)
    return calls


def explain_draft():
    return LibraryCardDraft(
        mode="explain",
        source_type="text",
        source_label="notes",
        title="Black holes",
        summary="Regions where gravity is so strong that nothing escapes.",
        explanation_sections=ExplanationSections(
            mental_model="m", deep_dive="d", nuances_and_misconceptions="n", curiosity_prompt="c"
        ),
    )


def verify_draft(claim_count=2, claim_text="The moon is made of cheese"):
    claims = [
        FactClaimResult(claim=f"{claim_text} {i}", verdict="DISPUTED", explanation="e")
        for i in range(claim_count)
    ]
    return LibraryCardDraft(
        mode="verify",
        source_type="url",
        source_label="example.org",
        title="Moon claims",
        summary="A check of lunar claims.",
        verification_report=VerificationReport(
            overall_verdict="MOSTLY_ACCURATE", confidence_note="c", claims=claims, missing_context="m"
        ),
    )


# narrate ----------------------------------------------------------------

async def test_first_narrate_writes_file_and_sets_audio_url(client, storage, synth_calls, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "placeholder-value")
    card = await card_repository.insert_card(explain_draft())

    response = client.post(f"/api/library/{card.id}/narrate")

    assert response.status_code == 200
    assert response.json() == {"audio_url": f"/static/audio/{card.id}.mp3"}
    assert (storage / f"{card.id}.mp3").read_bytes() == b"fake-mp3"
    assert len(synth_calls) == 1
    assert "Black holes" in synth_calls[0]
    stored = await card_repository.get_card(card.id)
    assert stored.audio_url == f"/static/audio/{card.id}.mp3"


async def test_second_narrate_does_not_call_elevenlabs_again(client, storage, synth_calls):
    card = await card_repository.insert_card(explain_draft())

    first = client.post(f"/api/library/{card.id}/narrate")
    second = client.post(f"/api/library/{card.id}/narrate")

    assert first.json() == second.json()
    assert len(synth_calls) == 1


async def test_existing_file_is_returned_without_calling_elevenlabs(client, storage, synth_calls):
    card = await card_repository.insert_card(explain_draft())
    storage.mkdir(parents=True)
    (storage / f"{card.id}.mp3").write_bytes(b"cached")

    response = client.post(f"/api/library/{card.id}/narrate")

    assert response.json() == {"audio_url": f"/static/audio/{card.id}.mp3"}
    assert synth_calls == []
    assert (await card_repository.get_card(card.id)).audio_url == f"/static/audio/{card.id}.mp3"


async def test_narrate_unknown_card_returns_404(client, synth_calls):
    response = client.post("/api/library/does-not-exist/narrate")

    assert response.status_code == 404
    assert synth_calls == []


async def test_narrate_missing_key_returns_503(client, storage, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    card = await card_repository.insert_card(explain_draft())

    response = client.post(f"/api/library/{card.id}/narrate")

    assert response.status_code == 503
    assert "ELEVENLABS_API_KEY" not in response.text
    assert not (storage / f"{card.id}.mp3").exists()


async def test_narrate_upstream_failure_returns_502_and_writes_nothing(client, storage, monkeypatch):
    async def failing(text: str) -> bytes:
        raise UpstreamError("elevenlabs", "narration failed with HTTP status 500")

    monkeypatch.setattr(elevenlabs_client, "synthesize", failing)
    card = await card_repository.insert_card(explain_draft())

    response = client.post(f"/api/library/{card.id}/narrate")

    assert response.status_code == 502
    assert not (storage / f"{card.id}.mp3").exists()
    assert (await card_repository.get_card(card.id)).audio_url is None


async def test_verify_script_mentions_overall_verdict_and_claims(client, synth_calls):
    card = await card_repository.insert_card(verify_draft())

    client.post(f"/api/library/{card.id}/narrate")

    script = synth_calls[0]
    assert "Overall verdict: mostly accurate" in script
    assert "Moon claims" in script
    assert "The moon is made of cheese 0" in script
    assert "Verdict: disputed" in script


async def test_verify_script_is_capped_at_1200_characters(client, synth_calls):
    card = await card_repository.insert_card(verify_draft(claim_count=40, claim_text="A very long claim " * 20))

    client.post(f"/api/library/{card.id}/narrate")

    script = synth_calls[0]
    assert len(script) <= 1200
    assert "Overall verdict: mostly accurate" in script


def test_build_script_truncates_an_oversized_summary():
    draft = explain_draft().model_copy(update={"summary": "word " * 600})
    card = audio_router.LibraryCard(**draft.model_dump(), id="abc", call_number="KAT-001", created_at="now")

    script = audio_router.build_script(card)

    assert 0 < len(script) <= 1200


# transcribe -------------------------------------------------------------

@pytest.fixture
def transcribe_calls(monkeypatch):
    calls: list[tuple[bytes, str]] = []

    async def fake_transcribe(data: bytes, filename: str) -> str:
        calls.append((data, filename))
        return "hello from the recording"

    monkeypatch.setattr(elevenlabs_client, "transcribe", fake_transcribe)
    return calls


def test_transcribe_returns_text(client, transcribe_calls):
    response = client.post("/api/transcribe", files={"audio": ("clip.webm", b"audio-bytes", "audio/webm")})

    assert response.status_code == 200
    assert response.json() == {"transcript": "hello from the recording"}
    assert transcribe_calls == [(b"audio-bytes", "recording.webm")]


def test_transcribe_accepts_content_type_with_codec_parameter(client, transcribe_calls):
    response = client.post(
        "/api/transcribe", files={"audio": ("clip.webm", b"audio-bytes", "audio/webm;codecs=opus")}
    )

    assert response.status_code == 200


def test_transcribe_rejects_oversized_audio_with_413(client, transcribe_calls):
    big = b"0" * (10 * 1024 * 1024 + 1)

    response = client.post("/api/transcribe", files={"audio": ("clip.wav", big, "audio/wav")})

    assert response.status_code == 413
    assert transcribe_calls == []


def test_transcribe_accepts_audio_of_exactly_the_limit(client, transcribe_calls):
    exact = b"0" * (10 * 1024 * 1024)

    response = client.post("/api/transcribe", files={"audio": ("clip.wav", exact, "audio/wav")})

    assert response.status_code == 200


def test_transcribe_rejects_exe_with_415(client, transcribe_calls):
    response = client.post(
        "/api/transcribe", files={"audio": ("malware.exe", b"MZ", "application/x-msdownload")}
    )

    assert response.status_code == 415
    assert transcribe_calls == []


def test_transcribe_rejects_allowed_extension_with_wrong_content_type(client, transcribe_calls):
    response = client.post("/api/transcribe", files={"audio": ("clip.mp3", b"data", "text/html")})

    assert response.status_code == 415


def test_transcribe_rejects_empty_audio_with_400(client, transcribe_calls):
    response = client.post("/api/transcribe", files={"audio": ("clip.webm", b"", "audio/webm")})

    assert response.status_code == 400


def test_transcribe_without_audio_field_returns_422(client):
    assert client.post("/api/transcribe").status_code == 422


def test_transcribe_missing_key_returns_503(client, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)

    response = client.post("/api/transcribe", files={"audio": ("clip.webm", b"data", "audio/webm")})

    assert response.status_code == 503


def test_transcribe_upstream_failure_returns_502(client, monkeypatch):
    async def failing(data: bytes, filename: str) -> str:
        raise UpstreamError("elevenlabs", "transcription failed with HTTP status 500")

    monkeypatch.setattr(elevenlabs_client, "transcribe", failing)

    response = client.post("/api/transcribe", files={"audio": ("clip.webm", b"data", "audio/webm")})

    assert response.status_code == 502


async def test_narrate_upstream_failure_is_logged_with_route_and_service(client, storage, monkeypatch, caplog):
    async def failing(text: str) -> bytes:
        raise UpstreamError("elevenlabs", "narration failed with HTTP status 500")

    monkeypatch.setattr(elevenlabs_client, "synthesize", failing)
    card = await card_repository.insert_card(explain_draft())

    with caplog.at_level("DEBUG"):
        response = client.post(f"/api/library/{card.id}/narrate")

    assert response.status_code == 502
    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "route=narrate" in errors[0] and "service=elevenlabs" in errors[0] and "error=UpstreamError" in errors[0]
    assert "Black holes" not in caplog.text


def test_transcribe_upstream_failure_is_logged_with_route_and_service(client, monkeypatch, caplog):
    async def failing(data: bytes, filename: str) -> str:
        raise UpstreamError("elevenlabs", "transcription failed with HTTP status 500")

    monkeypatch.setattr(elevenlabs_client, "transcribe", failing)

    with caplog.at_level("DEBUG"):
        response = client.post("/api/transcribe", files={"audio": ("clip.webm", b"audio-bytes", "audio/webm")})

    assert response.status_code == 502
    errors = [record.getMessage() for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "route=transcribe" in errors[0] and "service=elevenlabs" in errors[0]


async def test_narrate_missing_key_is_logged_as_configuration_problem(client, storage, monkeypatch, caplog):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    card = await card_repository.insert_card(explain_draft())

    with caplog.at_level("DEBUG"):
        response = client.post(f"/api/library/{card.id}/narrate")

    assert response.status_code == 503
    assert any("route=narrate" in record.getMessage() and record.levelname == "ERROR" for record in caplog.records)


async def test_stale_narration_url_recovers_after_backend_restart(client, storage, synth_calls):
    card = await card_repository.insert_card(explain_draft())
    route = f"/api/library/{card.id}/narrate"
    first = client.post(route)
    (storage / f"{card.id}.mp3").unlink()
    assert (await card_repository.get_card(card.id)).audio_url == first.json()["audio_url"]
    second = client.post(route)
    assert second.status_code == 200 and first.json() == second.json()
    assert (storage / f"{card.id}.mp3").read_bytes() == b"fake-mp3"
    assert len(synth_calls) == 2
