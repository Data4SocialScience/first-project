"""The new stage's script in the form the pipeline already reads."""

from __future__ import annotations

import json
from typing import Any

import pytest

from vp.contracts.capabilities import ScriptSegment
from vp.scripting.models import FactCard, FinishedScript, ScriptBrief, Sentence
from vp.scripting.output import SEGMENT_SECONDS, script_payload
from vp.source_gate import spoken_pieces


def _brief(**changes: Any) -> ScriptBrief:
    base: dict[str, Any] = {
        "request": "Why does a clay pot keep water cool?",
        "style": "explainer",
        "language": "en",
        "target_seconds": 60,
        "chars_per_second": 15,
    }
    return ScriptBrief(**{**base, **changes})


def _script(count: int = 12) -> FinishedScript:
    # Ids with a gap: a sentence that was deleted leaves its number unused.
    sentences = [
        Sentence(
            sentence_id=f"s{n:02d}",
            text=f"Sentence number {n} says something about the clay pot in the kitchen.",
            cards=("w1",) if n % 2 else (),
            tone="calm",
            stress=("clay",),
            on_camera=n < 3,
        )
        for n in range(1, count + 2)
        if n != 4
    ]
    card = FactCard(
        card_id="w1", kind="world", fact="Clay is porous.", quote="Clay is porous.", source_id="p1"
    )
    return FinishedScript(
        title="The cool pot",
        screen_text="No fridge needed",
        first_picture="A clay pot",
        sentences=tuple(sentences),
        cards=(card,),
        seconds=55.0,
        messages=("We assumed: families",),
    )


def _segments(payload: dict[str, Any]) -> list[ScriptSegment]:
    saved = json.loads(json.dumps(payload, ensure_ascii=False))
    return [ScriptSegment.model_validate(item) for item in saved["segments"]]


def test_no_sentence_is_lost_changed_or_moved() -> None:
    script = _script()
    segments = _segments(script_payload(script, _brief()))
    assert " ".join(s.text for s in segments) == " ".join(s.text for s in script.sentences)
    lines = [line for s in segments for line in s.spoken_sentences()]
    assert [line.sentence_id for line in lines] == [s.sentence_id for s in script.sentences]
    assert [line.on_camera for line in lines] == [s.on_camera for s in script.sentences]
    assert {line.tone for line in lines} == {"calm"}
    assert len({s.segment_id for s in segments}) == len(segments)


def test_the_fact_check_sees_every_sentence_of_a_segment_once() -> None:
    script = _script()
    seen = [
        piece
        for segment in script_payload(script, _brief())["segments"]
        for piece in spoken_pieces(segment)
    ]
    assert [piece["text"] for piece in seen] == [s.text for s in script.sentences]
    assert all(piece["listed"] for piece in seen)


def test_segments_are_short_enough_for_voice_and_pictures() -> None:
    segments = _segments(script_payload(_script(30), _brief(target_seconds=150)))
    assert len(segments) > 5
    for segment in segments:
        assert segment.target_duration_s is not None
        assert 0 < segment.target_duration_s <= SEGMENT_SECONDS


def test_a_sentence_names_the_page_behind_its_card() -> None:
    first, second = _segments(script_payload(_script(), _brief()))[:2]
    assert first.source_ids == ("p1",)
    assert first.is_opinion is False
    assert second.spoken_sentences()[0].source_ids == ()


@pytest.mark.parametrize(
    ("changes", "last"),
    [
        ({}, "narration"),
        ({"style": "marketing"}, "cta"),
        ({"call_to_action": "Follow us"}, "cta"),
    ],
)
def test_the_opening_and_the_closing_line_are_marked(changes: dict[str, Any], last: str) -> None:
    segments = _segments(script_payload(_script(), _brief(**changes)))
    assert segments[0].kind == "hook"
    assert len(segments[0].spoken_sentences()) == 1
    assert segments[-1].kind == last
    if last == "cta":
        assert len(segments[-1].spoken_sentences()) == 1
    assert {s.kind for s in segments[1:-1]} == {"narration"}


def test_a_single_sentence_is_the_opening() -> None:
    script = _script()
    alone = script.model_copy(update={"sentences": script.sentences[:1]})
    segments = _segments(script_payload(alone, _brief(style="marketing")))
    assert [s.kind for s in segments] == ["hook"]


def test_what_later_stages_need_is_saved_with_the_script() -> None:
    payload = script_payload(_script(), _brief(call_to_action="Call 0300 1234567"))
    assert payload["title"] == "The cool pot"
    assert payload["opening_text"] == "No fridge needed"
    assert payload["first_picture"] == "A clay pot"
    assert payload["call_to_action"] == "Call 0300 1234567"
    assert payload["warnings"] == ["We assumed: families"]
    assert payload["cards"][0]["quote"] == "Clay is porous."


def test_a_card_nobody_has_is_an_error_and_not_a_missing_source() -> None:
    script = _script()
    with pytest.raises(KeyError):
        script_payload(script.model_copy(update={"cards": ()}), _brief())
