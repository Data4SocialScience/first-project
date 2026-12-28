"""The shape of one spoken sentence, shared by Script, Voice, Presenter and Editing."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from vp.contracts.capabilities import ScriptSegment, ScriptSentence
from vp.source_gate import extract_source_claims, review_script_claims

URDU = "مٹی کا گھڑا پانی ٹھنڈا رکھتا ہے۔"  # noqa: RUF001


def test_a_sentence_travels_through_the_saved_script_unchanged() -> None:
    sentence = ScriptSentence(
        sentence_id="s01",
        text=URDU,
        source_ids=("src_a",),
        tone="calm",
        stress=("ٹھنڈا",),
        on_camera=True,
    )
    segment = ScriptSegment(segment_id="seg_1", text=URDU, sentences=(sentence.model_dump(),))
    saved = json.loads(json.dumps(segment.model_dump(mode="json"), ensure_ascii=False))
    assert ScriptSegment.model_validate(saved).spoken_sentences() == (sentence,)


def test_scripts_saved_before_this_format_still_load() -> None:
    old = {"sentence": "It works.", "claim_id": "claim_1"}
    segment = ScriptSegment(segment_id="seg_1", text="It works.", sentences=(old,))
    assert segment.sentences == (old,)
    assert segment.spoken_sentences() == ()
    assert ScriptSegment(segment_id="seg_1", text="It works.").spoken_sentences() == ()


def test_the_words_to_stress_must_be_spoken() -> None:
    with pytest.raises(ValidationError, match="not in the sentence"):
        ScriptSentence(sentence_id="s01", text="It works.", stress=("never",))


@pytest.mark.parametrize(
    "broken", [{"sentence_id": "", "text": "x"}, {"sentence_id": "s", "text": ""}]
)
def test_a_sentence_needs_an_id_and_words(broken: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        ScriptSentence.model_validate(broken)


def test_a_misspelled_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        ScriptSentence.model_validate({"sentence_id": "s1", "text": "x", "on_screen": True})


def test_the_fact_check_reads_the_new_entries() -> None:
    page = {"identifier": "src_a", "url": "https://a.example/x", "content": "Clay cools water."}
    entry = ScriptSentence(sentence_id="s01", text="Clay cools water.").model_dump(mode="json")
    script = {
        "source_claims": extract_source_claims([page]),
        "segments": [
            {
                "segment_id": "seg_1",
                "text": "Clay cools water.",
                "sentences": [{**entry, "claim_id": "claim_1"}],
            }
        ],
    }
    rows = review_script_claims(script, [page])
    assert rows is not None
    assert [row["statement"] for row in rows] == ["Clay cools water."]
