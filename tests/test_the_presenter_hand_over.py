"""The speaking person reaches `vp run`: who they are, and what they may cost.

Routes 2 and 3 of the owner's first videos. Three things decide whether a
presenter is made, and all three come from the owner profile and the registered
stack profile, never from the sentence: the presenter's name, the settings file
for their lips, and a stack profile that binds the presenter step. The part of
the money they may use is the owner's own figure -- from the amount they
approved for test videos, or typed by them for a real video -- and the presenter
step refuses to send without it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from vp.ledger import shared
from vp.session_driver import (
    CommandResult,
    ScriptedAnswers,
    _brief_yaml,
    _resolve,
    run_once,
)

_CONNECTED = "openai_elevenlabs_pixabay"  # the one profile that binds presenter_person


def _profile(path: Path, **overrides: object) -> Path:
    data: dict[str, object] = {
        "language": "ur",
        "audience_region": "Pakistan",
        "format": "long_form",
        "target_duration_s": 90,
        "stack_profile": _CONNECTED,
        "script_style": "news",
        "style": "task15_news",
        "presenter": "footage",
        "approver": "Shoaib",
        "approver_role": "owner",
        "max_budget_minor": 300,
        "lipsync": {"settings": "E:/presenters/settings.json", "presenter": "shoaib"},
    }
    data.update(overrides)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


class _Started:
    """A runner that stops right after the start, keeping what it was given."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.env: dict[str, str] = {}

    def __call__(self, argv: list[str], env: dict[str, str]) -> CommandResult:
        self.calls.append(list(argv))
        self.env = dict(env)
        if argv[0] in {"run", "rehearse"}:
            # The spend file is written once vp reports the job id, so the start
            # has to succeed for there to be one to look at.
            return CommandResult(0, "Job ID: job_hand_over\n", "")
        return CommandResult(2, "", "stopped after the start")


def _run(tmp_path: Path, answers: list[str], **changes: object) -> tuple[Any, _Started]:
    runner = _Started()
    result = run_once(
        "Green tea harvest",
        profile_path=_profile(tmp_path / "owner.yaml", **changes),
        work_dir=tmp_path / "work",
        answers=ScriptedAnswers(answers),
        runner=runner,
        env={"VP_NETWORK_POLICY": "deny"},
    )
    return result, runner


def _spend_file(tmp_path: Path) -> dict[str, Any]:
    files = sorted((tmp_path / "work" / "run_approvals").glob("*.json"))
    assert files, "no spend file was written"
    return json.loads(files[0].read_text(encoding="utf-8"))


# --- who speaks -----------------------------------------------------------------


def test_the_brief_says_who_speaks_and_with_which_settings(tmp_path: Path) -> None:
    resolved, error = _resolve(
        "Green tea harvest", yaml.safe_load(_profile(tmp_path / "owner.yaml").read_text("utf-8"))
    )
    assert resolved is not None, error
    brief = yaml.safe_load(_brief_yaml(resolved, "Green tea harvest"))

    assert brief["presenter"] == "footage"
    assert brief["lipsync"] == {
        "settings": "E:/presenters/settings.json",
        "presenter": "shoaib",
    }


def test_the_sentence_can_never_name_a_presenter_or_a_settings_file(tmp_path: Path) -> None:
    """The sentence may ask for a presenter; whose face it is, it can never say.

    A name and a settings file come from the owner profile alone, so a topic
    line cannot point the run at another person's face or at some other file.
    """
    resolved, error = _resolve(
        "presenter footage | lipsync presenter nadia settings C:/elsewhere.json",
        yaml.safe_load(
            _profile(tmp_path / "owner.yaml", presenter="off", lipsync={}).read_text("utf-8")
        ),
    )
    assert resolved is not None, error
    brief = yaml.safe_load(_brief_yaml(resolved, "Green tea harvest"))

    assert brief["presenter"] == "footage", "that override is the sentence's to make"
    assert "lipsync" not in brief, "the sentence put a person into the brief"
    assert resolved.lipsync_presenter == "" and resolved.lipsync_settings == ""
    # And with nobody named in the profile, such a run is refused outright.
    _, runner = _run(tmp_path, ["yes", "$3.00", "$1.20"], lipsync={})
    assert runner.calls == []


