"""Bold marks of a writing model (**word**) are never shown, captioned or spoken.

31 December 2026: the opening text of test video 2 stood on the picture as "**...**".
"""

# ruff: noqa: RUF001 - Urdu text

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from test_script_stage_connected import _reply, _run
from test_scripting_stage import GOOD
from test_scripting_stage import _run as _write
from test_voice_parts import SAID_FIRST, SECOND, studio  # noqa: F401  (the real paid-call record)
from vp import pipeline as pipeline_module
from vp.adapters.builtins.edit_adapters import _graphics_clips
from vp.domain.timeline import CaptionWord, Timeline
from vp.media.captions import build_srt, group_caption_words
from vp.pipeline import OfflinePipeline
from vp.providers import elevenlabs as el
from vp.providers.ollama import clean_narration_citations
from vp.writing_marks import without_marks

SEEN = "**اے آئی: مدد یا تبدیلی؟**"
WANTED = "اے آئی: مدد یا تبدیلی؟"


@pytest.mark.parametrize(
    ("written", "wanted"),
    [
        (SEEN, WANTED),
        ("یہ **بہت اہم** بات ہے، اور *نئے* خیال۔", "یہ بہت اہم بات ہے، اور نئے خیال۔"),
        ("**5 لاکھ** لوگ", "5 لاکھ لوگ"),
        ("صرف 5 **3 فیصد**", "صرف 5 3 فیصد"),
        ("__One__ `word` and _two_ <b>more</b> ~~now~~", "One word and two more now"),
        ("## Who pays?", "Who pays?"),
        ("- First\n- Second", "First\nSecond"),
        ("**", ""),
    ],
)
def test_marks_go_and_every_word_stays(written: str, wanted: str) -> None:
    assert without_marks(written) == wanted
    assert without_marks(wanted) == wanted


@pytest.mark.parametrize(
    "text",
    [WANTED, "5 * 3 = 15", "5*3", "2**3", "1_000", "snake_case", "C# is #1", "-5 °C", "a  b ", "–"],
)
def test_a_text_without_marks_is_not_touched(text: str) -> None:
    assert without_marks(text) == text


def test_the_new_way_of_writing_cleans_what_the_models_answer() -> None:
    marked = [{**row, "text": f"**{row['text']}**", "stress": ["**pot**"]} for row in GOOD]
    script, *_ = _write(marked)
    plain, *_ = _write([{**row, "stress": ["pot"]} for row in GOOD])
    assert [(s.text, s.stress) for s in script.sentences] == [
        (s.text, s.stress) for s in plain.sentences
    ]


def test_the_old_way_of_writing_cleans_the_narration() -> None:
    assert clean_narration_citations("یہ **بہت اہم** بات ہے [src_1]۔") == (
        "یہ بہت اہم بات ہے۔",
        ["src_1"],
    )


@pytest.mark.parametrize("as_model", [False, True])
def test_captions_of_a_saved_recording_show_no_marks(as_model: bool) -> None:
    said = ["یہ", "**بہت", "اہم**", "**", "بات", "ہے۔"]
    words: list[Any] = [
        {"word": word, "start_s": i * 0.5, "end_s": (i + 1) * 0.5} for i, word in enumerate(said)
    ]
    if as_model:
        words = [CaptionWord(**word) for word in words]
    shown = [w for group in group_caption_words(words) for w in group]
    texts = [w.word if as_model else w["word"] for w in shown]
    assert texts == ["یہ", "بہت", "اہم", "بات", "ہے۔"]
    assert (shown[1].start_s if as_model else shown[1]["start_s"]) == 0.5
    assert "*" not in build_srt(words) and "بہت اہم" in build_srt(words)


def test_drawn_texts_show_no_marks() -> None:
    graphics = [
        {"template": "hook_band", "text": SEEN},
        {"template": "list", "items": ["**کھیت**", "`ہسپتال`"], "at_s": 3.0},
    ]
    scene = {"scene_id": "s1", "timeline_start_s": 0.0, "graphics": graphics}
    conflicts: list[str] = []
    opening, listed = _graphics_clips([scene], "ur", 10.0, conflicts)
    assert not conflicts and opening.spec and listed.spec
    assert (opening.spec.text, listed.spec.items) == (WANTED, ("کھیت", "ہسپتال"))


# --- a script that was saved with marks -----------------------------------------------------


@pytest.mark.parametrize(("saved", "shown"), [("**No ice inside**", ["No ice inside"]), ("**", [])])
def test_a_saved_opening_text_is_shown_clean_and_the_script_stays_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, saved: str, shown: list[str]
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    monkeypatch.setattr(pipeline_module, "find_browser", lambda: Path("browser"))
    # As the program was on 31 December: nothing was cleaned when the answer came in.
    monkeypatch.setattr("vp.scripting.stage.without_marks", lambda text: text)
    built: list[dict[str, Any]] = []

    def reply(system: str, user: str) -> dict[str, Any]:
        answer = _reply(system, user)
        for opening in answer.get("openings", []):
            opening["screen_text"] = saved
        return answer

    class Stop(Exception):
        pass

    def stop_before_rendering(self: Any, _ctx: Any, _t: str, _j: str, ref: Any, **_: Any) -> None:
        built.append(json.loads(self.store.get_bytes(ref.artifact_id)))
        raise Stop

    monkeypatch.setattr(OfflinePipeline, "_render", stop_before_rendering)
    with pytest.raises(Stop):
        _run(tmp_path, monkeypatch, reply=reply, approve=True)
    texts = Timeline.model_validate(built[0]).graphics_clips
    assert [clip.spec.text for clip in texts if clip.spec] == shown
    files = [f.read_bytes() for f in (tmp_path / "objects").rglob("*") if f.is_file()]
    scripts = [json.loads(f) for f in files if b'"opening_text"' in f and b'"verdicts"' in f]
    assert saved in [script.get("opening_text") for script in scripts]


# --- the voice ------------------------------------------------------------------------------

MARKED_FIRST = "First we look at **prices** that rose by $1.2 billion."


def test_the_voice_never_gets_marks(studio: Any) -> None:  # noqa: F811
    result = studio.speak(MARKED_FIRST, f"**{SECOND}**")
    assert studio.sent == [SAID_FIRST, SECOND]
    assert "*" not in " ".join(w.word for w in result["word_timings"])


def test_a_voice_bought_with_marks_is_not_bought_again(
    studio: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as before:
        before.setattr(el, "without_marks", lambda text: text)
        studio.speak(MARKED_FIRST, SECOND)
    bought = list(studio.sent)
    assert any("**" in text for text in bought)
    studio.speak(MARKED_FIRST, SECOND)
    assert studio.sent == bought


def test_a_voice_without_marks_keeps_its_paid_key(studio: Any) -> None:  # noqa: F811
    studio.speak(SECOND)
    studio.speak(f"**{SECOND}**")  # the same words: the paid recording is used
    assert studio.sent == [SECOND]
