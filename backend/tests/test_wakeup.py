from unittest.mock import AsyncMock

from src.resources.db import card_repository


def test_wakeup_without_database_access(client, monkeypatch):
    count = AsyncMock(side_effect=AssertionError("Wake-up should not query the library"))
    monkeypatch.setattr(card_repository, "count", count)

    response = client.get("/health", headers={"Origin": "http://localhost:5173"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    count.assert_not_called()
