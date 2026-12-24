"""Regression test for LEX-011: Multi-stage Dockerfile & SHA-pinned CI/security workflows."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_dockerfile_uses_pinned_multistage_non_root_build() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12.8-slim AS builder" in dockerfile
    assert "FROM python:3.12.8-slim AS runtime" in dockerfile
    assert "USER appuser" in dockerfile
    assert "pip==25.0.1" in dockerfile
    assert "COPY --chown=appuser:appgroup scripts" not in dockerfile


def test_github_workflows_pin_actions_by_commit_sha_and_set_permissions() -> None:
    sha_pattern = re.compile(r"uses:\s+[^\s]+@[0-9a-f]{40}")
    for wf_name in ("ci.yml", "security.yml", "build.yml", "deploy.yml"):
        content = (ROOT / ".github" / "workflows" / wf_name).read_text(encoding="utf-8")
        assert "permissions:" in content, f"{wf_name} missing explicit permissions"
        uses_lines = [
            line.strip() for line in content.splitlines() if line.strip().startswith("uses:")
        ]
        assert uses_lines, f"{wf_name} has no action uses lines"
        for line in uses_lines:
            assert sha_pattern.search(line), f"{wf_name} has unpinned action: {line}"
