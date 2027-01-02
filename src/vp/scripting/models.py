"""What goes into the new script stage and what comes out."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from vp.contracts.capabilities import PictureNote, ThoughtPicture

# How the voice speaks. A choice of its own, beside the kind of video (news, explainer, marketing).
SpeakingStyle = Literal["teacher", "friend"]


class TextModel(Protocol):
    """One paid text model. The caller owns keys, prices and the spend record."""

    company: str

    def ask(self, step: str, system: str, user: str) -> str: ...


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class ScriptBrief(_Frozen):
    request: str = Field(min_length=3)
    style: Literal["news", "explainer", "marketing"]
    language: Literal["en", "ur"]
    target_seconds: float = Field(gt=0)
    # Measured speed of the chosen voice. There is no default on purpose.
    chars_per_second: float = Field(gt=0)
    audience: str = ""
    client_facts: tuple[str, ...] = ()
    call_to_action: str = ""
    presenter: Literal["none", "video", "photo"] = "none"
    time_sensitive: bool = False
    speaking_style: SpeakingStyle = "teacher"


class Page(_Frozen):
    """One saved web page, already read by the research stage."""

    identifier: str
    url: str
    title: str = ""
    text: str
    publication_date: str | None = None


class FactCard(_Frozen):
    card_id: str
    kind: Literal["client", "world"]
    fact: str
    quote: str
    source_id: str
    date: str | None = None
    # Single words the page itself uses, copied from the quote: "math" and not "mathematics".
    said: tuple[str, ...] = ()
    # From the better research: what kind of page it is, what the note is good for, and the side
    # of the subject it belongs to. Empty in scripts from before.
    page_kind: str = ""
    role: str = ""
    about: str = ""
    # The words beside the quote on its page: a page can deny what a piece of its sentence says.
    near: str = ""
    # The page is years old: its numbers are told with their year or not at all.
    old: bool = False


class Plan(_Frozen):
    audience: str
    promise: str
    tone: str
    questions: tuple[str, ...]
    # As typed into a search engine. A plan from before 1 January 2027 has none.
    searches: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    # What people call the subject, in the language of the video.
    subject: str = ""
    # "Five ways to ...": how many things the request promises, and what it calls them. 0: none.
    promised: int = 0
    things: str = ""


class Opening(_Frozen):
    title: str
    spoken_line: str
    first_picture: str
    screen_text: str = ""
    shape: str = ""
    # Where it goes from here: the one idea that carries the video to its end.
    line: str = ""
    # What the viewer thinks before the video, and what is so instead.
    belief: str = ""
    truth: str = ""


class Sentence(_Frozen):
    sentence_id: str
    text: str
    cards: tuple[str, ...] = ()
    importance: int = Field(default=3, ge=1, le=5)
    tone: str = ""
    stress: tuple[str, ...] = ()
    on_camera: bool = False
    # Which of the promised things this sentence belongs to. 0: none of them.
    point: int = 0
    # Words of this part that carry an image, a joke, a reaction or a turn. The polish keeps them.
    keep: tuple[str, ...] = ()
    picture: PictureNote | None = None
    pictures: tuple[ThoughtPicture, ...] = ()


class Refusal(_Frozen):
    item_id: str
    text: str
    reason: str


class Verdict(_Frozen):
    """The checker's word on one exact text. A changed text needs a new verdict."""

    item_id: str
    text: str
    status: Literal["supported", "no_fact"]
    cards: tuple[str, ...] = ()
    about_client: bool = False
    # It tells what a certain person or company does. An old page then needs its year.
    one_person: bool = True


class FinishedScript(_Frozen):
    title: str
    screen_text: str
    first_picture: str
    sentences: tuple[Sentence, ...]
    cards: tuple[FactCard, ...]
    seconds: float
    # Plain words for the client, for example why the video is shorter than asked.
    messages: tuple[str, ...] = ()
    removed: tuple[Refusal, ...] = ()
    # One per sentence, plus "title" and "screen" when they are not empty.
    verdicts: tuple[Verdict, ...] = ()
    # Sentences that still sound written after one rewriting. A person looks before the voice.
    for_readers: tuple[Refusal, ...] = ()
    # Those of them that are marked for their sound and for nothing else. The others are about the
    # facts, a promise or the thread, and only a person may let them pass.
    style_only: tuple[str, ...] = ()
