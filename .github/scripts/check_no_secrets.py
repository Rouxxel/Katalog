"""Fail if the repository tracks env files or contains strings shaped like API keys.

Usage: python check_no_secrets.py [repo_root]

Exit codes: 0 when clean, 1 when a problem is found.
"""

import re
import subprocess
import sys
from pathlib import Path

SECRET_PATTERNS = {
    "sk- key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    "tvly- key": re.compile(r"\btvly-[A-Za-z0-9_-]{16,}"),
    "bearer token": re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{20,}"),
    "xi-api-key value": re.compile(r"xi-api-key['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9_-]{8,}", re.IGNORECASE),
}

MAX_FILE_BYTES = 2_000_000


def list_tracked_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        capture_output=True,
        check=True,
    )
    names = [n for n in result.stdout.decode("utf-8", errors="replace").split("\0") if n]
    return [root / n for n in names]


def find_problems(root: Path, files: list[Path]) -> list[str]:
    problems: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        name = path.name
        if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
            problems.append(f"{rel}: env file must not be tracked")
            continue
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                problems.append(f"{rel}: contains a string that looks like a {label}")
    return problems


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path.cwd()
    problems = find_problems(root, list_tracked_files(root))
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"Secret guard failed: {len(problems)} problem(s).", file=sys.stderr)
        return 1
    print("Secret guard passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
