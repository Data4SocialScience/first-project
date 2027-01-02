"""The finished edit is looked at once more, and new videos do not repeat the clips of old ones."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.builtins.edit_adapters import _photo_movement
from vp.adapters.registry import AdapterRegistry
from vp.approvals import decide, latest
from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared
from vp.media.ffmpeg import run_ffmpeg
from vp.pipeline import OfflinePipeline, PipelinePaths, _first_picture, _video_about
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.providers import coverr, pixabay
from vp.storage import FilesystemObjectStore
from vp.visuals import direct, shown
from vp.visuals.last_look import shots_on_screen
from vp.visuals.settle import Rank, Settled

ROOT = Path(__file__).resolve().parents[1]


def _word(text: str, start: float, end: float) -> dict[str, Any]:
    return {"word": text, "start_s": start, "end_s": end}


def _clip(scene: str, start: float, **changes: Any) -> dict[str, Any]:
    intent = {"scene_id": scene, "provider": "pixabay", "provider_clip_id": scene + "-id"}
    clip = {"timeline_start_s": start, "source_in_s": 0.0, "source_out_s": 2.0, "speed": 1.0}
    return clip | {"visual_intent": intent | changes.pop("intent", {})} | changes


def test_each_picture_gets_the_words_that_are_heard_with_it() -> None:
    words = [_word(w, n * 0.5, n * 0.5 + 0.4) for n, w in enumerate("abcdefgh")]
    found = shots_on_screen(
        {
            "video_clips": [
                _clip("one", 0.0),
                _clip("slow", 2.0, source_in_s=1.0, source_out_s=2.0, speed=0.8),
                _clip("person", 0.0, intent={"provider_clip_id": None}),
                _clip("own", 0.0, intent={"provider": "owner"}),
                _clip("after the voice", 9.0),
            ]
        },
        words,
    )
    assert set(found) == {"one", "slow"}
    assert (found["one"]["words"], found["one"]["before"]) == ("a b c d", "")
    assert found["one"]["after"] == "e f g h"
    slow = found["slow"]
    assert (slow["words"], slow["before"], slow["after"]) == ("e f g", "a b c d", "h")
    assert (slow["from_s"], slow["to_s"], slow["length_s"]) == (1.0, 2.0, 1.25)


def test_a_picture_behind_the_clients_clip_is_not_checked() -> None:
    insert = _clip("insert", 0.0, is_pinned_insert=True, insert_id="i1", source_out_s=2.5)
    timeline = {
        "video_clips": [_clip("one", 0.0), _clip("two", 2.0), insert],
        "pinned_inserts": [{"insert_id": "i1", "treatment": {"placement": "full_frame"}}],
    }
    words = [_word("a", 0.5, 1.0), _word("b", 2.6, 3.0)]
    assert set(shots_on_screen(timeline, words)) == {"two"}


def test_the_clips_of_the_last_videos_are_known(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(shared, "SPEND_DB_PATH", tmp_path / "spend.db")
    assert shown.earlier_clips("t", "new") == []
    shown.remember("t", "old", ["1", "2"])
    shown.remember("other client", "x", ["9"])
    shown.remember("t", "new", ["3"])
    with shown.path().open("a", encoding="utf-8") as record:
        record.write("damaged\n")
    shown.remember("t", "old", ["2", "4"])  # the same video, finished again
    assert shown.earlier_clips("t", "new") == ["2", "4"]
    for number in range(shown.LAST_VIDEOS):
        shown.remember("t", f"later {number}", [f"c{number}"])
    assert "2" not in shown.earlier_clips("t", "new")
    monkeypatch.setattr(shared, "SPEND_DB_PATH", tmp_path / "missing" / "spend.db")
    shown.remember("t", "old", ["1"])  # no folder: no memory, and no stop


def test_photos_move_differently_and_never_show_an_edge() -> None:
    moves = [_photo_movement(number, 3.0) for number in range(4)]
    assert len({tuple((t.scale, t.x) for t in move) for move in moves}) == 4
    for move in moves:
        assert [t.t_s for t in move] == [0.0, 3.0]
        assert move[0] != move[1]
        assert all(abs(t.x) <= (t.scale - 1) / 2 for t in move)


SHOTS = [(beat, size) for beat in range(3) for size in ("wide", "medium", "close")]


@pytest.fixture
def studio(session: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The offline pipeline with the real editing. Planner and library are stand-ins."""
    monkeypatch.setenv("VP_PICTURE_DIRECTION", "on")
    registry = AdapterRegistry()
    planner, stock = BUILTIN_ADAPTERS["fake_shot_planner"], BUILTIN_ADAPTERS["fake_stock"]

    class Library(stock):  # type: ignore[misc, valid-type]
        adapter_id = "pixabay_stock"
        last_look_fails: PipelineFailure | None = None

        def clip(self, scene: str, name: str, number: int) -> dict[str, Any]:
            path = tmp_path / f"clip_{number % 3}.mp4"
            if not path.exists():
                colour = ("0xC03030", "0x3030C0", "0xD0D0D0")[number % 3]
                film = f"color=c={colour}:s=320x180:r=30:d=8,noise=alls=20:allf=t"
                run_ffmpeg(["-f", "lavfi", "-i", film, "-pix_fmt", "yuv420p", str(path)])
            art = self.ctx.write_artifact(
                path.read_bytes() + name.encode(), media_type="video/mp4",
                adapter_id=self.adapter_id, adapter_version=self.version,
            )  # fmt: skip
            return {"provider": "coverr", "licence_type": coverr.LICENCE_TYPE, "clip": art,
                    "attribution_required": True, "retrieval_date": "2026-12-28",
                    "duration_s": 8.0, "scene_id": scene, "provider_clip_id": name,
                    "query": f"thing {scene[1]} {scene[2:]}", "actual_shot_size": "wide", "grade": "good"}  # fmt: skip

        def execute(self, request: Any) -> Any:
            self.asked.append(request)
            if "last_look" in request.params:
                if self.last_look_fails:
                    raise self.last_look_fails
                found, metrics = [self.clip("s1medium", "coverr:better", 1)], []
            else:
                found = [
                    self.clip(f"s{beat}{size}", f"coverr:{beat}{size}", number)
                    for number, (beat, size) in enumerate(SHOTS)
                ]
                metrics = [{"code": "picture_direction", "detail": {"world": "a calm city"}}]
            return {"request_id": "r", "adapter_id": self.adapter_id,
                    "adapter_version": self.version, "artifacts": [c["clip"] for c in found],
                    "candidates": found, "metrics": metrics}  # fmt: skip

    for cls in (*BUILTIN_ADAPTERS.values(), Library):
        registry.register(cls.manifest(), cls)

    def plan(self: Any, request: Any) -> Any:
        script = json.loads(self.ctx.read_bytes(request.script_ref.artifact_id))
        segments = script["segments"]
        scenes = [
            {"scene_id": f"s{beat}{size}", "visual_source": "stock", "context": "somewhere",
             "script_segment_ids": [segments[beat % len(segments)]["segment_id"]],
             "visual_query": f"thing {beat} {size}", "main_subject": f"thing {beat} {size}",
             "visual_queries": [f"thing {beat} {size}", "thing"], "shot_size": size,
             "beat_id": f"b{beat}", "section_id": "all"}
            for beat, size in SHOTS
        ]  # fmt: skip
        art = self.ctx.write_artifact(
            json.dumps({"scenes": scenes}).encode(), media_type="application/json",
            adapter_id=self.adapter_id, adapter_version=self.version,
        )  # fmt: skip
        return {"request_id": "r", "adapter_id": self.adapter_id,
                "adapter_version": self.version, "artifacts": [art], "scenes": scenes}  # fmt: skip

    Library.asked = []  # type: ignore[attr-defined]
    monkeypatch.setattr(planner, "execute", plan)
    profile = load_stack_profile(ROOT / "config" / "profiles" / "offline_fake.yaml")
    bindings = dict(profile.bindings)
    bindings["stock_broll"] = bindings["stock_broll"].model_copy(
        update={"adapter": "pixabay_stock"}
    )
    bindings["edit_planning"] = bindings["edit_planning"].model_copy(
        update={"adapter": "edit_planner"}
    )
    Library.bindings = bindings  # type: ignore[attr-defined]  # a test may bind more
    pipe = OfflinePipeline(
        session, registry, FilesystemObjectStore(tmp_path / "objects"),
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config" / "fonts"),
    )  # fmt: skip

    def preview(topic: str = "Green tea", **more: Any) -> Any:
        report = pipe.run(
            brief={"topic": topic, "language": "en", "format": "long_form",
                   "target_duration_s": 20, "synthetic_disclosure": True} | more,
            owner_inserts=[],
            style=load_style_profile(ROOT / "config" / "style_profiles" / "fast_explainer.yaml"),
            stack_profile=profile.model_copy(update={"bindings": bindings}),
            auto_approve=False, render_shorts=False,
        )  # fmt: skip
        return approve(report.job_id, "approval1")

    def approve(job_id: str, kind: str) -> Any:
        row = latest(session, job_id=job_id, kind=kind)
        decide(session, approval_id=row.id, decision="approved", decided_by="Dev Tester",
               approver_role="developer_test", notes="Offline test",
               bundle_hash=row.required_config_hash)  # fmt: skip
        return pipe.resume(job_id)

    return pipe, Library, preview, approve


