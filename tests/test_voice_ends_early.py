"""A video whose voice ends too early is stopped, with or without music."""

import json
from pathlib import Path

import pytest

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.adapters.builtins.render_adapters import EditQCChecker, FFMpegTechnicalQC
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import QCRequest, TimelineBuildingRequest
from vp.db.models import Job
from vp.domain.timeline import AudioClip, CaptionClip, CaptionWord, Timeline, Track, VideoClip
from vp.failures import PipelineFailure
from vp.media.ffmpeg import run_ffmpeg
from vp.media.renderer import build_render_plan, execute_plan
from vp.media.voice_check import CALM_END_S, calm_end_s, voice_to_the_end
from vp.pipeline import effective_timeline_duration
from vp.storage import ArtifactStore, FilesystemObjectStore

LENGTH_S = 8.0


@pytest.fixture(scope="module")
def media(tmp_path_factory) -> dict[str, Path]:
    folder = tmp_path_factory.mktemp("media")
    sources = {
        # Uneven noise in syllables: like a voice, no two moments are the same.
        "voice.wav": f"anoisesrc=d={LENGTH_S}:c=pink:a=0.6:seed=7:r=48000,"
        "bandpass=f=500:w=600,volume=43dB,tremolo=f=4:d=0.8",
        "music.wav": f"sine=f=220:d={LENGTH_S}:r=48000,volume=6dB,tremolo=f=2:d=0.5",
        "picture.mp4": f"testsrc2=s=320x180:r=30:d={LENGTH_S + 2}",
    }
    for name, source in sources.items():
        run_ffmpeg(["-f", "lavfi", "-i", source, str(folder / name)], timeout_s=60)
    return {name.split(".")[0]: folder / name for name in sources}


@pytest.fixture
def bench(session, tmp_path):
    session.add(Job(id="j", tenant_id="t", format="long_form"))
    session.flush()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
    ctx = AdapterRunContext(stage_ctx=StageContext("t", "j", "qc", store, {}), stage_run_id="run")

    def put(data: bytes, media_type: str) -> ArtifactRef:
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media_type)
        return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

    return ctx, put, tmp_path


def _checks(bench, media, *, music=False, planned_end_s=LENGTH_S, heard_s=LENGTH_S, words_s=None,
            checks=(), voice="voice", with_voice=True, film_s=LENGTH_S):  # fmt: skip
    """Render an edit and judge it as the pipeline does.

    `planned_end_s` is where the edit cuts the voice; `heard_s` breaks only the
    rendered file, as a fault in the renderer would.
    """
    ctx, put, folder = bench
    refs = {
        "voice": put(media[voice].read_bytes(), "audio/wav"),
        "music": put(media["music"].read_bytes(), "audio/wav"),
        "picture": put(media["picture"].read_bytes(), "video/mp4"),
    }

    def edit(voice_end_s: float) -> Timeline:
        sounds = []
        if with_voice:
            sounds.append(
                AudioClip(clip_id="aud_narration", track_id="A1", artifact=refs["voice"],
                          source_in_s=0, source_out_s=voice_end_s, timeline_start_s=0)
            )  # fmt: skip
        if music:
            sounds.append(
                AudioClip(clip_id="aud_music", track_id="A2", artifact=refs["music"], kind="music",
                          source_in_s=0, source_out_s=LENGTH_S, timeline_start_s=0, gain_db=-8,
                          duck_under_speech=True)
            )  # fmt: skip
        words = ()
        if words_s:
            word = CaptionWord(word="end", start_s=words_s - 0.5, end_s=words_s)
            words = (
                CaptionClip(clip_id="c", track_id="C1", language="en", text="end", words=(word,),
                            timeline_start_s=words_s - 0.5, timeline_end_s=words_s),
            )  # fmt: skip
        return Timeline(
            timeline_id="tl", job_id="j", tenant_id="t", width=320, height=180,
            aspect_ratio="16:9", duration_s=film_s,
            tracks=tuple(
                Track(track_id=t, kind=k)
                for t, k in (("V1", "video"), ("A1", "audio"), ("A2", "music"), ("C1", "caption"))
            ),
            video_clips=(
                VideoClip(clip_id="v", track_id="V1", artifact=refs["picture"], source_in_s=0,
                          source_out_s=film_s, timeline_start_s=0),
            ),
            audio_clips=tuple(sounds), caption_clips=words,
        )  # fmt: skip

    out = folder / "out.mp4"
    paths = {refs[name].artifact_id: media[voice if name == "voice" else name] for name in refs}
    shown = edit(min(planned_end_s, heard_s)).model_copy(update={"caption_clips": ()})
    execute_plan(build_render_plan(shown, paths, out, preset="proxy"))
    plan = edit(planned_end_s).model_dump_json().encode()
    result = FFMpegTechnicalQC(ctx).execute(
        QCRequest(
            capability=Capability.TECHNICAL_QC, tenant_id="t", job_id="j",
            subject_ref=put(out.read_bytes(), "video/mp4"),
            timeline_ref=put(plan, "application/json"), checks=checks,
        )
    )  # fmt: skip
    return result["overall"], {c["check"]: c for c in result["checks"]}


