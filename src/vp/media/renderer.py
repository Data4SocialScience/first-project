"""Baseline FFmpeg renderer: timeline → playable video (brief §2.2, §5.14).

M2 baseline covering: hard cuts across video/still tracks, full-frame and
picture-in-picture owner inserts, cover/contain/blur-fill fitting, still
pan-and-zoom, karaoke word-highlight captions via libass (explicit fontsdir),
music/SFX mix with ducking levels and fades, loudness normalization and peak
limiting, proxy
and master presets from the SAME frozen timeline. Clip speed and scale/position
keyframes are rendered; music marked `duck_under_speech` is lowered by the
voice itself and comes back in pauses.

The plan builder is pure: it produces the exact ffmpeg argv and filter graph,
so tests assert on plans without executing media work. What it cannot draw
(rotation, opacity curves, freeze frames) is an error, never silently skipped.

One FFmpeg keeps every clip of its graph open. A film with many clips is therefore
drawn in parts, each up to a clean cut, and the parts are joined without a second
encoding while the sound of the whole film is made in one go.
"""

from __future__ import annotations

import contextlib
import itertools
import math
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from vp.domain.timeline import AudioClip, Easing, StillClip, Timeline, Transform, VideoClip
from vp.hashing import canonical_hash, sha256_hex
from vp.media.captions import ass_escape_path, build_ass
from vp.media.ffmpeg import ProbeResult, ffprobe, run_ffmpeg
from vp.media.graphics import CAPTION_TEMPLATES, TextLayer, needs_browser
from vp.media.voice_check import MAX_TAIL_S


class RenderPlanError(RuntimeError):
    pass


@dataclass(frozen=True)
class RenderPreset:
    name: str  # proxy | master
    width: int
    height: int
    fps: float
    crf: int
    x264_preset: str

    @classmethod
    def for_timeline(cls, timeline: Timeline, preset: str) -> RenderPreset:
        landscape = timeline.width >= timeline.height
        if preset == "proxy":
            return (
                cls("proxy", 960, 540, timeline.fps, 28, "veryfast")
                if landscape
                else cls("proxy", 540, 960, timeline.fps, 28, "veryfast")
            )
        if preset == "master":
            return cls("master", timeline.width, timeline.height, timeline.fps, 20, "medium")
        raise RenderPlanError(f"unknown render preset {preset!r} (proxy|master)")


@dataclass(frozen=True)
class RenderPlan:
    args: list[str]
    filter_complex: str
    input_count: int
    output: Path
    preset: RenderPreset
    # A long film: these make the parts of the picture, `args` then joins them.
    part_args: tuple[list[str], ...] = ()
    part_files: tuple[Path, ...] = ()


