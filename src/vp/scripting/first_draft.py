"""The first draft: two whole tellings from two different openings, and the more alive one wins.

Until 2 January 2027 there was one draft, written into a form, from the opening that covered most.
Three repairs of the instructions and of the finished text did not make a flat one alive, because
nothing better stood beside it. On that day the same notes and the same instructions gave texts that
were alive from two stronger writers, and not from the one who wrote everything before. So a
stronger writer tells, and the other one cuts and repairs. Nothing is checked here: the facts are
checked afterwards, as strictly as before, and a told text never goes into a video without that.
"""

# Urdu letters and marks look like Latin ones to the linter.
# ruff: noqa: RUF001

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Any

from vp.domain.timeline import MAX_SCREEN_WORDS
from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.check import ask_json, names, rows, show_cards, show_points
from vp.scripting.examples import ModelText
from vp.scripting.models import FactCard, Opening, ScriptBrief, Sentence, TextModel, _Frozen
from vp.scripting.spoken import plain_words
from vp.writing_marks import without_marks

OPENINGS = (
    "A short video needs one surprise that carries it. " + prompts.CLIENTS_POINT + "\n"
    "Look through the cards for the surprise first, one that serves this point: what "
    "does this viewer take for granted that is not so, what have they wondered about at home, what "
    "would they not have guessed? Only then write three clearly different openings, each from "
    "another surprise. For each give:\n"
    "- belief: what the viewer thinks or expects before the video, in one sentence. Somebody must "
    "really think so;\n"
    "- truth: what the cards say instead, or why it is so, in one sentence;\n"
    "- line: how one idea runs from the first words over the truth to the end, in one sentence;\n"
    "- needs: the ids of the cards that this one idea needs, usually three to six. They belong "
    "together: each is a reason for the truth, an example of it, or what it changes for the viewer. "
    "An interesting card about another matter stays out;\n"
    "- title: names this one idea and promises what its cards keep, no more;\n"
    "- spoken_line: the first words, at most 15. They put the viewer into a moment of their own day, "
    "where the belief is at work. No greeting, no 'in this video', no question out of a textbook;\n"
    "- first_picture, in English: " + prompts.ONE_MOMENT + ";\n"
    "- screen_text: at most {words} words, or empty;\n"
    "- shape: one word for the kind of story.\n"
    "How a thing works, step after step, is no surprise and no opening: steps are told only as far "
    "as the surprise needs them. Neither is a table of contents. But when the client asks how or why "
    "something works, the surprise leads into the workings, 'line' runs through them from cause to "
    "effect, and 'needs' holds every card that explains them.\n"
    "A wide request, such as 'what AI does to society', has room for ten videos, and a minute holds "
    "one. Then take one idea out of it, the one that touches this viewer most and that the cards "
    "carry best, and let the title name that idea and not the wide topic. The promise below only "
    "says where the client is heading; do not go through its parts. But when the client asked for a "
    "number of things, or named the things, every one of them belongs: then the surprise is about "
    "all of them together, never about a single one.\n"
    "Some cards say what kind of page they come from. " + prompts.BY_PAGE + " So no idea may "
    "stand on such a figure or success.\n"
    "Say nothing that the cards do not hold.\n{language}\n" + prompts.DATA_RULE + "\n"
    'Shape: {{"openings": [{{"belief": "", "truth": "", "line": "", "needs": [""], "title": "", "spoken_line": "", '
    '"first_picture": "", "screen_text": "", "shape": ""}}]}}'
)

PICK = (
    prompts.CLIENTS_POINT + "\nAn opening that turns the video into something else is never chosen "
    "while another one serves the client's point.\n"
    "Somebody's thumb is ready to swipe. Which of these openings makes them stay, and which is the "
    "second best? Look for the surprise: does this audience really think what 'belief' says, and do "
    "the cards prove what 'truth' says? An opening is no better because it covers more of the topic. "
    "One that can only be followed by steps or by a list is the worst. So is one whose title "
    "promises more than its 'line' tells: a wide title over one small story. Look at the cards under "
    "'needs' too: do they belong to this one idea, and are they enough for a minute? The client must "
    "find their request in it, but one idea out of a wide request is right, and no fault. "
    "Take two that lead to two different videos.\n"
    + prompts.DATA_RULE
    + '\nShape: {"choice": 1, "second": 2, "why": ""}'
)

