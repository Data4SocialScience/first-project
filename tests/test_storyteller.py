"""A stronger writer tells the script; the small one cuts, repairs and polishes, and flattens nothing."""

# ruff: noqa: RUF001
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import tests.test_script_stage_connected as connected
from tests.m1_helpers import make_ctx
from tests.test_scripting_stage import BRIEF, OPENINGS, PAGES, PLAN, Recorded, _script_items
from tests.test_scripting_stage import CARDS as ROWS

import vp.pipeline as pipeline_module
from vp.failures import PipelineFailure
from vp.ledger.estimate import UnknownPrice
from vp.scripting import adapters, prompts
from vp.scripting.cards import world_cards
from vp.scripting.first_draft import (
    Idea,
    blurs,
    cut,
    how_to_tell,
    in_sentences,
    notes_for,
    still_there,
)
from vp.scripting.models import FinishedScript
from vp.scripting.stage import write_script

CARDS = world_cards(ROWS, PAGES)
ROOM = BRIEF.model_copy(update={"target_seconds": 20})
TOLD = (
    "Look at this old pot. It sweats like you do. Its wall is full of tiny holes. "
    "After five hours its water was 9 degrees cooler. A glazed pot cannot do that. Poor shiny thing."
)
PARTS = [
    {"first": 1, "last": 2, "importance": 5, "keep": ["sweats like you do"]},
    {"first": 3, "last": 4, "cards": ["w1", "w2"], "importance": 5},
    {"first": 5, "last": 6, "cards": ["w3"], "importance": 4, "keep": ["Poor shiny thing"]},
]
LIE = "Harvard proved it, and the pot giggles."
WITH_A_LIE = TOLD.replace(" A glazed", f" {LIE} A glazed")
LIE_PARTS = [
    *PARTS[:2],
    {"first": 5, "last": 5, "cards": ["w1"], "importance": 5, "keep": ["the pot giggles"]},
    {"first": 6, "last": 7, "cards": ["w3"], "importance": 4},
]


def honest(user: str) -> dict[str, Any]:
    """Names every card that a part needs, and refuses what Harvard proved."""
    support = {"holes": "w1", "cooler": "w2", "glazed": "w3"}
    items = []
    for item_id, text in _script_items(user).items():
        cards = [card for word, card in support.items() if word in text]
        passes = "supported" if cards else "no_fact"
        items.append(
            {
                "id": item_id,
                "verdict": "unsupported" if "Harvard" in text else passes,
                "cards": cards,
            }
        )
    return {"items": items}


def _write(
    told: Any = TOLD, parts: Any = None, *, brief: Any = BRIEF, plan: Any = PLAN, **more: Any
) -> tuple[FinishedScript, Recorded, Recorded, Recorded]:
    teller = Recorded(
        "gamma",
        openings={"openings": OPENINGS},
        tell={"told": told},
        whole={"told": more.pop("whole", TOLD)},
        write_again=more.pop("again", {"told": TOLD}),
        repair=more.pop("repair", {"items": []}),
    )
    teller.replies["openings"] = {"openings": more.pop("openings", OPENINGS)}
    nothing: dict[str, Any] = {"items": []}
    writer = Recorded(
        "alpha",
        cards={"cards": ROWS},
        cut=parts if isinstance(parts, list) else {"parts": PARTS},
        title=more.pop("title", {"title": ""}),
        read_aloud=more.pop("read_aloud", nothing),
        missing={"sentences": []},
    )
    more = {"check": honest, "ear": nothing, **more}
    checker = Recorded("beta", pick={"choice": 1, "second": 2}, livelier={"choice": "A"}, **more)
    script = write_script(
        brief, plan, PAGES, reader=writer, writer=writer, checker=checker, teller=teller
    )
    return script, teller, writer, checker


def test_the_storyteller_tells_and_the_writer_only_cuts() -> None:
    script, teller, writer, checker = _write()
    assert teller.steps() == ["openings", "tell", "tell"]
    assert writer.steps() == ["cards", "cut"], "nothing is marked, so nothing is polished"
    assert checker.steps() == ["pick", "livelier", "check", "thread"]
    assert " ".join(s.text for s in script.sentences) == TOLD
    assert script.sentences[0].keep == ("sweats like you do",)
    assert script.sentences[1].cards == ("w1", "w2")


