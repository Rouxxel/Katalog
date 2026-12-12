import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Tests must never need Redis or real API keys.
os.environ["REDIS_ENABLED"] = "false"
# load_dotenv() preserves these explicit values. Never open the developer's configured databases during unit tests.
os.environ["DATABASE_URL"] = ""
os.environ["MIGRATION_DATABASE_URL"] = ""
os.environ["RENDER"] = "false"


@pytest.fixture(scope="session")
def client():
    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def allow_public_draft(monkeypatch):
    """Mock the external release reviewer in tests focused on another part of the pipeline."""
    from unittest.mock import AsyncMock

    from src.resources.pipelines import publication

    reviewer = AsyncMock(return_value=None)
    monkeypatch.setattr(publication, "review_publication", reviewer)
    return reviewer
