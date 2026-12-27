"""Speech in parts: where they are cut, one retake, joining, and never paying twice."""

# ruff: noqa: RUF001 - Urdu text

from __future__ import annotations

import base64
import io
import json
import math
import wave
from array import array
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from tests.test_r5_06_real_settlement import _setup_ledger_env
from tests.test_voice_faults import _alignment, _ref

from vp.contracts.capabilities import VoiceRequest
from vp.failures import PipelineFailure
from vp.providers import elevenlabs as el
from vp.voice import sound
from vp.voice.parts import ends_sentence, part_limit, split_into_parts

RATE = 24000


def _tone(seconds: float, level: float = 0.3) -> array[int]:
    """220 Hz."""
    return array(
        "h",
        (
            round(level * 32767 * math.sin(2 * math.pi * 220 * i / RATE))
            for i in range(round(seconds * RATE))
        ),
    )


def _quiet(seconds: float) -> array[int]:
    return array("h", [0] * round(seconds * RATE))


def _wav(samples: array[int]) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(samples.tobytes())
    return out.getvalue()


# --- where a script is cut ---------------------------------------------------------


def _script(sentences: int, words: int = 12) -> str:
    return " ".join(" ".join(["لفظ"] * words) + "۔" for _ in range(sentences))


@pytest.mark.parametrize("sentences", [1, 7, 13, 14, 26, 40, 97])
def test_parts_keep_every_word_and_end_at_a_sentence(sentences: int) -> None:
    text = _script(sentences)
    limit = part_limit(16.0)
    assert limit / 16.0 <= 40.0
    parts = split_into_parts([("s1", text)], "ur", limit)
    assert " ".join(t.caption for p in parts for t in p.tokens) == text
    assert all(len(p.text) <= limit and p.text.endswith("۔") for p in parts)
    if len(parts) > 1:
        assert min(len(p.text) for p in parts) > limit / 3, "a very short part sounds less steady"
        assert len(parts) <= math.ceil(len(text) / limit) + 1


def test_a_cut_prefers_the_end_of_a_segment() -> None:
    parts = split_into_parts([("a", _script(9)), ("b", _script(9))], "ur", 608)
    assert [set(p.segment_ids) for p in parts] == [{"a"}, {"b"}]


def test_a_very_long_sentence_is_cut_at_a_comma_and_then_between_words() -> None:
    parts = split_into_parts([("a", "aaaa bbbb, cccc dddd eeee ffff.")], "en", 14)
    assert [p.text for p in parts] == ["aaaa bbbb,", "cccc dddd eeee", "ffff."]


@pytest.mark.parametrize(
    ("word", "is_end"),
    [
        *(("ہے۔", True), ("کیوں؟", True), ("done.”", True), ("No!", True), ("Dr.", False)),
        *(("U.S.", False), ("J.", False), ("e.g.", False), ("ہے،", False), ("word", False)),
    ],
)
def test_sentence_ends(word: str, is_end: bool) -> None:
    assert ends_sentence(word) is is_end


# --- faults that can be measured ---------------------------------------------------


def _faults(samples: array[int], characters: int = 160) -> list[str]:
    heard = sound.read(_wav(samples))
    assert heard is not None
    return sound.faults(heard, characters, 16.0)


def test_good_speech_has_no_fault() -> None:
    assert _faults(_tone(5) + _quiet(0.7) + _tone(5)) == []


@pytest.mark.parametrize(
    ("samples", "message"),
    [
        (_quiet(10), "silent"),
        (_tone(4), "for about 10s of text"),
        (_tone(21), "for only 10s of text"),
        (_tone(4) + _quiet(3) + _tone(4), "silence of 3.0s"),
        (array("h", [32767, -32767] * (5 * RATE)), "distorted"),
    ],
)
def test_clear_faults_are_found(samples: array[int], message: str) -> None:
    assert any(message in fault for fault in _faults(samples))


def test_joined_parts_get_one_loudness_and_a_pause() -> None:
    parts = [sound.measure(_tone(1, level), RATE) for level in (0.3, 0.2, 0.3)]
    joined = sound.prepare_joins(parts)
    assert max(p.loudness_db for p in joined) - min(p.loudness_db for p in joined) < 0.5
    assert [round(p.seconds, 3) for p in joined] == [1.45, 1.45, 1.0]
    # A pause that is already there is not made longer.
    calm = [sound.measure(_tone(1) + _quiet(0.5), RATE), sound.measure(_tone(1), RATE)]
    assert sound.prepare_joins(calm)[0].seconds == pytest.approx(1.5)


# --- the paid calls, with the real spend record -------------------------------------

FIRST = "First we look at prices that rose by $1.2 billion."
SECOND = "Then we look at the reasons."


