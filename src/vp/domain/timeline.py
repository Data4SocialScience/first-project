"""Canonical declarative timeline schema v1 (brief §5.14).

The timeline is the single canonical record of the edit, independent of any
renderer. Renderers consume a frozen timeline version; none may create a
second competing timeline. Pinned owner inserts are recorded here and are
immutable under automated editing (brief §5.8).
"""

from __future__ import annotations

from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from vp.contracts.base import ArtifactRef

TIMELINE_SCHEMA_VERSION = "1"


class Easing(StrEnum):
    LINEAR = "linear"
    EASE_IN = "ease_in"
    EASE_OUT = "ease_out"
    EASE_IN_OUT = "ease_in_out"


class Transform(BaseModel):
    """Keyframed transform state at a point in clip-local time."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    t_s: float = Field(ge=0)
    x: float = 0.0  # normalized centre offset (-1..1 of canvas)
    y: float = 0.0
    scale: float = Field(default=1.0, gt=0)
    rotation_deg: float = 0.0
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    easing: Easing = Easing.LINEAR


class CropFit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: Literal["cover", "contain", "blur_fill", "reframe"] = "cover"
    # x,y,w,h normalized: the part of the source that is shown
    rect: tuple[float, float, float, float] | None = None
    # "blur_fill": where the middle of the picture stands on the blurred ground, from the top
    middle: float = Field(default=0.5, ge=0, le=1)


class WindowSlot(BaseModel):
    """One of several clips shown side by side. The renderer owns the layout, so
    the same timeline stacks windows in 9:16 and sets them side by side in 16:9."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    group: str
    index: int = Field(ge=0, le=4)
    # Of the first clip: the part it shows once the others have joined. Before, it is alone and
    # fills the screen. None: the same part.
    rect: tuple[float, float, float, float] | None = None
    count: int = Field(ge=2, le=5)

    @model_validator(mode="after")
    def _inside(self) -> WindowSlot:
        if self.index >= self.count:
            raise ValueError("window index must be below its count")
        return self