def test_without_a_storyteller_everything_is_as_before() -> None:
    writer = Recorded(
        "alpha",
        cards={"cards": ROWS},
        openings={"openings": OPENINGS},
        write={"sentences": [{"text": "Its wall is full of tiny holes.", "importance": 5}]},
        write_again={"sentences": [{"text": "Its wall is full of tiny holes."}]},
        read_aloud={"items": []},
    )
    checker = Recorded("beta", pick={"choice": 1}, check=honest, ear={"items": []})
    write_script(BRIEF, PLAN, PAGES, reader=writer, writer=writer, checker=checker)
    assert "write" in writer.steps() and not {"tell", "cut"} & set(writer.steps())
    assert not any(
        new in system
        for _, system, _ in writer.asked
        for new in (prompts.KEEP_ALIVE, prompts.MEND.format(language=""))
    )


def test_what_the_fact_check_takes_out_leaves_no_hole() -> None:
    gone = {"items": [{"id": "s03", "text": None}]}
    script, teller, writer, _ = _write(
        WITH_A_LIE, [{"parts": LIE_PARTS}, {"parts": PARTS}], repair=gone, brief=ROOM
    )
    assert teller.steps()[-1] == "whole" and writer.steps().count("cut") == 2
    asked = teller.asked[-1][2]
    assert prompts.HOLES in asked and LIE in asked.split(prompts.HOLES)[1]
    assert " ".join(s.text for s in script.sentences) == TOLD
    assert "repair" not in writer.steps(), "the small writer flattened what it repaired"
    assert "in your own voice" in next(s for step, s, _ in teller.asked if step == "repair")


def test_an_image_that_went_with_the_repair_is_a_hole_as_well() -> None:
    dull = {"items": [{"id": "s03", "text": "Its wall has tiny holes.", "cards": ["w1"]}]}
    _, teller, _, _ = _write(
        WITH_A_LIE, [{"parts": LIE_PARTS}, {"parts": PARTS}], repair=dull, brief=ROOM
    )
    assert teller.steps()[-1] == "whole"
    kept = {"items": [{"id": "s03", "text": "And the pot giggles.", "cards": []}]}
    _, teller, _, _ = _write(WITH_A_LIE, [{"parts": LIE_PARTS}], repair=kept, brief=ROOM)
    assert "whole" not in teller.steps(), "the joke is still there, so nothing is told again"


def test_the_whole_told_again_must_pass_the_same_fact_check() -> None:
    gone = {"items": [{"id": "s03", "text": None}]}
    cuts = [{"parts": LIE_PARTS}, {"parts": LIE_PARTS}]
    script, teller, _, _ = _write(WITH_A_LIE, cuts, repair=gone, brief=ROOM, whole=WITH_A_LIE)
    assert teller.steps()[-2:] == ["whole", "repair"]
    # The teller repeats the lie: it is taken out once more.
    assert "Harvard" not in " ".join(s.text for s in script.sentences)


# --- One idea, nothing cut in silence, and a title that fits (2 January 2027) -----------------------


def test_the_storyteller_gets_only_the_notes_of_its_one_idea() -> None:
    notes = [
        *CARDS,
        CARDS[0].model_copy(update={"card_id": "w4", "fact": "Pots are sold in Sindh"}),
    ]
    idea = Idea(title="t", spoken_line="l", first_picture="p", needs=("w1", "w2", "w3", "w9"))
    assert [c.card_id for c in notes_for(idea, notes)] == ["w1", "w2", "w3"]
    assert notes_for(idea, notes, several=True) == notes, "every promised thing needs its notes"
    assert notes_for(idea.model_copy(update={"needs": ("w1", "w9")}), notes) == notes
    own = notes[3].model_copy(update={"kind": "client"})
    assert own in notes_for(idea, [*notes[:3], own]), "the client's own facts are never left away"


def test_the_check_still_reads_every_card() -> None:
    quote = "A little water moves through the wall and dries outside."
    rows = [*ROWS, {"fact": "Water dries on the outside", "quote": quote, "source_id": "p1"}]
    want = len(world_cards(rows, PAGES))
    assert want > 3
    needs = [{**OPENINGS[0], "needs": ["w1", "w2", "w3"]}, *OPENINGS[1:]]
    teller = Recorded("gamma", openings={"openings": needs}, tell={"told": TOLD})
    writer = Recorded("alpha", cards={"cards": rows}, cut={"parts": PARTS})
    checker = Recorded(
        "beta", pick={"choice": 1, "second": 2}, livelier={"choice": "A"}, check=honest
    )
    write_script(BRIEF, PLAN, PAGES, reader=writer, writer=writer, checker=checker, teller=teller)
    told = [user for step, _, user in teller.asked if step == "tell"]
    assert "[w4]" not in told[0] and "[w4]" in told[1], "the second opening named no cards"
    assert all("[w4]" in user for step, _, user in checker.asked if step == "check")


