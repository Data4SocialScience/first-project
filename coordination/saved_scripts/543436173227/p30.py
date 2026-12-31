from pathlib import Path
p=Path("src/vp/contracts/capabilities.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]); s=s.replace(a,b)
sub('from typing import Any\n\nfrom pydantic import BaseModel, ConfigDict, Field\n','from typing import Any, Self\n\nfrom pydantic import BaseModel, ConfigDict, Field, model_validator\n')
sub('''class ScriptSegment(BaseModel):
''','''class ScriptSentence(BaseModel):
    """One spoken sentence, saved in ``ScriptSegment.sentences``.

    The id does not change after approval 1, so voice, presenter and edit can point at the
    same line. Every field after ``text`` is a wish; a stage may ignore what it cannot do.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    sentence_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source_ids: tuple[str, ...] = ()
    tone: str = ""  # a word or two for the voice, such as "calm" or "surprised"
    stress: tuple[str, ...] = ()  # words of this sentence that the voice should stress
    on_camera: bool = False  # the presenter is on screen while this is spoken

    @model_validator(mode="after")
    def _stress_is_spoken(self) -> Self:
        unspoken = [word for word in self.stress if word not in self.text]
        if unspoken:
            raise ValueError(f"words to stress are not in the sentence: {unspoken}")
        return self


class ScriptSegment(BaseModel):
''')
sub('''    sentences: tuple[dict[str, Any], ...] = ()
''','''    # Older scripts hold loose entries here. The new script stage saves ``ScriptSentence``.
    sentences: tuple[dict[str, Any], ...] = ()
''')
sub('''    visuals: tuple[str, ...] = ()


class ScriptWritingResult(BaseResult):
''','''    visuals: tuple[str, ...] = ()

    def spoken_sentences(self) -> tuple[ScriptSentence, ...]:
        """The sentences with a fixed id. Empty for a script saved before they existed."""
        fields = ScriptSentence.model_fields
        return tuple(
            ScriptSentence.model_validate({k: v for k, v in entry.items() if k in fields})
            for entry in self.sentences
            if entry.get("sentence_id")
        )


class ScriptWritingResult(BaseResult):
''')
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
