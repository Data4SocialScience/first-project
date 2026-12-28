"""The six voice faults found on 26 December 2026, each with the case that showed it."""

from __future__ import annotations

import base64
import io
import json
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from tests.test_r5_06_real_settlement import _setup_ledger_env
from tests.test_r13_b2_narration_duration import _make_pipeline_with_mocks

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import VoiceRequest
from vp.failures import PipelineFailure
from vp.ledger.estimate import ELEVENLABS_RATE_PER_CHAR, estimate_run_cost
from vp.profiles.stack_profile import load_stack_profile, validate_profile
from vp.profiles.targets import ResolvedTargets, load_targets_document, resolve_targets
from vp.providers import elevenlabs as el

ROOT = Path(__file__).resolve().parents[1]
RATE = 24000


def _wav(seconds: float) -> bytes:
    """A steady tone: silence would rightly be refused as a faulty recording."""
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        wave_form = (b"\x40\x1f" * 60 + b"\xc0\xe0" * 60) * (round(seconds * RATE) // 120 + 1)
        handle.writeframes(wave_form[: 2 * round(seconds * RATE)])
    return out.getvalue()


def _alignment(words: list[tuple[str, float, float]]) -> dict[str, Any]:
    """Character times as the provider sends them: every letter of a word shares its span."""
    chars: list[str] = []
    starts: list[float] = []
    ends: list[float] = []
    for index, (word, start, end) in enumerate(words):
        if index:
            chars.append(" ")
            starts.append(start)
            ends.append(start)
        step = (end - start) / len(word)
        for place, char in enumerate(word):
            chars.append(char)
            starts.append(start + place * step)
            ends.append(end if place == len(word) - 1 else start + (place + 1) * step)
    return {
        "characters": chars,
        "character_start_times_seconds": starts,
        "character_end_times_seconds": ends,
    }


class _Voice:
    """Runs the adapter against canned replies and records every request."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, text: str, replies: list[dict[str, Any]]):
        monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")
        self.sent: list[dict[str, Any]] = []
        self.files: list[bytes] = []
        outer = self

        class _Client:
            def __init__(self, *args: Any, **kwargs: Any) -> None: ...

            def request(self, method: str, url: str, **kwargs: Any) -> Any:
                reply = replies[len(outer.sent)]
                outer.sent.append({"url": url, **kwargs})
                return SimpleNamespace(
                    status=200, provider_request_id=f"r{len(outer.sent)}", json=lambda: reply
                )

        def write_artifact(data: bytes, **kwargs: Any) -> ArtifactRef:
            self.files.append(data)
            return _ref(f"out{len(self.files)}")

        monkeypatch.setattr(el, "ProviderHTTPClient", _Client)
        self.ctx = SimpleNamespace(
            extra={},
            job_id="job",
            tenant_id="t",
            stage_ctx=SimpleNamespace(run_id="job"),
            read_bytes=lambda _id: json.dumps({"text": text}).encode("utf-8"),
            write_artifact=write_artifact,
        )

    def speak(self, **request: Any) -> dict[str, Any]:
        return el.ElevenLabsVoice(self.ctx).execute(  # type: ignore[arg-type]
            VoiceRequest(
                tenant_id="t", job_id="job", text_ref=_ref("script"), language="ur", **request
            )
        )


def _ref(name: str) -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id="t",
        object_key=f"t/{name}",
        sha256=(name * 64)[:64],
        media_type="application/json",
        schema_version="1",
        size_bytes=1,
        synthetic=True,
    )


def _reply(seconds: float, words: list[tuple[str, float, float]]) -> dict[str, Any]:
    return {
        "audio_base64": base64.b64encode(_wav(seconds)).decode("ascii"),
        "alignment": _alignment(words),
    }


def _assert_usable(words: list[Any], audio_s: float) -> None:
    """The same rule the presenter step applies (lipsync_batch.segment_bounds)."""
    previous = 0.0
    for word in words:
        assert previous <= word.start_s < word.end_s <= audio_s
        previous = word.end_s


# --- 1. speaking speed ---------------------------------------------------------


def test_urdu_speed_is_the_speed_of_real_recordings() -> None:
    """Four real Urdu narrations measured 15.5, 15.9, 15.9 and 16.1 characters a second."""
    resolved = resolve_targets(
        load_targets_document(ROOT / "config" / "targets.yaml"), fmt="long_form"
    )
    assert 15.5 <= resolved.urdu_chars_per_second <= 16.1
    assert ResolvedTargets().urdu_chars_per_second == resolved.urdu_chars_per_second


# --- 2. last words without time ------------------------------------------------


def test_last_words_without_time_get_time_inside_the_audio(monkeypatch) -> None:
    """From a real recording: three words at 76.08 s, audio until 76.88 s."""
    words = [
        ("کےلی", 75.88, 76.08),
        ("ضروری", 76.08, 76.08),
        ("ہے", 76.08, 76.08),
        ("شکری", 76.08, 76.08),
    ]
    voice = _Voice(monkeypatch, "x", [_reply(76.88, words)])
    result = voice.speak()
    timed = result["word_timings"]
    assert [w.word for w in timed] == [w[0] for w in words]
    _assert_usable(timed, 76.88)
    assert (timed[0].start_s, timed[0].end_s) == (75.88, 76.08)
    assert timed[1].end_s - timed[1].start_s > timed[2].end_s - timed[2].start_s


def test_the_repaired_times_are_accepted_by_the_presenter_step(monkeypatch) -> None:
    from vp.adapters.lipsync_batch import segment_bounds

    voice = _Voice(monkeypatch, "x", [_reply(2.0, [("ایک", 0.1, 1.2), ("دو", 1.2, 1.2)])])
    voice.speak()
    with wave.open(io.BytesIO(voice.files[0]), "rb") as handle:
        total = handle.getnframes()
    timings = json.loads(voice.files[1])["word_timings"]
    assert segment_bounds(total, RATE, timings) == [(0, total)]


@pytest.mark.parametrize(
    ("words", "audio_s"),
    [
        # In the middle, with a pause after it.
        ([("a", 0.0, 0.5), ("b", 0.5, 0.5), ("c", 1.0, 1.4)], 1.5),
        # In the middle with no room at all: the word before gives up some of its time.
        ([("abc", 0.0, 0.6), ("d", 0.6, 0.6), ("e", 0.6, 1.0)], 1.0),
        # One word, placed at the very end of the audio.
        ([("a", 1.0, 1.0)], 1.0),
        # The very first word.
        ([("a", 0.0, 0.0), ("b", 0.0, 0.8)], 1.0),
        # At the exact end of the audio.
        ([("abc", 0.0, 1.0), ("d", 1.0, 1.0), ("e", 1.0, 1.0)], 1.0),
        # Slightly past the end of the audio, and overlapping.
        ([("a", 0.0, 0.6), ("b", 0.5, 1.1)], 1.0),
    ],
)
def test_every_word_ends_after_it_starts(words, audio_s) -> None:
    repaired = el.repair_word_times(
        [{"word": w, "start_s": s, "end_s": e} for w, s, e in words], audio_s
    )
    assert [w["word"] for w in repaired] == [w[0] for w in words]
    _assert_usable([SimpleNamespace(**w) for w in repaired], audio_s)


def test_good_word_times_are_not_touched() -> None:
    words = [
        {"word": "a", "start_s": 0.1, "end_s": 0.4},
        {"word": "b", "start_s": 0.42, "end_s": 0.9},
    ]
    assert el.repair_word_times(words, 1.3) == words


def test_audio_that_stops_long_before_its_words_is_refused(monkeypatch) -> None:
    """Cut-off audio must not be hidden by squeezing the words into it."""
    cut_off = _reply(3.0, [("a", 0.0, 2.0), ("b", 2.0, 9.0)])
    voice = _Voice(monkeypatch, "x", [cut_off, cut_off])
    with pytest.raises(PipelineFailure, match=r"audio is 3\.00s"):
        voice.speak()


# --- 3. length from the audio ---------------------------------------------------


def test_the_next_part_starts_where_the_audio_of_the_last_part_ends(monkeypatch) -> None:
    """Neither recording has silence at the join, so a pause of 0.45 s is added there."""
    monkeypatch.setattr(el, "part_limit", lambda chars_per_second: 3)
    voice = _Voice(
        monkeypatch,
        "ab. cd.",
        [_reply(2.5, [("ab.", 0.1, 1.9)]), _reply(1.75, [("cd.", 0.2, 1.5)])],
    )
    result = voice.speak()
    assert result["word_timings"][1].start_s == pytest.approx(3.15)
    assert result["measured_duration_s"] == pytest.approx(4.7)
    with wave.open(io.BytesIO(voice.files[0]), "rb") as handle:
        assert handle.getnframes() / RATE == result["measured_duration_s"]
    saved = json.loads(voice.files[1])
    assert saved["alignment"]["character_start_times_seconds"][3] == pytest.approx(3.15)


def test_parts_that_cannot_be_joined_stop_the_run(monkeypatch) -> None:
    """Two sample rates cannot share one WAV; the length would be that of the first part."""
    monkeypatch.setattr(el, "part_limit", lambda chars_per_second: 3)
    slower = io.BytesIO()
    with wave.open(slower, "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(48000)
        handle.writeframes(b"\x00" * 4 * 48000)
    second = _reply(1.0, [("cd.", 0.2, 0.9)])
    second["audio_base64"] = base64.b64encode(slower.getvalue()).decode("ascii")
    voice = _Voice(monkeypatch, "ab. cd.", [_reply(2.5, [("ab.", 0.1, 1.9)]), second])
    with pytest.raises(PipelineFailure, match="could not be joined"):
        voice.speak()


# --- 4 and 5. the chosen voice, and the "already paid" key ----------------------


def test_the_profile_voice_reaches_the_provider(monkeypatch) -> None:
    voice = _Voice(monkeypatch, "x", [_reply(1.0, [("a", 0.0, 0.9)])])
    voice.speak(voice_id="OtherVoice123", model_id="eleven_v4")
    assert "/text-to-speech/OtherVoice123/" in voice.sent[0]["url"]
    assert voice.sent[0]["json_body"]["model_id"] == "eleven_v4"


def test_the_resolved_profile_keeps_the_voice() -> None:
    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.lipsync_person import PresenterPerson
    from vp.adapters.registry import AdapterRegistry
    from vp.providers import PROVIDER_ADAPTERS

    registry = AdapterRegistry()
    for adapter in (*{**BUILTIN_ADAPTERS, **PROVIDER_ADAPTERS}.values(), PresenterPerson):
        registry.register(adapter.manifest(), adapter)
    doc = load_stack_profile(ROOT / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml")
    voice = doc.bindings["voice"].model_copy(update={"voice_id": "OtherVoice123"})
    doc = doc.model_copy(update={"bindings": {**doc.bindings, "voice": voice}})
    resolved = validate_profile(doc, registry, production=True)
    assert resolved["voice"]["voice_id"] == "OtherVoice123"


def test_the_paid_key_separates_voices_and_models_and_keeps_todays_key() -> None:
    sha = "ab" * 32
    today = el.voice_call_key(sha, 0, el.DEFAULT_OWNER_VOICE_ID, el.DEFAULT_MODEL)
    # Recordings paid before this change are stored under exactly this key.
    assert today == f"el_tts:{sha[:20]}_c0:wav_24000"
    others = {
        el.voice_call_key(sha, 0, "OtherVoice123", el.DEFAULT_MODEL),
        el.voice_call_key(sha, 0, el.DEFAULT_OWNER_VOICE_ID, "eleven_v4"),
        el.voice_call_key(sha, 0, "OtherVoice123", "eleven_v4"),
    }
    assert len(others | {today}) == 4
    # The ledger also matches on a prefix of the key, cut at 65 characters.
    for key in others:
        assert len(key) <= 65
        assert not key.startswith(f"{today}:")


def test_the_pipeline_asks_for_the_voice_of_the_profile(tmp_path: Path) -> None:
    from unittest.mock import MagicMock

    from vp.db.models import Job
    from vp.db.session import session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
    from vp.profiles.style_profile import StyleProfile

    setup = _make_pipeline_with_mocks(
        tmp_path, target_duration_s=150.0, audio_duration_s=90.0, script_char_count=1800
    )
    asked: list[VoiceRequest] = []

    def run(ctx: Any, request: Any, **kwargs: Any) -> Any:
        if isinstance(request, VoiceRequest):
            asked.append(request)
        return setup["mock_run"](ctx, request, **kwargs)

    with session_scope(setup["engine"]) as session:
        job = session.get(Job, setup["job_id"])
        pipeline = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=setup["store"],
            paths=PipelinePaths(work_dir=setup["work"], outputs_dir=setup["work"] / "export"),
        )
        pipeline._run = run
        pipeline.resolved_bindings = {"voice": {"voice_id": "OtherVoice123", "model": "eleven_v4"}}
        pipeline.current_stack_profile = MagicMock(not_used=("avatar",))
        # 90 s for a 150 s target: the length limit stops the run right after the voice.
        with pytest.raises(PipelineFailure, match="outside allowed tolerance"):
            pipeline._run_step5_to_7(
                job=job,
                report=PipelineReport(job_id=job.id),
                tenant_id="tenant_default",
                profile_hashes={"style_profile": "dummy_hash"},
                script_ref=setup["script_ref"],
                shots_ref=setup["shots_ref"],
                language="ur",
                fmt="long_form",
                style=StyleProfile(name="fast_explainer"),
                targets=ResolvedTargets(long_target_duration_s=150),
                brief={"topic": "Oil Market", "target_duration_s": 150.0},
                owner_inserts=[],
                t1=0.0,
            )
    assert [(r.voice_id, r.model_id) for r in asked] == [("OtherVoice123", "eleven_v4")]


def test_a_recording_paid_before_the_change_is_not_paid_again(tmp_path: Path, monkeypatch) -> None:
    """Uses the real paid-call record: the old key, then the new code, then another voice."""
    from vp.db.session import session_scope
    from vp.ledger.service import LedgerService
    from vp.providers import http

    run_id = "run_old_voice"
    engine, approvals = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "fake_key")
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.url.path)
        return httpx.Response(200, json=_reply(1.0, [("a", 0.0, 0.9)]))

    with session_scope(engine) as session:
        ledger = LedgerService(session, ResolvedTargets(), job_id=run_id)
        text = _ref("script")
        # What the code before this change sent and stored.
        http.ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=httpx.MockTransport(handler),
            ledger=ledger,
        ).request(
            "POST",
            "https://api.elevenlabs.io/v1/text-to-speech/EYuRJHRGEiUhUtCLc33A/with-timestamps",
            json_body={"text": "a", "model_id": "eleven_v3"},
            idempotency_key=f"el_tts:{text.sha256[:20]}_c0:wav_24000",
            estimated_minor=1,
            provider_id="elevenlabs",
        )
        assert len(sent) == 1
        http._STORED_CALL_RESULTS.clear()  # as after a restart: only the saved file is left

        ctx = SimpleNamespace(
            extra={"run_id": run_id, "http_transport": httpx.MockTransport(handler)},
            job_id=run_id,
            tenant_id="tenant_default",
            stage_ctx=SimpleNamespace(run_id=run_id),
            read_bytes=lambda _id: b'{"text": "a"}',
            write_artifact=lambda data, **kwargs: _ref("out"),
        )

        def speak(**voice: str) -> None:
            el.ElevenLabsVoice(ctx).execute(  # type: ignore[arg-type]
                VoiceRequest(tenant_id="t", job_id=run_id, text_ref=text, language="ur", **voice)
            )

        speak(voice_id="EYuRJHRGEiUhUtCLc33A", model_id="eleven_v3")
        speak()
        assert len(sent) == 1, "the old recording was paid a second time"

        speak(voice_id="OtherVoice123")
        assert len(sent) == 2 and "OtherVoice123" in sent[1], "the old voice came back"
        speak(voice_id="OtherVoice123")
        speak(voice_id="EYuRJHRGEiUhUtCLc33A")
        assert len(sent) == 2, "a recording was paid a second time"


# --- 6. price --------------------------------------------------------------------


def test_the_voice_estimate_uses_the_real_speed_and_never_rounds_down() -> None:
    """The plan price is unconfirmed, so the higher price stays and nothing rounds down."""
    assert ELEVENLABS_RATE_PER_CHAR == 0.00030
    call = next(
        c
        for c in estimate_run_cost({"voice": {"adapter": "elevenlabs_voice"}}, 60).calls
        if c.capability.startswith("voice")
    )
    assert call.units == "960 characters"
    assert call.rate_card_usd >= 960 * ELEVENLABS_RATE_PER_CHAR


def test_the_reserve_of_a_voice_call_covers_its_cost(monkeypatch) -> None:
    voice = _Voice(monkeypatch, "x" * 350, [_reply(20.0, [("a", 0.0, 19.9)])])
    result = voice.speak()
    # 350 characters cost 10.5 cents.
    assert voice.sent[0]["estimated_minor"] == 11
    assert result["cost"].amount_minor == 11