def test_a_mended_part_keeps_what_was_not_refused() -> None:
    mended = {"items": [{"id": "s03", "text": "Maybe so, and the pot giggles.", "cards": []}]}
    script, teller, _, _ = _write(WITH_A_LIE, [{"parts": LIE_PARTS}], repair=mended, brief=ROOM)
    assert teller.steps() == ["openings", "tell", "tell", "repair"]
    assert " ".join(_texts(script).values()) == WITH_A_LIE.replace(
        LIE, "Maybe so, and the pot giggles."
    )


def _forgets(times: int) -> Any:
    """A checker that leaves the title out of its answer, so many times."""
    left = [times]

    def check(user: str) -> dict[str, Any]:
        found = honest(user)
        if left[0] > 0:
            left[0] -= 1
            found["items"] = [i for i in found["items"] if i["id"] != "title"]
        return found

    return check


def test_what_the_checker_only_forgot_is_read_again_and_not_rewritten() -> None:
    script, teller, _, checker = _write(check=_forgets(1))
    assert "repair" not in teller.steps() and checker.steps().count("check") == 2
    assert script.title == OPENINGS[0]["title"]
    assert "title" in {v.item_id for v in script.verdicts}
    never, _, _, _ = _write(check=_forgets(9))
    assert never.title == "", "without a verdict it does not pass"


def test_a_question_at_the_beginning_of_a_part_is_its_bridge() -> None:
    text = "یہ گھڑا ہے۔ تو کیا اس سے دور رہیں؟ نہیں۔ پانی ٹھنڈا رہتا ہے۔"
    rows = [{"first": 1, "last": 1}, {"first": 2, "last": 3}, {"first": 4, "last": 4}]
    out = cut(text, UR, CARDS, Recorded("alpha", cut={"parts": rows}))
    assert [s.keep for s in out] == [(), ("تو کیا اس سے دور رہیں؟",), ()]


LONG = TOLD + " And so on it goes, the old pot on its shelf." * 3
LONG_PARTS = [*PARTS, {"first": 7, "last": 9, "importance": 1}]


def test_what_is_told_again_is_never_cut_in_silence() -> None:
    gone = {"items": [{"id": "s03", "text": None}]}
    small = ROOM.model_copy(update={"target_seconds": 14})
    cuts = [{"parts": LIE_PARTS}, {"parts": LONG_PARTS}, {"parts": PARTS}]
    script, teller, _, _ = _write(WITH_A_LIE, cuts, repair=gone, brief=small, whole=LONG)
    assert teller.steps()[-2:] == ["whole", "write_again"], "too long: told shorter, not cut"
    assert " ".join(_texts(script).values()) == TOLD
    assert not any("too long" in m for m in script.messages)


def test_what_had_to_be_cut_all_the_same_is_named() -> None:
    long = LONG + " Look at yours."
    parts = [*LONG_PARTS, {"first": 10, "last": 10, "importance": 5}]
    script, _, _, _ = _write(long, [{"parts": parts}, {"parts": parts}], again={"told": long})
    assert "And so on" not in " ".join(_texts(script).values())
    assert any("Left out because the script was too long: And so on" in m for m in script.messages)


def _title_lost(user: str) -> dict[str, Any]:
    lost = '"title": "Why an old pot sweats"' not in user
    return {"items": [{"id": "title", "reason": "no ice in it"}] if lost else []}


@pytest.mark.parametrize(
    ("title", "wins"),
    [("Why an old pot sweats", True), ("The pot that Harvard loves", False), ("", False)],
)
def test_a_title_that_the_text_does_not_keep_is_replaced(title: str, wins: bool) -> None:
    script, _, writer, _ = _write(title={"title": title}, thread=_title_lost)
    assert writer.steps().count("title") == 1
    assert (script.title == title) is wins
    marked = [m.item_id for m in script.for_readers]
    assert ("title" in marked) is not wins, "one that nobody can mend goes to a person"
    assert {v.item_id: v.text for v in script.verdicts}["title"] == script.title