@pytest.mark.parametrize("music", [False, True])
def test_a_voice_heard_to_its_end_passes(bench, media, music):
    _, checks = _checks(bench, media, music=music, words_s=7.9)
    assert checks["voice_to_the_end"]["passed"], checks["voice_to_the_end"]
    assert checks["stream_duration_match"]["passed"]


@pytest.mark.parametrize("music", [False, True])
@pytest.mark.parametrize("end_s", [1.0, 6.5, 7.5])
def test_an_edit_that_cuts_the_voice_is_stopped(bench, media, music, end_s):
    overall, checks = _checks(bench, media, music=music, planned_end_s=end_s)
    assert overall == "fail"
    assert not checks["voice_to_the_end"]["passed"]
    assert "uses the voice only until" in checks["voice_to_the_end"]["message"]


@pytest.mark.parametrize("music", [False, True])
@pytest.mark.parametrize("heard_s", [1.0, 5.0, 7.0, 7.4])
def test_a_voice_lost_while_rendering_is_stopped(bench, media, music, heard_s):
    overall, checks = _checks(bench, media, music=music, heard_s=heard_s)
    assert overall == "fail"
    assert "not in the finished" in checks["voice_to_the_end"]["message"]


def test_the_old_checks_did_not_see_it_under_music(bench, media):
    """Why the new check is needed: the sound track is as long as the video."""
    _, checks = _checks(bench, media, music=True, planned_end_s=1.0)
    assert checks["stream_duration_match"]["passed"]
    assert checks["no_long_silence"]["passed"]


def test_the_sound_length_is_judged_without_being_asked(bench, media):
    _, checks = _checks(bench, media, planned_end_s=1.0, checks=())
    assert not checks["stream_duration_match"]["passed"]


def test_music_after_a_short_voice_is_stopped(bench, media, tmp_path):
    short = tmp_path / "short.wav"
    run_ffmpeg(["-i", str(media["voice"]), "-t", "4", str(short)], timeout_s=60)
    _, checks = _checks(
        bench, {**media, "short": short}, voice="short", music=True, planned_end_s=4.0
    )
    assert "may follow" in checks["voice_to_the_end"]["message"]
    assert not checks["voice_to_the_end"]["passed"]


def test_captions_without_a_voice_are_stopped(bench, media):
    _, checks = _checks(bench, media, music=True, with_voice=False, words_s=7.9)
    assert not checks["voice_to_the_end"]["passed"]


