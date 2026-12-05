"""Nebius Token Factory client (OpenAI-compatible) returning structured JSON."""

import json
import logging
import os
import re

import openai
from dotenv import load_dotenv
from openai import AsyncOpenAI

from src.resources.errors import UpstreamError
from src.utils.custom_logger import format_fields, log_handler

load_dotenv()

SERVICE_NAME = "nebius"
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
DEFAULT_MODEL = "Qwen/Qwen3-30B-A3B-Instruct-2507"
DEFAULT_MAX_TOKENS = 4096
VLM_ENV = "NEBIUS_VLM_MODEL"
TEMPERATURE = 0.2
_FENCE_PATTERN = re.compile(r"^```[A-Za-z0-9_-]*\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def _upstream_error(
    message: str, cause_type: str, status: int | None = None, model: str | None = None
) -> UpstreamError:
    """Build an UpstreamError that also carries the details the job log line reports."""
    error = UpstreamError(SERVICE_NAME, message)
    error.cause_type = cause_type
    error.status_code = status
    error.model = model or _model()
    return error


def _log_failure(
    level: int,
    cause_type: str,
    status: int | None,
    outcome: str,
    attempt: int,
    attempts: int,
    action: str = "chat",
    model: str | None = None,
) -> None:
    log_handler.log(
        level,
        "upstream_failure "
        + format_fields(
            service=SERVICE_NAME,
            action=action,
            attempt=f"{attempt}/{attempts}",
            outcome=outcome,
            error=cause_type,
            status=status,
            model=model or _model(),
        ),
    )


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        log_handler.error(
            "upstream_failure " + format_fields(service=SERVICE_NAME, error="MissingConfig", variable=name)
        )
        raise _upstream_error(f"missing required environment variable {name}", "MissingConfig")
    return value


def _build_client() -> AsyncOpenAI:
    api_key = _require_env("NEBIUS_API_KEY")
    base_url = os.getenv("NEBIUS_BASE_URL", "").strip() or DEFAULT_BASE_URL
    return AsyncOpenAI(api_key=api_key, base_url=base_url)


def _model() -> str:
    return os.getenv("NEBIUS_MODEL", "").strip() or DEFAULT_MODEL


def vlm_model() -> str:
    """The vision model name, or an empty string when image input is not configured."""
    return os.getenv(VLM_ENV, "").strip()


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


def _sdk_error_message(exc: openai.OpenAIError) -> str:
    """Readable message for an SDK failure, naming the variable to check for configuration mistakes."""
    if isinstance(exc, openai.NotFoundError):
        return f'The {SERVICE_NAME} model "{_model()}" was not found. Check NEBIUS_MODEL.'
    if isinstance(exc, openai.AuthenticationError):
        return "The API key was rejected. Check NEBIUS_API_KEY."
    return f"request failed ({type(exc).__name__})"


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

    The first request uses plain ``json_object`` mode with the schema described
    in the system prompt, because strict JSON-schema decoding can make some
    models emit endless whitespace. If that answer is rejected, invalid or cut
    off, one more request is made with the strict JSON-schema response format.
    """
    client = _build_client()
    user_message = {"role": "user", "content": user}
    # json_object mode has no schema, so the schema is described in the prompt instead.
    schema_hint = f"Respond with a JSON object matching this JSON schema:\n{json.dumps(schema)}"
    object_request = (
        [{"role": "system", "content": f"{system}\n\n{schema_hint}"}, user_message],
        {"type": "json_object"},
    )
    schema_request = (
        [{"role": "system", "content": system}, user_message],
        {"type": "json_schema", "json_schema": {"name": schema_name, "schema": schema, "strict": True}},
    )
    requests = [object_request, schema_request]

    max_tokens = _max_tokens()
    for position, (messages, response_format) in enumerate(requests, start=1):
        is_last = position == len(requests)
        attempts = len(requests)
        try:
            content, finish = await _complete(client, messages, response_format, max_tokens)
        except openai.BadRequestError as exc:
            status = getattr(exc, "status_code", None)
            if is_last:
                _log_failure(logging.ERROR, type(exc).__name__, status, "gave_up", position, attempts)
                raise _upstream_error("request was rejected by the server", type(exc).__name__, status) from None
            _log_failure(logging.WARNING, type(exc).__name__, status, "retry", position, attempts)
            continue
        except openai.OpenAIError as exc:
            status = getattr(exc, "status_code", None)
            _log_failure(logging.ERROR, type(exc).__name__, status, "gave_up", position, attempts)
            raise _upstream_error(_sdk_error_message(exc), type(exc).__name__, status) from None

        # A cut-off answer is a looping answer, so it is retried in the other mode, not with more tokens.
        if finish == "length":
            if is_last:
                _log_failure(logging.ERROR, "LengthLimit", None, "gave_up", position, attempts)
                raise _upstream_error("model answer was too long (cut off at the length limit)", "LengthLimit")
            _log_failure(logging.WARNING, "LengthLimit", None, "retry", position, attempts)
            continue

        parsed = _parse_json_object(content)
        if parsed is not None:
            return parsed
        if is_last:
            _log_failure(logging.ERROR, "InvalidJson", None, "gave_up", position, attempts)
            raise _upstream_error("model returned invalid JSON after retry", "InvalidJson")
        _log_failure(logging.WARNING, "InvalidJson", None, "retry", position, attempts)
    raise _upstream_error("model returned no usable answer", "NoAnswer")


async def describe_image(system: str, user_text: str, data_url: str) -> str:
    """Ask the vision model about one image (a base64 data URL) and return its plain-text answer."""
    model = vlm_model()
    if not model:
        log_handler.error(
            "upstream_failure " + format_fields(service=SERVICE_NAME, error="MissingConfig", variable=VLM_ENV)
        )
        raise _upstream_error(f"missing required environment variable {VLM_ENV}", "MissingConfig")
    client = _build_client()
    messages = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": user_text},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        },
    ]
    try:
        response = await client.chat.completions.create(
            model=model, messages=messages, max_tokens=_max_tokens(), temperature=TEMPERATURE
        )
    except openai.OpenAIError as exc:
        status = getattr(exc, "status_code", None)
        _log_failure(logging.ERROR, type(exc).__name__, status, "gave_up", 1, 1, action="vision", model=model)
        if isinstance(exc, openai.NotFoundError):
            message = f'The {SERVICE_NAME} model "{model}" was not found. Check {VLM_ENV}.'
        else:
            message = _sdk_error_message(exc)
        raise _upstream_error(message, type(exc).__name__, status, model) from None
    choice = response.choices[0]
    return choice.message.content or ""
