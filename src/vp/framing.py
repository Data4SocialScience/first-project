"""Keep people in the picture and text off their faces.

Three answers for a finished timeline, all free and made on this computer:
* which part of a wide clip an upright video shows (`crop_fit.rect`). Until now it was
  always the middle, and people at the side were cut off;
* where drawn text stands (`GraphicSpec.place`): the first good place without a face under
  it, smaller if needed. With no such place the text is left out, and `notes` says so;
* whether clips may stand side by side (`window`). A window shows only a part of its clip.
  When that part could lose the person, or nobody can say what matters in the picture,
  the clips follow each other full screen instead, at the same moments.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from vp.domain.timeline import (
    CropFit,
    GraphicsClip,
    GraphicSpec,
    StillClip,
    Timeline,
    Transform,
    VideoClip,
)
from vp.media.people import Face, FaceFinderError, check_ready, faces_shown
from vp.media.renderer import window_rects
from vp.observability import get_logger

Clip = VideoClip | StillClip
Rect = tuple[float, float, float, float]  # x, y, width, height as shares of a picture
WHOLE: Rect = (0.0, 0.0, 1.0, 1.0)

_logger = get_logger("vp.framing")

NO_FACE = "No face found in"  # begins a note that is only for information
MOST_COVERED = 0.02  # of a face, by the box around a text; the text itself is smaller
CLOSER_FROM = 1.15
NEARLY_ALL = 0.9  # of a clip: a window that shows so much loses nothing important
# The rows where a text may stand: above the captions, below the edge (and the phone's bars).
TEXT_ROWS_WIDE = (0.04, 0.69)
TEXT_ROWS_TALL = (0.1, 0.58)
CAPTIONS_TALL: Rect = (0.08, 0.67, 0.84, 0.14)  # where two lines of captions stand
CLOSER_VIEWS = (0.92, 0.86, 0.8)  # a little closer lifts a low face above the captions


@dataclass(frozen=True)
class Seen:
    """What is known about the picture of one clip."""

    shape: float  # width / height
    faces: tuple[Face, ...]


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
                shape, faces = faces_shown(media, clip.source_in_s, length)
            except (KeyError, OSError, FaceFinderError, subprocess.SubprocessError) as exc:
                _logger.warning("framing.not_looked_at", clip_id=clip.clip_id, reason=str(exc))
                continue
            finally:
                media.unlink(missing_ok=True)
            faces = [Face(f.at_s / clip.speed, f.x, f.y, f.w, f.h, f.sure) for f in faces]
            seen[clip.clip_id] = Seen(shape, tuple(faces))
    return seen


# --- which part of a clip is shown --------------------------------------------


def _importance(face: Face) -> float:
    """A large face counts most. The model is surest of one that looks this way: the speaker."""
    return float((face.w * face.h) ** 0.75 * face.sure**3)


def best_view(seen: Seen, shape: float, closer: float = 1.0) -> Rect | None:
    """The part with this shape that keeps the important people whole; None for the middle.

    `closer` below 1 shows less of a wide picture: its lower part, that much of the height."""
    w, h = min(1.0, shape / seen.shape), min(1.0, seen.shape / shape)
    sure = [f for f in seen.faces if not f.maybe]  # to move a text a "maybe" is enough
    if not sure or w * h > 0.98:
        return None
    sideways = w < h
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
        return value / total - 0.3 * abs(edge - room / 2)

    edge = max((round(room * n / 200, 4) for n in range(201)), key=worth)
    if closer < 1:
        rect = (edge, round(1 - closer, 4), round(w, 4), closer)
        shown = [f for f in sure if f.x < edge + w and f.x + f.w > edge]
        cut = any(f.y - 0.4 * f.h < rect[1] for f in shown)  # the hair counts too
        return None if cut else rect
    if abs(edge - room / 2) < 0.02:
        return None
    return (edge, 0.0, round(w, 4), 1.0) if sideways else (0.0, edge, 1.0, round(h, 4))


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
    if clip.crop_fit.rect:
        return clip.crop_fit.rect
    w = shape / seen.shape
    small = clip.crop_fit.mode in ("blur_fill", "contain")
    w, h = (w, 1.0) if (w > 1) == small else (1.0, 1 / w)
    return (1 - w) / 2, (1 - h) / 2, w, h


def _moved(clip: Clip, at_s: float) -> Transform:
    """Size and place of the picture at one moment; between two keys the larger one."""
    before = [t for t in clip.transforms if t.t_s <= at_s + 1e-6]
    after = [t for t in clip.transforms if t.t_s > at_s]
    keys = [*before[-1:], *after[:1]]
    return max(keys, key=lambda t: t.scale) if keys else Transform(t_s=0.0)


def on_screen(clip: Clip, seen: Seen, timeline: Timeline) -> list[tuple[float, Rect]]:
    """(time in the film, head on the screen) for every face that is seen."""
    px, py, pw, ph = _own_place(clip, timeline)
    vx, vy, vw, vh = _view(clip, seen, timeline.width * pw / (timeline.height * ph))
    heads = []
    for face in seen.faces:
        # The model marks brow to chin. Hair and a small movement come on top.
        x, y, w, h = face.x - 0.15 * face.w, face.y - 0.4 * face.h, 1.3 * face.w, 1.5 * face.h
        x, y, w, h = (x - vx) / vw, (y - vy) / vh, w / vw, h / vh
        key = _moved(clip, face.at_s)
        left = min(1 - 1 / key.scale, max(0.0, 0.5 - (key.x + 0.5) / key.scale))
        top = min(1 - 1 / key.scale, max(0.0, 0.5 - (key.y + 0.5) / key.scale))
        x, y, w, h = (v * key.scale for v in (x - left, y - top, w, h))
        x0, y0, x1, y1 = max(0.0, x), max(0.0, y), min(1.0, x + w), min(1.0, y + h)
        if x1 > x0 and y1 > y0:
            place = (px + x0 * pw, py + y0 * ph, (x1 - x0) * pw, (y1 - y0) * ph)
            heads.append((clip.timeline_start_s + face.at_s, place))
    return heads


# --- where a text stands --------------------------------------------------------


def covered(text: Rect, head: Rect) -> float:
    """The share of the head that lies under the text."""
    across = min(text[0] + text[2], head[0] + head[2]) - max(text[0], head[0])
    down = min(text[1] + text[3], head[1] + head[3]) - max(text[1], head[1])
    return max(0.0, across) * max(0.0, down) / (head[2] * head[3])


def _lines(text: str, per_line: float) -> int:
    return max(1, -(-len(text) // max(1, int(per_line))))


def _needs(spec: GraphicSpec, tall: bool) -> tuple[float, float]:
    """Width and height of a text in pixels at full size, rather too much than too little."""
    ur = spec.language.lower().startswith("ur")
    screen = 1080 if tall else 1920
    if spec.template == "list":
        letter, row = (72, 171 if ur else 122) if tall else (84, 197 if ur else 137)
        head = (150 if ur else 100) if spec.text else 0
        widest = max(len(item) for item in spec.items) * letter * 0.5 + 110
        return min(0.9 * screen, widest), len(spec.items) * (row + 20) + head
    if spec.template == "chapter":
        return min(0.95 * screen, len(spec.text) * 30 + 180), 160.0
    if spec.template == "number":
        return 0.94 * screen, 620.0 if ur else 500.0
    letter = 158 if tall else 150
    lines = min(3 if tall else 2, _lines(spec.text, 0.85 * screen / (letter * 0.45)))
    line = letter * (1.85 if ur else 1.12)
    return 0.94 * screen, lines * line + (70 if spec.template in ("hook_band", "hook_rise") else 0)


def place_for(spec: GraphicSpec, heads: Sequence[Rect], tall: bool) -> tuple[Rect, float] | None:
    """The best place without a face: as large as possible, and near the usual place."""
    screen_w, screen_h = (1080, 1920) if tall else (1920, 1080)
    first, last = TEXT_ROWS_TALL if tall else TEXT_ROWS_WIDE
    ur = spec.language.lower().startswith("ur")
    needs_w, needs_h = _needs(spec, tall)
    best: tuple[float, Rect, float] | None = None
    for size in (1.0,) if spec.template == "chapter" else (1.0, 0.85, 0.72, 0.6):
        h = needs_h * size / screen_h
        if h > last - first:
            continue
        if spec.template == "list":
            w = needs_w * size / screen_w
            # Beside the picture's middle, on the side where reading starts.
            start, end = (0.96 - w, 0.04) if ur else (0.04, 0.96 - w)
            columns = [(start, w, 0.0), (end, w, 0.05), (0.5 - w / 2, w, 0.1)]
        elif spec.template == "chapter":
            w = needs_w / screen_w
            columns = [(1 - w if ur else 0.0, w, 0.0)]
        else:
            columns = [(0.03, 0.94, 0.0), (0.51, 0.46, 0.15), (0.03, 0.46, 0.15)]
        usual = first + 0.02 if spec.template == "chapter" else (first + last) / 2 - h / 2
        for x, w, dislike in columns:
            for n in range(9):
                y = first + (last - first - h) * n / 8
                place = (round(x, 4), round(y, 4), round(w, 4), round(h, 4))
                if any(covered(place, head) > MOST_COVERED for head in heads):
                    continue
                cost = dislike + 0.8 * (1 - size) + 0.3 * abs(y - usual)
                if best is None or cost < best[0] - 1e-9:
                    best = cost, place, size
    return (best[1], best[2]) if best else None


def _may_move(clip: Clip, timeline: Timeline) -> bool:
    """Whether another part of the clip than its middle may be shown.

    In a wide film only for the later windows: the first one is a full picture before.
    """
    tall = timeline.height > timeline.width
    side = clip.window is not None and clip.window.index > 0
    fills = clip.crop_fit.mode in ("cover", "reframe")
    return (tall or side) and fills and clip.crop_fit.rect is None


def _in_view(clip: Clip, seen: Seen, timeline: Timeline, own: Rect) -> Clip:
    """The clip with its best part, a little closer if captions would lie on a face."""
    shape = timeline.width * own[2] / (timeline.height * own[3])

    def view(rect: Rect | None) -> Clip:
        fit = CropFit(mode=clip.crop_fit.mode, rect=rect)
        return clip.model_copy(update={"crop_fit": fit})

    def under_captions(shown: Clip) -> float:
        still = shown.model_copy(update={"transforms": ()})
        heads = on_screen(still, seen, timeline)
        return max((covered(CAPTIONS_TALL, head) for _, head in heads), default=0.0)

    best = view(best_view(seen, shape))
    if own != WHOLE or not timeline.caption_clips:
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

    At every moment looked at, the most important face must be whole. "No face" is no proof that
    nobody is there, so without a sure face only a window that shows nearly all will do.
    """
    screen = timeline.width / timeline.height
    own = _own_place(clip, timeline)
    views = [_view(clip, seen, screen * own[2] / own[3])]
    if clip.window is not None and clip.window.index == 0:
        # Before the others join it fills the screen: with the middle of the same part.
        x, y, w, h = clip.crop_fit.rect or WHOLE
        shape = seen.shape * w / h
        part_w, part_h = min(1.0, screen / shape) * w, min(1.0, shape / screen) * h
        views.append((x + (w - part_w) / 2, y + (h - part_h) / 2, part_w, part_h))
    main: dict[float, Face] = {}
    for face in seen.faces:
        best = main.get(face.at_s)
        if not face.maybe and (best is None or _importance(face) > _importance(best)):
            main[face.at_s] = face
    for x, y, w, h in views:
        if min(1.0, w) * min(1.0, h) >= NEARLY_ALL:
            continue
        if not main:
            return False
        for f in main.values():  # with the hair, as far as the clip itself shows it
            left, right = max(0.0, f.x - 0.15 * f.w), min(1.0, f.x + 1.15 * f.w)
            top, low = max(0.0, f.y - 0.4 * f.h), min(1.0, f.y + 1.1 * f.h)
            if min(left - x, x + w - right, top - y, y + h - low) < -0.005:
                return False
    return True


