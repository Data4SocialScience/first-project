"""The pipeline hands the new editing everything it needs, and stops early when it must."""

from __future__ import annotations

import json
import random
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from test_every_style_passes_its_own_check import _narration, _scenes, _seen
from test_r13_b2_narration_duration import _make_pipeline_with_mocks
from test_recipes_and_rhythm import MemoryContext, _edit
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import WordTiming
from vp.db.base import utcnow
from vp.db.models import Approval, Job, TimelineVersionRow
from vp.db.session import session_scope
from vp.failures import PipelineFailure
from vp.gate_view import format_qc
from vp.media.ffmpeg import run_ffmpeg
from vp.media.rhythm import opening_likeness, rhythm_checks, timeline_rhythm
from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
from vp.profiles.style_profile import CaptionStyle, Pacing, StyleProfile
from vp.profiles.targets import ResolvedTargets
from vp.storage import ArtifactStore
from vp.visual_story import fitted_beat_count, story_plan

TENANT = "tenant_default"
SWITCHED_OFF = ("avatar", "video_generation", "image_generation", "music", "sfx", "captions")


class Bench:
    """Steps 5 to 7 of the real pipeline with stand-in services; keeps every request."""

    def __init__(self, tmp_path: Path) -> None:
        self.setup = _make_pipeline_with_mocks(tmp_path, 60.0, 60.0, 720)
        self.requests: dict[str, Any] = {}
        self.voice_length: float | None = 60.0
        self.bindings: dict[str, Any] = {}
        self.report = PipelineReport(job_id="")

    def _run(self, ctx: Any, request: Any, result_type: Any = None, **kwargs: Any) -> Any:
        self.requests[ctx.stage] = request
        result = self.setup["mock_run"](ctx, request, result_type, **kwargs)
        if ctx.stage == "voice":
            result.measured_duration_s = self.voice_length
        return result

    def pipeline(self, session: Any) -> OfflinePipeline:
        pipeline = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=self.setup["store"],
            paths=PipelinePaths(work_dir=self.setup["work"], outputs_dir=self.setup["work"] / "x"),
        )
        pipeline._run = self._run  # type: ignore[method-assign]
        pipeline.resolved_bindings = self.bindings
        pipeline.current_stack_profile = MagicMock(not_used=SWITCHED_OFF)
        return pipeline

    def build(
        self,
        style: StyleProfile,
        *,
        fmt: str = "long_form",
        inserts: Any = (),
        strict: bool = True,
        script_style: str = "",
    ) -> None:
        with session_scope(self.setup["engine"]) as session:
            job = session.get(Job, self.setup["job_id"])
            self.report = PipelineReport(job_id=job.id)
            self.pipeline(session)._run_step5_to_7(
                job=job,
                report=self.report,
                tenant_id=TENANT,
                profile_hashes={"style_profile": "h"},
                script_ref=self.setup["script_ref"],
                shots_ref=self.setup["shots_ref"],
                language="ur",
                fmt=fmt,
                style=style,
                targets=ResolvedTargets(urdu_chars_per_second=12.0),
                brief={
                    "topic": "t",
                    "target_duration_s": 60.0,
                    "strict_checks": strict,
                    "script_style": script_style,
                },
                owner_inserts=list(inserts),
                t1=0.0,
            )


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


# --- stops before money is spent, instead of guessing ---------------------------


def test_a_voice_without_a_length_stops_the_run(bench: Bench) -> None:
    bench.voice_length = None
    with pytest.raises(PipelineFailure, match="without its length"):
        bench.build(StyleProfile(name="s"), strict=False)
    assert "edit_planning" not in bench.requests


def test_an_old_style_stops_before_footage_and_voice(bench: Bench) -> None:
    old = StyleProfile(name="task15_news", pacing=Pacing(min_shot_s=3.0, max_shot_s=4.0))
    with pytest.raises(PipelineFailure, match="old version of the style 'task15_news'"):
        bench.build(old)
    assert bench.requests == {}
    assert bench.setup["get_voice_calls"]() == 0


# --- what the style says reaches the editing --------------------------------------


