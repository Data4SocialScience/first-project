"""Topic-agnostic Pixabay select_clip contract (retrieve → rank → score → requery)."""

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
    height: int = 1080
    moving: bool = True
    cut_count: int = 0
    has_burned_text: bool = False
    frame_fail_reason: str | None = None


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
    """Deterministic scorer: explicit fixture scores only (tests set all ids)."""

    scores: dict[str, float]
    calls: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)

    def score(
        self,
        thumb_url: str,
        terms: list[str],
        *,
        clip_id: str = "",
        tags: str = "",
    ) -> float | None:
        self.calls.append((clip_id, tuple(terms)))
        if clip_id in self.scores:
            return self.scores[clip_id]
        return 10.0


@dataclass
class NoneScorer:
    """Simulates vision outage: always unscored."""

    def score(
        self,
        thumb_url: str,
        terms: list[str],
        *,
        clip_id: str = "",
        tags: str = "",
    ) -> float | None:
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
    assert provider.downloads == ["leaf1"]


def test_no_topic_denylists_remain_in_pixabay_module() -> None:
    from vp.providers import pixabay as px

    assert getattr(px, "_BOTANICAL_CONFLICT_TAGS", None) is None
    assert getattr(px, "_BOTANICAL_QUERY", None) is None
    assert getattr(px, "_DISASTER_HARD_SKIP", None) is None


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


def test_best_of_k_downloads_highest_vision_score_first() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    low = FakeHit("low", tags="leaf, plant, foliage")
    high = FakeHit("high", tags="leaf, plant, garden")
    provider = FakeProvider({"leaf": [low, high]})
    scorer = FixtureMapScorer({"low": 6.5, "high": 9.5})
    scene = _scene(visual_query="leaf", visual_queries=["leaf"], main_subject="leaf")
    result = select_clip(scene, provider, scorer, SelectClipConfig(top_k=4, max_downloads=2))
    assert result.hit.id == "high"
    assert result.score == 9.5
    assert provider.downloads[0] == "high"


def test_has_text_or_logo_reject_skips_download(caplog: pytest.LogCaptureFixture) -> None:
    from vp.providers.pixabay import FixtureScorer, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("logo", tags="leaf, plant, foliage")
    provider = FakeProvider({"leaf": [hit], '"leaf"': [hit]})
    scorer = FixtureScorer(
        judgements={
            "logo": VisionJudgement(
                score=9.0,
                matches_topic=True,
                has_overlay_or_watermark=True,
                has_text_or_logo=True,
                reason="watermark",
            )
        }
    )
    scene = _scene(visual_query="leaf", visual_queries=["leaf"], main_subject="leaf")
    with caplog.at_level("INFO"), pytest.raises(PipelineFailure):
        select_clip(scene, provider, scorer, SelectClipConfig())
    assert provider.downloads == []
    assert any("has_overlay_or_watermark" in rec.message for rec in caplog.records)


def test_incidental_text_is_soft_penalty_not_hard_reject() -> None:
    from vp.providers.pixabay import FixtureScorer, MustShowFinding, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    # Clothing print is incidental and NOT implied by the shot → soft -1.
    hit = FakeHit("leaf1", tags="leaf, plant, garden, green")
    provider = FakeProvider({"green leaf": [hit]})
    scorer = FixtureScorer(
        judgements={
            "leaf1": VisionJudgement(
                score=8.0,
                matches_topic=True,
                incidental_text=True,
                what_i_see="green leaf with a small clothing tag text in corner",
                must_show_found=(MustShowFinding("green leaf", True, "leaf visible"),),
            )
        }
    )
    scene = _scene(
        visual_query="green leaf",
        visual_queries=["green leaf"],
        main_subject="green leaf",
        must_show=["green leaf"],
    )
    result = select_clip(scene, provider, scorer, SelectClipConfig(score_floor=7.0))
    assert result.hit.id == "leaf1"
    assert result.score == 7.0  # 8 - 1 incidental soft penalty


