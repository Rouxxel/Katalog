"""Nebius Token Factory client (OpenAI-compatible) returning structured JSON."""

import json
import os

import openai
from dotenv import load_dotenv
from openai import AsyncOpenAI

from src.resources.errors import UpstreamError

load_dotenv()

SERVICE_NAME = "nebius"
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
DEFAULT_MODEL = "meta-llama/Llama-3.3-70B-Instruct"
MAX_ATTEMPTS = 2


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise UpstreamError(SERVICE_NAME, f"missing required environment variable {name}")
    return value


def _build_client() -> AsyncOpenAI:
    api_key = _require_env("NEBIUS_API_KEY")
    base_url = os.getenv("NEBIUS_BASE_URL", "").strip() or DEFAULT_BASE_URL
    return AsyncOpenAI(api_key=api_key, base_url=base_url)


def _model() -> str:
    return os.getenv("NEBIUS_MODEL", "").strip() or DEFAULT_MODEL


def _parse_json_object(content: str | None) -> dict | None:
    """Return the parsed object, or None when the content is not a JSON object."""
    if not content:
        return None
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


async def _complete(client: AsyncOpenAI, messages: list[dict], response_format: dict) -> str | None:
    response = await client.chat.completions.create(
        model=_model(),
        messages=messages,
        response_format=response_format,
    )
    return response.choices[0].message.content


async def chat_json(system: str, user: str, schema_name: str, schema: dict) -> dict:
    """Ask the model for a JSON object matching ``schema`` and return it parsed.

    Uses a JSON-schema response format and falls back to plain ``json_object``
    mode when the server rejects the schema. Invalid JSON is retried once.
    """
    client = _build_client()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    schema_format = {
        "type": "json_schema",
        "json_schema": {"name": schema_name, "schema": schema, "strict": True},
    }
    object_format = {"type": "json_object"}
    # json_object mode has no schema, so the schema is described in the prompt instead.
    schema_hint = f"Respond with a JSON object matching this JSON schema:\n{json.dumps(schema)}"
    object_messages = [{"role": "system", "content": f"{system}\n\n{schema_hint}"}, messages[1]]

    use_schema = True
    for _ in range(MAX_ATTEMPTS):
        try:
            if use_schema:
                content = await _complete(client, messages, schema_format)
            else:
                content = await _complete(client, object_messages, object_format)
        except openai.BadRequestError:
            if not use_schema:
                raise UpstreamError(SERVICE_NAME, "request was rejected by the server") from None
            use_schema = False
            try:
                content = await _complete(client, object_messages, object_format)
            except openai.OpenAIError as exc:
                raise UpstreamError(SERVICE_NAME, f"request failed ({type(exc).__name__})") from None
        except openai.OpenAIError as exc:
            raise UpstreamError(SERVICE_NAME, f"request failed ({type(exc).__name__})") from None

        parsed = _parse_json_object(content)
        if parsed is not None:
            return parsed

    raise UpstreamError(SERVICE_NAME, "model returned invalid JSON after retry")
