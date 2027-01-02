"""Keep people in the picture and text off their faces.

Three answers for a finished timeline, all free and made on this computer:
* which part of a wide clip an upright video shows (`crop_fit.rect`): the people, and the person
  with hands and the thing in use when the check of the pictures said where they are (`keep` in
  the clip's `visual_intent`). A part too wide for the phone stands on a blurred ground;
* where drawn text stands (`GraphicSpec.place`): the first good place without a face under
  it, smaller if needed, on a card that stands out from the picture. When a face has no place
  beside it, the picture makes room: it stands lower in an upright video, and a photo moves less.
  With no place the text is left out, `notes` says so, and the upright video tries again;
* whether clips may stand side by side (`window`). A window shows only a part of its clip.
  A picture without one main thing stands whole in its window. When a window could lose the
  person, the clips follow each other full screen instead, at the same moments.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise, product
from pathlib import Path
from typing import Any, Literal

from vp.domain.timeline import (
    CropFit,
    GraphicsClip,
    GraphicSpec,
    Moment,
    StillClip,
    Timeline,
    Transform,
    Transition,
    VideoClip,
)
from vp.media.paint import ON_PICTURE, PERSON_TALL, SIDE, clip_at, speaks
from vp.media.people import (
    Face,
    FaceFinderError,
    Light,
    busiest_part,
    check_ready,
    faces_shown,
)
from vp.media.renderer import window_rects
from vp.observability import get_logger

Clip = VideoClip | StillClip
Tone = Literal["light", "dark"]
Rect = tuple[float, float, float, float]  # x, y, width, height as shares of a picture
WHOLE: Rect = (0.0, 0.0, 1.0, 1.0)
WIDE = 16 / 9

_logger = get_logger("vp.framing")

NO_FACE = "No face found in"  # begins a note that is only for information
TEXT_CARD = "local_card"  # the provider of a picture that is only a drawn text
CARD_SEEN_S = 0.2  # a shorter look at it, as the scene comes or goes, disturbs nobody
CIRCLE_LEAST_S = 1.2  # shorter, nobody sees where it points
MOST_COVERED = 0.02  # of a face, by the box around a text; the text itself is smaller
CLOSER_FROM = 1.15
FASTEST_MOVE = 0.09  # of the picture in a second, for a still picture
NEARLY_ALL = 0.9  # of a clip: a window that shows so much loses nothing important
# The rows where a text may stand: above the captions, below the edge (and the phone's bars).
TEXT_ROWS_WIDE = (0.04, 0.69)
TEXT_ROWS_TALL = (0.1, 0.58)
ON_THE_CHEST = 0.65  # how far down a text may go under the face of the speaking person
READ_S, READ_WORD_S = 1.8, 0.35  # a text stays at least so long, and so long for each word
CAPTIONS_TALL: Rect = (0.08, 0.67, 0.84, 0.14)  # where two lines of captions stand
CLOSER_VIEWS = (0.92, 0.86, 0.8)  # a little closer lifts a low face above the captions
# Parts of a wide picture that stand on a blurred ground in an upright video, as shares of the
# width. Narrower: the ground would be two thin stripes. Wider: the picture gets too small.
BAND = (0.36, 0.8)
BAND_CLOSER = 1.12  # a photo there begins with a little more around the main thing
BAND_MIDDLES = (0.5, 0.45, 0.4)
EDGE_SLACK = 0.03  # the edges of the main thing are answered in tenths
# Of the main face, by area: a person who belongs to the scene and not one who stands by. Seen
# from the side a face is measured smaller: the two elders of test video 3 have 0.55 and 0.49.
AS_LARGE = 0.4
MOST_PEOPLE = 4
CALMER = (0.5, 0.25, 0.0)  # how much of its movement a photo keeps when a text needs the room
WHOLE_CLOSER = 1.05  # the slow movement of a picture that stands whole in its window
TEXT_LEFT_OUT = "text_left_out"  # in the clip's `visual_intent`, for the upright video
LOW_BAND = (0.35, 0.665)  # the rows of a picture that makes room for a text above it
CARD_LIGHT = {"light": 0.94, "dark": 0.05}  # how bright the two cards are, as `Light`


@dataclass(frozen=True)
class Seen:
    """What is known about the picture of one clip."""

    shape: float  # width / height
    faces: tuple[Face, ...]
    keep: tuple[float, float] | None = None  # left and right edge of what must stay whole
    light: tuple[Light, ...] = ()


def look_at(
    clips: Sequence[Clip], read: Callable[[str], bytes], suffix: Callable[[str], str]
) -> dict[str, Seen]:
    """The faces of each clip by clip id. A clip that cannot be read has no entry."""
    seen: dict[str, Seen] = {}
    with tempfile.TemporaryDirectory(prefix="vp_people_", ignore_cleanup_errors=True) as folder:
        for clip in clips:
            aid = clip.artifact.artifact_id
            media = Path(folder) / f"{aid}{suffix(clip.artifact.media_type)}"
            try:
                media.write_bytes(read(aid))
                length = clip.source_out_s - clip.source_in_s
                shape, faces, light = faces_shown(media, clip.source_in_s, length)
            except (KeyError, OSError, FaceFinderError, subprocess.SubprocessError) as exc:
                _logger.warning("framing.not_looked_at", clip_id=clip.clip_id, reason=str(exc))
                continue
            finally:
                media.unlink(missing_ok=True)
            faces = [Face(f.at_s / clip.speed, f.x, f.y, f.w, f.h, f.sure) for f in faces]
            keep = _kept(clip.visual_intent.get("keep"), shape, faces)
            seen[clip.clip_id] = Seen(shape, tuple(faces), keep, light)
    return seen


def _kept(said: Any, shape: float, faces: Sequence[Face]) -> tuple[float, float] | None:
    """The edges of the main thing in the whole source, or None when they are not believed.

    A model said them. When there are sure faces and none of them is inside, it may be wrong, and
    a wrong answer must never cost a face."""
    try:
        left, right = (float(edge) for edge in said)
    except (TypeError, ValueError):
        return None
    if not (0 <= left < right <= 1 and right - left >= 0.05):
        return None
    if shape > WIDE + 0.01:  # it was asked about the middle 16:9 part
        part = WIDE / shape
        left, right = ((1 - part) / 2 + edge * part for edge in (left, right))
    sure = [f for f in faces if not f.maybe]
    if sure and not any(f.x >= left - EDGE_SLACK and f.x + f.w <= right + EDGE_SLACK for f in sure):
        return None
    return left, right


# --- which part of a clip is shown --------------------------------------------


def _importance(face: Face) -> float:
    """A large face counts most. The model is surest of one that looks this way: the speaker."""
    return float((face.w * face.h) ** 0.75 * face.sure**3)


def best_view(seen: Seen, shape: float, closer: float = 1.0) -> Rect | None:
    """The part with this shape that keeps the important people whole; None for the middle.

    `closer` below 1 shows less of a wide picture: its lower part, that much of the height."""
    w, h = min(1.0, shape / seen.shape), min(1.0, seen.shape / shape)
    sure = [f for f in seen.faces if not f.maybe]  # to move a text a "maybe" is enough
    sideways = w < h
    keep = seen.keep if sideways and _nearly_fits(seen.keep, w) else None
    if keep and keep[1] - keep[0] > w - 0.002:
        keep = sum(keep) / 2 - w / 2 + 0.001, sum(keep) / 2 + w / 2 - 0.001
    if not (sure or keep) or w * h > 0.98:
        return None
    if closer < 1:
        if not sideways:
            return None
        w *= closer
    room = 1 - (w if sideways else h)
    # A large face counts most, but a group of others still counts.
    weight = [_importance(f) for f in sure]
    total = sum(weight)

    def worth(edge: float) -> float:
        size = w if sideways else h
        value = kept = middle = 0.0
        for face, heavy in zip(sure, weight, strict=True):
            first, length = (face.x, face.w) if sideways else (face.y, face.h)
            # The whole head and some air. A head too large for the view belongs in its middle.
            first, length = first + length / 2, min(1.7 * length, 0.98 * size)
            first -= length / 2
            # At the edge of the clip there is no more air to keep.
            first, length = max(0.0, first), min(1.0, first + length) - max(0.0, first)
            inside = min(first + length, edge + size) - max(first, edge)
            part = max(0.0, inside / length)
            # Half a face at the edge looks worse than nobody there.
            value += heavy * (1.0 if part > 0.99 else -0.5 * part)
            if part > 0.99:
                kept += heavy
                middle += heavy * (first + length / 2)
        if kept:  # among equal ones, the people in the middle of the picture
            value -= 0.4 * total * abs(middle / kept - (edge + size / 2)) / size
        # Among equal places the main thing stands in the middle, or else the middle is shown.
        ideal = min(room, max(0.0, sum(keep) / 2 - size / 2)) if keep else room / 2
        return (value / total if total else 0.0) - 0.3 * abs(edge - ideal)

    edges = [round(room * n / 200, 4) for n in range(201)]
    if keep and closer == 1:
        whole = [e for e in edges if e <= keep[0] + 1e-3 and e + w >= keep[1] - 1e-3]
        if whole and _halves(sure, (max(whole, key=worth), w)) <= _halves(
            sure, _across(best_view(replace(seen, keep=None), shape), w)
        ):
            edges = whole
        else:
            keep = None
    edge = max(edges, key=worth)
    if closer < 1:
        rect = (edge, round(1 - closer, 4), round(w, 4), closer)
        shown = [f for f in sure if f.x < edge + w and f.x + f.w > edge]
        cut = any(f.y - 0.4 * f.h < rect[1] for f in shown)  # the hair counts too
        return None if cut else rect
    if abs(edge - room / 2) < 0.02:
        return None
    return (edge, 0.0, round(w, 4), 1.0) if sideways else (0.0, edge, 1.0, round(h, 4))


def _nearly_fits(keep: tuple[float, float] | None, w: float) -> bool:
    """The edges are only known to a tenth, so a thin slice at each side may go."""
    return keep is not None and keep[1] - keep[0] <= 1.1 * w


def _across(view: Rect | None, w: float) -> tuple[float, float]:
    """Left edge and width of a view; None is the middle."""
    return (view[0], view[2]) if view else ((1 - w) / 2, w)


def _halves(faces: Sequence[Face], view: tuple[float, float]) -> int:
    """How many faces the edge of a view cuts."""
    left, w = view
    return sum(
        f.x < edge - 0.1 * f.w and f.x + f.w > edge + 0.1 * f.w
        for f in faces
        for edge in (left, left + w)
        if 0.001 < edge < 0.999
    )


def _others_in_the_scene(seen: Seen, left: float, right: float) -> list[Face]:
    """People outside this part who are about as large as the one in it: they belong together.

    Small faces stand by, and a crowd is no scene of a few people."""
    if len({f.at_s for f in seen.faces}) > 1:  # a film: one face at many moments is one person
        return []
    sure = [f for f in seen.faces if not f.maybe]
    inside = [f.w * f.h for f in sure if f.x < right and f.x + f.w > left]
    if not inside or len(sure) > MOST_PEOPLE:
        return []
    return [
        f
        for f in sure
        if (f.x >= right or f.x + f.w <= left) and f.w * f.h >= AS_LARGE * max(inside)
    ]


def _band(seen: Seen, shape: float, more: float = 1.0) -> Rect | None:
    """The main thing with its faces whole, when it is too wide for this upright shape.

    `more`: how much wider than needed."""
    if seen.keep is None or shape >= 1 or seen.shape <= shape:
        return None
    left, right = seen.keep
    if _nearly_fits(seen.keep, shape / seen.shape):
        return None
    for _ in seen.faces:  # a face at the edge is taken in whole; that may reach the next one
        for f in seen.faces:
            if not f.maybe and f.x < right and f.x + f.w > left:
                left, right = min(left, f.x - 0.15 * f.w), max(right, f.x + 1.15 * f.w)
    # The shares are meant for a 16:9 picture. In a narrower one the same part is taller.
    least, most = (limit * WIDE / seen.shape for limit in BAND)
    most += EDGE_SLACK
    if others := _others_in_the_scene(seen, left, right):
        # Who is spoken to belongs in the picture too, and the whole picture shows them.
        left = min(left, *(f.x - 0.15 * f.w for f in others))
        right = max(right, *(f.x + 1.15 * f.w for f in others))
        most = 1.0
    left, right = max(0.0, left), min(1.0, right)
    if right - left > min(1.0, most):
        return None
    w = min(1.0, max(least, more * (right - left)))
    x = min(1 - w, max(0.0, (left + right - w) / 2))
    return round(x, 4), 0.0, round(w, 4), 1.0


def _own_place(clip: Clip, timeline: Timeline) -> Rect:
    """The part of the screen a clip fills."""
    if clip.window is not None:
        x, y, w, h = window_rects(clip.window.count, timeline.width, timeline.height)[
            clip.window.index
        ]
        return x / timeline.width, y / timeline.height, w / timeline.width, h / timeline.height
    if clip.panel != "full":
        return 0.0, 0.0 if clip.panel == "top" else 0.5, 1.0, 0.5
    return WHOLE


def _view(clip: Clip, seen: Seen, shape: float) -> Rect:
    """The part of the source that fills its place, larger than the source for a small picture."""
    small = clip.crop_fit.mode in ("blur_fill", "contain")
    if clip.crop_fit.rect:
        x, y, w, h = clip.crop_fit.rect
        part = seen.shape * w / h
        if not small:  # of a part with another shape the middle is shown
            across, down = min(1.0, shape / part) * w, min(1.0, part / shape) * h
            return x + (w - across) / 2, y + (h - down) / 2, across, down
        if part < shape:
            return x + (w - w * shape / part) / 2, y, w * shape / part, h
        # Full width, and the middle of the part stands at `middle` of the screen.
        tall = h * part / shape
        edge = min(tall - h, max(0.0, clip.crop_fit.middle * tall - h / 2))
        return x, y - edge, w, tall
    w = shape / seen.shape
    w, h = (w, 1.0) if (w > 1) == small else (1.0, 1 / w)
    return (1 - w) / 2, (1 - h) / 2, w, h


def _phases(clip: Clip, seen: Seen, timeline: Timeline) -> list[tuple[Rect, Rect]]:
    """(its place on the screen, the part of the source there), one after the other.

    The first clip of a split screen is alone on the whole screen until the others join."""
    screen = timeline.width / timeline.height
    own = _own_place(clip, timeline)
    if clip.window is None or clip.window.index:
        return [(own, _view(clip, seen, screen * own[2] / own[3]))]
    fit = CropFit(mode=clip.crop_fit.mode, rect=clip.window.rect or clip.crop_fit.rect)
    beside = clip.model_copy(update={"crop_fit": fit})
    return [
        (WHOLE, _view(clip, seen, screen)),
        (own, _view(beside, seen, screen * own[2] / own[3])),
    ]


def _moved(clip: Clip, at_s: float) -> Transform:
    """Size and place of the picture at one moment; between two keys the larger one."""
    before = [t for t in clip.transforms if t.t_s <= at_s + 1e-6]
    after = [t for t in clip.transforms if t.t_s > at_s]
    if isinstance(clip, StillClip) and before and after:  # one even movement
        a, b = before[-1], after[0]
        p = (at_s - a.t_s) / (b.t_s - a.t_s)
        way = {k: getattr(a, k) + p * (getattr(b, k) - getattr(a, k)) for k in ("scale", "x", "y")}
        return Transform(t_s=at_s, **way)
    keys = [*before[-1:], *after[:1]]
    return max(keys, key=lambda t: t.scale) if keys else Transform(t_s=0.0)


def _moments(clip: Clip, faces: Sequence[Face]) -> list[tuple[Face, float]]:
    """Each face with the times to look at it: in a photo that moves, all the way along."""
    if not isinstance(clip, StillClip) or not clip.transforms:
        return [(face, face.at_s) for face in faces]
    length = clip.timeline_duration_s
    return [(face, length * n / 8) for face in faces for n in range(9)]


def on_screen(
    clip: Clip, seen: Seen, timeline: Timeline, *, hair: bool = True
) -> list[tuple[float, Rect]]:
    """(time in the film, head on the screen) for every face that is seen."""
    cut_x, cut_y, cut_w, cut_h = WHOLE
    if clip.crop_fit.mode == "blur_fill" and clip.crop_fit.rect:
        cut_x, cut_y, cut_w, cut_h = clip.crop_fit.rect  # around it is only the blurred ground
    heads = []
    for (px, py, pw, ph), (vx, vy, vw, vh) in _phases(clip, seen, timeline):
        for face, at_s in _moments(clip, seen.faces):
            # The model marks brow to chin. Hair and a small movement come on top.
            x, y, w, h = face.x, face.y, face.w, face.h
            if hair:
                x, y, w, h = x - 0.15 * w, y - 0.4 * h, 1.3 * w, 1.5 * h
            right, low = min(x + w, cut_x + cut_w), min(y + h, cut_y + cut_h)
            x, y = max(x, cut_x), max(y, cut_y)
            if right <= x or low <= y:
                continue
            x, y, w, h = (x - vx) / vw, (y - vy) / vh, (right - x) / vw, (low - y) / vh
            key = _moved(clip, at_s)
            left = min(1 - 1 / key.scale, max(0.0, 0.5 - (key.x + 0.5) / key.scale))
            top = min(1 - 1 / key.scale, max(0.0, 0.5 - (key.y + 0.5) / key.scale))
            x, y, w, h = (v * key.scale for v in (x - left, y - top, w, h))
            x0, y0, x1, y1 = max(0.0, x), max(0.0, y), min(1.0, x + w), min(1.0, y + h)
            if x1 > x0 and y1 > y0:
                place = (px + x0 * pw, py + y0 * ph, (x1 - x0) * pw, (y1 - y0) * ph)
                heads.append((clip.timeline_start_s + at_s, place))
    return heads


# --- where a text stands --------------------------------------------------------


def covered(text: Rect, head: Rect) -> float:
    """The share of the head that lies under the text."""
    across = min(text[0] + text[2], head[0] + head[2]) - max(text[0], head[0])
    down = min(text[1] + text[3], head[1] + head[3]) - max(text[1], head[1])
    return max(0.0, across) * max(0.0, down) / (head[2] * head[3])


def _lines(text: str, per_line: float) -> int:
    return max(1, -(-len(text) // max(1, int(per_line))))


def _needs(spec: GraphicSpec, tall: bool, column: float = 0.94) -> tuple[float, float]:
    """Width and height of a text in pixels at full size, rather too much than too little.

    `column`: the share of the screen's width it may use."""
    ur = spec.language.lower().startswith("ur")
    screen = 1080 if tall else 1920
    if spec.template == "list":
        letter, row = (72, 171 if ur else 122) if tall else (84, 197 if ur else 137)
        head = (175 if ur else 125) if spec.text else 0
        widest = max(len(item) for item in spec.items) * letter * 0.5 + 110
        return min(0.9 * screen, widest), len(spec.items) * (row + 20) + head
    if spec.template == "chapter":
        return min(0.95 * screen, len(spec.text) * 30 + 180), 160.0
    if spec.template == "number":
        return column * screen, 660.0 if ur else 550.0
    letter = 158 if tall else 150
    lines = min(3 if tall else 2, _lines(spec.text, (column * screen - 130) / (letter * 0.45)))
    line = letter * (1.85 if ur else 1.12)
    return column * screen, lines * line + (110 if spec.template == "hook_rise" else 80)


