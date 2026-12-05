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


SERVICE_KEYS = {
    "nebius": "NEBIUS_API_KEY",
    "tavily": "TAVILY_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
}


def test_health_response_shape(client, monkeypatch):
    for env_name in SERVICE_KEYS.values():
        monkeypatch.delenv(env_name, raising=False)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "library_count": 0,
        "services": {"nebius": False, "tavily": False, "elevenlabs": False},
    }


def test_health_services_flip_when_keys_are_set(client, monkeypatch):
    for env_name in SERVICE_KEYS.values():
        monkeypatch.delenv(env_name, raising=False)
    monkeypatch.setenv("TAVILY_API_KEY", "placeholder-value")

    services = client.get("/api/health").json()["services"]

    assert services == {"nebius": False, "tavily": True, "elevenlabs": False}

    monkeypatch.setenv("NEBIUS_API_KEY", "placeholder-value")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "placeholder-value")

    services = client.get("/api/health").json()["services"]

    assert services == {"nebius": True, "tavily": True, "elevenlabs": True}


def test_health_treats_blank_key_as_unset(client, monkeypatch):
    monkeypatch.setenv("NEBIUS_API_KEY", "   ")

    assert client.get("/api/health").json()["services"]["nebius"] is False


def test_library_list_is_not_implemented(client):
    response = client.get("/api/library")

    assert response.status_code == 501
    assert response.json() == {"detail": "Not implemented"}


def test_process_is_not_implemented(client):
    response = client.post("/api/process", json={"mode": "explain", "source_type": "text", "content": "hello"})

    assert response.status_code == 501
    assert response.json() == {"detail": "Not implemented"}


def test_other_placeholder_routes_return_501(client):
    assert client.get("/api/library/abc").status_code == 501
    assert client.post("/api/transcribe").status_code == 501
    assert client.post("/api/library/abc/narrate").status_code == 501
    assert client.get("/api/jobs/abc/events").status_code == 501
    assert client.post("/api/process-file").status_code == 501


def test_static_mount_exists(client):
    assert client.get("/static/audio/missing.mp3").status_code == 404


def test_cors_allows_configured_origin(client):
    response = client.get("/api/health", headers={"Origin": "http://localhost:5173"})

    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


async def test_health_reports_real_library_count(client):
    draft = LibraryCardDraft(mode="explain", source_type="text", source_label="x", title="t", summary="s")
    await card_repository.insert_card(draft)
    await card_repository.insert_card(draft)

    assert client.get("/api/health").json()["library_count"] == 2
