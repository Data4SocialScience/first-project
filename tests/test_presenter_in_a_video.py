"""The speaking person inside `vp run`: only the seconds on screen are made and paid (offline)."""

from __future__ import annotations

import json
import math
import random
import sqlite3
from datetime import UTC, datetime, timedelta
from itertools import pairwise, product
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest
import yaml

from vp.adapters import lipsync_person
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.lipsync_jobs import Engine
from vp.adapters.lipsync_person import (
    CLOSEST,
    Person,
    PresenterPerson,
    appearances_in,
    fills_vertical,
    join_track,
    show_the_person,
    whole_talk,
)
from vp.adapters.lipsync_presenters import Presenter
from vp.adapters.registry import AdapterRegistry
from vp.approvals import decide, latest, owner_approved
from vp.contracts.capabilities import AvatarRequest
from vp.db.models import ArtifactRow, Job, LedgerEntry, RightsRecordRow
from vp.domain.lipsync_rights import real_lipsync_components
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex
from vp.ledger import shared
from vp.ledger.service import LedgerService
from vp.media.ffmpeg import ffprobe, run_ffmpeg
from vp.media.voice_check import calm_end_s
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import load_stack_profile, validate_profile
from vp.profiles.style_profile import load_style_profile
from vp.profiles.targets import ResolvedTargets
from vp.recipes import JUMP_SCALES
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
            return {"ok": True, **made, "warnings": [], "face_area": [260, 30, 380, 160]}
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
        "model_licence": {"licence": "Test-1.0", "evidence": "page", "checked_by": "Test Person"},
    }
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    presenter = Presenter(settings["library"], "aisha")
    record = presenter.set_up(FakeEngine("", ""), source, route=route, made_from=made_from)
    presenter.approve(by="Test Person", seen_sha256=record["base"]["base_sha256"])
    signed = {
        "status": "CONFIRMED",
        "covers_new_videos": True,
        "commercial_use": True,
        "evidence_path": "signed.pdf",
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
    # One video, one id: a total amount for test videos sees the presenter's money too.
    with sqlite3.connect(shared.path()) as record:
        assert record.execute("SELECT entry_key, job_id FROM spend").fetchall() == [
            (entry.id, "job")
        ]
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
        {"commercial_use": False},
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


def by_word(**changes: Any) -> dict[str, Any]:
    """The owner's word instead of a signed paper, for `set_up`."""
    return {
        "schema": "presenter-owner-word-1",
        "status": "OWNER_SAID_YES",
        "person_agreed": True,
        "signed_paper": False,
        "owner_said": "run the test",
        "said_by": "Test Person",
        "said_on": "2026-12-28",
        "purposes": ["test-video"],
        **changes,
    }


def test_the_owners_word_opens_only_a_video_marked_as_a_test(
    tmp_path: Path, allowed: Path, session: Any
) -> None:
    lipsync = set_up(tmp_path, **by_word())
    for brief in ({}, {"test_run": False}, {"test_run": "yes"}):
        with pytest.raises(PipelineFailure, match="no signed permission"):
            Person.of({"lipsync": lipsync, **brief}).check("footage", VOICE)

    person = Person.of({"lipsync": lipsync, "test_run": True})
    record = person.check("footage", VOICE)
    with pytest.raises(PipelineFailure, match="voice"):
        person.check("footage", "another voice")
    plan = tmp_path / "plan.json"
    clip = {"video": {"sha256": "1" * 64}, "audio": {"sha256": "2" * 64}}
    plan.write_text(json.dumps({"items": [clip]}))
    (written,), purpose = person.consents_for(plan, VOICE)
    sent = json.loads(Path(written).read_text())
    assert purpose == "test-video" and sent["signed_paper"] is False
    assert {"kind": "computer_voice", "voice": VOICE, "sha256": "2" * 64} in sent["files"]

    # In the books it is the owner's word, never a cleared or signed permission.
    person.carry_over_rights(session, "t", VOICE)
    rows = session.query(RightsRecordRow).all()
    face, model = real_lipsync_components("t", record["source_sha256"], rows, "TaoLiveAIGC/TBDub")
    assert (face["consent"], face["commercial_use_cleared"]) == ("owner_word", False)
    assert "nothing signed" in face["licence_type"] and "run the test" in face["evidence_ref"]
    assert model["commercial_use_cleared"] is True


def material(**changes: Any) -> dict[str, Any]:
    """Test material that the owner gave; nobody asked the person. For `set_up`."""
    return {
        **by_word(),
        "schema": "presenter-test-material-1",
        "status": "GIVEN_BY_OWNER",
        "person_agreed": "NOT_ASKED",
        "shows_a_child": False,
        "material": "a stock photo",
        "owner_said": "For the testing, we can use anything.",
        **changes,
    }


def _nobody_checked_the_licence(lipsync: dict[str, Any]) -> None:
    file = Path(lipsync["settings"])
    settings = json.loads(file.read_text())
    settings["model_licence"]["checked_by"] = ""
    file.write_text(json.dumps(settings))


def test_material_from_the_owner_opens_only_a_video_marked_as_a_test(
    tmp_path: Path, allowed: Path, session: Any
) -> None:
    lipsync = set_up(tmp_path, **material())
    for brief in ({}, {"test_run": False}, {"test_run": "yes"}):
        with pytest.raises(PipelineFailure, match="no signed permission"):
            Person.of({"lipsync": lipsync, **brief}).check("footage", VOICE)
    _nobody_checked_the_licence(lipsync)
    person = Person.of({"lipsync": lipsync, "test_run": True})
    record = person.check("footage", VOICE)

    # The books say what is true: never an agreement, never cleared, nobody's name for the licence.
    person.carry_over_rights(session, "t", VOICE)
    rows = session.query(RightsRecordRow).all()
    face, model = real_lipsync_components("t", record["source_sha256"], rows, "TaoLiveAIGC/TBDub")
    assert (face["consent"], face["commercial_use_cleared"]) == ("owner_word", False)
    assert "agreement not asked" in face["licence_type"]
    assert "we can use anything" in face["evidence_ref"]
    assert "no person has checked it" in model["evidence_ref"]


def test_a_real_video_still_needs_every_name_and_paper(tmp_path: Path, allowed: Path) -> None:
    lipsync = set_up(tmp_path)  # signed, looked at by a person, licence checked by a person
    assert Person.of({"lipsync": lipsync}).check("footage", VOICE)

    person = Presenter(tmp_path / "people", "aisha")
    clip = person.read()["base"]["base_sha256"]
    person.approve(by="coordinator, for a private test", seen_sha256=clip, private_test=True)
    with pytest.raises(PipelineFailure, match="private tests only") as stop:
        Person.of({"lipsync": lipsync}).check("footage", VOICE)
    assert stop.value.failure_type is FailureType.POLICY_BLOCKED
    assert Person.of({"lipsync": lipsync, "test_run": True}).check("footage", VOICE)

    person.approve(by="Test Person", seen_sha256=clip)
    _nobody_checked_the_licence(lipsync)
    with pytest.raises(PipelineFailure, match="checked_by") as stop:
        Person.of({"lipsync": lipsync}).check("footage", VOICE)
    assert stop.value.failure_type is FailureType.POLICY_BLOCKED


def test_the_owners_choice_is_the_lips_model_unless_another_one_is_named(tmp_path: Path) -> None:
    lipsync = set_up(tmp_path)
    file = Path(lipsync["settings"])
    settings = json.loads(file.read_text())
    for named, used in (
        ({}, "TaoLiveAIGC/TBDub"),
        ({"model": "tbdub"}, "TaoLiveAIGC/TBDub"),
        ({"model": "latentsync"}, "ByteDance/LatentSync-1.6"),
    ):
        file.write_text(json.dumps(settings | named))
        assert lipsync_person.MODELS[Person.of({"lipsync": lipsync}).settings["model"]] == used
    for wrong in ("", None, "another"):
        file.write_text(json.dumps(settings | {"model": wrong}))
        with pytest.raises(PipelineFailure, match="the lips model is one of"):
            Person.of({"lipsync": lipsync})


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "WAITING_FOR_THE_OWNER"},
        {"status": "CONFIRMED"},
        {"person_agreed": None},
        {"signed_paper": True},
        {"purposes": ["lips-test"]},
        {"covers_new_videos": None},
    ],
)
def test_an_incomplete_word_opens_nothing(tmp_path: Path, allowed: Path, changes: Any) -> None:
    lipsync = set_up(tmp_path, **by_word(**changes))
    with pytest.raises(PipelineFailure, match="permission"):
        Person.of({"lipsync": lipsync, "test_run": True}).check("footage", VOICE)


