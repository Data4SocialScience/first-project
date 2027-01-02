"""The first draft: two whole tellings from two different openings, and the more alive one wins.

Until 2 January 2027 there was one draft, written into a form, from the opening that covered most.
Three repairs of the instructions and of the finished text did not make a flat one alive, because
nothing better stood beside it. Here nothing is checked yet: the facts are checked afterwards, as
strictly as before, and a told text never goes into a video without that.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from vp.domain.timeline import MAX_SCREEN_WORDS
from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.check import ask_json, rows, show_cards, show_points
from vp.scripting.examples import ModelText
from vp.scripting.models import FactCard, Opening, ScriptBrief, TextModel, _Frozen
from vp.writing_marks import without_marks

OPENINGS = (
    "A short video needs one surprise that carries it. Look through the cards for it first: what "
    "does this viewer take for granted that is not so, what have they wondered about at home, what "
    "would they not have guessed? Only then write three clearly different openings, each from "
    "another surprise. For each give:\n"
    "- belief: what the viewer thinks or expects before the video, in one sentence. Somebody must "
    "really think so;\n"
    "- truth: what the cards say instead, or why it is so, in one sentence;\n"
    "- line: how one idea runs from the first words over the truth to the end, in one sentence;\n"
    "- title: promises something the cards keep and answers to what the client asked for;\n"
    "- spoken_line: the first words, at most 15. They put the viewer into a moment of their own day, "
    "where the belief is at work. No greeting, no 'in this video', no question out of a textbook;\n"
    "- first_picture, in English: one thing that really happens in that moment and that a camera "
    "can film. Nobody has to read anything in it;\n"
    "- screen_text: at most {words} words, or empty;\n"
    "- shape: one word for the kind of story.\n"
    "How a thing works, step after step, is no surprise and no opening: steps are told only as far "
    "as the surprise needs them. Neither is a table of contents. When the client asked for several "
    "things, the surprise is about all of them together, never about a single one.\n"
    "Say nothing that the cards do not hold.\n{language}\n" + prompts.DATA_RULE + "\n"
    'Shape: {{"openings": [{{"belief": "", "truth": "", "line": "", "title": "", "spoken_line": "", '
    '"first_picture": "", "screen_text": "", "shape": ""}}]}}'
)

PICK = (
    "Somebody's thumb is ready to swipe. Which of these openings makes them stay, and which is the "
    "second best? Look for the surprise: does this audience really think what 'belief' says, and do "
    "the cards prove what 'truth' says? An opening is no better because it covers more of the topic. "
    "One that can only be followed by steps or by a list is the worst. The title must still answer "
    "to what the client asked for. Take two that lead to two different videos.\n"
    + prompts.DATA_RULE
    + '\nShape: {"choice": 1, "second": 2, "why": ""}'
)

TELL = (
    "People love to listen to you. You have found something out, and one person sits in front of "
    "you who has about {seconds} seconds. Tell it to them, in one go.\n"
    "You have one opening, the one idea behind it, and notes. The notes are only what you know; "
    "nobody wants to hear them read out. Use the few that the idea needs and leave the rest.\n"
    "- Begin in the moment of the opening and stay in that world. What the thing does, it does there: "
    "to this viewer, in this house, on this phone.\n"
    "- The viewer believes something. Let them believe it for a moment, then turn it round.\n"
    "- After each thing you say, hear what they answer: 'really?', 'but how?', 'and what does that "
    "change for me?'. Go on from there. What answers nobody stays out.\n"
    "- Explain a thing only when they need it to understand the surprise, and then by what it does. "
    "Speak of things as you do at home: one is stubborn, one is always late, one does all the work and nobody thanks it. Give a "
    "hard name once, and say at once what it is for.\n"
    "- Smile once or twice, where the matter itself is funny. Not about people who suffer, not in "
    "the news, and never as if a joke were a fact.\n"
    "- Mix long and very short sentences. Nobody says the same noun in two sentences running.\n"
    "- End in the moment you began with. Now it means something else, and the viewer knows what to do "
    "or what to think the next time. No summary, no riddle, no general wisdom.\n"
    "What you must not write: 'X does this. Then Y does that. Then Z', a definition, a sentence that "
    "would fit into any video.\n"
    "Facts come from the notes alone, no stronger than they stand there: 'may' stays 'may', and "
    "what the notes do not say, you do not know. A moment you imagine is told with 'when' or 'if' or "
    "as what the viewer does, never as something that happened to somebody. What the client asked "
    "gets its answer on the way.\n"
    "About {chars} characters. Shorter is better than padded.\n{kind}\n{language}\n"
    + prompts.DATA_RULE
    + '\nShape: {{"told": ""}}'
)

_SOUND = {
    "en": "Plain spoken English. Contractions are fine.",
    "ur": (
        "Think and tell in Urdu, in Urdu letters, {who}. Do not write English first. Use the word a "
        "young person in Pakistan says at home, in a shop or on the phone, often the English one in "
        "Urdu letters. A word that you only ever read, such as استعداد, بعد ازاں or فراہمی, is the wrong "
        "one: say what happens. Say آپ to the viewer. Most sentences have fewer than twelve words."
    ),
}
_WHO = {
    "teacher": "as a teacher whom the class loves tells it, warm and clear, never like a textbook",
    "friend": "as somebody tells a friend what they have just found out",
}

LIVELIER = (
    "Two people told the same matter, A and B. Listen to both once, as this audience on a phone. To "
    "which one would you listen to the end, and tell somebody about it afterwards? Judge the whole:\n"
    "- Is there a moment that you know from your own day, and does the text stay with it?\n"
    "- Does something turn out otherwise than you thought?\n"
    "- Does each thing come out of the one before, or could parts change places?\n"
    "- Does it tell, or does it go through steps and explain terms?\n"
    "- Does the end give you something for the next time?\n"
    "Longer, fuller and more correct in every detail is no merit here; the facts are checked later. "
    "But a text that plainly claims what no card says loses.{liked}\n"
    + prompts.DATA_RULE
    + '\nShape: {{"choice": "A", "why": "", "dull_places": [""]}}'
)
_MEASURE = (
    "\nThis is the measure, a text about another matter that viewers liked. Which of the two comes "
    "nearer to it in being alive? Not in its words or its pattern:\n{spoken}"
)


class Told(_Frozen):
    """One whole telling, not cut into parts and not checked."""

    opening: Opening
    text: str


class FirstDraft(_Frozen):
    best: Told
    other: Told | None = None
    why: str = ""
    dull_places: tuple[str, ...] = ()


def _place(value: Any, most: int) -> int | None:
    whole = isinstance(value, int) and not isinstance(value, bool)
    return value - 1 if whole and 0 < value <= most else None


def _sound(brief: ScriptBrief) -> str:
    return _SOUND[brief.language].format(who=_WHO[brief.speaking_style])


def two_openings(
    brief: ScriptBrief,
    aim: str,
    cards: Sequence[FactCard],
    writer: TextModel,
    checker: TextModel,
) -> list[Opening]:
    """The best opening first, then another one. One alone when the writer gave only one."""
    system = OPENINGS.format(words=MAX_SCREEN_WORDS[brief.language], language=_sound(brief))
    found = ask_json(writer, "openings", system, f"{aim}\nCards:\n{show_points(cards)}")
    given = [
        Opening(**{key: without_marks(str(row.get(key) or "")) for key in Opening.model_fields})
        for row in rows(found, "openings")
        if row.get("title") and row.get("spoken_line")
    ]
    if not given:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "No usable opening was written", {})
    if len(given) == 1:
        return given
    listing = "\n".join(f"{n}. {o.model_dump_json()}" for n, o in enumerate(given, start=1))
    shown = f"{aim}\nCards:\n{show_cards(cards)}\n\nOpenings:\n{listing}"
    picked = ask_json(checker, "pick", PICK, shown)
    first = _place(picked.get("choice"), len(given)) or 0
    second = _place(picked.get("second"), len(given))
    if second is None or second == first:
        second = next(n for n in range(len(given)) if n != first)
    return [given[first], given[second]]


def tell(
    brief: ScriptBrief,
    aim: str,
    opening: Opening,
    cards: Sequence[FactCard],
    writer: TextModel,
    liked: ModelText | None,
    kind: str = "",
) -> Told:
    """The whole script as one running speech. No form, no card numbers, no importance."""
    system = TELL.format(
        seconds=round(brief.target_seconds),
        chars=round(brief.target_seconds * brief.chars_per_second),
        kind=f"{prompts.STYLE[brief.style]}\n{kind}".strip(),
        language=_sound(brief),
    )
    if liked:
        notes, spoken = "\n".join(f"- {n}" for n in liked.notes), "\n".join(liked.spoken)
        system += f"\n\n{prompts.LIKED.format(notes=notes, spoken=spoken)}"
    idea = opening.model_dump_json(exclude={"screen_text", "shape"})
    asked = f"Request: {brief.request}\n{aim}\nOpening: {idea}\nNotes:\n{show_points(cards)}"
    text = ask_json(writer, "tell", system, asked).get("told")
    spoken_text = " ".join(without_marks(text).split()) if isinstance(text, str) else ""
    if not spoken_text:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Nothing was told", {})
    return Told(opening=opening, text=spoken_text)


def first_draft(
    brief: ScriptBrief,
    aim: str,
    cards: Sequence[FactCard],
    writer: TextModel,
    checker: TextModel,
    liked: ModelText | None = None,
    kind: str = "",
) -> FirstDraft:
    """Two openings, both told to the end, and a model of another company takes the livelier one."""
    if writer.company.strip().lower() == checker.company.strip().lower():
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "The writer and the checker must come from different companies",
            {"company": writer.company},
        )
    told = [
        tell(brief, aim, opening, cards, writer, liked, kind)
        for opening in two_openings(brief, aim, cards, writer, checker)
    ]
    if len(told) == 1:
        return FirstDraft(best=told[0])
    measure = _MEASURE.format(spoken="\n".join(liked.spoken)) if liked else ""
    both = "\n\n".join(f"{name}:\n{one.text}" for name, one in zip("AB", told, strict=True))
    shown = f"{aim}\nCards:\n{show_points(cards)}\n\n{both}"
    judged = ask_json(checker, "livelier", LIVELIER.format(liked=measure), shown)
    best = 1 if str(judged.get("choice") or "").strip().upper() == "B" else 0
    places = judged.get("dull_places")
    return FirstDraft(
        best=told[best],
        other=told[1 - best],
        why=str(judged.get("why") or ""),
        dull_places=tuple(str(p) for p in places if p) if isinstance(places, list) else (),
    )