def _one_after_another(clip: Clip) -> Clip:
    """A clip of a split screen as a full picture. It covers the one before it from its start."""
    intent = {k: v for k, v in clip.visual_intent.items() if k != "window"}
    if "recipe" in intent:
        intent["recipe"] = "full"
    return clip.model_copy(update={"window": None, "visual_intent": intent})


def _without_bad_splits(timeline: Timeline, seen: dict[str, Seen]) -> Timeline:
    """Split screens stay only where every window surely keeps its person."""
    bad: set[str] = set()
    for clip in timeline.video_clips:
        if clip.window is None:
            continue
        group, known = clip.window.group, seen.get(clip.clip_id)
        if known is not None and _may_move(clip, timeline):
            clip = _in_view(clip, known, timeline, _own_place(clip, timeline))
        if known is None or not _keeps_the_person(clip, known, timeline):
            bad.add(group)
    if not bad:
        return timeline
    _logger.info("framing.no_split_screen", groups=sorted(bad))
    clips = tuple(
        _one_after_another(c) if c.window is not None and c.window.group in bad else c
        for c in timeline.video_clips
    )
    return timeline.model_copy(update={"video_clips": clips})


# --- all for a whole timeline --------------------------------------------------


def _under(text: GraphicsClip, clip: Clip) -> bool:
    ends = clip.timeline_start_s + clip.timeline_duration_s
    return clip.timeline_start_s < text.timeline_end_s and ends > text.timeline_start_s