def test_a_text_that_does_not_fit_is_told_again_before_anything_is_cut_out() -> None:
    long = TOLD + " And so on it goes, the old pot on its shelf." * 3
    last = {"first": 7, "last": 9, "importance": 1}
    script, teller, _, _ = _write(long, [{"parts": [*PARTS, last]}, {"parts": PARTS}])
    assert teller.steps() == ["openings", "tell", "tell", "write_again"]
    assert "characters and only 180 fit" in teller.asked[-1][2]
    assert " ".join(s.text for s in script.sentences) == TOLD


@pytest.mark.parametrize(
    ("parts", "want"),
    [
        ([], [3, 3]),  # nothing usable: the words stay, in parts of three
        ([{"first": 2, "last": 3}], [1, 2, 3]),  # forgotten sentences stay in their place
        ([{"first": 1, "last": 9}, {"first": 1, "last": 3}], [3, 3]),
        ([{"first": 1, "last": 4}, {"first": 3, "last": 6}], [3, 1, 2]),
        ([{"first": "1", "last": None}, {"first": 5, "last": 2}], [3, 3]),
    ],
)
def test_whatever_the_cutter_says_no_word_is_lost_or_changed(parts: Any, want: list[int]) -> None:
    out = cut(TOLD, BRIEF, CARDS, Recorded("alpha", cut={"parts": parts}))
    assert " ".join(s.text for s in out) == TOLD
    assert [len(in_sentences(s.text)) for s in out] == want
    assert [s.sentence_id for s in out] == [f"s{n:02d}" for n in range(1, len(out) + 1)]


def test_the_cutter_cannot_name_words_or_cards_that_are_not_there() -> None:
    row = {"first": 1, "last": 2, "keep": ["a dragon", "old pot"], "cards": ["w9", "w1"]}
    first = cut(TOLD, BRIEF, CARDS, Recorded("alpha", cut={"parts": [row]}))[0]
    assert first.keep == ("old pot",) and first.cards == ("w1",)
    broken = cut(TOLD, BRIEF, CARDS, Recorded("alpha", cut="no json"))
    assert " ".join(s.text for s in broken) == TOLD


def test_urdu_sentences_keep_their_marks() -> None:
    text = "پھر دوڑ کون رہا ہے؟ الیکٹرانز۔ یہی تو ہے! قیمت 2.5 روپے ہے۔"
    assert in_sentences(text) == [
        "پھر دوڑ کون رہا ہے؟",
        "الیکٹرانز۔",
        "یہی تو ہے!",
        "قیمت 2.5 روپے ہے۔",
    ]


# --- The polish -----------------------------------------------------------------------------------

UR = BRIEF.model_copy(update={"language": "ur", "target_seconds": 30})


def _marks(*ids: str) -> dict[str, Any]:
    return {"items": [{"id": i, "reason": "hard to follow"} for i in ids]}


def _said(**texts: str) -> dict[str, Any]:
    return {"items": [{"id": i, "text": t} for i, t in texts.items()]}


def _texts(script: FinishedScript) -> dict[str, str]:
    return {s.sentence_id: s.text for s in script.sentences}


def test_only_what_is_marked_is_said_anew() -> None:
    new = _said(s01="Look at that old pot. It sweats like you do.", s02="Holes. Tiny holes.")
    script, _, writer, _ = _write(brief=UR, ear=[_marks("s02"), {"items": []}], read_aloud=new)
    assert _texts(script)["s01"].startswith("Look at this old pot")
    assert _texts(script)["s02"] == "Holes. Tiny holes."
    _, system, user = writer.asked[-1]
    assert prompts.KEEP_ALIVE in system and "[s01] sweats like you do" in user.split("Keep:")[1]


@pytest.mark.parametrize(
    ("new", "lost"),
    [
        ("A shiny pot does not do that, it is glazed.", "this is gone: Poor shiny thing"),
        ("A special part cannot do that. Poor shiny thing.", "where a name stood"),
    ],
)
def test_the_polish_takes_away_no_joke_and_no_name(new: str, lost: str) -> None:
    ear = [_marks("s03"), {"items": []}, {"items": []}, {"items": []}]
    script, _, writer, _ = _write(brief=UR, ear=ear, read_aloud=_said(s03=new))
    assert _texts(script)["s03"] == "A glazed pot cannot do that. Poor shiny thing."
    asked = [user for step, _, user in writer.asked if step == "read_aloud"]
    assert len(asked) > 1 and lost in asked[1], "the next round hears why"


