"""Pixabay query↔tag relevance filter (lipstick/skyline/koi false hits)."""

from __future__ import annotations

import pytest

from vp.providers.pixabay import query_tags_relevant


@pytest.mark.parametrize(
    ("query", "tags", "expected"),
    [
        ("green leaf close up", "leaf, plant, nature, foliage", True),
        ("green leaf close up", "lipstick, makeup, beauty", False),
        ("seedling garden", "skyline, seoul, cityscape, timelapse", False),
        ("water lily pond", "koi, goldfish, aquarium, fish", False),
        ("id:12345", "lipstick, neon", True),
        ("", "anything", True),
        ("leaf", "leaf, green", True),
        ("close up view", "city, neon", True),  # only stopwords → pass through
    ],
)
def test_query_tags_relevant(query: str, tags: str, expected: bool) -> None:
    assert query_tags_relevant(query, tags) is expected