def test_incidental_text_waived_when_shot_implies_text() -> None:
    from vp.providers.pixabay import (
        FixtureScorer,
        MustShowFinding,
        VisionJudgement,
        effective_vision_score,
        shot_implies_text,
    )

    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("book1", tags="book, open, pages, reading")
    provider = FakeProvider({"open book": [hit]})
    judgement = VisionJudgement(
        score=7.0,
        matches_topic=True,
        incidental_text=True,
        what_i_see="open book with printed pages",
        must_show_found=(MustShowFinding("open book", True, "book pages visible"),),
    )
    scorer = FixtureScorer(judgements={"book1": judgement})
    scene = _scene(
        visual_query="open book",
        visual_queries=["open book"],
        main_subject="open book",
        must_show=["open book"],
        context="open book on a desk as learning metaphor",
    )
    assert shot_implies_text(scene) is True
    assert effective_vision_score(judgement, scene) == 7.0  # no -1 for books
    result = select_clip(scene, provider, scorer, SelectClipConfig(score_floor=7.0))
    assert result.hit.id == "book1"
    assert result.score == 7.0


def test_near_floor_triple_median_can_flip_accept(caplog: pytest.LogCaptureFixture) -> None:
    """Scores within 1 of the floor are judged 3x; median can flip reject->accept."""
    from vp.providers.pixabay import MustShowFinding, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()

    @dataclass
    class FlipScorer:
        calls: int = 0

        def judge(
            self,
            thumb_url: str,
            terms: list[str],
            *,
            clip_id: str = "",
            tags: str = "",
            scene: dict[str, Any] | None = None,
            cache_suffix: str = "",
        ) -> VisionJudgement:
            del thumb_url, terms, tags, scene
            self.calls += 1
            # First look 6 (reject), retries 8 and 7 → median 7 accept.
            score = {"": 6.0, "near-floor-1": 8.0, "near-floor-2": 7.0}.get(cache_suffix, 6.0)
            return VisionJudgement(
                score=score,
                matches_topic=True,
                what_i_see="green leaf close up",
                must_show_found=(MustShowFinding("green leaf", True, "leaf"),),
            )

    hit = FakeHit("leaf1", tags="leaf, plant, garden, green")
    provider = FakeProvider({"green leaf": [hit]})
    scorer = FlipScorer()
    scene = _scene(
        visual_query="green leaf",
        visual_queries=["green leaf"],
        main_subject="green leaf",
        must_show=["green leaf"],
    )
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig(score_floor=7.0))
    assert result.hit.id == "leaf1"
    assert result.score == 7.0
    assert scorer.calls == 3
    assert any("near_floor_triple" in rec.message for rec in caplog.records)
    assert any("outcome_flipped" in rec.message for rec in caplog.records)


def test_must_show_found_false_hard_rejects() -> None:
    from vp.providers.pixabay import FixtureScorer, MustShowFinding, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("a1", tags="airplane, airport, runway, passenger")
    provider = FakeProvider({"passenger airplane": [hit]})
    scorer = FixtureScorer(
        judgements={
            "a1": VisionJudgement(
                score=9.0,
                matches_topic=True,
                what_i_see="terminal interior only",
                must_show_found=(
                    MustShowFinding("passenger airplane", False, "no aircraft body"),
                    MustShowFinding("airport or runway", True, "terminal windows"),
                ),
            )
        }
    )
    scene = _scene(
        visual_query="passenger airplane",
        visual_queries=["passenger airplane"],
        main_subject="passenger airplane",
        must_show=["passenger airplane", "airport or runway"],
    )
    with pytest.raises(PipelineFailure):
        select_clip(scene, provider, scorer, SelectClipConfig())
    assert provider.downloads == []


def test_post_download_frame_fail_rejects(caplog: pytest.LogCaptureFixture) -> None:
    from vp.providers.pixabay import FixtureScorer, MustShowFinding, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit(
        "f1",
        tags="seedling, plant, growth, sprout",
        frame_fail_reason="median_or_weakest_below_floor",
    )
    provider = FakeProvider({"plant seedling": [hit]})
    scorer = FixtureScorer(
        judgements={
            "f1": VisionJudgement(
                score=10.0,
                matches_topic=True,
                what_i_see="seedling on black",
                must_show_found=(MustShowFinding("seedling or sprout", True, "green sprout"),),
            )
        }
    )
    scene = _scene(
        visual_query="plant seedling",
        visual_queries=["plant seedling"],
        main_subject="plant seedling",
        must_show=["seedling or sprout"],
    )
    with caplog.at_level("INFO"), pytest.raises(PipelineFailure):
        select_clip(scene, provider, scorer, SelectClipConfig())
    assert provider.downloads == ["f1"]
    assert any("frame_check" in rec.message for rec in caplog.records)


