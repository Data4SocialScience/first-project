"""Planner main_subject must name a concrete visible object, not an abstract topic."""

from __future__ import annotations

import pytest

from vp.providers.pixabay import concrete_main_subject


@pytest.mark.parametrize(
    ("subject", "ok"),
    [
        ("oil tanker", True),
        ("wedding cake", True),
        ("success", False),
        ("growth mindset", False),
        ("", False),
    ],
)
def test_concrete_main_subject_guard(subject: str, ok: bool) -> None:
    assert concrete_main_subject(subject) is ok
