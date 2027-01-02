"""One presenter, set up once, used in every video (owner decision 12, 27 Dec 2026).

Both routes end in the same thing, a base clip of the person at 25 pictures a
second, and are the same from there on:
  video: the client's own video -> checked base clip
  photo: one photo + a recorded movement -> one paid job -> checked base clip

A person looks at the base clip once. After their yes, each new video takes
its stretches from it and all appearances of a video go into one paid job.
Nothing here uploads or spends; `lipsync_jobs` does, with its own rules.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vp.adapters.lipsync_jobs import Engine
from vp.approvals import approver_name_problem
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash, sha256_hex

FPS = 25
MAX_PART = 60 * FPS  # the engine holds a whole part in memory
MAX_JOB = 180 * FPS
EXTRA = 12  # pictures before and after each appearance, so Editing can move a cut (0.5 s)
SCHEMA = "presenter-1"
# What makes a photo move. The owner about the first film of Wan-Animate-2, 1 January 2027: "the
# overall look is far better than the old model". LivePortrait only when the settings name it.
PHOTO_MODELS = {
    "wan-animate-2": "Wan-AI/Wan2.2-Animate-2",
    "liveportrait": "KlingTeam/LivePortrait",
}
STANDARD_PHOTO_MODEL = "wan-animate-2"
PHOTO_PRICES = {"wan-animate-2": 2.75, "liveportrait": 2.5}  # dollars an hour of its computer
PIECE = 80  # Wan-Animate-2 works in pieces of 81 pictures that share one
PHOTO_PICTURES = 8 * PIECE + 1  # 25.6 s: as long as a person is on screen in a film of a minute
# The model reads a few words about the photo, in Chinese like its makers' examples. These fit
# every photo: "person: exactly as in the picture; background: the same, still, even light".
PHOTO_WORDS = (
    "人物外观描述：与参考图片中的人物完全一致，包括脸、发型和服装。"  # noqa: RUF001
    "背景描述：与参考图片中的背景一致，静止不动，光线柔和均匀，无其他物品。"  # noqa: RUF001
)
# Checking a recording is free work on this PC. 33 s took 8.4 minutes on a very busy one, so the
# longest recording (180 s) could take 46; a slow PC is no reason to refuse a good recording.
CHECK_SECONDS = 3 * 3600


@dataclass(frozen=True)
class Appearance:
    """The presenter speaks on screen from `start_s` to `end_s` of the finished voice.

    `pauses_s` are real pauses inside it; a long appearance is only cut there.
    """

    id: str
    start_s: float
    end_s: float
    pauses_s: Sequence[float] = ()


def _stop(message: str) -> PipelineFailure:
    return PipelineFailure(FailureType.USER_INPUT, message)


def _save(path: Path, value: dict[str, Any]) -> None:
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(part, path)


def _check_recording(engine: Engine, command: str, *files: Path | str) -> dict[str, Any]:
    try:
        return engine.need(command, *files, timeout=CHECK_SECONDS)
    except PipelineFailure as exc:
        if exc.failure_type is FailureType.UNKNOWN_OUTCOME and "TimeoutExpired" in str(exc):
            raise PipelineFailure(
                FailureType.RETRYABLE,
                f"the PC did not finish checking the recording in {CHECK_SECONDS // 3600} hours. "
                "The recording is not refused and nothing was paid; try again when the PC is free.",
            ) from exc
        raise


class Presenter:
    def __init__(self, library: Path | str, presenter_id: str) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", presenter_id):
            raise _stop("a presenter needs a short name of small letters, digits and '-'")
        self.id = presenter_id
        self.folder = Path(library).resolve() / presenter_id
        self.path = self.folder / "presenter.json"

    def read(self) -> dict[str, Any]:
        if not self.path.exists():
            raise _stop(f"presenter {self.id} is not set up yet")
        data: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
        if data.get("schema") != SCHEMA:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "unknown presenter record")
        return data

    def set_up(
        self,
        engine: Engine,
        video: Path | str,
        *,
        route: str,
        made_from: Sequence[str] = (),
        photo_model: str | None = None,
    ) -> dict[str, Any]:
        """Check the person's video (or the moving photo) and keep the base clip.

        `made_from`, for a photo: the fingerprints of the photo and the head movement.
        The people in them must have signed; the moving clip itself is new.

        A new set-up always needs a new look; the old base clip stays, so older
        videos can still be repeated.
        """
        if route not in ("video", "photo"):
            raise _stop("route is 'video' or 'photo'")
        if (route == "photo") != bool(made_from):
            raise _stop("a photo presenter needs the fingerprints it was made from; a video none")
        video = Path(video).resolve()
        source = sha256_hex(video.read_bytes())
        if self.path.exists():
            old = self.read()
            if (old["source_sha256"], old["route"]) == (source, route):
                return old  # same video, so the earlier look still counts
        folder = self.folder / f"base-{source[:12]}"
        made = _check_recording(engine, "check-video", video, folder)
        base = {k: made[k] for k in ("base", "base_sha256", "back", "back_sha256", "frames")}
        record = {
            "schema": SCHEMA,
            "id": self.id,
            "route": route,
            "base": {**base, "canvas": made["canvas"]},
            "source_sha256": source,
            "made_from": [x.lower() for x in made_from],
            "photo_model": photo_model,
            "face_area": made["face_area"],
            "problems": made["problems"],
            "warnings": made["warnings"],
            "approved": None,
        }
        _save(self.path, record)
        return record

    def approve(self, *, by: str, seen_sha256: str, private_test: bool = False) -> dict[str, Any]:
        """Write down the one look, with the clip that was seen.

        Only a person's look opens every video. A look for a private test may be the
        coordinator's (owner's decision, 31 December 2026); it opens nothing but tests.
        """
        if not by.strip() or approver_name_problem(by):
            raise _stop("the look needs the name of the person who looked")
        if "private test" in by.lower() and not private_test:
            raise _stop("a look for a private test needs --private-test")
        data = self.read()
        if data["problems"]:
            raise _stop("this clip has problems: " + " ".join(data["problems"]))
        if seen_sha256 != data["base"]["base_sha256"]:
            raise PipelineFailure(
                FailureType.INTEGRITY_FAILED, "this is not the clip that was seen"
            )
        data["approved"] = {
            "by": by.strip(),
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "base_sha256": seen_sha256,
            **({"private_test": True} if private_test else {}),
        }
        _save(self.path, data)
        return data

    def ready(self, *, private_test: bool = False) -> dict[str, Any]:
        """The approved base clip, unchanged since the look."""
        data = self.read()
        base, look = data["base"], data["approved"] or {}
        if look.get("private_test") and not private_test:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"presenter {self.id} was looked at for private tests only",
            )
        if look.get("base_sha256") != base["base_sha256"] or data["problems"]:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED, f"nobody has looked at presenter {self.id} yet"
            )
        for name in ("base", "back"):
            path = Path(base[name])
            if not path.is_file() or sha256_hex(path.read_bytes()) != base[name + "_sha256"]:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED, "the presenter's clip changed after the look"
                )
        return dict(base)


def _pictures(appearances: Sequence[Appearance], voice_s: float) -> list[tuple[int, int, int, int]]:
    """Start, end, extra before and extra after; extras never reach a neighbour."""
    end_of_voice = int(voice_s * FPS + 1e-6)
    exact = [(round(a.start_s * FPS), round(a.end_s * FPS)) for a in appearances]
    rows = []
    for number, (appearance, (start, end)) in enumerate(zip(appearances, exact, strict=True)):
        if end <= start:
            raise _stop(f"appearance {appearance.id} has no length")
        before = start - exact[number - 1][1] if number else 2 * start
        after = exact[number + 1][0] - end if number + 1 < len(exact) else 2 * (end_of_voice - end)
        if before < 0 or after < 0:
            raise _stop(f"appearance {appearance.id} overlaps another one or the end of the voice")
        rows.append((start, end, min(EXTRA, before // 2), min(EXTRA, after // 2)))
    return rows


def _split(appearance: Appearance, start: int, end: int) -> list[tuple[int, int]]:
    """Longer than 60 s is only cut at the last pause that fits."""
    pauses = sorted(p for x in appearance.pauses_s if start < (p := round(x * FPS)) < end)
    parts = []
    while end - start > MAX_PART:
        fits = [p for p in pauses if start < p <= start + MAX_PART]
        if not fits:
            raise _stop(f"appearance {appearance.id} has over 60 s without a pause")
        parts.append((start, fits[-1]))
        start = fits[-1]
    return [*parts, (start, end)]


def orders(
    base: dict[str, Any],
    video_id: str,
    voice: Path | str,
    voice_s: float,
    appearances: Sequence[Appearance],
) -> list[dict[str, Any]]:
    """What the engine cuts, one order per paid job (at most 180 s of speech each).

    The base clip runs on from one appearance to the next, so neighbours join
    without a jump and movement comes back as late as possible. Every video
    starts at another place, but always at the same place for the same video.
    When the clip is long enough it only runs forwards: a hand that gestures
    backwards looks wrong.
    """
    if not appearances:
        raise _stop("the video has no presenter appearance")
    if len({a.id for a in appearances}) != len(appearances):
        raise _stop("appearances need different names")
    appearances = sorted(appearances, key=lambda a: a.start_s)
    pictures = _pictures(appearances, voice_s)
    length = int(base["frames"])
    spare = length - sum(after + last - first + before for first, last, before, after in pictures)
    number_of_places = spare + 1 if spare >= 0 else length
    place = int(hashlib.sha256(video_id.encode()).hexdigest(), 16) % number_of_places
    jobs: list[list[dict[str, Any]]] = [[]]
    for appearance, (first, last, before, after) in zip(appearances, pictures, strict=True):
        parts = _split(appearance, first - before, last + after)
        for number, (start, end) in enumerate(parts, 1):
            frames = end - start
            if sum(row["frames"] for row in jobs[-1]) + frames > MAX_JOB:
                jobs.append([])
            jobs[-1].append(
                {
                    "id": f"{appearance.id}-{number}",
                    "voice_start": start,
                    "frames": frames,
                    "base_start": place,
                    "extra_before": before if number == 1 else 0,
                    "extra_after": after if number == len(parts) else 0,
                }
            )
            place = (place + frames) % (2 * length)
    return [{"base": base, "voice": str(Path(voice).resolve()), "appearances": j} for j in jobs]


def plan_video(
    engine: Engine,
    presenter: Presenter,
    video_id: str,
    voice: Path | str,
    voice_s: float,
    appearances: Sequence[Appearance],
    folder: Path | str,
    *,
    model: str,
    hourly_usd: float,
    private_test: bool = False,
) -> list[dict[str, Any]]:
    """Free: cut every appearance and write one plan per paid job, with its highest cost."""
    base = presenter.ready(private_test=private_test)
    voice_hash = sha256_hex(Path(voice).read_bytes())
    plans = []
    for order in orders(base, video_id, voice, voice_s, appearances):
        # The same words, clip, model and price give the same folder, so nothing is made twice.
        place = {**order, "voice": voice_hash, "base": base["base_sha256"]}
        place |= {"model": model, "hourly_usd": hourly_usd}
        target = Path(folder).resolve() / canonical_hash(place)[:16]
        target.mkdir(parents=True, exist_ok=True)
        _save(target / "order.json", order)
        plan = target / "plan.json"
        if not plan.exists():
            _save(target / "items.json", engine.need("cut", target / "order.json", target / "cut"))
            engine.need("plan", plan, model, target / "items.json", "--hourly", str(hourly_usd))
        made = json.loads(plan.read_text(encoding="utf-8"))
        plans.append(
            {
                "plan": str(plan),
                "identity": made["identity"],
                "highest_cost_cents": made["limits"]["highest_cost_cents"],
                "appearances": order["appearances"],
                "face_area": presenter.read()["face_area"],
            }
        )
    return plans


def plan_again(engine: Engine, plan: Path | str, missing: Sequence[str]) -> dict[str, Any]:
    """One more job, only for the parts an ended job did not deliver. It needs its own approval."""
    plan = Path(plan).resolve()
    first = json.loads(plan.read_text(encoding="utf-8"))
    again = plan.with_name("plan-again.json")
    if first["previous"] or again.exists():
        raise _stop("this part was already tried twice; use footage in its place")
    rows = json.loads((plan.parent / "items.json").read_text(encoding="utf-8"))["items"]
    left = [row for row in rows if row["id"] in missing]
    if not left or len(left) != len(set(missing)):
        raise _stop("name the parts that are missing")
    _save(plan.parent / "items-again.json", {"items": left})
    limits = engine.need(
        "plan",
        again,
        first["engine"],
        plan.parent / "items-again.json",
        "--hourly",
        str(first["limits"]["hourly_usd"]),
        "--previous",
        first["identity"],
    )
    return {"plan": str(again), "highest_cost_cents": limits["highest_cost_cents"]}


def plan_photo(
    engine: Engine,
    photo: Path | str,
    movement: Path | str,
    folder: Path | str,
    *,
    canvas: str = "1920x1080",
    hourly_usd: float,
    model: str = "liveportrait",
    words: str = "",
) -> dict[str, Any]:
    """Free: check a photo and a recorded movement; plan the one job that joins them.

    Wan-Animate-2 sees the whole recording, so the recording is first cut to the framing of
    the photo; `words` say what the photo shows (without them: the same as in the picture).

    The finished clip then goes through `Presenter.set_up(..., route="photo")`.
    Both people, in the photo and in the movement, need a record: for a private test what
    the owner gave, for everything else their signed permission.
    """
    folder = Path(folder).resolve()
    picture = engine.need("check-photo", photo, folder / "photo", "--canvas", canvas)
    motion = _check_recording(engine, "check-movement", movement, folder / "movement")
    problems = [*picture["problems"], *motion["problems"]]
    if problems:
        raise _stop("the photo route cannot start: " + " ".join(problems))
    frames, moved = min(motion["frames"], MAX_PART), motion["base"]
    warnings = [*picture["warnings"], *motion["warnings"]]
    more: dict[str, Any] = {}
    if model == "wan-animate-2":
        frames = (min(frames, PHOTO_PICTURES) - 1) // PIECE * PIECE + 1
        target = folder / f"movement-{frames}.mp4"
        cut = _check_recording(
            engine, "same-place", moved, picture["photo"], target, "--frames", str(frames)
        )
        moved, more = cut["clip"], {"prompt": words.strip() or PHOTO_WORDS}
        if not 0.8 <= float(cut["face_size_against_photo"]) <= 1.25:
            warnings.append(
                "The face in the recording cannot be made as big as in the photo; the head may "
                "change its size at the start."
            )
    items = {
        "items": [
            {
                "id": "photo",
                "frames": frames,
                "photo": picture["photo"],
                "motion": moved,
                "canvas": picture["canvas"],
                **more,
            }
        ]
    }
    _save(folder / "items.json", items)
    limits = engine.need(
        "plan",
        folder / "plan.json",
        model,
        folder / "items.json",
        "--hourly",
        str(hourly_usd),
    )
    return {
        "plan": str(folder / "plan.json"),
        "highest_cost_cents": limits["highest_cost_cents"],
        "made_from": [sha256_hex(Path(p).read_bytes()) for p in (photo, movement)],
        "seconds": round(frames / FPS, 1),
        "warnings": warnings,
    }


def still_body(
    engine: Engine, photo: Path | str, clip: Path | str, folder: Path | str
) -> dict[str, Any]:
    """Free: only the head from the moving clip; clothes and shoulders from the photo itself.

    Says `still: false` and why when that does not fit this photo; then the clip stays as it is.
    """
    name = sha256_hex(Path(clip).read_bytes())[:12]
    return _check_recording(engine, "still-body", photo, clip, Path(folder) / f"still-{name}")


def main(argv: list[str] | None = None) -> int:
    """Prepare a person once. Everything here is free and stays on this PC."""
    from vp.adapters.lipsync_person import fills_vertical

    parser = argparse.ArgumentParser(prog="python -m vp.adapters.lipsync_presenters")
    commands = parser.add_subparsers(dest="command", required=True)
    video = commands.add_parser("video", help="prepare a person from their own recording")
    video.add_argument("--video", required=True)
    photo = commands.add_parser("photo", help="check a photo and plan the job that moves it")
    photo.add_argument(
        "--words", default="", help="what the photo shows, for the model that reads it (Chinese)"
    )
    photo.add_argument(
        "--tall", action="store_true", help="for an upright video: an upright photo fills it"
    )
    moved = commands.add_parser("photo-result", help="prepare the person from the finished job")
    moved.add_argument("--clip", required=True, help="the moving clip that the job made")
    for command in (photo, moved):
        command.add_argument("--photo", required=True)
        command.add_argument("--movement", required=True, help="the recorded head movement")
    look = commands.add_parser("approve", help="a person has watched the clip and says yes")
    look.add_argument("--by", default="", help="name of the person who watched it")
    look.add_argument(
        "--private-test", action="store_true", help="the look opens only videos marked as a test"
    )
    look.add_argument("--seen", required=True, help="fingerprint of the clip that was watched")
    for command in (video, photo, moved, look):
        command.add_argument("name", help="short name, such as aisha")
        command.add_argument("--settings", required=True)
    a = parser.parse_args(argv)
    body: dict[str, Any] = {"still": False, "why": "a recording moves by itself"}
    try:
        settings = json.loads(Path(a.settings).read_text(encoding="utf-8"))
        presenter = Presenter(settings["library"], a.name)
        if a.command == "approve":
            by = a.by or ("coordinator, for a private test" if a.private_test else "")
            seen = presenter.approve(by=by, seen_sha256=a.seen, private_test=a.private_test)
            print(json.dumps(seen["approved"], indent=2))
            return 0
        engine = Engine(settings["engine"], settings["python"])
        engine.check()
        photo_model = str(settings.get("photo_model", STANDARD_PHOTO_MODEL))
        if photo_model not in PHOTO_MODELS:
            raise _stop(f"the photo model is one of {sorted(PHOTO_MODELS)}")
        if a.command == "photo":
            hourly = float(settings.get("photo_hourly_usd", PHOTO_PRICES[photo_model]))
            answer = plan_photo(
                engine,
                a.photo,
                a.movement,
                presenter.folder / "photo",
                canvas="1080x1920" if a.tall else "1920x1080",
                hourly_usd=hourly,
                model=photo_model,
                words=a.words,
            )
            print(json.dumps(answer, indent=2))
            return 0
        if a.command == "photo-result":
            files = [sha256_hex(Path(p).read_bytes()) for p in (a.photo, a.movement)]
            if photo_model == "liveportrait":
                body = still_body(engine, a.photo, a.clip, presenter.folder)
            else:  # this model moves shoulders and hands on purpose
                body = {"still": False, "why": f"{photo_model} moves the whole body"}
            clip = body["clip"] if body["still"] else a.clip
            record = presenter.set_up(
                engine, clip, route="photo", made_from=files, photo_model=photo_model
            )
        else:
            record = presenter.set_up(engine, a.video, route="video")
    except (PipelineFailure, OSError, KeyError, ValueError) as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 1
    base = record["base"]
    print(
        json.dumps(
            {
                "still_body": body["still"] or body["why"],
                "watch": base["base"],
                "seen": base["base_sha256"],
                "problems": record["problems"],
                "warnings": record["warnings"],
                "face_area": record["face_area"],
                "fills_vertical": fills_vertical(record["face_area"], tuple(base["canvas"])),
                "approved": record["approved"],
                "source_sha256": record["source_sha256"],
            },
            indent=2,
        )
    )
    return 1 if record["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
