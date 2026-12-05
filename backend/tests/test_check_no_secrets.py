import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "check_no_secrets.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo() -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _git(root, "init", "-q")
        yield root


def _track(repo: Path, name: str, content: str) -> None:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-f", name)


def _run(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(repo)],
        capture_output=True,
        text=True,
    )


def test_clean_repo_passes(repo):
    _track(repo, "app.py", "print('hello')\n")
    _track(repo, ".env.example", "API_KEY=your_key_here\n")

    assert _run(repo).returncode == 0


def test_tvly_key_fails(repo):
    fake = "tvly" + "-" + "A1b2C3d4E5f6G7h8I9j0"
    _track(repo, "config.txt", f"key = {fake}\n")

    result = _run(repo)

    assert result.returncode == 1
    assert "config.txt" in result.stderr


def test_sk_key_fails(repo):
    fake = "sk" + "-" + "A1b2C3d4E5f6G7h8I9j0"
    _track(repo, "a.txt", fake)

    assert _run(repo).returncode == 1


def test_bearer_token_fails(repo):
    fake = "Bearer " + "A1b2C3d4E5f6G7h8I9j0K1"
    _track(repo, "a.txt", f"Authorization: {fake}")

    assert _run(repo).returncode == 1


def test_xi_api_key_with_value_fails(repo):
    header = "xi-api" + "-key"
    _track(repo, "a.txt", f"{header}: abcdef123456")

    assert _run(repo).returncode == 1


def test_xi_api_key_without_value_passes(repo):
    header = "xi-api" + "-key"
    _track(repo, "a.txt", f"headers = ['{header}']\n")

    assert _run(repo).returncode == 0


def test_tracked_env_file_fails(repo):
    _track(repo, ".env", "SOMETHING=1\n")

    result = _run(repo)

    assert result.returncode == 1
    assert ".env" in result.stderr


def test_tracked_nested_env_file_fails(repo):
    _track(repo, "backend/.env", "SOMETHING=1\n")

    assert _run(repo).returncode == 1


def test_find_problems_ignores_missing_files(repo):
    spec = importlib.util.spec_from_file_location("check_no_secrets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.find_problems(repo, [repo / "gone.txt"]) == []
