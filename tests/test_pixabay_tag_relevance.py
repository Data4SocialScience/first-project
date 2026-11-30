"""Pixabay query↔tag relevance filter (lipstick/skyline/koi false hits)."""

from __future__ import annotations

import pytest

from vp.providers.pixabay import (
    accept_scored,
    excluded,
    normalize_subject_terms,
    query_tags_relevant,
    subject_terms,
    subject_vision_prompt,
    token_coverage,
)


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


def test_token_coverage_is_term_fraction_not_jaccard() -> None:
    terms = normalize_subject_terms("oil tanker")
    # Long noisy tag lists must not dilute a full subject match.
    noisy = "oil, tanker, ship, sea, ocean, freight, cargo, harbor, port, sky, cloud, water"
    assert token_coverage(terms, noisy) == 1.0
    assert token_coverage(terms, "lipstick, beauty") == 0.0
    assert token_coverage(terms, "oil, beauty, neon") == 0.5


def test_excluded_and_subject_terms_helpers() -> None:
    assert excluded("leaf, plant, lipstick", ["lipstick"]) is True
    assert excluded("leaf, plant", ["lipstick"]) is False
    assert excluded("leaf", []) is False
    assert subject_terms({"main_subject": "oil tanker"}) == ["oil", "tanker"]
    assert subject_terms({"main_subject": "", "visual_query": '"leaf"'}) == ["leaf"]


def test_unscored_vision_never_accepted() -> None:
    assert accept_scored(None) is False
    assert accept_scored(0.0) is True
    assert accept_scored(9.0) is True


def test_subject_vision_prompt_has_no_topic_framing() -> None:
    text = subject_vision_prompt("wedding cake", ["1", "2"])
    assert "wedding cake" in text
    assert "economic" not in text.lower()
    assert "energy" not in text.lower()
    assert "ruins" not in text.lower()
