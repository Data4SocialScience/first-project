"""The finished script in the form the pipeline already reads."""

from __future__ import annotations

from typing import Any

from vp.contracts.capabilities import ScriptSegment, ScriptSentence
from vp.scripting.length import spoken_seconds
from vp.scripting.models import FinishedScript, ScriptBrief, Sentence
from vp.scripting.spoken import spoken_counts

# Voice and presenter cut at 40 seconds at the latest. Pictures need more, shorter segments.
SEGMENT_SECONDS = 15.0


def _groups(sentences: list[Sentence], chars_per_second: float) -> list[list[Sentence]]:
    groups: list[list[Sentence]] = []
    for sentence in sentences:
        if groups and spoken_seconds([*groups[-1], sentence], chars_per_second) <= SEGMENT_SECONDS:
            groups[-1].append(sentence)
        else:
            groups.append([sentence])
    return groups


def script_payload(script: FinishedScript, brief: ScriptBrief) -> dict[str, Any]:
    """The saved script. The opening and the closing line are segments of their own."""
    page_of = {card.card_id: card.source_id for card in script.cards}
    opening, rest = list(script.sentences[:1]), list(script.sentences[1:])
    asks = brief.style == "marketing" or bool(brief.call_to_action)
    closing = [rest.pop()] if asks and rest else []

    def segment(sentences: list[Sentence], kind: str) -> ScriptSegment:
        lines = [
            ScriptSentence(
                sentence_id=s.sentence_id,
                text=s.text,
                source_ids=tuple(dict.fromkeys(page_of[card] for card in s.cards)),
                tone=s.tone,
                stress=s.stress,
                on_camera=s.on_camera,
                picture=s.picture,
                pictures=s.pictures,
            )
            for s in sentences
        ]
        pages = tuple(dict.fromkeys(page for line in lines for page in line.source_ids))
        return ScriptSegment(
            # Named after its first sentence, so the id stays when other lines go.
            segment_id=f"seg_{lines[0].sentence_id}",
            text=" ".join(line.text for line in lines),
            kind=kind,
            target_duration_s=round(spoken_seconds(sentences, brief.chars_per_second), 2),
            source_ids=pages,
            is_opinion=not pages,
            sentences=tuple(line.model_dump(mode="json") for line in lines),
        )

    segments = [segment(opening, "hook")] if opening else []
    segments += [segment(group, "narration") for group in _groups(rest, brief.chars_per_second)]
    segments += [segment(closing, "cta")] if closing else []
    return {
        "segments": [s.model_dump(mode="json") for s in segments],
        "title": script.title,
        "opening_text": script.screen_text,
        "first_picture": script.first_picture,
        "call_to_action": brief.call_to_action,
        "cards": [card.model_dump(mode="json") for card in script.cards],
        "verdicts": [verdict.model_dump(mode="json") for verdict in script.verdicts],
        "spoken_seconds": script.seconds,
        "speaking_style": brief.speaking_style,
        # What still sounds written. Not empty: nobody but a person may pass approval 1, or in a test
        # video the "final" of the Script lead, when every mark is about the sound (`style_only`).
        "for_readers": [mark.model_dump(mode="json") for mark in script.for_readers],
        "style_only": list(script.style_only),
        "spoken_counts": spoken_counts([s.text for s in script.sentences], brief.language),
        "warnings": list(script.messages),
    }
