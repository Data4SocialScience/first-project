"""Staged-file safety: no secret-shaped content in tracked files (brief §1/§7).

Runs against the working tree files git tracks (text only). Patterns are
conservative: a hit means a likely credential, never documentation prose.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SECRET_PATTERNS = {
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key_block": re.compile(r"-----BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"),
    "github_pat": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "openai_key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "anthropic_key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "slack_token": re.compile(r"xox[bpars]-[A-Za-z0-9-]{10,}"),
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "generic_bearer": re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/-]{30,}=?"),
    "password_assignment": re.compile(
        r"""(?i)password\s*[:=]\s*['"](?!\s*['"]|\$\{)[^'"]{8,}['"]"""
    ),
}

ALLOWED_EXT = {
    ".py",
    ".toml",
    ".yaml",
    ".yml",
    ".md",
    ".ini",
    ".cfg",
    ".txt",
    ".json",
    ".mako",
    ".attributes",
    ".gitignore",
    "",
}


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True
    )
    return [ROOT / line for line in out.stdout.splitlines() if line.strip()]


def test_no_secret_shaped_content_in_tracked_files() -> None:
    offenders: list[str] = []
    for path in tracked_files():
        if not path.is_file():
            continue
        if path.suffix not in ALLOWED_EXT and path.name not in (".gitignore", ".gitattributes"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(text):
                line_no = text.count("\n", 0, match.start()) + 1
                offenders.append(f"{path.relative_to(ROOT)}:{line_no}: {name}")
    assert not offenders, "possible secrets in tracked files:\n" + "\n".join(offenders)


def test_gitignore_covers_secrets_and_media() -> None:
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for needle in (".env", "*.pem", "owner_media", "artifacts/", "node_modules/", ".venv/"):
        assert needle in gi, f".gitignore must exclude {needle}"


def test_no_env_files_committed() -> None:
    tracked = {p.relative_to(ROOT).as_posix() for p in tracked_files()}
    bad = [t for t in tracked if t == ".env" or (t.startswith(".env.") and t != ".env.example")]
    assert not bad, f"env files must never be committed: {bad}"