def place_for(
    spec: GraphicSpec, heads: Sequence[Rect], tall: bool, low: float | None = None
) -> tuple[Rect, float] | None:
    """The best place without a face: as large as possible, and near the usual place.

    `low`: how far down it may go, if not as usual."""
    screen_w, screen_h = (1080, 1920) if tall else (1920, 1080)
    first, last = TEXT_ROWS_TALL if tall else TEXT_ROWS_WIDE
    last = low or last
    ur = spec.language.lower().startswith("ur")
    best: tuple[float, Rect, float] | None = None
    for size in (1.0,) if spec.template == "chapter" else (1.0, 0.85, 0.72, 0.6):
        needs_w, needs_h = _needs(spec, tall)
        h = needs_h * size / screen_h
        if spec.template == "list":
            w = needs_w * size / screen_w
            # Beside the picture's middle, on the side where reading starts.
            start, end = (0.96 - w, 0.04) if ur else (0.04, 0.96 - w)
            columns = [(start, w, 0.0), (end, w, 0.05), (0.5 - w / 2, w, 0.1)]
        elif spec.template == "chapter":
            w = needs_w / screen_w
            columns = [(1 - w if ur else 0.0, w, 0.0)]
        else:
            # Half of an upright screen is narrow for a large text.
            half = 0.35 if tall else 0.15
            columns = [(0.03, 0.94, 0.0), (0.51, 0.46, half), (0.03, 0.46, half)]
        for x, w, dislike in columns:
            if spec.template not in ("list", "chapter"):
                h = _needs(spec, tall, w / size)[1] * size / screen_h
            if h > last - first:
                continue
            usual = first + 0.02 if spec.template == "chapter" else (first + last) / 2 - h / 2
            for n in range(9):
                y = first + (last - first - h) * n / 8
                place = (round(x, 4), round(y, 4), round(w, 4), round(h, 4))
                if any(covered(place, head) > MOST_COVERED for head in heads):
                    continue
                cost = dislike + 0.8 * (1 - size) + 0.3 * abs(y - usual)
                if best is None or cost < best[0] - 1e-9:
                    best = cost, place, size
    return (best[1], best[2]) if best else None


