"""Colour looks and frames on real pictures of a finished film, as one page. Free, reads only.

python colour_looks.py <run folder> <out.jpg> <clip number> <clip number> <clip number>
"""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 640, 360
LOOKS = {
    "1 As now": "eq=contrast=1.03:saturation=1.04:brightness=0.01",
    "2 Warm and friendly": "colorbalance=rs=.05:bs=-.07:rm=.05:bm=-.05:rh=.05:bh=-.07,eq=saturation=1.08:contrast=1.04",
    "3 Cinema (cool shadows, warm light)": "colorbalance=rs=-.09:gs=.01:bs=.09:rm=.03:bm=-.03:rh=.09:gh=.02:bh=-.09,eq=contrast=1.1:saturation=1.05",
    "4 Vintage": "curves=preset=vintage,eq=saturation=.75:contrast=.95,noise=alls=9:allf=t,vignette=PI/4.5",
    "5 Black and white (looking back)": "hue=s=0,eq=contrast=1.15,noise=alls=7:allf=t,vignette=PI/5",
    "6 Fresh and strong": "eq=saturation=1.35:contrast=1.12:brightness=.01,unsharp=5:5:.5",
}
run, out, picks = Path(sys.argv[1]), Path(sys.argv[2]), [int(n) for n in sys.argv[3:]]
clips = json.loads((run / "test_sheet/plan/timeline_wide.json").read_text(encoding="utf-8"))["video_clips"]


def cell(n, look):
    clip = clips[n]
    name = clip["artifact"]["artifact_id"]
    path = next((run / "objects").glob(f"*/{name}.*"))
    at = [] if clip["kind"] == "still" else ["-ss", str(clip["source_in_s"] + 0.8)]
    chain = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},format=yuv420p,{look}"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", *at, "-i", str(path), "-vf", chain, "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return Image.frombytes("RGB", (W, H), raw)


def framed(kind, picture, back):
    page = Image.new("RGB", (W, H), "#efe6d2")
    if kind == "paper photo":
        photo = Image.new("RGB", (470, 300), "white"); photo.paste(picture.resize((442, 249)), (14, 14))
        shadow = Image.new("RGB", (470, 300), "#cdbf9f")
        for part, shift in ((shadow, 8), (photo, 0)):
            turned = part.convert("RGBA").rotate(3, expand=True, resample=Image.BICUBIC)
            page.paste(turned, ((W - turned.width) // 2 + shift, (H - turned.height) // 2 + shift), turned)
    elif kind == "rounded window":
        page = Image.new("RGB", (W, H), "#12343b"); mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle((36, 26, W - 36, H - 26), 26, fill=255)
        page.paste(picture, (0, 0), mask)
        ImageDraw.Draw(page).rounded_rectangle((36, 26, W - 36, H - 26), 26, outline="#f2c14e", width=4)
    else:
        page = picture.copy(); d = ImageDraw.Draw(page)
        d.rectangle((0, 0, W, 42), fill="black"); d.rectangle((0, H - 42, W, H), fill="black")
    return page


with ThreadPoolExecutor(2) as pool:
    jobs = {(r, c): pool.submit(cell, n, look) for r, look in enumerate(LOOKS.values()) for c, n in enumerate(picks)}
    cells = {k: j.result() for k, j in jobs.items()}
font = ImageFont.truetype("arialbd.ttf", 24)
rows = [*LOOKS, "7 Frames: paper photo, rounded window, cinema bars"]
page = Image.new("RGB", (W * len(picks) + 20, (H + 40) * len(rows)), "white")
draw = ImageDraw.Draw(page)
for r, name in enumerate(rows):
    draw.text((12, r * (H + 40) + 6), name, fill="black", font=font)
    for c in range(len(picks)):
        kind = ("paper photo", "rounded window", "cinema bars")[c % 3]
        picture = cells[r, c] if r < len(LOOKS) else framed(kind, cells[1, c], None)
        page.paste(picture, (c * (W + 10), r * (H + 40) + 38))
page.save(out, quality=88)