@pytest.mark.parametrize(
    ("fmt", "voice_s", "film_s"),
    [("long_form", 57.0, 57.7), ("shorts", 57.0, 57.7), ("shorts", 59.8, 60.0)],
)
def test_the_film_stays_a_moment_after_the_last_word(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, fmt: str, voice_s: float, film_s: float
) -> None:
    """Planner and compiler get the same length; a Short at its longest does not pass it."""
    monkeypatch.setattr("vp.pipeline.calm_end_s", lambda _recording: voice_s + 0.7)
    bench.voice_length = voice_s
    spoken = bench.setup["mock_run"]

    def run(ctx: Any, *args: Any, **kwargs: Any) -> Any:
        result = spoken(ctx, *args, **kwargs)
        if ctx.stage == "voice":
            result.word_timings = [WordTiming(word="w", start_s=0.0, end_s=voice_s)]
        return result

    bench.setup["mock_run"] = run
    bench.build(StyleProfile(name="s"), fmt=fmt, strict=False)
    for stage in ("edit_planning", "timeline_building"):
        assert bench.requests[stage].params["total_duration_s"] == pytest.approx(film_s)
    assert bench.requests["timeline_building"].params["narration_duration_s"] == voice_s


def test_the_zoom_limit_of_the_style_reaches_the_planner(bench: Bench) -> None:
    bench.build(StyleProfile(name="s", pacing=Pacing(punch_in_max_zoom=1.0)))
    assert bench.requests["edit_planning"].params["pacing"]["punch_in_max_zoom"] == 1.0


@pytest.mark.parametrize(
    ("look", "fmt", "burned", "used"),
    [
        ("box_word", "long_form", True, "box_word"),
        ("pop_word", "shorts", True, "pop_word"),
        ("word_highlight", "long_form", True, "word_highlight"),
        ("block", "long_form", False, "word_highlight"),
        ("block", "shorts", True, "word_highlight"),
    ],
)
def test_the_caption_look_of_the_style_reaches_the_compiler(
    bench: Bench, look: str, fmt: str, burned: bool, used: str
) -> None:
    bench.build(StyleProfile(name="s", captions=CaptionStyle(style=look)), fmt=fmt)
    params = bench.requests["timeline_building"].params
    assert (params["captions_burned"], params["caption_style"]) == (burned, used)


# --- client clips -------------------------------------------------------------------


def _insert(bench: Bench, data: bytes) -> dict[str, Any]:
    with session_scope(bench.setup["engine"]) as session:
        store = ArtifactStore(session, bench.setup["store"])
        row = store.put(tenant_id=TENANT, job_id=None, data=data, media_type="video/mp4")
        return {"insert_id": "i1", "media": store.ref_dict(row.artifact_id), "media_kind": "video"}


def test_a_client_clip_brings_its_real_length_and_sound(bench: Bench, tmp_path: Path) -> None:
    path = tmp_path / "client.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=160x90:rate=25:duration=1.4", str(path)])
    insert = _insert(bench, path.read_bytes())
    bench.build(StyleProfile(name="s"), inserts=[insert])
    meta = bench.requests["timeline_building"].params["media_meta"]
    clip = meta[insert["media"]["artifact_id"]]
    assert clip["duration_s"] == pytest.approx(1.4, abs=0.05)
    assert clip["has_audio"] is False


def test_a_client_clip_that_cannot_be_read_stops_the_run(bench: Bench) -> None:
    with pytest.raises(PipelineFailure, match="insert i1 cannot be read"):
        bench.build(StyleProfile(name="s"), inserts=[_insert(bench, b"not a video")])
    assert bench.setup["get_voice_calls"]() == 0


# --- not like the client's last videos ------------------------------------------------


def _finished_video(
    session: Any, name: str, starts: list[float], *, tenant: str = TENANT, decision: str = "approved",
    minutes_ago: float = 60.0,
) -> None:  # fmt: skip
    session.add(Job(id=name, tenant_id=tenant, state="done"))
    session.flush()
    session.add(
        TimelineVersionRow(
            id=f"tl_{name}", tenant_id=tenant, job_id=name, version=1, timeline_hash=name,
            content_json={
                "duration_s": 40.0, "video_clips": [{"timeline_start_s": s} for s in starts],
            },
        )
    )  # fmt: skip
    session.add(
        Approval(
            id=f"ap_{name}", tenant_id=tenant, job_id=name, kind="approval2", decision=decision,
            decided_at=utcnow() - timedelta(minutes=minutes_ago),
        )
    )  # fmt: skip