def _free_place(kind: str, heads: Sequence[Rect], tall: bool) -> Rect | None:
    """Room for a scene that lies on the picture: as large as possible and beside every face."""
    screen_w, screen_h = (1080, 1920) if tall else (1920, 1080)
    first, last = TEXT_ROWS_TALL if tall else TEXT_ROWS_WIDE
    wide, high = ON_PICTURE[kind][tall]
    # A stamp falls low on the picture, news comes from above, a calendar hangs at the side.
    usual_x, usual_y = {
        "stamp": (0.5, 1.0),
        "notice": (1.0, 0.0),
        "pages": (0.0, 0.3),
        "logo": (1.0, 0.1),
    }[kind]
    best: tuple[float, Rect] | None = None
    for size in (1.0, 0.85, 0.7, 0.6):
        w, h = wide * size / screen_w, high * size / screen_h
        if w > 0.94 or h > last - first:
            continue
        for across, down in product(range(7), range(7)):
            x = 0.03 + (0.94 - w) * across / 6
            y = first + (last - first - h) * down / 6
            place = (round(x, 4), round(y, 4), round(w, 4), round(h, 4))
            if any(covered(place, head) > MOST_COVERED for head in heads):
                continue
            far = abs(across / 6 - usual_x) + abs(down / 6 - usual_y)
            cost = 1.2 * (1 - size) + 0.2 * far
            if best is None or cost < best[0] - 1e-9:
                best = cost, place
    return best[1] if best else None