def test_resolution_and_multi_cut_rejects(caplog: pytest.LogCaptureFixture) -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    tiny = FakeHit("tiny", tags="leaf, plant", width=640, height=360)
    cuts = FakeHit("cuts", tags="leaf, foliage", cut_count=5)
    good = FakeHit("good", tags="leaf, garden")
    provider = FakeProvider({"leaf": [tiny, cuts, good]})
    scorer = FixtureMapScorer({"tiny": 9.0, "cuts": 9.0, "good": 8.0})
    scene = _scene(visual_query="leaf", visual_queries=["leaf"], main_subject="leaf")
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig(top_k=4, max_downloads=3))
    assert result.hit.id == "good"
    # Equal vision scores prefer higher resolution in the download order.
    assert set(provider.downloads) == {"tiny", "cuts", "good"}
    assert provider.downloads[-1] == "good"
    messages = " ".join(rec.message for rec in caplog.records)
    assert "resolution" in messages
    assert "multi_cut" in messages


def test_matches_topic_false_never_downloads() -> None:
    from vp.providers.pixabay import FixtureScorer, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("off", tags="leaf, plant, foliage")
    provider = FakeProvider({"leaf": [hit], '"leaf"': [hit]})
    scorer = FixtureScorer(
        judgements={
            "off": VisionJudgement(
                score=9.0, matches_topic=False, has_text_or_logo=False, reason="lipstick"
            )
        }
    )
    scene = _scene(visual_query="leaf", visual_queries=["leaf"], main_subject="leaf")
    with pytest.raises(PipelineFailure):
        select_clip(scene, provider, scorer, SelectClipConfig())
    assert provider.downloads == []


def test_tag_synonyms_count_toward_lex_floor() -> None:
    from vp.providers.pixabay import token_coverage

    assert token_coverage(["graduation", "cap"], "graduation, hat, ceremony") == 0.5
    assert (
        token_coverage(
            ["graduation", "cap"],
            "graduation, hat, ceremony",
            synonyms={"cap": ("hat", "mortarboard")},
        )
        == 1.0
    )


def test_synonym_match_selects_at_global_lex_floor() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("grad1", tags="graduation, hat, ceremony, diploma")
    provider = FakeProvider({"graduation cap": [hit]})
    scorer = FixtureMapScorer({"grad1": 9.0})
    scene = _scene(
        visual_query="graduation cap",
        visual_queries=["graduation cap"],
        main_subject="graduation cap",
        tag_synonyms={"cap": ["hat", "mortarboard"]},
        must_show=["graduation"],
    )
    result = select_clip(scene, provider, scorer, SelectClipConfig(lex_floor=0.6))
    assert result.hit.id == "grad1"
    assert result.fallback_tier == "primary"
    assert result.review_required is False


def test_synonym_queries_fallback_after_primary_miss() -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    good = FakeHit("hall1", tags="hospital, hallway, doctors, medical")
    provider = FakeProvider(
        {
            "hospital corridor": [
                FakeHit("lib1", tags="library, corridor, books"),
            ],
            "hospital hallway": [good],
        }
    )
    scorer = FixtureMapScorer({"lib1": 2.0, "hall1": 9.0})
    scene = _scene(
        visual_query="hospital corridor",
        visual_queries=["hospital corridor"],
        main_subject="hospital corridor",
        tag_synonyms={"corridor": ["hallway"]},
        must_show=["hospital"],
        # Raise max_scorer so primary can reject lib1 then synonym path can score hall1.
    )
    result = select_clip(
        scene, provider, scorer, SelectClipConfig(lex_floor=0.6, max_scorer_calls=8)
    )
    assert result.hit.id == "hall1"
    assert result.fallback_tier == "synonym_queries"


def test_relaxed_tier_requires_vision_score_8(caplog: pytest.LogCaptureFixture) -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    weak = FakeHit("h1", tags="hospital, ward, medical")  # lex 0.5 vs corridor
    strong = FakeHit("h2", tags="hospital, clinic, medical")
    provider = FakeProvider({"hospital corridor": [weak, strong]})
    scorer = FixtureMapScorer({"h1": 6.0, "h2": 9.0})
    scene = _scene(
        visual_query="hospital corridor",
        visual_queries=["hospital corridor"],
        main_subject="hospital corridor",
        must_show=["hospital"],
    )
    with caplog.at_level("INFO"):
        result = select_clip(
            scene,
            provider,
            scorer,
            SelectClipConfig(lex_floor=0.6, score_floor=6.0, max_scorer_calls=8),
        )
    assert result.hit.id == "h2"
    assert result.fallback_tier == "relaxed"
    assert result.score == 9.0
    assert any("stock_select" in rec.message and "relaxed" in rec.message for rec in caplog.records)