def test_only_the_last_approved_videos_of_the_same_client_count(bench: Bench) -> None:
    with session_scope(bench.setup["engine"]) as session:
        for n in range(4):
            _finished_video(session, f"v{n}", [0.0, 2.0 + n, 9.0], minutes_ago=100 - n)
        _finished_video(session, "other_client", [0.0, 7.1], tenant="tenant_other")
        _finished_video(session, "refused", [0.0, 7.2], decision="rejected")
        job = session.get(Job, bench.setup["job_id"])
        pipeline = bench.pipeline(session)
        expected = [[5.0, 9.0], [4.0, 9.0], [3.0, 9.0]]
        assert pipeline._recent_changes(job) == expected
        # Approved after this job was cut: the planner did not know it, so the check may not use it.
        session.add(
            TimelineVersionRow(
                id="own", tenant_id=TENANT, job_id=job.id, version=1, timeline_hash="h",
                content_json={}, created_at=utcnow() - timedelta(minutes=30),
            )
        )  # fmt: skip
        _finished_video(session, "later", [0.0, 7.3], minutes_ago=5)
        session.flush()
        assert pipeline._recent_changes(job, planned=True) == expected
        assert pipeline._recent_changes(job)[0] == [7.3]


def test_a_failing_database_stops_the_run_instead_of_skipping_the_comparison(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise OperationalError("select", {}, Exception("disk I/O error"))

    monkeypatch.setattr(Session, "scalars", broken)
    with pytest.raises(OperationalError):
        bench.build(StyleProfile(name="s"))
    assert "edit_planning" not in bench.requests


def test_planner_and_finished_file_check_get_the_same_videos(bench: Bench) -> None:
    with session_scope(bench.setup["engine"]) as session:
        _finished_video(session, "earlier", [0.0, 2.5, 6.0])
    bench.build(StyleProfile(name="s"))
    assert bench.requests["edit_planning"].params["recent_changes_s"] == [[2.5, 6.0]]

    class Rendered(Exception):
        pass

    def stop_after_the_check(ctx: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
        bench.requests[ctx.stage] = request
        raise Rendered

    ref = ArtifactRef(
        artifact_id="a", tenant_id=TENANT, object_key="a", sha256="0" * 64, media_type="video/mp4"
    )
    with session_scope(bench.setup["engine"]) as session:
        job = session.get(Job, bench.setup["job_id"])
        pipeline = bench.pipeline(session)
        pipeline._run = stop_after_the_check  # type: ignore[method-assign]
        pipeline._render = lambda *a, **k: SimpleNamespace(artifacts=[ref])  # type: ignore[method-assign]
        pipeline.store = SimpleNamespace(ref_dict=lambda _: ref.model_dump(mode="json"))  # type: ignore[assignment]
        with pytest.raises(Rendered):
            pipeline._run_step8(
                job=job, report=PipelineReport(job_id=job.id), tenant_id=TENANT, timeline_ref=ref,
                tl_hash="h", fmt="long_form", language="ur", style=StyleProfile(name="s"),
                targets=ResolvedTargets(), total_duration=60.0, assets={}, owner_inserts=[],
                stock_res=None, brief={}, synthetic_components=[], profile_hashes={},
                auto_approve=False, approver="t",
            )  # fmt: skip
    assert bench.requests["technical_qc_proxy"].params["recent_changes_s"] == [[2.5, 6.0]]


@pytest.mark.parametrize("target_s", [45, 60])
def test_the_same_text_again_is_cut_differently(target_s: int) -> None:
    pacing = Pacing(min_shot_s=2.0, max_shot_s=6.0, punch_in_max_zoom=1.42).model_dump()
    words = _narration(float(target_s), random.Random(target_s))
    beats = fitted_beat_count(target_s, pacing, 5)
    assert beats
    earlier: list[tuple[float, ...]] = []
    for _ in range(4):
        plan = story_plan(
            _scenes(beats, words),
            {
                "total_duration_s": float(target_s),
                "pacing": pacing,
                "word_timings": words,
                "recent_changes_s": earlier[-3:],
            },
        )
        seen = _seen(plan, float(target_s))
        assert [why for _, ok, why in rhythm_checks(seen, earlier[-3:]) if not ok] == []
        assert all(opening_likeness(seen.changes_s, other) < 0.8 for other in earlier[-3:])
        earlier.append(seen.changes_s)


def test_the_rhythm_read_from_a_timeline_includes_windows_and_jumps() -> None:
    timeline, _ = _edit(MemoryContext())
    found = timeline_rhythm(timeline.model_dump(mode="json"))
    jumps = [c.timeline_start_s + c.transforms[1].t_s for c in timeline.video_clips if c.transforms]
    assert jumps and all(any(abs(j - t) < 0.01 for t in found.changes_s) for j in jumps)
    assert [ok for _, ok, _ in rhythm_checks(found)] == [True, True, True]


@pytest.mark.parametrize("keep", [None, (0.2, 0.6)])
def test_the_planner_knows_what_must_stay_in_view(
    bench: Bench, keep: tuple[float, float] | None
) -> None:
    mock_run = bench.setup["mock_run"]

    def checked(ctx: Any, request: Any, result_type: Any = None, **kwargs: Any) -> Any:
        result = mock_run(ctx, request, result_type, **kwargs)
        if ctx.stage == "stock":
            result.candidates[0].scene_id, result.candidates[0].keep = "s1", keep
        return result

    bench.setup["mock_run"] = checked
    bench.build(StyleProfile(name="s"))
    assert bench.requests["edit_planning"].params["keep"] == ({"s1": keep} if keep else {})


# --- the AI director and the music -------------------------------------------------------


def test_the_profile_switches_the_director_on_with_the_model_of_the_script(bench: Bench) -> None:
    bench.bindings = {"script_writing": {"model": "maker/writer"}, "edit_planning": {}}
    bench.build(StyleProfile(name="s"))
    assert "director" not in bench.requests["edit_planning"].params
    bench.bindings["edit_planning"] = {"model": "script"}
    bench.build(StyleProfile(name="s"))
    assert bench.requests["edit_planning"].params["director"] == {"model": "maker/writer"}


@pytest.mark.parametrize(
    ("script_style", "mood"),
    [("news", "serious"), ("explainer", "calm"), ("marketing", "upbeat"), ("", "neutral")],
)
def test_the_music_fits_the_kind_of_script(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, script_style: str, mood: str
) -> None:
    monkeypatch.setitem(globals(), "SWITCHED_OFF", tuple(x for x in SWITCHED_OFF if x != "music"))
    bench.build(StyleProfile(name="s"), script_style=script_style)
    assert bench.requests["music"].style == mood


def test_a_fallback_of_the_director_is_shown_at_the_check(bench: Bench) -> None:
    bench.build(StyleProfile(name="s"))
    with session_scope(bench.setup["engine"]) as session:
        store = ArtifactStore(session, bench.setup["store"])
        pipeline = bench.pipeline(session)
        assert pipeline._direction(bench.report) is None
        plan = {"direction": {"used": False, "reason": "no answer"}}
        row = store.put(
            tenant_id=TENANT, job_id=None, data=json.dumps(plan).encode(), media_type="application/json"
        )  # fmt: skip
        bench.report.artifacts["edit_plan"] = row.artifact_id
        ref = ArtifactRef.model_validate(store.ref_dict(row.artifact_id))
        passed = SimpleNamespace(overall="pass", checks=())

        class Enough(Exception):
            pass

        def until_the_policy_check(ctx: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
            if ctx.stage == "policy_qc":
                raise Enough
            return passed

        pipeline._run = until_the_policy_check  # type: ignore[method-assign]
        pipeline._render = lambda *a, **k: SimpleNamespace(artifacts=[ref])  # type: ignore[method-assign]
        with pytest.raises(Enough):
            pipeline._run_step8(
                job=session.get(Job, bench.setup["job_id"]), report=bench.report, tenant_id=TENANT,
                timeline_ref=ref, tl_hash="h", fmt="long_form", language="ur",
                style=StyleProfile(name="s"), targets=ResolvedTargets(), total_duration=60.0,
                assets={}, owner_inserts=[], stock_res=None, brief={}, synthetic_components=[],
                profile_hashes={}, auto_approve=False, approver="t",
            )  # fmt: skip
    shown = "\n".join(format_qc(bench.report.qc))
    assert "warning — the automatic edit was used: no answer" in shown