def _timeline(pipe: Any, report: Any) -> dict[str, Any]:
    return json.loads(pipe.store.get_bytes(report.artifacts["timeline"]))


def test_a_wrong_picture_is_exchanged_after_the_cut(studio: Any) -> None:
    pipe, library, preview, approve = studio
    report = preview()
    assert report.status == "waiting_approval", report.errors

    _, last = library.asked
    given = last.params["last_look"]
    assert given["direction"] == {"world": "a calm city"}
    assert all(row["words"] for row in given["shots"].values())
    in_use = {f"coverr:{beat}{size}" for beat, size in SHOTS}
    assert in_use <= set(last.representation_rules["excluded_pixabay_ids"])

    clips = {c["visual_intent"]["scene_id"]: c for c in _timeline(pipe, report)["video_clips"]}
    assert clips["s1medium"]["visual_intent"]["provider_clip_id"] == "coverr:better"
    assert clips["s1wide"]["visual_intent"]["provider_clip_id"] == "coverr:1wide"
    assert report.qc["policy"]["publishing_blocked"] is False

    report = approve(report.job_id, "approval2")
    assert report.status == "completed", report.errors
    # The post carries the library's credit, and the next video leaves these clips out.
    record = json.loads(pipe.store.get_bytes(report.artifacts["publish_record"]))
    assert record
    credited = [row for row in _saved(pipe, report.job_id) if row.adapter_id == "library_credit"]
    assert (
        coverr.POST_CREDIT
        in json.loads(pipe.store.get_bytes(credited[0].artifact_id))["description"]
    )
    assert "coverr:better" in shown.earlier_clips("tenant_default", "another")
    assert "coverr:1medium" not in shown.earlier_clips("tenant_default", "another")
    library.asked.clear()
    preview("Black coffee")
    assert "coverr:better" in library.asked[0].representation_rules["excluded_pixabay_ids"]


