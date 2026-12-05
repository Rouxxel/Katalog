"""Generate backend/src/resources/seed/seed_cards.json by running the real pipelines.

Run from backend/: python scripts/generate_seed.py
Needs NEBIUS_API_KEY and TAVILY_API_KEY in backend/.env. Each run calls the live services.
"""

# Native imports
import asyncio
import json
import sys
from pathlib import Path

# Third-party imports
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

OUTPUT_PATH = BACKEND_DIR / "src" / "resources" / "seed" / "seed_cards.json"

EXPLAIN_INPUTS = ["How do mRNA vaccines work?", "What is the Dunning-Kruger effect?"]
VERIFY_INPUTS = [
    "The Great Wall of China is visible from space with the naked eye.",
    "Humans only use 10% of their brains.",
]


def _print_step(step: str) -> None:
    print(f"  {step}")


async def generate() -> list:
    """Run both pipelines for every seed input, one at a time and return the drafts."""
    # Imported here because the backend folder is only on sys.path once this file runs.
    from src.resources.extractors import text_extractor
    from src.resources.pipelines import explain_pipeline, verify_pipeline

    drafts = []
    for text in EXPLAIN_INPUTS:
        print(f"Explain: {text}")
        source = await text_extractor.extract(text)
        drafts.append(await explain_pipeline.run(source, _print_step))
    for text in VERIFY_INPUTS:
        print(f"Verify: {text}")
        source = await text_extractor.extract(text)
        drafts.append(await verify_pipeline.run(source, _print_step))
    return drafts


def write_drafts(drafts: list, path: Path = OUTPUT_PATH) -> None:
    """Write the drafts as a pretty-printed UTF-8 JSON list."""
    data = [draft.model_dump(mode="json") for draft in drafts]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


async def main(path: Path = OUTPUT_PATH) -> None:
    drafts = await generate()
    write_drafts(drafts, path)
    print(f"Wrote {len(drafts)} cards to {path}")


if __name__ == "__main__":
    load_dotenv(BACKEND_DIR / ".env")
    asyncio.run(main())
