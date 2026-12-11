"""Pixabay query↔tag relevance filter (subject words must appear in tags)."""

from __future__ import annotations

import pytest

from vp.providers.pixabay import query_tags_relevant, rank_pixabay_hits


@pytest.mark.parametrize(
    ("query", "tags", "expected"),
    [
        ("oil tanker", "oil, tanker, ship, sea", True),
        ("oil tanker", "city, skyline, traffic", False),
        ("election rally", "election, rally, crowd, vote", True),
        ("election rally", "cricket, stadium, bat", False),
        ("cricket stadium", "cricket, stadium, pitch", True),
        ("cricket stadium", "oil, tanker, refinery", False),
        ("green leaf close up", "leaf, plant, nature, foliage", True),
        ("green leaf close up", "lipstick, makeup, beauty", False),
        ("city traffic", "city, traffic, cars, street", True),
        ("city traffic", "leaf, garden, plant", False),
        ("id:12345", "lipstick, neon", True),
        ("", "anything", True),
        ("leaf", "leaf, green", True),
        ("close up view", "city, neon", True),  # only stopwords → pass through
    ],
)
def test_query_tags_relevant(query: str, tags: str, expected: bool) -> None:
    assert query_tags_relevant(query, tags) is expected


def test_rank_pixabay_hits_drops_tags_that_miss_the_subject() -> None:
    hits = [
        {"id": 1, "tags": "oil, tanker, ship", "duration": 10, "videos": {}},
        {"id": 2, "tags": "lipstick, makeup, beauty", "duration": 10, "videos": {}},
        {"id": 3, "tags": "skyline, seoul, cityscape", "duration": 10, "videos": {}},
    ]
    ranked = rank_pixabay_hits(hits, "oil tanker", shot_length_s=4.0)
    assert [hit["id"] for hit, _ in ranked] == [1]
