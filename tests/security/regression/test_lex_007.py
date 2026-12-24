"""Regression test for LEX-007: Patched python-dotenv version (CVE-2026-28684)."""

from __future__ import annotations

from pathlib import Path

from packaging.version import Version

ROOT = Path(__file__).resolve().parents[3]


def test_python_dotenv_pinned_to_patched_version() -> None:
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    dotenv_lines = [
        line.strip() for line in reqs if line.strip().lower().startswith("python-dotenv")
    ]
    assert dotenv_lines, "python-dotenv entry missing from requirements.txt"
    pinned = dotenv_lines[0].split("==")[1]
    assert Version(pinned) >= Version("1.2.2"), f"Vulnerable python-dotenv version: {pinned}"
