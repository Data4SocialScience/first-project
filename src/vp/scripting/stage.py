"""From a client's request and saved pages to a checked script.

Order: facts, opening, writing, check, repair, reading aloud, check. The stage calls no
search and holds no key; it gets saved pages and two models.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from vp.domain.timeline import MAX_SCREEN_WORDS
from vp.failures import FailureType, PipelineFailure
from vp.scripting import prompts
from vp.scripting.cards import client_cards, world_cards
from vp.scripting.check import (
    NO_VERDICT,
    ask_json,
    check_all,
    check_items,
    names,
    rows,
    show_cards,
    show_points,
)
from vp.scripting.ear import heard, repeated, together, written_for_readers
from vp.scripting.examples import SPOKEN_NAMES, ModelText, copied, liked_text, model_text
from vp.scripting.first_draft import (
    cut,
    first_draft,
    how_to_tell,
    notes_for,
    still_there,
    tell,
    what_it_lost,
    what_to_tell,
)
from vp.scripting.length import cut_to_length, settle_presenter, spoken_seconds, too_long
from vp.scripting.models import (
    FactCard,
    FinishedScript,
    Opening,
    Page,
    Plan,
    Refusal,
    ScriptBrief,
    Sentence,
    TextModel,
    Verdict,
)
from vp.scripting.promise import (
    WORDS,
    counts_off,
    in_order,
    like_a_list,
    promised_by,
    told,
    with_number,
)
from vp.scripting.research import (
    FIRST_SEARCHES,
    Notes,
    all_cards,
    rests_on_one_page,
    short_searches,
    stories,
    unused_strengths,
)
from vp.scripting.thread import first_look, jumps
from vp.source_gate import sourced_material_failure
from vp.writing_marks import without_marks

REPAIR_ROUNDS = 2
# How often marked sentences are said anew before a person is asked. Each round is fact-checked.
POLISHES = 3
SHORT_NOTICE = 0.85
REFUSED_LATE = "the fact check refused this when it read the script again: "


def research_size(target_seconds: float) -> tuple[int, int, int]:
    """Questions, pages and characters per page. A short video pays for less research."""
    if target_seconds <= 75:
        return 3, 4, 5_000
    if target_seconds <= 150:
        return 5, 6, 8_000
    return 8, 8, 12_000


def understand(brief: ScriptBrief, planner: TextModel) -> Plan:
    count, _, _ = research_size(brief.target_seconds)
    data = ask_json(
        planner,
        "understand",
        prompts.UNDERSTAND.format(count=count, searches=FIRST_SEARCHES),
        f"Request: {brief.request}\nType: {brief.style}\nLanguage: {brief.language}\n"
        f"Seconds: {brief.target_seconds:g}\nAudience given: {brief.audience or 'not given'}\n"
        f"Client facts: {json.dumps(brief.client_facts, ensure_ascii=False)}",
    )
    questions = names(data.get("questions"))[:count]
    if not questions:
        raise PipelineFailure(
            FailureType.INTEGRITY_FAILED, "The plan holds no research question", {}
        )
    subject = " ".join(str(data.get("subject") or "").split())
    promised, things = promised_by(brief.request, data.get("promised"), data.get("things"))
    return Plan(
        audience=brief.audience or str(data.get("audience") or ""),
        promise=str(data.get("promise") or ""),
        tone=str(data.get("tone") or ""),
        questions=questions,
        searches=short_searches(data.get("searches"), FIRST_SEARCHES),
        assumptions=names(data.get("assumptions")),
        subject=SPOKEN_NAMES.get(subject, subject),
        promised=promised,
        things=things,
    )


def _pages_with_cards(cards: Sequence[FactCard]) -> int:
    return len({card.source_id for card in cards})


def collect_cards(
    brief: ScriptBrief,
    plan: Plan,
    pages: Sequence[Page],
    reader: TextModel,
    notes: Notes | None = None,
) -> list[FactCard]:
    """Client cards from the client only, world cards from pages with a quote that is there.

    `notes`: the first round of the better research. Then every page is read, not only the first.
    """
    own = client_cards(brief.client_facts)
    if brief.style == "marketing" and not own:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "Tell us at least one fact about your product, for example what it does or costs.",
            {"style": brief.style},
        )
    failure = sourced_material_failure(
        [
            {
                "identifier": p.identifier,
                "url": p.url,
                "content": p.text,
                "publication_date": p.publication_date,
            }
            for p in pages
        ],
        script_style=brief.style,
        time_sensitive=brief.time_sensitive,
    )
    if failure:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "We found fewer than two independent sources for this topic. "
            "Try a broader topic, or add your own facts.",
            {"style": brief.style, "pages": len(pages), "cause": failure},
        )
    if not pages:
        return own
    if notes is not None:
        world = all_cards(brief, plan, pages, notes, reader)
        if brief.style != "marketing" and _pages_with_cards(world) < 2:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "The sources hold too few facts that we can prove. Try a broader topic.",
                {"cards": len(world), "pages": len(pages)},
            )
        return own + world
    questions, page_limit, char_limit = research_size(brief.target_seconds)
    count, wanted = questions * 4, ""
    if plan.promised:
        # A page with a list holds only two or three of its things in the first 5,000 characters.
        page_limit, char_limit = max(page_limit, 6), max(char_limit, 8_000)
        count = max(count, plan.promised * 3)
        wanted = (
            f"The video promises {plan.promised} {plan.things}. Collect cards about at least "
            f"{plan.promised + 1} different ones, and for each what a person does and what it "
            "needs or brings.\n"
        )
    used = [p.model_copy(update={"text": p.text[:char_limit]}) for p in pages[:page_limit]]
    system = prompts.CARDS.format(count=count)
    user = (
        f"Subject: {plan.subject or brief.request}\n{wanted}Questions:\n"
        + "\n".join(plan.questions)
        + "\n\n"
        + "\n\n".join(f"[{p.identifier}] {p.title}\n{p.text}" for p in used)
    )
    given = rows(ask_json(reader, "cards", system, user), "cards")
    world = world_cards(given, used)
    if brief.style != "marketing" and _pages_with_cards(world) < 2:
        # The search is paid already, so the pages are read once more before the video stops.
        have = {card.source_id for card in world}
        missing = ", ".join(p.identifier for p in used if p.identifier not in have)
        more = prompts.CARDS_AGAIN.format(pages=missing)
        given += rows(ask_json(reader, "cards", system, f"{user}\n\n{more}"), "cards")
        world = world_cards(given, used)
    if brief.style != "marketing" and _pages_with_cards(world) < 2:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "The sources hold too few facts that we can prove. Try a broader topic.",
            {"cards": len(world), "cards_given": len(given), "pages": len(used)},
        )
    return own + world


def _aim(brief: ScriptBrief, plan: Plan) -> str:
    aim = f"Audience: {plan.audience}\nPromise: {plan.promise}"
    if plan.subject:
        aim += f"\nName of the subject: {plan.subject}"
    if plan.promised:
        word = WORDS[brief.language][plan.promised]
        aim += (
            f"\nThe client promises the viewer {plan.promised} {plan.things}. The title says so, "
            f"with the number as a word: {word}"
        )
    # The planner's tone ("balanced and informative" for video 2) would speak against the friend.
    return aim if brief.speaking_style == "friend" else f"{aim}\nTone: {plan.tone}"


def _whereto(notes: Notes | None) -> str:
    """Where the video ends is settled before its first line is written."""
    text = f"\nAfter the video the viewer can: {notes.goal}" if notes and notes.goal else ""
    if notes and notes.link:
        text += f"\nThis may lead from one point to the next, if the cards carry it: {notes.link}"
    return text


def _opening(
    brief: ScriptBrief,
    plan: Plan,
    cards: Sequence[FactCard],
    writer: TextModel,
    checker: TextModel,
    notes: Notes | None = None,
) -> Opening:
    aim = f"{_aim(brief, plan)}{_whereto(notes)}\nCards:\n"
    language = prompts.how_to_speak(brief.language, brief.speaking_style)
    found = ask_json(
        writer,
        "openings",
        prompts.OPENINGS.format(language=language, words=MAX_SCREEN_WORDS[brief.language]),
        aim + show_points(cards),
    )
    openings = [
        Opening(**{key: without_marks(str(row.get(key) or "")) for key in Opening.model_fields})
        for row in rows(found, "openings")
        if row.get("title") and row.get("spoken_line")
    ]
    if not openings:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "No usable opening was written", {})
    if len(openings) == 1:
        return openings[0]
    listing = "\n".join(
        f"{n}. {o.title} | {o.spoken_line} | {o.first_picture} | {o.screen_text} | line: {o.line}"
        for n, o in enumerate(openings, start=1)
    )
    shown = f"{aim}{show_cards(cards)}\n\nOpenings:\n{listing}"
    picked = ask_json(checker, "pick", prompts.PICK.format(), shown)
    choice = picked.get("choice")
    return openings[choice - 1 if isinstance(choice, int) and 0 < choice <= len(openings) else 0]


def _point(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _spoken(text: str) -> str:
    """Without writing marks, and a full stop for ؛: nobody knows how long a voice waits there."""
    return " ".join(re.sub(r"\s*؛\s*", "۔ ", without_marks(text)).split())  # noqa: RUF001


def _sentences(data: Mapping[str, Any]) -> list[Sentence]:
    out: list[Sentence] = []
    for row in rows(data, "sentences"):
        text = _spoken(str(row.get("text") or ""))
        if not text:
            continue
        importance = row.get("importance")
        out.append(
            Sentence(
                sentence_id=f"s{len(out) + 1:02d}",
                text=text,
                cards=names(row.get("cards")),
                importance=min(max(importance, 1), 5) if isinstance(importance, int) else 3,
                tone=str(row.get("tone") or ""),
                stress=tuple(
                    w for w in map(without_marks, names(row.get("stress"))) if w and w in text
                ),
                on_camera=bool(row.get("on_camera")),
                point=_point(row.get("point")),
            )
        )
    if not out:
        raise PipelineFailure(FailureType.INTEGRITY_FAILED, "The script holds no sentence", {})
    return out


def _with_text(sentence: Sentence, text: str, cards: tuple[str, ...] | None = None) -> Sentence:
    return sentence.model_copy(
        update={
            "text": text,
            "cards": sentence.cards if cards is None else cards,
            "stress": tuple(word for word in sentence.stress if word in text),
            "keep": tuple(phrase for phrase in sentence.keep if still_there(phrase, text)),
        }
    )


def _with_models(system: str, model: ModelText | None, liked: ModelText | None) -> str:
    """`model` shows the kind of script that is asked for, `liked` how a good one is told."""
    kind = prompts.MODEL_LIST if model and model.several else prompts.MODEL_TEXT
    for how, text in ((kind, model), (prompts.LIKED, liked)):
        if text:
            notes, spoken = "\n".join(f"- {n}" for n in text.notes), "\n".join(text.spoken)
            system += f"\n\n{how.format(notes=notes, spoken=spoken)}"
    return system


class _Draft:
    """The script while it changes: title, screen text and sentences share one check."""

    def __init__(
        self, opening: Opening, sentences: list[Sentence], plan: Plan, language: str
    ) -> None:
        self.extra = {"title": opening.title, "screen": opening.screen_text}
        self.sentences = sentences
        self.plan, self.language = plan, language
        self.said = plan.promised
        self.verdicts: tuple[Verdict, ...] = ()
        # What the last fact check that read these very words had against them, or nothing.
        self.against: dict[tuple[str, str], str] = {}
        # What a second model was asked and gave no usable answer to.
        self.unjudged: list[str] = []

    def look(self, failing: list[Refusal]) -> list[Refusal]:
        """Remember what this check said about each text it read."""
        reasons = {r.item_id: r.reason for r in failing}
        self.against |= {item: reasons.get(item[0], "") for item in self.items().items()}
        return failing

    def refused_and_kept(self) -> list[Refusal]:
        """Nothing that the fact check refused last may go to the voice without a word."""
        return [
            Refusal(item_id=key, text=text, reason=f"{REFUSED_LATE}{reason}")
            for key, text in self.items().items()
            if (reason := self.against.get((key, text)))
        ]

    def say_the_number(self) -> str:
        """The number that is announced is the number that is told. Returns a word for the checker."""
        count = told(self.sentences) if self.plan.promised else 0
        if not count:
            return ""

        def said(text: str) -> str:
            return with_number(text, self.plan.things, self.said, count, self.language)

        self.extra = {key: said(text) for key, text in self.extra.items()}
        self.sentences = [
            s if (new := said(s.text)) == s.text else _with_text(s, new) for s in self.sentences
        ]
        self.said = count if count in WORDS[self.language] else self.said
        return prompts.COUNTED.format(told=count, things=self.plan.things)

    def items(self) -> dict[str, str]:
        extra = {key: text for key, text in self.extra.items() if text}
        return extra | {s.sentence_id: s.text for s in self.sentences}

    def replace(self, item_id: str, text: str, cards: tuple[str, ...] | None = None) -> None:
        text = _spoken(text)
        if item_id in self.extra:
            self.extra[item_id] = text
        elif not text:
            self.sentences = [s for s in self.sentences if s.sentence_id != item_id]
        else:
            self.sentences = [
                _with_text(s, text, cards) if s.sentence_id == item_id else s
                for s in self.sentences
            ]


def write_script(
    brief: ScriptBrief,
    plan: Plan,
    pages: Sequence[Page],
    *,
    reader: TextModel,
    writer: TextModel,
    checker: TextModel,
    notes: Notes | None = None,
    teller: TextModel | None = None,
) -> FinishedScript:
    """Write, check and repair. A sentence that no quote supports never leaves this function.

    `teller`: a stronger model that tells the whole text, twice, and once more when the fact check
    left a gap. `writer` then only cuts, repairs and polishes. Without one, `writer` does it all.
    """
    for one in (writer, teller):
        if one and one.company.strip().lower() == checker.company.strip().lower():
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "The writer and the checker must come from different companies",
                {"company": one.company},
            )
    cards = collect_cards(brief, plan, pages, reader, notes)
    language = prompts.how_to_speak(brief.language, brief.speaking_style)
    model = model_text(
        brief.language,
        brief.request,
        cards,
        brief.speaking_style,
        several=bool(plan.promised),
    )
    liked = liked_text(brief.language, brief.request, cards)
    editor = ""
    if notes is not None and notes.things:
        editor = (
            "\n\nAn editor who saw the first notes suggests telling these; take another where the "
            f"cards hold more about it: {'; '.join(notes.things)}"
        )
    material = f"Cards:\n{show_points(cards)}{editor}"
    aim = f"{_aim(brief, plan)}{_whereto(notes)}"
    several = prompts.PROMISED.format(count=plan.promised, things=plan.things)
    if teller:
        system = how_to_tell(brief, liked, model, several if plan.promised else "")
        # What the editor suggests is several points. They belong only where several were asked for.
        several_asked = bool(plan.promised)
        more = editor if several_asked else ""
        best = first_draft(
            brief, aim, cards, teller, checker, liked, system, more, several=several_asked
        ).best
        opening = best.opening
        own = notes_for(opening, cards, several=several_asked)
        task = what_to_tell(brief, aim, opening, own, more)
        material = f"Request: {brief.request}\nCards:\n{show_points(own)}{more}"
        sentences = cut(best.text, brief, cards, writer, several=bool(plan.promised))
    else:
        opening = _opening(brief, plan, cards, writer, checker, notes)
        how = prompts.WRITE.format(
            chars=round(brief.target_seconds * brief.chars_per_second),
            style=prompts.STYLE[brief.style],
            language=language,
            presenter=prompts.PRESENTER[brief.presenter],
        )
        if plan.promised:
            how += f"\n{several}{prompts.POINTS}"
        system = _with_models(how, model, liked)
        task = (
            f"Request: {brief.request}\n{aim}\n"
            f"Opening: {opening.model_dump_json()}\n"
            f"Call to action: {brief.call_to_action or 'none'}\n{material}"
        )
        sentences = _sentences(ask_json(writer, "write", system, task))

    def rewrite(step: str, ask: str) -> list[Sentence]:
        """The whole script once more, by whoever told it."""
        if teller is None:
            return in_order(_sentences(ask_json(writer, step, system, f"{task}\n\n{ask}")))
        text = tell(teller, system, f"{task}\n\n{ask}", step)
        return in_order(cut(text, brief, cards, writer, several=bool(plan.promised)))

    left_out = ""
    if len(opening.screen_text.split()) > MAX_SCREEN_WORDS[brief.language]:
        left_out = opening.screen_text
        opening = opening.model_copy(update={"screen_text": ""})
    if plan.promised:
        sentences = _missing_things(in_order(sentences), plan, language, material, writer)
    followed: dict[str, str] = {}
    if teller:
        # Two tellings were compared already. The thread is looked at after the fact check, which
        # is what breaks it, and only a text that does not fit is told again before.
        sentences = _that_fits(sentences, brief, plan, rewrite, opening.title)
    else:
        sentences, followed = _one_thread(
            sentences, brief, plan, cards, rewrite, checker, opening.title
        )
    draft = _Draft(opening, sentences, plan, brief.language)
    repairing = (prompts.MEND if teller else prompts.REPAIR).format(language=language)
    if plan.promised:
        repairing += "\n" + prompts.REPAIR_PROMISED.format(count=plan.promised, things=plan.things)
    # What had to go because the script was too long. Nobody cuts a told text without saying so.
    shortened: list[str] = []

    def refused() -> list[Refusal]:
        # Cut first, so the text that was checked is exactly the text that is kept.
        whole = list(draft.sentences)
        draft.sentences = cut_to_length(
            draft.sentences,
            target_seconds=brief.target_seconds,
            chars_per_second=brief.chars_per_second,
            stories=stories(draft.sentences, cards),
        )
        if teller:
            left = {s.sentence_id for s in draft.sentences}
            shortened.extend(s.text for s in whole if s.sentence_id not in left)
        counted = draft.say_the_number()
        found, draft.verdicts = check_all(
            draft.items(),
            cards,
            checker,
            call_to_action=brief.call_to_action,
            counted=counted,
            subject=_subject(brief, plan),
        )
        known = {refusal.item_id for refusal in found}
        return draft.look(
            found + [r for r in copied(draft.items(), model, liked) if r.item_id not in known]
        )

    removed: list[Refusal] = []
    # Where the fact check took a part out, or the image or joke in it. In a told text that is a hole.
    gaps: list[Refusal] = []

    def repair(failing: list[Refusal]) -> None:
        # Nobody found a fault in what the checker only forgot. The next check reads it again, and
        # without a verdict it still does not pass.
        failing = [r for r in failing if r.reason != NO_VERDICT]
        if not failing:
            return
        fixes = ask_json(
            teller or writer,  # the one who told it mends it; a smaller writer flattened the part
            "repair",
            repairing,
            f"{material}\n\nScript:\n{json.dumps(draft.items(), ensure_ascii=False)}\n\n"
            "Refused:\n" + "\n".join(f"[{r.item_id}] {r.reason}" for r in failing),
        )
        asked = {r.item_id: r for r in failing}
        for row in rows(fixes, "items"):
            item_id = str(row.get("id") or "")
            if item_id not in asked:
                continue
            new = str(row.get("text") or "")
            old = next((s for s in draft.sentences if s.sentence_id == item_id), None)
            if not new:
                removed.append(asked[item_id])
            if old and (not new or what_it_lost(old, new)):
                gaps.append(asked[item_id])
            draft.replace(item_id, new, names(row.get("cards")))

    failing = refused()
    rounds = 0
    while failing and rounds < REPAIR_ROUNDS:
        rounds += 1
        repair(failing)
        failing = refused()
    if failing:
        for item in failing:
            removed.append(item)
            gaps.append(item)
            draft.replace(item.item_id, "")
        failing = refused() if draft.sentences else []
    if failing or not draft.sentences:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "We could not write a script that the sources fully support. Try a broader topic.",
            {"refused": [r.model_dump() for r in failing or removed]},
        )

    def jumping() -> tuple[dict[str, str], list[Refusal] | None]:
        now = _titled(draft.extra["title"], draft.sentences)
        return now, [] if now == followed else jumps(now, checker, counted=plan.things)

    def as_one_piece() -> tuple[dict[str, str], list[Refusal] | None]:
        """The script told once more when the fact check left it in pieces. Returns the last look.

        The new one is taken only when every fact in it has passed and it is no worse to follow.
        """
        nonlocal failing
        seen, lost = jumping()
        again = repeated({s.sentence_id: s.text for s in draft.sentences}, brief.language)
        holes = list(gaps) if teller else []
        if not lost and not again and not holes:
            return seen, lost
        marked = "\n".join(f"[{m.item_id}] {m.reason}" for m in together(lost or [], again))
        kept = (list(draft.sentences), dict(draft.extra), draft.said, draft.verdicts, len(removed))
        cuts = len(shortened)
        ask = f"{prompts.WHOLE}\nScript:\n{json.dumps(seen, ensure_ascii=False)}\nMarked:\n{marked}"
        if teller:
            room = round(brief.target_seconds * brief.chars_per_second)
            ask += f"\n{prompts.WHOLE_ALIVE.format(most=room)}"
        if holes:
            ask += f"\n{prompts.HOLES}\n" + "\n".join(f"- {h.text} ({h.reason})" for h in holes)
        try:
            new = rewrite("whole", ask)
            if teller:
                new = _that_fits(new, brief, plan, rewrite, draft.extra["title"])
            if told(new) >= min(told(draft.sentences), plan.promised):
                draft.sentences = new
                failing = refused()
                if failing:
                    repair(failing)
                    failing = refused() if draft.sentences else failing
                if not failing:
                    now, still = jumping()
                    left = repeated(
                        {s.sentence_id: s.text for s in draft.sentences}, brief.language
                    )
                    closed = bool(holes) and len(gaps) == len(holes)
                    better = closed or len(still or []) < len(lost or []) or len(left) < len(again)
                    no_worse = still is not None and len(still) <= len(lost or [])
                    # A part that was cut out of the new text is a new hole, not a closed one.
                    no_worse = no_worse and len(shortened) == cuts
                    if better and no_worse:
                        return now, still
        except PipelineFailure as exc:  # an unusable reply: the checked script stands
            if exc.failure_type != FailureType.INTEGRITY_FAILED:
                raise
        failing = []
        draft.sentences, draft.extra, draft.said, draft.verdicts, known = kept
        del removed[known:]
        del shortened[cuts:]
        return seen, lost

    def fitting_title(lost: list[Refusal]) -> list[Refusal]:
        """Another title when the finished script does not give what this one promises.

        It counts only when every check passes again and a viewer then gets lost at fewer places.
        """
        kept = (list(draft.sentences), dict(draft.extra), draft.said, draft.verdicts)
        cuts = len(shortened)
        why = "\n".join(m.reason for m in lost if m.item_id == "title")
        script = json.dumps(_titled(draft.extra["title"], draft.sentences), ensure_ascii=False)
        try:
            asked = f"Request: {brief.request}\nScript:\n{script}\nThe title: {why}"
            system = prompts.FITTING_TITLE.format(language=language)
            new = _spoken(str(ask_json(writer, "title", system, asked).get("title") or ""))
            if new and new != draft.extra["title"]:
                draft.extra["title"] = new
                if not refused() and draft.sentences == kept[0]:
                    still = jumping()[1]
                    if still is not None and len(still) < len(lost):
                        return still
        except PipelineFailure as exc:  # an unusable reply: the title before stands, and is marked
            if exc.failure_type != FailureType.INTEGRITY_FAILED:
                raise
        draft.sentences, draft.extra, draft.said, draft.verdicts = kept
        del shortened[cuts:]
        return lost

    looked, jumped = as_one_piece()
    for_readers = _read_aloud(
        draft,
        cards,
        language,
        brief,
        plan,
        writer,
        checker,
        model,
        liked,
        # A round that nobody needed before may be used now, so the number of calls stays bounded.
        repair=repair if rounds < REPAIR_ROUNDS else None,
        alive=teller is not None,
    )
    lines = _titled(draft.extra["title"], draft.sentences)
    # The fact check and the polish change and take out sentences, so the end is looked at as well.
    lost = jumped if lines == looked else jumping()[1]
    if lost is None:
        lost = []
        draft.unjudged.append("whether a viewer can follow the text")
    if teller and not plan.promised and any(m.item_id == "title" for m in lost):
        lost = fitting_title(lost)
    doubted = draft.refused_and_kept()
    unkept = _unkept_promise(draft, brief, plan)
    unkept += [
        Refusal(
            item_id="title",
            text=draft.extra["title"] or brief.request,
            reason=f"no usable answer came to the question {question}; a person has to judge it",
        )
        for question in draft.unjudged
    ]
    ids = {s.sentence_id for s in draft.sentences}
    proven = [v for v in draft.verdicts if v.status == "supported" and v.item_id in ids]
    if brief.style != "marketing" and rests_on_one_page(proven, cards, pages):
        unkept.append(
            Refusal(
                item_id="title",
                text=draft.extra["title"] or brief.request,
                reason="every fact in the script comes from one publisher; look whether that is enough",
            )
        )
    left = [w for w in unused_strengths(proven, cards) if "page(s) only" not in w]
    sentences = settle_presenter(
        draft.sentences,
        presenter=brief.presenter,
        chars_per_second=brief.chars_per_second,
    )
    seconds = spoken_seconds(sentences, brief.chars_per_second)
    messages = [f"We assumed: {text}" for text in plan.assumptions]
    if left_out:
        messages.append(f"The bold opening text was too long to read and is left out: {left_out}")
    if seconds < brief.target_seconds * SHORT_NOTICE:
        messages.append(
            f"There is good material for about {seconds:.0f} seconds, "
            f"not {brief.target_seconds:.0f}. The video is shorter instead of padded."
        )
    messages += [f"Left out because the script was too long: {text}" for text in shortened]
    messages += [
        f"Still sounds written, not spoken: {mark.text} ({mark.reason})" for mark in for_readers
    ]
    messages += [f"The script could be stronger: {text}" for text in left]
    messages += [f"A viewer may get lost: {mark.text} ({mark.reason})" for mark in lost]
    messages += [
        f"A person has to look at this before the voice: {m.reason}" for m in [*unkept, *doubted]
    ]
    kept = set(draft.items().values())
    return FinishedScript(
        title=draft.extra["title"],
        screen_text=draft.extra["screen"],
        first_picture=opening.first_picture,
        sentences=tuple(sentences),
        cards=tuple(cards),
        seconds=round(seconds, 1),
        messages=tuple(messages),
        removed=tuple(r for r in removed if r.text not in kept),
        verdicts=draft.verdicts,
        for_readers=tuple([*unkept, *together(doubted, for_readers, lost)]),
        style_only=tuple(
            m.item_id
            for m in for_readers
            if m.item_id not in {other.item_id for other in [*unkept, *doubted, *lost]}
        ),
    )


def _missing_things(
    sentences: list[Sentence], plan: Plan, language: str, material: str, writer: TextModel
) -> list[Sentence]:
    """One more call when the writer told fewer things than the request promises."""
    have = told(sentences)
    if not 0 < have < plan.promised:
        return sentences
    script = "\n".join(f"(point {s.point}) {s.text}" for s in sentences)
    data = ask_json(
        writer,
        "missing",
        prompts.MISSING.format(
            count=plan.promised, things=plan.things, told=have, first=have + 1, language=language
        ),
        f"{material}\n\nScript:\n{script}",
    )
    if not any(str(row.get("text") or "").strip() for row in rows(data, "sentences")):
        return sentences
    more = [s for s in _sentences(data) if have < s.point <= plan.promised]
    end = max(n for n, s in enumerate(sentences, start=1) if s.point)
    every = in_order([*sentences[:end], *more, *sentences[end:]])
    return [s.model_copy(update={"sentence_id": f"s{n:02d}"}) for n, s in enumerate(every, start=1)]


def _subject(brief: ScriptBrief, plan: Plan) -> str:
    """What the checker must not take for the client. An advertisement is about the client."""
    return "" if brief.style == "marketing" else plan.subject or brief.request


def _titled(title: str, sentences: Sequence[Sentence]) -> dict[str, str]:
    return {"title": title, **{s.sentence_id: s.text for s in sentences}}


def _shorter(sentences: Sequence[Sentence], brief: ScriptBrief) -> str:
    most = round(brief.target_seconds * brief.chars_per_second)
    return prompts.TOO_LONG.format(have=sum(len(s.text) + 1 for s in sentences), most=most)


def _that_fits(
    sentences: list[Sentence],
    brief: ScriptBrief,
    plan: Plan,
    rewrite: Callable[[str, str], list[Sentence]],
    title: str,
) -> list[Sentence]:
    """Told once more when it is too long, so that no part is cut out of the middle of a thought."""
    size = {"target_seconds": brief.target_seconds, "chars_per_second": brief.chars_per_second}
    if not too_long(sentences, **size):
        return sentences
    script = json.dumps(_titled(title, sentences), ensure_ascii=False)
    try:
        new = rewrite("write_again", f"{_shorter(sentences, brief)}\nScript:\n{script}")
    except PipelineFailure as exc:
        if exc.failure_type != FailureType.INTEGRITY_FAILED:
            raise
        return sentences
    shorter = sum(len(s.text) for s in new) < sum(len(s.text) for s in sentences)
    return new if shorter and told(new) >= min(told(sentences), plan.promised) else sentences


def _one_thread(
    sentences: list[Sentence],
    brief: ScriptBrief,
    plan: Plan,
    cards: Sequence[FactCard],
    rewrite: Callable[[str, str], list[Sentence]],
    checker: TextModel,
    title: str,
) -> tuple[list[Sentence], dict[str, str]]:
    """Written once more where a viewer loses the thread, or where the best notes were left out.
    Before the fact check, which reads it all.

    Also returns the text in which nobody lost it, or nothing: then the end has to be looked at.
    """
    lines = _titled(title, sentences)
    look = first_look(lines, checker, counted=plan.things)
    lost, dull = look or ([], [])
    followed = lines if look else {}
    listed = like_a_list(sentences, brief.language)
    spoken = {s.sentence_id: s.text for s in sentences}
    dull = together(listed, dull, repeated(spoken, brief.language))
    weak = unused_strengths(sentences, cards)
    size = {"target_seconds": brief.target_seconds, "chars_per_second": brief.chars_per_second}
    long = too_long(sentences, **size)
    if not lost and not weak and not dull and not long:
        return sentences, followed
    marked = "\n".join(
        [
            *(f"[{m.item_id}] {m.reason}" for m in lost),
            *(f"[{m.item_id}] a viewer would leave here: {m.reason}" for m in dull),
            *(f"- {w}" for w in weak),
        ]
    )
    script = json.dumps(lines, ensure_ascii=False)
    reasons = (
        (prompts.WRITE_AGAIN, lost),
        (prompts.STRONGER, weak or dull or not lost),
        (_shorter(sentences, brief), long),
    )
    why = "\n".join(text for text, on in reasons if on)
    try:
        new = rewrite("write_again", f"{why}\nScript:\n{script}\nMarked:\n{marked}")
    except PipelineFailure as exc:
        if exc.failure_type != FailureType.INTEGRITY_FAILED:
            raise
        # The first text still stands, and a person sees where it breaks.
        return sentences, {} if lost else followed
    worse = told(new) < min(told(sentences), plan.promised)
    if not lost and len(like_a_list(new, brief.language)) > len(listed):
        return sentences, followed
    still = len(unused_strengths(new, cards))
    gained = dull or (long and not too_long(new, **size))
    if not lost and (worse or still > len(weak) or (still == len(weak) and not gained)):
        return sentences, followed  # nothing gained, and nobody lost the thread in the first text
    return (sentences if worse else new), {}


def _unkept_promise(draft: _Draft, brief: ScriptBrief, plan: Plan) -> list[Refusal]:
    """The request promised a number and the script tells another. Nobody but a person decides."""
    count = told(draft.sentences)
    if (
        not plan.promised or count == plan.promised
    ):  # the title says the number; the voice need not (1 January 2027)
        return []
    reason = (
        f"the request promises {plan.promised} {plan.things}, "
        + (f"the script tells {count}" if count else "and nobody counted what the script tells")
        + "; look whether the title and the counting in the text fit"
    )
    return [Refusal(item_id="title", text=draft.extra["title"] or brief.request, reason=reason)]


def _read_aloud(
    draft: _Draft,
    cards: Sequence[FactCard],
    language: str,
    brief: ScriptBrief,
    plan: Plan,
    writer: TextModel,
    checker: TextModel,
    model: ModelText | None,
    liked: ModelText | None,
    *,
    repair: Callable[[list[Refusal]], None] | None,
    alive: bool = False,
) -> list[Refusal]:
    """Polish the sound, and again while a listener still marks it. Returns what stays marked.

    The whole script is checked after every round. A new sentence that fails goes back to the one
    before. One that nobody touched can fail now as well, because a checker does not see everything
    the first time: it is repaired once. What the checker still has against it goes to a person, and
    the better sentences stay (1 January 2027: in two of three real texts they were all lost).

    `alive`: a stronger writer told it. Then only what is marked is touched, and words that did not
    get better in all rounds give way to the told ones again.
    """

    def counted() -> list[Refusal]:
        stiff = written_for_readers(
            {s.sentence_id: s.text for s in draft.sentences},
            language=brief.language,
            style=brief.speaking_style,
            # Told one by one, each thing has a name of its own, and the subject need not come back.
            subject="" if plan.promised else plan.subject,
        )
        return together(stiff, like_a_list(draft.sentences, brief.language))

    def listened(only: set[str] | None = None) -> list[Refusal] | None:
        # English has no limits that the owner has judged, so nothing is marked there.
        if brief.language != "ur" or only == set():
            return []
        return heard({s.sentence_id: s.text for s in draft.sentences}, checker, only)

    def check() -> list[Refusal]:
        """What fails. The verdicts stay with the draft only when nothing does."""
        number = draft.say_the_number()
        failing, verdicts = check_all(
            draft.items(),
            cards,
            checker,
            call_to_action=brief.call_to_action,
            counted=number,
            subject=_subject(brief, plan),
        )
        known = {r.item_id for r in failing}
        failing += [r for r in copied(draft.items(), model, liked) if r.item_id not in known]
        standing[:] = verdicts
        if not failing:
            draft.verdicts = verdicts
        return draft.look(failing)

    standing: list[Verdict] = []
    # New words that the fact check turned down in this round, and why: the next round is told.
    turned_down: dict[str, str] = {}

    def polish(marked: list[Refusal], again: bool) -> set[str]:
        """One round. Returns the sentences that are new now and that the fact check let pass."""
        nonlocal repair
        before = {s.sentence_id: s for s in draft.sentences}
        items, extra, said = draft.items(), dict(draft.extra), draft.said
        verdicts = draft.verdicts
        tried = dict(turned_down)
        turned_down.clear()
        ask = json.dumps({key: s.text for key, s in before.items()}, ensure_ascii=False)
        if marked:
            ask += "\n\nMarked:\n" + "\n".join(f"[{m.item_id}] {m.reason}" for m in marked)
        if tried:
            ask += (
                "\n\nYour last words for these were refused by the fact check, or lost something:\n"
            )
            ask += "\n".join(f"[{key}] {reason}" for key, reason in tried.items())
        if again:
            ask += f"\n\n{prompts.STILL_MARKED}"
        system = _with_models(prompts.READ_ALOUD.format(language=language), model, liked)
        may = {m.item_id for m in marked} if again or alive else set(before)
        if alive:
            system += f"\n\n{prompts.KEEP_ALIVE}"
            keep = [f"[{key}] {'; '.join(s.keep)}" for key, s in before.items() if s.keep]
            ask += "\n\nKeep:\n" + "\n".join(keep or ["nothing was named"])
        changed = set()
        for row in rows(ask_json(writer, "read_aloud", system, ask), "items"):
            item_id, text = str(row.get("id") or ""), str(row.get("text") or "")
            if item_id in may and item_id in before and text.strip():
                old = before[item_id]
                if text.strip() == old.text or (
                    old.point
                    and counts_off(text, brief.language)
                    and not counts_off(old.text, brief.language)
                ):
                    continue  # nobody asked for "third way: ..."
                if lost := what_it_lost(old, text):
                    turned_down[item_id] = lost
                    continue
                draft.replace(item_id, text)
                changed.add(item_id)

        def back(names: set[str]) -> None:
            turned_down.update({r.item_id: r.reason for r in failing if r.item_id in names})
            draft.sentences = [
                before[s.sentence_id] if s.sentence_id in names else s for s in draft.sentences
            ]

        failing = check() if changed else []
        bad = {r.item_id for r in failing} & changed
        untouched = [r for r in failing if r.item_id not in changed]
        if (bad and (untouched or (marked and changed - bad))) or (untouched and repair):
            # One wrong sentence must not cost the others that now sound like speech.
            back(bad)
            changed -= bad
            if untouched and repair:
                try:
                    repair(untouched)
                except PipelineFailure as exc:  # an unusable reply: the check below decides
                    if exc.failure_type != FailureType.INTEGRITY_FAILED:
                        raise
                repair = None  # so the number of calls stays bounded
                new = {
                    s.sentence_id for s in draft.sentences if s.text != before[s.sentence_id].text
                }
                changed |= new & {r.item_id for r in untouched}
            failing = check() if draft.sentences else untouched
            late = {r.item_id for r in failing} & changed
            if late and changed - late:
                # The others were read and stand; only these go back, and all is read once more.
                back(late)
                changed -= late
                failing = check()
        if not failing:
            return changed
        now, passed = draft.items(), {(v.item_id, v.text): v for v in verdicts}
        same = [(r.item_id, r.text) for r in failing if items.get(r.item_id) == now.get(r.item_id)]
        if changed and len(same) == len(failing) and all(key in passed for key in same):
            # Only words from before this round are refused, and the check before had passed them.
            # Going back would not take them away, so a person sees them (`refused_and_kept`).
            draft.verdicts = (*standing, *(passed[key] for key in same))
            return changed
        # The version before this round was checked as a whole, so that is what we keep.
        back({r.item_id for r in failing} & changed)
        draft.sentences = list(before.values())
        draft.extra, draft.said, draft.verdicts = extra, said, verdicts
        return set()

    def told_words_again(marked: list[Refusal]) -> list[Refusal]:
        """Said anew in every round and still marked: then the told words are the better ones."""
        now = {s.sentence_id: s.text for s in draft.sentences}
        old = {
            m.item_id: start[m.item_id]
            for m in marked
            if m.item_id in began
            and m.item_id in now
            and now[m.item_id] != start[m.item_id].text
            and draft.against.get((m.item_id, start[m.item_id].text)) == ""
        }
        if not old:
            return marked
        kept = (list(draft.sentences), dict(draft.extra), draft.said, draft.verdicts)
        draft.sentences = [old.get(s.sentence_id, s) for s in draft.sentences]
        if check():  # the facts come first, and the mixture is read as a whole like every other
            draft.sentences, draft.extra, draft.said, draft.verdicts = kept
            return marked
        return [began[m.item_id] if m.item_id in old else m for m in marked]

    start = {s.sentence_id: s for s in draft.sentences}
    first = listened()
    by_ear = first or []
    marked = together(counted(), by_ear)
    began = {m.item_id: m for m in marked}
    for number in range(POLISHES):
        if not marked and (number or (alive and first is not None)):
            break
        changed = polish(marked, again=number > 0)
        # The listener hears everything that is new; what nobody changed is still marked.
        left = {s.sentence_id for s in draft.sentences} - changed
        same = [m for m in by_ear if m.item_id in left]
        again = listened(changed if first is not None else None)
        by_ear = [*same, *(again or [])]
        marked = together(counted(), by_ear)
        if again is None:
            draft.unjudged.append("whether the text sounds spoken")
        if again is None or not (changed or turned_down):
            break
        first = again
    return told_words_again(marked) if alive else marked


def check_supplied_text(text: str, cards: Sequence[FactCard], checker: TextModel) -> list[Refusal]:
    """The client's own finished text. It is reported on and never changed here."""
    from vp.source_gate import spoken_pieces

    pieces = spoken_pieces({"text": text})
    return check_items(
        {f"s{n:02d}": piece["text"] for n, piece in enumerate(pieces, start=1)}, cards, checker
    )
