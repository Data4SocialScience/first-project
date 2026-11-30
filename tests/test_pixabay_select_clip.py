"""Topic-agnostic Pixabay select_clip contract (retrieve → rank → score → requery).

Commit 1: these document the target behaviour. They are xfail(strict) until
select_clip is landed and denylists are removed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from vp.failures import FailureType, PipelineFailure


@dataclass
class FakeHit:
    id: str
    tags: str
    thumb_url: str = "https://cdn.pixabay.com/thumb.jpg"
    duration: float = 10.0
    width: int = 1920
    moving: bool = True


@dataclass
class FakeProvider:
    """Search results keyed by query string; download uses hit.moving."""

    by_query: dict[str, list[FakeHit]]
    downloads: list[str] = field(default_factory=list)
    searches: list[str] = field(default_factory=list)

    def search(self, query: str) -> list[FakeHit]:
        self.searches.append(query)
        return list(self.by_query.get(query, []))

    def download(self, hit: FakeHit) -> bytes:
        self.downloads.append(hit.id)
        return b"moving-mp4" if hit.moving else b"frozen-mp4"


@dataclass
class FixtureMapScorer:
    """Deterministic scorer: explicit fixture scores, else 10 * coverage proxy."""

    scores: dict[str, float]
    calls: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)

    def score(self, thumb_url: str, terms: list[str], *, clip_id: str = "") -> float | None:
        self.calls.append((clip_id, tuple(terms)))
        if clip_id in self.scores:
            return self.scores[clip_id]
        return 10.0  # tests that need coverage fallback set explicit scores


@dataclass
class NoneScorer:
    """Simulates vision outage: always unscored."""

    def score(self, thumb_url: str, terms: list[str], *, clip_id: str = "") -> float | None:
        return None


def _require_select_clip():
    from vp.providers import pixabay as px

    select = getattr(px, "select_clip", None)
    cfg_cls = getattr(px, "SelectClipConfig", None)
    if select is None or cfg_cls is None:
        pytest.fail("select_clip / SelectClipConfig not implemented")
    return select, cfg_cls


def _scene(**kwargs: Any) -> dict[str, Any]:
    base = {
        "scene_id": "s1",
        "visual_query": "",
        "visual_queries": [],
        "main_subject": "",
        "exclude_terms": [],
        "min_duration_s": 4.0,
    }
    base.update(kwargs)
    return base


@pytest.mark.xfail(strict=True, reason="select_clip not landed; botanical denylist still in path")
def test_lipstick_vs_leaf_fixture_scorer_decides_without_denylist() -> None:
    """Lexical cannot separate leaf vs leaf-print; fixture scores must pick the leaf."""
    select_clip, SelectClipConfig = _require_select_clip()
    lipstick = FakeHit("lip", tags="green, beauty, leaf-print")
    leaf = FakeHit("leaf1", tags="leaf, plant, foliage, nature")
    provider = FakeProvider(
        {
            "green leaf": [lipstick, leaf],
        }
    )
    scorer = FixtureMapScorer({"lip": 2.0, "leaf1": 8.0})
    scene = _scene(
        visual_query="green leaf",
        visual_queries=["green leaf"],
        main_subject="leaf",
    )
    result = select_clip(scene, provider, scorer, SelectClipConfig())
    assert result.hit.id == "leaf1"
    assert result.score == 8.0
    assert "lip" not in provider.downloads or provider.downloads == ["leaf1"]
    # No topic denylist may remain in the selection module once this passes.
    from vp.providers import pixabay as px

    assert not hasattr(px, "_BOTANICAL_CONFLICT_TAGS") or px._BOTANICAL_CONFLICT_TAGS is None


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_wedding_query_accepts_with_empty_exclude_terms() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("w1", tags="wedding, ceremony, bride, celebration")
    provider = FakeProvider({"wedding ceremony": [hit]})
    scorer = FixtureMapScorer({"w1": 9.0})
    scene = _scene(
        visual_query="wedding ceremony",
        visual_queries=["wedding ceremony"],
        main_subject="wedding",
        exclude_terms=[],
    )
    result = select_clip(scene, provider, scorer, SelectClipConfig())
    assert result.hit.id == "w1"
    assert provider.downloads == ["w1"]


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_requery_ladder_uses_second_query() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    bad = FakeHit("bad", tags="unrelated, neon, city")
    good = FakeHit("good", tags="tanker, ship, sea, oil")
    provider = FakeProvider(
        {
            "oil abstract": [bad],
            "oil tanker at sea": [good],
        }
    )
    scorer = FixtureMapScorer({"bad": 1.0, "good": 9.0})
    scene = _scene(
        visual_query="oil abstract",
        visual_queries=["oil abstract", "oil tanker at sea"],
        main_subject="oil tanker",
    )
    result = select_clip(scene, provider, scorer, SelectClipConfig(lex_floor=0.6))
    assert result.hit.id == "good"
    assert result.attempt == 1


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_exhaustion_raises_without_downloads() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    bad = FakeHit("bad", tags="neon, city, skyline")
    provider = FakeProvider({"green leaf": [bad], '"leaf"': [bad]})
    scorer = FixtureMapScorer({"bad": 1.0})
    scene = _scene(
        visual_query="green leaf",
        visual_queries=["green leaf"],
        main_subject="leaf",
    )
    with pytest.raises(PipelineFailure) as exc:
        select_clip(scene, provider, scorer, SelectClipConfig())
    assert exc.value.failure_type == FailureType.INTEGRITY_FAILED
    assert provider.downloads == []


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_exclude_terms_hard_reject_even_with_high_score() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("x1", tags="leaf, plant, lipstick, beauty")
    provider = FakeProvider({"leaf": [hit]})
    scorer = FixtureMapScorer({"x1": 10.0})
    scene = _scene(
        visual_query="leaf",
        visual_queries=["leaf"],
        main_subject="leaf",
        exclude_terms=["lipstick"],
    )
    with pytest.raises(PipelineFailure) as exc:
        select_clip(scene, provider, scorer, SelectClipConfig())
    assert exc.value.failure_type == FailureType.INTEGRITY_FAILED
    assert provider.downloads == []
    assert scorer.calls == []  # rejected before scoring


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_vision_outage_never_lexical_accepts() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("h1", tags="leaf, plant, foliage")
    provider = FakeProvider({"leaf": [hit], '"leaf"': [hit]})
    scene = _scene(
        visual_query="leaf",
        visual_queries=["leaf"],
        main_subject="leaf",
    )
    with pytest.raises(PipelineFailure) as exc:
        select_clip(scene, provider, NoneScorer(), SelectClipConfig())
    assert exc.value.failure_type == FailureType.INTEGRITY_FAILED
    assert provider.downloads == []


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_motion_fail_tries_next_until_max_downloads() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    frozen = FakeHit("f1", tags="leaf, plant", moving=False)
    frozen2 = FakeHit("f2", tags="leaf, foliage", moving=False)
    moving = FakeHit("m1", tags="leaf, garden", moving=True)
    provider = FakeProvider({"leaf": [frozen, frozen2, moving]})
    scorer = FixtureMapScorer({"f1": 9.0, "f2": 9.0, "m1": 9.0})
    scene = _scene(visual_query="leaf", visual_queries=["leaf"], main_subject="leaf")
    cfg = SelectClipConfig(max_downloads=2, top_k=4)
    with pytest.raises(PipelineFailure):
        select_clip(scene, provider, scorer, cfg)
    assert provider.downloads == ["f1", "f2"]  # stopped before m1


@pytest.mark.xfail(strict=True, reason="select_clip not landed")
def test_offline_fixture_scorer_is_deterministic() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("a", tags="wedding, cake, celebration")
    provider = FakeProvider({"wedding cake": [hit]})
    scorer = FixtureMapScorer({"a": 8.0})
    scene = _scene(
        visual_query="wedding cake",
        visual_queries=["wedding cake"],
        main_subject="wedding cake",
    )
    cfg = SelectClipConfig()
    r1 = select_clip(scene, provider, scorer, cfg)
    provider2 = FakeProvider({"wedding cake": [hit]})
    r2 = select_clip(scene, provider2, FixtureMapScorer({"a": 8.0}), cfg)
    assert r1.hit.id == r2.hit.id == "a"
    assert r1.score == r2.score == 8.0
