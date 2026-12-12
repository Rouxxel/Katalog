"""Async library interface. Database transactions run in worker threads."""

import asyncio

from src.models.card_models import LibraryCard, LibraryCardDraft

from . import postgres, sqlite_library


def _storage():
    return postgres if postgres.runtime_url() else sqlite_library


async def insert_card(draft: LibraryCardDraft, parent_id: str | None = None) -> LibraryCard:
    """Publish a card and optionally attach it to its parent in one transaction."""
    return await asyncio.to_thread(_storage().insert_card, draft, parent_id)


async def get_card(card_id: str) -> LibraryCard | None:
    return await asyncio.to_thread(_storage().get_card, card_id)


async def list_cards(
    mode: str | None = None,
    source_type: str | None = None,
    q: str | None = None,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[LibraryCard]:
    _validate_page(limit, offset)
    return await asyncio.to_thread(_storage().list_cards, mode, source_type, q, limit, offset)


async def related_ids(card_id: str) -> list[str]:
    return await asyncio.to_thread(_storage().related_ids, card_id)


async def find_related_for_text(text: str, limit: int = 2, exclude_id: str | None = None) -> list[LibraryCard]:
    return await asyncio.to_thread(_storage().find_related_for_text, text, limit, exclude_id)


async def count() -> int:
    return await asyncio.to_thread(_storage().count)


async def set_audio_url(card_id: str, url: str) -> LibraryCard | None:
    return await asyncio.to_thread(_storage().set_audio_url, card_id, url)


async def link_followup(parent_id: str, result_id: str) -> None:
    """Attach an existing result idempotently. Invalid and cyclic pairs raise ValueError."""
    await asyncio.to_thread(_storage().link_followup, parent_id, result_id)


async def is_followup(parent_id: str, result_id: str) -> bool:
    return await asyncio.to_thread(_storage().is_followup, parent_id, result_id)


def _validate_page(limit, offset):
    if offset < 0 or (limit is not None and limit < 0):
        raise ValueError("Pagination requires non-negative values")


async def list_followups(parent_id: str, limit: int = 20, offset: int = 0) -> list[LibraryCard]:
    _validate_page(limit, offset)
    return await asyncio.to_thread(_storage().list_followups, parent_id, limit, offset)


async def seed_if_empty(drafts: list[LibraryCardDraft]) -> int:
    return await asyncio.to_thread(_storage().seed_if_empty, drafts)