def test_an_unreadable_recording_is_stopped(bench, media, tmp_path):
    _, put, _ = bench
    _checks(bench, media)
    timeline = Timeline(
        timeline_id="tl", job_id="j", tenant_id="t", width=320, height=180, aspect_ratio="16:9",
        duration_s=LENGTH_S, tracks=(Track(track_id="A1", kind="audio"),), video_clips=(),
        audio_clips=(
            AudioClip(clip_id="aud_narration", track_id="A1", artifact=put(b"broken", "audio/wav"),
                      source_in_s=0, source_out_s=LENGTH_S, timeline_start_s=0),
        ),
    )  # fmt: skip
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"broken")
    recordings = {timeline.audio_clips[0].artifact.artifact_id: broken}
    result = voice_to_the_end(tmp_path / "out.mp4", LENGTH_S, timeline, recordings)
    assert result == (False, "the voice recording cannot be read")


def test_words_after_the_end_of_the_recording_are_stopped(bench, media, tmp_path):
    broken = tmp_path / "broken.wav"
    cut = "volume=0:enable='gte(t,6)'"
    run_ffmpeg(["-i", str(media["voice"]), "-af", cut, str(broken)], timeout_s=60)
    _, checks = _checks(bench, {**media, "broken": broken}, voice="broken", music=True, words_s=7.9)
    assert not checks["voice_to_the_end"]["passed"]


@pytest.mark.parametrize("length", [None, 0])
def test_the_compiler_never_guesses_the_length_of_the_voice(bench, length):
    ctx, put, _ = bench
    plan = {
        "scenes": [
            {
                "scene_id": "1",
                "script_segment_ids": ["seg"],
                "source_policy": {"primary": "stock"},
                "target_duration_s": 3,
                "timeline_start_s": 0,
            }
        ]
    }
    stock = put(b"stock", "video/mp4")
    with pytest.raises(PipelineFailure, match="length of the narration is missing"):
        EditPlanCompiler(ctx).execute(
            TimelineBuildingRequest(
                tenant_id="t", job_id="j", style_profile_hash="h",
                edit_plan_ref=put(json.dumps(plan).encode(), "application/json"),
                params={
                    "assets": {
                        "stock": stock.model_dump(mode="json"),
                        "narration": put(b"voice", "audio/wav").model_dump(mode="json"),
                    },
                    "media_meta": {stock.artifact_id: {"duration_s": 3}},
                    "timeline_id": "tl", "job_id": "j", "tenant_id": "t", "total_duration_s": 3,
                    "narration_duration_s": length,
                },
            )
        )  # fmt: skip


# --- the film closes a moment after the last word ---------------------------------


def test_the_calm_end_counts_from_the_last_sound(media, tmp_path):
    padded, silent = tmp_path / "padded.wav", tmp_path / "silent.wav"
    run_ffmpeg(["-i", str(media["voice"]), "-af", "apad=pad_dur=2", str(padded)])
    run_ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "2", str(silent)])
    voice_s = calm_end_s(media["voice"].read_bytes())
    # The silence at the end of a recording is not another pause on top.
    assert calm_end_s(padded.read_bytes()) == pytest.approx(voice_s, abs=0.1)
    assert voice_s == pytest.approx(LENGTH_S + CALM_END_S, abs=0.15)
    assert calm_end_s(silent.read_bytes()) == 0.0 and calm_end_s(b"not a sound") == 0.0


def test_a_calm_end_passes_and_the_sound_is_as_long_as_the_picture(bench, media):
    # The voice stops 0.7 s before the picture. Too long a pause is still stopped.
    _, calm = _checks(bench, media, planned_end_s=LENGTH_S, film_s=LENGTH_S + CALM_END_S)
    assert calm["voice_to_the_end"]["passed"], calm["voice_to_the_end"]
    assert calm["stream_duration_match"]["passed"], calm["stream_duration_match"]
    assert "diff 0.0" in calm["stream_duration_match"]["message"]
    assert calm["no_long_silence"]["passed"]
    _, late = _checks(bench, media, planned_end_s=LENGTH_S, film_s=LENGTH_S + 1.4)
    assert not late["voice_to_the_end"]["passed"]