class _Enough(BaseException):
    """Ends a run at the picture step; everything after it only takes time."""


@pytest.mark.parametrize(
    ("brief", "about"),
    [
        ({"topic": "Green tea", "audience_region": " Pakistan "},
         {"topic": "Green tea", "audience": "Pakistan"}),
        ({"topic": "سبز چائے"}, {"topic": "سبز چائے"}),
    ],
)  # fmt: skip
def test_the_picture_step_gets_the_topic_and_the_region(
    studio: Any, monkeypatch: pytest.MonkeyPatch, brief: dict[str, str], about: dict[str, str]
) -> None:
    _, library, preview, _ = studio
    asked = []

    def stop(self: Any, request: Any) -> Any:
        asked.append(request)
        raise _Enough

    monkeypatch.setattr(library, "execute", stop)
    with pytest.raises(_Enough):
        preview(**brief)
    assert asked[0].params["video_about"] == about


def test_the_first_picture_of_the_script_goes_to_the_picture_step() -> None:
    assert _first_picture({"first_picture": " A  clay pot "}) == {"first_picture": "A clay pot"}
    for nothing in ({}, {"first_picture": " "}, {"first_picture": 5}):
        assert _first_picture(nothing) == {}


@pytest.mark.parametrize("nothing", [{}, {"topic": " ", "audience_region": None}, {"topic": 5}])
def test_a_brief_without_topic_and_region_adds_nothing(nothing: dict[str, Any]) -> None:
    assert _video_about(nothing) == {}