class _Studio:
    """The adapter with the real paid-call record and a provider that can fail."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.run_id = "run_parts"
        self.engine, approvals = _setup_ledger_env(tmp_path, run_id=self.run_id)
        monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
        monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")
        monkeypatch.setattr(el, "part_limit", lambda chars_per_second: 75)
        self.sent: list[str] = []
        self.silent_takes: dict[str, int] = {}
        self.files: list[bytes] = []

    def _handler(self, request: httpx.Request) -> httpx.Response:
        text = json.loads(request.content)["text"]
        self.sent.append(text)
        words, step = text.split(), 0.3
        times = [(word, i * step, (i + 1) * step) for i, word in enumerate(words)]
        faulty = self.sent.count(text) <= self.silent_takes.get(text, 0)
        samples = (_quiet if faulty else _tone)(len(words) * step)
        audio = base64.b64encode(_wav(samples)).decode("ascii")
        return httpx.Response(200, json={"audio_base64": audio, "alignment": _alignment(times)})

    def client(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "http_transport": httpx.MockTransport(self._handler)}

    def speak(self, *sentences: str) -> dict[str, Any]:
        from vp.db.session import session_scope
        from vp.ledger.service import LedgerService
        from vp.profiles.targets import ResolvedTargets
        from vp.providers import http

        http._STORED_CALL_RESULTS.clear()  # as after a restart
        self.files = []
        script = {"segments": [{"segment_id": f"s{i}", "text": t} for i, t in enumerate(sentences)]}

        def write(data: bytes, **kwargs: Any) -> Any:
            self.files.append(data)
            return _ref("out")

        ctx = SimpleNamespace(
            extra=self.client(),
            job_id=self.run_id,
            tenant_id="tenant_default",
            stage_ctx=SimpleNamespace(run_id=self.run_id),
            read_bytes=lambda _id: json.dumps(script).encode("utf-8"),
            write_artifact=write,
        )
        request = VoiceRequest(
            tenant_id="t", job_id=self.run_id, text_ref=_ref("script"), language="en"
        )
        with session_scope(self.engine) as session:
            LedgerService(session, ResolvedTargets(), job_id=self.run_id)
            return el.ElevenLabsVoice(ctx).execute(request)  # type: ignore[arg-type]


@pytest.fixture
def studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Studio:
    return _Studio(tmp_path, monkeypatch)


SAID_FIRST = "First we look at prices that rose by one point two billion dollars."


def test_captions_keep_the_script_while_the_voice_says_the_words(studio: _Studio) -> None:
    result = studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND]
    words = result["word_timings"]
    assert " ".join(w.word for w in words) == f"{FIRST} {SECOND}"
    previous = 0.0
    for word in words:
        assert previous <= word.start_s < word.end_s <= result["measured_duration_s"]
        previous = word.end_s
    # "$1.2" takes the time of "one point two": words 9 to 11 of 0.3 s each.
    number = next(w for w in words if w.word == "$1.2")
    assert (number.start_s, number.end_s) == (pytest.approx(2.4), pytest.approx(3.3))
    saved = json.loads(studio.files[1])
    assert [s["text"] for s in saved["sentences"]] == [FIRST, SECOND]
    assert [s["segment_id"] for s in saved["sentences"]] == ["s0", "s1"]
    assert len(saved["parts"]) == 2
    (pause,) = saved["pauses"]
    assert pause["end_s"] - pause["start_s"] == pytest.approx(0.45, abs=0.02)


def test_one_faulty_part_is_spoken_once_more_and_nothing_else(studio: _Studio) -> None:
    studio.silent_takes[SECOND] = 1
    studio.speak(FIRST, SECOND)
    assert studio.sent == [SAID_FIRST, SECOND, SECOND]
    assert json.loads(studio.files[1])["retakes"] == [{"part": 2, "problems": ["it is silent"]}]
    # After a restart all three recordings are reused.
    studio.speak(FIRST, SECOND)
    assert len(studio.sent) == 3


def test_a_part_is_never_spoken_a_third_time(studio: _Studio) -> None:
    studio.silent_takes[SECOND] = 99
    for _ in range(2):  # also not when the job is resumed
        with pytest.raises(PipelineFailure, match="part 2 of 2 is faulty again, after one retake"):
            studio.speak(FIRST, SECOND)
        assert studio.sent == [SAID_FIRST, SECOND, SECOND]


def test_a_changed_sentence_pays_only_for_its_own_part(studio: _Studio) -> None:
    studio.speak(FIRST, SECOND)
    studio.speak(FIRST, "Then we look at three other reasons.")
    assert studio.sent == [SAID_FIRST, SECOND, "Then we look at three other reasons."]


@pytest.mark.parametrize(
    ("state", "sent_again"),
    [("SETTLED", False), ("SUBMITTED", False), ("RECONCILING", False), ("FAILED", True)],
)
def test_a_whole_script_sent_before_parts_existed_is_not_sent_again(
    studio: _Studio, state: str, sent_again: bool
) -> None:
    """Also when its outcome is unknown. Only a call that was never billed is made new."""
    from vp.db.models import LedgerEntry
    from vp.db.session import session_scope
    from vp.ledger.service import LedgerService
    from vp.profiles.targets import ResolvedTargets

    old_key = el.voice_call_key(
        _ref("script").sha256, 0, el.DEFAULT_OWNER_VOICE_ID, el.DEFAULT_MODEL
    )
    with session_scope(studio.engine) as session:
        entry = LedgerService(session, ResolvedTargets(), job_id=studio.run_id).estimate(
            tenant_id="tenant_default",
            job_id=studio.run_id,
            provider_id="elevenlabs",
            estimated_minor=5,
            currency="USD",
            idempotency_key=old_key,
        )
        session.get(LedgerEntry, entry.id).state = state
    if sent_again:
        studio.speak(FIRST, SECOND)
        assert len(studio.sent) == 2
    else:
        with pytest.raises(PipelineFailure):
            studio.speak(FIRST, SECOND)
        assert studio.sent == []
