"""The speaking person inside `vp run`: only the seconds on screen are made and paid (offline)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import pytest

from vp.adapters import lipsync_person
from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.lipsync_jobs import Engine
from vp.adapters.lipsync_person import (
    Person,
    PresenterPerson,
    appearances_in,
    join_track,
    show_the_person,
    whole_talk,
)
from vp.adapters.lipsync_presenters import Presenter
from vp.contracts.capabilities import AvatarRequest
from vp.db.models import Job, LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex
from vp.ledger import shared
from vp.ledger.service import LedgerService
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.profiles.targets import ResolvedTargets
from vp.storage import ArtifactStore, FilesystemObjectStore

VOICE = "computer-voice"
SIZE = (640, 360)


def film(path: Path, frames: int, colour: str = "0x20A040") -> None:
    """A moving picture in one colour, so a missing or frozen stretch is seen."""
    run_ffmpeg(
        ["-f", "lavfi", "-i",
         f"color=c={colour}:s={SIZE[0]}x{SIZE[1]}:r=25,noise=alls=12:allf=t", "-frames:v",
         str(frames), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
        timeout_s=120,
    )  # fmt: skip


class FakeEngine(Engine):
    """Does what the engine does on disk; its paid job is a green moving picture."""

    sent: ClassVar[list[str]] = []
    trouble = ""

    def check(self) -> None:
        pass

    def run(self, *args: str | Path, timeout: float = 0) -> dict[str, Any]:
        command, plan = str(args[0]), Path(args[1])
        if command == "check-video":
            folder = Path(args[2])
            folder.mkdir(parents=True, exist_ok=True)
            made: dict[str, Any] = {"frames": 100, "canvas": list(SIZE), "problems": []}
            for name in ("base", "back"):
                (folder / name).write_bytes(name.encode() + plan.read_bytes())
                made |= {name: str(folder / name)}
                made |= {f"{name}_sha256": sha256_hex((folder / name).read_bytes())}
            return {"ok": True, **made, "warnings": [], "face_area": [1, 2, 3, 4]}
        if command == "cut":
            rows = json.loads(plan.read_text())["appearances"]
            return {
                "ok": True,
                "items": [
                    {"id": r["id"], "frames": r["frames"]}
                    | {k: {"sha256": canonical_hash([k, r])} for k in ("video", "audio")}
                    for r in rows
                ],
            }
        if command == "plan":
            items = json.loads(Path(args[3]).read_text())["items"]
            limits = {"highest_cost_cents": 90, "minutes": 20, "hourly_usd": 2.5}
            identity = canonical_hash([str(args[2]), items])
            plan.write_text(json.dumps({"identity": identity, "items": items, "limits": limits}))
            return {"ok": True, **limits}
        made = json.loads(plan.read_text())
        folder = Path(args[args.index("--state") + 1]) / made["identity"]
        if command == "consent":
            covered = {
                f["sha256"]
                for n, a in enumerate(args)
                if a == "--consent"
                for f in json.loads(Path(args[n + 1]).read_text())["files"]
            }
            wanted = {i[k]["sha256"] for i in made["items"] for k in ("video", "audio")}
            if not wanted <= covered:
                return {"ok": False, "error": "NO_RECORDED_PERMISSION"}
            return {"ok": True, "highest_cost_cents": 90}
        if command == "submit" and not (folder / "invoked.json").exists():
            if self.trouble == "power cut before":
                raise KeyboardInterrupt
            assert shared.status(400, 300)["total_minor"] >= 90, "counted before it is sent"
            (folder / "invoked.json").write_text("{}")
            self.sent.append(made["identity"])
            if self.trouble == "power cut after":
                raise KeyboardInterrupt
        if command == "status":
            return {"ok": True, "state": "RUNNING" if self.trouble == "slow" else "COMPLETED"}
        if command == "fetch":
            done = []
            for item in made["items"]:
                video = folder / f"{item['id']}.mp4"
                film(video, item["frames"])
                done.append({"id": item["id"], "video": str(video), "frames": item["frames"]})
            left = [done.pop()["id"]] if self.trouble == "one missing" else []
            return {"ok": True, "done": done, "missing": left}
        return {"ok": True, "job_id": "b" * 24}


def set_up(tmp_path: Path, *, route: str = "video", **consent: Any) -> dict[str, Any]:
    """A person who was set up, looked at and has signed; returns the brief's settings."""
    source = tmp_path / "me.mp4"
    source.write_bytes(b"recording")
    made_from = ["c" * 64, "d" * 64] if route == "photo" else []
    settings = {
        "engine": str(tmp_path),
        "python": "python",
        "account": "tester",
        "bucket": "private",
        "state": str(tmp_path / "state"),
        "library": str(tmp_path / "people"),
        "model": "tbdub",
    }
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    presenter = Presenter(settings["library"], "aisha")
    record = presenter.set_up(FakeEngine("", ""), source, route=route, made_from=made_from)
    presenter.approve(by="Test Person", seen_sha256=record["base"]["base_sha256"])
    signed = {
        "status": "CONFIRMED",
        "covers_new_videos": True,
        "covers_face": True,
        "covers_voice": True,
        "voice_ids": [VOICE],
        "files": [
            {"kind": "face", "sha256": x} for x in made_from or [sha256_hex(source.read_bytes())]
        ],
        **consent,
    }
    (presenter.folder / "consents").mkdir()
    (presenter.folder / "consents" / "aisha.json").write_text(json.dumps(signed))
    return {"settings": str(tmp_path / "settings.json"), "presenter": "aisha"}


