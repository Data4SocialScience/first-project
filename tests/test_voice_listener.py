"""The listener names places to check by ear, the surest first, and changes nothing else."""

# ruff: noqa: RUF001 - Urdu text

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from tests.test_voice_parts import FIRST, SAID_FIRST, SECOND, _Studio

from vp.gate_view import format_qc
from vp.voice import listen
from vp.voice.listen import Heard, Listener, ListenerError, Verdict, compare, letters_of
from vp.voice.spoken import prepare

ENGLISH = (
    "Artificial intelligence changes how people work, learn and look for help. In Pakistan it "
    "already answers customers and reads medical pictures. It is not safe without rules, and "
    "experts say that three hundred thousand jobs will change within five years."
)
URDU = (
    "مصنوعی ذہانت لوگوں کے کام کرنے کا طریقہ بدل رہی ہے۔ پاکستان میں یہ گاہکوں کو جواب دیتی ہے "
    "اور ڈاکٹروں کی مدد کرتی ہے۔ ماہرین کے مطابق اصولوں کے بغیر یہ محفوظ نہیں، اور پانچ سال میں "
    "تین لاکھ نوکریاں بدل جائیں گی۔"
)


def _say(words: Sequence[str], sure: float = 0.9) -> list[Heard]:
    """Each word takes the time of its letters at 16 characters a second."""
    out, at = [], 0.0
    for word in words:
        end = at + (len(word) + 1) / 16
        out.append(Heard(word, at, end, sure))
        at = end
    return out


def _sure(verdict: Verdict, what: str) -> bool:
    return any(place["sure"] and place["what"] == what for place in verdict.places)


def _judge(text: str, heard: list[Heard], language: str = "en") -> Verdict:
    return compare(
        text,
        heard,
        language=language,
        audio_s=heard[-1].end_s if heard else 10.0,
        chars_per_second=16.0,
    )


@pytest.mark.parametrize(("text", "language"), [(ENGLISH, "en"), (URDU, "ur")])
def test_a_script_that_is_said_as_written_has_no_remark(text: str, language: str) -> None:
    assert _judge(text, _say(text.split()), language) == Verdict(1.0)


@pytest.mark.parametrize(("text", "language"), [(ENGLISH, "en"), (URDU, "ur")])
@pytest.mark.parametrize("size", [4, 8])
def test_a_skipped_passage_is_found_wherever_it_is(text: str, language: str, size: int) -> None:
    words = text.split()
    for start in range(len(words) - size + 1):
        verdict = _judge(text, _say(words[:start] + words[start + size :]), language)
        assert _sure(verdict, "missing"), (start, verdict)


@pytest.mark.parametrize(("text", "language"), [(ENGLISH, "en"), (URDU, "ur")])
def test_a_repeated_or_invented_passage_is_found(text: str, language: str) -> None:
    words = text.split()
    for start in range(len(words) - 4):
        twice = words[: start + 4] + words[start:]
        assert _sure(_judge(text, _say(twice), language), "extra"), start


def _merged(text: str, start: int, size: int) -> tuple[list[Heard], float]:
    """`size` words are said twice, but Whisper writes them once and stretches the next word."""
    words = text.split()
    extra = sum(len(w) + 1 for w in words[start : start + size]) / 16
    out = [
        w._replace(
            start_s=w.start_s + (extra if i > start + size else 0),
            end_s=w.end_s + (extra if i >= start + size else 0),
        )
        for i, w in enumerate(_say(words))
    ]
    return out, extra


@pytest.mark.parametrize(("text", "language"), [(ENGLISH, "en"), (URDU, "ur")])
def test_a_repeat_that_the_recogniser_writes_once_is_found_by_its_time(
    text: str, language: str
) -> None:
    for start in range(len(text.split()) - 5):
        heard, extra = _merged(text, start, 4)
        end = heard[-1].end_s
        verdict = compare(
            text, heard, language=language, audio_s=end, chars_per_second=16.0, pauses=()
        )
        assert extra > 0.6
        assert _sure(verdict, "twice"), start


