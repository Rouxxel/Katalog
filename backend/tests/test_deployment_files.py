import json
import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SECRET_NAMES = {"NEBIUS_API_KEY", "TAVILY_API_KEY", "OPENALEX_API_KEY", "ELEVENLABS_API_KEY"}


def _load_service() -> dict:
    blueprint = yaml.safe_load((REPO_ROOT / "render.yaml").read_text(encoding="utf-8"))
    services = blueprint["services"]
    assert len(services) == 1
    return services[0]


def _env_vars(service: dict) -> dict[str, dict]:
    return {item["key"]: item for item in service["envVars"]}


def _env_example_values() -> dict[str, str]:
    values = {}
    for line in (REPO_ROOT / "backend" / ".env.example").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z_]+)=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def test_render_blueprint_describes_the_backend_web_service():
    service = _load_service()

    assert service["type"] == "web"
    assert service["runtime"] == "python"
    assert service["rootDir"] == "backend"
    assert service["buildCommand"] == "pip install -r requirements.txt"
    assert service["startCommand"] == "python main.py"
    assert service["healthCheckPath"] == "/api/health"


def test_render_blueprint_keeps_secrets_out_of_the_file():
    env_vars = _env_vars(_load_service())

    for name in SECRET_NAMES | {"CORS_ORIGINS"}:
        assert env_vars[name] == {"key": name, "sync": False}


def test_render_blueprint_defaults_match_the_env_example():
    env_vars = _env_vars(_load_service())
    example = _env_example_values()

    assert env_vars["REDIS_ENABLED"]["value"] == "false"
    assert env_vars["NEBIUS_MODEL"]["value"] == example["NEBIUS_MODEL"]
    assert env_vars["ELEVENLABS_VOICE_ID"]["value"] == example["ELEVENLABS_VOICE_ID"]


def test_vercel_config_rewrites_every_path_to_the_single_page_app():
    config = json.loads((REPO_ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))

    assert {"source": "/(.*)", "destination": "/index.html"} in config["rewrites"]


def test_env_example_documents_the_cors_settings():
    example = _env_example_values()

    assert example["OPENALEX_API_KEY"] == ""
    assert "CORS_ORIGINS" in example
    assert "CORS_ORIGIN_REGEX" in example
    assert example["CORS_ORIGIN_REGEX"] == ""
