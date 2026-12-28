"""Build one self-contained HTML page on which a person judges real shots.

    uv run python scripts/label_page.py --shots tests/visual_eval/real_shots.json \
        --videos <folder with the finished videos> --out <page.html>

The page works offline from a double click. It holds short copies of the clips, so it is
media: write it outside the repository. The person answers before the draft label is shown,
so the draft cannot steer the answer. No answer is filled in by this script.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from vp.media.ffmpeg import ffmpeg_bin

FPS = 30
EDGE = 2 / FPS  # stay clear of the neighbouring shot
FADE = 6 / FPS  # a soft transition mixes both shots


def cut_clip(video: Path, shot: dict[str, Any], out: Path) -> None:
    start = shot["start"] + (FADE if shot.get("fade_in") else EDGE if shot["start"] else 0)
    end = shot["end"] - (FADE if shot.get("fade_out") else EDGE)
    subprocess.run(
        [
            ffmpeg_bin(),
            *("-v", "error", "-y", "-ss", f"{start:.3f}", "-i", str(video)),
            *("-t", f"{end - start:.3f}", "-an", "-vf", "scale=800:-2"),
            *("-c:v", "libx264", "-crf", "27", "-preset", "medium", "-pix_fmt", "yuv420p"),
            *("-movflags", "+faststart", str(out)),
        ],
        check=True,
    )


def build(shots_file: Path, videos: Path) -> str:
    spec = json.loads(shots_file.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    jobs: list[tuple[Path, dict[str, Any]]] = []
    for video in spec["videos"]:
        for shot in video["shots"]:
            jobs.append((videos / video["file"], shot))
            rows.append(
                {k: shot.get(k, "") for k in ("id", "before", "words", "after", "lead", "why")}
                | {"title": video["title"]}
            )
    with tempfile.TemporaryDirectory() as tmp:
        outs = [Path(tmp) / f"{shot['id']}.mp4" for _, shot in jobs]
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda a: cut_clip(a[0][0], a[0][1], a[1]), zip(jobs, outs, strict=True)))
        for row, out in zip(rows, outs, strict=True):
            row["clip"] = "data:video/mp4;base64," + base64.b64encode(out.read_bytes()).decode()
    data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    template = Path(__file__).with_name("label_page.html").read_text(encoding="utf-8")
    return template.replace("/*SHOTS*/[]", data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=Path, required=True)
    parser.add_argument("--videos", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build(args.shots, args.videos), encoding="utf-8")
    print(f"{args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