def test_a_long_word_is_no_repeat_when_a_pause_or_missed_words_explain_it() -> None:
    heard, extra = _merged(ENGLISH, 9, 4)
    long_word = heard[13]
    middle = (long_word.start_s, long_word.start_s + extra)
    end = heard[-1].end_s

    def judge(said: list[Heard], pauses: Sequence[tuple[float, float]] | None) -> bool:
        verdict = compare(
            ENGLISH, said, language="en", audio_s=end, chars_per_second=16.0, pauses=pauses
        )
        return any(place["what"] == "twice" for place in verdict.places)

    assert judge(heard, ())
    assert not judge(heard, (middle,))
    assert not judge(heard, None)  # nobody measured the pauses
    # Four words were said, but the recogniser did not write them.
    said = _say(ENGLISH.split())
    end = said[-1].end_s
    assert not judge(said[:10] + said[14:], ())


def test_one_missing_small_word_is_a_less_sure_place() -> None:
    words = ENGLISH.split()
    place = words.index("not")
    verdict = _judge(ENGLISH, _say(words[:place] + words[place + 1 :]))
    (found,) = verdict.places
    assert (found["what"], found["sure"]) == ("missing", False)
    assert "not" in found["written"].split()
    assert found["start_s"] == pytest.approx(_say(words)[place].start_s, abs=0.5)


def test_words_that_were_said_but_not_recognised_are_not_surely_missing() -> None:
    said = _say(ENGLISH.split())
    verdict = _judge(ENGLISH, said[:10] + said[15:])  # their time is still there
    assert verdict.places
    assert not any(place["sure"] for place in verdict.places)


def test_what_a_recogniser_adds_without_being_sure_is_no_sure_place() -> None:
    said = _say(ENGLISH.split())
    end = said[-1].end_s
    guess = [
        Heard(w, end, end + 1, 0.1) for w in ["Thank", "you", "for", "watching", "this", "video"]
    ]
    assert not any(place["sure"] for place in _judge(ENGLISH, said + guess).places)


@pytest.mark.parametrize(
    ("written", "heard", "language"),
    [
        ("Prices rose by $1.2 billion on 14 August 1947.", None, "en"),
        ("It rose by 25% to Rs. 313 crore.", "It rose by 25 % to Rs. 313 crore", "en"),
        ("کیلئے یہ کہانی اہم ہے۔", "کے لیے يه كہانی اھم ہے", "ur"),  # other forms and spaces
        ("قیمت 25٪ بڑھی۔", "قیمت 25 فیصد بڑھی", "ur"),
        # Names and words that real recordings were heard with, all said well.
        ("آج کا مطالعہ حوثی حملوں پر ہے۔", "آج کا متعلیہ حسی عملوں پر ہے", "ur"),
        ("آبنائے ہرمز کی قیمتوں کا ذکر ہے۔", "آبناء حرمز کی تیموتوں کا ذکر ہے", "ur"),
        ("قیمت دو پوائنٹ آٹھ فیصد بڑھی۔", "قیمت 2.8 فیصد بڑھی", "ur"),
        ("اس کے ساتھ ساتھ قیمت بڑھی۔", "اس کے ساتھ قیمت بڑھی", "ur"),
    ],
)
def test_the_spelling_of_the_recogniser_is_no_place(
    written: str, heard: str | None, language: str
) -> None:
    sent = " ".join(token.spoken for token in prepare(written, language))
    verdict = _judge(sent, _say((heard or written).split()), language)
    assert verdict.places == []


def test_silence_and_another_text_are_sure_places() -> None:
    assert _sure(_judge(ENGLISH, []), "unclear")
    other = "Yesterday the cook bought fresh fish, bread, olives and lemon at the harbour market"
    assert _sure(_judge(ENGLISH, _say(other.split() * 2)), "unclear")