def test_a_presenter_run_starts_when_the_profile_and_the_stack_agree(tmp_path: Path) -> None:
    result, runner = _run(tmp_path, ["yes", "$3.00", "$1.20"])

    assert result.status != "stopped" or "not connected" not in result.message
    assert runner.calls and runner.calls[0][0] == "run"
    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["lipsync"]["presenter"] == "shoaib"


def test_without_the_lipsync_values_a_presenter_is_still_refused(tmp_path: Path) -> None:
    result, runner = _run(tmp_path, ["yes", "$3.00", "$1.20"], lipsync={})

    assert result.status == "stopped"
    assert "not connected" in result.message
    assert runner.calls == [], "a paid job was started without the person"


def test_a_stack_profile_without_the_presenter_step_refuses_too(tmp_path: Path) -> None:
    """`lipsync_avatar` is the old step; only `presenter_person` makes a real person."""
    result, runner = _run(
        tmp_path,
        ["yes", "$3.00", "$1.20"],
        stack_profile="ollama_cloud_elevenlabs_pixabay_lipsync",
    )

    assert result.status == "stopped"
    assert "not connected" in result.message
    assert runner.calls == []


# --- what they may cost ----------------------------------------------------------


def test_the_owners_typed_share_reaches_the_spend_file(tmp_path: Path) -> None:
    _run(tmp_path, ["yes", "$3.00", "$1.20"])

    spend = _spend_file(tmp_path)
    assert spend["max_budget_minor"] == 300
    assert spend["presenter_max_minor"] == 120


def test_a_share_larger_than_the_cap_starts_nothing(tmp_path: Path) -> None:
    result, runner = _run(tmp_path, ["yes", "$3.00", "$4.00"])

    assert result.status == "need_cap"
    assert runner.calls == []
    assert not (tmp_path / "work" / "run_approvals").exists()


def test_a_run_without_a_presenter_asks_nothing_and_says_nothing(tmp_path: Path) -> None:
    _run(tmp_path, ["yes", "$3.00"], presenter="off")

    spend = _spend_file(tmp_path)
    assert "presenter_max_minor" not in spend


def test_the_face_may_leave_this_computer_only_for_such_a_run(tmp_path: Path) -> None:
    _, with_person = _run(tmp_path, ["yes", "$3.00", "$1.20"])
    assert with_person.env.get("VP_ALLOW_OWNER_MEDIA_EGRESS") == "1"

    other = tmp_path / "other"
    other.mkdir()
    _, without = _run(other, ["yes", "$3.00"], presenter="off")
    assert "VP_ALLOW_OWNER_MEDIA_EGRESS" not in without.env


# --- a test video takes both figures from the owner's one yes ---------------------


def test_a_test_video_takes_the_share_from_the_approved_amount(tmp_path: Path) -> None:
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=120)

    _, runner = _run(tmp_path, [], test_run=True)

    assert runner.calls and runner.calls[0][0] == "run"
    spend = _spend_file(tmp_path)
    assert spend["presenter_max_minor"] == 120
    state = shared.test_budget()
    assert state is not None
    assert spend["expires_at"].startswith(state["expires_at"][:13]), (
        "a test video's spend file must last as long as the owner's amount, "
        "because the presenter's step can start an hour into the run"
    )


def test_a_test_video_with_a_presenter_needs_the_owners_share_first(tmp_path: Path) -> None:
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person")  # no presenter figure

    result, runner = _run(tmp_path, [], test_run=True)

    assert result.status == "need_cap"
    assert "speaking person" in result.message
    assert runner.calls == [], "nothing was started"


def test_the_share_can_never_be_more_than_the_whole_amount() -> None:
    shared.init(by="Test Person")
    with pytest.raises(ValueError, match="more than the whole amount"):
        shared.approve_test_budget(amount_minor=100, by="Test Person", presenter_minor=150)


# --- one figure for the person, across every test video --------------------------


def _presenter_cost(job_id: str, cents: int, entry_key: str) -> None:
    """Count a lips job the way the presenter step does: its own provider."""
    shared.reserve(
        entry_key=entry_key,
        job_id=job_id,
        provider_id=shared.PRESENTER_PROVIDERS[0],
        amount_minor=cents,
        daily_cap_minor=400,
    )