def test_the_pause_never_shortens_a_film_nor_passes_a_limit():
    def length(target_s, voice_s, calm_s):
        return effective_timeline_duration(target_s, voice_s, voice_s, 0.15, calm_s, (60, 1200))

    assert length(60, 57.0, 57.7) == 57.7
    assert length(60, 59.8, 60.5) == 60  # a Short at its limit gets the part that fits
    assert length(60, 60.0, 60.7) == 60
    assert length(60, 63.0, 63.7) == 63.7  # already longer than a Short: not the pause's doing
    assert length(1200, 1199.9, 1200.6) == 1200
    assert length(1200, 1210.0, 1210.7) == 1210.7
    assert length(45, 30.0, 30.7) == 45  # a voice that is far too short is still found
    assert length(60, 57.0, 0.0) == 57.0  # nothing known about the sound: as before
    assert length(60, 57.0, 56.2) == 57.0  # a recording with a long silence at its end


@pytest.mark.parametrize("calm_s", [0.0, 61.300333])
def test_the_film_is_never_a_part_of_a_thousandth_shorter_than_the_last_word(calm_s):
    """A rehearsal stopped after the voice: the last word ended at 60.600333, the film at 60.6."""
    voice_s = 60.600333
    film_s = effective_timeline_duration(60, voice_s, voice_s, 0.15, calm_s, (60, 1200))
    assert round(film_s, 3) == film_s >= voice_s
    assert film_s - max(voice_s, calm_s) <= 0.001
    assert effective_timeline_duration(45, 42.966001, 42.966001, 0.15) == 42.967
    for exact in (38.4, 47.0, 58.02):
        assert effective_timeline_duration(exact, exact, exact, 0.15) == exact
    # A Short held at its limit does not pass it either.
    assert effective_timeline_duration(60, 59.999667, 59.999667, 0.15, 60.7, (60, 1200)) == 60


@pytest.mark.parametrize(
    ("way", "voice_s", "calm_s", "limits_s", "film_s"),
    [
        ("normal", 60.600333, 61.300333, (60, 1200), 61.301),
        ("presenter made before the edit", 60.600333, 0.0, (60, 1200), 60.601),
        ("longest length just above the voice", 60.600333, 61.300333, (61, 1200), 61.0),
        ("Short near its limit", 59.600333, 60.300333, (60, 1200), 60.0),
        ("Short a hair below its limit", 59.999667, 60.7, (60, 1200), 60.0),
    ],
)
def test_the_last_caption_fits_the_film_in_every_way(
    bench, media, way, voice_s, calm_s, limits_s, film_s
):
    """The real edit check, which stopped the rehearsal, on a film of the length we choose."""
    length_s = effective_timeline_duration(60, voice_s, voice_s, 0.15, calm_s, limits_s)
    assert length_s == film_s
    ctx, put, _ = bench
    picture = put(media["picture"].read_bytes(), "video/mp4")
    word = CaptionWord(word="end", start_s=voice_s - 0.5, end_s=voice_s)
    timeline = Timeline(
        timeline_id="tl", job_id="j", tenant_id="t", width=320, height=180, aspect_ratio="16:9",
        duration_s=round(length_s, 3),  # as the compiler writes it
        tracks=(Track(track_id="V1", kind="video"), Track(track_id="C1", kind="caption")),
        video_clips=(
            VideoClip(clip_id="v", track_id="V1", artifact=picture, source_in_s=0,
                      source_out_s=round(length_s, 3), timeline_start_s=0),
        ),
        caption_clips=(
            CaptionClip(clip_id="cap_33", track_id="C1", language="en", text="end", words=(word,),
                        timeline_start_s=voice_s - 0.5, timeline_end_s=voice_s),
        ),
    )  # fmt: skip
    result = EditQCChecker(ctx).execute(
        QCRequest(
            capability=Capability.EDIT_QC, tenant_id="t", job_id="j",
            subject_ref=put(timeline.model_dump_json().encode(), "application/json"), checks=(),
        )
    )  # fmt: skip
    (caption,) = [c for c in result["checks"] if c["check"] == "caption_safe:cap_33"]
    assert caption["passed"], caption
