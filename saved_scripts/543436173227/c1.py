from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:80]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/scripting/models.py",
('''class FinishedScript(_Frozen):
''','''class Verdict(_Frozen):
    """The checker's word on one exact text. A changed text needs a new verdict."""

    item_id: str
    text: str
    status: Literal["supported", "no_fact"]
    cards: tuple[str, ...] = ()
    about_client: bool = False


class FinishedScript(_Frozen):
'''),
('''    removed: tuple[Refusal, ...] = ()
''','''    removed: tuple[Refusal, ...] = ()
    # One per sentence, plus "title" and "screen" when they are not empty.
    verdicts: tuple[Verdict, ...] = ()
'''))
edit("src/vp/scripting/cards.py",
('kind="client", fact=fact, quote=fact, source_id=f"client_{n}")','kind="client", fact=fact, quote=fact, source_id=f"src_offer_{n}")'),
('''    """Only the client's own words can say something about the client's product."""
''','''    """Only the client's own words can say something about the client's product.

    The source ids are the ones the research stage gives the same facts.
    """
'''))
edit("src/vp/scripting/check.py",
("from vp.scripting.models import FactCard, Refusal, TextModel\n","from vp.scripting.models import FactCard, Refusal, TextModel, Verdict\n"),
("def _refusal(\n",'def refusal(\n'),
(''') -> str | None:
    verdict = str(''',''') -> str | None:
    """Why this verdict cannot stand, or None. Code never improves a verdict."""
    verdict = str('''),
('''def check_items(
    items: Mapping[str, str],
    cards: Sequence[FactCard],
    checker: TextModel,
    *,
    call_to_action: str = "",
) -> list[Refusal]:
    """Return what failed. An item the checker forgot has failed, too."""
    if not items:
        return []
''','''def check_items(
    items: Mapping[str, str],
    cards: Sequence[FactCard],
    checker: TextModel,
    *,
    call_to_action: str = "",
) -> list[Refusal]:
    return check_all(items, cards, checker, call_to_action=call_to_action)[0]


def check_all(
    items: Mapping[str, str],
    cards: Sequence[FactCard],
    checker: TextModel,
    *,
    call_to_action: str = "",
) -> tuple[list[Refusal], tuple[Verdict, ...]]:
    """What failed, and the verdicts that stand. An item the checker forgot has failed, too."""
    if not items:
        return [], ()
'''),
('''    refused = []
    for item_id, text in items.items():
''','''    refused = []
    standing = []
    for item_id, text in items.items():
'''),
("reason = _refusal(row, text, by_id, call_to_action)","reason = refusal(row, text, by_id, call_to_action)"),
('''            refused.append(Refusal(item_id=item_id, text=text, reason=reason))
    return refused
''','''            refused.append(Refusal(item_id=item_id, text=text, reason=reason))
        elif row is not None:
            standing.append(
                Verdict.model_validate(
                    {
                        "item_id": item_id,
                        "text": text,
                        "status": str(row.get("verdict")).lower(),
                        "cards": [name for name in names(row.get("cards")) if name in by_id],
                        "about_client": bool(row.get("about_client")),
                    }
                )
            )
    return refused, tuple(standing)
'''))
edit("src/vp/scripting/stage.py",
("from vp.scripting.check import ask_json, check_items, names, rows, show_cards\n","from vp.scripting.check import ask_json, check_all, check_items, names, rows, show_cards\n"),
("    TextModel,\n)\n","    TextModel,\n    Verdict,\n)\n"),
('''search and holds no key; it gets saved pages and two models. It is not connected yet.
''','''search and holds no key; it gets saved pages and two models.
'''),
('''        self.sentences = sentences

''','''        self.sentences = sentences
        self.verdicts: tuple[Verdict, ...] = ()

'''),
('''        return check_items(draft.items(), cards, checker, call_to_action=brief.call_to_action)

    removed''','''        found, draft.verdicts = check_all(
            draft.items(), cards, checker, call_to_action=brief.call_to_action
        )
        return found

    removed'''),
('''    if changed and check_items(draft.items(), cards, checker, call_to_action=brief.call_to_action):
        # The version before this edit was checked as a whole, so that is what we keep.
        draft.sentences = list(before.values())
''','''    if not changed:
        return
    failing, verdicts = check_all(
        draft.items(), cards, checker, call_to_action=brief.call_to_action
    )
    if failing:
        # The version before this edit was checked as a whole, so that is what we keep.
        draft.sentences = list(before.values())
    else:
        draft.verdicts = verdicts
'''),
('''        removed=tuple(removed),
    )
''','''        removed=tuple(removed),
        verdicts=draft.verdicts,
    )
'''),
('''    messages = [f"We assumed: {text}" for text in plan.assumptions]
''','''    messages = [f"We assumed: {text}" for text in plan.assumptions]
    if left_out:
        messages.append(f"The bold opening text was too long to read and is left out: {left_out}")
'''),
('''    draft = _Draft(opening, _sentences(written))
''','''    left_out = ""
    if len(opening.screen_text.split()) > MAX_SCREEN_WORDS[brief.language]:
        left_out = opening.screen_text
        opening = opening.model_copy(update={"screen_text": ""})
    draft = _Draft(opening, _sentences(written))
'''),
("from vp.failures import FailureType, PipelineFailure\n","from vp.domain.timeline import MAX_SCREEN_WORDS\nfrom vp.failures import FailureType, PipelineFailure\n"))
edit("src/vp/scripting/output.py",
('''        "cards": [card.model_dump(mode="json") for card in script.cards],
''','''        "cards": [card.model_dump(mode="json") for card in script.cards],
        "verdicts": [verdict.model_dump(mode="json") for verdict in script.verdicts],
        "spoken_seconds": script.seconds,
'''))