def spend_file(folder: Path, run_id: str, **changes: Any) -> Path:
    path = folder / f"{run_id}.json"
    record = {
        "provider": "*",
        "currency": "USD",
        "max_budget_minor": 300,
        "presenter_max_minor": 150,
        "purpose": "test video",
        "approved_by": "Test Person",
        "expires_at": (datetime.now(UTC) + timedelta(hours=3)).isoformat(),
        **changes,
    }
    path.write_text(json.dumps({k: v for k, v in record.items() if v is not None}))
    return path


@pytest.fixture
def allowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "approvals"
    folder.mkdir()
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(folder))
    monkeypatch.setattr(lipsync_person, "Engine", FakeEngine)
    monkeypatch.setattr(FakeEngine, "sent", [])
    monkeypatch.setattr(FakeEngine, "trouble", "")
    return folder


@pytest.fixture
def make(session: Any, tmp_path: Path, allowed: Path) -> Any:
    session.add(Job(id="job", tenant_id="t", format="long_form"))
    session.flush()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    voice, words = (
        store.ref_dict(store.put(tenant_id="t", job_id="job", data=d, media_type=m).artifact_id)
        for d, m in ((b"voice", "audio/wav"), (b"[]", "application/json"))
    )
    lipsync = set_up(tmp_path)
    ledger = LedgerService(session, ResolvedTargets(), job_id="job")
    LedgerService.register_for_job("job", ledger)

    def run(voice_id: str = VOICE) -> Path:
        ctx = AdapterRunContext(
            stage_ctx=StageContext("t", "job", "avatar", store, {}), stage_run_id="run"
        )
        request = AvatarRequest(
            tenant_id="t",
            job_id="job",
            narration_ref=voice,
            timing_map_ref=words,
            language="en",
            duration_s=10.4,
            aspect_ratio="16:9",
            continuity_group="cg",
            params={
                "lipsync": lipsync,
                "route": "footage",
                "voice_id": voice_id,
                "voice_s": 10.0,
                "appearances": [
                    {"id": "a1", "start_s": 0.0, "end_s": 2.0},
                    {"id": "a2", "start_s": 7.0, "end_s": 10.0},
                ],
            },
        )
        result = PresenterPerson(ctx).execute(request)
        target = tmp_path / "track.mp4"
        target.write_bytes(store.get_bytes(result["video"]["artifact_id"]))
        return target

    yield run
    LedgerService.unregister_for_job("job")


def _light(video: Path, at_s: float) -> float:
    """Mean brightness of one picture."""
    log = run_ffmpeg(
        ["-loglevel", "info", "-ss", str(at_s), "-i", str(video), "-frames:v", "1", "-vf",
         "signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-"],
        full_stderr=True,
    )  # fmt: skip
    return float(log.split("YAVG=")[1].split()[0])


def _total() -> int:
    return int(shared.status(400, 300)["total_minor"])


def test_one_job_makes_only_the_seconds_on_screen(make: Any, allowed: Path, session: Any) -> None:
    spend_file(allowed, "job")
    track = make()
    assert abs(ffprobe(track).duration_s - 10.4) < 0.03
    # Half a second more on both sides, black where the person is hidden, no black end.
    seen = [_light(track, t) > 40 for t in (0.0, 1.9, 2.4, 2.6, 6.4, 6.6, 9.9, 10.3)]
    assert seen == [True, True, True, False, False, True, True, True]
    entry = session.query(LedgerEntry).one()
    assert (entry.state, entry.stage, len(FakeEngine.sent), _total()) == (
        "RECONCILING",
        "avatar",
        1,
        90,
    )
    # The later calls of this run see what the presenter uses, and nothing is sent twice.
    assert json.loads((allowed / "job.json").read_text())["spent_minor"] == 90
    spend_file(allowed, "job", expires_at="2026-12-01T00:00:00+00:00")
    make()
    assert (len(FakeEngine.sent), _total()) == (1, 90)