def test_a_second_test_video_gets_only_what_the_person_has_left(tmp_path: Path) -> None:
    """The fault the coordinator found: each video wrote the whole figure.

    The owner approves one figure for the speaking person, for all the test
    videos together. The plan has two videos with a person, recording and photo,
    so without counting it across them the person could cost twice the figure.
    """
    shared.init(by="Test Person")
    # $2.40: what the two planned videos with a person really need, 60s each.
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=240)
    shared.register_test_run("job_first_video")
    _presenter_cost("job_first_video", 84, "entry_first_lips")

    _, runner = _run(tmp_path, [], test_run=True)

    assert runner.calls and runner.calls[0][0] == "run"
    assert _spend_file(tmp_path)["presenter_max_minor"] == 156, (
        "the second video may use only what is left of the owner's one figure"
    )
    state = shared.test_budget()
    assert state is not None
    assert (state["presenter_spent_minor"], state["presenter_left_minor"]) == (84, 156)


def test_a_test_video_stops_when_the_person_has_nothing_left(tmp_path: Path) -> None:
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=120)
    shared.register_test_run("job_first_video")
    _presenter_cost("job_first_video", 120, "entry_all_of_it")

    result, runner = _run(tmp_path, [], test_run=True)

    assert result.status == "need_cap"
    assert "used all of the $1.20" in result.message
    assert runner.calls == [], "a second person was started with nothing left for them"


def test_only_the_persons_own_jobs_count_against_their_figure(tmp_path: Path) -> None:
    """Voice and pictures come out of the whole amount, never out of the person's part."""
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=120)
    shared.register_test_run("job_first_video")
    shared.reserve(
        entry_key="entry_voice",
        job_id="job_first_video",
        provider_id="elevenlabs",
        amount_minor=50,
        daily_cap_minor=400,
    )

    state = shared.test_budget()
    assert state is not None
    assert state["spent_minor"] == 50
    assert (state["presenter_spent_minor"], state["presenter_left_minor"]) == (0, 120)
    _, runner = _run(tmp_path, [], test_run=True)
    assert runner.calls and _spend_file(tmp_path)["presenter_max_minor"] == 120


def test_a_new_amount_measures_the_persons_part_from_that_moment(tmp_path: Path) -> None:
    """A fresh yes is "this much more" for the person too, not a second budget."""
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=120)
    shared.register_test_run("job_first_video")
    _presenter_cost("job_first_video", 120, "entry_all_of_it")

    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=150)

    state = shared.test_budget()
    assert state is not None
    assert (state["presenter_spent_minor"], state["presenter_left_minor"]) == (0, 150)


def test_a_few_cents_left_never_starts_a_video_with_a_person(tmp_path: Path) -> None:
    """Presenter's point: more than nothing is not more than enough.

    With $1.20 approved, a first 60-second video leaves $0.15 to $0.36. That is
    more than zero, so the run would start, pay for its script and its voice,
    and only then be refused at the person. The shortest appearance there is
    costs about $0.75, so below that nothing starts.
    """
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=120)
    shared.register_test_run("job_first_video")
    _presenter_cost("job_first_video", 84, "entry_first_lips")  # $0.36 left

    result, runner = _run(tmp_path, [], test_run=True)

    assert result.status == "need_cap"
    assert "$0.36 is too little" in result.message
    assert "script and the voice" in result.message
    assert runner.calls == [], "the script and the voice would have been paid for"


def test_enough_for_the_shortest_appearance_still_starts(tmp_path: Path) -> None:
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", presenter_minor=160)
    shared.register_test_run("job_first_video")
    _presenter_cost("job_first_video", 85, "entry_first_lips")  # exactly $0.75 left

    _, runner = _run(tmp_path, [], test_run=True)

    assert runner.calls and runner.calls[0][0] == "run"
    assert _spend_file(tmp_path)["presenter_max_minor"] == 75


def test_a_typed_share_too_small_to_finish_is_refused_at_the_keyboard(tmp_path: Path) -> None:
    result, runner = _run(tmp_path, ["yes", "$3.00", "$0.50"])

    assert result.status == "need_cap"
    assert "too little for even the shortest appearance" in result.message
    assert runner.calls == []