def test_grayscale_is_demoted_not_hard_rejected() -> None:
    from vp.providers.pixabay import FixtureScorer, VisionJudgement, style_mismatch_reason

    assert (
        style_mismatch_reason(
            VisionJudgement(
                score=9.0,
                what_i_see="bw mountain",
                footage_type="live_action",
                color_mode="grayscale",
            ),
            preferred_footage="live_action",
            preferred_color="color",
        )
        is None
    )
    select_clip, SelectClipConfig = _require_select_clip()
    gray = FakeHit("g1", tags="snow, mountain, peak")
    color = FakeHit("c1", tags="snow, mountain, peak, alpine")
    provider = FakeProvider({"snow mountain": [gray, color]})
    scorer = FixtureScorer(
        judgements={
            "g1": VisionJudgement(
                score=9.0,
                what_i_see="snow peaks in black and white",
                footage_type="live_action",
                color_mode="grayscale",
            ),
            "c1": VisionJudgement(
                score=8.5,
                what_i_see="snow peaks in color",
                footage_type="live_action",
                color_mode="color",
            ),
        }
    )
    scene = _scene(
        visual_query="snow mountain",
        visual_queries=["snow mountain"],
        main_subject="snow mountain",
        stock_style={"footage_type": "live_action", "color_mode": "color"},
    )
    result = select_clip(scene, provider, scorer, SelectClipConfig(score_floor=8.0))
    assert result.hit.id == "c1"
    assert result.color_mode == "color"


def test_must_show_false_never_soft_selects() -> None:
    from vp.providers.pixabay import FixtureScorer, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    hit = FakeHit("m1", tags="hospital, corridor, hallway")
    provider = FakeProvider({"hospital corridor": [hit]})
    scorer = FixtureScorer(
        judgements={
            "m1": VisionJudgement(
                score=3.0,
                matches_topic=False,
                what_i_see="empty hallway without medical cues",
                footage_type="live_action",
                color_mode="color",
                reason="must_show missing",
            )
        }
    )
    scene = _scene(
        visual_query="hospital corridor",
        visual_queries=["hospital corridor"],
        main_subject="hospital corridor",
        must_show=["hospital corridor"],
    )
    with pytest.raises(PipelineFailure):
        select_clip(scene, provider, scorer, SelectClipConfig(score_floor=8.0))
    assert provider.downloads == []


def test_style_mismatch_rejects_illustration_for_live_action_brief(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from vp.providers.pixabay import FixtureScorer, VisionJudgement

    select_clip, SelectClipConfig = _require_select_clip()
    cartoon = FakeHit("c1", tags="graduation, hat, ceremony, diploma")
    photo = FakeHit("p1", tags="graduation, hat, ceremony, students")
    provider = FakeProvider({"graduation cap": [cartoon, photo]})
    scorer = FixtureScorer(
        judgements={
            "c1": VisionJudgement(
                score=10.0,
                what_i_see="cartoon graduation caps",
                footage_type="illustration",
                color_mode="color",
            ),
            "p1": VisionJudgement(
                score=9.0,
                what_i_see="live graduates throwing caps",
                footage_type="live_action",
                color_mode="color",
            ),
        }
    )
    scene = _scene(
        visual_query="graduation cap",
        visual_queries=["graduation cap"],
        main_subject="graduation cap",
        tag_synonyms={"cap": ["hat"]},
        stock_style={"footage_type": "live_action", "color_mode": "color"},
    )
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig())
    assert result.hit.id == "p1"
    assert result.footage_type == "live_action"
    assert any("style_mismatch" in rec.message for rec in caplog.records)


def test_ai_generated_tag_rejected_for_live_action_brief(caplog: pytest.LogCaptureFixture) -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    ai = FakeHit("ai1", tags="hospital, hallway, ai generated, spookey")
    real = FakeHit("r1", tags="hospital, hallway, doctors, medical")
    provider = FakeProvider({"hospital corridor": [ai, real]})
    scorer = FixtureMapScorer({"ai1": 9.0, "r1": 8.0})
    scene = _scene(
        visual_query="hospital corridor",
        visual_queries=["hospital corridor"],
        main_subject="hospital corridor",
        tag_synonyms={"corridor": ["hallway"]},
        stock_style={"footage_type": "live_action", "color_mode": "color"},
    )
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig())
    assert result.hit.id == "r1"
    assert provider.downloads == ["r1"]
    assert any(
        "style_mismatch" in rec.message and "ai_generated" in rec.message for rec in caplog.records
    )