class BaseClip(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    clip_id: str
    track_id: str
    artifact: ArtifactRef
    source_in_s: float = Field(ge=0)
    source_out_s: float = Field(gt=0)
    timeline_start_s: float = Field(ge=0)
    speed: float = Field(default=1.0, gt=0, le=4.0)  # within source limits (§5.13)
    transforms: tuple[Transform, ...] = ()
    crop_fit: CropFit = CropFit()
    panel: Literal["full", "top", "bottom"] = "full"
    window: WindowSlot | None = None
    is_pinned_insert: bool = False  # owner inserts may be video clips or photos (§5.8)
    insert_id: str | None = None  # set when this clip realises a pinned insert
    continuity_group: str = ""
    visual_intent: dict[str, Any] = Field(default_factory=dict)

    @property
    def timeline_duration_s(self) -> float:
        return (self.source_out_s - self.source_in_s) / self.speed

    @model_validator(mode="after")
    def _times(self) -> BaseClip:
        if self.source_out_s <= self.source_in_s:
            raise ValueError(f"clip {self.clip_id}: source_out_s must exceed source_in_s")
        return self


class FreezeFrame(BaseModel):
    at_source_s: float
    hold_s: float = Field(gt=0)


class VideoClip(BaseClip):
    kind: Literal["video"] = "video"
    freeze: FreezeFrame | None = None  # time manipulation: freeze frames (§5.13)


class StillClip(BaseClip):
    kind: Literal["still"] = "still"  # AI image or owner photo, animated in the edit
    pan_zoom: bool = True


class AudioClip(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["audio", "music", "sfx"] = "audio"
    clip_id: str
    track_id: str
    artifact: ArtifactRef
    source_in_s: float = Field(ge=0)
    source_out_s: float = Field(gt=0)
    timeline_start_s: float = Field(ge=0)
    gain_db: float = 0.0
    fade_in_s: float = Field(default=0.0, ge=0)
    fade_out_s: float = Field(default=0.0, ge=0)
    duck_under_speech: bool = False  # music bed ducking (§5.13)
    crossfade_in_s: float = Field(default=0.0, ge=0)  # crossfades at every audio cut (§5.13)
    crossfade_out_s: float = Field(default=0.0, ge=0)

    @property
    def timeline_duration_s(self) -> float:
        return self.source_out_s - self.source_in_s


class CaptionWord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    word: str
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    highlight: bool = False


class CaptionClip(BaseModel):
    """Animated caption driven by word timings (§5.13); RTL handled at render."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["caption"] = "caption"
    clip_id: str
    track_id: str
    language: str  # ur | en
    direction: str = "ltr"  # ur → rtl
    text: str
    words: tuple[CaptionWord, ...] = ()
    animation: str = "word_highlight"
    font_asset_id: str | None = None  # bundled font record (licence-verified)
    font_size_px: int = Field(default=54, ge=8)
    position: str = "lower_third"
    timeline_start_s: float = Field(ge=0)
    timeline_end_s: float = Field(gt=0)
    safe_area_margin_pct: float = Field(default=0.08, ge=0.0, lt=0.5)

    @model_validator(mode="after")
    def _times(self) -> CaptionClip:
        if self.timeline_end_s <= self.timeline_start_s:
            raise ValueError(f"caption {self.clip_id}: end must exceed start")
        return self


MAX_SCREEN_WORDS = {"en": 6, "ur": 5}


MOMENT_KINDS = (
    "message", "stamp", "big_words", "preview", "chapter", "swing", "route", "count", "player",
    "writing", "circle", "share", "pages", "notice", "logo", "beside",
)  # fmt: skip


class Logo(BaseModel):
    """The sign of a company that the voice names. Without a genuine file its name in letters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=40)  # as it is spoken
    company: str = Field(default="", max_length=60)  # as the AI editor looked for it
    about: str = Field(default="", max_length=120)  # against namesakes
    artifact: ArtifactRef | None = None  # the genuine file, never drawn and never changed
    plate: Literal["light", "dark"] = "light"  # the ground on which it can be seen
    at_s: float = 0.0  # after the start of the scene
    until_s: float = 1e9


class Moment(BaseModel):
    """A drawn scene that works with the picture of the film (`vp.media.paint` draws it).

    Every word in `lines` is spoken in the film. Numbers, places and the count of chapters are
    worked out by the program from those words, never by the AI editor."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[
        "message", "stamp", "big_words", "preview", "chapter", "swing", "route", "count", "player",
        "writing", "circle", "share", "pages", "notice", "logo", "beside",
    ]  # fmt: skip
    lines: tuple[str, ...] = Field(default=(), max_length=4)
    times_s: tuple[float, ...] = ()  # when the voice says each line, after the start of the scene
    moods: tuple[Literal["good", "bad", "plain"], ...] = ()  # one for each line
    marked: tuple[str, ...] = ()  # words in red
    look: str = ""
    value: float | None = None  # a figure, or the number of a chapter
    of: int = Field(default=0, ge=0, le=9)  # how many chapters there are
    spots: tuple[tuple[float, float], ...] = ()  # east and north of each place in `lines`
    pictures_at_s: tuple[float, ...] = Field(default=(), max_length=9)  # seconds of the film
    region: tuple[float, float, float, float] | None = None  # what the circle goes round
    # Beside the speaking person: where the face and the main thing of the next picture have their
    # middle, as shares of the width, chosen in `vp.framing`.
    middles: tuple[float, float] = (0.5, 0.5)
    framed: bool = False  # the next picture is too wide for a half: it stands there whole, smaller
    logo: Logo | None = None
    hides_captions: bool = False  # the same words already stand large on the screen

    @model_validator(mode="after")
    def _complete(self) -> Moment:
        for name in ("times_s", "moods"):
            if len(getattr(self, name)) not in (0, len(self.lines)):
                raise ValueError(f"a {self.kind} scene needs one of {name} for each line")
        if self.kind == "route" and not 1 <= len(self.spots) == len(self.lines):
            raise ValueError("a route needs the place of each name")
        if self.kind == "count" and self.value is None:
            raise ValueError("a count needs its figure")
        if self.kind == "logo" and self.logo is None:
            raise ValueError("a logo scene needs a company")
        if self.kind in ("preview", "swing"):
            if not self.pictures_at_s:
                raise ValueError(f"a {self.kind} needs moments of the film")
        elif self.kind == "beside" and self.pictures_at_s:
            pass  # the next picture stands there
        elif self.kind not in ("circle", "player", "logo") and not any(
            x.strip() for x in self.lines
        ):
            raise ValueError(f"a {self.kind} scene needs spoken words")
        return self


class GraphicSpec(BaseModel):
    """Text the renderer draws itself. `accent` names words to colour."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    template: Literal[
        "hook_pop", "hook_slam", "hook_band", "hook_rise", "number", "list", "chapter", "moment"
    ]
    moment: Moment | None = None  # only with the template "moment"
    language: str = "en"
    text: str = ""
    accent: tuple[str, ...] = ()
    value: str = ""  # the figure of a number, or the number of a chapter
    items: tuple[str, ...] = Field(default=(), max_length=4)
    item_times_s: tuple[float, ...] = ()  # seconds after the start of the graphic
    # Where it stands on the screen (x, y, width, height as shares), chosen in `vp.framing`
    # so that no face is covered. None: in the middle.
    place: tuple[float, float, float, float] | None = None
    size: float = Field(default=1.0, gt=0, le=1.0)
    # The card under the text, chosen in `vp.framing` so that it stands out from the picture:
    # light with dark letters, or dark with white ones. None: nobody looked at the picture.
    tone: Literal["light", "dark"] | None = None

    @model_validator(mode="after")
    def _readable(self) -> GraphicSpec:
        if (self.template == "moment") != (self.moment is not None):
            raise ValueError("the template `moment` and its scene belong together")
        if self.moment is not None:
            return self
        limit = MAX_SCREEN_WORDS["ur" if self.language.lower().startswith("ur") else "en"]
        for line in (self.text, *self.items):
            if len(line.split()) > limit:
                raise ValueError(f"on-screen text has more than {limit} words: {line!r}")
        if self.template == "number":
            if not any(ch.isdigit() for ch in self.value):
                raise ValueError("a number graphic needs its figure in `value`")
        elif self.template == "list":
            if len(self.items) < 2:
                raise ValueError("a list graphic needs 2 to 4 items")
            if self.item_times_s and len(self.item_times_s) != len(self.items):
                raise ValueError("a list graphic needs one time per item")
        elif not self.text.strip():
            raise ValueError(f"{self.template} needs text")
        return self