def _scene_placed(
    scene: GraphicsClip,
    clips: Sequence[Clip],
    seen: dict[str, Seen],
    timeline: Timeline,
    detail: Callable[[Clip, float], Rect | None],
) -> GraphicsClip | None:
    """A drawn scene where it covers no face and no written card; None if there is no such place."""
    spec = scene.spec
    assert spec is not None and spec.moment is not None
    moment, tall = spec.moment, timeline.height > timeline.width
    place: Rect | None = None
    if moment.kind in {"circle", *ON_PICTURE, *SIDE} and _over_writing(scene, clips):
        return None
    if moment.kind == "beside":
        return _beside_the_person(scene, clips, seen, timeline)
    film = timeline.model_copy(update={"video_clips": tuple(clips)})
    person = clip_at(film, scene.timeline_start_s + 0.05)
    if moment.kind in SIDE and person is not None and speaks(person):
        until = min(scene.timeline_end_s, person.timeline_start_s + person.timeline_duration_s)
        scene = scene.model_copy(update={"timeline_end_s": round(until, 3)})
        if not tall:
            return _beside_the_person(scene, clips, seen, timeline)
        # There the telephone covers everything, and the person would speak unseen: only its words.
        most = 3 if moment.hides_captions else 2  # more would be small above the captions
        words = Moment(
            kind="beside", look="right", lines=moment.lines[-most:], times_s=moment.times_s[-most:],
            marked=(moment.look,) if moment.look else moment.marked,
            hides_captions=moment.hides_captions,
        )  # fmt: skip
        scene = scene.model_copy(update={"spec": spec.model_copy(update={"moment": words})})
        return _beside_the_person(scene, clips, seen, timeline)
    if moment.kind == "circle":
        # Only round one thing in one picture, and never round a person: it would accuse them.
        at = scene.timeline_start_s
        clip = next(
            (c for c in clips if _under(scene, c) and c.timeline_start_s <= at + 0.05), None
        )
        known = seen.get(clip.clip_id) if clip else None
        if clip is None or known is None or known.faces or clip.window is not None:
            return None
        ends = min(scene.timeline_end_s, clip.timeline_start_s + clip.timeline_duration_s)
        part = detail(clip, at - clip.timeline_start_s) if ends - at >= CIRCLE_LEAST_S else None
        if part is None:
            return None
        shown = on_screen(
            clip,
            replace(known, faces=(Face((ends + at) / 2 - clip.timeline_start_s, *part, 1.0),)),
            timeline,
            hair=False,
        )
        low = TEXT_ROWS_TALL[1] if tall else TEXT_ROWS_WIDE[1]
        if not shown or shown[0][1][1] + shown[0][1][3] > low:
            return None  # cut off in this format, or under the captions
        place = shown[0][1]
        moment = moment.model_copy(update={"region": place})
        scene = scene.model_copy(update={"timeline_end_s": round(ends, 3)})
    elif moment.kind in ON_PICTURE:
        place = _free_place(moment.kind, _heads_under(scene, clips, seen, timeline), tall)
        if place is None:
            return None
    elif moment.kind in SIDE:
        # The telephone or the page stands on one half; the picture moves away to the other side.
        heads = _heads_under(scene, clips, seen, timeline)
        right, left = (
            sum(covered(half, (x - move, y, w, h)) for x, y, w, h in heads)
            for half, move in (((0.58, 0.0, 0.42, 1.0), 0.16), ((0.0, 0.0, 0.42, 1.0), -0.16))
        )
        place = (0.0, 0.0, 0.42, 1.0) if left < right else (0.58, 0.0, 0.42, 1.0)
    elif moment.kind == "route" and moment.pictures_at_s:
        at = scene.timeline_start_s + moment.pictures_at_s[0]
        over = [c for c in clips if c.timeline_start_s <= at and _under(scene, c)]
        if over and over[-1].visual_intent.get("provider") == TEXT_CARD:
            moment = moment.model_copy(update={"pictures_at_s": ()})  # writing is no photo
    spec = spec.model_copy(update={"place": place, "moment": moment})
    return scene.model_copy(update={"spec": spec})


HEAD_WIDE = 1.3  # hair and ears, as in `on_screen`


