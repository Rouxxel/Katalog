import importlib

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

import main
from src.utils.limiter import limiter


def test_port_variable_overrides_configured_port(monkeypatch):
    monkeypatch.setenv("PORT", "10000")

    assert main.get_server_port() == 10000
    assert main.get_server_options()["port"] == 10000


def test_configured_port_is_used_without_port_variable(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)

    assert main.get_server_port() == main.config_loader["network"]["server_port"]


@pytest.mark.parametrize("value", ["abc", "0", "70000", "-5"])
def test_invalid_port_is_rejected(monkeypatch, value):
    monkeypatch.setenv("PORT", value)

    with pytest.raises(ValueError, match="PORT"):
        main.get_server_port()


def test_blank_port_falls_back_to_configured_port(monkeypatch):
    monkeypatch.setenv("PORT", "  ")

    assert main.get_server_port() == main.config_loader["network"]["server_port"]


def test_server_options_bind_all_interfaces_and_trust_forwarded_headers(monkeypatch):
    monkeypatch.delenv("PORT", raising=False)

    options = main.get_server_options()

    assert options["host"] == "0.0.0.0"
    assert options["proxy_headers"] is True
    assert options["forwarded_allow_ips"] == "*"


def test_rate_limiter_keys_on_the_real_client_behind_the_proxy():
    app = FastAPI()

    @app.get("/who")
    def who(request: Request):
        return {"key": limiter._key_func(request)}

    proxied = TestClient(ProxyHeadersMiddleware(app, trusted_hosts="*"))

    response = proxied.get("/who", headers={"X-Forwarded-For": "203.0.113.7"})

    key = response.json()["key"]
    assert "203.0.113.7" not in key
    assert proxied.get("/who", headers={"X-Forwarded-For": "203.0.113.7"}).json()["key"] == key
    assert proxied.get("/who", headers={"X-Forwarded-For": "203.0.113.8"}).json()["key"] != key


def test_cors_origin_regex_is_unset_by_default(monkeypatch):
    monkeypatch.delenv("CORS_ORIGIN_REGEX", raising=False)

    assert main.get_cors_origin_regex() is None


def test_cors_origin_regex_is_parsed(monkeypatch):
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"  https://katalog-.*\.vercel\.app  ")

    assert main.get_cors_origin_regex() == r"https://katalog-.*\.vercel\.app"


def test_invalid_cors_origin_regex_is_rejected(monkeypatch):
    monkeypatch.setenv("CORS_ORIGIN_REGEX", "(unclosed")

    with pytest.raises(ValueError, match="CORS_ORIGIN_REGEX"):
        main.get_cors_origin_regex()


def test_cors_origins_list_is_still_parsed(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.test, https://b.test ,")

    assert main.get_cors_origins() == ["https://a.test", "https://b.test"]


def test_cors_regex_is_applied_to_the_app(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://fixed.test")
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"https://katalog-[a-z0-9]+\.vercel\.app")
    importlib.reload(main)
    try:
        preview = TestClient(main.app).get("/api/health", headers={"Origin": "https://katalog-abc123.vercel.app"})
        fixed = TestClient(main.app).get("/api/health", headers={"Origin": "https://fixed.test"})
        other = TestClient(main.app).get("/api/health", headers={"Origin": "https://evil.test"})
    finally:
        monkeypatch.undo()
        importlib.reload(main)

    assert preview.headers.get("access-control-allow-origin") == "https://katalog-abc123.vercel.app"
    assert fixed.headers.get("access-control-allow-origin") == "https://fixed.test"
    assert "access-control-allow-origin" not in other.headers
