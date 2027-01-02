"""A text for the ear: the speaking style, the page's own words, and the stop before the voice.

The owner on test video 2 (31 December 2026): "it's a text written for the readers, not to be spoken
on the video". Every reply is made by hand; the tests say nothing about how a real model writes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.test_continue_in_the_same_way import _look, _resume
from tests.test_script_stage_connected import _http, _reply, _write
from tests.test_script_stage_connected import _run as _pipeline
from tests.test_scripting_stage import BRIEF, GOOD, Recorded, _run, honest

from vp.approvals import DEVELOPER_TEST, create_approval, decide, latest
from vp.brief import validate_brief
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline
from vp.scripting import prompts
from vp.scripting.cards import world_cards
from vp.scripting.check import show_points
from vp.scripting.ear import heard, written_for_readers
from vp.scripting.examples import (
    FRIEND_TEXTS,
    MODEL_TEXTS,
    SAY_INSTEAD,
    SPOKEN_PAIRS,
    copied,
    model_text,
)
from vp.scripting.models import FactCard, Page
from vp.scripting.output import script_payload
from vp.scripting.spoken import spoken_counts

# ruff: noqa: RUF001

FRIEND = BRIEF.model_copy(update={"language": "ur", "speaking_style": "friend"})
TEACHER = BRIEF.model_copy(update={"language": "ur"})
# The spoken text of test video 2, word for word.
VIDEO_2 = {
    "s01": "آپ کے بچے کو ریاضی سمجھنے میں دقت ہو تو اے آئی اسے اس کی رفتار سے پڑھا سکتی ہے۔ پاکستان "
    "کی پالیسی میں تعلیم، علاج اور کھیتی باڑی میں اے آئی کے استعمال کی بات کی گئی ہے۔",
    "s02": "مثلاً، کھیتی میں فصل چننے میں مدد مل سکتی ہے، اور دور دراز کے مریض ڈاکٹر سے بات کر سکتے ہیں۔",
    "s03": "اسی لیے پالیسی میں اے آئی اور نئے کاروبار شروع کرنے والوں کے لیے قومی فنڈ بنانے کا ارادہ "
    "بھی ہے، تاکہ نئے خیال آگے بڑھ سکیں۔",
    "s04": "کام کی دنیا بھی بدل سکتی ہے: ڈرائیونگ اور سامان پہنچانے کی کچھ نوکریاں کم ہو سکتی ہیں، مگر "
    "نظام کو سکھانے، ڈیٹا کی حفاظت کرنے اور روبوٹ ٹھیک کرنے جیسے نئے کام بھی نکل سکتے ہیں۔",
    "s05": "لیکن ذاتی معلومات کے غلط استعمال کا خطرہ ہے، اور اے آئی کے فیصلوں میں لوگوں کے پرانے تعصب "
    "کی جھلک بھی آ سکتی ہے۔",
    "s06": "نئی مہارتیں سیکھنے کا مطلب ہے تکنیکی باتیں سمجھنا، تخلیقی انداز سے سوچنا، مسئلے حل کرنا، "
    "بات چیت کرنا، قانون سمجھنا اور سیکھتے رہنا۔ اے آئی بناتے وقت مختلف لوگوں کو شامل کریں اور نقصان کم "
    "کریں، تو معاشرہ زیادہ منصفانہ بن سکتا ہے۔",
}
LONG = (
    "گھڑے کی دیوار میں بہت چھوٹے سوراخ ہوتے ہیں اور پانی ان سوراخوں سے آہستہ آہستہ باہر آ کر ہوا میں "
    "اڑ جاتا ہے جس سے اندر کا پانی گرمیوں میں بھی دیر تک ٹھنڈا رہتا ہے۔"
)
SHORT = "گھڑے میں ننھے سوراخ ہیں۔ پانی ان سے باہر آتا ہے۔ اسی سے اندر کا پانی ٹھنڈا رہتا ہے۔"


def _marks(parts: dict[str, str], style: Any = "teacher", subject: str = "") -> dict[str, str]:
    found = written_for_readers(parts, language="ur", style=style, subject=subject)
    return {mark.item_id: mark.reason for mark in found}


# --- What code marks -------------------------------------------------------------------------


@pytest.mark.parametrize("style", ["teacher", "friend"])
def test_every_part_of_video_2_is_marked_and_none_that_the_owner_chose(style: Any) -> None:
    marked = _marks(VIDEO_2, style, "اے آئی")
    assert set(marked) == set(VIDEO_2)
    assert "nobody says ریاضی" in marked["s01"] and "who does it" in marked["s01"]
    assert "37 words" in marked["s04"]
    assert "too many things" in marked["s06"]
    assert _marks({str(n): pair[1] for n, pair in enumerate(SPOKEN_PAIRS["ur"])}, style) == {}


def test_the_texts_we_show_the_writer_pass_their_own_check() -> None:
    for style, texts in (("teacher", MODEL_TEXTS), ("friend", FRIEND_TEXTS)):
        for text in texts["ur"]:
            assert _marks(dict(enumerate(text.spoken)), style) == {}  # type: ignore[arg-type]
    first, second = FRIEND_TEXTS["ur"]
    assert not copied(dict(enumerate(first.spoken)), second)  # type: ignore[arg-type]
    friend = spoken_counts(first.spoken, "ur")["words_per_sentence"]
    assert friend < spoken_counts(MODEL_TEXTS["ur"][1].spoken, "ur")["words_per_sentence"]


def test_the_subject_must_be_named_again() -> None:
    parts = {
        "a": "پاکستان میں اے آئی پالیسی بن گئی۔",
        "b": "پالیسی اچھی ہے۔",
        "c": "اس سے کام ملے گا۔",
        "d": "وہ آگے بڑھے گی۔",
    }
    assert "has not been named for 3 parts" in _marks(parts, subject="اے آئی پالیسی")["d"]
    named = {**parts, "c": "اے آئی پالیسی سے کام ملے گا۔"}
    assert _marks(named, subject="اے آئی پالیسی") == {}
    # A planner's name that nobody uses in the script says nothing about the script.
    assert _marks(parts, subject="مصنوعی ذہانت") == {}


def test_a_short_sentence_among_long_ones_is_not_marked() -> None:
    long = " ".join(["لفظ"] * 23) + "۔"
    # 5 x 23 words and one of 1 word are 19 on average: more than the 18 of the teacher.
    parts = {**dict.fromkeys("abcde", long), "f": "کیوں؟"}
    assert set(_marks(parts)) == set("abcde")


def test_english_is_not_judged_by_limits_for_urdu() -> None:
    long = {"a": " ".join(["word"] * 60)}
    assert written_for_readers(long, language="en", style="teacher") == []
    _, _, checker = _run(GOOD)
    assert "ear" not in checker.steps()


# --- The styles --------------------------------------------------------------------------------


def test_the_friend_is_a_style_of_its_own_and_the_teacher_stays() -> None:
    friend, teacher = (prompts.how_to_speak("ur", s) for s in ("friend", "teacher"))  # type: ignore[arg-type]
    assert teacher == prompts.LANGUAGE["ur"]
    assert "tells a friend" in friend and "a good teacher" not in friend
    for text in (friend, teacher):  # what the owner missed holds in every style
        assert "never only پالیسی" in text and "کون سی فصل لگانی ہے" in text
        assert all(word in text for word in SAY_INSTEAD)
        assert SPOKEN_PAIRS["ur"][0][1] in text


def test_the_friend_gets_another_model_text_and_no_tone_that_speaks_against_it() -> None:
    for brief, text in ((FRIEND, FRIEND_TEXTS["ur"][0]), (TEACHER, MODEL_TEXTS["ur"][1])):
        _, writer, _ = _run(GOOD, brief=brief)
        _, system, user = next(ask for ask in writer.asked if ask[0] == "write")
        assert text.spoken[0] in system
        assert ("Tone: warm" in user) is (brief is TEACHER)


def test_a_video_about_ai_is_not_shown_the_friend_text_about_ai() -> None:
    card = FactCard(card_id="w1", kind="world", fact="AI helps farmers", quote="x", source_id="p")
    shown = model_text("ur", "the impact of AI on society", [card], "friend")
    assert shown is FRIEND_TEXTS["ur"][1]


@pytest.mark.parametrize(("given", "kept"), [(None, None), ("friend", "friend"), ("teacher",) * 2])
def test_the_brief_takes_the_speaking_style(given: Any, kept: Any) -> None:
    brief = {"topic": "x y z", "language": "ur", "script_style": "explainer"}
    checked = validate_brief({**brief, **({"speaking_style": given} if given else {})})
    assert not [e for e in checked.errors if "speaking_style" in e]
    assert checked.fields().get("speaking_style") == kept


def test_an_unknown_speaking_style_is_an_error() -> None:
    checked = validate_brief({"topic": "x y z", "language": "ur", "speaking_style": "poet"})
    assert any("'speaking_style' must be one of teacher, friend" in e for e in checked.errors)


# --- The words of the page ----------------------------------------------------------------------


def test_the_writer_gets_the_words_of_the_page_but_not_its_sentences() -> None:
    quote = "ایک بچے کو میتھس میں مشکل ہے تو اے آئی اسے آسان مثالوں اور گیمز کے ذریعے سمجھائے گا"
    page = Page(identifier="p", url="https://p.example", text=f"{quote}۔")
    said = ["میتھس", "گیمز", "ریاضی", "ایک بچے کو میتھس میں مشکل", 7]
    raw = {"fact": "AI explains mathematics", "quote": quote, "source_id": "p", "said": said}
    card = world_cards([raw], [page])[0]
    # Not on the page, too long, or no word at all: left out.
    assert card.said == ("میتھس", "گیمز")
    shown = show_points([card])
    assert shown.endswith("| the page says: میتھس, گیمز") and quote not in shown
    assert world_cards([{**raw, "said": "میتھس"}], [page])[0].said == ()


# --- Marked, said anew once, checked again --------------------------------------------------------


def _urdu(change: dict[str, Any], **replies: Any) -> tuple[Any, Recorded, Recorded]:
    sentences = [GOOD[0], {"text": LONG, "cards": ["w1"], "importance": 5}, *GOOD[2:]]
    brief = TEACHER.model_copy(update={"target_seconds": 60})
    return _run(sentences, brief=brief, read_aloud={"items": [change]}, **replies)


def test_a_marked_sentence_is_said_anew_and_checked_again() -> None:
    result, writer, checker = _urdu({"id": "s02", "text": SHORT})
    user = writer.asked[-1][2]
    assert writer.asked[-1][0] == "read_aloud" and "[s02] one sentence has" in user
    assert result.sentences[1].text == SHORT and result.for_readers == ()
    assert {v.text for v in result.verdicts} >= {SHORT}, "the new words have a verdict of their own"
    assert checker.steps() == ["pick", "thread", "check", "ear", "check", "ear", "thread"]
    assert "the others are settled: s02" in checker.asked[5][2], "every new sentence is heard"


def _rounds(*texts: str, item: str = "s02") -> list[dict[str, Any]]:
    return [{"items": [{"id": item, "text": text}]} for text in texts]


def _again(*texts: str, **more: Any) -> Any:
    sentences = [GOOD[0], {"text": LONG, "cards": ["w1"], "importance": 5}, *GOOD[2:]]
    brief = TEACHER.model_copy(update={"target_seconds": 60})
    return _run(sentences, brief=brief, read_aloud=_rounds(*texts), **more)


def test_what_is_still_marked_after_three_tries_is_reported_to_the_client() -> None:
    result, writer, _ = _again(f"{LONG} جی ہاں۔", f"{LONG} جی۔", f"جی، {LONG}")
    assert writer.steps().count("read_aloud") == 3
    assert [mark.item_id for mark in result.for_readers] == ["s02"]
    assert any("Still sounds written, not spoken" in message for message in result.messages)


def test_a_sentence_that_is_still_marked_is_said_anew_before_a_person_is_asked() -> None:
    result, writer, checker = _again(f"{LONG} جی ہاں۔", SHORT)
    assert result.sentences[1].text == SHORT and result.for_readers == ()
    asked = [user for step, _, user in writer.asked if step == "read_aloud"]
    assert (
        len(asked) == 2 and "said anew already" in asked[1] and "said anew already" not in asked[0]
    )
    assert {v.item_id: v.text for v in result.verdicts}["s02"] == SHORT, "checked like every other"
    assert checker.steps().count("check") == 3


def test_a_later_try_changes_only_what_is_marked() -> None:
    other = {"items": [{"id": "s02", "text": SHORT}, {"id": "s03", "text": MILDER}]}
    first = _rounds(f"{LONG} جی ہاں۔")
    sentences = [GOOD[0], {"text": LONG, "cards": ["w1"], "importance": 5}, *GOOD[2:]]
    brief = TEACHER.model_copy(update={"target_seconds": 60})
    result, _, _ = _run(sentences, brief=brief, read_aloud=[*first, other])
    assert [s.text for s in result.sentences][1:3] == [SHORT, COOLER]


def test_the_writer_hears_why_its_new_words_were_refused_and_tries_again() -> None:
    result, writer, _ = _again("Harvard likes this wall.", SHORT)
    asked = [user for step, _, user in writer.asked if step == "read_aloud"]
    assert "[s02] No card names this" in asked[1].split("refused by the fact check")[1]
    assert result.sentences[1].text == SHORT and result.for_readers == ()


def test_a_listener_mark_goes_only_when_the_listener_takes_it_back() -> None:
    mark = {"items": [{"id": "s03", "reason": "nobody says this"}]}
    better = {"id": "s03", "text": "After five hours it was 9 degrees cooler."}
    for second, left in (({"items": []}, []), (mark, ["s03"])):
        sentences = [GOOD[0], {"text": SHORT, "cards": ["w1"], "importance": 5}, *GOOD[2:]]
        result, _, checker = _run(
            sentences,
            brief=TEACHER.model_copy(update={"target_seconds": 60}),
            read_aloud={"items": [better]},
            ear=[mark, second],
        )
        assert [m.item_id for m in result.for_readers] == left
        last = [user for step, _, user in checker.asked if step == "ear"][-1]
        assert "Judge only these parts, the others are settled: s03" in last
    # Nobody changed the sentence, so the mark stands and nobody is asked again.
    result, _, checker = _run(GOOD, brief=TEACHER, ear=mark)
    assert [m.item_id for m in result.for_readers] == ["s03"]
    assert checker.steps().count("ear") == 1


def test_one_wrong_new_sentence_does_not_cost_the_good_ones() -> None:
    changes = [{"id": "s02", "text": SHORT}, {"id": "s05", "text": "Harvard likes your kitchen."}]
    sentences = [GOOD[0], {"text": LONG, "cards": ["w1"], "importance": 5}, *GOOD[2:]]
    result, _, _ = _run(
        sentences,
        brief=TEACHER.model_copy(update={"target_seconds": 60}),
        read_aloud={"items": changes},
    )
    texts = [s.text for s in result.sentences]
    assert SHORT in texts and GOOD[4]["text"] in texts and "Harvard" not in " ".join(texts)
    assert {v.item_id: v.text for v in result.verdicts}["s02"] == SHORT


COOLER = GOOD[2]["text"]
MILDER = "After five hours its water was cooler."


def _seen_late(
    repair: Any, wrong: tuple[str, ...] = (COOLER,), new: str = SHORT, **more: Any
) -> Any:
    """Test video 3: the second fact check refuses a sentence that the first one had passed."""
    checks = [0]

    def check(user: str) -> dict[str, Any]:
        checks[0] += 1
        data = honest(user)
        for item in data["items"]:
            if checks[0] > 1 and any(f"[{item['id']}] {text}" in user for text in wrong):
                item.update(verdict="unsupported", reason="the page does not say this")
        return data

    return _urdu({"id": "s02", "text": new}, check=check, repair=repair, **more)


def test_a_sentence_refused_only_in_the_second_check_is_repaired_and_costs_no_other() -> None:
    fix = {"items": [{"id": "s03", "text": MILDER, "cards": ["w2"]}]}
    result, writer, checker = _seen_late(fix)
    texts = [s.text for s in result.sentences]
    assert texts[1:3] == [SHORT, MILDER], "the good new sentence stays, the refused one is new"
    assert result.for_readers == () and result.removed == ()
    assert {v.item_id: v.text for v in result.verdicts}["s03"] == MILDER
    step, _, asked = writer.asked[-1]
    assert step == "repair" and "[s03] the page does not say this" in asked
    assert checker.steps().count("check") == 3


@pytest.mark.parametrize(
    "repair",
    [
        {"items": []},
        "I would rather chat",
        {"items": [{"id": "s03", "text": "Harvard proved it.", "cards": ["w2"]}]},
    ],
)
def test_what_the_last_check_refused_never_goes_on_without_a_person(repair: Any) -> None:
    result, _, _ = _seen_late(repair)
    texts = [s.text for s in result.sentences]
    # Until 1 January 2027 the good new sentence was lost as well, and the refused one stayed anyway.
    assert texts[1:3] == [SHORT, COOLER], "the refused sentence costs no other"
    assert {v.item_id for v in result.verdicts} >= {"s02", "s03"}, (
        "what the first check found stays"
    )
    mark = {m.item_id: m.reason for m in result.for_readers}["s03"]
    assert "the fact check refused this" in mark and "the page does not say this" in mark
    assert any("has to look at this before the voice" in message for message in result.messages)


def test_a_late_repair_uses_only_a_round_that_was_left_over() -> None:
    lie = {"text": "Harvard proved that.", "cards": ["w1"], "importance": 5}
    sentences = [GOOD[0], {"text": LONG, "cards": ["w1"], "importance": 5}, *GOOD[2:], lie]
    checks = [0]

    def check(user: str) -> dict[str, Any]:
        checks[0] += 1
        data = honest(user)
        for item in data["items"]:
            if SHORT in user and f"[{item['id']}] {COOLER}" in user:
                item.update(verdict="unsupported", reason="the page does not say this")
        return data

    result, writer, checker = _run(
        sentences,
        brief=TEACHER.model_copy(update={"target_seconds": 60}),
        read_aloud={"items": [{"id": "s02", "text": SHORT}]},
        check=check,
    )
    assert writer.steps().count("repair") == 2 and checker.steps().count("check") == 5
    assert "s03" in [m.item_id for m in result.for_readers]
    assert "Harvard" not in " ".join(s.text for s in result.sentences)


def test_a_sentence_that_the_late_repair_takes_out_is_reported() -> None:
    result, _, _ = _seen_late({"items": [{"id": "s03", "text": None}]})
    assert COOLER not in [s.text for s in result.sentences]
    assert [r.text for r in result.removed] == [COOLER] and result.for_readers == ()


def test_a_useless_answer_about_the_sound_costs_nothing_but_a_stop_for_money_stops() -> None:
    assert heard({"s01": SHORT}, Recorded("beta", ear="I would rather chat")) is None
    result, _, checker = _run(GOOD, brief=TEACHER, ear="I would rather chat")
    assert [s.text for s in result.sentences] == [s["text"] for s in GOOD]
    assert checker.steps().count("ear") == 2
    assert "whether the text sounds spoken" in result.for_readers[0].reason

    class NoMoney:
        company = "beta"

        def ask(self, *_: str) -> str:
            raise PipelineFailure(FailureType.BUDGET_BLOCKED, "no money left")

    with pytest.raises(PipelineFailure, match="no money left"):
        heard({"s01": SHORT}, NoMoney())


def test_new_words_that_the_last_check_refused_are_never_kept() -> None:
    """Whatever the writer tries, what remains had a yes for exactly these words."""
    result, _, _ = _again("Harvard likes it.", "Harvard loves it.", "Harvard proved it.")
    assert "Harvard" not in " ".join(s.text for s in result.sentences)
    assert result.sentences[1].text == LONG and [m.item_id for m in result.for_readers] == ["s02"]


def test_the_number_of_paid_calls_in_urdu_has_a_fixed_upper_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refused each time, marked each time, and one new sentence fails the fact check as well."""
    steps: list[str] = []

    def worst(_company: str, system: str, user: str) -> str:
        steps.append(system[:20])
        data = _reply(system, user)
        if system.startswith("Write three"):
            data["openings"] *= 3
        if system.startswith("Write the whole script"):
            lie = {"text": "Harvard proved that.", "cards": ["w1"], "importance": 5}
            data["sentences"].insert(2, lie)
        if system.startswith("Read this script aloud"):
            tries = sum(step.startswith("Read this script") for step in steps)
            new = [
                ("s01", "Harvard loves this pot."),
                ("s02", f"Its wall has {'so ' * tries}tiny holes."),
            ]
            data = {"items": [{"id": name, "text": text} for name, text in new]}
        if system.startswith(("You listen", "You watch a video once")):
            data = {"items": [{"id": name, "reason": "stiff"} for name in ("s01", "s02")]}
        for item in data["items"] if system.startswith("You are a strict") else []:
            if "Harvard" in user.split(f"[{item['id']}] ", 1)[1].splitlines()[0]:
                item.update(verdict="unsupported", cards=[])
        return json.dumps(data)

    ctx, sent = _http(tmp_path, monkeypatch, worst)
    brief = {"title": "x", "language": "ur", "script_style": "explainer", "target_duration_s": 30}
    script, _ = _write(ctx, brief)
    assert script["warnings"]
    # Three rounds since 1 January 2027: each says it anew, checks it, checks the mixture and listens.
    assert sum(step.startswith("You listen") for step in steps) == 4
    assert sum(step.startswith("Read this script") for step in steps) == 3
    # Two for the listener and one for the mixture of new and old sentences more than before. Since
    # 1 January 2027 three for the thread: a look, the script once more, and a look at the end. Since
    # 2 January up to six for the whole after the fact check: a look, the script once more, its
    # fact check, a repair, the check of that, and a look at it.
    assert sum(step.startswith("You watch a video on") for step in steps) == 3
    assert len(sent) == 33


