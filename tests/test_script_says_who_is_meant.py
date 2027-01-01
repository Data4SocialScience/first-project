"""The note for the picture search: made after the last fact check, held to the words by code, and
carried to every shot. Every reply is made by hand; the tests say nothing about how well a real
model fills the note in.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError
from tests import test_script_stage_connected as connected
from tests.test_scripting_stage import Recorded
from tests.test_shot_roles import MemoryContext

from vp.contracts.capabilities import (
    PictureNote,
    ScriptSegment,
    ScriptSentence,
    ShotPlanningRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.models import FactCard, FinishedScript, ScriptBrief, Sentence, Verdict
from vp.scripting.output import script_payload
from vp.scripting.pictures import thoughts, with_picture_notes
from vp.visual_story import complete_visual_beats, picture_notes

# ruff: noqa: RUF001

FARMER = "بھارت میں ایک کسان کے آم کے پودے بیمار ہو گئے۔"
APP = "اس نے فون سے تصویر بھیجی، اور ایک ایپ نے علاج بتا دیا۔"
PHONES = "پاکستان میں سو میں سے ترانوے مردوں کے پاس موبائل ہے، مگر عورتوں میں صرف اڑسٹھ کے پاس۔"
ASK = "آپ کے گھر میں کیا حال ہے؟"
CARDS = (
    FactCard(
        card_id="w1",
        kind="world",
        fact="India: farmer's mango plants ill, sent photo by phone, app named the cure",
        quote="A poor farmer in India sent a photo of his mango saplings to the app.",
        source_id="p1",
    ),
    FactCard(
        card_id="w2",
        kind="world",
        fact="Pakistan: 93% of men own a mobile phone, 68% of women",
        quote="In Pakistan, 93% of men and 68% of women own a mobile phone.",
        source_id="p2",
    ),
)
SCRIPT = FinishedScript(
    title="t",
    screen_text="",
    first_picture="",
    sentences=(
        Sentence(sentence_id="s01", text=FARMER, cards=("w1",)),
        Sentence(sentence_id="s03", text=APP, cards=("w1",)),
        Sentence(sentence_id="s04", text=PHONES, cards=("w2",)),
        Sentence(sentence_id="s05", text=ASK),
    ),
    cards=CARDS,
    seconds=20,
)
GOOD_NOTE = {
    "id": "s01",
    "who": "farmer",
    "people": "",
    "country": "India",
    "place": "mango orchard",
    "life": "poor",
    "said_by": {"country": "بھارت", "life": "poor"},
    "does": "looks at sick plants",
    "topic_here": "",
    "things": ["sick mango leaf", "", "young mango tree", "field"],
    "numbers": [],
}


def _notes(*rows: Any, script: FinishedScript = SCRIPT) -> dict[str, PictureNote | None]:
    reader = Recorded("alpha", pictures={"sentences": list(rows)})
    noted = with_picture_notes(script, "the impact of AI", reader)
    assert [s.text for s in noted.sentences] == [s.text for s in script.sentences]
    return {s.sentence_id: s.picture for s in noted.sentences}


def test_a_note_says_who_where_and_how_they_live() -> None:
    note = _notes(GOOD_NOTE)["s01"]
    assert note == PictureNote(
        who="farmer",
        country="India",
        place="mango orchard",
        life="poor",
        does="looks at sick plants",
        things=("sick mango leaf", "young mango tree"),
    )


def test_the_reader_gets_the_words_and_their_notes_but_no_quote() -> None:
    reader = Recorded("alpha", pictures={"sentences": []})
    with_picture_notes(SCRIPT, "the impact of AI", reader)
    [(step, _, user)] = reader.asked
    assert step == "pictures" and "the impact of AI" in user
    assert all(s.text in user for s in SCRIPT.sentences) and CARDS[0].fact in user
    assert CARDS[0].quote not in user


@pytest.mark.parametrize(
    "said_by",
    [
        {},
        None,
        {"country": "", "people": "", "life": ""},
        {"country": "Bengal", "people": "مرد", "life": "poverty"},  # stands nowhere
        {"country": "ہے", "people": 7, "life": "ap"},  # a piece of a word is no proof
    ],
)
def test_people_country_and_life_need_the_words_that_say_them(said_by: Any) -> None:
    row = {**GOOD_NOTE, "id": "s03", "people": "man", "said_by": said_by}
    note = _notes(row)["s03"]
    assert note and (note.people, note.country, note.life) == ("", "", "")
    assert note.who == "farmer"


def test_the_proof_must_belong_to_this_sentence() -> None:
    row = {**GOOD_NOTE, "id": "s04", "country": "India", "said_by": {"country": "India"}}
    note = _notes(row)["s04"]
    assert note and note.country == ""


def test_the_cards_that_the_checker_named_count_not_those_of_the_writer() -> None:
    verdict = Verdict(item_id="s01", text=FARMER, status="supported", cards=("w2",))
    row = {**GOOD_NOTE, "life": "poor", "said_by": {"life": "poor"}}
    note = _notes(row, script=SCRIPT.model_copy(update={"verdicts": (verdict,)}))["s01"]
    assert note and note.life == ""


def test_unknown_values_and_other_scripts_are_left_empty() -> None:
    row = {
        "id": "s04",
        "who": "مرد اور عورتیں",
        "people": "old man",
        "life": "miserable",
        "said_by": {"people": "مردوں", "life": "موبائل"},
        "place": "x" * 200,
        "things": "phone",
    }
    assert _notes(row)["s04"] is None


def test_the_model_is_told_that_a_job_proves_nothing() -> None:
    """Code cannot see this: a job stands in the text, but it says neither sex nor money."""
    assert "A job is no proof for people or life" in prompts.PICTURES


def test_only_numbers_from_the_quote_can_be_drawn() -> None:
    numbers = [
        {"label": "men with a phone", "value": 93, "of": 100},
        {"label": "women with a phone", "value": "68", "of": None},
        {"label": "invented", "value": 71, "of": 100},
        {"label": "wrong whole", "value": 93, "of": 1000},
        {"label": "", "value": 93},
        {"label": "no number", "value": "many"},
        "68",
    ]
    note = _notes({"id": "s04", "numbers": numbers})["s04"]
    assert note
    assert [(n.label, n.value, n.of) for n in note.numbers] == [
        ("men with a phone", 93, 100),
        ("women with a phone", 68, None),
    ]
    assert _notes({"id": "s05", "numbers": numbers})["s05"] is None


def test_a_sentence_without_an_answer_has_no_note() -> None:
    notes = _notes({"id": "s99", "who": "nobody"}, {**GOOD_NOTE, "id": "s01"}, {"id": "s05"})
    assert notes["s01"] and notes["s03"] is None and notes["s05"] is None


CHANNEL = "ویڈیو یوٹیوب پر ڈال دیں۔"
JOKE = "پھر یوٹیوب ہاں یا ناں کرتا ہے، رشتے والوں کی طرح۔"
SEVERAL = SCRIPT.model_copy(
    update={
        "sentences": (Sentence(sentence_id="s01", text=f"{CHANNEL} {JOKE}"), *SCRIPT.sentences[1:])
    }
)


def _several(*rows: Any) -> tuple[Sentence, ...]:
    reader = Recorded("alpha", pictures={"sentences": list(rows)})
    return with_picture_notes(SEVERAL, "AI", reader).sentences


def test_each_thought_of_a_line_has_a_picture_note_of_its_own() -> None:
    """Test video 3: one note for three thoughts, and a family stood where YouTube was meant."""
    whole = {"id": "s01", "does": "uploads a video"}
    joke = {"id": "s01.2", "does": "channel owner waits for an answer", "things": ["family visit"]}
    line, other, *_ = _several(whole, {"id": "s01.1", "does": "uploads a film"}, joke)
    assert line.picture and line.picture.does == "uploads a video", "the note of the line stays"
    assert [p.text for p in line.pictures] == [CHANNEL, JOKE]
    assert [p.does for p in line.pictures] == [
        "uploads a film",
        "channel owner waits for an answer",
    ]
    assert line.pictures[1].things == ("family visit",)
    assert other.pictures == (), "one thought needs no second note"


def test_a_thought_without_an_answer_keeps_its_words_so_that_the_line_stays_whole() -> None:
    line, *_ = _several({"id": "s01.2", "does": "waits"})
    assert [(p.text, p.does) for p in line.pictures] == [(CHANNEL, ""), (JOKE, "waits")]
    assert _several({"id": "s01", "does": "uploads"})[0].pictures == ()


def test_a_thought_is_held_to_the_words_like_a_line() -> None:
    row = {"id": "s01.1", "people": "woman", "country": "India", "said_by": {"country": "India"}}
    assert _several({**row, "does": "uploads"})[0].pictures[0].country == ""
    assert _several({**row, "does": "uploads"})[0].pictures[0].people == ""


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        (f"{CHANNEL} {JOKE}", [CHANNEL, JOKE]),
        ("کیسے؟ فیس لے کر سکھا دیں۔", ["کیسے؟ فیس لے کر سکھا دیں۔"]),
        ("It pays 3.5 percent. Ask first. Yes!", ["It pays 3.5 percent.", "Ask first. Yes!"]),
        ("No end", ["No end"]),
    ],
)
def test_the_thoughts_joined_by_spaces_are_the_line(text: str, parts: list[str]) -> None:
    assert thoughts(text) == parts and " ".join(parts) == text


def test_the_notes_of_the_thoughts_are_saved_on_the_line() -> None:
    brief = ScriptBrief(
        request="online earning",
        style="explainer",
        language="ur",
        target_seconds=20,
        chars_per_second=13,
    )
    reader = Recorded("alpha", pictures={"sentences": [{"id": "s01.2", "does": "waits"}]})
    saved = script_payload(with_picture_notes(SEVERAL, "AI", reader), brief)
    line = saved["segments"][0]["sentences"][0]
    assert " ".join(p["text"] for p in line["pictures"]) == line["text"]
    assert ScriptSentence.model_validate(line).pictures[1].does == "waits"
    assert "nobody has to read" in prompts.OPENINGS, "the picture model cannot write"


def test_a_useless_reply_costs_the_notes_and_never_the_script() -> None:
    noted = with_picture_notes(SCRIPT, "AI", Recorded("alpha", pictures="no idea"))
    assert noted.sentences == SCRIPT.sentences
    assert "pictures" in noted.messages[-1]


def test_a_stop_for_money_still_stops() -> None:
    class Empty:
        company = "alpha"

        def ask(self, step: str, system: str, user: str) -> str:
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "no money left", {})

    with pytest.raises(PipelineFailure, match="no money left"):
        with_picture_notes(SCRIPT, "AI", Empty())


# --- The saved form -------------------------------------------------------------------------


def _saved(script: FinishedScript) -> dict[str, Any]:
    brief = ScriptBrief(
        request="the impact of AI",
        style="explainer",
        language="ur",
        target_seconds=20,
        chars_per_second=12,
    )
    return json.loads(json.dumps(script_payload(script, brief), ensure_ascii=False))


def _noted() -> dict[str, Any]:
    reader = Recorded(
        "alpha",
        pictures={"sentences": [GOOD_NOTE, {"id": "s03", "topic_here": "an answer on a phone"}]},
    )
    return _saved(with_picture_notes(SCRIPT, "AI", reader))


def test_the_note_travels_with_its_sentence() -> None:
    lines = [
        line
        for segment in _noted()["segments"]
        for line in ScriptSegment.model_validate(segment).spoken_sentences()
    ]
    assert [bool(line.picture) for line in lines] == [True, True, False, False]
    assert lines[0].picture and lines[0].picture.country == "India"
    assert ScriptSentence(sentence_id="s1", text="x").picture is None
    with pytest.raises(ValidationError):
        ScriptSentence.model_validate({"sentence_id": "s", "text": "x", "picture": {"who_": "a"}})


# --- To the shots -----------------------------------------------------------------------------


def test_a_shot_gets_the_notes_of_all_its_sentences_in_order() -> None:
    script = _noted()
    both = picture_notes(script, f"{FARMER}  {APP}")
    assert [n["sentence_id"] for n in both] == ["s01", "s03"]
    assert both[0]["country"] == "India" and both[1]["topic_here"] == "an answer on a phone"
    # Part of a sentence, as the planner sometimes copies it, still belongs to that sentence.
    assert [n["sentence_id"] for n in picture_notes(script, "اور ایک ایپ نے علاج بتا دیا۔")] == [
        "s03"
    ]
    # A sentence without a note is named, so that nobody gives it the note of its neighbour.
    [bare] = picture_notes(script, ASK)
    assert bare == {"sentence_id": "s05", "text": ASK}


def test_no_notes_when_the_words_do_not_add_up() -> None:
    script = _noted()
    assert picture_notes(script, "یہ جملہ کہیں نہیں ہے۔") == ()
    assert picture_notes(script, "") == ()
    assert picture_notes(_saved(SCRIPT), FARMER) == ()
    script["segments"][0]["text"] += " ایک نیا جملہ۔"
    assert picture_notes(script, FARMER) == ()
    old = {"segments": [{"segment_id": "seg_1", "text": "It works.", "sentences": [{"a": 1}]}]}
    assert picture_notes(old, "It works.") == ()
    assert picture_notes({"segments": [{"text": "It works."}]}, "It works.") == ()


@pytest.mark.parametrize("own_plan", [True, False], ids=["planned by the model", "filled by us"])
def test_both_ways_of_planning_the_shots_carry_the_notes(
    monkeypatch: pytest.MonkeyPatch, own_plan: bool
) -> None:
    from vp.providers import ollama

    script = _noted()
    ids = [segment["segment_id"] for segment in script["segments"]]
    if own_plan:
        sentences = [segment["text"] for segment in script["segments"]]
        reply = [
            {
                "scene_id": f"scene_{n}",
                "script_segment_ids": [ids[n]],
                "visual_source": "stock",
                "visual_query": "farmer field",
                "main_subject": "farmer field",
                "visual_queries": ["farmer field", "village field"],
                "sentence": sentence,
                "context": "field",
                "shot_size": "wide",
                "beat_id": f"beat_{n}",
                "section_id": "main",
            }
            for n, sentence in enumerate(sentences)
        ]
    else:
        reply = [{"main_subject": "farmer field", "script_segment_ids": ids}]
        assert complete_visual_beats(script, duration_s=20.0, pacing={}, hints=reply)
    ctx = MemoryContext()
    monkeypatch.setattr(ollama, "_get_ollama_client", lambda ctx: (None, "unused", "unused"))
    monkeypatch.setattr(
        ollama,
        "_call_ollama_chat",
        lambda *a, **k: (json.dumps({"scenes": reply}), SimpleNamespace(provider_request_id="m")),
    )
    result = ollama.OllamaCloudShotPlanner(ctx).execute(
        ShotPlanningRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            script_ref=ctx.put(script),
            brief_ref=ctx.put({"topic": "AI", "target_duration_s": 20}),
            params={"visual_news_guide": "guide"},
        )
    )
    saved = json.loads(ctx.read_bytes(result["artifacts"][0].artifact_id))["scenes"]
    assert all(scene["picture_notes"] for scene in saved)
    named = [note["sentence_id"] for scene in saved for note in scene["picture_notes"]]
    assert list(dict.fromkeys(named)) == ["s01", "s03", "s04", "s05"]
    for scene in saved:
        assert all(note["text"] in scene["sentence"] for note in scene["picture_notes"])


def test_the_connected_stage_saves_the_notes_before_the_last_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reply(company: str, system: str, user: str) -> str:
        if system.startswith("The script of a video is finished"):
            row = {"id": "s02", "who": "nobody", "things": ["clay pot"], "topic_here": "wet wall"}
            return json.dumps({"sentences": [row]})
        return connected._both(company, system, user)

    ctx, _ = connected._http(tmp_path, monkeypatch, reply)
    script, research = connected._write(ctx)
    saved = json.loads(ctx.read_bytes(script["artifacts"][0].artifact_id))
    lines = {x["sentence_id"]: x for segment in saved["segments"] for x in segment["sentences"]}
    assert lines["s02"]["picture"]["things"] == ["clay pot"]
    assert lines["s01"]["picture"] is None
    verdicts = connected._evidence(ctx, script["artifacts"][0], research)
    assert not any(v.startswith("unsupported") for v in verdicts.values())
