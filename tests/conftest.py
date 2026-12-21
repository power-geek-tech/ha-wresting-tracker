"""Fixtures of the Wrestling Tracker tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    """A real TheSportsDB answer, recorded on 2026-12-20."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def events(name: str) -> list[dict[str, Any]]:
    """The events of a fixture."""
    return load_fixture(name)["events"] or []


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load custom_components/."""