def test_letters_keep_only_what_can_be_heard() -> None:
    assert letters_of("Café-Bar,") == "cafebar"
    assert letters_of("آؤ۔") == letters_of("او")
    assert letters_of("۲۵") == "25"


# --- in the voice step, with the real paid-call record ------------------------------


class _Ear:
    """Hears what was sent, except for the takes it is told to hear differently."""

    def __init__(self, studio: _Studio, answers: list[Any]) -> None:
        self.studio, self.answers, self.closed = studio, answers, 0

    def hear(self, audio: bytes, language: str, audio_s: float) -> list[Heard]:
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        said = _say(answer.split())
        scale = audio_s / said[-1].end_s
        return [Heard(w, start * scale, end * scale, sure) for w, start, end, sure in said]

    def close(self) -> None:
        self.closed += 1


@pytest.fixture
def studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Studio:
    return _Studio(tmp_path, monkeypatch)


def _with_ear(studio: _Studio, monkeypatch: pytest.MonkeyPatch, answers: list[Any]) -> _Ear:
    ear = _Ear(studio, answers)
    monkeypatch.setattr(listen, "find", lambda: ear)
    return ear


ADDED = f"{SECOND} Then we look at the reasons again and again."


def test_wrong_words_are_named_and_the_recording_stays(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The listener never orders a new recording and never stops a video, however sure it is."""
    ear = _with_ear(studio, monkeypatch, [SAID_FIRST, ADDED])
    studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND]
    saved = json.loads(studio.files[1])
    assert saved["retakes"] == []
    assert saved["listened"]["done"] is True
    place = saved["listened"]["places"][0]
    assert (place["what"], place["sure"]) == ("extra", True)
    assert place["start_s"] >= saved["parts"][1]["start_s"], "its time in the whole narration"
    assert ear.closed == 1


def test_the_listener_changes_nothing_but_its_own_notes(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    studio.speak(FIRST, SECOND)
    sound_alone, notes_alone = studio.files[0], json.loads(studio.files[1])
    _with_ear(studio, monkeypatch, [SAID_FIRST, ADDED])
    studio.speak(FIRST, SECOND)
    assert studio.files[0] == sound_alone
    notes = json.loads(studio.files[1])
    assert notes.pop("listened") != notes_alone.pop("listened")
    assert notes == notes_alone


@pytest.mark.parametrize(
    "broken", [ListenerError("it stopped"), OSError("it stopped"), ValueError("it stopped")]
)
def test_a_listener_that_fails_never_stops_or_costs_anything(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch, broken: Exception
) -> None:
    ear = _with_ear(studio, monkeypatch, [SAID_FIRST, broken])
    monkeypatch.setattr(ear, "close", lambda: 1 / 0)
    studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND]
    listened = json.loads(studio.files[1])["listened"]
    assert listened == {"done": False, "why": "the listener failed: it stopped"}


def test_a_broken_installation_never_stops_the_run(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "ready.json").write_text("no json", encoding="utf-8")
    monkeypatch.setenv(listen.FOLDER_VARIABLE, str(tmp_path))
    studio.speak(FIRST, SECOND)
    listened = json.loads(studio.files[1])["listened"]
    assert listened["done"] is False
    assert "the listener failed" in listened["why"]


def test_without_a_listener_the_file_says_that_nobody_listened(studio: _Studio) -> None:
    studio.speak(FIRST, SECOND)
    listened = json.loads(studio.files[1])["listened"]
    assert listened == {"done": False, "why": "the listener is not installed"}


# --- in the owner's report ------------------------------------------------------------


def _place(what: str, start: float, sure: bool = False) -> dict[str, Any]:
    return {
        "what": what,
        "sure": sure,
        "written": "{w}",
        "heard": "h",
        "start_s": start,
        "end_s": start + 1,
    }


def _report(listened: Any) -> list[str]:
    voice = listen.for_report(json.dumps({"listened": listened}).encode())
    return format_qc({"voice": voice} if voice else {})


def test_the_report_has_a_short_list_with_the_surest_places_first() -> None:
    places = [_place("missing", 5.0 + i) for i in range(6)] + [_place("twice", 71.4, True)]
    lines = _report({"done": True, "share": 1.0, "places": listen.surest_first(places)})
    assert len(lines) == 1 + listen.REPORTED_PLACES
    assert "2 more" in lines[0]
    assert lines[1] == "  - 1:11 words may be said twice, near “{w}”"
    assert lines[2] == "  - 0:05 less sure: words may be missing: “{w}”"


def test_the_report_says_when_there_is_nothing_or_nobody_listened() -> None:
    assert "names no place" in _report({"done": True, "share": 1.0, "places": []})[0]
    assert "it stopped" in _report({"done": False, "why": "it stopped"})[0]
    assert _report(None) == []  # a client's own recording has no such notes


@pytest.mark.parametrize(
    "notes", [b"", b"[]", b'{"listened": 3}', b'{"listened": {"done": 1, "places": [{}]}}']
)
def test_unreadable_notes_never_stop_a_film(notes: bytes) -> None:
    assert listen.for_report(notes) == {"listened": False, "why": "its notes could not be read"}


# --- the separate program -----------------------------------------------------------

PROGRAM = """
import json, os, sys
keys = [k for k in os.environ if "KEY" in k]
for line in sys.stdin:
    ask = json.loads(line)
    if ask["language"] == "stop":
        break
    if ask["language"] == "bad":
        print(json.dumps({"error": "no sound"}), flush=True)
        continue
    size = os.path.getsize(ask["path"])
    print(json.dumps({"words": [["\\u0644\\u0641\\u0638", 0, 1, 0.5], [str((size, keys)), 1, 2, 1]]}), flush=True)
"""


def test_the_program_answers_several_times_gets_no_key_and_may_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")
    program = tmp_path / "program.py"
    program.write_text(PROGRAM, encoding="utf-8")
    listener = Listener([sys.executable, str(program)], tmp_path)
    try:
        for audio in (b"123", b"12345"):
            first, second = listener.hear(audio, "ur", 1.0)
            assert first == ("لفظ", 0.0, 1.0, 0.5)
            assert second.word == str((len(audio), []))
        with pytest.raises(ListenerError, match="no sound"):
            listener.hear(b"1", "bad", 1.0)
        with pytest.raises(ListenerError, match="without an answer"):
            listener.hear(b"1", "stop", 1.0)
        assert len(listener.hear(b"1", "ur", 1.0)) == 2, "it starts again"
    finally:
        listener.close()


def test_find_needs_the_finished_mark(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(listen.FOLDER_VARIABLE, str(tmp_path))
    assert listen.find() is None
    (tmp_path / "ready.json").write_text('{"python": "p", "model": "m"}', encoding="utf-8")
    assert listen.find() is not None
    monkeypatch.setenv(listen.FOLDER_VARIABLE, "off")
    assert listen.find() is None


def test_the_real_program_starts_beside_our_own_numbers_module(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`vp/voice/numbers.py` has the name of a module that Python itself needs."""
    (tmp_path / "faster_whisper.py").write_text(
        "import decimal\n"
        "class WhisperModel:\n"
        "    def __init__(self, *args, **kwargs): pass\n"
        "    def transcribe(self, *args, **kwargs): return [], None\n",
        encoding="utf-8",
    )
    (tmp_path / "ready.json").write_text(
        json.dumps({"python": sys.executable, "model": "model"}), encoding="utf-8"
    )
    monkeypatch.setenv("VP_VOICE_LISTENER", str(tmp_path))
    found = listen.find()
    assert found is not None
    answer = subprocess.run(
        found._command,
        input='{"path": "x.wav", "language": "ur"}\n',
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert json.loads(answer.stdout) == {"words": []}, answer.stderr[-500:]