class GraphicsClip(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["graphics"] = "graphics"
    clip_id: str
    track_id: str
    graphic_kind: str  # title|lower_third|callout|chapter_card|end_screen
    artifact: ArtifactRef | None = None  # a ready picture, or `spec` for drawn text
    spec: GraphicSpec | None = None
    timeline_start_s: float = Field(ge=0)
    timeline_end_s: float = Field(gt=0)
    transforms: tuple[Transform, ...] = ()

    @model_validator(mode="after")
    def _one_source(self) -> GraphicsClip:
        if (self.artifact is None) == (self.spec is None):
            raise ValueError(f"graphic {self.clip_id}: give either an artifact or a spec")
        if self.timeline_end_s <= self.timeline_start_s:
            raise ValueError(f"graphic {self.clip_id}: end must exceed start")
        return self


class Transition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    transition_id: str
    kind: str  # cut|j_cut|l_cut|cross_dissolve|dip_to_color|zoom|slide
    at_s: float = Field(ge=0)
    duration_s: float = Field(default=0.0, ge=0)  # 0 for cuts
    from_clip_id: str | None = None
    to_clip_id: str | None = None


# --- pinned owner inserts -----------------------------------------------------


class ScriptSegmentAnchor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["script_segment"] = "script_segment"
    segment_id: str


class SceneAnchor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["scene"] = "scene"
    scene_id: str


class SemanticAnchor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["semantic"] = "semantic"
    description: str
    confirmed_by_human: bool = False  # requires human confirmation (§5.8)


class TimecodeAnchor(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["timecode"] = "timecode"
    t_s: float = Field(ge=0)
    narration_frozen: bool = False  # timecode fallback only after timings frozen (§5.8)


Anchor = Annotated[
    ScriptSegmentAnchor | SceneAnchor | SemanticAnchor | TimecodeAnchor,
    Field(discriminator="kind"),
]


class InsertTreatment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    placement: Literal["full_frame", "pip", "split_screen", "background"] = "full_frame"
    trim_in_s: float | None = None
    trim_out_s: float | None = None
    photo_animation: Literal["none", "pan", "zoom", "pan_zoom"] = "pan_zoom"
    hold_s: float | None = None  # photo hold duration
    fit: Literal["crop", "blur_fill", "reframe"] = "crop"
    audio: Literal["mute", "duck", "use_own", "clip_audio", "duck_under_narration"] = "duck"


class PinnedInsert(BaseModel):
    """Owner insert pinned to an anchor. Timing reconciliation, automated
    editing and fallback must never drop, move or cover it (brief §5.8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    insert_id: str
    anchor: Anchor
    media: ArtifactRef
    treatment: InsertTreatment
    realized_clip_id: str | None = None  # set during compilation; identity persists


# --- timeline ----------------------------------------------------------------


class TrackKind(StrEnum):
    VIDEO = "video"
    AUDIO = "audio"
    CAPTION = "caption"
    OVERLAY = "overlay"
    GRAPHICS = "graphics"
    TRANSITION = "transition"
    MUSIC = "music"
    SFX = "sfx"


class Track(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    track_id: str
    kind: TrackKind
    name: str = ""


class ColorMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    colorspace: str = "bt709"
    transfer: str = "bt709"
    primaries: str = "bt709"
    look: str = "neutral"  # optional per-style LUT/look (§5.13)


class Timeline(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = TIMELINE_SCHEMA_VERSION
    timeline_id: str
    job_id: str
    tenant_id: str
    version: int = 1  # immutable versions; every human edit creates a new one (§5.13)
    parent_version: int | None = None
    fps: float = Field(default=30.0, gt=0)
    width: int = Field(default=1920, ge=1)
    height: int = Field(default=1080, ge=1)
    aspect_ratio: str = "16:9"
    audio_sample_rate: int = Field(default=48000, gt=0)
    color: ColorMetadata = ColorMetadata()
    tracks: tuple[Track, ...] = ()
    video_clips: tuple[VideoClip | StillClip, ...] = ()
    audio_clips: tuple[AudioClip, ...] = ()
    caption_clips: tuple[CaptionClip, ...] = ()
    graphics_clips: tuple[GraphicsClip, ...] = ()
    transitions: tuple[Transition, ...] = ()
    pinned_inserts: tuple[PinnedInsert, ...] = ()
    duration_s: float = Field(gt=0)
    notes: str = ""

    @model_validator(mode="before")
    @classmethod
    def _deterministic_order(cls, data: Any) -> Any:
        """Deterministic ordering within each collection (§5.14): sort by
        (timeline_start_s, clip_id) before validation freezes the model."""
        if isinstance(data, dict):
            for name in ("video_clips", "audio_clips", "caption_clips", "graphics_clips"):
                items = data.get(name) or []
                data[name] = sorted(
                    items,
                    key=lambda c: (
                        float(getattr(c, "timeline_start_s", 0.0) or 0.0),
                        str(getattr(c, "clip_id", "")),
                    ),
                )
        return data

    @model_validator(mode="after")
    def _validate(self) -> Timeline:
        track_ids = [t.track_id for t in self.tracks]
        if len(track_ids) != len(set(track_ids)):
            raise ValueError("duplicate track ids")
        track_kinds = {t.track_id: t.kind for t in self.tracks}

        clips: list[Any] = [
            *self.video_clips,
            *self.audio_clips,
            *self.caption_clips,
            *self.graphics_clips,
        ]
        ids = [c.clip_id for c in clips]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate clip ids")

        for c in clips:
            if c.track_id not in track_kinds:
                raise ValueError(f"clip {c.clip_id} references unknown track {c.track_id}")
            expected = {
                "video": (TrackKind.VIDEO,),
                "still": (TrackKind.VIDEO,),
                "audio": (TrackKind.AUDIO,),
                "music": (TrackKind.MUSIC,),
                "sfx": (TrackKind.SFX,),
                "caption": (TrackKind.CAPTION,),
                "graphics": (TrackKind.GRAPHICS,),
            }[getattr(c, "kind", "audio")]
            if track_kinds[c.track_id] not in expected:
                raise ValueError(
                    f"clip {c.clip_id} of kind {getattr(c, 'kind', 'audio')} on wrong-kind "
                    f"track {c.track_id} ({track_kinds[c.track_id]})"
                )

        # Video clips on the same video track must not overlap.
        per_track_clips: dict[str, list[BaseClip]] = {}
        for c in self.video_clips:
            per_track_clips.setdefault(c.track_id, []).append(c)
        for track_id, tclips in per_track_clips.items():
            ordered = sorted(tclips, key=lambda c: c.timeline_start_s)
            for prev, nxt in pairwise(ordered):
                if prev.timeline_start_s + prev.timeline_duration_s > nxt.timeline_start_s + 1e-6:
                    raise ValueError(
                        f"video clips overlap on track {track_id}: {prev.clip_id} and {nxt.clip_id}"
                    )

        # Pinned inserts: unique, and realized exactly once when realized.
        insert_ids = [p.insert_id for p in self.pinned_inserts]
        if len(insert_ids) != len(set(insert_ids)):
            raise ValueError("duplicate pinned insert ids")
        realized = [c.insert_id for c in self.video_clips if c.is_pinned_insert]
        for p in self.pinned_inserts:
            count = realized.count(p.insert_id)
            if p.realized_clip_id is not None and count != 1:
                raise ValueError(
                    f"pinned insert {p.insert_id} marked realized but appears {count}x"
                )
        if self.duration_s <= 0:
            raise ValueError("duration_s must be positive")
        return self


def timeline_hash(timeline: Timeline) -> str:
    from vp.hashing import canonical_hash

    return canonical_hash(timeline)