def _beside_the_person(
    scene: GraphicsClip, clips: Sequence[Clip], seen: dict[str, Seen], timeline: Timeline
) -> GraphicsClip | None:
    """Where the face is, and what of the next picture must be seen on the other half."""
    assert scene.spec is not None and scene.spec.moment is not None
    moment, tall = scene.spec.moment, timeline.height > timeline.width
    film = timeline.model_copy(update={"video_clips": tuple(clips)})
    person = clip_at(film, scene.timeline_start_s + 0.05)
    known = seen.get(person.clip_id) if person else None
    faces = [f for f in known.faces if not f.maybe] if known else []
    if person is None or known is None or not faces or abs(known.shape - WIDE) > 0.05:
        return None
    largest: dict[float, Face] = {}
    for face in faces:
        if (
            face.at_s not in largest
            or face.w * face.h > largest[face.at_s].w * largest[face.at_s].h
        ):
            largest[face.at_s] = face
    middles = sorted(f.x + f.w / 2 for f in largest.values())
    middle = middles[len(middles) // 2]
    if not 0.27 <= middle <= 0.73:
        return None  # the half screen would show an empty wall
    # With the hair, at every moment that was looked at, the head stays within its part.
    own = timeline.width / PERSON_TALL / WIDE if tall else 0.5
    if any(abs(f.x + f.w / 2 - middle) + HEAD_WIDE * f.w / 2 > own / 2 for f in largest.values()):
        return None
    thing, framed = 0.5, False
    if moment.pictures_at_s:
        following = clip_at(film, moment.pictures_at_s[0])
        there = seen.get(following.clip_id) if following else None
        if following is None or speaks(following) or following.window is not None:
            return None
        if not moment.lines and following.visual_intent.get("provider") == TEXT_CARD:
            return None  # too small to be read there
        if there is None or abs(there.shape - WIDE) > 0.12:
            framed = True  # nobody knows what would be cut off
        else:
            shape = timeline.width / (timeline.height - PERSON_TALL) if tall else WIDE / 2
            if there.keep and there.keep[1] - there.keep[0] > 1.1 * shape / WIDE:
                framed = True
            elif part := best_view(there, shape):
                thing = part[0] + part[2] / 2
    left = moment.kind == "beside" and moment.look == "left"  # in a message `look` is a word
    place = (0.0, 0.0, 0.5, 1.0) if left else (0.5, 0.0, 0.5, 1.0)
    sides = {"middles": (round(middle, 4), round(thing, 4)), "framed": framed}
    moment = moment.model_copy(update=sides)
    spec = scene.spec.model_copy(update={"place": place, "moment": moment})
    return scene.model_copy(update={"spec": spec})


def _over_writing(scene: GraphicsClip, clips: Sequence[Clip]) -> bool:
    """A card fills the screen with its own words: nothing can be read on top of them."""
    return any(
        min(scene.timeline_end_s, c.timeline_start_s + c.timeline_duration_s)
        - max(scene.timeline_start_s, c.timeline_start_s)
        > CARD_SEEN_S
        for c in clips
        if c.visual_intent.get("provider") == TEXT_CARD
    )


def _without_circles(timeline: Timeline) -> Timeline:
    """Nobody looked at the pictures, so nobody knows what a circle would go round."""
    kept = tuple(
        g
        for g in timeline.graphics_clips
        if not (g.spec and g.spec.moment and g.spec.moment.kind == "circle")
    )
    return timeline.model_copy(update={"graphics_clips": kept})


def _tone(place: Rect, under: Sequence[tuple[Clip, Seen]], timeline: Timeline) -> Tone | None:
    """The card that stands out more from the pictures around it, at its worst place."""
    contrasts: dict[Tone, list[float]] = {"light": [], "dark": []}
    x, y, w, h = place
    for clip, seen in under:
        for ((px, py, pw, ph), (vx, vy, vw, vh)), light in product(
            _phases(clip, seen, timeline), seen.light
        ):
            mean = sum(map(sum, light)) / (len(light) * len(light[0]))
            for n in range(12 * 8):
                at_x = x - 0.02 + (w + 0.04) * (n % 12) / 11
                at_y = y - 0.02 + (h + 0.04) * (n // 12) / 7
                if not (px <= at_x <= px + pw and py <= at_y <= py + ph):
                    continue
                source_x = vx + (at_x - px) / pw * vw
                source_y = vy + (at_y - py) / ph * vh
                value = mean  # the blurred ground
                if 0 <= source_x < 1 and 0 <= source_y < 1:
                    value = light[int(source_y * len(light))][int(source_x * len(light[0]))]
                for tone, found in contrasts.items():
                    pair = sorted((value + 0.05, CARD_LIGHT[tone] + 0.05))
                    found.append(pair[1] / pair[0])
    if not contrasts["light"]:
        return None
    worst = {tone: sorted(found)[len(found) // 5] for tone, found in contrasts.items()}
    return "light" if worst["light"] >= worst["dark"] else "dark"


def _may_move(clip: Clip, timeline: Timeline) -> bool:
    """Whether another part of the clip than its middle may be shown: in a wide film, in a window."""
    tall = timeline.height > timeline.width
    side = clip.window is not None
    fills = clip.crop_fit.mode in ("cover", "reframe")
    return (tall or side) and fills and clip.crop_fit.rect is None


def _on_ground(clip: Clip, part: Rect, middle: float) -> Clip:
    """This part over the full width of an upright screen, above and below it a blurred ground."""
    fit = CropFit(mode="blur_fill", rect=part, middle=round(middle, 4))
    # The whole screen would move, with the ground, so only a little; nothing slides out of it.
    keys = tuple(
        key.model_copy(update={"x": 0.0, "y": 0.0, "scale": 1 + n * (BAND_CLOSER - 1)})
        for n, key in enumerate(clip.transforms[:2])
    )
    return clip.model_copy(update={"crop_fit": fit, "transforms": keys})


def _makes_room(clip: Clip, seen: Seen, timeline: Timeline) -> Clip | None:
    """The clip lower and smaller, so that a text has room above it; None if a face is lost."""
    top, low = LOW_BAND
    shape = timeline.width / ((low - top) * timeline.height)
    part = best_view(seen, shape)
    if part is None:
        w, h = min(1.0, shape / seen.shape), min(1.0, seen.shape / shape)
        part = (1 - w) / 2, (1 - h) / 2, w, h
    sure = [f for f in seen.faces if not f.maybe]
    if sure:
        main = max(sure, key=_importance)
        inside = part[1] - 0.005 <= main.y and main.y + main.h <= part[1] + part[3] + 0.005
        if not inside or _halves([main], (part[0], part[2])):
            return None
    tall = timeline.width / (seen.shape * part[2] / part[3]) / timeline.height
    return _on_ground(clip, part, low - tall / 2)


def _in_view(clip: Clip, seen: Seen, timeline: Timeline, own: Rect) -> Clip:
    """The clip with its best part, a little closer if captions would lie on a face."""
    shape = timeline.width * own[2] / (timeline.height * own[3])
    if clip.window is not None and clip.window.index == 0:
        # Alone it fills the screen; beside the others it shows the part that suits its window.
        slot = clip.window.model_copy(update={"rect": best_view(seen, shape)})
        alone = best_view(seen, timeline.width / timeline.height)
        fit = CropFit(mode=clip.crop_fit.mode, rect=alone)
        return clip.model_copy(update={"window": slot, "crop_fit": fit})

    def view(rect: Rect | None) -> Clip:
        fit = CropFit(mode=clip.crop_fit.mode, rect=rect)
        return clip.model_copy(update={"crop_fit": fit})

    def under_captions(shown: Clip) -> float:
        still = shown.model_copy(update={"transforms": ()})
        heads = on_screen(still, seen, timeline)
        return max((covered(CAPTIONS_TALL, head) for _, head in heads), default=0.0)

    best = view(best_view(seen, shape))
    if own != WHOLE:
        return best
    if band := _band(seen, shape, 1.0 if not clip.transforms else BAND_CLOSER):
        ways = [_on_ground(clip, band, middle) for middle in BAND_MIDDLES]
        return min(ways, key=under_captions) if timeline.caption_clips else ways[0]
    if not timeline.caption_clips:
        return best
    least = under_captions(best)
    for closer in CLOSER_VIEWS:
        if least <= 0.1:
            break
        rect = best_view(seen, shape, closer)
        if rect and (now := under_captions(view(rect))) < least - 0.05:
            best, least = view(rect), now
    return best


# --- clips side by side ---------------------------------------------------------


def _keeps_the_person(clip: Clip, seen: Seen, timeline: Timeline) -> bool:
    """Whether a window surely shows what its clip is about.

    At every moment looked at, the most important face must be whole, and so must the main thing
    (`Seen.keep`). "No face" is no proof that nobody is there, so without either only a window that
    shows nearly all will do.
    """
    main: dict[float, Face] = {}
    for face in seen.faces:
        best = main.get(face.at_s)
        if not face.maybe and (best is None or _importance(face) > _importance(best)):
            main[face.at_s] = face
    for _, (x, y, w, h) in _phases(clip, seen, timeline):
        if min(1.0, w) * min(1.0, h) >= NEARLY_ALL:
            continue
        if not main and seen.keep is None:
            return False
        if seen.keep and (seen.keep[0] < x - EDGE_SLACK or seen.keep[1] > x + w + EDGE_SLACK):
            return False
        for f in main.values():  # with the hair, as far as the clip itself shows it
            left, right = max(0.0, f.x - 0.15 * f.w), min(1.0, f.x + 1.15 * f.w)
            top, low = max(0.0, f.y - 0.4 * f.h), min(1.0, f.y + 1.1 * f.h)
            if min(left - x, x + w - right, top - y, y + h - low) < -0.005:
                return False
    return True


def _one_after_another(clip: Clip, joined_s: float) -> Clip:
    """A clip of a split screen as a full picture in a time of its own.

    The others all join at `joined_s`: there the first one ends, and of three the last one waits
    for its turn."""
    assert clip.window is not None
    intent = {k: v for k, v in clip.visual_intent.items() if k != "window"}
    if "recipe" in intent:
        intent["recipe"] = "full"
    begins, length = clip.timeline_start_s, clip.timeline_duration_s
    if clip.window.index == 0:
        ends = min(begins + length, joined_s)
    else:
        turn = length / (clip.window.count - 1)
        ends = begins + clip.window.index * turn
        begins = ends - turn
    lasts = ends - begins
    changes: dict[str, Any] = {
        "window": None,
        "visual_intent": intent,
        "timeline_start_s": round(begins, 6),
        "source_out_s": round(clip.source_in_s + lasts * clip.speed, 6),
    }
    if isinstance(clip, StillClip) and len(clip.transforms) == 2:
        # The whole movement in less time, but not hectic.
        first, last = clip.transforms
        way = max(abs(first.scale - last.scale), abs(first.x - last.x), 1e-6)
        less = min(1.0, FASTEST_MOVE * lasts / way)
        changes["transforms"] = tuple(
            Transform(t_s=at, scale=1 + (k.scale - 1) * less, x=k.x * less, y=k.y * less)
            for at, k in ((0.0, first), (lasts, last))
        )
    return clip.model_copy(update=changes)


def _whole_in_its_window(clip: Clip, seen: Seen, timeline: Timeline) -> Clip | None:
    """One of two windows with its whole picture on a blurred ground; None where it must not.

    Only for a picture in which neither a face nor a main thing is known. Then a cut could lose
    what matters, and nothing is lost when all of it is shown."""
    assert clip.window is not None
    if clip.window.count != 2 or seen.keep is not None or seen.faces:
        return None
    fills = clip.crop_fit.mode in ("cover", "reframe") and clip.crop_fit.rect is None
    if not fills or _steps_closer(clip):
        return None
    own = _own_place(clip, timeline)
    if seen.shape <= timeline.width * own[2] / (timeline.height * own[3]):
        return None  # a narrow picture would become a stripe
    keys = tuple(
        key.model_copy(update={"x": 0.0, "y": 0.0, "scale": WHOLE_CLOSER if n else 1.0})
        for n, key in enumerate(clip.transforms[:2])
    )
    slot = clip.window.model_copy(update={"rect": None})
    fit = CropFit(mode="blur_fill")
    return clip.model_copy(update={"crop_fit": fit, "window": slot, "transforms": keys})


def _without_bad_splits(timeline: Timeline, seen: dict[str, Seen]) -> Timeline:
    """Split screens stay only where every window surely keeps its person."""
    bad: set[str] = set()
    whole: dict[str, Clip] = {}
    for planned in timeline.video_clips:
        clip = planned
        if clip.window is None:
            continue
        group, known = clip.window.group, seen.get(clip.clip_id)
        if known is not None and _may_move(clip, timeline):
            clip = _in_view(clip, known, timeline, _own_place(clip, timeline))
        if known is None:
            bad.add(group)
        elif not _keeps_the_person(clip, known, timeline):
            if shown := _whole_in_its_window(planned, known, timeline):
                whole[clip.clip_id] = shown
            else:
                bad.add(group)
    kept = {k: c for k, c in whole.items() if c.window and c.window.group not in bad}
    if kept:
        clips = tuple(kept.get(c.clip_id, c) for c in timeline.video_clips)
        timeline = timeline.model_copy(update={"video_clips": clips})
    if not bad:
        return timeline
    _logger.info("framing.no_split_screen", groups=sorted(bad))
    joined = {
        c.window.group: c.timeline_start_s
        for c in timeline.video_clips
        if c.window is not None and c.window.index
    }
    clips = tuple(
        _one_after_another(c, joined.get(c.window.group, timeline.duration_s))
        if c.window is not None and c.window.group in bad
        else c
        for c in timeline.video_clips
    )
    return _on_the_main_track(timeline.model_copy(update={"video_clips": clips}), timeline, bad)


def _on_the_main_track(now: Timeline, before: Timeline, bad: set[str]) -> Timeline:
    """The pictures of a dropped split screen are ordinary ones: on the track of the first, joined
    by cuts. On the track of a window the edit check would not look at them."""
    after = {c.clip_id: c for c in now.video_clips}
    tracks: dict[str, str] = {}
    links = list(now.transitions)
    for group in sorted(bad):
        row = sorted(
            (c for c in before.video_clips if c.window is not None and c.window.group == group),
            key=lambda c: c.window.index if c.window else 0,
        )
        tracks |= {c.clip_id: row[0].track_id for c in row}
        # What came after the split screen now follows its last picture.
        links = [
            t.model_copy(update={"from_clip_id": row[-1].clip_id})
            if t.from_clip_id == row[0].clip_id
            else t
            for t in links
        ]
        links += [
            Transition(
                transition_id=f"tr_{b.clip_id}",
                kind="cut",
                at_s=after[b.clip_id].timeline_start_s,
                from_clip_id=a.clip_id,
                to_clip_id=b.clip_id,
            )
            for a, b in pairwise(row)
        ]
    clips = tuple(
        c.model_copy(update={"track_id": tracks.get(c.clip_id, c.track_id)})
        for c in now.video_clips
    )
    links.sort(key=lambda t: t.at_s)
    return now.model_copy(update={"video_clips": clips, "transitions": tuple(links)})


# --- all for a whole timeline --------------------------------------------------


def _under(text: GraphicsClip, clip: Clip) -> bool:
    ends = clip.timeline_start_s + clip.timeline_duration_s
    return clip.timeline_start_s < text.timeline_end_s and ends > text.timeline_start_s


def _steps_closer(clip: Clip) -> bool:
    """A jump closer: two sizes at one moment. A lip-synced person has a rule of its own."""
    return clip.visual_intent.get("narration_aligned") is not True and any(
        b.scale >= CLOSER_FROM and b.t_s - a.t_s < 1e-6 for a, b in pairwise(clip.transforms)
    )


def _follows(clip: Clip, seen: Seen, timeline: Timeline, own: Rect) -> Clip:
    """The slow movement of a photo goes to the person or main thing and never loses it."""
    if not isinstance(clip, StillClip) or len(clip.transforms) != 2 or _steps_closer(clip):
        return clip
    if clip.crop_fit.mode == "blur_fill":  # `_on_ground` has chosen
        return clip
    if clip.window is not None:  # small, and cut close to its person: only a little closer
        begin, end = (key.model_copy(update={"x": 0.0, "y": 0.0}) for key in clip.transforms)
        near = (begin.model_copy(update={"scale": 1.0}), end.model_copy(update={"scale": 1.1}))
        return clip.model_copy(update={"transforms": near})
    still = clip.model_copy(update={"transforms": ()})
    sure = [f for f in seen.faces if not f.maybe]
    vx, _, vw, _ = _view(clip, seen, timeline.width * own[2] / (timeline.height * own[3]))
    boxes = [
        ((x - own[0]) / own[2], (y - own[1]) / own[3], w / own[2], h / own[3])
        for face in sure
        for _, (x, y, w, h) in on_screen(still, replace(seen, faces=(face,)), timeline)
    ]
    if boxes:  # the others stay in view as long as they fit
        largest = max(boxes, key=lambda b: b[2] * b[3])
        boxes = [b for b in boxes if b[2] * b[3] > 0.25 * largest[2] * largest[3]]
    sides = [(b[0], b[0] + b[2]) for b in boxes]
    if seen.keep:
        sides.append((max(0.0, (seen.keep[0] - vx) / vw), min(1.0, (seen.keep[1] - vx) / vw)))
    if not sides:
        return clip
    left, right = min(a for a, _ in sides), max(b for _, b in sides)
    top, low = (min(b[1] for b in boxes), max(b[1] + b[3] for b in boxes)) if boxes else (0.5, 0.5)
    # A little is always allowed: a person who fills the picture may lose a finger's width.
    most = max(1.1, 1 / max(right - left, low - top, 0.01))

    def held(first: float, last: float, scale: float) -> float:
        """The place across or down with this part in the middle, as far as the edge allows."""
        rim = (scale - 1) / 2
        return min(rim, max(-rim, (0.5 - (first + last) / 2) * scale))

    begin, end = clip.transforms
    if begin.scale == end.scale and begin.x != end.x:  # it slides
        if most >= begin.scale:  # as far to each side as the main part stays inside
            least_x = -0.5 + begin.scale * (0.5 - left)
            most_x = 0.5 - begin.scale * (right - 0.5)
            xs = [min(most_x, max(least_x, key.x)) for key in (begin, end)]
        if most < begin.scale or abs(xs[0] - xs[1]) < 0.4 * abs(begin.x - end.x):
            begin, end = begin.model_copy(update={"scale": 1.0}), end  # it comes closer instead
        else:
            y = held(top, low, begin.scale)
            keys = [
                key.model_copy(update={"x": round(x, 4), "y": round(y, 4)})
                for key, x in zip((begin, end), xs, strict=True)
            ]
            return clip.model_copy(update={"transforms": tuple(keys)})
    keys = []
    for key in (begin, end):
        scale = min(key.scale, most)
        at = {"x": round(held(left, right, scale), 4), "y": round(held(top, low, scale), 4)}
        keys.append(key.model_copy(update={"scale": round(scale, 4), **at}))
    return clip.model_copy(update={"transforms": tuple(keys)})


def _aimed(clip: Clip, heads: Sequence[tuple[float, Rect]], own: Rect) -> tuple[Transform, ...]:
    """The jump closer goes to the people; without any to the middle."""
    keys = []
    for key in clip.transforms:
        if key.scale >= CLOSER_FROM and not heads:
            key = key.model_copy(update={"x": 0.0, "y": 0.0})
        elif key.scale >= CLOSER_FROM:
            near = min(abs(at - clip.timeline_start_s - key.t_s) for at, _ in heads)
            now = [
                ((x - own[0]) / own[2], (y - own[1]) / own[3], w / own[2], h / own[3])
                for at, (x, y, w, h) in heads
                if abs(at - clip.timeline_start_s - key.t_s) <= near + 0.01
            ]
            left, right = min(r[0] for r in now), max(r[0] + r[2] for r in now)
            top, low = min(r[1] for r in now), max(r[1] + r[3] for r in now)
            if right - left > 0.9 / key.scale or low - top > 0.7 / key.scale:
                left, top, w, h = max(now, key=lambda r: r[2] * r[3])
                right, low = left + w, top + h
            most = (key.scale - 1) / 2
            # Faces a little above the middle of the closer picture.
            x = (0.5 - (left + right) / 2) * key.scale
            y = (0.5 - (top + low) / 2) * key.scale - 0.1
            key = key.model_copy(
                update={
                    "x": round(min(most, max(-most, x)), 4),
                    "y": round(min(most, max(-most, y)), 4),
                }
            )
        keys.append(key)
    return tuple(keys)


def _heads_under(
    text: GraphicsClip,
    clips: Sequence[Clip],
    seen: dict[str, Seen],
    timeline: Timeline,
    *,
    hair: bool = True,
) -> list[Rect]:
    """Every head on the screen while a text is shown."""
    return [
        head
        for clip in clips
        if _under(text, clip) and clip.clip_id in seen
        for _, head in on_screen(clip, seen[clip.clip_id], timeline, hair=hair)
    ]


def _calmer(clip: Clip, share: float) -> Clip:
    """A photo with only this share of its slow movement. A jump closer is a cut and stays."""
    if not isinstance(clip, StillClip) or not clip.transforms or _steps_closer(clip):
        return clip
    keys = tuple(
        k.model_copy(
            update={
                "scale": round(1 + (k.scale - 1) * share, 4),
                "x": round(k.x * share, 4),
                "y": round(k.y * share, 4),
            }
        )
        for k in clip.transforms
    )
    return clip.model_copy(update={"transforms": keys})


def _room_by_rest(
    text: GraphicsClip, clips: Sequence[Clip], seen: dict[str, Seen], timeline: Timeline
) -> tuple[tuple[Rect, float], list[Clip]] | None:
    """A place for a text that has none: a face grows into every free place when its photo moves
    towards it, so the photos under the text move less, at last not at all.

    The largest text wins, then the most movement. In a photo that stands still a text may also
    touch the hair, never the face."""
    assert text.spec is not None
    tall = timeline.height > timeline.width
    best: tuple[tuple[Rect, float], list[Clip]] | None = None
    for share in CALMER:
        calm = [_calmer(c, share) if _under(text, c) else c for c in clips]
        found = place_for(text.spec, _heads_under(text, calm, seen, timeline), tall)
        if found and (best is None or found[1] > best[0][1]):
            best = found, calm
    if best is None:
        found = place_for(text.spec, _heads_under(text, calm, seen, timeline, hair=False), tall)
        best = (found, calm) if found else None
    return best


def _for_the_upright(text: GraphicsClip, clips: Sequence[Clip]) -> list[Clip]:
    """The clips, the first one under this text with a note of it: the upright video is made from
    this edit, and its picture may have the room that is missing here."""
    under = [c.clip_id for c in clips if _under(text, c)]
    return [
        c.model_copy(
            update={
                "visual_intent": {**c.visual_intent, TEXT_LEFT_OUT: text.model_dump(mode="json")}
            }
        )
        if under[:1] == [c.clip_id]
        else c
        for c in clips
    ]


def _with_left_out_texts(timeline: Timeline) -> Timeline:
    """The upright edit with the texts that the wide one had no room for."""
    texts = [
        GraphicsClip.model_validate(c.visual_intent[TEXT_LEFT_OUT])
        for c in timeline.video_clips
        if TEXT_LEFT_OUT in c.visual_intent
    ]
    if not texts:
        return timeline
    clips = tuple(
        c.model_copy(
            update={
                "visual_intent": {k: v for k, v in c.visual_intent.items() if k != TEXT_LEFT_OUT}
            }
        )
        for c in timeline.video_clips
    )
    graphics = sorted([*timeline.graphics_clips, *texts], key=lambda g: g.timeline_start_s)
    notes = "\n".join(n for n in timeline.notes.splitlines() if not n.startswith("The text "))
    return timeline.model_copy(
        update={"video_clips": clips, "graphics_clips": tuple(graphics), "notes": notes}
    )


def _under_the_face(
    text: GraphicsClip, clips: Sequence[Clip], seen: dict[str, Seen], timeline: Timeline
) -> tuple[GraphicsClip, tuple[Rect, float]] | None:
    """A text for the speaking person of an upright film, who stays as large as they are: on the
    chest, above the captions. It may end with their shot when it has been read by then, because
    the next picture often has a face just there."""
    assert text.spec is not None
    film = timeline.model_copy(update={"video_clips": tuple(clips)})
    person = clip_at(film, text.timeline_start_s + 0.05)
    if person is None or not speaks(person):
        return None
    cut = round(person.timeline_start_s + person.timeline_duration_s, 3)
    read = max(READ_S, READ_WORD_S * len(text.spec.text.split()))
    ends = [text.timeline_end_s]
    if text.timeline_start_s + read <= cut < text.timeline_end_s:
        ends.append(cut)
    for end in ends:
        shown = text.model_copy(update={"timeline_end_s": end})
        heads = _heads_under(shown, clips, seen, timeline)
        found = place_for(text.spec, heads, True, ON_THE_CHEST)
        if found and found[0][2] >= 0.9:
            return shown, found
    return None


def _with_room(
    text: GraphicsClip, clips: Sequence[Clip], timeline: Timeline, seen: dict[str, Seen]
) -> list[Clip]:
    """The same clips; those under this text stand lower and smaller where they may."""
    before = {c.clip_id: c for c in timeline.video_clips}
    result = []
    for clip in clips:
        known, planned = seen.get(clip.clip_id), before[clip.clip_id]
        alone = clip.window is None and clip.panel == "full" and not _steps_closer(planned)
        if known and alone and _under(text, clip) and _may_move(planned, timeline):
            clip = _makes_room(planned, known, timeline) or clip
        result.append(clip)
    return result


def with_people_in_view(
    timeline: Timeline, read: Callable[[str], bytes], suffix: Callable[[str], str]
) -> Timeline:
    """The same edit with better pictures' parts and places for text. Nothing else changes."""
    tall = timeline.height > timeline.width
    if tall:
        timeline = _with_left_out_texts(timeline)
    notes = [timeline.notes] if timeline.notes else []
    try:  # even when nothing needs it now: the upright video, made later, will
        check_ready()
    except FaceFinderError as exc:
        _logger.warning("framing.no_face_finder", reason=str(exc))
        notes.append(f"{exc}. Texts and pictures stand in the middle, so look for covered faces.")
        timeline = _without_circles(_without_bad_splits(timeline, {}))
        return timeline.model_copy(update={"notes": "\n".join(notes)})
    texts = [g for g in timeline.graphics_clips if g.spec is not None]

    beside = [
        clip_at(timeline, at)
        for g in texts
        if g.spec and g.spec.moment and g.spec.moment.kind == "beside"
        for at in g.spec.moment.pictures_at_s
    ]
    wanted = [
        c
        for c in timeline.video_clips
        if c.window is not None
        or c in beside
        or _may_move(c, timeline)
        or _steps_closer(c)
        or (isinstance(c, StillClip) and c.transforms)
        or any(_under(g, c) for g in texts)
    ]
    if not wanted:
        return timeline
    seen = look_at(wanted, read, suffix)
    if unread := len(wanted) - len(seen):
        notes.append(f"{unread} of {len(wanted)} clips could not be searched for faces.")
    if empty := sum(not known.faces for known in seen.values()):
        middle = " Their middle is shown." if tall else ""
        notes.append(f"{NO_FACE} {empty} of {len(wanted)} clips.{middle}")
    splits = {c.window.group for c in timeline.video_clips if c.window}
    timeline = _without_bad_splits(timeline, seen)
    if lost := len(splits - {c.window.group for c in timeline.video_clips if c.window}):
        notes.append(f"{lost} split screen(s) became single pictures: a window cut off too much.")
    clips: list[Clip] = []
    for clip in timeline.video_clips:
        if known := seen.get(clip.clip_id):
            own = _own_place(clip, timeline)
            if _may_move(clip, timeline):
                clip = _in_view(clip, known, timeline, own)
            if _steps_closer(clip):
                still = clip.model_copy(update={"transforms": ()})
                aimed = _aimed(clip, on_screen(still, known, timeline), own)
                clip = clip.model_copy(update={"transforms": aimed})
            clip = _follows(clip, known, timeline, own)
        clips.append(clip)

    def detail(clip: Clip, at_s: float) -> Rect | None:
        known = seen[clip.clip_id]
        name = f"clip{suffix(clip.artifact.media_type)}"
        with tempfile.TemporaryDirectory(prefix="vp_people_", ignore_cleanup_errors=True) as folder:
            media = Path(folder) / name
            media.write_bytes(read(clip.artifact.artifact_id))
            return busiest_part(media, clip.source_in_s + at_s * clip.speed, known.keep)

    placed: list[GraphicsClip] = []
    for text in timeline.graphics_clips:
        if text.spec is not None and text.spec.moment is not None:
            scene = _scene_placed(text, clips, seen, timeline, detail)
            if scene is None:
                kind = text.spec.moment.kind
                notes.append(f"The scene {kind!r} is left out: it has no good place here.")
                _logger.warning("framing.scene_left_out", clip_id=text.clip_id, kind=kind)
                continue
            text = scene
        elif (spec := text.spec) is not None:
            found = place_for(spec, _heads_under(text, clips, seen, timeline), tall)
            large = spec.template not in ("list", "chapter")
            narrow = tall and (found is None or (large and found[0][2] < 0.9))
            if narrow and large and (under_face := _under_the_face(text, clips, seen, timeline)):
                text, found = under_face
            elif narrow:
                # Nowhere, or squeezed into half of the narrow screen.
                roomy = _with_room(text, clips, timeline, seen)
                better = place_for(spec, _heads_under(text, roomy, seen, timeline), tall)
                if better and (found is None or better[0][2] > found[0][2]):
                    found, clips = better, roomy
            if found is None and (room := _room_by_rest(text, clips, seen, timeline)):
                found, clips = room
            if found is None:
                if not tall:
                    clips = _for_the_upright(text, clips)
                said = spec.text or ", ".join(spec.items) or spec.value
                notes.append(f"The text {said!r} is left out: every place would cover a face.")
                _logger.warning("framing.text_left_out", clip_id=text.clip_id, text=said)
                continue
            under = [(c, seen[c.clip_id]) for c in clips if _under(text, c) and c.clip_id in seen]
            tone = _tone(found[0], under, timeline)
            spec = spec.model_copy(update={"place": found[0], "size": found[1], "tone": tone})
            text = text.model_copy(update={"spec": spec})
        placed.append(text)
    return timeline.model_copy(
        update={
            "video_clips": tuple(clips),
            "graphics_clips": tuple(placed),
            "notes": "\n".join(notes),
        }
    )
