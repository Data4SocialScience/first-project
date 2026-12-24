"""Offline proof for provider-agnostic stock probe helpers."""

from __future__ import annotations

from vp.stock_probe import (
    Probe,
    normalize_tags,
    pick_usable,
    probe_subject,
    tag_pool,
)
from vp.visual_story import hard_tag_match


def _hit(*tags: object) -> dict[str, object]:
    return {"tags": tags[0] if len(tags) == 1 else list(tags)}


def test_normalize_tags_accepts_string_and_list() -> None:
    from_string = normalize_tags("Cats, orange trees, city 2024")
    from_list = normalize_tags(["cats", "orange trees", "city 2024"])
    assert from_string == from_list
    assert "cat" in from_string
    assert "tree" in from_string
    assert "2024" in from_string


def test_probe_matches_plural_and_singular_like_hard_tag_match() -> None:
    hits = [_hit("cat, indoor"), _hit("cats, window")]
    probe = probe_subject("cats", hits)
    assert probe.matches == 2
    assert probe.hits == 2
    assert probe.matches == sum(hard_tag_match(h, "cats", []) for h in hits)

    singular = probe_subject("cat", [_hit("cats")])
    assert singular.matches == 1


def test_probe_excludes_phrase_only_when_all_words_tagged() -> None:
    hits = [_hit("cat, red car"), _hit("cat, red")]
    probe = probe_subject("cat", hits, excludes=["red car"])
    assert probe.matches == 1


def test_top_tags_skip_stopwords_and_numbers_and_break_ties_by_first_seen() -> None:
    hits = [
        _hit("the 123 zebra apple"),
        _hit("apple mango"),
        _hit("zebra the"),
    ]
    probe = probe_subject("zebra", hits)
    assert probe.top_tags == ("zebra", "apple", "mango")


def test_top_tags_capped_at_25_in_frequency_order() -> None:
    hits = [_hit(" ".join(f"tag{i}" for i in range(30))), _hit("tag29 tag0")]
    probe = probe_subject("tag0", hits)
    assert len(probe.top_tags) == 25
    assert probe.top_tags[:2] == ("tag0", "tag29")


def test_pick_usable_returns_first_with_enough_matches_and_keeps_probes() -> None:
    catalog = {
        "cats": [_hit("cat"), _hit("cat")],
        "dogs": [_hit("dog", "cat")],
    }
    searches: list[str] = []

    def search(subject: str) -> list[dict[str, object]]:
        searches.append(subject)
        return catalog.get(subject, [])

    chosen, probes = pick_usable(["dogs", "cats", "birds"], search, min_matches=2)
    assert chosen == "cats"
    assert searches == ["dogs", "cats"]
    assert [p.subject for p in probes] == ["dogs", "cats"]
    assert [p.matches for p in probes] == [1, 2]


def test_pick_usable_caps_probes_and_handles_empty_search() -> None:
    searches = 0

    def empty(subject: str) -> list[dict[str, object]]:
        nonlocal searches
        searches += 1
        return []

    chosen, probes = pick_usable(["a", "b", "c", "d", "e"], empty, max_probes=3)
    assert chosen is None
    assert searches == 3
    assert [p.subject for p in probes] == ["a", "b", "c"]
    assert all(p.hits == 0 and p.matches == 0 and p.top_tags == () for p in probes)


def test_pick_usable_skips_blank_subjects_and_empty_subject_list() -> None:
    calls: list[str] = []

    def search(subject: str) -> list[dict[str, object]]:
        calls.append(subject)
        return []

    chosen, probes = pick_usable(["  ", "cat"], search, min_matches=1)
    assert chosen is None
    assert calls == ["cat"]
    assert len(probes) == 1

    chosen, probes = pick_usable([], search)
    assert chosen is None
    assert probes == []


def test_tag_pool_merges_frequency_and_respects_limit() -> None:
    probes = [
        Probe("a", 2, 2, ("cat", "tree", "sky")),
        Probe("b", 2, 1, ("tree", "cat", "water")),
        Probe("c", 2, 0, ("water", "cat")),
    ]
    assert tag_pool(probes) == ("cat", "tree", "water", "sky")
    assert tag_pool(probes, limit=2) == ("cat", "tree")
    assert tag_pool([]) == ()