def _steps_closer(clip: Clip) -> bool:
    """A jump closer. A lip-synced person has a rule of its own."""
    return clip.visual_intent.get("narration_aligned") is not True and any(
        t.scale >= CLOSER_FROM for t in clip.transforms
    )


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


def with_people_in_view(
    timeline: Timeline, read: Callable[[str], bytes], suffix: Callable[[str], str]
) -> Timeline:
    """The same edit with better pictures' parts and places for text. Nothing else changes."""
    notes = [timeline.notes] if timeline.notes else []
    try:  # even when nothing needs it now: the upright video, made later, will
        check_ready()
    except FaceFinderError as exc:
        _logger.warning("framing.no_face_finder", reason=str(exc))
        notes.append(f"{exc}. Texts and pictures stand in the middle, so look for covered faces.")
        timeline = _without_bad_splits(timeline, {})
        return timeline.model_copy(update={"notes": "\n".join(notes)})
    tall = timeline.height > timeline.width
    texts = [g for g in timeline.graphics_clips if g.spec is not None]

    wanted = [
        c
        for c in timeline.video_clips
        if c.window is not None
        or _may_move(c, timeline)
        or _steps_closer(c)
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
    timeline = _without_bad_splits(timeline, seen)
    clips: list[Clip] = []
    heads: list[tuple[float, float, Rect]] = []  # shown from, shown until, head
    for clip in timeline.video_clips:
        if known := seen.get(clip.clip_id):
            own = _own_place(clip, timeline)
            if _may_move(clip, timeline):
                clip = _in_view(clip, known, timeline, own)
            if _steps_closer(clip):
                still = clip.model_copy(update={"transforms": ()})
                aimed = _aimed(clip, on_screen(still, known, timeline), own)
                clip = clip.model_copy(update={"transforms": aimed})
            ends = clip.timeline_start_s + clip.timeline_duration_s
            heads += [
                (clip.timeline_start_s, ends, head) for _, head in on_screen(clip, known, timeline)
            ]
        clips.append(clip)
    placed: list[GraphicsClip] = []
    for text in timeline.graphics_clips:
        if text.spec is not None:
            begins, stops = text.timeline_start_s, text.timeline_end_s
            under = [head for start, end, head in heads if start < stops and end > begins]
            if (found := place_for(text.spec, under, tall)) is None:
                said = text.spec.text or ", ".join(text.spec.items) or text.spec.value
                notes.append(f"The text {said!r} is left out: every place would cover a face.")
                _logger.warning("framing.text_left_out", clip_id=text.clip_id, text=said)
                continue
            spec = text.spec.model_copy(update={"place": found[0], "size": found[1]})
            text = text.model_copy(update={"spec": spec})
        placed.append(text)
    return timeline.model_copy(
        update={
            "video_clips": tuple(clips),
            "graphics_clips": tuple(placed),
            "notes": "\n".join(notes),
        }
    )