# --- The stop before the voice -----------------------------------------------------------------


def _with_long(system: str, user: str) -> dict[str, Any]:
    data = _reply(system, user)
    if system.startswith("Write the whole script"):
        data["sentences"][0] = {"text": LONG, "cards": [], "importance": 5}
    return data


class _VoiceNext(Exception):
    """The job has reached the pictures and the voice."""


def _stop_at_the_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*_a: Any, **_k: Any) -> Any:
        raise _VoiceNext

    monkeypatch.setattr(OfflinePipeline, "_run_step5_to_7", reached)


def _decide(folder: Path, job_id: str) -> None:
    engine = make_engine(f"sqlite:///{(folder / 'job.db').as_posix()}")
    with session_scope(engine) as session:
        row = latest(session, job_id=job_id, kind="approval1")
        assert row is not None and row.decision == "pending"
        decide(
            session,
            approval_id=row.id,
            decision="approved",
            decided_by="Test Person",
            approver_role=DEVELOPER_TEST,
            bundle_hash=row.required_config_hash,
        )
    engine.dispose()


def test_a_written_text_waits_for_a_person_and_goes_on_without_paying_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even a job that approves itself, such as a test video."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    _stop_at_the_voice(monkeypatch)
    report, _, store, calls = _pipeline(
        tmp_path, monkeypatch, reply=_with_long, approve=True, seconds=60, language="ur"
    )
    assert report.status == "waiting_approval"
    assert any("Still sounds written" in w and LONG in w for w in report.warnings)
    saved = json.loads(store.get(f"checkpoints/{report.job_id}.json"))["approval1_bundle"]
    assert [mark["text"] for mark in saved["for_readers"]] == [LONG]
    paid = len(calls)
    assert paid > 5

    assert _resume(tmp_path, report.job_id).status == "waiting_approval", "not without a person"
    _decide(tmp_path, report.job_id)
    with pytest.raises(_VoiceNext):
        _resume(tmp_path, report.job_id)
    assert len(calls) == paid, "nothing that was paid before is asked again"