TELL = (
    "People love to listen to you. You have found something out, and one person sits in front of "
    "you who has about {seconds} seconds. Tell it to them, in one go.\n"
    "You have one opening, the one idea behind it, and notes. The notes are only what you know; "
    "nobody wants to hear them read out. Use the few that the idea needs and leave the rest: a good "
    "note about another matter stays out, and nobody misses it.\n"
    "- Begin in the moment of the opening and stay in that world. What the thing does, it does there: "
    "to this viewer, in this house, on this phone.\n"
    "- The viewer believes something. Let them believe it for a moment, then turn it round.\n"
    "- After each thing you say, hear what they answer: 'really?', 'but how?', 'and what does that "
    "change for me?'. Go on from there. What answers nobody stays out.\n"
    "- Explain a thing only when they need it to understand the surprise, and then by what it does. "
    "Speak of things as you do at home: one is stubborn, one is always late, one does all the work and nobody thanks it. Give a "
    "hard name once, and say at once what it is for.\n"
    "- " + prompts.HOW_IT_WORKS + "\n"
    "- Smile once or twice, where the matter itself is funny. Not about people who suffer, not in "
    "the news, and never as if a joke were a fact.\n"
    "- Mix long and very short sentences. Nobody says the same noun in two sentences running.\n"
    "- End in the moment you began with. Now it means something else, and the viewer knows what to do "
    "or what to think the next time. No summary, no riddle, no general wisdom.\n"
    "What you must not write: 'X does this. Then Y does that. Then Z', a definition, a sentence that "
    "would fit into any video, or 'two things' when you then tell only one.\n"
    "Facts come from the notes alone, no stronger than they stand there: 'may' stays 'may', and "
    "what the notes do not say, you do not know. A moment you imagine is told with 'when' or 'if' or "
    "as what the viewer does, never as something that happened to somebody. What the client asked "
    "gets its answer on the way.\n"
    "Some notes say what kind of page they come from. " + prompts.BY_PAGE + " "
    "What somebody says about themselves is what they say, and what somebody earned or reached is "
    "their case and no promise to the viewer. A sum or a deed from a note that is years old is told "
    "with its year, or not at all. When a real person in the notes fits, tell of that one properly: who, "
    "where, what they did and what came of it. When the notes say what goes wrong or what it takes, say "
    "plainly the one thing of it that helps this viewer most.\n"
    "About {chars} characters, never more than {most}. Shorter is better than padded.\n"
    "What follows says what kind of video it is. Where it asks for something else than the above, it "
    "comes first.\n{kind}\n{language}\n" + prompts.DATA_RULE + '\nShape: {{"told": ""}}'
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
    "- Does the viewer come away with what the client wanted them to, or with something else? "
    "The one that misses it loses.\n"
    "- Does it stay with the one idea of its title to the end, and give what the title promises? "
    "A part about another matter is where people leave, however interesting it is.\n"
    "- Does it tell, or does it go through steps and explain terms?\n"
    "- Does the end give you something for the next time?\n"
    "- When the client asked how or why something works: could you explain it to somebody "
    "afterwards? A text that is only amusing and leaves that out loses, however alive it is.\n"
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


class Idea(Opening):
    """An opening with the ids of the cards that its one idea needs."""

    needs: tuple[str, ...] = ()


FEWEST_NOTES = 3


def notes_for(
    opening: Opening, cards: Sequence[FactCard], *, several: bool = False
) -> Sequence[FactCard]:
    """The cards of the one idea. Whoever gets them all tells of them all (2 January 2027).

    All of them when the client asked for a number of things, or when too few were named. What the
    client says about themselves is never left away. The fact check always reads every card.
    """
    named = set(getattr(opening, "needs", ()))
    if several or sum(c.card_id in named for c in cards) < FEWEST_NOTES:
        return cards
    return [c for c in cards if c.card_id in named or c.kind != "world"]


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
) -> list[Idea]:
    """The best opening first, then another one. One alone when the writer gave only one."""
    system = OPENINGS.format(words=MAX_SCREEN_WORDS[brief.language], language=_sound(brief))
    aim = f"Request: {brief.request}\n{aim}"
    found = ask_json(writer, "openings", system, f"{aim}\nCards:\n{show_points(cards)}")
    given = [
        Idea(
            **{key: without_marks(str(row.get(key) or "")) for key in Opening.model_fields},
            needs=names(row.get("needs")),
        )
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


def how_to_tell(
    brief: ScriptBrief, liked: ModelText | None, model: ModelText | None = None, kind: str = ""
) -> str:
    """The same words for every writer. `model` stands in where the liked text may not be shown."""
    chars = round(brief.target_seconds * brief.chars_per_second)
    if brief.presenter != "none":
        kind += (
            "\nSomebody tells it on screen: in the first person, with natural places to breathe."
        )
    system = TELL.format(
        seconds=round(brief.target_seconds),
        chars=chars,
        most=round(chars * 1.1),
        kind=f"{prompts.STYLE[brief.style]}\n{kind}".strip(),
        language=_sound(brief),
    )
    shown = liked or model
    if shown:
        notes, spoken = "\n".join(f"- {n}" for n in shown.notes), "\n".join(shown.spoken)
        other = prompts.MODEL_LIST if shown.several else prompts.MODEL_TEXT
        system += f"\n\n{(prompts.LIKED if liked else other).format(notes=notes, spoken=spoken)}"
    return system


def what_to_tell(
    brief: ScriptBrief, aim: str, opening: Opening, cards: Sequence[FactCard], more: str = ""
) -> str:
    idea = opening.model_dump_json(exclude={"screen_text", "shape", "needs"})
    end = f"\nAt the end ask for this: {brief.call_to_action}" if brief.call_to_action else ""
    return (
        f"Request: {brief.request}\n{aim}\nOpening: {idea}{end}\nNotes:\n{show_points(cards)}{more}"
    )


def tell(writer: TextModel, system: str, asked: str, step: str = "tell") -> str:
    """The whole script as one running speech. No form, no card numbers, no importance."""
    text = ask_json(writer, step, system, asked).get("told")
    spoken = " ".join(without_marks(text).split()) if isinstance(text, str) else ""
    if not plain_words(spoken):
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "Nothing was told", {})
    # Nobody knows how long a voice waits at a semicolon.
    return re.sub(r"\s*؛\s*", "۔ ", spoken)


