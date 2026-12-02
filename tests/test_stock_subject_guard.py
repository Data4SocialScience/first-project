"""Subject terms must survive stopword stripping; abstractness is planner + select_clip's job."""

from __future__ import annotations

import pytest

from vp.providers.pixabay import usable_subject_terms


@pytest.mark.parametrize(
    ("subject", "ok"),
    [
        ("oil tanker", True),
        ("wedding cake", True),
        ("success", True),  # non-empty term; abstractness is not denylisted here
        ("", False),
        ("the of at", False),  # stopwords only
    ],
)
def test_usable_subject_terms(subject: str, ok: bool) -> None:
    assert usable_subject_terms(subject) is ok
