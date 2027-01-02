"""The speaking person inside `vp run`, for both routes (own video or photo).

1. `show_the_person` marks the scenes that show the person, after the shot plan.
2. The edit plan puts those scenes on the clock.
3. `PresenterPerson` makes lips only for those seconds, in one paid job for the
   whole video, and returns one picture track as long as the video. The seconds
   where the person is hidden are black and never paid.

The person is set up and approved once, before any video (`lipsync_presenters`).
Nothing is paid unless the owner's spend file of this run names an amount for the
presenter, and nothing is uploaded without the person's recorded permission. In a
video marked as a test the owner's word is enough; it is never recorded as signed.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

from sqlalchemy import select

from vp.adapters.context import AdapterRunContext
from vp.adapters.lipsync_jobs import PROVIDER, Engine, PaidPresenterJob, _name_problem
from vp.adapters.lipsync_presenters import (
    FPS,
    PHOTO_MODELS,
    Appearance,
    Presenter,
    plan_video,
)
from vp.adapters.manifest import AdapterManifest, LicenceInfo, NetworkPolicy, ProviderIdentity
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import AvatarRequest, AvatarResult
from vp.db.models import LedgerEntry, RightsRecordRow
from vp.domain.lipsync_rights import CONSENT_BY_WORD
from vp.failures import FailureType, PipelineFailure
from vp.ids import new_id
from vp.ledger import shared
from vp.ledger.service import LedgerService, LedgerState
from vp.media.ffmpeg import ffprobe, growing_limit_s, run_ffmpeg
from vp.providers.http import paid_expiry_error, run_approval

ADAPTER_ID = "presenter_person"
AMOUNT = "presenter_max_minor"  # in the owner's spend file: cents the presenter may use
PURPOSE = "own-videos"
TEST_PURPOSE = "test-video"  # a video marked as a test, never publishable
OWNER_WORD = "presenter-owner-word-1"  # the engine's record of the owner's word
TEST_MATERIAL = "presenter-test-material-1"  # given by the owner; the person was not asked
MODELS = {"tbdub": "TaoLiveAIGC/TBDub", "latentsync": "ByteDance/LatentSync-1.6"}
STANDARD_MODEL = "tbdub"  # the owner's choice after the blind test of 30 Dec 2026
ENDED = {"COMPLETED", "FAILED", "ERROR", "CANCELED", "CANCELLED", "EXPIRED", "DELETED"}
ASK_EVERY_S = 20.0
WAIT_IN_LINE_S = 45 * 60.0
CLOSEST = 1.47  # the largest step closer of `recipes.JUMP_SCALES`, at its end
CAPTIONS_FROM = 0.6  # share of the height; no caption look of a vertical video starts higher


def _stop(message: str, kind: FailureType = FailureType.USER_INPUT) -> PipelineFailure:
    return PipelineFailure(kind, message)


# --- which scenes show the person -------------------------------------------------


def _named(scene: dict[str, Any]) -> set[str]:
    """The sentences of this shot whose picture note names people or a number."""
    return {
        str(note.get("sentence_id") or note.get("text"))
        for note in scene.get("picture_notes") or ()
        if note.get("who") or note.get("people") or note.get("numbers")
    }


def show_the_person(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The person opens each thought and says the last words; footage fills the rest.

    Two scenes with the person never touch, because the cut between them would not
    be visible. Medium shots are left out: the edit may drop those. Every scene
    keeps its search words.

    Where the opening shot of a thought is the only picture of a sentence about people
    or a number, the viewer must see them: the person takes another shot of that thought,
    also a medium one. The first and the last appearance never move, and none is lost.
    """
    beats: dict[Any, list[int]] = {}
    for index, scene in enumerate(scenes):
        key = scene.get("beat_id") or tuple(scene.get("script_segment_ids") or (index,))
        beats.setdefault(key, []).append(index)

    def stays(index: int) -> bool:
        return scenes[index].get("shot_size") != "medium"

    def free(index: int) -> bool:
        scene = scenes[index]
        return not scene.get("card_kind") and scene.get("visual_source", "stock") == "stock"

    def apart(first: int, second: int) -> bool:
        return any(stays(k) for k in range(first + 1, second))

    def hides(index: int, members: list[int]) -> bool:
        seen = [_named(scenes[k]) for k in members if k != index and stays(k)]
        return bool(_named(scenes[index]).difference(*seen))

    chosen: list[int] = []
    for number, members in enumerate(beats.values()):
        usable = [i for i in members if stays(i) and free(i)]
        if number and number == len(beats) - 1:
            usable.reverse()
        for i in usable[:1]:
            if not chosen or apart(chosen[-1], i):
                chosen.append(i)
    # All places are chosen together, because an appearance that moves can make room for the one
    # before it: first the fewest hidden sentences, then the fewest moves, then no medium shots.
    rows = {i: ((0, 0, 0), [i]) for i in chosen[:1]}
    for place, usual in enumerate(chosen[1:], 1):
        members = next(m for m in beats.values() if usual in m)
        middle = place < len(chosen) - 1
        longer: dict[int, tuple[tuple[int, int, int], list[int]]] = {}
        for i in members if middle else [usual]:
            before = [row for last, row in rows.items() if apart(last, i)]
            if before and free(i):
                (hidden, moved, medium), row = min(before)
                hidden += middle and hides(i, members)
                longer[i] = (hidden, moved + (i != usual), medium + (not stays(i))), [*row, i]
        rows = longer
    if rows:
        chosen = min(rows.values())[1]
    return [
        {**scene, "visual_source": "avatar"} if i in chosen else scene
        for i, scene in enumerate(scenes)
    ]