def _fit_filters(mode: str, w: int, h: int, middle: float = 0.5) -> list[str]:
    if mode == "cover":
        return [
            f"scale={w}:{h}:force_original_aspect_ratio=increase",
            f"crop={w}:{h}",
            "format=yuv420p",
        ]
    if mode == "contain":
        return [
            f"scale={w}:{h}:force_original_aspect_ratio=decrease",
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black",
            "format=yuv420p",
        ]
    if mode == "blur_fill":
        # So soft and a little darker that nobody sees a second head above the person. Blurred
        # small: that is quick, also for a 20-minute film.
        sw, sh = max(2, w // 16) * 2, max(2, h // 16) * 2
        return [
            f"split[bg{w}][fg{w}]",
            f"[bg{w}]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
            f"gblur=sigma=14,eq=brightness=-0.07:saturation=0.85,scale={w}:{h}:flags=bicubic,setsar=1,format=yuv420p[bgb{w}]",
            f"[fg{w}]scale={w}:{h}:force_original_aspect_ratio=decrease[fgb{w}]",
            f"[bgb{w}][fgb{w}]overlay=(W-w)/2:'min(max(H*{middle:.4f}-h/2,0),H-h)'",
            "format=yuv420p",
        ]
    if mode == "reframe":
        # M2: centre crop; subject/face-aware framing is M3 (flagged then).
        return [
            f"scale={w}:{h}:force_original_aspect_ratio=increase",
            f"crop={w}:{h}",
            "format=yuv420p",
        ]
    raise RenderPlanError(f"unknown fit mode {mode!r}")


# What players expect of an HD film. Without it the film, and each part of a long one, took the
# colours of its first picture: other numbers for a PNG, a JPEG and a stock clip.
FILM_COLOURS = (
    "scale=out_color_matrix=bt709:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_int,"
    "format=yuv420p,"
    "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
)

# Measured on real stock clips: 41 open at once took over 5 GB and twice the clips took
# about three times as long. Parts of 6 were quicker than parts of 12.
MOST_CLIPS_AT_ONCE = 20
CLIPS_PER_PART = 6
PARTS_AT_ONCE = 2
DECODER_THREADS = 2  # one per processor core doubles the memory and saves little time
SEEK_FROM_S = 10.0  # a cut that starts later in its file is not decoded from the beginning
MAX_OVERSCAN = 1.5  # keeps detail of large footage when a picture jumps closer


def _keyframe_expr(keys: list[tuple[float, float, Easing]], clock: str) -> str:
    """Piecewise value over clip time; two keys at one time are a hard jump."""
    expr = f"{keys[-1][1]:.6f}"
    for (t0, v0, _), (t1, v1, easing) in reversed(list(itertools.pairwise(keys))):
        if t1 - t0 < 1e-6 or abs(v1 - v0) < 1e-9:
            piece = f"{v0:.6f}"
        else:
            p = f"(({clock}-{t0:.6f})/{t1 - t0:.6f})"
            curve = {
                Easing.LINEAR: p,
                Easing.EASE_IN: f"{p}*{p}",
                Easing.EASE_OUT: f"(1-(1-{p})*(1-{p}))",
                Easing.EASE_IN_OUT: f"({p}*{p}*(3-2*{p}))",
            }[easing]
            piece = f"({v0:.6f}+({v1 - v0:.6f})*{curve})"
        expr = f"if(lt({clock},{t1:.6f}),{piece},{expr})"
    return f"if(lt({clock},{keys[0][0]:.6f}),{keys[0][1]:.6f},{expr})"


def _transformed_fit(
    clip_id: str,
    transforms: tuple[Transform, ...],
    mode: str,
    w: int,
    h: int,
    fps: float,
    middle: float = 0.5,
) -> list[str]:
    """Fit a picture and move the view inside it.

    `scale` 1.3 shows the picture 1.3 times larger; `x`/`y` move the picture by
    that share of the canvas and stop at its edge. The easing of a key describes
    how the movement arrives there.
    """
    if any(t.rotation_deg or t.opacity != 1.0 for t in transforms):
        raise RenderPlanError(f"clip {clip_id}: rotation and opacity keyframes are not rendered")
    if any(t.scale < 1.0 for t in transforms):
        raise RenderPlanError(f"clip {clip_id}: scale below 1 would show empty edges")
    ordered = sorted(transforms, key=lambda t: t.t_s)
    if all((t.scale, t.x, t.y) == (1.0, 0.0, 0.0) for t in ordered):
        return _fit_filters(mode, w, h, middle)

    zoom = min(MAX_OVERSCAN, max(t.scale for t in ordered))
    big_w, big_h = int(w * zoom) // 2 * 2, int(h * zoom) // 2 * 2
    # `on` counts output frames from 1.
    clock = f"((on-1)/{fps:g})"
    scale = _keyframe_expr([(t.t_s, t.scale, t.easing) for t in ordered], clock)
    # st/ld keep the current scale, so every corner uses the same value.
    size = f"st(0,1/({scale}))"

    def first_edge(name: str) -> str:
        offset = _keyframe_expr([(t.t_s, getattr(t, name), t.easing) for t in ordered], clock)
        return f"({size}*0+clip(0.5-({offset})*ld(0)-0.5*ld(0),0,1-ld(0)))"

    left, top = first_edge("x"), first_edge("y")
    x0, x1 = f"W*{left}", f"W*({left}+ld(0))"
    y0, y1 = f"H*{top}", f"H*({top}+ld(0))"
    return [
        *_fit_filters(mode, big_w, big_h, middle),
        # perspective samples between pixels, so slow movements do not shake.
        f"perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}'"
        f":x3='{x1}':y3='{y1}':interpolation=cubic:sense=source:eval=frame",
        f"scale={w}:{h}",
        "setsar=1",
    ]


def window_rects(count: int, w: int, h: int) -> list[tuple[int, int, int, int]]:
    """x, y, width, height of 2 to 5 windows; stacked in 9:16, side by side in 16:9."""
    tall = h > w
    rows = {
        2: [1, 1] if tall else [2],
        3: [1, 1, 1] if tall else [3],
        4: [2, 2],
        5: [1, 2, 2] if tall else [2, 3],
    }[count]
    gap = max(4, round(min(w, h) * 0.022) // 2 * 2)
    row_h = (h - gap * (len(rows) + 1)) // len(rows) // 2 * 2
    rects = []
    for r, columns in enumerate(rows):
        col_w = (w - gap * (columns + 1)) // columns // 2 * 2
        rects += [
            (gap + c * (col_w + gap), gap + r * (row_h + gap), col_w, row_h)
            for c in range(columns)
        ]
    return rects


def _windows_join_at(first: VideoClip | StillClip, clips: Sequence[VideoClip | StillClip]) -> float:
    """When the second window of a group appears."""
    group = first.window.group if first.window else ""
    others = [
        c.timeline_start_s for c in clips if c.window and c.window.group == group and c.window.index
    ]
    if not others:
        raise RenderPlanError(f"window group {group} has only one clip")
    return max(first.timeline_start_s, min(others))


def _placement_of(clip: VideoClip | StillClip, timeline: Timeline) -> tuple[str, str]:
    """(placement, fit) honouring the pinned insert's declared treatment."""
    if clip.insert_id:
        for p in timeline.pinned_inserts:
            if p.insert_id == clip.insert_id:
                return p.treatment.placement, p.treatment.fit
    return "full_frame", clip.crop_fit.mode


def _duck_under_voice(
    filters: list[str],
    labels: list[str],
    voices: list[int],
    beds: list[int],
    depth_db: float,
    total_s: float,
) -> list[str]:
    """Lower the music while somebody speaks and let it rise in the pauses.

    The voice is first levelled to about -12 dBFS, 26 dB above the threshold, so
    a quiet and a loud narration both lower the music by about `depth_db`.
    """
    above_threshold = 26.0
    ratio = 1.0 / (1.0 - min(abs(depth_db), above_threshold - 2.0) / above_threshold)
    filters.append(
        f"{''.join(labels[n] for n in voices)}amix=inputs={len(voices)}:duration=longest:"
        f"normalize=0,apad=whole_dur={total_s:.6f},asplit[voice][key0]"
    )
    filters.append("[key0]volume=20dB,alimiter=limit=0.355:attack=5:release=50:level=false[key]")
    filters.append(
        f"{''.join(labels[n] for n in beds)}amix=inputs={len(beds)}:duration=longest:"
        "normalize=0[bed]"
    )
    filters.append(
        f"[bed][key]sidechaincompress=threshold=0.0126:ratio={ratio:.4f}:attack=60:"
        "release=500[bedduck]"
    )
    rest = [label for n, label in enumerate(labels) if n not in beds and n not in voices]
    return ["[voice]", "[bedduck]", *rest]


def _parts(
    spans: Sequence[tuple[float, float]], clips: Sequence[int], total_s: float, fps: float
) -> list[tuple[int, int]]:
    """First and last frame (exclusive) of each part. `clips` counts the clips per span.

    A part ends only where one picture ends and the next begins, so no clip, fade or
    window group is ever divided.
    """
    end = round(total_s * fps)  # as FFmpeg cuts a film of this length
    if sum(clips) <= MOST_CLIPS_AT_ONCE:
        return [(0, end)]
    cuts = [0]
    inside = 0
    covered = 0.0
    for (start, stop), count in sorted(zip(spans, clips, strict=True)):
        frame = math.ceil((start - 1e-6) * fps - 1e-6)
        if inside >= CLIPS_PER_PART and start >= covered - 1e-6 and cuts[-1] < frame < end:
            cuts.append(frame)
            inside = 0
        inside += count
        covered = max(covered, stop)
    return list(itertools.pairwise([*cuts, end]))


def build_render_plan(
    timeline: Timeline,
    media_paths: dict[str, Path],  # artifact_id → local media path
    out_path: Path,
    *,
    preset: str = "proxy",
    font_dir: Path | None = None,
    font_asset: str | None = None,
    font_size_px: int = 54,
    loudness_lufs: float = -14.0,
    true_peak_dbtp: float = -1.0,
    music_ducking_db: float = -12.0,
    text_layers: Sequence[TextLayer] = (),
    only: tuple[int, int] | None = None,
) -> RenderPlan:
    """`only`: no film, just its raw pictures from one frame to another (exclusive)."""
    p = RenderPreset.for_timeline(timeline, preset)
    W, H, fps = p.width, p.height, p.fps

    # --- visuals ------------------------------------------------------------
    # Overlay order: earlier clips first, and a client's own clips above all of ours.
    # Sorted by start alone, our next cut would cover the rest of the client's clip.
    ordered = sorted(
        timeline.video_clips,
        key=lambda c: (c.is_pinned_insert, c.timeline_start_s, c.track_id, c.clip_id),
    )

    # Transition links (§5.13): dissolve-family transitions join consecutive
    # full-frame clips into xfade chains. The timeline must overlap the two
    # clips by the transition duration (on different video tracks to satisfy
    # the same-track no-overlap rule); xfade then reproduces the exact span.
    # Mapping documented in docs/EDITING.md.
    XF: dict[str, str] = {
        "cross_dissolve": "fade",
        "dip_to_color": "fadeblack",
        "slide": "slideleft",
        "zoom": "zoomin",
    }
    trans_by_to: dict[str, tuple[str, float, str]] = {}
    for t in timeline.transitions:
        if t.to_clip_id and t.duration_s > 0:
            trans_by_to[t.to_clip_id] = (t.kind, t.duration_s, t.from_clip_id or "")

    # Union clips into groups joined by xfade-able transitions.
    group_of: dict[str, int] = {}
    groups: list[list[str]] = []
    for clip in ordered:
        link = trans_by_to.get(clip.clip_id)
        prev_id = (
            link[2]
            if link and link[0] in ("cross_dissolve", "dip_to_color", "slide", "zoom")
            else None
        )
        if prev_id and prev_id in group_of:
            gid = group_of[prev_id]
        else:
            gid = len(groups)
            groups.append([])
        group_of[clip.clip_id] = gid
        groups[gid].append(clip.clip_id)

    clip_by_id = {c.clip_id: c for c in ordered}

    def _group_span(member_ids: list[str]) -> tuple[float, float]:
        start = clip_by_id[member_ids[0]].timeline_start_s
        fades = sum(trans_by_to[cid][1] for cid in member_ids[1:])
        return start, start + sum(clip_by_id[c].timeline_duration_s for c in member_ids) - fades

    spans = [_group_span(member_ids) for member_ids in groups]
    stretches = (
        [only] if only else _parts(spans, [len(g) for g in groups], timeline.duration_s, fps)
    )
    video_filters: list[str] = []
    clip_idx = 0
    backdrops: list[tuple[str, str]] = []  # full picture, blurred picture

    def _visual_chain(clip: VideoClip | StillClip, *, shift: bool) -> tuple[str, str, str]:
        """Prepare one clip: returns (label, placement, pos). No setpts shift
        when the clip feeds an xfade chain (offsets handle timing)."""
        nonlocal clip_idx
        clip_idx += 1
        path = media_paths.get(clip.artifact.artifact_id)
        if path is None or not path.exists():
            raise RenderPlanError(f"missing local media for artifact {clip.artifact.artifact_id}")
        dur = clip.timeline_duration_s
        placement, _ = _placement_of(clip, timeline)
        fit = clip.crop_fit.mode
        path_str = str(path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        if isinstance(clip, StillClip):
            chain = [
                # Decode once and repeat the frame. movie's loop=0 re-seeks the file,
                # which spins forever on a JPEG (FFmpeg 9.1, job_88c9690d4577).
                f"movie=filename='{path_str}'",
                "loop=loop=-1:size=1",
                f"setpts=N/({fps:g}*TB)",
                f"trim=duration={dur:.6f}",
            ]
        else:
            if clip.freeze is not None:
                raise RenderPlanError(f"clip {clip.clip_id}: freeze frames are not rendered")
            src_dur = clip.source_out_s - clip.source_in_s
            seek = (
                f":seek_point={clip.source_in_s - 2.0:.3f}"
                if clip.source_in_s > SEEK_FROM_S
                else ""
            )
            chain = [
                f"movie=filename='{path_str}'{seek}:dec_threads={DECODER_THREADS}",
                # Demuxer seeks can land on an earlier keyframe. Decode then trim
                # on the source clock so reused sections start at the exact frame.
                f"trim=start={clip.source_in_s:.6f}:duration={src_dur:.6f}",
            ]
        clock = "PTS-STARTPTS"
        if clip.speed != 1.0 and not isinstance(clip, StillClip):
            clock = f"({clock})/{clip.speed:.6f}"
        chain.append(f"setpts={clock}" + (f"+{clip.timeline_start_s:.6f}/TB" if shift else ""))
        chain.append(f"fps={fps:g}")
        chain.append("setsar=1")

        def part(rect: tuple[float, float, float, float] | None) -> list[str]:
            if rect is None or fit not in ("cover", "reframe", "blur_fill"):
                return []
            rx, ry, rw, rh = rect
            return [f"crop=iw*{rw:.4f}:ih*{rh:.4f}:iw*{rx:.4f}:ih*{ry:.4f}"]

        first_window = clip.window is not None and clip.window.index == 0
        if not first_window:
            chain += part(clip.crop_fit.rect)
        source = len(chain)  # everything before this is the untouched picture
        pos = "0:0"
        if clip.window is not None:
            if clip.panel != "full" or placement != "full_frame":
                raise RenderPlanError("A window cannot also be a panel or an insert")
            x, y, ww, wh = window_rects(clip.window.count, W, H)[clip.window.index]
            if first_window:
                chain += part(clip.window.rect or clip.crop_fit.rect)
            chain += _transformed_fit(clip.clip_id, clip.transforms, fit, ww, wh, fps)
            # The windows slide up into place one just after another, and slow down.
            begins = clip.timeline_start_s + 0.15 * max(0, clip.window.index - 1)
            p = f"min(max((t-{begins:.6f})/0.35,0),1)"
            pos = f"x={x}:y='{y}+(H-{y})*pow(1-{p},3)'" if clip.window.index else f"{x}:{y}"
        elif clip.panel != "full":
            if timeline.aspect_ratio != "9:16" or placement != "full_frame":
                raise RenderPlanError("Panel layout requires portrait full-frame clips")
            panel_h = (H // 4) * 2
            chain += _transformed_fit(clip.clip_id, clip.transforms, fit, W, panel_h, fps)
            pos = "0:0" if clip.panel == "top" else f"0:{panel_h}"
        elif placement == "pip":
            pw, ph = int(W * 0.35) // 2 * 2, int(H * 0.35) // 2 * 2
            pip_fit = "contain" if fit == "blur_fill" else fit
            chain += _transformed_fit(clip.clip_id, clip.transforms, pip_fit, pw, ph, fps)
            pos = f"{W - pw - int(W * 0.05)}:{int(H * 0.06)}"
        else:
            chain += _transformed_fit(
                clip.clip_id, clip.transforms, fit, W, H, fps, clip.crop_fit.middle
            )
            if isinstance(clip, StillClip) and clip.transforms:
                pass  # its own keyframes replace the automatic movement
            elif isinstance(clip, StillClip) and clip.pan_zoom and clip.visual_intent.get("media_kind") == "photo":
                # Fixed overscale and moving crop: inexpensive pan, no per-frame zoom.
                sw, sh = int(W * 1.06) // 2 * 2, int(H * 1.06) // 2 * 2
                offset = clip.timeline_start_s if shift else 0.0
                chain += [f"scale={sw}:{sh}", f"crop={W}:{H}:x='(iw-ow)*min(max((t-{offset:.6f})/{dur:.6f},0),1)':y='(ih-oh)/2'"]
            elif isinstance(clip, StillClip) and clip.pan_zoom:
                frames = max(2, round(dur * fps))
                chain += [
                    f"scale={W * 2}:{H * 2}",
                    f"zoompan=z='min(1+0.2*on/{frames},1.2)':d=1:"
                    f"x='(iw-iw/zoom)*(0.2+0.6*on/{frames})':y='(ih-ih/zoom)*(0.2+0.6*on/{frames})':s={W}x{H}:fps={fps:g}",
                    "format=yuv420p",
                ]
        out = f"v{clip_idx}"
        if first_window:
            # Alone it fills the picture. Once the others join it takes its own place,
            # and behind all of them stands the same clip, blurred and darker.
            video_filters.append(f"{','.join(chain[:source])},split=3[{out}s][{out}b][{out}f]")
            alone = part(clip.crop_fit.rect)
            alone += _transformed_fit(clip.clip_id, clip.transforms, fit, W, H, fps)
            video_filters.append(f"[{out}f]{','.join(alone)}[{out}full]")
            video_filters.append(
                f"[{out}b]scale={max(2, W // 16) * 2}:{max(2, H // 16) * 2}"
                ":force_original_aspect_ratio=increase,"
                f"crop={max(2, W // 16) * 2}:{max(2, H // 16) * 2},gblur=sigma=6,"
                f"eq=brightness=-0.12:saturation=0.8,scale={W}:{H},setsar=1,format=yuv420p[{out}bg]"
            )
            video_filters.append(f"[{out}s]{','.join(chain[source:])}[{out}]")
            backdrops.append((f"{out}full", f"{out}bg"))
        else:
            video_filters.append(f"{','.join(chain)}[{out}]")
        return out, placement, pos

    def _picture(begin_s: float, stop_s: float) -> str:
        """The filter graph of the picture between two moments of the film."""
        nonlocal video_filters, clip_idx
        video_filters, clip_idx = [], 0
        # Build elements: one per group (xfade chains) or single clip.
        elements: list[tuple[str, str, str, float, float]] = []  # label, placement, pos, start, end
        for gid, member_ids in enumerate(groups):
            if spans[gid][1] < begin_s - 1e-6 or spans[gid][0] > stop_s + 1e-6:
                continue
            members = [clip_by_id[cid] for cid in member_ids]
            if len(members) > 1 and any(m.window is not None for m in members):
                raise RenderPlanError("Transitions cannot cross windows")
            if len(members) == 1:
                clip = members[0]
                label, placement, pos = _visual_chain(clip, shift=True)
                start = clip.timeline_start_s
                end = start + clip.timeline_duration_s
                if backdrops:
                    full, behind = backdrops.pop()
                    joined = _windows_join_at(clip, ordered)
                    elements.append((full, "full_frame", "0:0", start, joined))
                    elements.append((behind, "full_frame", "0:0", joined, end))
                    start = joined
                elements.append((label, placement, pos, start, end))
                continue
            # xfade chain: members are 0-based; offsets accumulate.
            acc = 0.0
            prev_label = ""
            for j, member in enumerate(members):
                label, _placement_j, _pos_j = _visual_chain(member, shift=False)
                if j == 0:
                    prev_label = label
                    acc = member.timeline_duration_s
                    continue
                kind, d, _ = trans_by_to[member.clip_id]
                offset = acc - d
                if offset < 0:
                    raise RenderPlanError(
                        f"transition {kind} needs overlap; timeline must overlap the "
                        f"pair by {d}s (see docs/EDITING.md)"
                    )
                out = f"xg{gid}_{j}"
                video_filters.append(
                    f"[{prev_label}][{label}]xfade=transition={XF[kind]}:"
                    f"duration={d:.6f}:offset={offset:.6f}[{out}]"
                )
                prev_label = out
                acc = acc + member.timeline_duration_s - d
            start = members[0].timeline_start_s
            video_filters.append(f"[{prev_label}]setpts=PTS-STARTPTS+{start:.6f}/TB[vg{gid}]")
            if len({clip_by_id[cid].panel for cid in member_ids}) != 1:
                raise RenderPlanError("Transitions cannot cross portrait panels")
            elements.append((f"vg{gid}", "full_frame", _pos_j, start, start + acc))

        # A full-duration clock is required: a short first shot otherwise stops
        # driving framesync, holding frames through later independent hard cuts.
        # A part keeps the clock of the whole film until its last step.
        whole = len(stretches) == 1 and only is None
        length = timeline.duration_s if whole else stop_s - begin_s
        clock = "" if whole else f",setpts=PTS+round({begin_s:.9f}/TB)"
        video_filters.append(f"color=c=black:s={W}x{H}:r={fps:g}:d={length:.6f}{clock}[vbase0]")
        prev = "vbase0"
        for i, (label, _placement, pos, start, end) in enumerate(elements):
            enable = f"between(t,{start - 1e-6:.6f},{end:.6f})"
            out = f"vc{i}"
            video_filters.append(f"[{prev}][{label}]overlay={pos}:enable='{enable}'[{out}]")
            prev = out
        if timeline.color.look == "task15_mild":
            video_filters.append(f"[{prev}]eq=contrast=1.03:saturation=1.04:brightness=0.01[vgraded]")
            prev = "vgraded"
        video_filters.append(f"[{prev}]tpad=stop_mode=clone:stop=-1[vpad]")
        vpre = "vpad"

        # --- text on screen -------------------------------------------------------
        if any(g.spec is None for g in timeline.graphics_clips):
            raise RenderPlanError("graphics clips with a ready picture are not rendered")
        if needs_browser(timeline) and not text_layers:
            raise RenderPlanError("the timeline has drawn text but no text layers were given")
        for n, layer in enumerate(text_layers):
            if layer.end_s < begin_s or layer.start_s > stop_s:
                continue
            skip = begin_s - layer.start_s - 1.0
            source = f"movie=filename='{ass_escape_path(layer.path)}'"
            shift = f"PTS-STARTPTS+{layer.start_s:.6f}/TB"
            if skip > 0:  # these films start at 0, so after a seek the time is still right
                source += f":seek_point={skip:.3f}"
                shift = f"PTS+{layer.start_s:.6f}/TB"
            video_filters.append(
                f"{source},setpts={shift},"
                f"scale=out_color_matrix=bt709:out_range=tv,format=yuva444p[text{n}]"
            )
            video_filters.append(
                f"[{vpre}][text{n}]overlay=x={layer.x}:y={layer.y}:eof_action=pass:"
                f"enable='between(t,{layer.start_s:.6f},{layer.end_s - 0.5 / fps:.6f})'[vt{n}]"
            )
            vpre = f"vt{n}"

        # Always the same colours, whatever file the first picture came from.
        out0 = f",{FILM_COLOURS}" + (
            "[out0]" if whole else f",setpts=PTS-round({begin_s:.9f}/TB)[out0]"
        )
        # --- captions -------------------------------------------------------------
        drawn = [c for c in timeline.caption_clips if c.animation in CAPTION_TEMPLATES]
        if drawn and len(drawn) != len(timeline.caption_clips):
            raise RenderPlanError("one video cannot mix drawn captions and plain captions")
        if timeline.caption_clips and not drawn:
            if font_dir is None:
                raise RenderPlanError("caption clips present but font_dir missing")
            ass_path = out_path.with_suffix(".ass")
            ass_path.parent.mkdir(parents=True, exist_ok=True)
            ass_path.write_text(
                build_ass(timeline, font_dir, font_asset, font_size_px), encoding="utf-8"
            )
            video_filters.append(
                f"[{vpre}]subtitles=filename='{ass_escape_path(ass_path)}':"
                f"fontsdir='{ass_escape_path(font_dir)}'{out0}"
            )
        else:
            video_filters.append(f"[{vpre}]null{out0}")

        return ";\n".join(video_filters)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    graphs = [_picture(first / fps, last / fps) for first, last in stretches]
    graph_paths = [
        out_path.with_suffix(f".filter_graph{n or ''}.txt") for n in range(len(graphs))
    ]
    for graph_path, graph in zip(graph_paths, graphs, strict=True):
        graph_path.write_text(graph, encoding="utf-8")
    filter_complex = ";\n".join(graphs)
    if only:
        raw = ["-f", "lavfi", "-graph_file", str(graph_paths[0]), "-i", "dummy"]
        raw += ["-frames:v", str(only[1] - only[0])]
        raw += ["-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=bgr24"]
        raw += ["-f", "rawvideo", "-pix_fmt", "bgr24"]
        return RenderPlan(raw, filter_complex, len(ordered), out_path, p)

    # --- audio ----------------------------------------------------------------
    inputs: list[str] = []
    audio_specs: list[tuple[str, AudioClip]] = []
    for aclip in timeline.audio_clips:
        path = media_paths.get(aclip.artifact.artifact_id)
        if path is None or not path.exists():
            raise RenderPlanError(
                f"missing local media for audio artifact {aclip.artifact.artifact_id}"
            )
        idx = len(audio_specs) + 1  # 0 is the lavfi video demuxer
        inputs.extend([
            "-ss",
            f"{aclip.source_in_s:.6f}",
            "-t",
            f"{(aclip.source_out_s - aclip.source_in_s):.6f}",
            "-i",
            str(path),
        ])
        audio_specs.append((f"[{idx}:a]", aclip))

    audio_filters: list[str] = []
    if not audio_specs:
        audio_filters.append(
            f"anullsrc=channel_layout=stereo:sample_rate={timeline.audio_sample_rate}:"
            f"r={timeline.audio_sample_rate},"
            f"atrim=duration={timeline.duration_s:.6f}[aout]"
        )
    else:
        # Leave headroom for AAC true-peak overshoot after encoding. The QC
        # target is measured on the encoded output, so a sample limiter at the
        # loudnorm target alone is not sufficient.
        limiter_ceiling_db = min(true_peak_dbtp - 2.0, -3.0)
        limiter_ceiling = 10 ** (limiter_ceiling_db / 20.0)
        limiter_rate = timeline.audio_sample_rate * 4
        parts: list[str] = []
        for n, (alabel, aclip) in enumerate(audio_specs):
            chain = [
                "asetpts=PTS-STARTPTS",
                f"volume={aclip.gain_db:g}dB",
            ]
            if aclip.fade_in_s > 0:
                chain.append(f"afade=t=in:st=0:d={aclip.fade_in_s:.3f}")
            if aclip.fade_out_s > 0:
                st = max(0.0, aclip.timeline_duration_s - aclip.fade_out_s)
                chain.append(f"afade=t=out:st={st:.3f}:d={aclip.fade_out_s:.3f}")
            delay_ms = int(aclip.timeline_start_s * 1000)
            parts.append(f"{alabel}{','.join(chain)},adelay={delay_ms}:all=1[an{n}]")
        audio_filters.extend(parts)
        labels = [f"[an{n}]" for n in range(len(audio_specs))]
        beds = [n for n, (_, a) in enumerate(audio_specs) if a.duck_under_speech]
        voices = [
            n for n, (_, a) in enumerate(audio_specs) if a.kind == "audio" and n not in beds
        ]
        if beds and voices and music_ducking_db < 0:
            labels = _duck_under_voice(
                audio_filters, labels, voices, beds, music_ducking_db, timeline.duration_s
            )
        audio_filters.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0,"
            # The film ends a moment after the voice, and the sound with it. No more silence than
            # that is added: a voice that is lost must still show as a sound that is too short.
            f"apad=pad_dur={MAX_TAIL_S:g},"
            # Gentle voice compression first: a peaky narration (-17.9 LUFS, -0.1 dBFS
            # peaks) otherwise ends at -16.2 LUFS after the ceiling (job_f47a2531e066).
            "acompressor=threshold=-18dB:ratio=3:attack=5:release=100,"
            f"loudnorm=I={loudness_lufs:g}:TP={true_peak_dbtp:g}:LRA=11,"
            f"aresample={limiter_rate},"
            f"alimiter=limit={limiter_ceiling:.8f}:attack=5:release=50:level=false:latency=true,"
            f"aresample={timeline.audio_sample_rate}[aout]"
        )

    encode = [
        "-r",
        f"{fps:g}",
        "-c:v",
        "libx264",
        "-preset",
        p.x264_preset,
        "-crf",
        str(p.crf),
        "-pix_fmt",
        "yuv420p",
    ]
    picture = ["-f", "lavfi", "-graph_file", str(graph_paths[0]), "-i", "dummy"]
    part_args: list[list[str]] = []
    part_files: list[Path] = []
    if len(stretches) > 1:
        for n, (first, last) in enumerate(stretches):
            part = out_path.with_suffix(f".part{n}.mp4")
            source = ["-f", "lavfi", "-graph_file", str(graph_paths[n]), "-i", "dummy"]
            part_args.append([*source, "-frames:v", str(last - first), *encode, str(part)])
            part_files.append(part)
        # The parts are encoded alike, so they are joined as they are.
        joined = out_path.with_suffix(".parts.txt")
        joined.write_text("".join(f"file '{f.name}'\n" for f in part_files), encoding="utf-8")
        picture, encode = ["-f", "concat", "-safe", "0", "-i", str(joined)], ["-c:v", "copy"]

    args = [
        *picture,
        *inputs,
        "-filter_complex",
        ";\n".join(audio_filters),
        "-map",
        "0:v",
        "-map",
        "[aout]",
        "-t",
        f"{timeline.duration_s:.6f}",
        *encode,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        str(timeline.audio_sample_rate),
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    return RenderPlan(
        args=args,
        filter_complex=filter_complex,
        input_count=len(ordered) + len(audio_specs),
        output=out_path,
        preset=p,
        part_args=tuple(part_args),
        part_files=tuple(part_files),
    )


def execute_plan(plan: RenderPlan, *, timeout_s: float = 900.0) -> str:
    """Run the plan; the time limit is for the whole film, not for each part."""
    until = time.monotonic() + timeout_s
    try:
        with ThreadPoolExecutor(PARTS_AT_ONCE) as pool:
            made = [
                pool.submit(lambda a: run_ffmpeg(a, timeout_s=max(1.0, until - time.monotonic())), a)
                for a in plan.part_args
            ]
            try:
                for part in made:
                    part.result()
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
        return run_ffmpeg(plan.args, timeout_s=max(1.0, until - time.monotonic()))
    finally:
        for file in plan.part_files:
            with contextlib.suppress(OSError):  # must not hide why the render failed
                file.unlink(missing_ok=True)


def probe_or_raise(path: Path) -> ProbeResult:
    probe = ffprobe(path)
    if not probe.has_video:
        raise RenderPlanError(f"rendered file has no video stream: {path}")
    if probe.duration_s <= 0:
        raise RenderPlanError(f"rendered file has zero duration: {path}")
    return probe


def plan_fingerprint(timeline: Timeline, preset: str) -> str:
    return sha256_hex(
        canonical_hash({"timeline": timeline.model_dump(mode="json"), "preset": preset}).encode()
    )
