"""The listener: skipped and added words are faults, small differences only doubts."""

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

from vp.failures import PipelineFailure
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
        faults = _judge(text, _say(words[:start] + words[start + size :]), language).faults
        assert any("skips" in fault for fault in faults), (start, faults)


@pytest.mark.parametrize(("text", "language"), [(ENGLISH, "en"), (URDU, "ur")])
def test_a_repeated_or_invented_passage_is_found(text: str, language: str) -> None:
    words = text.split()
    for start in range(len(words) - 4):
        twice = words[: start + 4] + words[start:]
        assert any("adds" in f for f in _judge(text, _say(twice), language).faults), start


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
        assert any("said twice" in fault for fault in verdict.faults), start


def test_a_long_word_is_no_repeat_when_a_pause_or_missed_words_explain_it() -> None:
    heard, extra = _merged(ENGLISH, 9, 4)
    long_word = heard[13]
    middle = (long_word.start_s, long_word.start_s + extra)
    end = heard[-1].end_s

    def judge(said: list[Heard], pauses: Sequence[tuple[float, float]] | None) -> list[str]:
        return compare(
            ENGLISH, said, language="en", audio_s=end, chars_per_second=16.0, pauses=pauses
        ).faults

    assert judge(heard, ())
    assert judge(heard, (middle,)) == []
    assert judge(heard, None) == []  # nobody measured the pauses
    # Four words were said, but the recogniser did not write them.
    said = _say(ENGLISH.split())
    end = said[-1].end_s
    assert judge(said[:10] + said[14:], ()) == []


def test_one_missing_small_word_is_a_doubt_with_its_place() -> None:
    words = ENGLISH.split()
    place = words.index("not")
    verdict = _judge(ENGLISH, _say(words[:place] + words[place + 1 :]))
    assert verdict.faults == []
    (doubt,) = verdict.doubts
    assert "not" in doubt["written"].split()
    assert doubt["start_s"] == pytest.approx(_say(words)[place].start_s, abs=0.5)


def test_words_that_were_said_but_not_recognised_are_not_called_skipped() -> None:
    said = _say(ENGLISH.split())
    verdict = _judge(ENGLISH, said[:10] + said[15:])  # their time is still there
    assert verdict.faults == []
    assert verdict.doubts


def test_what_a_recogniser_adds_without_being_sure_is_not_called_added() -> None:
    said = _say(ENGLISH.split())
    end = said[-1].end_s
    guess = [
        Heard(w, end, end + 1, 0.1) for w in ["Thank", "you", "for", "watching", "this", "video"]
    ]
    assert _judge(ENGLISH, said + guess).faults == []


@pytest.mark.parametrize(
    ("written", "heard", "language"),
    [
        ("Prices rose by $1.2 billion on 14 August 1947.", None, "en"),
        ("It rose by 25% to Rs. 313 crore.", "It rose by 25 % to Rs. 313 crore", "en"),
        ("کیلئے یہ کہانی اہم ہے۔", "کے لیے يه كہانی اھم ہے", "ur"),  # other forms and spaces
        ("قیمت 25٪ بڑھی۔", "قیمت 25 فیصد بڑھی", "ur"),
    ],
)
def test_the_spelling_of_the_recogniser_is_no_fault(
    written: str, heard: str | None, language: str
) -> None:
    sent = " ".join(token.spoken for token in prepare(written, language))
    verdict = _judge(sent, _say((heard or written).split()), language)
    assert (verdict.faults, verdict.doubts) == ([], [])


def test_silence_and_another_text_are_faults() -> None:
    assert _judge(ENGLISH, []).faults == ["no words can be heard in it"]
    other = "Yesterday the cook bought fresh fish, bread, olives and lemon at the harbour market"
    assert any("can be understood" in f for f in _judge(ENGLISH, _say(other.split() * 2)).faults)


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


def test_a_part_with_added_words_is_spoken_once_more(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    ear = _with_ear(studio, monkeypatch, [SAID_FIRST, ADDED, SECOND])
    studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND, SECOND]
    saved = json.loads(studio.files[1])
    assert [r["part"] for r in saved["retakes"]] == [2]
    assert "adds" in saved["retakes"][0]["problems"][0]
    assert saved["listened"] == {"done": True, "share": 1.0, "doubts": []}
    assert ear.closed == 1


def test_a_part_that_stays_wrong_stops_the_run_and_is_never_spoken_a_third_time(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(2):  # also when the job is resumed
        ear = _with_ear(studio, monkeypatch, [SAID_FIRST, ADDED, ADDED])
        with pytest.raises(PipelineFailure, match="part 2 of 2 is faulty again, after one retake"):
            studio.speak(FIRST, SECOND)
        assert ear.closed == 1
    assert studio.sent == [SAID_FIRST, SECOND, SECOND]


def test_a_doubt_is_saved_with_its_time_in_the_whole_narration(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_ear(studio, monkeypatch, [SAID_FIRST, SECOND.replace("reasons", "seasoning")])
    studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND]
    saved = json.loads(studio.files[1])
    doubts = saved["listened"]["doubts"]
    assert all(d["start_s"] >= saved["parts"][1]["start_s"] for d in doubts)


def test_a_listener_that_fails_never_costs_a_new_recording(
    studio: _Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_ear(studio, monkeypatch, [ListenerError("it stopped")])
    studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND]
    listened = json.loads(studio.files[1])["listened"]
    assert listened == {"done": False, "why": "the listener failed: it stopped"}


def test_without_a_listener_the_file_says_that_nobody_listened(studio: _Studio) -> None:
    studio.speak(FIRST, SECOND)
    listened = json.loads(studio.files[1])["listened"]
    assert listened == {"done": False, "why": "the listener is not installed"}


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