def appearances_in(edit_plan: dict[str, Any], voice_s: float) -> list[dict[str, Any]]:
    """The seconds in which the edit shows the person, while the voice speaks."""
    if not (edit_plan.get("visual_story") and edit_plan.get("require_scene_match")):
        raise _stop("the edit plan has no exact seconds for the person", FailureType.NOT_SUPPORTED)
    last = math.floor(voice_s * FPS + 1e-6) / FPS
    shown = [
        (float(s["timeline_start_s"]), float(s["timeline_start_s"]) + float(s["target_duration_s"]))
        for s in edit_plan["scenes"]
        if s["source_policy"]["primary"] == "avatar"
    ]
    return [
        {"id": f"a{number}", "start_s": start, "end_s": min(end, last)}
        for number, (start, end) in enumerate(sorted(shown), 1)
        if min(end, last) - start > 1 / FPS
    ]


def whole_talk(words: list[dict[str, Any]], voice_s: float) -> list[dict[str, Any]]:
    """Split screen shows the person all the time; a long talk is cut at real pauses."""
    pauses = [
        (float(a["end_s"]) + float(b["start_s"])) / 2
        for a, b in pairwise(words)
        if float(b["start_s"]) - float(a["end_s"]) >= 0.12
    ]
    last = math.floor(voice_s * FPS + 1e-6) / FPS
    return [{"id": "a1", "start_s": 0.0, "end_s": last, "pauses_s": pauses}]


# --- the person of this brief -----------------------------------------------------


