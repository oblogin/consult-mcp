"""Shared pytest fixtures + smoke-test gating helpers."""

from __future__ import annotations

import shutil

import pytest


def cli_available(name: str) -> bool:
    """Check whether the given CLI is on PATH."""
    return shutil.which(name) is not None


@pytest.fixture(scope="session")
def claude_available() -> bool:
    return cli_available("claude")


@pytest.fixture(scope="session")
def codex_available() -> bool:
    return cli_available("codex")


@pytest.fixture(scope="session")
def gemini_available() -> bool:
    return cli_available("gemini")
