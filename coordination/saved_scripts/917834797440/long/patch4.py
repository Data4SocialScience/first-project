import sys
p=sys.argv[1]; t=open(p,encoding='utf-8',newline='').read(); nl='\r\n' if '\r\n' in t else '\n'; t=t.replace('\r\n','\n')
def r(a,b):
    global t; assert t.count(a)==1,(t.count(a),a); t=t.replace(a,b)
def indent(s): return ''.join('    '+l if l.strip() else l for l in s.splitlines(True))
r('''import itertools
from collections.abc import Sequence
''','''import itertools
import math
import time
from collections.abc import Sequence
''')
r('''so tests assert on plans without executing media work. What it cannot draw
(rotation, opacity curves, freeze frames) is an error, never silently skipped.
''','''so tests assert on plans without executing media work. What it cannot draw
(rotation, opacity curves, freeze frames) is an error, never silently skipped.

One FFmpeg keeps every clip of its graph open. A film with many clips is therefore
drawn in parts, each up to a clean cut, and the parts are joined without a second
encoding while the sound of the whole film is made in one go.
''')
r('''    output: Path
    preset: RenderPreset
''','''    output: Path
    preset: RenderPreset
    # A long film: these make the parts of the picture, `args` then joins them.
    part_args: tuple[list[str], ...] = ()
    part_files: tuple[Path, ...] = ()
''')
r('''MAX_OVERSCAN = 1.5''','''MOST_CLIPS_AT_ONCE = 40  # 286 open clips took more than 6 GB of memory
CLIPS_PER_PART = 24
SEEK_FROM_S = 10.0  # a cut that starts later in its file is not decoded from the beginning
MAX_OVERSCAN = 1.5''')
r('''def build_render_plan(
''','''def _parts(
    spans: Sequence[tuple[float, float]], clips: Sequence[int], total_s: float, fps: float
) -> list[tuple[int, int]]:
    """First and last frame (exclusive) of each part. `clips` counts the clips per span.

    A part ends only where one picture ends and the next begins, so no clip, fade or
    window group is ever divided.
    """
    end = math.ceil(total_s * fps - 1e-6)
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
''')
# --- body
r('''    video_filters: list[str] = []

    # --- visuals ---''','''    # --- visuals ---''')
r('''    clip_by_id = {c.clip_id: c for c in ordered}
    clip_idx = 0
''','''    clip_by_id = {c.clip_id: c for c in ordered}

    def _group_span(member_ids: list[str]) -> tuple[float, float]:
        start = clip_by_id[member_ids[0]].timeline_start_s
        fades = sum(trans_by_to[cid][1] for cid in member_ids[1:])
        return start, start + sum(clip_by_id[c].timeline_duration_s for c in member_ids) - fades

    spans = [_group_span(member_ids) for member_ids in groups]
    parts = _parts(spans, [len(g) for g in groups], timeline.duration_s, fps)
    video_filters: list[str] = []
    clip_idx = 0
''')
r('''            chain = [
                f"movie=filename='{path_str}'",
                # Demuxer seeks can land on an earlier keyframe. Decode then trim
                # on the source clock so reused sections start at the exact frame.
''','''            seek = (
                f":seek_point={clip.source_in_s - 2.0:.3f}"
                if clip.source_in_s > SEEK_FROM_S
                else ""
            )
            chain = [
                f"movie=filename='{path_str}'{seek}",
                # Demuxer seeks can land on an earlier keyframe. Decode then trim
                # on the source clock so reused sections start at the exact frame.
''')
a=t.index('    # Build elements: one per group (xfade chains) or single clip.\n'); b=t.index('    # --- audio ---')
body=t[a:b]
def rb(x,y):
    global body; assert body.count(x)==1,(body.count(x),x); body=body.replace(x,y)
rb('''    for gid, member_ids in enumerate(groups):
        members =''','''    for gid, member_ids in enumerate(groups):
        if spans[gid][1] < begin_s - 1e-6 or spans[gid][0] > stop_s + 1e-6:
            continue
        members =''')