@dataclass(frozen=True)
class Person:
    """`lipsync: {settings: FILE, presenter: NAME}` of a brief, read and checked."""

    settings: dict[str, Any]
    presenter: Presenter
    engine: Engine
    test: bool = False  # the pipeline marks such a run before anything else is asked

    @classmethod
    def of(cls, brief: dict[str, Any]) -> Person:
        wanted = brief.get("lipsync")
        if not isinstance(wanted, dict) or not wanted.get("settings"):
            raise _stop("the brief needs lipsync: {settings: FILE, presenter: NAME}")
        try:
            settings = json.loads(Path(wanted["settings"]).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise _stop("the presenter settings file cannot be read") from exc
        needed = {"engine", "python", "account", "bucket", "state", "library"}
        if not isinstance(settings, dict) or (missing := needed - settings.keys()):
            raise _stop(f"the presenter settings lack: {sorted(missing) if settings else 'all'}")
        # Another model only when the settings name it.
        settings = {"model": STANDARD_MODEL, **settings}
        if settings["model"] not in MODELS:
            raise _stop(f"the lips model is one of {sorted(MODELS)}")
        presenter = Presenter(settings["library"], str(wanted.get("presenter", "")))
        engine = Engine(settings["engine"], settings["python"])
        return cls(settings, presenter, engine, test=brief.get("test_run") is True)

    def check(self, route: str, voice_id: str) -> dict[str, Any]:
        """Free, before anything is paid: the look, the permissions and the engine."""
        record = self.presenter.read()
        wanted = {"footage": "video", "photo": "photo"}.get(route)
        if wanted != record["route"]:
            raise _stop(
                f"the brief says presenter {route!r}, but {self.presenter.id} was made "
                f"from a {record['route']}"
            )
        self.presenter.ready(private_test=self.test)
        found, by_word = self._permissions(record, voice_id)
        for consent in found:
            if not by_word and consent.get("commercial_use") is not True:
                raise _stop(
                    "a signed permission does not cover commercial use", FailureType.POLICY_BLOCKED
                )
        # A private test does not wait for a person's name; every other video does.
        needed = ("licence", "evidence") + (() if self.test else ("checked_by",))
        # A photo that was made to move has used a second model.
        for name in ("model_licence", *(("photo_model_licence",) if _photo_model(record) else ())):
            licence = self.settings.get(name)
            if not isinstance(licence, dict) or not all(
                str(licence.get(k) or "").strip() for k in needed
            ):
                raise _stop(
                    f"the presenter settings need {name}: {{{', '.join(needed)}}}",
                    FailureType.POLICY_BLOCKED,
                )
        self.engine.check()
        return record

    def carry_over_rights(self, session: Any, tenant_id: str, voice_id: str) -> None:
        """The final rights check reads this job's database, and that starts empty.

        Nothing is decided here: the rows repeat the permissions and the licence check,
        which `check` has just asked for. The owner's word is never written as cleared.
        """
        record = self.presenter.read()
        found, by_word = self._permissions(record, voice_id)
        ends = [str(c["ends_on"]) for c in found if c.get("ends_on")]
        evidence = "; ".join(
            f"{c.get('said_by')}, {c.get('said_on')}: {c.get('owner_said')}"
            if by_word
            else str(c.get("evidence_path", ""))
            for c in found
        )[:500]
        asked = all(c.get("schema") != TEST_MATERIAL for c in found)
        word = "owner's word, private test only, nothing signed"
        if not asked:
            word = "test material from the owner, private test only, agreement not asked"

        def used(model: str, licence: dict[str, Any]) -> tuple[str, str, str, str, str, None]:
            checked = str(licence.get("checked_by") or "").strip()
            who = f"checked by {checked}" if checked else "private test, no person has checked it"
            evidence = f"{licence['evidence']} ({who})"
            return "ai_output", model, "not_applicable", licence["licence"], evidence, None

        rows = [
            ("face", "presenter:" + record["source_sha256"],
             CONSENT_BY_WORD if by_word else "granted",
             word if by_word else "signed permission",
             evidence, min(ends, default=None)),
            used(MODELS[self.settings["model"]], self.settings["model_licence"]),
        ]  # fmt: skip
        if model := _photo_model(record):
            rows.append(used(model, self.settings["photo_model_licence"]))
        for kind, subject, consent, name, evidence, until in rows:
            known = select(RightsRecordRow).where(
                RightsRecordRow.tenant_id == tenant_id,
                RightsRecordRow.kind == kind,
                RightsRecordRow.subject == subject,
            )
            if session.execute(known).first() is None:
                session.add(
                    RightsRecordRow(
                        rights_id=new_id("rights"),
                        tenant_id=tenant_id,
                        kind=kind,
                        subject=subject,
                        consent=consent,
                        commercial_use_cleared=consent != CONSENT_BY_WORD,
                        synthetic_fixture=False,
                        evidence_ref=evidence,
                        valid_until=until,
                        meta_json={"licence_type": name},
                    )
                )
        session.flush()

    def _permissions(
        self, record: dict[str, Any], voice_id: str
    ) -> tuple[list[dict[str, Any]], bool]:
        """The permissions for this person and voice, and whether they are only the owner's word.

        Signed papers open every video. Without them the owner's word, or test material that the
        owner gave, opens a video that is marked as a test and can never be published (owner's
        decisions of 28 and 31 December 2026).
        """
        try:
            return self._covering(record, voice_id, by_word=False), False
        except PipelineFailure:
            if not self.test:
                raise
        return self._covering(record, voice_id, by_word=True), True

    def _covering(
        self, record: dict[str, Any], voice_id: str, *, by_word: bool
    ) -> list[dict[str, Any]]:
        origin = set(record.get("made_from") or [record["source_sha256"]])
        found, faces, voices = [], set(), set()
        for path in sorted((self.presenter.folder / "consents").glob("*.json")):
            consent = json.loads(path.read_text(encoding="utf-8"))
            if not _usable(consent, by_word=by_word):
                continue
            found.append(consent)
            if by_word or consent.get("covers_face") is True:
                faces |= {f["sha256"].lower() for f in consent["files"] if f["kind"] == "face"}
            if by_word or consent.get("covers_voice") is True:
                voices |= set(consent.get("voice_ids") or ())
        if not origin <= faces:
            needed = (
                "test material record, owner's word or signed permission"
                if by_word
                else "signed permission"
            )
            raise _stop(
                f"no {needed} to show {self.presenter.id} in new videos",
                FailureType.POLICY_BLOCKED,
            )
        if not voice_id or voice_id not in voices:
            raise _stop(
                f"no recorded permission to send voice {voice_id or '(unknown)'} to the lips job",
                FailureType.POLICY_BLOCKED,
            )
        return found

    def consents_for(self, plan: Path, voice_id: str) -> tuple[list[str], str]:
        """The records, each with this job's clips cut from what it covers, and the purpose.

        The engine checks them again: status, purpose, place, dates and the signed paper.
        """
        record = self.presenter.read()
        origin = set(record.get("made_from") or [record["source_sha256"]])
        items = json.loads(plan.read_text(encoding="utf-8"))["items"]
        found, by_word = self._permissions(record, voice_id)
        sound = {"kind": "computer_voice", "voice": voice_id} if by_word else {"kind": "voice"}
        written = []
        for number, consent in enumerate(found):
            files = list(consent["files"])
            named = {f["sha256"].lower() for f in files if f["kind"] == "face"}
            if (by_word or consent.get("covers_face") is True) and origin & named:
                files += [{"kind": "face", "sha256": i["video"]["sha256"]} for i in items]
            covers_voice = by_word or consent.get("covers_voice") is True
            if covers_voice and voice_id in (consent.get("voice_ids") or ()):
                files += [{**sound, "sha256": i["audio"]["sha256"]} for i in items]
            target = plan.with_name(f"consent-{number}.json")
            target.write_text(json.dumps({**consent, "files": files}, indent=2), encoding="utf-8")
            written.append(str(target))
        return written, TEST_PURPOSE if by_word else PURPOSE


def _photo_model(record: dict[str, Any]) -> str | None:
    """The model that made this person's photo move; records before January 2027 do not say."""
    name = record.get("photo_model")
    return PHOTO_MODELS[name] if name else None


def _usable(consent: dict[str, Any], *, by_word: bool) -> bool:
    """A record counts only as what it is: a signed paper, or for tests what the owner gave."""
    if consent.get("covers_new_videos") is not True:
        return False
    says = (consent.get("status"), consent.get("person_agreed"))
    if consent.get("schema") == OWNER_WORD:
        true = says == ("OWNER_SAID_YES", True)
    elif consent.get("schema") == TEST_MATERIAL:
        true = says == ("GIVEN_BY_OWNER", "NOT_ASKED") and consent.get("shows_a_child") is False
    else:
        return not by_word and consent.get("status") == "CONFIRMED"
    return (
        by_word
        and true
        and consent.get("signed_paper") is False
        and TEST_PURPOSE in (consent.get("purposes") or ())
    )


def presenter_amount(run_id: str) -> dict[str, Any]:
    """The owner's spend file of this run, when it names an amount for the presenter."""
    approval = run_approval(run_id, for_run=run_id)
    if approval is None:
        raise _stop(f"no valid spend file for run {run_id}", FailureType.POLICY_BLOCKED)
    amount = approval.get(AMOUNT)
    if type(amount) is not int or amount <= 0 or approval["currency"] != "USD":
        raise _stop(
            f"the owner's spend file names no amount for the presenter ({AMOUNT}, in cents)",
            FailureType.POLICY_BLOCKED,
        )
    if problem := paid_expiry_error(approval) or _name_problem(approval["approved_by"]):
        raise _stop(problem, FailureType.POLICY_BLOCKED)
    return approval


def amount_is_named(run_id: str) -> None:
    """Before the voice is paid. A job that was already sent needs no amount to be fetched."""
    path = Path(os.environ.get("VP_RUN_APPROVALS_DIR") or "run_approvals") / f"{run_id}.json"
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("presenter_jobs"):
            return
    except (OSError, ValueError, AttributeError):
        pass
    presenter_amount(run_id)


# --- one paid job, counted in the books of this video -------------------------------


def lips_sent(session: Any, run_id: str) -> dict[str, LedgerEntry]:
    """The presenter jobs this video paid for or may have to pay for, by their identity."""
    rows = session.scalars(
        select(LedgerEntry).where(
            LedgerEntry.job_id == run_id,
            LedgerEntry.provider_id == PROVIDER,
            LedgerEntry.stage == "avatar",
            LedgerEntry.state.in_(
                (LedgerState.SUBMITTED, LedgerState.RECONCILING, LedgerState.SETTLED)
            ),
        )
    ).all()
    return {
        row.idempotency_key.partition(":")[2]: row
        for row in rows
        if row.state != LedgerState.SETTLED or row.settled_minor  # closed at zero: never started
    }


def refuse_other_lips(session: Any, run_id: str, wanted: list[dict[str, Any]], state: Path) -> None:
    """One video pays for its lips once. Other seconds or another voice are the owner's decision.

    `wanted` are the plans of the jobs this video needs now. The same jobs again cost nothing.
    """
    new = [p for p in wanted if not (state / p["identity"] / "invoked.json").exists()]
    here = {p["identity"] for p in wanted}
    # The ledger says SUBMITTED before the engine sends. Only the engine's mark in the job's folder
    # tells whether it left this PC; without the folder nobody knows, so it counts as sent.
    paid = {
        k: row
        for k, row in lips_sent(session, run_id).items()
        if k not in here
        and (
            row.state == LedgerState.SETTLED
            or (state / k / "invoked.json").exists()
            or not (state / k).exists()
        )
    }
    if not new or not paid:
        return
    cents = sum(int(row.settled_minor or row.estimated_minor) for row in paid.values())
    more = sum(int(p["highest_cost_cents"]) for p in new)
    raise _stop(
        f"the lips of this video were already sent and count {cents} cents. The person would now "
        f"speak in other seconds or with another voice, and new lips would cost up to {more} cents "
        "more. Nothing new was sent. The video goes on only with the seconds and the voice of the "
        "paid lips. Buying new ones is the owner's decision; there is no way yet to give that yes "
        "to this video, so it stays stopped",
        FailureType.POLICY_BLOCKED,
    )


class RunPresenterJob(PaidPresenterJob):
    """The same job and the same never-send-twice rules as `lipsync_jobs`.

    Two things differ: the approval is the owner's spend file of the whole run, and
    the amount is counted under this video's own ledger entry.
    """

    def __init__(self, *args: Any, run_id: str, ledger: LedgerService, tenant_id: str, **kw: Any):
        super().__init__(*args, **kw)
        self.run_id, self.ledger, self.tenant_id = run_id, ledger, tenant_id
        self.approval_id = run_id

    def _approval(self, needed: dict[str, Any]) -> dict[str, Any]:
        approval = presenter_amount(self.run_id)
        used = dict(approval.get("presenter_jobs") or {})
        cents = int(needed["highest_cost_cents"])
        others = sum(v for k, v in used.items() if k != self.identity)
        if others + cents > approval[AMOUNT]:
            raise _stop(
                f"the presenter needs up to {others + cents} cents; the owner allowed "
                f"{approval[AMOUNT]}",
                FailureType.BUDGET_BLOCKED,
            )
        spent = int(approval.get("spent_minor", 0))
        if self.identity not in used and spent + cents > approval["max_budget_minor"]:
            raise _stop(
                f"this run may spend {approval['max_budget_minor']} cents in total; {spent} are "
                f"used and the presenter needs up to {cents}",
                FailureType.BUDGET_BLOCKED,
            )
        return {**approval, "max_budget_minor": cents}

    def _count(self, amount: int, cap: int) -> None:
        entry = self.ledger.estimate(
            tenant_id=self.tenant_id,
            job_id=self.run_id,
            provider_id=PROVIDER,
            estimated_minor=amount,
            currency="USD",
            idempotency_key=self.key,
            stage="avatar",
        )
        if entry.state == "ESTIMATED":
            self.ledger.reserve(entry.id)
        self._note_in_spend_file(amount)
        if entry.state == "RESERVED":
            self.ledger.submit(entry.id)
        if entry.state != "SUBMITTED":
            raise _stop(
                f"this job is {entry.state} in the ledger although it was never sent",
                FailureType.INTEGRITY_FAILED,
            )
        self.entry_key = entry.id
        (self.folder / "counted_as.json").write_text(json.dumps({"key": entry.id}))
        # Saved before anything leaves. The shared record is written once more by
        # `start` under the same key, which counts nothing twice.
        self.ledger.session.commit()
        super()._count(amount, cap)

    def _counted(self, today: dict[str, Any]) -> bool:
        return self.identity in (presenter_amount(self.run_id).get("presenter_jobs") or {})

    def _note_in_spend_file(self, amount: int) -> None:
        """So the later calls of this run see what the presenter already uses."""
        folder = Path(os.environ.get("VP_RUN_APPROVALS_DIR") or "run_approvals")
        path = folder / f"{self.run_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        jobs = dict(data.get("presenter_jobs") or {})
        if self.identity in jobs:
            return
        jobs[self.identity] = amount
        data |= {"presenter_jobs": jobs, "spent_minor": int(data.get("spent_minor", 0)) + amount}
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _unknown_cost(self) -> None:
        """Sent: the highest cost keeps counting until a person reads the billing page."""
        self.ledger.session.expire_all()
        entry = self.ledger.estimate(
            tenant_id=self.tenant_id,
            job_id=self.run_id,
            provider_id=PROVIDER,
            estimated_minor=0,
            currency="USD",
            idempotency_key=self.key,
        )
        if entry.state == "SUBMITTED":
            self.ledger.mark_unknown(
                entry.id, f"presenter job {self.identity}; read the billing page, then settle"
            )
            self.ledger.session.commit()

    def make(
        self, *, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time
    ) -> dict[str, Any]:
        """Send once, wait for the end, bring the clips back. Safe to call again."""
        try:
            self.start()
        finally:
            if self._sent():
                self._unknown_cost()
        limits = json.loads(self.plan.read_text(encoding="utf-8"))["limits"]
        give_up = clock() + limits["minutes"] * 60 + WAIT_IN_LINE_S
        while True:
            try:
                state = str(self.status().get("state"))
            except PipelineFailure:  # no answer this time; the job itself runs on
                state = "NO_ANSWER"
            if state in ENDED:
                return self.fetch()
            if clock() > give_up:
                raise _stop(
                    f"the presenter job has not ended (last answer: {state}). It is not sent "
                    "again. Resume this video later; it then only fetches the clips.",
                    FailureType.UNKNOWN_OUTCOME,
                )
            sleep(ASK_EVERY_S)


def fills_vertical(face_area: list[int] | None, canvas: tuple[int, int]) -> bool:
    """Whether the middle of a wide picture, cut to 9:16, keeps the whole face.

    The mouth, about four fifths down the face, must also stay above the captions,
    even after the largest step closer (`_jump_closer` with `keep_head`).
    """
    if not face_area:
        return False
    left, top, right, bottom = face_area
    middle, half = canvas[0] / 2, canvas[1] * 9 / 16 / 2
    mouth = (top + 0.8 * (bottom - top)) / canvas[1]
    lowest = 0.5 + (mouth - 0.5) * CLOSEST + 0.25 * (CLOSEST - 1)
    return left >= middle - 0.9 * half and right <= middle + 0.9 * half and lowest <= CAPTIONS_FROM


# --- the picture track --------------------------------------------------------------


def join_track(
    clips: Iterable[tuple[int, int, Path]], total_s: float, canvas: tuple[int, int], target: Path
) -> int:
    """Clips at their own pictures, black between them; returns the number of pictures."""
    total = math.ceil(total_s * FPS - 1e-6)
    width, height = canvas
    same = "format=yuv420p,setsar=1,setpts=PTS-STARTPTS"
    inputs: list[str] = []
    parts: list[str] = []
    at = 0

    def black(frames: int) -> None:
        if frames > 0:
            parts.append(f"color=c=black:s={width}x{height}:r={FPS},trim=end_frame={frames},{same}")

    rows = sorted(clips)
    for number, (start, frames, path) in enumerate(rows):
        if start < at or start + frames > total:
            raise _stop("the person's clips overlap or run too long", FailureType.INTEGRITY_FAILED)
        black(start - at)
        inputs += ["-i", str(path)]
        hold = total - start - frames if number == len(rows) - 1 else 0
        # After the last word the last picture stays, so the end is never black.
        stay = f",tpad=stop_mode=clone:stop={hold}" if hold else ""
        parts.append(f"[{number}:v]fps={FPS},trim=end_frame={frames},{same}{stay}")
        at = start + frames + hold
    black(total - at)
    graph = ";".join(f"{part}[p{i}]" for i, part in enumerate(parts))
    graph += ";" + "".join(f"[p{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}[v]"
    run_ffmpeg(
        [*inputs, "-filter_complex", graph, "-map", "[v]", "-r", str(FPS), "-c:v", "libx264",
         "-preset", "fast", "-crf", "12", "-pix_fmt", "yuv420p", str(target)],
        timeout_s=growing_limit_s(total_s, 10.0, 900.0),
    )  # fmt: skip
    found = ffprobe(target)
    if (found.width, found.height) != canvas or abs(found.duration_s - total / FPS) > 0.5 / FPS:
        raise _stop("the person's track has a wrong size or length", FailureType.INTEGRITY_FAILED)
    return total


class PresenterPerson:
    adapter_id = ADAPTER_ID
    version = "1.0.0"

    def __init__(self, ctx: AdapterRunContext | None = None) -> None:
        self.ctx = ctx

    @classmethod
    def manifest(cls) -> AdapterManifest:
        return AdapterManifest(
            adapter_id=cls.adapter_id,
            version=cls.version,
            capability=Capability.AVATAR,
            supported_contract_versions=("1",),
            retry={"max_attempts": 1},
            timeout_s=10800,
            languages=("ur", "en"),
            aspect_ratios=("16:9", "9:16"),
            codecs=("h264",),
            output_formats=("video/mp4",),
            synthetic_output=True,
            licences=LicenceInfo(
                code="project", weights="UNKNOWN", commercial_use_status="not_cleared"
            ),
            network=NetworkPolicy(
                allowed_hosts=("huggingface.co",),
                redirect_policy="https_only",
                owner_media_leaves_machine=True,
                data_retention="Private storage; no automatic deletion yet",
            ),
            provider=ProviderIdentity(
                provider_id=PROVIDER, model_id="presenter-jobs", revision_resolution="pinned"
            ),
            cost_estimation={"idempotency_supported": True, "method": "time limit of the job"},
            limitations="Needs a presenter that was set up, approved and signed for.",
        )

    def execute(self, request: Any) -> dict[str, Any]:
        if self.ctx is None:
            raise _stop("Adapter context required", FailureType.INTEGRITY_FAILED)
        ctx = self.ctx
        req = (
            request if isinstance(request, AvatarRequest) else AvatarRequest.model_validate(request)
        )
        p = req.params
        # The mark in the shared spend record decides, not what the brief says.
        test_run = shared.is_test_run(req.job_id)
        person = Person.of({"lipsync": p["lipsync"], "test_run": test_run})
        voice_id = str(p.get("voice_id") or "")
        record = person.check(str(p["route"]), voice_id)
        canvas = (int(record["base"]["canvas"][0]), int(record["base"]["canvas"][1]))
        if (canvas[0] > canvas[1]) != (req.aspect_ratio == "16:9"):
            raise _stop("the person was recorded for the other video shape (wide or tall)")
        ledger = LedgerService.for_job(req.job_id)
        if ledger is None:
            raise _stop("this run has no ledger", FailureType.BUDGET_BLOCKED)

        state = Path(person.settings["state"]).resolve()
        voice = state / "voices" / f"{req.narration_ref.sha256}.audio"
        voice.parent.mkdir(parents=True, exist_ok=True)
        if not voice.exists():
            voice.write_bytes(ctx.read_bytes(req.narration_ref.artifact_id))
        plans = plan_video(
            person.engine,
            person.presenter,
            req.job_id,
            voice,
            float(p["voice_s"]),
            [Appearance(**row) for row in p["appearances"]],
            state / "plans",
            model=person.settings["model"],
            hourly_usd=float(person.settings.get("hourly_usd", 2.5)),
            private_test=test_run,
        )
        refuse_other_lips(ledger.session, req.job_id, plans, state)
        # All or nothing: never pay for the first job when the second has no money.
        # Clips of jobs that were sent are fetched even when the spend file has ended.
        if any(not (state / p["identity"] / "invoked.json").exists() for p in plans):
            needed = sum(int(plan["highest_cost_cents"]) for plan in plans)
            allowed = presenter_amount(req.job_id)[AMOUNT]
            if needed > allowed:
                raise _stop(
                    f"the presenter needs up to {needed} cents; the owner allowed {allowed}",
                    FailureType.BUDGET_BLOCKED,
                )
        clips: list[tuple[int, int, Path]] = []
        for plan in plans:
            consents, purpose = person.consents_for(Path(plan["plan"]), voice_id)
            job = RunPresenterJob(
                person.engine,
                plan["plan"],
                account=person.settings["account"],
                bucket=person.settings["bucket"],
                state=state,
                consents=consents,
                purpose=purpose,
                run_id=req.job_id,
                ledger=ledger,
                tenant_id=req.tenant_id,
            )
            made = job.make()
            if made["missing"]:
                raise _stop(
                    f"the presenter job did not deliver {made['missing']}. It is not sent again. "
                    "Use `plan_again` for these parts, or make the video without the person.",
                    FailureType.FATAL,
                )
            where = {row["id"]: row for row in plan["appearances"]}
            clips += [
                (where[d["id"]]["voice_start"], int(d["frames"]), Path(d["video"]))
                for d in made["done"]
            ]
        track = state / "tracks" / f"{req.job_id}.mp4"
        track.parent.mkdir(parents=True, exist_ok=True)
        join_track(clips, req.duration_s, canvas, track)
        parents = (req.narration_ref.artifact_id, req.timing_map_ref.artifact_id)
        video = ArtifactRef.model_validate(
            ctx.write_artifact(
                track.read_bytes(),
                media_type="video/mp4",
                parent_ids=parents,
                adapter_id=self.adapter_id,
                adapter_version=self.version,
                exact_params={
                    "presenter": person.presenter.id,
                    "route": record["route"],
                    "source_sha256": record["source_sha256"],
                    "model": MODELS[person.settings["model"]],
                    "jobs": [plan["identity"] for plan in plans],
                    "simulated_backend": False,
                    "fills_vertical": fills_vertical(record["face_area"], canvas),
                    "face_area": record["face_area"],
                },
            )
        )
        track.unlink()
        return AvatarResult(
            request_id="req_" + str(plans[0]["identity"])[:20],
            adapter_id=self.adapter_id,
            adapter_version=self.version,
            artifacts=(video,),
            video=video,
            returned_audio=req.narration_ref,
            native_width=canvas[0],
            native_height=canvas[1],
            native_fps=float(FPS),
            codec="h264",
            licence_status="not_cleared",
            watermark="unknown",
        ).model_dump(mode="json")
