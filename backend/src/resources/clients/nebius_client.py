"""Nebius Token Factory client (OpenAI-compatible) returning structured JSON."""

import json
import os
import re

import openai
from dotenv import load_dotenv
from openai import AsyncOpenAI

from src.resources.errors import UpstreamError

load_dotenv()

SERVICE_NAME = "nebius"
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
DEFAULT_MODEL = "Qwen/Qwen3-30B-A3B-Instruct-2507"
MAX_ATTEMPTS = 2
DEFAULT_MAX_TOKENS = 4096
TEMPERATURE = 0.2
_FENCE_PATTERN = re.compile(r"^```[A-Za-z0-9_-]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)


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


def _max_tokens() -> int:
    raw = os.getenv("NEBIUS_MAX_TOKENS", "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_TOKENS
    return value if value > 0 else DEFAULT_MAX_TOKENS


def _strip_fence(text: str) -> str:
    match = _FENCE_PATTERN.match(text)
    return match.group(1).strip() if match else text


def _first_balanced_object(text: str) -> str | None:
    """Return the first top-level ``{...}`` slice of ``text``, honouring JSON strings."""
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start : index + 1]
        start = text.find("{", start + 1)
    return None


def _loads_object(text: str) -> dict | None:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _parse_json_object(content: str | None) -> dict | None:
    """Return the parsed object, or None when no JSON object can be recovered.

    Accepts plain JSON, JSON wrapped in a Markdown code fence, and JSON
    surrounded by stray text (the first balanced object is used).
    """
    if not content:
        return None
    text = _strip_fence(content.strip())
    parsed = _loads_object(text)
    if parsed is not None:
        return parsed
    candidate = _first_balanced_object(text)
    return _loads_object(candidate) if candidate else None


async def _complete(
    client: AsyncOpenAI, messages: list[dict], response_format: dict, max_tokens: int
) -> tuple[str | None, str | None]:
    response = await client.chat.completions.create(
        model=_model(),
        messages=messages,
        response_format=response_format,
        max_tokens=max_tokens,
        temperature=TEMPERATURE,
    )
    choice = response.choices[0]
    return choice.message.content, getattr(choice, "finish_reason", None)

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
    max_tokens = _max_tokens()
    doubled = False
    invalid_attempts = 0
    while True:
        try:
            if use_schema:
                content, finish = await _complete(client, messages, schema_format, max_tokens)
            else:
                content, finish = await _complete(client, object_messages, object_format, max_tokens)
        except openai.BadRequestError:
            if not use_schema:
                raise UpstreamError(SERVICE_NAME, "request was rejected by the server") from None
            use_schema = False
            try:
                content, finish = await _complete(client, object_messages, object_format, max_tokens)
            except openai.OpenAIError as exc:
                raise UpstreamError(SERVICE_NAME, f"request failed ({type(exc).__name__})") from None
        except openai.OpenAIError as exc:
            raise UpstreamError(SERVICE_NAME, f"request failed ({type(exc).__name__})") from None

        if finish == "length":
            if doubled:
                raise UpstreamError(SERVICE_NAME, "model answer was too long (cut off at the length limit)")
            doubled = True
            max_tokens *= 2
            continue

        parsed = _parse_json_object(content)
        if parsed is not None:
            return parsed
        invalid_attempts += 1
        if invalid_attempts >= MAX_ATTEMPTS:
            raise UpstreamError(SERVICE_NAME, "model returned invalid JSON after retry")