_ENDS = re.compile(r"(?:[۔؟?!…]+|\.(?!\d))[\"'”’»)]*\s*")
MOST_IN_A_PART = 3


def in_sentences(text: str) -> list[str]:
    """Every sentence with its own end mark. Joined with a space they are the text again."""
    out, start = [], 0
    for end in _ENDS.finditer(text):
        out.append(text[start : end.end()].strip())
        start = end.end()
    return [s for s in [*out, text[start:].strip()] if plain_words(s)]


_ON_CAMERA = {
    "none": "Set on_camera to false.",
    "video": "A presenter speaks on screen in some parts: set on_camera to true for stretches of at "
    "least four seconds.",
    "photo": "A presenter speaks on screen in short parts: set on_camera to true for stretches of "
    "five to fifteen seconds.",
}
CUT = (
    "A script has been told and is finished. You only say which of its sentences belong together. "
    "Change no word; you give numbers and never the text.\n"
    "A part is one thought: one to three sentences that follow each other. A question and its answer, a statement and the joke about it, a reaction and what it "
    "reacts to stay in one part. Every sentence is in exactly one part, in the order told.\n"
    "For each part give: the first and the last sentence; the cards that prove what it states, none when "
    "it states nothing; an importance from 1 (can go) to 5 (the video fails without it, or the next "
    "part cannot be understood without it); a short tone word; the words to stress; and under 'keep' the "
    "few words, copied letter by letter, that hold an image, a joke, a reaction, the turn of the "
    "story or the bridge from the part before. Most parts have one at most, many have none."
    "\n{presenter}\n{points}\n"
    + prompts.DATA_RULE
    + '\nShape: {{"parts": [{{"first": 1, "last": 2, "cards": [""], "importance": 3, "tone": "", '
    '"stress": [""], "keep": [""], "on_camera": false, "point": 0}}]}}'
)


def _ranges(given: Sequence[Mapping[str, Any]], count: int) -> list[tuple[int, int, int | None]]:
    """(first, last, which row) without gaps or overlaps, whatever the reply says."""
    out: list[tuple[int, int, int | None]] = []
    at = 0

    def add(first: int, last: int, row: int | None) -> None:
        for start in range(first, last + 1, MOST_IN_A_PART):
            out.append((start, min(start + MOST_IN_A_PART - 1, last), row))

    for number, row in enumerate(given):
        first, last = _place(row.get("first"), count), _place(row.get("last"), count)
        if first is None or last is None or last < max(first, at):
            continue
        if first > at:
            add(at, first - 1, None)  # forgotten: it stays in the script, without cards
        add(max(first, at), last, number)
        at = last + 1
    if at < count:
        add(at, count - 1, None)
    return out


def _bridge(part: str) -> tuple[str, ...]:
    """A question at the beginning of a part is what the viewer asks there. Without it the part
    begins out of nothing, and the polish had taken such a question away (2 January 2027)."""
    first = in_sentences(part)[:1]
    return tuple(s for s in first if s != part and s.endswith(("؟", "?")))