def test_words_that_got_no_better_give_way_to_the_told_ones() -> None:
    tries = [_said(s02=f"Its wall is full of {'so ' * n}tiny holes.") for n in (1, 2, 3)]
    script, _, writer, checker = _write(brief=UR, ear=_marks("s02"), read_aloud=tries)
    assert writer.steps().count("read_aloud") == 3
    assert " ".join(s.text for s in script.sentences) == TOLD
    assert any("Still sounds written" in m for m in script.messages), "a person still hears of it"
    proven = {v.item_id: v.text for v in script.verdicts}
    assert proven["s02"] == _texts(script)["s02"], "and its verdict is for these very words"
    assert checker.steps().count("check") == 5


def test_what_counts_as_a_blurred_name() -> None:
    assert blurs("سولر سیل دھوپ پی جاتا ہے۔", "ایک خاص حصہ دھوپ پی جاتا ہے۔")
    assert blurs("یہ ڈی سی ہے۔", "بجلی اس شکل میں آتی ہے۔")
    assert not blurs("سولر سیل دھوپ پی جاتا ہے۔", "سولر سیل، یعنی نیلی پلیٹ، دھوپ پی جاتا ہے۔")
    assert not blurs("ایک خاص حصہ ہے۔", "یہ ایک خاص حصہ ہے۔")
    assert not blurs("یاد رکھیں۔", "ایک چیز یاد رکھیں۔")
    assert still_there("دھوپ سینک رہا ہے", "وہ دھوپ سینک رہا تھا۔")


# --- Who may tell ---------------------------------------------------------------------------------


def test_the_storyteller_is_never_of_the_checkers_company() -> None:
    writer, checker = Recorded("alpha"), Recorded("beta")
    with pytest.raises(PipelineFailure, match="different companies"):
        write_script(
            BRIEF,
            PLAN,
            PAGES,
            reader=writer,
            writer=writer,
            checker=checker,
            teller=Recorded("Beta"),
        )
    assert writer.asked == []


def test_the_setting_is_one_line_and_holds_the_choice_of_the_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VP_STORYTELLER", raising=False)
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    assert adapters.STORYTELLER == adapters.storyteller() == "google/gemini-4-carbon"
    monkeypatch.setattr(adapters, "STORYTELLER", "")
    assert adapters.storyteller() == "", "empty: text_model writes everything"
    monkeypatch.setenv("VP_STORYTELLER", "openai/gpt-6.2-sol")
    assert adapters.storyteller() == "openai/gpt-6.2-sol"
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    assert adapters.storyteller() == "", "only one key reaches every company"


def test_every_kind_of_video_reaches_the_storyteller() -> None:
    news = how_to_tell(BRIEF.model_copy(update={"style": "news"}), None)
    assert "say what happened first" in news and "it comes first" in " ".join(news.split())
    friend = how_to_tell(UR.model_copy(update={"speaking_style": "friend"}), None)
    assert "as somebody tells a friend" in friend
    assert "first person" in how_to_tell(BRIEF.model_copy(update={"presenter": "video"}), None)
    plan = PLAN.model_copy(update={"promised": 2, "things": "ways"})
    parts = [PARTS[0], {**PARTS[1], "point": 1}, {**PARTS[2], "point": 2}]
    brief = BRIEF.model_copy(update={"call_to_action": "Buy a pot"})
    script, teller, writer, _ = _write(parts=[{"parts": parts}], plan=plan, brief=brief)
    _, system, user = teller.asked[1]
    assert "promised exactly 2 ways" in system and '"point"' not in system
    assert "At the end ask for this: Buy a pot" in user
    assert prompts.POINTS in next(s for step, s, _ in writer.asked if step == "cut")
    assert [s.point for s in script.sentences] == [0, 1, 2]
    assert json.loads(script.model_dump_json())["title"]


# --- In the program ---------------------------------------------------------------------------------

TELLER = "google/gemini-4-carbon"