@pytest.mark.parametrize(
    "changes",
    [
        {"person_agreed": True},  # nobody said so
        {"person_agreed": None},
        {"signed_paper": True},
        {"status": "OWNER_SAID_YES"},
        {"status": "CONFIRMED"},
        {"shows_a_child": True},
        {"shows_a_child": None},
        {"purposes": ["photo-test"]},
        {"covers_new_videos": None},
        {"schema": "presenter-owner-word-1"},
        {"schema": "another record"},
    ],
)
def test_material_that_says_something_else_opens_nothing(
    tmp_path: Path, allowed: Path, changes: Any
) -> None:
    lipsync = set_up(tmp_path, **material(**changes))
    for test_run in (True, False):
        with pytest.raises(PipelineFailure, match="permission"):
            Person.of({"lipsync": lipsync, "test_run": test_run}).check("footage", VOICE)


def test_the_job_itself_asks_the_spend_record_for_the_mark(
    make: Any, allowed: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paper = tmp_path / "people" / "aisha" / "consents" / "aisha.json"
    paper.write_text(json.dumps(json.loads(paper.read_text()) | by_word()))
    spend_file(allowed, "job")
    with pytest.raises(PipelineFailure, match="no signed permission"):
        make()
    assert FakeEngine.sent == [] and _total() == 0
    monkeypatch.setattr(shared, "is_test_run", lambda job_id: job_id == "job")
    make()
    assert len(FakeEngine.sent) == 1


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


def _places(notes: dict[str, Any]) -> list[str]:
    scenes = [
        _scene(b, s, visual_source="stock", picture_notes=notes.get(f"{b}{s}", ()))
        for b in range(4)
        for s in ("wide", "medium", "close")
    ]
    return [s["scene_id"] for s in show_the_person(scenes) if s["visual_source"] == "avatar"]


FARMER = {"sentence_id": "s4", "text": "A poor farmer grows cotton.", "people": "man"}
ONLINE = {"sentence_id": "s5", "text": "45 of 100 are online.", "numbers": [{"value": 45}]}
MACHINE = {"sentence_id": "s6", "text": "A machine helps.", "things": ["robot arm"]}
USUAL = ["0wide", "1wide", "2wide", "3close"]


@pytest.mark.parametrize("named", [FARMER, ONLINE, {**FARMER, "people": "", "who": "farmer"}])
def test_the_person_does_not_stand_in_front_of_people_or_numbers(named: Any) -> None:
    assert _places({"1wide": [named], "1medium": [MACHINE], "1close": [MACHINE]}) == [
        "0wide",
        "1medium",
        "2wide",
        "3close",
    ], "the close shot would touch the person's next appearance"


@pytest.mark.parametrize(
    "notes",
    [
        {},
        {"1wide": [MACHINE]},
        {"1wide": [FARMER], "1close": [FARMER]},  # the close shot still shows the farmer
        {"1wide": [FARMER], "1medium": [ONLINE], "1close": [ONLINE | {"sentence_id": "s9"}]},
        {"0wide": [FARMER], "3close": [ONLINE]},  # the first and the last words stay the person's
    ],
)
def test_otherwise_the_person_stays_where_it_was(notes: dict[str, Any]) -> None:
    assert _places(notes) == USUAL


def test_an_appearance_moves_after_the_next_one_has_made_room() -> None:
    """The farmer of the free rehearsal of 31 December: only the close shot is free for the person,
    and that would touch the next appearance until it has left its doctor."""
    son, doctor = {**FARMER, "sentence_id": "s5"}, {**FARMER, "sentence_id": "s6"}
    notes = {"1wide": [FARMER], "1medium": [son], "1close": [MACHINE], "2wide": [doctor]}
    assert _places(notes | {"2medium": [MACHINE], "2close": [ONLINE | {"sentence_id": "s8"}]}) == [
        "0wide",
        "1close",
        "2medium",
        "3close",
    ]


# The shot plan of the free rehearsal of 31 December 2026: scene, thought, size, sentence, and whom
# or which number its picture note names. The person stood in front of the farmer's only picture.
REHEARSAL = [
    ("scene_1", "beat_1", "wide", "s01", ""),
    ("scene_2", "beat_1", "medium", "s01", ""),
    ("scene_3", "beat_1", "close", "s01", ""),
    ("scene_4", "beat_2", "wide", "s02", "cotton farmer"),
    ("scene_5", "beat_2", "medium", "s03", "farmer's son"),
    ("scene_6", "beat_2", "close", "s04", ""),
    ("scene_7", "beat_3", "wide", "s05", "doctor"),
    ("scene_8", "beat_3", "medium", "s06", ""),
    ("scene_9", "beat_3", "close", "s07", "45 of 100"),
    ("scene_10", "beat_4", "wide", "s08", "village women"),
    ("scene_11", "beat_4", "medium", "s10", ""),
    ("scene_12", "beat_4", "close", "s11", ""),
    ("scene_13", "beat_5", "wide", "s12", ""),
    ("scene_14", "beat_5", "medium", "s13", ""),
    ("scene_15", "beat_5", "close", "s13", ""),
    ("scene_16", "beat_6", "wide", "s14", ""),
    ("scene_17", "beat_6", "medium", "s14", ""),
    ("scene_18", "beat_6", "close", "s14", ""),
]


def test_the_farmer_of_the_rehearsal_is_visible() -> None:
    scenes = [
        {
            "scene_id": scene,
            "beat_id": beat,
            "shot_size": size,
            "visual_source": "stock",
            "picture_notes": [
                {"sentence_id": sentence}
                | ({"numbers": [{"value": 45, "of": 100}]} if "100" in named else {"who": named})
            ],
        }
        for scene, beat, size, sentence, named in REHEARSAL
    ]
    shown = [s["scene_id"] for s in show_the_person(scenes) if s["visual_source"] == "avatar"]
    assert "scene_4" not in shown
    assert shown == ["scene_1", "scene_6", "scene_8", "scene_11", "scene_13", "scene_18"]


def _hidden(scenes: list[dict[str, Any]], at: tuple[int, ...]) -> int:
    """How many appearances, without the first and the last, take a sentence's only picture."""
    count = 0
    for i in at[1:-1]:
        others = {
            note["sentence_id"]
            for k, s in enumerate(scenes)
            if k != i and s["beat_id"] == scenes[i]["beat_id"] and s["shot_size"] != "medium"
            for note in s["picture_notes"]
        }
        named = {n["sentence_id"] for n in scenes[i]["picture_notes"] if n.get("who")}
        count += bool(named - others)
    return count


def test_nobody_is_hidden_when_there_was_another_place() -> None:
    """Many plans of every kind, each against all places the person could take instead."""
    dice, moved = random.Random(31), 0
    for number in range(4000):
        scenes: list[dict[str, Any]] = []
        for beat in range(dice.randint(1, 5)):
            who = [dice.choice(("farmer", "farmer", "")) for _ in range(4)]  # of each sentence
            for shot in range(dice.randint(1, 4)):
                said = dice.randint(0, shot)
                scene = _scene(beat, dice.choice(("wide", "medium", "close")))
                scene |= {"visual_source": "stock", "scene_id": f"{number}-{beat}-{shot}"}
                scene["card_kind"] = "number" if dice.random() < 0.1 else ""
                scene["picture_notes"] = [{"sentence_id": f"{beat}-{said}", "who": who[said]}]
                scenes.append(scene)
        plain = [{**s, "picture_notes": []} for s in scenes]
        usual, at = (
            tuple(i for i, s in enumerate(show_the_person(p)) if s["visual_source"] == "avatar")
            for p in (plain, scenes)
        )
        places = [
            [
                i
                for i, s in enumerate(scenes)
                if s["beat_id"] == scenes[u]["beat_id"] and not s["card_kind"]
            ]
            if 0 < n < len(usual) - 1
            else [u]
            for n, u in enumerate(usual)
        ]
        possible = [
            row
            for row in product(*places)
            if all(
                any(scenes[k]["shot_size"] != "medium" for k in range(a + 1, b))
                for a, b in pairwise(row)
            )
        ]
        assert at in possible, (scenes, usual, at)
        assert _hidden(scenes, at) == min(_hidden(scenes, row) for row in possible), (scenes, at)
        assert at == usual or _hidden(scenes, at) < _hidden(scenes, usual), "moved for nothing"
        moved += at != usual
    assert moved > 200, "the plans did not try the rule"


def test_one_of_two_shots_of_the_same_people_is_enough() -> None:
    notes = {"1wide": [FARMER], "1medium": [FARMER], "1close": [MACHINE]}
    assert _places(notes) == ["0wide", "1medium", "2wide", "3close"], (
        "the medium shot may be dropped, so the wide one has to show the farmer"
    )
    assert _places({"2wide": [FARMER], "2medium": [FARMER], "2close": [MACHINE]}) == [
        "0wide",
        "1wide",
        "2close",
        "3close",
    ], "before the last thought there is room for the close shot"


def test_whatever_the_notes_say_the_job_stays_within_the_amount_for_the_person() -> None:
    """A film of a minute: six thoughts of three shots. Every way the notes can fall."""
    sizes = ("wide", "medium", "close")
    names = [f"{b}{s}" for b in range(6) for s in sizes]
    pacing = yaml.safe_load(
        (ROOT / "config" / "style_profiles" / "task15_news.yaml").read_text(encoding="utf-8")
    )["pacing"]
    for mask in range(2**12):  # the four thoughts in the middle; the first and last never move
        noted = {names[3 + k] for k in range(12) if mask >> k & 1}
        shown = show_the_person(
            [
                _scene(
                    int(name[0]),
                    name[1:],
                    visual_source="stock",
                    picture_notes=[{"sentence_id": name, "who": "farmer"}] if name in noted else [],
                )
                for name in names
            ]
        )
        at = [i for i, s in enumerate(shown) if s["visual_source"] == "avatar"]
        assert len(at) == 6 and (at[0], at[-1]) == (0, 17), noted
        assert all(set(range(a + 1, b)) - {1, 4, 7, 10, 13, 16} for a, b in pairwise(at)), noted
    # So the seconds stay between six shortest and six longest shots.
    assert 6 * pacing["min_shot_s"] >= 12  # what the smallest amount for a person is meant for
    paid_s = 6 * (pacing["max_shot_s"] + 1)  # half a second more on both sides of each shot
    minutes = math.ceil(1.5 * (240 + 11 * paid_s) / 60)  # as the engine works out a TBDub job
    assert math.ceil((minutes + 4) * 250 / 60) <= 100  # the $1.00 proposed for a film of a minute


def test_only_the_seconds_of_the_edit_are_ordered() -> None:
    def scene(source: str, start: float, length: float) -> dict[str, Any]:
        return {
            "source_policy": {"primary": source},
            "timeline_start_s": start,
            "target_duration_s": length,
        }

    plan = {
        "visual_story": True,
        "require_scene_match": True,
        "scenes": [scene("avatar", 0, 3), scene("stock", 3, 4), scene("avatar", 7, 4)],
    }
    assert appearances_in(plan, 10.03) == [
        {"id": "a1", "start_s": 0.0, "end_s": 3.0},
        {"id": "a2", "start_s": 7.0, "end_s": 10.0},
    ]
    with pytest.raises(PipelineFailure, match="exact seconds"):
        appearances_in({**plan, "require_scene_match": False}, 10)
    words = [{"start_s": 0, "end_s": 1}, {"start_s": 1.4, "end_s": 2}, {"start_s": 2, "end_s": 3}]
    assert whole_talk(words, 3.0)[0]["pauses_s"] == [1.2]


def test_a_track_with_overlapping_clips_is_refused(tmp_path: Path) -> None:
    clips = [(0, 50, tmp_path / "a.mp4"), (40, 50, tmp_path / "b.mp4")]
    with pytest.raises(PipelineFailure, match="overlap"):
        join_track(clips, 10, SIZE, tmp_path / "track.mp4")


# --- a whole video ----------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def studio(session: Any, tmp_path: Path, allowed: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The offline pipeline with the real edit planner and the speaking person.

    Planner and stock are stand-ins that answer in the form of the real ones.
    """
    registry = AdapterRegistry()
    planner, stock = BUILTIN_ADAPTERS["fake_shot_planner"], BUILTIN_ADAPTERS["fake_stock"]

    class Library(stock):  # type: ignore[misc, valid-type]
        """Under the real library's name the pipeline asks for one clip per scene."""

        adapter_id = "pixabay_stock"

        def execute(self, request: Any) -> Any:
            clips, candidates = [], []
            for number, query in enumerate(request.queries):
                _, beat, size = query.split()
                path = tmp_path / "stock.mp4"
                film(path, 150, ("0xC03030", "0x3030C0", "0xD0D0D0")[number % 3])
                clips.append(
                    self.ctx.write_artifact(
                        path.read_bytes(),
                        media_type="video/mp4",
                        adapter_id=self.adapter_id,
                        adapter_version=self.version,
                    )
                )
                candidates.append(
                    {
                        "provider": "vp-fixtures",
                        "licence_type": "CC0-1.0",
                        "attribution_required": False,
                        "retrieval_date": "2026-12-28",
                        "duration_s": 6.0,
                        "query": query,
                        "clip": clips[-1],
                        "scene_id": f"s{beat}{size}",
                        "actual_shot_size": size,
                    }
                )
            return {
                "request_id": "r",
                "adapter_id": self.adapter_id,
                "adapter_version": self.version,
                "artifacts": clips,
                "candidates": candidates,
            }

    for cls in (*BUILTIN_ADAPTERS.values(), PresenterPerson, Library):
        registry.register(cls.manifest(), cls)

    treatments: dict[str, str] = {}  # what a test asks the edit for; empty: the edit chooses

    def plan(self: Any, request: Any) -> Any:
        script = json.loads(self.ctx.read_bytes(request.script_ref.artifact_id))
        segments = script["segments"]
        scenes = [
            {
                "scene_id": f"s{beat}{size}",
                "script_segment_ids": [segments[beat % len(segments)]["segment_id"]],
                "visual_source": "stock",
                "visual_query": f"thing {beat} {size}",
                "visual_queries": [f"thing {beat} {size}", "thing"],
                "main_subject": f"thing {beat} {size}",
                "context": "somewhere",
                "shot_size": size,
                "beat_id": f"b{beat}",
                "section_id": "all",
                **(
                    {"wanted_treatment": treatments.get(f"s{beat}{size}", "full")}
                    if treatments
                    else {}
                ),
            }
            for beat in range(3)
            for size in ("wide", "medium", "close")
        ]
        art = self.ctx.write_artifact(
            json.dumps({"scenes": scenes}).encode(),
            media_type="application/json",
            adapter_id=self.adapter_id,
            adapter_version=self.version,
        )
        return {
            "request_id": "r",
            "adapter_id": self.adapter_id,
            "adapter_version": self.version,
            "artifacts": [art],
            "scenes": scenes,
        }

    monkeypatch.setattr(planner, "execute", plan)
    profile = load_stack_profile(ROOT / "config" / "profiles" / "offline_fake.yaml")
    bindings = dict(profile.bindings)
    bindings["avatar"] = bindings["avatar"].model_copy(update={"adapter": "presenter_person"})
    bindings["stock_broll"] = bindings["stock_broll"].model_copy(
        update={"adapter": "pixabay_stock"}
    )
    bindings["voice"] = bindings["voice"].model_copy(update={"voice_id": VOICE})
    bindings["edit_planning"] = bindings["edit_planning"].model_copy(
        update={"adapter": "edit_planner"}
    )
    profile = profile.model_copy(
        update={
            "bindings": bindings,
            "not_used": tuple(x for x in profile.not_used if x != "avatar"),
        }
    )
    pipe = OfflinePipeline(
        session,
        registry,
        FilesystemObjectStore(tmp_path / "objects"),
        PipelinePaths(work_dir=tmp_path, font_dir=ROOT / "config" / "fonts"),
    )

    def start(lipsync: Any, style: str = "fast_explainer", **changes: Any) -> Any:
        return pipe.run(
            brief={
                "topic": "Green tea",
                "language": "en",
                "format": "long_form",
                "target_duration_s": 20,
                "synthetic_disclosure": True,
                "presenter": "footage",
                "lipsync": lipsync,
                **changes,
            },
            owner_inserts=[],
            style=load_style_profile(ROOT / "config" / "style_profiles" / f"{style}.yaml"),
            stack_profile=profile,
            auto_approve=False,
            render_shorts=True,
        )

    start.treatments = treatments  # type: ignore[attr-defined]

    def approve(job_id: str, kind: str) -> Any:
        row = latest(session, job_id=job_id, kind=kind)
        decide(
            session,
            approval_id=row.id,
            decision="approved",
            decided_by="Dev Tester",
            approver_role="developer_test",
            notes="Offline test",
            bundle_hash=row.required_config_hash,
        )
        return pipe.resume(job_id)

    return pipe, start, approve


def test_a_whole_video_with_the_speaking_person(
    studio: Any, session: Any, tmp_path: Path, allowed: Path
) -> None:
    pipe, start, approve = studio
    start.treatments.update(s1wide="jump_closer", s2wide="windows_2", s2medium="windows_2")
    lipsync = set_up(tmp_path)
    report = start(lipsync)
    assert report.status == "waiting_approval" and FakeEngine.sent == []

    # Without the owner's amount nothing is made, not even the voice.
    with pytest.raises(PipelineFailure, match="spend file"):
        approve(report.job_id, "approval1")
    assert FakeEngine.sent == [] and _total() == 0
    spend_file(allowed, report.job_id)
    report = pipe.resume(report.job_id)
    assert report.status == "waiting_approval", report.errors
    assert (len(FakeEngine.sent), _total()) == (1, 90)
    assert report.qc["proxy_technical"]["overall"] == "pass", report.qc["proxy_technical"]

    timeline = json.loads(pipe.store.get_bytes(report.artifacts["timeline"]))
    shown = [c for c in timeline["video_clips"] if c["clip_id"] in ("clip_s0wide", "clip_s2close")]
    assert len(shown) == 2 and timeline["fps"] == 25
    # The film stays a moment after the last word, also with a person.
    voice = next(c for c in timeline["audio_clips"] if c["track_id"] == "A1")
    calm = calm_end_s(pipe.store.get_bytes(voice["artifact"]["artifact_id"]))
    assert calm > 0 and timeline["duration_s"] >= calm - 0.01
    assert all(c["source_in_s"] == pytest.approx(c["timeline_start_s"]) for c in shown)
    # The planned step closer is really made, and the head stays in the picture.
    closer = [
        t for c in timeline["video_clips"] if c["clip_id"] == "clip_s1wide" for t in c["transforms"]
    ]
    assert closer and all(
        t["y"] == pytest.approx(0.25 * (t["scale"] - 1), abs=1e-3) for t in closer
    )
    ordered = json.loads(next((tmp_path / "state" / "plans").glob("*/order.json")).read_text())
    paid_s = sum(row["frames"] for row in ordered["appearances"]) / 25
    seen_s = sum(
        c["source_out_s"] - c["source_in_s"]
        for c in timeline["video_clips"]
        if c["artifact"]["artifact_id"] == report.artifacts["avatar"]
    )
    assert seen_s < paid_s < seen_s + 3.5, "only what is on screen, plus half a second around it"

    report = approve(report.job_id, "approval2")
    made = session.query(ArtifactRow).filter_by(adapter_id="fake_reframing").one()
    tall = json.loads(pipe.store.get_bytes(made.artifact_id))
    fits = {c["clip_id"]: c["crop_fit"]["mode"] for c in tall["video_clips"]}
    assert fits["clip_s0wide"] == "reframe", "the person fills the vertical picture"
    assert report.outputs["master"] and report.outputs["vertical"], report.errors
    assert report.qc["policy"]["publishing_blocked"] is False, report.qc["policy"]
    assert (len(FakeEngine.sent), _total()) == (1, 90)


def test_the_person_fills_a_vertical_picture_only_when_the_face_stays_in_it() -> None:
    wide = (1920, 1080)
    assert fills_vertical([760, 100, 1160, 600], wide)
    assert not fills_vertical([760, 250, 1160, 750], wide), "the captions would reach the mouth"
    assert max(JUMP_SCALES) + 0.05 == pytest.approx(CLOSEST)
    assert not fills_vertical([300, 100, 700, 650], wide)
    assert not fills_vertical(None, wide)


def test_the_real_profile_can_show_the_person() -> None:
    registry = AdapterRegistry()
    registry.discover_entry_points()  # after `uv sync`, like every real service
    profile = load_stack_profile(ROOT / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml")
    avatar = validate_profile(profile, registry, production=True)["avatar"]
    assert avatar["adapter"] == "presenter_person" and not avatar.get("not_used")


@pytest.mark.parametrize("record", [by_word, material])
def test_a_whole_test_video_on_what_the_owner_gave(
    studio: Any,
    session: Any,
    tmp_path: Path,
    allowed: Path,
    monkeypatch: pytest.MonkeyPatch,
    record: Any,
) -> None:
    _, start, _ = studio
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", hours=2, presenter_minor=150)
    real = shared.register_test_run

    def mark(job_id: str) -> Any:  # the spend file of a run is written once its id is known
        spend_file(allowed, job_id)
        return real(job_id)

    monkeypatch.setattr(shared, "register_test_run", mark)
    lipsync = set_up(tmp_path, **record())
    if record is material:  # no name for the look or for the licence either
        _nobody_checked_the_licence(lipsync)
        person = Presenter(tmp_path / "people", "aisha")
        clip = person.read()["base"]["base_sha256"]
        person.approve(by="coordinator, for a private test", seen_sha256=clip, private_test=True)
    report = start(lipsync, test_run=True)
    assert report.outputs["master"] and report.outputs["vertical"], report.errors
    assert (len(FakeEngine.sent), _total()) == (1, 90)
    (face,) = [c for c in report.qc["policy"]["checks"] if ":face:" in c["check"]]
    assert face["passed"] and face["message"].startswith("PRIVATE TEST ONLY")
    assert not owner_approved(session, report.job_id), "it can never be published"


@pytest.mark.parametrize("record", ["marked", "real video", "missing", "unreadable"])
def test_the_final_check_needs_the_mark_in_the_spend_record(session: Any, record: str) -> None:
    if record != "missing":
        shared.init(by="Test Person")
        shared.approve_test_budget(amount_minor=100, by="Test Person")
        shared.register_test_run("another job" if record == "real video" else "job")
    if record == "unreadable":
        shared.path().write_bytes(b"not a spend record" * 100)
    elif record == "missing":
        shared.path().unlink(missing_ok=True)
    face = {
        "kind": "face",
        "subject": "presenter:" + "a" * 64,
        "consent": "owner_word",
        "commercial_use_cleared": False,
        "licence_type": "owner's word, private test only, nothing signed",
        "evidence_ref": "Test Person: run the test",
    }
    store = ArtifactStore(session, FilesystemObjectStore(shared.path().parent / "objects"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext("t", "job", "policy_qc", store, {}), stage_run_id="run"
    )
    session.add(Job(id="job", tenant_id="t", format="long_form"))
    session.flush()

    def blocked(**changes: Any) -> bool:
        # Even a record that also claims "cleared" stays the owner's word.
        params = {"components": [{**face, **changes}]}
        request = SimpleNamespace(params=params, model_dump=lambda mode: params)
        result = BUILTIN_ADAPTERS["policy_checker"](ctx).execute(request)
        return bool(result["overall"] != "pass")

    assert blocked() is (record != "marked")
    assert blocked(commercial_use_cleared=True) is (record != "marked")
    assert blocked(kind="ai_output") is True, "only for the person, nothing else"


def test_a_person_who_did_not_sign_stops_before_the_script(
    studio: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pipe, start, _ = studio
    monkeypatch.setattr(pipe, "_run", lambda *a, **k: pytest.fail("something was made"))
    with pytest.raises(PipelineFailure, match="permission"):
        start(set_up(tmp_path, status="DRAFT"))


def test_a_photo_needs_the_licence_of_the_model_that_made_it_move(
    tmp_path: Path, allowed: Path, session: Any
) -> None:
    faces = [{"kind": "face", "sha256": x * 64} for x in "cd"]
    lipsync = set_up(tmp_path, route="photo", **material(files=faces))
    person = Person.of({"lipsync": lipsync, "test_run": True})
    person.check("photo", VOICE)  # a record from before January 2027 does not name its model
    record = {**person.presenter.read(), "photo_model": "wan-animate-2"}
    person.presenter.path.write_text(json.dumps(record))
    with pytest.raises(PipelineFailure, match="photo_model_licence"):
        person.check("photo", VOICE)
    file = Path(lipsync["settings"])
    licence = {"photo_model_licence": {"licence": "Apache-2.0", "evidence": "model page"}}
    file.write_text(json.dumps({**json.loads(file.read_text()), **licence}))
    person = Person.of({"lipsync": lipsync, "test_run": True})
    assert person.check("photo", VOICE)["photo_model"] == "wan-animate-2"
    person.carry_over_rights(session, "t", VOICE)
    made_by = {
        row.subject: row.evidence_ref
        for row in session.query(RightsRecordRow).all()
        if row.kind == "ai_output"
    }
    assert made_by["Wan-AI/Wan2.2-Animate-2"].endswith("no person has checked it)")
    assert set(made_by) == {"TaoLiveAIGC/TBDub", "Wan-AI/Wan2.2-Animate-2"}
