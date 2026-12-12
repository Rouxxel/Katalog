"""Load the bundled seed cards into an empty library."""

# Native imports
import asyncio
import json
from pathlib import Path

# Third-party imports
from pydantic import ValidationError

# Other files imports
from src.models.card_models import LibraryCardDraft
from src.resources.db import card_repository, postgres
from src.utils.custom_logger import log_handler

SEED_FILE = Path(__file__).resolve().parent / "seed_cards.json"


def _read_entries(path: Path) -> list:
    """Read the seed file. Returns an empty list when it is missing or not a JSON list."""
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log_handler.warning(f"Seed file could not be read ({type(exc).__name__})")
        return []
    if not isinstance(entries, list):
        log_handler.warning("Seed file is not a JSON list")
        return []
    return entries


async def load_if_empty(path: Path = SEED_FILE) -> int:
    """Insert the seed cards when the library has no cards. Returns how many were inserted.

    Existing cards are never changed. Invalid entries are skipped with a warning.
    """
    drafts = []
    for index, entry in enumerate(_read_entries(path)):
        try:
            draft = LibraryCardDraft.model_validate(entry)
        except ValidationError:
            log_handler.warning(f"Skipping invalid seed entry at index {index}")
            continue
        drafts.append(draft)
    if path == SEED_FILE and postgres.runtime_url():
        inserted = await asyncio.to_thread(postgres.ensure_public_seeds, drafts)
    else:
        inserted = await card_repository.seed_if_empty(drafts)
    log_handler.info(f"Loaded {inserted} seed cards")
    return inserted