def test_a_spoken_text_does_not_wait(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    _stop_at_the_voice(monkeypatch)
    with pytest.raises(_VoiceNext):
        _pipeline(tmp_path, monkeypatch, approve=True, seconds=60, language="ur")


def test_the_chosen_style_reaches_the_writer_and_the_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    seen: list[str] = []

    def watch(system: str, user: str) -> dict[str, Any]:
        seen.append(system)
        return _reply(system, user)

    _, bundle, _, _ = _pipeline(
        tmp_path, monkeypatch, reply=watch, language="ur", speaking_style="friend"
    )
    assert bundle["speaking_style"] == "friend"
    writing = [s for s in seen if s.startswith("Write")]
    assert writing and all("tells a friend" in s for s in writing)


def test_the_old_way_refuses_the_friend_before_anything_is_paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("VP_SCRIPT_STAGE", raising=False)
    with pytest.raises(PipelineFailure, match="needs the new way of writing"):
        _pipeline(tmp_path, monkeypatch, speaking_style="friend")


def test_a_job_with_an_older_script_goes_on_and_shows_the_same_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its saved script knows neither key, and the approval is tied to exactly what it showed."""
    new_keys = {"speaking_style", "for_readers"}

    def before_the_ear(*args: Any) -> dict[str, Any]:
        return {k: v for k, v in script_payload(*args).items() if k not in new_keys}

    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    _stop_at_the_voice(monkeypatch)
    monkeypatch.setattr("vp.scripting.adapters.script_payload", before_the_ear)
    monkeypatch.setattr("vp.pipeline.create_approval", keep := _Kept(create_approval))
    asked: list[str] = []

    def count(system: str, user: str) -> dict[str, Any]:
        asked.append(system)
        return _reply(system, user)

    with pytest.raises(_VoiceNext):
        _pipeline(tmp_path, monkeypatch, reply=count, approve=True, seconds=60, language="ur")
    paid = len(asked)
    assert paid > 5
    # Without the automatic yes it waits for a person; it used to end with a KeyError.
    assert _resume(tmp_path, _look(tmp_path)[0]).status == "waiting_approval"
    assert len(asked) == paid
    first, again = keep.bundles
    assert first == again and not new_keys & set(first)


class _Kept:
    def __init__(self, real: Any) -> None:
        self.real, self.bundles = real, []  # type: ignore[var-annotated]

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        self.bundles.append(json.loads(json.dumps(kwargs["bundle"], default=str)))
        return self.real(*args, **kwargs)
