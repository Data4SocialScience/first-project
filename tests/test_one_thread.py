"""A script answers the question it opens with and does not jump between topics.

The owner read three sample texts on 1 January 2027. Two sounded like a friend and jumped "to and
fro"; the third named farmers, patients and workers at the start and took them in that order. The
replies of the models are made by hand; the tests say nothing about how a real model judges.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.test_a_promised_number import ASKED, OPENING, TOLD, _check, _rows
from tests.test_a_promised_number import PLAN as THREE_WAYS
from tests.test_script_stage_connected import _reply
from tests.test_script_stage_connected import _run as _run_job
from tests.test_scripting_stage import BRIEF, CARDS, GOOD, OPENINGS, PAGES, PLAN, Recorded, honest

from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.ear import written_for_readers
from vp.scripting.examples import FRIEND_TEXTS, MODEL_TEXTS, SPOKEN_PAIRS
from vp.scripting.stage import _sentences, understand, write_script
from vp.scripting.thread import jumps

# ruff: noqa: RUF001

JUMP = {"items": [{"id": "s03", "reason": "Nobody asked about hours"}]}
CLEAN: dict[str, Any] = {"items": []}
SHORTER = [GOOD[0], GOOD[1], GOOD[3], GOOD[4]]


def _write(thread: Any, again: Any = None, **more: Any) -> Any:
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": OPENINGS},
        write={"sentences": GOOD},
        write_again=again if again is not None else {"sentences": SHORTER},
        **{"read_aloud": CLEAN, "repair": CLEAN, "whole": {"sentences": SHORTER}, **more},
    )
    checker = Recorded("beta", pick={"choice": 1}, check=honest, thread=thread)
    script = write_script(BRIEF, PLAN, PAGES, reader=writer, writer=writer, checker=checker)
    return script, writer, checker


def _texts(script: Any) -> list[str]:
    return [s.text for s in script.sentences]


# --- The look at the whole ----------------------------------------------------------------------


def test_a_script_with_one_thread_is_read_once_and_stays() -> None:
    script, writer, checker = _write(CLEAN)
    assert "write_again" not in writer.steps()
    assert checker.steps().count("thread") == 1
    assert _texts(script) == [s["text"] for s in GOOD] and script.for_readers == ()


def test_where_the_viewer_gets_lost_the_script_is_written_once_more_before_the_facts() -> None:
    script, writer, checker = _write([JUMP, CLEAN])
    assert _texts(script) == [s["text"] for s in SHORTER]
    assert script.for_readers == ()
    assert checker.steps()[:3] == ["pick", "thread", "check"]
    asked = next(user for step, _, user in writer.asked if step == "write_again")
    assert "[s03] the thread breaks here: Nobody asked about hours" in asked
    assert "Opening: " in asked and "Cards:" in asked and GOOD[2]["text"] in asked
    # Every fact of the new text is checked like the first one.
    assert {v.text for v in script.verdicts} >= set(_texts(script))


DULL = {"items": [], "dull": [{"id": "s01", "reason": "It could open any video."}]}


def test_where_a_viewer_would_swipe_away_the_script_is_written_once_more() -> None:
    script, writer, checker = _write([DULL, DULL])
    assert _texts(script) == [s["text"] for s in SHORTER]
    asked = next(user for step, _, user in writer.asked if step == "write_again")
    assert "[s01] a viewer would leave here: It could open any video." in asked
    assert prompts.STRONGER in asked and prompts.WRITE_AGAIN not in asked
    looks = [system for step, system, _ in checker.asked if step == "thread"]
    assert [prompts.DULL in system for system in looks] == [True, False]
    assert script.for_readers == (), "a matter of taste never stops a video"


@pytest.mark.parametrize("again", ["no JSON", {"sentences": []}])
def test_a_dull_script_goes_on_when_the_second_text_cannot_be_used(again: Any) -> None:
    script, writer, _ = _write(DULL, again)
    assert _texts(script) == [s["text"] for s in GOOD] and script.for_readers == ()
    assert writer.steps().count("write_again") == 1


def test_a_thought_ends_with_a_full_stop_for_the_voice() -> None:
    rows = {
        "sentences": [{"text": "پہلا طریقہ لکھنا ہے؛ آپ بلاگ لکھتے ہیں۔"}, {"text": "**اچھا**؛"}]
    }
    assert [s.text for s in _sentences(rows)] == [
        "پہلا طریقہ لکھنا ہے۔ آپ بلاگ لکھتے ہیں۔",
        "اچھا۔",
    ]


def test_what_still_jumps_waits_for_a_person_and_is_not_written_a_fourth_time() -> None:
    """Once more after the fact check since 2 January 2027; that text was no better, so it goes."""
    script, writer, checker = _write(JUMP)
    assert writer.steps().count("write_again") == 1 and writer.steps().count("whole") == 1
    assert checker.steps().count("thread") == 3
    assert [m.item_id for m in script.for_readers] == ["s03"]
    assert "the thread breaks here" in script.for_readers[0].reason
    assert any(m.startswith("A viewer may get lost") for m in script.messages)


def test_a_sentence_that_the_polish_changed_is_read_again_in_the_whole() -> None:
    new = {"items": [{"id": "s02", "text": "Many tiny holes are in its wall."}]}
    script, writer, checker = _write([CLEAN, JUMP], read_aloud=new)
    assert "write_again" not in writer.steps()
    assert checker.steps()[-1] == "thread"
    assert [m.item_id for m in script.for_readers] == ["s03"]


@pytest.mark.parametrize("again", ["no JSON", {"sentences": []}])
def test_an_unusable_second_text_leaves_the_first_one_for_a_person(again: Any) -> None:
    script, _, _ = _write(JUMP, again)
    assert _texts(script) == [s["text"] for s in GOOD]
    assert [m.item_id for m in script.for_readers] == ["s03"]


def test_an_unusable_judgement_is_known_as_none_and_a_stop_for_money_still_stops() -> None:
    parts = {"s01": "One.", "s02": "Two."}
    assert jumps(parts, Recorded("beta", thread="not JSON")) is None
    assert jumps(parts, Recorded("beta", thread={"question": "Why?"})) is None
    strange = {"items": [{"id": "s09", "reason": "x"}, {"id": "s01", "reason": " "}, "?"]}
    assert jumps(parts, Recorded("beta", thread=strange)) == []

    def no_money(_user: str) -> Any:
        raise PipelineFailure(FailureType.BUDGET_BLOCKED, "stop", {})

    with pytest.raises(PipelineFailure, match="stop"):
        jumps(parts, Recorded("beta", thread=no_money))


def test_when_nobody_could_judge_the_thread_a_person_is_told() -> None:
    script, _, checker = _write("I would rather chat")
    assert _texts(script) == [s["text"] for s in GOOD], "it costs no script"
    assert checker.steps().count("thread") == 2, "the end is looked at instead"
    assert [m.item_id for m in script.for_readers] == ["title"]
    assert "whether a viewer can follow the text" in script.for_readers[0].reason
    # The second look counts when only the first one failed.
    assert _write(["no JSON", CLEAN])[0].for_readers == ()


def test_the_viewer_judges_the_title_as_well() -> None:
    lost = {"items": [{"id": "title", "reason": "It promises prices and none is told"}]}
    script, _, checker = _write(lost)
    assert [m.item_id for m in script.for_readers] == ["title"]
    first = next((system, user) for step, system, user in checker.asked if step == "thread")
    assert f'"title": "{script.title}"' in first[1]
    assert first[0].count("Shape:") == 1, "one shape for the reply"


# --- Together with a promised number ------------------------------------------------------------


def test_a_list_is_a_thread_and_a_second_text_with_fewer_things_is_not_taken() -> None:
    fewer = _rows([TOLD[0], TOLD[1], TOLD[2], TOLD[4]])
    writer = Recorded(
        "alpha",
        cards={"cards": CARDS},
        openings={"openings": [OPENING]},
        write=_rows(TOLD),
        write_again=fewer,
        read_aloud=CLEAN,
    )
    checker = Recorded("beta", check=_check, thread=[JUMP, CLEAN])
    script = write_script(ASKED, THREE_WAYS, PAGES, reader=writer, writer=writer, checker=checker)
    assert [s.point for s in script.sentences] == [0, 1, 2, 3, 0]
    assert script.title.startswith("Three ways")
    looks = [user for step, _, user in checker.asked if step == "thread"]
    assert len(looks) == 2 and all(prompts.THREAD_OF_A_LIST in user for user in looks)


# --- The whole way ------------------------------------------------------------------------------


def test_a_test_video_with_a_jump_waits_before_the_voice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")

    def reply(system: str, user: str) -> dict[str, Any]:
        lost = system.startswith("You watch a video once")
        return JUMP if lost else _reply(system, user)

    _, bundle, _, _ = _run_job(tmp_path, monkeypatch, reply=reply)
    assert [m["item_id"] for m in bundle["for_readers"]] == ["s03"]
    assert "the thread breaks here" in bundle["for_readers"][0]["reason"]


# --- What the writer is told --------------------------------------------------------------------


def test_the_writer_settles_question_and_answer_before_the_sentences() -> None:
    shape = prompts.WRITE.split("Shape: ")[1]
    assert shape.index('"question"') < shape.index('"answer"') < shape.index('"sentences"')
    assert "Give that answer right after the opening, no stronger than the cards" in prompts.WRITE


def test_nothing_teaches_the_writer_to_go_from_place_to_place() -> None:
    assert "from one person and place to the next" not in prompts.MODEL_TEXT
    friend = prompts.how_to_speak("ur", "friend")
    assert "at most one more question" in friend and "Ask what this friend" not in friend
    assert "at most one more question" not in prompts.how_to_speak("ur", "teacher")


# --- The name people say ------------------------------------------------------------------------


def test_nobody_says_the_long_name() -> None:
    marks = written_for_readers({"a": "مصنوعی ذہانت سیکھتی ہے۔"}, language="ur", style="teacher")
    assert "people say اے آئی" in marks[0].reason
    reply = {"questions": ["q"], "subject": "مصنوعی ذہانت"}
    assert understand(BRIEF, Recorded("alpha", understand=reply)).subject == "اے آئی"


def test_our_own_model_texts_say_the_short_name() -> None:
    texts = [line for t in (*MODEL_TEXTS["ur"], *FRIEND_TEXTS["ur"]) for line in t.spoken]
    said = [said for _, said in SPOKEN_PAIRS["ur"]]
    assert "مصنوعی ذہانت" not in json.dumps([*texts, *said], ensure_ascii=False)
    assert "آپ سوچ رہے ہیں کہ اے آئی نوکریاں چھین لے گا؟" in said, "the owner's own sentence"