@pytest.mark.parametrize(
    "changes",
    [
        {"presenter_max_minor": None},
        {"presenter_max_minor": 89},
        {"presenter_max_minor": True},
        {"max_budget_minor": 100, "spent_minor": 11},
        {"expires_at": "2026-12-01T00:00:00+00:00"},
        {"approved_by": "owner"},
        {"currency": "PKR"},
    ],
)
def test_nothing_is_sent_beyond_the_owners_amount(make: Any, allowed: Path, changes: Any) -> None:
    spend_file(allowed, "job", **changes)
    with pytest.raises(PipelineFailure):
        make()
    assert FakeEngine.sent == [] and _total() == 0


@pytest.mark.parametrize("trouble", ["power cut before", "power cut after"])
def test_a_power_cut_never_sends_or_counts_twice(
    make: Any, allowed: Path, trouble: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    spend_file(allowed, "job")
    monkeypatch.setattr(FakeEngine, "trouble", trouble)
    with pytest.raises(KeyboardInterrupt):
        make()
    monkeypatch.setattr(FakeEngine, "trouble", "")
    make()
    assert (len(FakeEngine.sent), _total()) == (1, 90)


def test_a_part_that_did_not_come_back_stops_the_video(
    make: Any, allowed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spend_file(allowed, "job")
    monkeypatch.setattr(FakeEngine, "trouble", "one missing")
    with pytest.raises(PipelineFailure, match="did not deliver"):
        make()


@pytest.mark.parametrize(
    "consent",
    [
        {"status": "DRAFT"},
        {"covers_new_videos": None},
        {"covers_face": False},
        {"files": [{"kind": "face", "sha256": "e" * 64}]},
        {"voice_ids": ["another voice"]},
        {"covers_voice": False},
    ],
)
def test_no_signed_permission_no_video(tmp_path: Path, allowed: Path, consent: Any) -> None:
    person = Person.of({"lipsync": set_up(tmp_path, **consent)})
    with pytest.raises(PipelineFailure, match="permission") as stop:
        person.check("footage", VOICE)
    assert stop.value.failure_type is FailureType.POLICY_BLOCKED


def test_both_routes_are_the_same_after_the_set_up(tmp_path: Path, allowed: Path) -> None:
    person = Person.of({"lipsync": set_up(tmp_path, route="photo")})
    assert person.check("photo", VOICE)["route"] == "photo"
    with pytest.raises(PipelineFailure, match="made from a photo"):
        person.check("footage", VOICE)
    only_photo = {"files": [{"kind": "face", "sha256": "c" * 64}]}
    (tmp_path / "two").mkdir()
    person = Person.of({"lipsync": set_up(tmp_path / "two", route="photo", **only_photo)})
    with pytest.raises(PipelineFailure, match="permission"):
        person.check("photo", VOICE)  # the person whose head movement it is has not signed


def _scene(beat: int, size: str, **more: Any) -> dict[str, Any]:
    name = f"{beat}{size}"
    return {"scene_id": name, "beat_id": f"b{beat}", "shot_size": size} | more


def test_the_person_opens_each_thought_and_says_the_last_words() -> None:
    scenes = [_scene(b, s) for b in range(4) for s in ("wide", "medium", "close")]
    scenes[3]["card_kind"] = "number"
    shown = show_the_person([{**s, "visual_source": "stock"} for s in scenes])
    assert [s["scene_id"] for s in shown if s["visual_source"] == "avatar"] == [
        "0wide",
        "1close",
        "3close",
    ], "a number card stays, and two scenes with the person never touch"


def test_only_the_seconds_of_the_edit_are_ordered() -> None:
    def scene(source: str, start: float, length: float) -> dict[str, Any]:
        return {
            "source_policy": {"primary": source},
            "timeline_start_s": start,
            "target_duration_s": length,
        }

    plan = {
        "visual_story": True,
        "scenes": [scene("avatar", 0, 3), scene("stock", 3, 4), scene("avatar", 7, 4)],
    }
    assert appearances_in(plan, 10.03) == [
        {"id": "a1", "start_s": 0.0, "end_s": 3.0},
        {"id": "a2", "start_s": 7.0, "end_s": 10.0},
    ]
    with pytest.raises(PipelineFailure, match="exact seconds"):
        appearances_in({**plan, "visual_story": False}, 10)
    words = [{"start_s": 0, "end_s": 1}, {"start_s": 1.4, "end_s": 2}, {"start_s": 2, "end_s": 3}]
    assert whole_talk(words, 3.0)[0]["pauses_s"] == [1.2]


def test_a_track_with_overlapping_clips_is_refused(tmp_path: Path) -> None:
    clips = [(0, 50, tmp_path / "a.mp4"), (40, 50, tmp_path / "b.mp4")]
    with pytest.raises(PipelineFailure, match="overlap"):
        join_track(clips, 10, SIZE, tmp_path / "track.mp4")