def test_pixabay_api_animation_flag_rejected_for_live_action() -> None:
    from vp.providers.pixabay import hit_conflicts_live_action

    assert hit_conflicts_live_action({"tags": "x", "isAiGenerated": True, "type": "film"}) == (
        "api:isAiGenerated"
    )
    assert hit_conflicts_live_action({"tags": "graduation, hat, cartoon", "type": "animation"}) == (
        "api:type=animation"
    )
    assert (
        hit_conflicts_live_action(
            {"tags": "wedding, bride", "type": "film", "isAiGenerated": False}
        )
        is None
    )


def test_soft_select_blocks_paid_narration_and_approval_unlock() -> None:
    from vp.contracts.base import ArtifactRef
    from vp.contracts.capabilities import StockCandidate
    from vp.providers.pixabay import assert_stock_allows_paid_narration

    soft = StockCandidate(
        clip=ArtifactRef(
            artifact_id="a1",
            tenant_id="t1",
            object_key="obj/a1",
            sha256="0" * 64,
            size_bytes=1,
            media_type="video/mp4",
        ),
        provider="pixabay",
        licence_type="Pixabay Content License",
        attribution_required=False,
        retrieval_date="2026-01-01T00:00:00Z",
        provider_clip_id="356489",
        fallback_tier="soft_select",
        review_required=True,
    )
    with pytest.raises(PipelineFailure) as exc:
        assert_stock_allows_paid_narration([soft])
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED
    assert "paid narration" in str(exc.value).lower() or "review" in str(exc.value).lower()
    # Clean primary stock is allowed through.
    ok = StockCandidate(
        clip=soft.clip,
        provider="pixabay",
        licence_type="Pixabay Content License",
        attribution_required=False,
        retrieval_date="2026-01-01T00:00:00Z",
        provider_clip_id="123",
        fallback_tier="primary",
        review_required=False,
    )
    assert_stock_allows_paid_narration([ok])


def test_soft_select_sets_review_required(caplog: pytest.LogCaptureFixture) -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    only = FakeHit("soft1", tags="hospital, corridor, abandoned")
    provider = FakeProvider({"hospital corridor": [only]})
    scorer = FixtureMapScorer({"soft1": 3.0})
    scene = _scene(
        visual_query="hospital corridor",
        visual_queries=["hospital corridor"],
        main_subject="hospital corridor",
        must_show=["hospital corridor"],
    )
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig())
    assert result.hit.id == "soft1"
    assert result.fallback_tier == "soft_select"
    assert result.review_required is True
    assert any("REVIEW_REQUIRED" in rec.message for rec in caplog.records)


def test_must_not_show_truck_rejects_before_download(caplog: pytest.LogCaptureFixture) -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    truck = FakeHit("truck1", tags="oil, tanker, truck, accident, fuel")
    ship = FakeHit("ship1", tags="oil, tanker, ship, sea, harbor")
    provider = FakeProvider({"oil tanker": [truck, ship]})
    scorer = FixtureMapScorer({"truck1": 10.0, "ship1": 9.0})
    scene = _scene(
        visual_query="oil tanker",
        visual_queries=["oil tanker"],
        main_subject="oil tanker",
        must_show=["oil tanker ship"],
        must_not_show=["truck", "accident"],
        exclude_terms=[],
        sentence="An oil tanker crosses the strait.",
        context="large cargo ship carrying crude oil at sea",
    )
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig())
    assert result.hit.id == "ship1"
    assert provider.downloads == ["ship1"]
    assert any("must_not_show" in rec.message for rec in caplog.records)


def test_ocr_burned_text_reject_tries_next(caplog: pytest.LogCaptureFixture) -> None:
    select_clip, SelectClipConfig = _require_select_clip()
    bad = FakeHit("texty", tags="leaf, plant", has_burned_text=True)
    good = FakeHit("clean", tags="leaf, foliage")
    provider = FakeProvider({"leaf": [bad, good]})
    scorer = FixtureMapScorer({"texty": 9.0, "clean": 8.5})
    scene = _scene(visual_query="leaf", visual_queries=["leaf"], main_subject="leaf")
    with caplog.at_level("INFO"):
        result = select_clip(scene, provider, scorer, SelectClipConfig(top_k=4, max_downloads=2))
    assert result.hit.id == "clean"
    assert provider.downloads == ["texty", "clean"]
    assert any("ocr" in rec.message for rec in caplog.records)
