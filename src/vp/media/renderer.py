"""Baseline FFmpeg renderer: timeline → playable video (brief §2.2, §5.14).

M2 baseline covering: hard cuts across video/still tracks, full-frame and
picture-in-picture owner inserts, cover/contain/blur-fill fitting, still
pan-and-zoom, karaoke word-highlight captions via libass (explicit fontsdir),
music/SFX mix with ducking levels and fades, loudness normalization and peak
limiting, proxy
and master presets from the SAME frozen timeline.

The plan builder is pure: it produces the exact ffmpeg argv and filter graph,
so tests assert on plans without executing media work. J/L cuts, motion
transitions and keyframed transform curves are the M3 production renderer.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from vp.domain.timeline import AudioClip, StillClip, Timeline, VideoClip
from vp.hashing import canonical_hash, sha256_hex
from vp.media.captions import ass_escape_path, build_ass
from vp.media.ffmpeg import ProbeResult, ffprobe, run_ffmpeg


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


def _fit_filters(mode: str, w: int, h: int) -> list[str]:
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
        return [
            f"split[bg{w}][fg{w}]",
            f"[bg{w}]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=24,format=yuv420p[bgb{w}]",
            f"[fg{w}]scale={w}:{h}:force_original_aspect_ratio=decrease[fgb{w}]",
            f"[bgb{w}][fgb{w}]overlay=(W-w)/2:(H-h)/2",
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


def _placement_of(clip: VideoClip | StillClip, timeline: Timeline) -> tuple[str, str]:
    """(placement, fit) honouring the pinned insert's declared treatment."""
    if clip.insert_id:
        for p in timeline.pinned_inserts:
            if p.insert_id == clip.insert_id:
                return p.treatment.placement, p.treatment.fit
    return "full_frame", clip.crop_fit.mode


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
) -> RenderPlan:
    p = RenderPreset.for_timeline(timeline, preset)
    W, H, fps = p.width, p.height, p.fps

    video_filters: list[str] = []

    # --- visuals ------------------------------------------------------------
    # Overlay order: earlier clips first; at equal starts the base track (V1)
    # is layered below the inserts track (V2) so an insert is never covered.
    ordered = sorted(
        timeline.video_clips,
        key=lambda c: (c.timeline_start_s, c.track_id, c.clip_id),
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
    clip_idx = 0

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
            src_dur = clip.source_out_s - clip.source_in_s
            chain = [
                f"movie=filename='{path_str}'",
                # Demuxer seeks can land on an earlier keyframe. Decode then trim
                # on the source clock so reused sections start at the exact frame.
                f"trim=start={clip.source_in_s:.6f}:duration={src_dur:.6f}",
            ]
        if shift:
            chain.append(f"setpts=PTS-STARTPTS+{clip.timeline_start_s:.6f}/TB")
        else:
            chain.append("setpts=PTS-STARTPTS")
        chain.append(f"fps={fps:g}")
        chain.append("setsar=1")
        pos = "0:0"
        if clip.panel != "full":
            if timeline.aspect_ratio != "9:16" or placement != "full_frame":
                raise RenderPlanError("Panel layout requires portrait full-frame clips")
            panel_h = (H // 4) * 2
            chain += _fit_filters(fit, W, panel_h)
            pos = "0:0" if clip.panel == "top" else f"0:{panel_h}"
        elif placement == "pip":
            pw, ph = int(W * 0.35) // 2 * 2, int(H * 0.35) // 2 * 2
            chain += _fit_filters("contain" if fit == "blur_fill" else fit, pw, ph)
            pos = f"{W - pw - int(W * 0.05)}:{int(H * 0.06)}"
        else:
            chain += _fit_filters(fit, W, H)
            if isinstance(clip, StillClip) and clip.pan_zoom and clip.visual_intent.get("media_kind") == "photo":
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
        video_filters.append(f"{','.join(chain)}[{out}]")
        return out, placement, pos

    # Build elements: one per group (xfade chains) or single clip.
    elements: list[tuple[str, str, str, float, float]] = []  # label, placement, pos, start, end
    for gid, member_ids in enumerate(groups):
        members = [clip_by_id[cid] for cid in member_ids]
        if len(members) == 1:
            clip = members[0]
            label, placement, pos = _visual_chain(clip, shift=True)
            elements.append(
                (
                    label,
                    placement,
                    pos,
                    clip.timeline_start_s,
                    clip.timeline_start_s + clip.timeline_duration_s,
                )
            )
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
    video_filters.append(f"color=c=black:s={W}x{H}:r={fps:g}:d={timeline.duration_s:.6f}[vbase0]")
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

    # --- captions -------------------------------------------------------------
    if timeline.caption_clips:
        if font_dir is None:
            raise RenderPlanError("caption clips present but font_dir missing")
        ass_path = out_path.with_suffix(".ass")
        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text(
            build_ass(timeline, font_dir, font_asset, font_size_px), encoding="utf-8"
        )
        video_filters.append(
            f"[{vpre}]subtitles=filename='{ass_escape_path(ass_path)}':"
            f"fontsdir='{ass_escape_path(font_dir)}'[out0]"
        )
    else:
        video_filters.append(f"[{vpre}]null[out0]")

    filter_complex = ";\n".join(video_filters)
    graph_path = out_path.with_suffix(".filter_graph.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(filter_complex, encoding="utf-8")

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
            gain = aclip.gain_db + (music_ducking_db if aclip.duck_under_speech else 0.0)
            chain = [
                "asetpts=PTS-STARTPTS",
                f"volume={gain:g}dB",
            ]
            if aclip.fade_in_s > 0:
                chain.append(f"afade=t=in:st=0:d={aclip.fade_in_s:.3f}")
            if aclip.fade_out_s > 0:
                st = max(0.0, aclip.timeline_duration_s - aclip.fade_out_s)
                chain.append(f"afade=t=out:st={st:.3f}:d={aclip.fade_out_s:.3f}")
            delay_ms = int(aclip.timeline_start_s * 1000)
            parts.append(f"{alabel}{','.join(chain)},adelay={delay_ms}:all=1[an{n}]")
        audio_filters.extend(parts)
        mix_in = "".join(f"[an{n}]" for n in range(len(audio_specs)))
        audio_filters.append(
            f"{mix_in}amix=inputs={len(audio_specs)}:duration=longest:normalize=0,"
            # Gentle voice compression first: a peaky narration (-17.9 LUFS, -0.1 dBFS
            # peaks) otherwise ends at -16.2 LUFS after the ceiling (job_f47a2531e066).
            "acompressor=threshold=-18dB:ratio=3:attack=5:release=100,"
            f"loudnorm=I={loudness_lufs:g}:TP={true_peak_dbtp:g}:LRA=11,"
            f"aresample={limiter_rate},"
            f"alimiter=limit={limiter_ceiling:.8f}:attack=5:release=50:level=false:latency=true,"
            f"aresample={timeline.audio_sample_rate}[aout]"
        )

    args = [
        "-f",
        "lavfi",
        "-graph_file",
        str(graph_path),
        "-i",
        "dummy",
        *inputs,
        "-filter_complex",
        ";\n".join(audio_filters),
        "-map",
        "0:v",
        "-map",
        "[aout]",
        "-t",
        f"{timeline.duration_s:.6f}",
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
    )


def execute_plan(plan: RenderPlan, *, timeout_s: float = 900.0) -> str:
    return run_ffmpeg(plan.args, timeout_s=timeout_s)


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