def cut(
    text: str,
    brief: ScriptBrief,
    cards: Sequence[FactCard],
    helper: TextModel,
    *,
    several: bool = False,
) -> list[Sentence]:
    """The told text in parts. Code puts the words in, so the helper cannot change one."""
    lines = in_sentences(text)
    system = CUT.format(
        presenter=_ON_CAMERA[brief.presenter], points=prompts.POINTS if several else ""
    )
    numbered = "\n".join(f"{n}. {line}" for n, line in enumerate(lines, start=1))
    asked = f"Cards:\n{show_points(cards)}\n\nSentences:\n{numbered}"
    try:
        given = rows(ask_json(helper, "cut", system, asked), "parts")
    except PipelineFailure as exc:
        if exc.failure_type != FailureType.INTEGRITY_FAILED:
            raise
        given = []  # the telling is paid and stands; the parts then have no importance of their own
    known = {card.card_id for card in cards}
    out: list[Sentence] = []
    for first, last, number in _ranges(given, len(lines)):
        row = given[number] if number is not None else {}
        part = " ".join(lines[first : last + 1])
        importance, point = row.get("importance"), row.get("point")

        def those(key: str, row: Mapping[str, Any] = row, part: str = part) -> tuple[str, ...]:
            return tuple(w for w in map(without_marks, names(row.get(key))) if w and w in part)

        out.append(
            Sentence(
                sentence_id=f"s{len(out) + 1:02d}",
                text=part,
                cards=tuple(c for c in names(row.get("cards")) if c in known),
                importance=min(max(importance, 1), 5) if isinstance(importance, int) else 4,
                tone=str(row.get("tone") or ""),
                stress=those("stress"),
                keep=tuple(dict.fromkeys([*those("keep"), *_bridge(part)])),
                on_camera=bool(row.get("on_camera")),
                point=point
                if isinstance(point, int) and not isinstance(point, bool) and point > 0
                else 0,
            )
        )
    return out


# "A special part", "that thing", "in this form": what a name became when a listener found it hard.
_VAGUE = {"خاص", "اس", "اسی", "کسی", "ایک", "special", "certain", "this", "that"}
_THING = {
    "چیز",
    "حصہ",
    "حصے",
    "شے",
    "شکل",
    "مادہ",
    "مادے",
    "مٹیریل",
    "thing",
    "part",
    "form",
    "material",
}
# "One thing: ..." only calls for attention.
_SAID = {("ایک", "چیز")}


def _vague_names(text: str) -> set[tuple[str, str]]:
    pairs = pairwise(word.lower() for word in plain_words(text))
    return {(a, b) for a, b in pairs if a in _VAGUE and b in _THING} - _SAID


def blurs(old: str, new: str) -> bool:
    """The new words say "a special part" where the old ones said a name."""
    return bool(_vague_names(new) - _vague_names(old))


def still_there(phrase: str, text: str) -> bool:
    """At least half of its words: another ending or order is no loss."""
    have, words = set(plain_words(text)), plain_words(phrase)
    return not words or 2 * sum(w in have for w in words) >= len(words)


def what_it_lost(old: Sentence, new: str) -> str:
    """Why new words may not take the place of the told ones, or nothing."""
    if blurs(old.text, new):
        return "it says 'a thing' or 'a special part' where a name stood"
    gone = [phrase for phrase in old.keep if not still_there(phrase, new)]
    return f"this is gone: {'; '.join(gone)}" if gone else ""


def first_draft(
    brief: ScriptBrief,
    aim: str,
    cards: Sequence[FactCard],
    writer: TextModel,
    checker: TextModel,
    liked: ModelText | None = None,
    system: str = "",
    more: str = "",
    *,
    several: bool = False,
) -> FirstDraft:
    """Two openings, both told to the end, and a model of another company takes the livelier one."""
    if writer.company.strip().lower() == checker.company.strip().lower():
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "The writer and the checker must come from different companies",
            {"company": writer.company},
        )
    how = system or how_to_tell(brief, liked)
    told: list[Told] = []
    unusable: PipelineFailure | None = None
    for opening in two_openings(brief, aim, cards, writer, checker):
        try:
            notes = notes_for(opening, cards, several=several)
            text = tell(writer, how, what_to_tell(brief, aim, opening, notes, more))
        except PipelineFailure as exc:  # one good telling is enough to go on with
            if exc.failure_type != FailureType.INTEGRITY_FAILED:
                raise
            unusable = exc
        else:
            told.append(Told(opening=opening, text=text))
    if not told and unusable:
        raise unusable
    if len(told) == 1:
        return FirstDraft(best=told[0])
    measure = _MEASURE.format(spoken="\n".join(liked.spoken)) if liked else ""
    both = "\n\n".join(
        f"{name}, title: {one.opening.title}\n{one.text}"
        for name, one in zip("AB", told, strict=True)
    )
    shown = f"Request: {brief.request}\n{aim}\nCards:\n{show_points(cards)}\n\n{both}"
    judged = ask_json(checker, "livelier", LIVELIER.format(liked=measure), shown)
    best = 1 if str(judged.get("choice") or "").strip().upper() == "B" else 0
    places = judged.get("dull_places")
    return FirstDraft(
        best=told[best],
        other=told[1 - best],
        why=str(judged.get("why") or ""),
        dull_places=tuple(str(p) for p in places if p) if isinstance(places, list) else (),
    )