rb('''    video_filters.append(f"color=c=black:s={W}x{H}:r={fps:g}:d={timeline.duration_s:.6f}[vbase0]")
''','''    # A part keeps the clock of the whole film until its last step.
    whole = len(parts) == 1
    length = timeline.duration_s if whole else stop_s - begin_s
    clock = "" if whole else f",setpts=PTS+{begin_s:.6f}/TB"
    video_filters.append(f"color=c=black:s={W}x{H}:r={fps:g}:d={length:.6f}{clock}[vbase0]")
''')
rb('''    for n, layer in enumerate(text_layers):
        video_filters.append(
            f"movie=filename='{ass_escape_path(layer.path)}',"
            f"setpts=PTS-STARTPTS+{layer.start_s:.6f}/TB,"
''','''    for n, layer in enumerate(text_layers):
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
''')
rb('''    # --- captions ----''','''    out0 = "[out0]" if whole else f",setpts=PTS-{begin_s:.6f}/TB[out0]"
    # --- captions ----''')
rb('''            f"fontsdir='{ass_escape_path(font_dir)}'[out0]"
''','''            f"fontsdir='{ass_escape_path(font_dir)}'{out0}"
''')
rb('''        video_filters.append(f"[{vpre}]null[out0]")
''','''        video_filters.append(f"[{vpre}]null{out0}")
''')
rb('''    filter_complex = ";\\n".join(video_filters)
    graph_path = out_path.with_suffix(".filter_graph.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    graph_path.write_text(filter_complex, encoding="utf-8")

''','''    return ";\\n".join(video_filters)

''')
new='''    def _picture(begin_s: float, stop_s: float) -> str:
        """The filter graph of the picture between two moments of the film."""
        nonlocal video_filters, clip_idx
        video_filters, clip_idx = [], 0
'''+indent(body)+'''    out_path.parent.mkdir(parents=True, exist_ok=True)
    graphs = [_picture(first / fps, last / fps) for first, last in parts]
    graph_paths = [
        out_path.with_suffix(f".filter_graph{n or ''}.txt") for n in range(len(graphs))
    ]
    for graph_path, graph in zip(graph_paths, graphs, strict=True):
        graph_path.write_text(graph, encoding="utf-8")
    filter_complex = ";\\n".join(graphs)

'''
t=t[:a]+new+t[b:]
r('''    args = [
        "-f",
        "lavfi",
        "-graph_file",
        str(graph_path),
        "-i",
        "dummy",
        *inputs,''','''    encode = [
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
    if len(parts) > 1:
        for n, (first, last) in enumerate(parts):
            part = out_path.with_suffix(f".part{n}.mp4")
            source = ["-f", "lavfi", "-graph_file", str(graph_paths[n]), "-i", "dummy"]
            part_args.append([*source, "-frames:v", str(last - first), *encode, str(part)])
            part_files.append(part)
        # The parts are encoded alike, so they are joined as they are.
        joined = out_path.with_suffix(".parts.txt")
        joined.write_text("".join(f"file '{f.name}'\\n" for f in part_files), encoding="utf-8")
        picture, encode = ["-f", "concat", "-safe", "0", "-i", str(joined)], ["-c:v", "copy"]

    args = [
        *picture,
        *inputs,''')
r('''        f"{timeline.duration_s:.6f}",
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
        "-c:a",''','''        f"{timeline.duration_s:.6f}",
        *encode,
        "-c:a",''')
r('''        output=out_path,
        preset=p,
    )
''','''        output=out_path,
        preset=p,
        part_args=tuple(part_args),
        part_files=tuple(part_files),
    )
''')
r('''    return run_ffmpeg(plan.args, timeout_s=timeout_s)
''','''    """Run the plan; the time limit is for the whole film, not for each part."""
    until = time.monotonic() + timeout_s
    try:
        for args in plan.part_args:
            run_ffmpeg(args, timeout_s=max(1.0, until - time.monotonic()))
        return run_ffmpeg(plan.args, timeout_s=max(1.0, until - time.monotonic()))
    finally:
        for part in plan.part_files:
            part.unlink(missing_ok=True)
''')
open(p,'w',encoding='utf-8',newline='').write(t.replace('\n',nl))
