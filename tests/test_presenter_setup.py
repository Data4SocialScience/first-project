"""One presenter set up once; both routes; one job for many appearances (offline)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from vp.adapters import lipsync_presenters
from vp.adapters.lipsync_jobs import Engine
from vp.adapters.lipsync_presenters import (
    Appearance,
    Presenter,
    orders,
    plan_again,
    plan_photo,
    plan_video,
)
from vp.failures import FailureType, PipelineFailure
from vp.hashing import sha256_hex


class FakeEngine(Engine):
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.problems: list[str] = []
        self.tears = False
        self.face_size = 1.0

    def run(self, *args: str | Path, timeout: float = 0) -> dict[str, Any]:
        self.calls.append(tuple(str(a) for a in args))
        if args[0] in ("check-video", "check-movement"):
            folder = Path(args[2])
            folder.mkdir(parents=True, exist_ok=True)
            made: dict[str, Any] = {"frames": 1000, "canvas": [1920, 1080]}
            for name in ("base", "back"):
                path = folder / f"{name}.mp4"
                path.write_bytes(name.encode() + Path(args[1]).read_bytes())
                made |= {name: str(path), f"{name}_sha256": sha256_hex(path.read_bytes())}
            report = {"problems": self.problems, "warnings": ["short"], "face_area": [1, 2, 3, 4]}
            return {"ok": True, **made, **report}
        if args[0] == "still-body":
            if self.tears:
                return {"ok": True, "still": False, "why": "long hair"}
            clip = Path(args[3]) / "still.mp4"
            clip.parent.mkdir(parents=True, exist_ok=True)
            clip.write_bytes(b"still " + Path(args[2]).read_bytes())
            return {"ok": True, "still": True, "clip": str(clip)}
        if args[0] == "same-place":
            Path(args[3]).write_bytes(b"cut " + Path(args[1]).read_bytes())
            return {"ok": True, "clip": str(args[3]), "face_size_against_photo": self.face_size}
        if args[0] == "check-photo":
            return {
                "ok": True,
                "photo": "photo.png",
                "canvas": [1920, 1080],
                "problems": self.problems,
                "warnings": [],
            }
        if args[0] == "plan":
            limits = {"highest_cost_cents": 90, "hourly_usd": 2.5}
            previous = args[args.index("--previous") + 1] if "--previous" in args else None
            made = {"identity": "a" * 64, "limits": limits, "engine": args[2], "previous": previous}
            Path(args[1]).write_text(json.dumps(made))
            return {"ok": True, **limits}
        return {"ok": True, "items": [{"id": "a-1"}, {"id": "b-1"}]}


@pytest.fixture
def video(tmp_path: Path) -> Path:
    path = tmp_path / "me.mp4"
    path.write_bytes(b"video")
    return path


def test_a_slow_pc_gets_time_and_never_counts_as_a_bad_recording(
    tmp_path: Path, video: Path
) -> None:
    class SlowPc(FakeEngine):
        allowed = 0.0

        def run(self, *args: str | Path, timeout: float = 0) -> dict[str, Any]:
            self.allowed = timeout
            return {"ok": False, "unknown_outcome": True, "error": "no answer: TimeoutExpired"}

    engine, presenter = SlowPc(), Presenter(tmp_path / "presenters", "aisha")
    with pytest.raises(PipelineFailure, match="not refused and nothing was paid") as stopped:
        presenter.set_up(engine, video, route="video")
    assert stopped.value.failure_type is FailureType.RETRYABLE
    assert engine.allowed >= 2 * 46 * 60 and not presenter.path.exists()


MADE_FROM: dict[str, list[str]] = {"video": [], "photo": ["c" * 64, "d" * 64]}


def _ready(tmp_path: Path, video: Path, route: str = "video") -> tuple[FakeEngine, Presenter]:
    engine, presenter = FakeEngine(), Presenter(tmp_path / "presenters", "aisha")
    record = presenter.set_up(engine, video, route=route, made_from=MADE_FROM[route])
    presenter.approve(by="Test Person", seen_sha256=record["base"]["base_sha256"])
    return engine, presenter


@pytest.mark.parametrize("route", ["video", "photo"])
def test_set_up_once_one_look_then_reuse(tmp_path: Path, video: Path, route: str) -> None:
    engine, presenter = _ready(tmp_path, video, route)
    again = presenter.set_up(engine, video, route=route, made_from=MADE_FROM[route])
    assert again["approved"]["by"] == "Test Person"
    assert len(engine.calls) == 1  # the second set-up of the same video does no work
    assert presenter.ready()["frames"] == 1000
    video.write_bytes(b"new video")
    presenter.set_up(engine, video, route=route, made_from=MADE_FROM[route])
    with pytest.raises(PipelineFailure, match="nobody has looked"):
        presenter.ready()


def test_the_look_counts_only_for_the_clip_that_was_seen(tmp_path: Path, video: Path) -> None:
    engine, presenter = FakeEngine(), Presenter(tmp_path / "presenters", "aisha")
    record = presenter.set_up(engine, video, route="video")
    seen = record["base"]["base_sha256"]
    with pytest.raises(PipelineFailure, match="nobody has looked"):
        presenter.ready()
    for by, clip in (("", seen), ("owner", seen), ("Test Person", "0" * 64)):
        with pytest.raises(PipelineFailure):
            presenter.approve(by=by, seen_sha256=clip)
    presenter.approve(by="Test Person", seen_sha256=seen)
    Path(record["base"]["back"]).write_bytes(b"changed")
    with pytest.raises(PipelineFailure, match="changed after the look"):
        presenter.ready()


def test_a_look_for_a_private_test_opens_nothing_else(tmp_path: Path, video: Path) -> None:
    engine, presenter = FakeEngine(), Presenter(tmp_path / "presenters", "aisha")
    seen = presenter.set_up(engine, video, route="video")["base"]["base_sha256"]
    who = "coordinator, for a private test"
    with pytest.raises(PipelineFailure, match="--private-test"):
        presenter.approve(by=who, seen_sha256=seen)
    with pytest.raises(PipelineFailure, match="not the clip"):
        presenter.approve(by=who, seen_sha256="0" * 64, private_test=True)
    presenter.approve(by=who, seen_sha256=seen, private_test=True)
    assert presenter.ready(private_test=True)["frames"] == 1000
    with pytest.raises(PipelineFailure, match="private tests only"):
        presenter.ready()
    appearances = [Appearance("a", 1.0, 3.0)]
    with pytest.raises(PipelineFailure, match="private tests only"):
        plan_video(
            engine, presenter, "v", video, 9.0, appearances, tmp_path, model="tbdub", hourly_usd=2.5
        )
    presenter.approve(by="Test Person", seen_sha256=seen)  # a person's look opens both
    assert presenter.ready() == presenter.ready(private_test=True)


def test_a_clip_with_problems_cannot_be_approved(tmp_path: Path, video: Path) -> None:
    engine, presenter = FakeEngine(), Presenter(tmp_path / "presenters", "aisha")
    engine.problems = ["The face is too small."]
    record = presenter.set_up(engine, video, route="video")
    with pytest.raises(PipelineFailure, match="too small"):
        presenter.approve(by="Test Person", seen_sha256=record["base"]["base_sha256"])


BASE = {"frames": 1000, "base_sha256": "x"}


def test_many_appearances_go_into_one_job_and_run_on() -> None:
    appearances = [Appearance("outro", 50, 60), Appearance("intro", 0, 8.04)]
    (order,) = orders(BASE, "video-1", "voice.wav", 60.2, appearances)
    first, second = order["appearances"]
    # Half a second extra for Editing, but not before the start or after the end of the voice.
    assert (first["id"], first["voice_start"], first["frames"]) == ("intro-1", 0, 201 + 12)
    assert (second["id"], second["voice_start"]) == ("outro-1", 1250 - 12)
    assert second["frames"] == 12 + 250 + 5
    assert (second["extra_before"], second["extra_after"]) == (12, 5)
    assert second["base_start"] == (first["base_start"] + 213) % 2000
    assert orders(BASE, "video-1", "voice.wav", 60.2, appearances) == [order]
    (other,) = orders(BASE, "video-2", "voice.wav", 60.2, appearances)
    assert other["appearances"][0]["base_start"] != first["base_start"]


def test_extra_pictures_of_neighbours_never_overlap() -> None:
    near = [Appearance("a", 0, 10), Appearance("b", 10.2, 20), Appearance("c", 20, 30)]
    (order,) = orders(BASE, "v", "voice.wav", 30, near)
    at = 0
    for row in order["appearances"]:
        assert row["voice_start"] >= at
        at = row["voice_start"] + row["frames"]
    assert [r["extra_after"] for r in order["appearances"]] == [2, 0, 0]


def test_a_long_talk_is_cut_only_at_pauses_and_never_loses_a_picture() -> None:
    talk = Appearance("talk", 0, 200, pauses_s=(20, 55, 70, 110, 160, 190))
    made = orders(BASE, "v", "voice.wav", 200, [talk])
    assert [len(o["appearances"]) for o in made] == [3, 1]
    rows = [row for o in made for row in o["appearances"]]
    assert [r["voice_start"] / 25 for r in rows] == [0, 55, 110, 160]
    at = 0
    for row in rows:
        assert row["voice_start"] == at and row["frames"] <= 1500
        at += row["frames"]
    assert at == 5000


@pytest.mark.parametrize(
    "appearances",
    [
        [],
        [Appearance("a", 0, 61)],
        [Appearance("a", 5, 5)],
        [Appearance("a", 0, 10), Appearance("b", 9, 12)],
        [Appearance("a", 0, 1), Appearance("a", 2, 3)],
        [Appearance("a", 50, 100)],
    ],
)
def test_impossible_appearances_are_refused(appearances: list[Appearance]) -> None:
    with pytest.raises(PipelineFailure):
        orders(BASE, "v", "voice.wav", 90, appearances)


def test_planning_a_video_twice_does_the_work_once(tmp_path: Path, video: Path) -> None:
    engine, presenter = _ready(tmp_path, video)
    voice = tmp_path / "voice.wav"
    voice.write_bytes(b"voice")

    def plan(model: str = "tbdub") -> list[dict[str, Any]]:
        return plan_video(
            engine,
            presenter,
            "v",
            voice,
            10,
            [Appearance("a", 0, 10)],
            tmp_path / "plans",
            model=model,
            hourly_usd=2.5,
        )

    first = plan()
    before = len(engine.calls)
    assert plan() == first and first[0]["highest_cost_cents"] == 90
    assert len(engine.calls) == before
    voice.write_bytes(b"another voice")
    assert plan()[0]["plan"] != first[0]["plan"]
    assert plan("latentsync")[0]["plan"] != plan()[0]["plan"]


def test_missing_parts_get_one_more_try(tmp_path: Path, video: Path) -> None:
    engine, presenter = _ready(tmp_path, video)
    (tmp_path / "voice.wav").write_bytes(b"voice")
    (made,) = plan_video(
        engine,
        presenter,
        "v",
        tmp_path / "voice.wav",
        30,
        [Appearance("a", 0, 10), Appearance("b", 20, 30)],
        tmp_path / "plans",
        model="tbdub",
        hourly_usd=2.5,
    )
    with pytest.raises(PipelineFailure, match="missing"):
        plan_again(engine, made["plan"], ["z-1"])
    again = plan_again(engine, made["plan"], ["b-1"])
    assert "--previous" in engine.calls[-1]
    for plan in (made["plan"], again["plan"]):
        with pytest.raises(PipelineFailure, match="tried twice"):
            plan_again(engine, plan, ["b-1"])


def test_photo_route_plans_one_job_or_says_why_not(tmp_path: Path, video: Path) -> None:
    engine = FakeEngine()
    (tmp_path / "p.jpg").write_bytes(b"photo")
    plan = plan_photo(engine, tmp_path / "p.jpg", video, tmp_path / "photo", hourly_usd=2.5)
    assert plan["highest_cost_cents"] == 90
    # Both people have to sign: the one in the photo and the one whose head movement it is.
    assert plan["made_from"] == [sha256_hex(b"photo"), sha256_hex(b"video")]
    with pytest.raises(PipelineFailure, match="made from"):
        Presenter(tmp_path, "someone").set_up(engine, video, route="photo")
    (item,) = json.loads((tmp_path / "photo" / "items.json").read_text())["items"]
    assert (item["photo"], item["frames"]) == ("photo.png", 1000)
    engine.problems = ["No face was found."]
    with pytest.raises(PipelineFailure, match="No face"):
        plan_photo(engine, tmp_path / "p.jpg", video, tmp_path / "photo", hourly_usd=2.5)


def test_a_person_is_prepared_and_looked_at_by_command(
    tmp_path: Path, video: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    fake = FakeEngine()
    monkeypatch.setattr(fake, "check", lambda: None)
    monkeypatch.setattr(lipsync_presenters, "Engine", lambda *_: fake)
    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps(
            {
                "library": str(tmp_path / "people"),
                "engine": "e",
                "python": "p",
                "photo_model": "liveportrait",
            }
        )
    )

    def run(command: str, *more: str) -> tuple[int, str]:
        code = lipsync_presenters.main([command, "aisha", "--settings", str(settings), *more])
        return code, capsys.readouterr().out

    code, out = run("video", "--video", str(video))
    shown = json.loads(out)
    assert code == 0 and Path(shown["watch"]).is_file() and shown["approved"] is None
    assert run("approve", "--by", "Test Person", "--seen", "0" * 64)[0] == 1
    assert run("approve", "--by", "Test Person", "--seen", shown["seen"])[0] == 0
    person = Presenter(tmp_path / "people", "aisha")
    assert person.ready()["frames"] == 1000
    look = ("--by", "coordinator, for a private test", "--seen", shown["seen"])
    assert run("approve", *look)[0] == 1
    assert run("approve", *look, "--private-test")[0] == 0
    assert run("approve", "--seen", shown["seen"])[0] == 1  # a real look needs a name
    assert run("approve", "--seen", shown["seen"], "--private-test")[0] == 0
    assert person.ready(private_test=True)["frames"] == 1000

    photo = ("--photo", str(video), "--movement", str(video))
    code, out = run("photo", *photo)
    assert code == 0 and json.loads(out)["highest_cost_cents"] == 90
    assert fake.calls[-3][-1] == "1920x1080"
    assert run("photo", *photo, "--tall")[0] == 0
    assert fake.calls[-3][-1] == "1080x1920"
    clip = tmp_path / "moved.mp4"
    clip.write_bytes(b"moved")
    code, out = run("photo-result", "--clip", str(clip), *photo)
    assert code == 0 and json.loads(out)["still_body"] is True
    assert person.read()["made_from"] == [sha256_hex(b"video")] * 2
    assert person.read()["source_sha256"] == sha256_hex(b"still moved")
    fake.tears = True  # the body does not fit this photo: the clip of the job stays
    code, out = run("photo-result", "--clip", str(clip), *photo)
    assert code == 0 and json.loads(out)["still_body"] == "long hair"
    assert person.read()["source_sha256"] == sha256_hex(b"moved")
    fake.problems = ["The face is too small."]
    clip.write_bytes(b"another")
    assert run("photo-result", "--clip", str(clip), *photo)[0] == 1


def test_the_usual_photo_model_gets_a_cut_recording_and_words(tmp_path: Path, video: Path) -> None:
    engine = FakeEngine()
    (tmp_path / "p.jpg").write_bytes(b"photo")
    folder = tmp_path / "photo"

    def plan(**more: str) -> tuple[dict[str, Any], dict[str, Any]]:
        made = plan_photo(
            engine,
            tmp_path / "p.jpg",
            video,
            folder,
            hourly_usd=2.75,
            model="wan-animate-2",
            **more,
        )
        return made, json.loads((folder / "items.json").read_text(encoding="utf-8"))["items"][0]

    made, item = plan()
    # Whole pieces of the model: 1000 pictures are there, 8 pieces are 641, 25.6 s.
    assert (item["frames"], made["seconds"]) == (641, 25.6)
    assert item["motion"] == str(folder / "movement-641.mp4")
    assert item["prompt"] == lipsync_presenters.PHOTO_WORDS and made["warnings"] == ["short"]
    assert engine.calls[-1][2] == "wan-animate-2"
    # The people to ask for are still those in the photo and in the whole recording.
    assert made["made_from"] == [sha256_hex(b"photo"), sha256_hex(b"video")]
    engine.face_size = 0.6
    made, item = plan(words="a man in a blue suit")
    assert item["prompt"] == "a man in a blue suit" and "change its size" in made["warnings"][1]


def test_the_usual_photo_model_keeps_the_moving_body(
    tmp_path: Path, video: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    fake = FakeEngine()
    monkeypatch.setattr(fake, "check", lambda: None)
    monkeypatch.setattr(lipsync_presenters, "Engine", lambda *_: fake)
    settings = tmp_path / "settings.json"
    usual = {"library": str(tmp_path / "people"), "engine": "e", "python": "p"}
    settings.write_text(json.dumps(usual))
    photo = ("bilal", "--settings", str(settings), "--photo", str(video), "--movement", str(video))
    assert lipsync_presenters.main(["photo", *photo]) == 0
    assert fake.calls[-1][-1] == "2.75"  # the price of its larger computer
    capsys.readouterr()
    assert lipsync_presenters.main(["photo-result", *photo, "--clip", str(video)]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["still_body"] == "wan-animate-2 moves the whole body"
    assert not any(call[0] == "still-body" for call in fake.calls)
    record = Presenter(tmp_path / "people", "bilal").read()
    assert (record["photo_model"], record["source_sha256"]) == (
        "wan-animate-2",
        sha256_hex(b"video"),
    )
    settings.write_text(json.dumps({**usual, "photo_model": "another"}))
    assert lipsync_presenters.main(["photo", *photo]) == 1


def test_a_clip_that_is_long_enough_never_runs_backwards() -> None:
    appearances = [Appearance(str(n), n * 10 + 1, n * 10 + 5) for n in range(6)]
    for number in range(60):
        (order,) = orders(BASE, f"video-{number}", "voice.wav", 60, appearances)
        rows = order["appearances"]
        assert rows[-1]["base_start"] + rows[-1]["frames"] <= BASE["frames"]