def _paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply: Any, teller: str = TELLER
) -> tuple[Any, list[tuple[str, str]]]:
    """The real steps through the one key, with this storyteller. Nothing leaves this computer."""
    used: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        system, user = (m["content"] for m in body["messages"])
        used.append((system, body["model"]))
        assert body["provider"]["only"]
        text = json.dumps(reply(system, user), ensure_ascii=False)
        choices = [{"message": {"content": text}}]
        return httpx.Response(
            200, json={"model": body["model"], "choices": choices, "usage": {"cost": 0.001}}
        )

    ctx = make_ctx(tmp_path, "run_stage", httpx.MockTransport(handler), monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    monkeypatch.setenv("VP_M1_MODEL", "openai/gpt-6-luna")
    monkeypatch.setenv("VP_STORYTELLER", teller)
    return ctx, used


def _storyteller_reply(system: str, user: str) -> dict[str, Any]:
    if system.startswith("A short video needs one surprise"):
        return {"openings": OPENINGS}
    if system.startswith("People love to listen to you"):
        return {"told": " ".join(text for text, _ in connected.SPOKEN)}
    if system.startswith("A script has been told"):
        count = len(user.split("Sentences:\n")[1].splitlines())
        return {"parts": [{"first": n, "last": n, "importance": 5} for n in range(1, count + 1)]}
    return connected._reply(system, user)


def test_the_storyteller_gets_its_own_model_and_the_last_look_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, used = _paid(tmp_path, monkeypatch, _storyteller_reply)
    script, research = connected._write(ctx)
    tellers = [system for system, model in used if model == TELLER]
    assert len(tellers) == 3 and all(s.startswith(("A short", "People")) for s in tellers)
    assert {m for s, m in used if s.startswith("A script has been")} == {"openai/gpt-6.2-sol"}
    # text_model stays the cheap one: shot list, editor and title use it too.
    assert adapters.STORY_REPAIRS == "openai/gpt-6.2-sol"
    verdicts = connected._evidence(ctx, script["artifacts"][0], research)
    assert verdicts and not any(v.startswith("unsupported") for v in verdicts.values())


@pytest.mark.parametrize("teller", ["anthropic/claude-opus-5.6", "nobody/knows-the-price"])
def test_a_storyteller_that_may_not_tell_stops_before_anything_is_paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, teller: str
) -> None:
    ctx, used = _paid(tmp_path, monkeypatch, _storyteller_reply, teller)
    with pytest.raises((PipelineFailure, UnknownPrice)):
        connected._write(ctx)
    assert used == []


def test_the_number_of_paid_calls_with_a_storyteller_has_a_fixed_upper_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Too long, refused, marked and lost each time."""
    lie = "Harvard proved that clay pots cure thirst."
    seen: list[str] = []

    def worst(system: str, user: str) -> dict[str, Any]:
        seen.append(system)
        data = _storyteller_reply(system, user)
        if system.startswith("People love"):
            # Too long in both tellings, and again when told as a whole.
            turn = sum(s.startswith("People love") for s in seen)
            more = {1: 30, 2: 30, 4: 20}.get(turn, 0)
            data["told"] += f" {lie}" + " On it goes, this old story of a pot." * more
        if system.startswith("The script of a video is finished, and its title"):
            data = {"title": "Another title"}
        if system.startswith("Read this script aloud"):
            tries = sum(s.startswith("Read this script") for s in seen)
            more = {
                "s01": "Harvard loves this pot.",
                "s02": f"Its wall has {'so ' * tries}tiny holes.",
            }
            data = _said(**more)
        if system.startswith(("You listen", "You watch a video once")):
            data = _marks("s01", "s02", "title")
        for item in data["items"] if system.startswith("You are a strict") else []:
            if "Harvard" in user.split(f"[{item['id']}] ", 1)[1].splitlines()[0]:
                item.update(verdict="unsupported", cards=[])
        return data

    ctx, used = _paid(tmp_path, monkeypatch, worst)
    brief = {"title": "x", "language": "ur", "script_style": "explainer", "target_duration_s": 30}
    connected._write(ctx, brief)
    by_model = {m: sum(model == m for _, model in used) for _, m in used}
    # The dear one: one for the openings, two tellings, one that is shorter, one without the holes
    # and that one shorter; three times it mends its own parts.
    # The writer: the plan, a cut after each telling, three rounds of polish, one title. The
    # checker: the two choices, the fact checks, the thread and the listener.
    assert by_model == {
        TELLER: 9,
        "openai/gpt-6.2-sol": 9,
        "anthropic/claude-haiku-5.5": 22,
        "openai/gpt-6-luna": 2,
    }


def test_another_storyteller_is_another_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else the saved script of the one before would come back."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    monkeypatch.setattr(pipeline_module, "storyteller", lambda: TELLER)
    asked: list[dict[str, Any]] = []
    for step in (adapters.ScriptStagePlan, adapters.ScriptStage):

        def watch(self: Any, request: Any, run: Any = step.execute) -> Any:
            asked.append(request.params)
            return run(self, request)

        monkeypatch.setattr(step, "execute", watch)
    connected._run(tmp_path, monkeypatch)
    assert "storyteller" not in asked[0] and asked[-1]["storyteller"] == TELLER