def _saved(pipe: Any, job_id: str) -> list[Any]:
    from vp.db.models import ArtifactRow

    return list(pipe.session.query(ArtifactRow).filter(ArtifactRow.job_id == job_id))


def test_a_last_look_that_breaks_keeps_the_pictures(studio: Any) -> None:
    pipe, library, preview, _ = studio
    library.last_look_fails = PipelineFailure(FailureType.RETRYABLE, "the library is down")
    report = preview()
    assert report.status == "waiting_approval", report.errors
    assert any("last look" in warning for warning in report.warnings)
    ids = {c["visual_intent"]["provider_clip_id"] for c in _timeline(pipe, report)["video_clips"]}
    assert "coverr:1medium" in ids and "coverr:better" not in ids


def test_a_spending_limit_still_stops_the_last_look(studio: Any) -> None:
    _, library, preview, _ = studio
    library.last_look_fails = PipelineFailure(FailureType.BUDGET_BLOCKED, "the cap is reached")
    with pytest.raises(PipelineFailure, match="cap is reached"):
        preview()


def test_the_edit_finds_two_pictures_that_changed_places(studio: Any, monkeypatch: Any) -> None:
    """The whole film, with the picture records that the program itself writes.

    A free trial on 31 December 2026 stopped here, after the voice: a moved picture still carried
    the planned words of its old shot, and the edit did not find it.
    """
    pipe, library, preview, _ = studio
    first_search = library.execute

    def swap(scenes: Any, picked: Any, *, fits_in: Any, **parts: Any) -> Any:
        def moved(clip_of: str, shot: str) -> Settled:
            return Settled(fits_in(picked[clip_of], shot), Rank.FITS, "", "other place")

        rest = {s: Settled(c, Rank.FITS, "", "first") for s, c in picked.items()}
        return rest | {"s1wide": moved("s1close", "s1wide"), "s1close": moved("s1wide", "s1close")}

    monkeypatch.setattr(pixabay, "settle", swap)

    def execute(self: Any, request: Any) -> Any:
        if "last_look" not in request.params:
            return first_search(self, request)
        self.asked.append(request)
        self.ctx.extra.setdefault("aspect_ratio", request.aspect_ratio)
        return pixabay.PixabayStock(self.ctx)._last_look(
            request, self.ctx, [dict(s) for s in request.scenes],
            request.params["last_look"]["shots"], None, direction=direct.Direction("w", {}),
        )  # fmt: skip

    monkeypatch.setattr(library, "execute", execute)
    report = preview()
    assert report.status == "waiting_approval", report.errors
    clips = {c["visual_intent"]["scene_id"]: c for c in _timeline(pipe, report)["video_clips"]}
    used = {shot: clips[shot]["visual_intent"]["provider_clip_id"] for shot in clips}
    assert (used["s1wide"], used["s1close"]) == ("coverr:1close", "coverr:1wide")
    assert used["s1medium"] == "coverr:1medium"
