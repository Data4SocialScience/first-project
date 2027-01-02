"""Scenes that work with the picture of the film: a message on a telephone, a stamp, a map.

The film's own picture is rendered first, so its framing and colours stay exactly as they are.
Each scene is then painted over it, frame by frame, and laid back on the film as one layer under
the other texts and the captions. Letters are drawn by the browser (see `vp.media.graphics`).

Nothing here invents a word: a scene shows only what stands in its `Moment`, and that is spoken
in the film. Signs without words (a question mark, a coin without a currency, a blank calendar
page) are allowed, because they claim nothing.
"""

from __future__ import annotations

import html
import math
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2 as _cv2
import numpy as np

from vp.contracts.base import ArtifactRef
from vp.domain.timeline import CropFit, GraphicsClip, Moment, StillClip, Timeline, VideoClip
from vp.media.ffmpeg import encode_raw_frames, ffmpeg_bin, growing_limit_s
from vp.media.graphics import GraphicsError, TextLayer, _run_browser, find_browser
from vp.media.renderer import RenderPreset, build_render_plan

cv2: Any = _cv2  # its type notes refuse a colour given as one number
Picture = Any  # a numpy picture, blue green red
Colour = tuple[int, int, int]
View = tuple[float, float, float, float]  # a part of a picture, as shares of it

INK: Colour = (46, 37, 32)
YELLOW: Colour = (78, 193, 242)
PAPER: Colour = (214, 232, 240)
RED: Colour = (58, 58, 222)
TEAL: Colour = (104, 98, 20)
GREEN: Colour = (96, 160, 40)
WHITE: Colour = (255, 255, 255)
ROUTE: Colour = (40, 50, 200)
FIELDS = {"good": GREEN, "bad": RED, "plain": YELLOW}

AT_ONCE = 2  # scenes painted side by side
PAINT_LIMIT_PER_S = 40.0  # seconds of work for a second of film, on the busy PC
SWING_S = 0.36
# The captions stand below these rows. A scene that leaves them on the screen stays above.
ROOM_WIDE, ROOM_TALL = 770, 1150
FULL_TALL = 1640  # below are the buttons and the title of the phone app

# The kinds that need the clip itself, whole and wide, beside the picture of the film.
SIGN_UPRIGHT = (370, 190)  # the plate of a logo inside an upright scene
NEEDS_CLIP = frozenset({"chapter", "count", "player", "route"})
GLIDE_S, LEAVE_S = 0.5, 0.45  # of the speaking person: to one side, and out of the picture
FRAMED, FRAMED_TALL = 880.0, 860.0  # columns of a whole picture that stands beside the person
PERSON_TALL = 800  # rows of an upright screen that the person keeps beside something
# The kinds that lie on the picture and get a place without a face in `vp.framing`.
ON_PICTURE = {  # width and height in pixels of a wide and of an upright screen
    "stamp": ((760, 370), (800, 390)),
    "pages": ((440, 470), (440, 470)),
    "notice": ((900, 190), (900, 190)),
    "logo": ((560, 300), (620, 330)),
}
# The kinds that stand on one half of a wide screen, beside the picture.
SIDE = frozenset({"message", "writing"})


# --- movement -------------------------------------------------------------------------


def _part(p: float) -> float:
    return min(1.0, max(0.0, p))


def _ease(p: float) -> float:
    return 1 - (1 - _part(p)) ** 3


def _both(p: float) -> float:
    p = _part(p)
    return 4 * p**3 if p < 0.5 else 1 - (2 - 2 * p) ** 3 / 2


def _back(p: float) -> float:
    """Shoots a little past its place, then settles; nothing before it begins."""
    if p <= 0:
        return 0.0
    q = _part(p) - 1
    return 1 + 2.4 * q**3 + 1.4 * q**2


def _shake(t: float, strength: float) -> tuple[float, float]:
    """Movement of the whole picture after a hit at t = 0."""
    if not 0 <= t < 0.6:
        return 0.0, 0.0
    s = strength * math.exp(-8 * t)
    return s * math.sin(t * 75), s * math.cos(t * 61)


# --- letters, drawn once by the browser -------------------------------------------------


@dataclass(frozen=True)
class _Drawing:
    w: int
    h: int
    code: str


def _text(
    text: str, size: int, colour: str, *, lines: int = 1, edge: bool = False, marked: str = ""
) -> str:
    """Spoken words. They shrink until they fit into their box."""
    words = []
    red = set(marked.split())
    for word in text.split():
        bare = word.strip("،۔؟,.?!")  # noqa: RUF001
        style = ' style="color:#d93a3a"' if bare in red else ""
        words.append(f"<span{style}>{html.escape(word)}</span>")
    outline = "-webkit-text-stroke:.055em #20252e;paint-order:stroke fill;" if edge else ""
    return (
        f'<div class="t" data-lines="{lines}" style="font-size:{size}px;color:{colour};{outline}">'
        f"{' '.join(words)}</div>"
    )


def _figure(text: str, size: int, colour: str, more: str = "") -> str:
    return f'<b class="f" style="font-size:{size}px;color:{colour};{more}">{html.escape(text)}</b>'


def _box(style: str, inside: str = "") -> str:
    return f'<div class="b" style="{style}">{inside}</div>'


_CSS = """
*{box-sizing:border-box;margin:0}body{background:transparent}
.c{position:absolute;left:0;display:flex;align-items:center;justify-content:center;overflow:hidden}
.b{display:flex;align-items:center;justify-content:center}
.t{max-width:100%;font-weight:700;text-align:center;text-wrap:balance}
.ur .t{font-family:nastaliq;direction:rtl;line-height:2;word-spacing:.16em}
.en .t{font-family:latin;direction:ltr;line-height:1.25}
.f{font-family:latin;font-weight:700;line-height:1.1;white-space:nowrap;direction:ltr}
"""
_FIT = """
for(const e of document.querySelectorAll('.t')){const n=+e.dataset.lines,k=e.parentElement;
 let s=parseFloat(getComputedStyle(e).fontSize);
 const ok=()=>{const w=[...e.children];
  return new Set(w.map(x=>x.offsetTop)).size<=n&&e.scrollWidth<=k.clientWidth-8&&
   w.every(x=>x.offsetWidth<=k.clientWidth-16)&&e.offsetHeight<=k.clientHeight*1.12};
 while(s>20&&!ok()){s-=2;e.style.fontSize=s+'px'}}
"""


def _draw(
    drawings: dict[str, _Drawing], face: str, scale: float, fonts: Path, work: Path
) -> dict[str, Picture]:
    """Every drawn thing of a scene, with its transparency, at the size of the film."""
    faces = "".join(
        f"@font-face{{font-family:{name};src:url('{(fonts / file).resolve().as_uri()}');"
        f"font-weight:{weight}}}"
        for name, file, weight in (
            ("nastaliq", "NotoNastaliqUrdu-VF.ttf", "400 700"),
            ("latin", "NotoSans-Regular.ttf", "400 900"),
        )
    )
    pages: list[list[str]] = [[]]
    high = 0
    for name, drawing in drawings.items():
        if high and (high + drawing.h) * max(1.0, scale) > 7600:
            pages.append([])
            high = 0
        pages[-1].append(name)
        high += drawing.h
    done: dict[str, Picture] = {}
    browser = find_browser()
    for number, names in enumerate(pages):
        y, body, wide = 0, [], max(drawings[n].w for n in names)
        for name in names:
            d = drawings[name]
            body.append(
                f'<div class="c" style="top:{y}px;width:{d.w}px;height:{d.h}px">{d.code}</div>'
            )
            y += d.h
        page, sheet = work / f"drawn{number}.html", work / f"drawn{number}.png"
        page.write_text(
            f'<!doctype html><meta charset=utf-8><style>{faces}{_CSS}</style><div class="{face}">'
            f"{''.join(body)}</div><script>Promise.all(['nastaliq','latin'].map(f=>"
            f"document.fonts.load('700 40px '+f))).then(()=>{{{_FIT}}})</script>",
            encoding="utf-8",
        )
        command = [
            str(browser), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            "--disable-extensions", "--disable-background-networking", "--disable-sync",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--allow-file-access-from-files",
            f"--force-device-scale-factor={scale:g}", "--default-background-color=00000000",
            "--virtual-time-budget=8000", f"--window-size={max(600, wide)},{y}",
            f"--screenshot={sheet}",
        ]  # fmt: skip
        for attempt in range(2):
            profile = work / f"profile{number}_{attempt}"
            if _run_browser([*command, f"--user-data-dir={profile}", page.as_uri()], sheet):
                break
        else:
            raise GraphicsError("The browser drew nothing for a scene, twice")
        full = cv2.imdecode(np.frombuffer(sheet.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
        y = 0
        for name in names:
            d = drawings[name]
            top, bottom = round(y * scale), round((y + d.h) * scale)
            done[name] = full[top:bottom, : round(d.w * scale)].copy()
            y += d.h
    return done


# --- painting ---------------------------------------------------------------------------


def _rounded(w: int, h: int, r: int) -> Picture:
    mask = np.zeros((h, w), np.uint8)
    r = max(1, min(r, w // 2, h // 2))
    cv2.rectangle(mask, (r, 0), (w - r, h), 255, -1)
    cv2.rectangle(mask, (0, r), (w, h - r), 255, -1)
    for x, y in ((r, r), (w - r - 1, r), (r, h - r - 1), (w - r - 1, h - r - 1)):
        cv2.circle(mask, (x, y), r, 255, -1, cv2.LINE_AA)
    return mask


def _dim(img: Picture, by: float) -> Picture:
    return cv2.convertScaleAbs(img, alpha=1 - by)


def _moved(img: Picture, zoom: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> Picture:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), 0, zoom)
    m[:, 2] += (dx, dy)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


@dataclass
class _Scene:
    """One moment while it is painted. Places are in pixels of a full-size screen."""

    moment: Moment
    place: tuple[float, float, float, float] | None
    tall: bool
    scale: float
    face: str  # the letters: "ur" or "en"
    length: float
    drawn: dict[str, Picture] = field(default_factory=dict)
    film: Picture = None  # the picture of the film at this moment
    clip: Picture = None  # the clip of this moment, whole and wide
    pictures: list[Picture] = field(default_factory=list)  # `pictures_at_s`
    sign: Picture = None  # the genuine logo of a named company
    # With the speaking person: the part of the whole clip that an upright film shows of them, and
    # of the picture that comes next. None: nobody knows.
    views: tuple[View | None, View | None] = (None, None)
    person: bool = False
    at_once: bool = False  # the person stands at the side from the first picture on
    returns: bool = False  # and has the whole screen again before the next picture comes

    @property
    def w(self) -> int:
        return 1080 if self.tall else 1920

    @property
    def h(self) -> int:
        return 1920 if self.tall else 1080

    @property
    def room(self) -> int:
        """How far down a scene may go."""
        if self.moment.hides_captions:
            return FULL_TALL if self.tall else 1080
        return ROOM_TALL if self.tall else ROOM_WIDE

    @property
    def top(self) -> int:
        return 130 if self.tall else 0

    @property
    def mid(self) -> float:
        return (self.top + self.room) / 2

    def px(self, value: float) -> int:
        return round(value * self.scale)

    def at(self, x: float, y: float) -> tuple[int, int]:
        return round(x * self.scale), round(y * self.scale)

    def time(self, line: int) -> float:
        """When the voice says this line."""
        times = self.moment.times_s
        return times[line] if line < len(times) else 0.25 + 0.5 * line

    def flat(self, colour: Colour) -> Picture:
        return np.full((self.px(self.h), self.px(self.w), 3), colour, np.uint8)

    def put(
        self, img: Picture, what: str | Picture, cx: float, cy: float, size: float = 1.0,
        alpha: float = 1.0, angle: float = 0.0,
    ) -> None:  # fmt: skip
        """A drawn thing with its middle at (cx, cy)."""
        s = self.drawn[what] if isinstance(what, str) else what
        if size <= 0.02 or alpha <= 0:
            return
        if angle:
            h, w = s.shape[:2]
            big = int(np.hypot(h, w) * max(size, 0.1)) + 4
            m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, size)
            m[:, 2] += (big / 2 - w / 2, big / 2 - h / 2)
            s = cv2.warpAffine(s, m, (big, big), flags=cv2.INTER_LINEAR)
        elif abs(size - 1) > 1e-3:
            way = cv2.INTER_AREA if size < 1 else cv2.INTER_LINEAR
            s = cv2.resize(s, None, fx=size, fy=size, interpolation=way)
        h, w = s.shape[:2]
        high, wide = img.shape[:2]
        x, y = round(cx * self.scale - w / 2), round(cy * self.scale - h / 2)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(wide, x + w), min(high, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        piece = s[y0 - y : y1 - y, x0 - x : x1 - x].astype(np.float32)
        a = piece[..., 3:] / 255 * _part(alpha)
        under = img[y0:y1, x0:x1, :3]
        img[y0:y1, x0:x1, :3] = (under * (1 - a) + piece[..., :3] * a).astype(np.uint8)

    def window(
        self, img: Picture, inside: Picture, x: float, y: float, w: float, h: float, r: float = 40
    ) -> None:
        """A picture with round corners that fills this place."""
        wide, high = max(2, self.px(w)), max(2, self.px(h))
        rows, columns = inside.shape[:2]
        side = max(wide / columns, high / rows)
        size = (max(wide, math.ceil(columns * side)), max(high, math.ceil(rows * side)))
        small = cv2.resize(inside, size, interpolation=cv2.INTER_AREA)
        top, left = (small.shape[0] - high) // 2, (small.shape[1] - wide) // 2
        small = small[top : top + high, left : left + wide]
        self.put(img, np.dstack([small, _rounded(wide, high, self.px(r))]), x + w / 2, y + h / 2)

    def line(
        self, img: Picture, a: tuple[float, float], b: tuple[float, float], colour: Any, width: int
    ) -> None:
        cv2.line(img, self.at(*a), self.at(*b), colour, max(1, self.px(width)), cv2.LINE_AA)

    def dot(self, img: Picture, x: float, y: float, r: float, colour: Any, width: int = -1) -> None:
        if r > 0:
            thick = width if width < 0 else max(1, self.px(width))
            cv2.circle(img, self.at(x, y), max(1, self.px(r)), colour, thick, cv2.LINE_AA)

    def ring(
        self, img: Picture, c: tuple[float, float], r: tuple[float, float], p: float,
        colour: Colour = YELLOW, dark: float = 0.3,
    ) -> Picture:  # fmt: skip
        """Light on one place, and a line round it as if drawn by hand."""
        if p <= 0:
            return img
        high, wide = img.shape[:2]
        if dark:
            k = self.scale / 4
            mask = np.zeros((high // 4, wide // 4), np.float32)
            middle, size = (round(c[0] * k), round(c[1] * k)), (round(r[0] * k), round(r[1] * k))
            cv2.ellipse(mask, middle, size, -6, 0, 360, 1, -1)
            mask = cv2.resize(cv2.GaussianBlur(mask, (0, 0), 9), (wide, high))[..., None]
            img = (img * (1 - dark * _part(p) * (1 - mask))).astype(np.uint8)
        for k2, (grow, width) in enumerate(((0, 13), (14, 7))):
            end = -100 + 375 * _part(p * 1.25 - 0.25 * k2)
            cv2.ellipse(
                img, self.at(c[0] + 6 * k2, c[1] - 4 * k2),
                self.at(r[0] + grow, max(5, r[1] - grow)), -6, -100, end, colour,
                max(1, self.px(width)), cv2.LINE_AA,
            )  # fmt: skip
        return img

    def figure(self, img: Picture, text: str, cx: float, cy: float, size: float = 1.0) -> None:
        """Digits side by side, so a running figure needs no new drawing."""
        step = 190 * size
        x = cx - (sum(0.5 if c in ",." else 1 for c in text) - 1) / 2 * step
        for c in text:
            if c in ",.":
                x -= 0.25 * step
            self.put(img, f"digit{c}", x, cy, size)
            x += step * (0.75 if c in ",." else 1)

    def stripes(self, t: float) -> Picture:
        """A lively ground for figures."""
        img = self.flat(TEAL)
        for k in range(-self.h, self.w, 140):
            move = k + 20 * t
            self.line(img, (move, 0), (move + self.h, self.h), (112, 106, 26), 42)
        return img


# --- the scenes: what they need drawn, and how they look at each moment ------------------

_DIGITS = {f"digit{c}": _Drawing(230, 380, _figure(c, 330, "#fff")) for c in "0123456789,.×%"}  # noqa: RUF001
_COIN = (
    "border-radius:50%;background:radial-gradient(circle,#f2c14e 52%,#dca52c 53%,#dca52c 58%,"
    "#f2c14e 59%);border:{edge}px solid #d79a1e;width:{size}px;height:{size}px"
)


def _shade(drawn: Picture) -> Picture:
    dark = drawn.copy()
    dark[..., :3] = 0
    return dark


def _message_needs(s: _Scene) -> dict[str, _Drawing]:
    m = s.moment
    sign = _box(
        "width:72px;height:72px;border-radius:50%;background:#b9c4d4", _figure("?", 44, "#2f4a6d")
    )
    bars = _box("width:190px;height:16px;border-radius:8px;background:#8fa3bd")
    order = "row-reverse" if s.face == "ur" else "row"
    bar = _box(
        "width:520px;height:132px;background:#2f4a6d;justify-content:flex-start;padding:0 30px;"
        f"gap:22px;flex:none;flex-direction:{order}",
        sign + bars,
    )
    screen = _box(
        "width:520px;height:960px;border-radius:56px;background:#e7ebf1;overflow:hidden;"
        "flex-direction:column;justify-content:flex-start",
        bar,
    )
    phone = _box(
        "width:560px;height:1000px;background:#14181f;border-radius:74px;padding:20px;"
        "box-shadow:0 0 0 3px #3a414d inset",
        screen,
    )
    needs = {"phone": _Drawing(560, 1000, phone)}
    for n, line in enumerate(m.lines):
        rows = 1 if len(line) <= 20 else 2 if len(line) <= 44 else 3
        high = (70 + 86 * rows) if s.face == "ur" else (54 + 62 * rows)
        corner = "34px 34px 34px 8px" if s.face == "ur" else "34px 34px 8px 34px"
        needs[f"line{n}"] = _Drawing(
            470, high + 10,
            _box(
                f"width:460px;height:{high}px;background:#fff;border-radius:{corner};"
                "box-shadow:0 3px 8px #0003;padding:0 18px",
                _text(line, 46, "#20252e", lines=rows, marked=" ".join(m.marked)),
            ),
        )  # fmt: skip
    if m.look:  # a stamp on the message, with a spoken word
        needs["stamp"] = _stamp_drawing(m.look)
    return needs


def _message(s: _Scene, t: float, ground: Picture | None = None) -> Picture:
    """A telephone with the message. `ground`: the half beside the speaking person, drawn in the
    middle of the screen."""
    if s.person and not s.tall and ground is None:
        return _beside(s, t)
    m = s.moment
    stamped = s.time(len(m.lines) - 1) if m.look else math.inf
    lines = list(range(len(m.lines) - (1 if m.look else 0)))
    phone = s.drawn["phone"].copy()
    y, buzz = 190.0, 9 * math.exp(-7 * t) * math.sin(t * 90)
    for n in lines:
        high = s.drawn[f"line{n}"].shape[0] / s.scale
        since = t - s.time(n)
        if since <= 0 and t > 0.3 and (n == 0 or t > s.time(n - 1) + 0.5):
            for k in range(3):  # somebody is writing
                up = 11 * max(0.0, math.sin(t * 11 - k))
                s.dot(phone, 90 + 44 * k, y + 30 - up, 13, (170, 160, 150, 255))
        s.put(phone, f"line{n}", 268, y + high / 2, 0.5 + 0.5 * _back(since / 0.3), since / 0.06)
        buzz += 9 * math.exp(-7 * max(0.0, since)) * math.sin(t * 90) * (since > 0 and n > 0)
        y += high + 18
        if since <= 0:
            break
    sx, sy = _shake(t - stamped - 0.08, 32)
    if t > stamped + 0.08:
        grey = cv2.cvtColor(cv2.cvtColor(phone[..., :3], cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        phone[..., :3] = _dim(grey, 0.35)
    size = min(1.0, (s.room - s.top) / 1040)
    right = s.place is None or s.place[0] >= 0.5
    if s.tall:
        small = cv2.resize(s.film, (s.px(s.w) // 8, s.px(s.h) // 8), interpolation=cv2.INTER_AREA)
        img = cv2.resize(cv2.GaussianBlur(small, (0, 0), 7), (s.px(s.w), s.px(s.h)))
        img, size, cx, tilt = _dim(img, 0.4), size * 1.25 if s.room > 1200 else size, 540.0, 0.0
        cy = s.mid
    elif ground is not None:
        img, cx, cy, tilt = ground, s.w / 2, s.mid, 3.0
    else:
        way = -1 if right else 1
        img = _moved(s.film, 1.16 + 0.02 * t, s.px(way * 300) + s.px(sx), s.px(sy))
        img, cx, tilt = _dim(img, 0.14), 1400.0 if right else 520.0, -3.0 * -way
        cy = s.mid
    # Once everything is said, the picture goes closer and a line is drawn round the last message.
    last = max((s.time(n) for n in lines), default=0.0)
    closer = _both((t - last - 1.3) / 0.45) if m.marked and not m.look and not s.tall else 0.0
    closer = 0.0 if s.person else closer  # it has a half of its own there
    come = 1.0 if ground is not None and not s.at_once else _ease((t + 0.12) / 0.3)
    size *= 1 + 0.45 * closer
    cx += (960 - cx) * 0.35 * closer
    tilt *= 1 - closer
    img = _dim(img, 0.3 * closer)
    x, y2 = cx + buzz + sx, cy + 500 * (1 - come) + sy + 60 * closer
    s.put(img, _shade(phone), x + 16, y2 + 22, size, 0.35, tilt)
    s.put(img, phone, x, y2, size, 1, tilt)
    if m.marked and not m.look:
        p = _ease((t - last - (1.65 if not s.tall else 0.9)) / 0.45)
        high = s.drawn[f"line{lines[-1]}"].shape[0] / s.scale
        row = y - 18 - high / 2 - 500
        img = s.ring(img, (x - 12 * size, y2 + row * size), (255 * size, high * 0.56 * size), p,
                     RED, 0.25)  # fmt: skip
    if m.look:
        hit = _ease((t - stamped) / 0.13)
        wide = 1.0 if not s.tall else 1.15
        s.put(
            img,
            "stamp",
            x - (0 if ground is not None else 40),
            y2 + 20,
            wide * (2.6 - 1.6 * hit),
            hit,
            9,
        )
    return img


def _stamp_drawing(text: str) -> _Drawing:
    inside = _text(text, 170, "#e0302f", lines=1 if len(text) < 12 else 2)
    style = (
        "width:740px;height:350px;border:16px solid #e0302f;border-radius:36px;"
        "background:#fff8f2f2;padding:0 34px"
    )
    return _Drawing(760, 370, _box(style, inside))


def _stamp_needs(s: _Scene) -> dict[str, _Drawing]:
    needs = {"stamp": _stamp_drawing(s.moment.lines[-1])}
    if len(s.moment.lines) > 1:
        style = "width:740px;height:330px;border-radius:36px;background:#20252ee6;padding:0 34px"
        code = _box(style, _text(s.moment.lines[0], 170, "#fff", lines=2))
        needs["first"] = _Drawing(760, 350, code)
    return needs


def _stamp(s: _Scene, t: float) -> Picture:
    """A word falls on the picture like a stamp, and the picture shakes."""
    hits = s.time(len(s.moment.lines) - 1)
    sx, sy = _shake(t - hits - 0.1, 30)
    first = s.time(0) if len(s.moment.lines) > 1 else math.inf
    fx, fy = _shake(t - first, 16)
    shaken = (s.px(sx + fx), s.px(sy + fy))
    img = _moved(s.film, 1.03, *shaken) if any(shaken) else s.film.copy()
    x, y, w, h = s.place or (0.3, 0.62, 0.4, 0.34)
    cx, cy = (x + w / 2) * s.w, (y + h / 2) * s.h
    size = min(1.0, w * s.w / 760, h * s.h / 370)
    leaves = 1 - _part((t - s.length + 0.15) / 0.15)
    if t >= first:
        q = (t - first) / 0.2
        s.put(img, "first", cx + sx, cy + sy, size * (2.1 - 1.1 * _ease(q)),
              _ease(q * 2) * (1 - _part((t - hits) / 0.12)))  # fmt: skip
    p = (t - hits) / 0.13
    s.put(img, "stamp", cx + sx, cy + sy, size * (2.6 - 1.6 * _ease(p)), _ease(p) * leaves, 7)
    return img


def _big_words_needs(s: _Scene) -> dict[str, _Drawing]:
    m = s.moment
    wide = 980 if s.tall else 1640
    needs = {"coin": _Drawing(180, 180, _box(_COIN.format(edge=12, size=170)))}
    for n, line in enumerate(m.lines):
        mood = m.moods[n] if m.moods else "plain"
        small = len(line.split()) > 2
        size = (150 if s.tall else 170) if small else (210 if s.tall else 260)
        colour = "#20252e" if mood == "plain" else "#fff"
        high = 560 if s.tall else 470
        needs[f"line{n}"] = _Drawing(wide, high, _text(line, size, colour, lines=2))
    return needs


def _big_words(s: _Scene, t: float) -> Picture:
    """Fields of colour push each other away, each with the words that are being said."""
    m = s.moment
    count = len(m.lines)
    moods = m.moods or ("plain",) * count
    img = s.film.copy()
    for n in range(count):
        since = t - s.time(n) + 0.16
        up = _both(since / 0.3)
        if up <= 0:
            continue
        # The second field leaves the first words on the screen; the others cover everything.
        half = n == 1 and count != 1
        share = 0.56 if half else 1.0
        ground = s.flat(FIELDS[moods[n]])
        if n == 0 and m.look == "question":
            _rays(s, ground, t)
        top = s.h * (1 - share)
        bottom = s.h if m.hides_captions else s.room
        middle = (max(top, s.top) + bottom) / 2
        if count > 1 and n == 0:
            lower = _both((t - s.time(1) + 0.16) / 0.3)
            middle += (s.h * 0.44 / 2 + s.top / 2 - middle) * lower
        size = 0.72 + 0.28 * _back((since - 0.1) / 0.3)
        if count > 1 and n == 0:
            size *= 1 - 0.3 * lower
        s.put(ground, f"line{n}", s.w / 2, middle, size, (since - 0.1) / 0.1)
        if moods[n] == "bad":
            cross = _ease((since - 0.55) / 0.3)
            if cross > 0:
                half_w = min(s.w * 0.36, 90.0 * len(m.lines[n]))
                a = (s.w / 2 + half_w, middle - 40)
                s.line(ground, a, (a[0] - 2 * half_w * cross, a[1] + 80 * cross), WHITE, 22)
        if moods[n] == "good" and m.value:  # the words speak of money
            for k in range(9):
                fall = (since - 0.16 - 0.08 * k) / 0.8
                if 0 < fall < 1.7:
                    x = 90 + (k * 617) % (s.w - 180)
                    s.put(ground, "coin", x, top - 120 + (s.h - top) * 0.7 * fall**1.5, 0.75, 1,
                          40 * math.sin(k + 5 * fall) or 1)  # fmt: skip
        rows = img.shape[0]
        if n % 2 or n == 0:  # from below
            edge = int(rows * (1 - share * up))
            img[edge:] = ground[edge:]
        else:
            edge = int(rows * share * up)
            img[:edge] = ground[:edge]
    return img


def _rays(s: _Scene, img: Picture, t: float) -> None:
    """Light that turns slowly behind a question."""
    cx, cy, far = s.w / 2, s.h / 2, 1.2 * max(s.w, s.h)
    for k in range(14):
        a = k * math.pi / 7 + t * 0.35
        ray = [
            s.at(cx, cy),
            s.at(cx + far * math.cos(a), cy + far * math.sin(a)),
            s.at(cx + far * math.cos(a + 0.22), cy + far * math.sin(a + 0.22)),
        ]
        cv2.fillPoly(img, [np.array(ray, np.int32)], (110, 210, 248), cv2.LINE_AA)


def _preview_needs(s: _Scene) -> dict[str, _Drawing]:
    edge = "-webkit-text-stroke:16px #20252e;paint-order:stroke fill"
    return {
        f"n{n}": _Drawing(440, 560, _figure(str(n), 460, "#f2c14e", edge))
        for n in range(1, len(s.pictures) + 1)
    }


def _preview(s: _Scene, t: float) -> Picture:
    """One fast look at every chapter that follows."""
    each = s.length / len(s.pictures)
    k = min(len(s.pictures) - 1, int(t / each))
    p = t / each - k
    img = _moved(s.pictures[k], 1.22 - 0.16 * _ease(p))
    if p < 0.25:
        img = cv2.addWeighted(img, 0.45 + 2.2 * p, s.flat(WHITE), 0.55 - 2.2 * p, 0)
    img = _dim(img, 0.18)
    s.put(img, f"n{k + 1}", s.w / 2, s.mid, 1.25 - 0.25 * _ease(p / 0.6))
    return img


def _chapter_needs(s: _Scene) -> dict[str, _Drawing]:
    number = str(int(s.moment.value or 1))
    window = s.moment.look == "window"
    colour, ink = ("#f2c14e", "#fff") if window else ("#20252e", "#20252e")
    wide = 980 if s.tall else 760 if window else 1000
    return {
        "number": _Drawing(440, 560, _figure(number, 480, colour)),
        "name": _Drawing(wide, 380, _text(s.moment.lines[0], 160, ink, lines=2)),
    }


def _named(s: _Scene, img: Picture, x: float, y: float, size: float, alpha: float) -> None:
    """The name of the chapter; of a company its genuine logo in the same place."""
    if s.sign is None:
        s.put(img, "name", x, y, size, alpha)
    else:
        wide = s.tall or s.moment.look != "window"
        s.put(img, _plate(s, *((760, 340) if wide else (600, 290))), x, y, size, alpha)


def _sheet(s: _Scene, t: float) -> Picture:
    """Three sheets cross the screen in reading direction; the last one carries the number."""
    m, last = s.moment, s.length - 0.55
    img, number = s.film.copy(), int(m.value or 1)
    way = s.face == "ur"  # Urdu is read from the right
    for k, colour in enumerate((RED, YELLOW, PAPER)):
        come, go = _both((t - 0.07 * k) / 0.4), _both((t - last - 0.07 * (2 - k)) / 0.4)
        left, right = (1 - come, 1 - go) if way else (go, come)
        a, b = int(img.shape[1] * left), int(img.shape[1] * right)
        if b <= a:
            continue
        sheet = s.flat(colour)
        if k == 2:
            nx, tx = (540, 540) if s.tall else (1440, 740) if way else (480, 1180)
            ny, ty = (s.mid - 260, s.mid + 160) if s.tall else (s.mid - 40, s.mid - 40)
            s.put(sheet, "number", nx, ny, 0.5 + 0.5 * _back((t - 0.25) / 0.3), (t - 0.25) / 0.08)
            shown = _ease((t - 0.38) / 0.25)
            _named(s, sheet, tx, ty + 60 * (1 - shown), 1, shown)
            step = -130 if way else 130
            for d in range(m.of):
                x = s.w / 2 + step * (d - (m.of - 1) / 2)
                y = ty + 260 if s.tall else s.mid + 250
                mine = d == number - 1
                r = 25 * _back((t - 0.45 - 0.04 * d) / 0.2)
                s.dot(sheet, x, y, r, RED if mine else (165, 185, 195), -1 if mine else 6)
        img[:, a:b] = sheet[:, a:b]
    return img


def _room(s: _Scene, t: float) -> Picture:
    """The picture steps back into a window beside its number, and opens again at the end."""
    small = _both(t / 0.45) * (1 - _both((t - s.length + 0.45) / 0.45))
    gone = 1 - _part((t - s.length + 0.45) / 0.2)
    img = s.flat(INK)
    way = s.face == "ur"
    top, room = s.top, s.room - s.top
    if s.tall:
        w, h = 980.0, 551.0
        x, y = 50.0, s.mid - 480
        nx, ny, tx, ty = 540, y + h + 190, 540, y + h + 420
        if s.room <= ROOM_TALL:
            nx, ny, tx, ty = (860, y + h + 190, 400, y + h + 200) if way else (
                220, y + h + 190, 680, y + h + 200)  # fmt: skip
            y += 110
            ny, ty = ny + 110, ty + 110
    else:
        h = min(720.0, room - 110)
        w = h * 1010 / 720
        x, y = (90.0 if way else 1830 - w), top + (room - h) / 2
        nx = tx = round(x + w + (s.w - x - w) / 2) if way else round(x / 2)
        ny, ty = round(y + h * 0.3), round(y + h * 0.78)
    full_w, full_h = (s.w, s.w * 9 / 16) if s.tall else (s.w, s.h)
    full_y = (s.h - full_h) / 2
    w, h = full_w + (w - full_w) * small, full_h + (h - full_h) * small
    x, y = x * small, full_y + (y - full_y) * small
    s.window(img, s.clip, x, y, w, h, 52 * small + 1)
    if s.tall:  # the film's own picture is another one here, so they fade into each other
        mix = _part(t / 0.2) * (1 - _part((t - s.length + 0.2) / 0.2))
        img = cv2.addWeighted(img, mix, s.film, 1 - mix, 0)
    size = 0.8 if s.tall and s.room <= ROOM_TALL else min(1.0, room / 900)
    s.put(img, "number", nx, ny, size * _back((t - 0.25) / 0.3), gone)
    _named(s, img, tx, ty, size, _ease((t - 0.4) / 0.25) * gone)
    return img


def _chapter(s: _Scene, t: float) -> Picture:
    return _room(s, t) if s.moment.look == "window" else _sheet(s, t)


def _swing(s: _Scene, t: float) -> Picture:
    """A fast swing from one picture to the next, like a camera thrown round."""
    p = t / s.length
    before, after = s.pictures
    go = _both(p)
    wide = before.shape[1]
    x = int(wide * go)
    if s.moment.look == "back":
        img = np.hstack([before[:, x:], after[:, :x]])
    else:
        img = np.hstack([after[:, wide - x :], before[:, : wide - x]])
    return cv2.blur(img, (max(1, int(s.px(260) * math.sin(math.pi * _part(p))) | 1), 1))


# Coasts in degrees, drawn by hand: a picture of the world, not a map to measure on.
_LAND = (
    ((-168, 66), (-156, 71), (-128, 70), (-110, 68), (-95, 69), (-82, 68), (-85, 62), (-94, 59), (-92, 56), (-82, 55), (-80, 51), (-78, 55), (-77, 60), (-72, 62), (-65, 59), (-60, 55), (-56, 52), (-65, 49), (-60, 47), (-66, 44), (-70, 43), (-70, 41), (-74, 40), (-76, 35), (-81, 31), (-80, 25), (-82, 28), (-84, 30), (-90, 29), (-97, 27), (-97, 21), (-94, 18), (-90, 21), (-87, 21), (-88, 16), (-83, 15), (-83, 10), (-79, 9), (-80, 7), (-85, 10), (-92, 14), (-105, 20), (-110, 24), (-115, 31), (-121, 35), (-124, 41), (-124, 48), (-132, 55), (-145, 60), (-155, 58), (-165, 61)),
    ((-45, 60), (-53, 66), (-55, 70), (-65, 76), (-50, 82), (-25, 82), (-20, 74), (-25, 69), (-40, 65)),
    ((-79, 8), (-72, 12), (-62, 10), (-50, 1), (-35, -6), (-39, -15), (-48, -27), (-57, -37), (-65, -42), (-69, -52), (-74, -50), (-71, -30), (-70, -18), (-76, -14), (-81, -5), (-77, 3)),
    ((-6, 36), (10, 37), (11, 33), (20, 32), (32, 31), (37, 22), (43, 12), (51, 12), (41, -2), (40, -15), (35, -22), (32, -29), (25, -34), (18, -34), (12, -17), (13, -6), (9, 2), (8, 5), (-7, 4), (-17, 14), (-16, 22), (-10, 30)),
    ((-9, 37), (-9, 43), (-2, 44), (-1, 47), (-4, 48), (2, 51), (8, 54), (9, 57), (11, 55), (19, 55), (22, 58), (28, 60), (22, 61), (25, 65), (22, 66), (17, 61), (18, 59), (13, 55.5), (11, 59), (6, 58), (5, 62), (14, 68), (26, 71), (41, 67), (40, 65), (44, 67), (60, 69), (70, 72), (85, 74), (105, 77), (115, 74), (140, 73), (160, 70), (179, 68), (178, 63), (163, 60), (156, 52), (155, 60), (142, 59), (140, 50), (130, 42), (129, 35), (126, 35), (125, 40), (121, 39), (119, 35), (122, 31), (117, 23), (108, 21), (109, 12), (105, 9), (100, 13), (104, 1), (98, 9), (97, 17), (91, 22), (87, 21), (80, 15), (80, 10), (77, 8), (73, 17), (72, 21), (67, 25), (57, 26), (50, 30), (56, 25), (59, 22), (52, 16), (44, 13), (35, 28), (34, 31), (36, 36), (28, 37), (26, 40), (35, 42), (41, 41), (37, 46), (31, 46), (28, 42), (24, 40), (23, 37), (20, 40), (13, 45), (18, 40), (16, 38), (12, 42), (9, 44), (3, 43), (0, 39), (-2, 37)),
    ((-5, 50), (1, 51), (0, 53), (-2, 56), (-3, 58), (-6, 57), (-3, 54), (-5, 52)),
    ((-10, 52), (-6, 52), (-6, 55), (-9, 54)),
    ((44, -25), (47, -25), (50, -15), (44, -18)),
    ((114, -22), (122, -18), (130, -12), (136, -12), (136, -17), (140, -17), (142, -11), (146, -19), (153, -26), (150, -37), (144, -38), (138, -35), (131, -31), (118, -35), (115, -33)),
    ((130, 32), (136, 34), (140, 36), (142, 40), (145, 44), (141, 45), (140, 40), (136, 36), (131, 34)),
    ((95, 5), (104, -2), (106, -6), (102, -4)),
    ((109, 1), (117, 7), (118, 1), (115, -4), (110, -3)),
    ((105, -6), (114, -7), (115, -8), (106, -7)),
    ((131, -1), (141, -3), (150, -10), (143, -9), (138, -8)),
    ((120, 18), (122, 18), (125, 11), (126, 7), (122, 8), (121, 13)),
    ((173, -35), (178, -38), (174, -41), (168, -46), (172, -41)),
    ((79, 9), (82, 7), (80, 6)),
)  # fmt: skip
_PER_DEGREE, _STRETCH, _WEST, _NORTH = 12, 1.22, -172.0, 84.0


@lru_cache(maxsize=1)
def _world() -> Picture:
    """The whole world in dots on old paper."""
    wide, high = 360 * _PER_DEGREE, int(144 * _PER_DEGREE * _STRETCH)
    land = np.zeros((high, wide), np.uint8)
    for coast in _LAND:
        points = [
            ((lon - _WEST) * _PER_DEGREE, (_NORTH - lat) * _PER_DEGREE * _STRETCH)
            for lon, lat in coast
        ]
        cv2.fillPoly(land, [np.array(points, np.int32)], 255)
    dots = np.zeros((high, wide), np.uint8)
    for row, y in enumerate(range(8, high, 17)):
        for x in range(8 + row % 2 * 8, wide, 17):
            if land[y, x]:
                cv2.circle(dots, (x, y), 7, 255, -1, cv2.LINE_AA)
    a = dots[..., None] / 255.0
    img = np.full((high, wide, 3), (176, 208, 226), np.float32)
    grain = np.random.default_rng(7).normal(0, 7, (high, wide, 1))
    done: Picture = np.clip(img * (1 - a) + np.array([88, 128, 160]) * a + grain, 0, 255).astype(
        np.uint8
    )
    return done


def _route_needs(s: _Scene) -> dict[str, _Drawing]:
    needs = {
        f"line{n}": _Drawing(560, 200, _text(line, 84, "#7a2e1d"))
        for n, line in enumerate(s.moment.lines)
    }
    if s.moment.value:
        needs["year"] = _Drawing(820, 320, _figure(str(int(s.moment.value)), 260, "#7a2e1d"))
    return needs


def _route(s: _Scene, t: float) -> Picture:
    """The places that are named, and the way between them. At the end the picture as a photo."""
    m = s.moment
    spots = [
        ((lon - _WEST) * _PER_DEGREE, (_NORTH - lat) * _PER_DEGREE * _STRETCH)
        for lon, lat in m.spots
    ]
    last = s.time(len(spots) - 1)
    far = _both((t - last + 0.35) / 0.7) if len(spots) > 1 else 0.0
    xs, ys = [p[0] for p in spots], [p[1] for p in spots]
    near, mid = 1.35, ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    need_w, need_h = max(xs) - min(xs) + 700, max(ys) - min(ys) + 700
    fit = min(near, s.w / need_w, (s.room - s.top) / need_h)
    zoom = near * (fit / near) ** far
    zoom *= 1 + 0.01 * t
    look = (spots[0][0] + (mid[0] - spots[0][0]) * far, spots[0][1] + (mid[1] - spots[0][1]) * far)
    world = _world()
    k = zoom * s.scale
    move = np.array(
        [[k, 0, s.px(s.w / 2) - look[0] * k], [0, k, s.px(s.mid + 60) - look[1] * k]], np.float64
    )
    img = cv2.warpAffine(
        world, move, (s.px(s.w), s.px(s.h)), flags=cv2.INTER_AREA,
        borderMode=cv2.BORDER_CONSTANT, borderValue=(176, 208, 226),
    )  # fmt: skip

    def on(p: tuple[float, float]) -> tuple[float, float]:
        return (p[0] - look[0]) * zoom + s.w / 2, (p[1] - look[1]) * zoom + s.mid + 60

    for n, spot in enumerate(spots):
        x, y = on(spot)
        since = t - s.time(n)
        if n:  # the way from the place before
            go = _both((since + 0.1) / min(1.0, max(0.5, s.length - s.time(n))))
            a, b = np.array(on(spots[n - 1])), np.array((x, y))
            rise = min(a[1], b[1]) - 0.28 * abs(float(a[0] - b[0])) - 40
            top = np.array([(a[0] + b[0]) / 2, max(rise, s.top + 20)])
            r = np.linspace(0, go, 60)[:, None]
            way = (1 - r) ** 2 * a + 2 * r * (1 - r) * top + r**2 * b
            if go > 0:
                for j in range(0, 58, 2):
                    s.line(img, tuple(way[j]), tuple(way[j + 1]), ROUTE, 11)
                s.dot(img, float(way[-1][0]), float(way[-1][1]), 17, ROUTE)
            since = (go - 0.9) * 2.5
        pin = _back(since / 0.25)
        if pin > 0:
            ring = (t * 1.6) % 1
            s.dot(img, x, y, 22 + 60 * ring, ROUTE, max(1, round(7 * (1 - ring))))
            s.dot(img, x, y, 24 * pin, ROUTE)
            inside = min(max(x, 290), s.w - 290)
            s.put(img, f"line{n}", inside, y + 110, pin)
    if m.value:
        gone = 1 - _part((t - last + 0.3) / 0.25) if len(spots) > 1 else 1.0
        x, y = (540, s.top + 170) if s.tall else (560, 220)
        s.put(img, "year", x, y, 1.9 - 0.9 * _ease(t / 0.22), _ease(t / 0.15) * gone, 4)
    photo = s.length - m.pictures_at_s[0] if m.pictures_at_s else 0.0
    if photo > 0 and t > m.pictures_at_s[0]:
        _old_photo(s, img, _ease((t - m.pictures_at_s[0]) / 0.45), old=bool(m.value))
    return img


def _old_photo(s: _Scene, img: Picture, come: float, *, old: bool) -> None:
    """The picture of the film as a paper photo that is laid on the map."""
    w = 900 if s.tall else min(1020, int((s.room - 150) * 16 / 9))
    wide, high, edge = s.px(w), s.px(w * 9 / 16), s.px(30)
    photo = np.full((high + 3 * edge, wide + 2 * edge, 4), 255, np.uint8)
    f = cv2.resize(s.clip, (wide, high), interpolation=cv2.INTER_AREA).astype(np.float32)
    if old:
        grey = f @ np.array([0.114, 0.587, 0.299], np.float32)
        f = 0.5 * f + 0.5 * grey[..., None] * np.array([0.78, 0.95, 1.08], np.float32)
        f = np.clip(20 + f * 0.95, 0, 255)
    photo[edge : edge + high, edge : edge + wide, :3] = f.astype(np.uint8)
    y, angle = s.mid + s.h * 0.85 * (1 - come), 12 - 9 * come
    s.put(img, _shade(photo), s.w / 2 + 20, y + 20, 1, 0.35, angle)
    s.put(img, photo, s.w / 2, y, 1, 1, angle)


def _shown_figure(value: float, like: float) -> str:
    return f"{round(value):,}" if float(like).is_integer() else f"{value:,.1f}"


def _count_needs(s: _Scene) -> dict[str, _Drawing]:
    m = s.moment
    wide = 1000 if s.tall else 1300
    needs = dict(_DIGITS)
    edge = m.look == "times"
    needs["line0"] = _Drawing(wide, 260, _text(m.lines[0], 116, "#fff", lines=1, edge=edge))
    for n, line in enumerate(m.lines[1:], 1):
        code = _box(
            "width:630px;height:180px;background:#fff;border-radius:34px;padding:0 24px",
            _text(line, 72, "#125c62"),
        )
        needs[f"line{n}"] = _Drawing(650, 200, code)
    return needs


def _count(s: _Scene, t: float) -> Picture:
    """A figure runs up to what is said; a number of times shows the picture as often."""
    m = s.moment
    goal = float(m.value or 0)
    starts = s.time(0) - 0.15
    takes = min(1.2, max(0.5, s.length - starts - 0.9))
    if m.look == "times":
        return _times(s, t, int(goal), starts, takes)
    p = _both((t - starts) / takes)
    img = s.stripes(t)
    chips = len(m.lines) - 1
    rows = chips if s.tall else min(chips, 1)
    # Figure, words, bar and what else is needed, one under the other, as large as the room allows.
    k = min(1.0, (s.room - s.top - 60) / (760 + 190 * rows))
    joined = _both((t - s.time(1) + 0.35) / 0.4) if chips else 0.0
    top = s.mid - k * (380 + 95 * rows * joined)
    ended = t - starts - takes
    pop = 1 + (0.15 * math.exp(-6 * ended) if ended > 0 else 0)
    text = _shown_figure(goal * p, goal) + ("%" if m.look == "percent" else "")
    size = min(1.2 * k, (s.w - 120) / (190.0 * max(1, len(text))))
    s.figure(img, text, s.w / 2, top + 190 * k, size * pop * (0.8 + 0.2 * _ease(t / 0.3)))
    s.put(img, "line0", s.w / 2, top + 500 * k, k, _ease((t - s.time(0)) / 0.25))
    a, b, y = s.w / 2 - 0.26 * s.w, s.w / 2 + 0.26 * s.w, top + 690 * k
    s.line(img, (a, y), (b, y), (80, 74, 14), 26)
    full = p if m.look != "percent" else p * min(1.0, goal / 100)
    if full > 0:
        ends = (b, b - (b - a) * full) if s.face == "ur" else (a, a + (b - a) * full)
        s.line(img, (ends[0], y), (ends[1], y), YELLOW, 26)
    for n in range(1, chips + 1):
        if s.tall:
            x, y2 = 540.0, y + (190 * n - 50) * k
        else:
            side = (n - 1) - (chips - 1) / 2
            x, y2 = s.w / 2 + (-side if s.face == "ur" else side) * 660, y + 140 * k
        s.put(img, f"line{n}", x, y2, k * _back((t - s.time(n) + 0.05) / 0.28))
    return img


def _times(s: _Scene, t: float, goal: int, starts: float, takes: float) -> Picture:
    """One picture becomes as many as the voice says."""
    img = s.flat(INK)
    shown = max(1, min(goal, 1 + round((goal - 1) * _part((t - starts) / takes) ** 1.3)))
    full = 1 - _both((t - 0.15) / 0.4)
    columns = min(goal, 3 if s.tall else 5)
    rows = math.ceil(goal / columns)
    head = s.top + (600 if s.tall else 300)
    gap = 22.0
    w = (s.w - 2 * 50 - gap * (columns - 1)) / columns
    h = min(w * 9 / 16 * 1.2, (s.room - head - 20 - gap * (rows - 1)) / rows)
    left = (s.w - columns * w - gap * (columns - 1)) / 2
    for k in reversed(range(shown)):
        column = k % columns
        if s.face == "ur":
            column = columns - 1 - column
        x, y = left + column * (w + gap), head + k // columns * (h + gap)
        if k == 0 and full > 0:
            s.window(img, s.clip, x * (1 - full), y * (1 - full), w + (s.w - w) * full,
                     h + (s.h - h) * full, 26)  # fmt: skip
        else:
            s.window(img, s.clip, x, y, w, h, 26)
    seen = _part(1 - full * 3)
    if seen:
        far = s.face == "ur"
        nx, tx = (540.0, 540.0) if s.tall else (1500.0, 660.0) if far else (420.0, 1260.0)
        ny, ty = (s.top + 150, s.top + 400) if s.tall else (140, 125)
        s.put(img, "line0", tx, ty, 1, seen)
        s.figure(img, f"{shown}×", nx, ny, 0.85 * seen)  # noqa: RUF001
    return img


def _player_needs(s: _Scene) -> dict[str, _Drawing]:
    m = s.moment
    play = (
        '<div style="width:0;height:0;border-left:38px solid #fff;'
        'border-top:24px solid transparent;border-bottom:24px solid transparent"></div>'
    )
    bar = _box(
        "width:1400px;height:110px;background:#14181fee;border-radius:0 0 30px 30px;"
        "justify-content:flex-start;padding:0 40px",
        play,
    )
    needs = {"bar": _Drawing(1400, 120, bar)}
    for n, line in enumerate(m.lines):
        ground = {"good": "#2b9a5f", "bad": "#d93a3a", "plain": "#f2c14e"}[
            m.moods[n] if m.moods else "plain"
        ]
        ink = "#20252e" if ground == "#f2c14e" else "#fff"
        code = _box(
            f"width:420px;height:200px;background:{ground};border-radius:46px;padding:0 24px 20px",
            _text(line, 96, ink),
        )
        needs[f"line{n}"] = _Drawing(430, 210, code)
    return needs


def _player(s: _Scene, t: float) -> Picture:
    """The picture runs in a film player of no brand, with the spoken answers under it."""
    m = s.moment
    small = cv2.resize(s.film, (s.px(s.w) // 8, s.px(s.h) // 8), interpolation=cv2.INTER_AREA)
    img = _dim(cv2.resize(cv2.GaussianBlur(small, (0, 0), 6), (s.px(s.w), s.px(s.h))), 0.55)
    answers = len(m.lines)
    room = s.room - s.top - 60
    w = 1000.0 if s.tall else min(1480.0, (room - (110 if answers else 0)) * 16 / 9)
    h = w * 9 / 16
    come = _back(t / 0.4)
    size = 0.6 + 0.4 * come
    y = s.top + 30 + (room - h - (190 if answers else 0)) / 2 if s.tall else 30.0
    if s.tall and m.logo is not None and s.sign is not None:
        y = max(y, s.top - 40 + SIGN_UPRIGHT[1] + 24)  # the logo stands over the picture, not on it
    bw, bh = w * size, h * size
    bx, by = (s.w - bw) / 2, y + (h - bh) / 2
    s.window(img, _moved(s.clip, 1.02 + 0.03 * t), bx, by, bw, bh, 30)
    k = bw / 1400
    s.put(img, "bar", bx + bw / 2, by + bh - 52 * k, k)
    a, b, line = bx + 130 * k, bx + bw - 50 * k, by + bh - 52 * k
    now = a + (b - a) * _part(t / s.length)
    s.line(img, (a, line), (b, line), (120, 120, 120), 12)
    s.line(img, (a, line), (now, line), (60, 60, 230), 12)
    s.dot(img, now, line, 16, WHITE)
    for n in range(answers):
        side = n - (answers - 1) / 2
        x = s.w / 2 + (-side if s.face == "ur" else side) * (480 if s.tall else 1100)
        since = t - s.time(n)
        beat = 0.35 * math.exp(-5 * since) + 0.14 if since > 0 else 0.0
        later = any(t >= s.time(other) > s.time(n) for other in range(answers))
        y2 = y + h + 130 if s.tall else y + h - 10
        grown = _back((t - 0.15) / 0.3) * (0.78 + beat)
        s.put(img, f"line{n}", x, y2, grown, 0.6 if later or since < 0 else 1)
    return img


def _writing_needs(s: _Scene) -> dict[str, _Drawing]:
    m = s.moment
    page = "width:800px;height:900px;background:#fff;border-radius:18px;box-shadow:0 0 0 2px #d8d2c4 inset"
    needs = {
        "page": _Drawing(820, 920, _box(page)),
        "line0": _Drawing(720, 330, _text(m.lines[0], 84, "#20252e", lines=2)),
    }
    for n, line in enumerate(m.lines[1:], 1):
        if n == 1:
            needs["line1"] = _Drawing(720, 250, _text(line, 140, "#20252e"))
        else:
            code = _box(
                "width:620px;height:150px;background:#f2c14e;border-radius:20px;padding:0 20px",
                _text(line, 76, "#20252e"),
            )
            needs[f"line{n}"] = _Drawing(640, 190, code)
    return needs


def _writing(s: _Scene, t: float, ground: Picture | None = None) -> Picture:
    """The words write themselves on a page beside the picture. `ground`: as in `_message`."""
    if s.person and not s.tall and ground is None:
        return _beside(s, t)
    m, ur = s.moment, s.face == "ur"
    come = _ease(t / 0.35)
    page = s.drawn["page"].copy()
    begins = s.time(0)
    wrote = _part((t - begins) / max(0.6, 0.07 * len(m.lines[0])))
    words = s.drawn["line0"].copy()
    wide = words.shape[1]
    hidden = int(wide * (1 - wrote))
    if ur:
        words[:, :hidden, 3] = 0
    elif hidden:
        words[:, -hidden:, 3] = 0
    title = _both((t - s.time(1) + 0.1) / 0.3) if len(m.lines) > 1 else 0.0
    y = 200 + 210 * title
    s.put(page, words, 410, y)
    if 0 < wrote < 1 or (ground is not None and wrote <= 0):  # it waits there for the first word
        x = 50 + hidden / s.scale if ur else 770 - hidden / s.scale
        s.line(page, (x, y - 60), (x, y + 60), (200, 110, 30, 255), 7)
    for k in range(3):  # the rest of the text, as grey lines
        row = y + 170 + 56 * k
        long = _part((t - begins - 0.4 - 0.17 * k) / 0.4) * (640 - 110 * (k % 2))
        if long > 0 and row < 880 and len(m.lines) < 3:
            a, b = (740, 740 - long) if ur else (80, 80 + long)
            s.line(page, (a, row), (b, row), (206, 200, 192, 255), 17)
    if len(m.lines) > 1:
        s.put(page, "line1", 410, 150, _back((t - s.time(1)) / 0.28))
    for n in range(2, len(m.lines)):
        s.put(page, f"line{n}", 410, 620 + 168 * (n - 2), _back((t - s.time(n)) / 0.28))
    size = min(1.0, (s.room - s.top - 40) / 920)
    if s.tall:
        small = cv2.resize(s.film, (s.px(s.w) // 8, s.px(s.h) // 8), interpolation=cv2.INTER_AREA)
        img = _dim(cv2.resize(cv2.GaussianBlur(small, (0, 0), 6), (s.px(s.w), s.px(s.h))), 0.25)
        s.put(img, page, 540, s.mid + 700 * (1 - come), size * 1.08, come)
        return img
    if ground is not None:
        s.put(ground, page, s.w / 2, s.mid, size)
        return ground
    way = -1 if s.place is None or s.place[0] >= 0.5 else 1
    img = _moved(s.film, 1.12, s.px(way * 330 * _both(t / 0.4)))
    s.put(img, page, 960 - way * (460 + 500 * (1 - come)), s.mid, size, come)
    return img


def _circle(s: _Scene, t: float) -> Picture:
    """Light and a drawn line on the one thing that the words speak of."""
    x, y, w, h = s.moment.region or (0.3, 0.3, 0.4, 0.4)
    leaves = 1 - _part((t - s.length + 0.2) / 0.2)
    shown = _ease((t - s.time(0)) / 0.6)
    c, r = ((x + w / 2) * s.w, (y + h / 2) * s.h), (w * s.w * 0.62, h * s.h * 0.66)
    img = s.ring(s.film.copy(), c, r, shown)
    return img if leaves >= 1 else cv2.addWeighted(img, leaves, s.film, 1 - leaves, 0)


def _share_needs(s: _Scene) -> dict[str, _Drawing]:
    return {
        "coin": _Drawing(780, 780, _box(_COIN.format(edge=52, size=760))),
        "line0": _Drawing(820, 300, _text(s.moment.lines[0], 130, "#fff", edge=True, lines=2)),
    }


def _share(s: _Scene, t: float) -> Picture:
    """A piece is cut out of a coin: as large as the percentage that is said, else just a piece."""
    value = s.moment.value
    turn = 360 * _part((value or 15) / 100)
    img = s.stripes(t)
    big = s.drawn["coin"]
    wide = big.shape[1]
    wedge = np.zeros((big.shape[0], wide), np.uint8)
    middle = (wide // 2, big.shape[0] // 2)
    from_ = 322 - turn / 2
    cv2.ellipse(wedge, middle, (wide, wide), 0, from_, from_ + turn, 255, -1, cv2.LINE_AA)
    apart = _ease((t - s.time(0) - 0.05) / 0.35)
    size = min(1.0, (s.room - s.top - (420 if s.tall else 120)) / 800)
    cx, cy = (540.0, s.top + 620.0 * size) if s.tall else (
        (600.0, s.mid + 20) if s.face == "ur" else (1180.0, s.mid + 20))  # fmt: skip
    rest, piece = big.copy(), big.copy()
    if apart > 0:
        rest[..., 3] = np.minimum(rest[..., 3], 255 - wedge)
        piece[..., 3] = np.minimum(piece[..., 3], wedge)
        s.put(img, piece, cx + 120 * apart * size, cy - 95 * apart * size, size)
    s.put(img, rest, cx, cy, size * _back(t / 0.3))
    lx = 540.0 if s.tall else 1470.0 if s.face == "ur" else 440.0
    ly = min(s.room - 130, cy + 400 * size + 170) if s.tall else s.mid - 190
    s.put(img, "line0", lx, ly, _back((t - s.time(0) - 0.1) / 0.28) * (1 if s.tall else 0.95))
    return img


def _pages_needs(s: _Scene) -> dict[str, _Drawing]:
    return {"line0": _Drawing(420, 250, _text(s.moment.lines[0], 84, "#20252e", lines=2))}


def _pages(s: _Scene, t: float) -> Picture:
    """Blank pages of a calendar turn while the time is named: no number that nobody said."""
    img = s.film.copy()
    x, y, w, h = s.place or (0.08, 0.2, 0.23, 0.44)
    size = min(1.0, w * s.w / 440, h * s.h / 470)
    cx, cy = (x + w / 2) * s.w, (y + h / 2) * s.h
    wide, high = s.px(440), s.px(470)
    card = np.zeros((high, wide, 4), np.uint8)
    card[..., :3], card[..., 3] = 255, _rounded(wide, high, s.px(36))
    head = s.px(100)
    card[:head, :, :3] = RED
    for k in (-1, 1):
        s.dot(card, 220 + 110 * k, 50, 17, (255, 255, 255, 255))
    under = card.copy()
    s.put(card, "line0", 220, 285)
    come = _back(t / 0.25) * (1 - _part((t - s.length + 0.15) / 0.15))
    s.put(img, _shade(card), cx + 12, cy + 16, size * come, 0.3)
    s.put(img, card, cx, cy, size * come)
    turns = (t - s.time(0)) / 0.28
    if 0 < turns < 5 and come > 0.98:
        p = turns % 1
        rows = head + int((high - head) * (1 - p))
        lid = under[:rows].copy()
        lid[..., :3] = (lid[..., :3] * (0.95 - 0.18 * p)).astype(np.uint8)
        s.put(img, lid, cx, cy - size * (470 - rows / s.scale) / 2, size)
    return img


def _notice_needs(s: _Scene) -> dict[str, _Drawing]:
    tick = _box(
        "width:96px;height:96px;border-radius:50%;background:#2b9a5f;flex:none",
        _figure("✓", 60, "#fff"),
    )
    way = "row" if s.face == "ur" else "row-reverse"
    words = _box("width:680px;height:170px;flex:none", _text(s.moment.lines[0], 72, "#20252e"))
    style = (
        "width:880px;height:170px;background:#fff;border-radius:38px;gap:16px;"
        f"flex-direction:{way};box-shadow:0 0 0 3px #0000001a inset"
    )
    return {"line0": _Drawing(900, 190, _box(style, words + tick))}


def _notice(s: _Scene, t: float) -> Picture:
    """A short message drops in from above, as on a telephone."""
    img = s.film.copy()
    x, y, w, h = s.place or (0.5, 0.04, 0.47, 0.18)
    size = min(1.0, w * s.w / 900, h * s.h / 190)
    since = t - s.time(0) + 0.05
    come = _ease(since / 0.3) * (1 - _both((t - s.length + 0.25) / 0.25))
    swing = 14 * math.sin(since * 30) * math.exp(-6 * max(0.0, since))
    cy = (y + h / 2) * s.h
    s.put(img, "line0", (x + w / 2) * s.w, cy - (cy + 120) * (1 - come) + swing, size)
    return img


def _plate(s: _Scene, w: int, h: int) -> Picture:
    """A genuine logo, whole and unchanged, on a plain plate with air around it."""
    logo = s.moment.logo
    assert logo is not None
    wide, high = s.px(w), s.px(h)
    card = np.zeros((high, wide, 4), np.uint8)
    card[..., :3] = WHITE if logo.plate == "light" else (30, 26, 24)
    card[..., 3] = _rounded(wide, high, s.px(38))
    size = min(0.78 * wide / s.sign.shape[1], 0.66 * high / s.sign.shape[0])
    way = cv2.INTER_AREA if size < 1 else cv2.INTER_CUBIC
    inside = s.sign.astype(np.float32)
    inside[..., :3] *= inside[..., 3:] / 255  # so that no colour of the clear parts shows
    inside = cv2.resize(inside, None, fx=size, fy=size, interpolation=way).clip(0, 255)
    y, x = (high - inside.shape[0]) // 2, (wide - inside.shape[1]) // 2
    under = card[y : y + inside.shape[0], x : x + inside.shape[1], :3]
    under[:] = (under * (1 - inside[..., 3:] / 255) + inside[..., :3]).clip(0, 255)
    return card


def _logo_needs(s: _Scene) -> dict[str, _Drawing]:
    logo = s.moment.logo
    assert logo is not None
    w, h = ON_PICTURE["logo"][s.tall]
    style = f"width:{w}px;height:{h}px;background:#fff;border-radius:38px;padding:0 40px"
    return {"name": _Drawing(w, h, _box(style, _text(logo.name, 130, "#20252e")))}


def _logo(s: _Scene, t: float) -> Picture:
    """The sign of the company that is being named, calm and only as long as it is the subject."""
    img = s.film.copy()
    full_w, full_h = ON_PICTURE["logo"][s.tall]
    x, y, w, h = s.place or (0.6, 0.06, full_w / s.w, full_h / s.h)
    size = min(1.0, w * s.w / full_w, h * s.h / full_h)
    card = s.drawn["name"] if s.sign is None else _plate(s, full_w, full_h)
    shown = _ease(t / 0.25) * (1 - _part((t - s.length + 0.2) / 0.2))
    cx, cy = (x + w / 2) * s.w, (y + h / 2) * s.h + 30 * (1 - _ease(t / 0.25))
    s.put(img, _shade(card), cx + 8, cy + 12, size, 0.28 * shown)
    s.put(img, card, cx, cy, size * (0.94 + 0.06 * _ease(t / 0.25)), shown)
    return img


def _with_sign(s: _Scene, img: Picture, t: float) -> Picture:
    """The logo inside a scene that fills the screen."""
    logo = s.moment.logo
    if logo is None or s.sign is None or s.moment.kind in ("logo", "chapter"):
        return img
    shown = _ease((t - logo.at_s) / 0.25) * (1 - _part((t - logo.until_s + 0.2) / 0.2))
    if shown > 0:
        w, h = SIGN_UPRIGHT if s.tall else (330, 176)
        side = s.place is not None and s.place[0] < 0.5  # the scene itself stands on the left
        x = s.w / 2 if s.tall else (s.w - 40 - w / 2 if side or s.face == "ur" else 40 + w / 2)
        if not s.tall and s.place is not None and s.place[0] >= 0.5:
            x = 40 + w / 2
        y = (s.top - 40 if s.tall else 30) + h / 2
        s.put(img, _plate(s, w, h), x, y, 1, shown)
    return img


def _beside_needs(s: _Scene) -> dict[str, _Drawing]:
    m = s.moment
    needs: dict[str, _Drawing] = {}
    if m.value is not None:
        needs |= _DIGITS
    wide, high, size = (980, 250, 116) if s.tall else (840, 190, 104)
    for n, line in enumerate(m.lines):
        mood = m.moods[n] if m.moods else "plain"
        ground, ink = {
            "good": ("#2b9a5f", "#fff"), "bad": ("#d93a3a", "#fff"), "plain": ("#fff", "#20252e")
        }[mood]  # fmt: skip
        code = _box(
            f"width:{wide - 20}px;height:{high - 20}px;background:{ground};border-radius:28px;"
            "padding:0 28px;box-shadow:0 6px 16px #0004",
            _text(line, size, ink, lines=2, marked=" ".join(m.marked)),
        )
        needs[f"line{n}"] = _Drawing(wide, high, code)
    return needs


def _spoken(s: _Scene, t: float) -> Picture:
    """A half of the screen for the words: each one comes up when it is said."""
    m = s.moment
    img = s.stripes(t)
    if m.kind in SIDE:
        return (_message if m.kind == "message" else _writing)(s, t, img)
    left, wide = (0.0, 1080.0) if s.tall else (480.0, 960.0)  # drawn in the middle, moved later
    low = 1700 if m.hides_captions else 1290  # the captions stand below that
    top, low = (PERSON_TALL + 30, low) if s.tall else (50, s.room)
    rows = len(m.lines) + (1.6 if m.value is not None else 0)
    most = 270.0 if s.tall else 210.0
    step = min(most, (low - top) / max(rows, 1))
    y = (top + low) / 2 - step * rows / 2
    if m.value is not None:
        s.figure(
            img, f"{m.value:g}", left + wide / 2, y + 0.8 * step, step * 0.0042 * _back(t / 0.3)
        )
        y += 1.6 * step
    for n in range(len(m.lines)):
        since, middle = t - s.time(n) + 0.06, y + step * (n + 0.5)
        size = min(1.0, step / (most - 10))
        s.put(img, f"line{n}", left + wide / 2, middle, size * _back(since / 0.28), since / 0.08)
        if m.moods and m.moods[n] == "bad" and since > 0.45:  # shown, but not as a statement
            half, cross = min(0.4 * wide, 34.0 * len(m.lines[n])), _ease((since - 0.45) / 0.3)
            a = left + wide / 2 + half
            s.line(
                img, (a, middle - 18), (a - 2 * half * cross, middle - 18 + 36 * cross), WHITE, 14
            )
    return img


def _shown(s: _Scene, whole: Picture, a: View, b: View, p: float) -> Picture:
    """A whole picture on its way from one place on the screen to another. Places are in pixels:
    left, top, width, height of the whole picture."""
    x, y, w, h = (m + (n - m) * p for m, n in zip(a, b, strict=True))
    rows, columns = whole.shape[:2]
    m = np.array(
        [[w * s.scale / columns, 0, x * s.scale], [0, h * s.scale / rows, y * s.scale]], np.float32
    )
    size = (s.px(s.w), s.px(s.h))
    return cv2.warpAffine(whole, m, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _card(
    s: _Scene, t: float, whole: Picture, a: View, b: View, p: float, dx: float, dy: float
) -> Picture:
    """A whole picture with a white frame on a ground, on its way from place a to place b."""
    img = s.stripes(t)
    x, y, w, h = (m + (n - m) * p for m, n in zip(a, b, strict=True))
    x, y = x + dx, y + dy
    cv2.rectangle(img, s.at(x - 10, y - 10), s.at(x + w + 10, y + h + 10), WHITE, -1)
    rows, columns = whole.shape[:2]
    m = np.array(
        [[w * s.scale / columns, 0, x * s.scale], [0, h * s.scale / rows, y * s.scale]], np.float32
    )
    size = (img.shape[1], img.shape[0])
    cv2.warpAffine(whole, m, size, img, cv2.INTER_LINEAR, cv2.BORDER_TRANSPARENT)
    return img


def _slot(view: View, x: float, y: float, w: float, h: float) -> View:
    """Where the whole picture lies when this part of it fills a place on the screen."""
    vx, vy, vw, vh = view
    return x - vx * w / vw, y - vy * h / vh, w / vw, h / vh


def _around(middle: float, shape: float, whole: float = 16 / 9) -> View:
    """The part with this shape round the middle of the main thing, all rows of it."""
    w = min(1.0, shape / whole)
    return min(1 - w, max(0.0, middle - w / 2)), 0.0, w, 1.0


def _beside(s: _Scene, t: float) -> Picture:
    """The speaking person moves to one side; beside them stands the next picture or what is said.
    At the end the next picture takes the screen and pushes the person out. No fade anywhere."""
    m, count = s.moment, len(s.pictures)
    known = not s.tall or s.views[0] is not None
    go = 1.0 if s.at_once or not known else _both(t / GLIDE_S)
    if s.returns:
        go = min(go, _both((s.length - t) / GLIDE_S))
    out = _both((t - s.length + LEAVE_S) / LEAVE_S) if count else 0.0
    face, thing = m.middles
    words = bool(m.lines)
    # The new picture pushes everything out; else it is already there and grows.
    pushes = words or (s.tall and s.views[1] is None)
    near = 1.03 + 0.008 * t  # a still picture beside the person moves a little
    near += (1 - near) * out
    if s.tall:
        keeps = PERSON_TALL
        half = _slot(_around(face, s.w / keeps), 0, 0, s.w, keeps)
        full = _slot(s.views[0], 0, 0, s.w, s.h) if s.views[0] else half
        up = out * (s.h if pushes else keeps)
        img = _shown(s, s.clip, full, half, go)
        img = _shift(s, img, 0, -up)
        edge = s.h - go * (s.h - keeps) - up  # the first row of the other half
        if words:
            _lay(s, img, _shift(s, _spoken(s, t), 0, edge - keeps), edge)
        elif m.framed:
            place = ((s.w - FRAMED_TALL) / 2, keeps + 30.0, FRAMED_TALL, FRAMED_TALL * 9 / 16)
            last = _slot(s.views[1], 0, 0, s.w, s.h) if s.views[1] else place
            dy = max(0.0, edge - keeps) if s.views[1] else edge - keeps
            _lay(s, img, _card(s, t, s.pictures[1], place, last, out, 0, dy), edge)
        else:
            place = _slot(_around(thing, s.w / (s.h - keeps)), 0, keeps, s.w, s.h - keeps)
            if s.views[1]:
                last = _slot(s.views[1], 0, 0, s.w, s.h)
                panel = _shown(s, s.pictures[1], place, last, out)
                panel = _shift(s, _moved(panel, near), 0, max(0.0, edge - keeps))
            else:  # it stands on a ground of its own there, so it comes up as a new picture
                panel = _shift(s, _shown(s, s.pictures[1], place, place, 0), 0, edge - keeps)
            _lay(s, img, panel, edge)
        if pushes and out > 0:
            _lay(s, img, _shift(s, s.pictures[0], 0, s.h * (1 - out)), s.h * (1 - out))
        _edge(s, img, edge, upright=False)
        return img
    right = s.place is None or s.place[0] >= 0.5
    way = 1 if right else -1  # to the right the information, to the left the person
    middle = s.w / 2 + way * s.w / 4
    move = go * (s.w - middle - face * s.w)
    gone = -way * out * (s.w if words else s.w / 2)
    img = _shift(s, s.film, move + gone, 0)
    edge = s.w * (1 - go / 2) - out * (s.w if words else s.w / 2)
    edge = edge if right else s.w - edge
    if words:
        panel = _shift(s, _spoken(s, t), way * (s.w / 4 + (1 - go) * s.w / 2) + gone, 0)
        _lay(s, img, panel, edge, right)
        if out > 0:
            line = s.w / 2 + way * s.w * (0.5 - out)
            _lay(s, img, _shift(s, s.pictures[0], way * s.w * (1 - out), 0), line, right)
    elif m.framed:
        place = (middle - FRAMED / 2, (50 + s.room - FRAMED * 9 / 16) / 2, FRAMED, FRAMED * 9 / 16)
        dx = way * (1 - go) * s.w / 2
        panel = _card(s, t, s.pictures[0], place, (0.0, 0.0, s.w, s.h), out, dx, 0)
        _lay(s, img, panel, edge, right)
    else:
        over = middle - thing * s.w
        over = min(s.w / 2, max(0.0, over)) if right else max(-s.w / 2, min(0.0, over))
        over = over * (1 - out) + way * (1 - go) * s.w / 2
        _lay(s, img, _moved(s.pictures[0], near, s.px(over)), edge, right)
    _edge(s, img, edge, upright=True)
    return img


def _shift(s: _Scene, img: Picture, dx: float, dy: float) -> Picture:
    if abs(dx) < 0.01 and abs(dy) < 0.01:
        return img.copy()
    m = np.array([[1, 0, dx * s.scale], [0, 1, dy * s.scale]], np.float32)
    size = (img.shape[1], img.shape[0])
    return cv2.warpAffine(img, m, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _lay(s: _Scene, img: Picture, what: Picture, edge: float, right: bool | None = None) -> None:
    """One picture over the other from this row (None) or column on, to the right or the left."""
    at = max(0, s.px(edge))
    if right is None:
        img[at:] = what[at:]
    elif right:
        img[:, at:] = what[:, at:]
    else:
        img[:, :at] = what[:, :at]


def _edge(s: _Scene, img: Picture, at: float, *, upright: bool) -> None:
    """A clear line between the person and what stands beside them."""
    if upright and 0 < at < s.w:
        s.line(img, (at, 0), (at, s.h), WHITE, 10)
    elif not upright and 0 < at < s.h:
        s.line(img, (0, at), (s.w, at), WHITE, 10)


_Needs = Callable[[_Scene], dict[str, _Drawing]]
_SCENES: dict[str, tuple[_Needs, Callable[[_Scene, float], Picture]]] = {
    "message": (_message_needs, _message),
    "stamp": (_stamp_needs, _stamp),
    "big_words": (_big_words_needs, _big_words),
    "preview": (_preview_needs, _preview),
    "chapter": (_chapter_needs, _chapter),
    "swing": (lambda _: {}, _swing),
    "route": (_route_needs, _route),
    "count": (_count_needs, _count),
    "player": (_player_needs, _player),
    "writing": (_writing_needs, _writing),
    "circle": (lambda _: {}, _circle),
    "share": (_share_needs, _share),
    "pages": (_pages_needs, _pages),
    "notice": (_notice_needs, _notice),
    "logo": (_logo_needs, _logo),
    "beside": (_beside_needs, _beside),
}


# --- the film under the scenes -----------------------------------------------------------


def _bare_film(timeline: Timeline) -> Timeline:
    """Only the pictures, as they are framed and coloured in the film."""
    return timeline.model_copy(
        update={"graphics_clips": (), "caption_clips": (), "audio_clips": ()}
    )


def _whole_clips(timeline: Timeline) -> Timeline:
    """Each clip alone, wide and without its slow movement: a picture to put into a window."""
    clips: list[VideoClip | StillClip] = []
    for clip in timeline.video_clips:
        if clip.window is not None and clip.window.index:
            continue
        update: dict[str, Any] = {"transforms": (), "window": None, "panel": "full"}
        if not clip.is_pinned_insert:
            update["crop_fit"] = CropFit(mode="cover")
        if isinstance(clip, StillClip):
            update["pan_zoom"] = False
        clips.append(clip.model_copy(update=update))
    size = {"width": 1920, "height": 1080, "aspect_ratio": "16:9"}
    return _bare_film(timeline).model_copy(update={"video_clips": tuple(clips), **size})


def _upright_view(clip: VideoClip | StillClip | None) -> View | None:
    """The part of a wide clip that fills an upright film. None: it stands on a ground there, or
    the clip has another shape or a movement of its own."""
    if clip is None or clip.crop_fit.mode not in ("cover", "reframe") or clip.window is not None:
        return None
    if any(k.scale != 1 or k.x or k.y for k in clip.transforms[:1]):
        return None
    return clip.crop_fit.rect or _around(0.5, 9 / 16)


def clip_at(timeline: Timeline, at_s: float) -> VideoClip | StillClip | None:
    """The picture of the film at this moment; a client's clip lies over the others."""
    here = [
        c
        for c in timeline.video_clips
        if c.timeline_start_s <= at_s + 1e-6 < c.timeline_start_s + c.timeline_duration_s
    ]
    return max(here, key=lambda c: (c.is_pinned_insert, c.timeline_start_s), default=None)


def speaks(clip: VideoClip | StillClip | None) -> bool:
    return clip is not None and clip.visual_intent.get("narration_aligned") is True


def _frames(
    timeline: Timeline, media: dict[str, Path], preset: str, first: int, last: int, file: Path
) -> Iterator[Picture]:
    """The pictures of the film from one frame to another, one after the other."""
    plan = build_render_plan(timeline, media, file, preset=preset, only=(first, last))
    wide, high = plan.preset.width, plan.preset.height
    command = [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", *plan.args, "-"]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
        assert process.stdout is not None
        try:
            size = wide * high * 3
            for number in range(first, last):
                raw = process.stdout.read(size)
                if len(raw) < size:
                    process.wait()
                    errors.seek(0)
                    said = errors.read().decode("utf-8", "replace")[-400:]
                    raise GraphicsError(f"The film has no picture {number} for a scene: {said}")
                yield np.frombuffer(raw, np.uint8).reshape(high, wide, 3)
        finally:
            process.stdout.close()
            process.kill()
            process.wait()


def _one(
    timeline: Timeline, media: dict[str, Path], preset: str, at_s: float, file: Path
) -> Picture:
    last = max(1, round(timeline.duration_s * timeline.fps)) - 1
    frame = min(last, max(0, round(at_s * timeline.fps)))
    return next(iter(_frames(timeline, media, preset, frame, frame + 1, file))).copy()


def scene_pictures(
    timeline: Timeline, clip: GraphicsClip, media: dict[str, Path], *, preset: str, fonts: Path,
    work: Path, only: Sequence[float] | None = None,
) -> Iterator[Picture]:  # fmt: skip
    """Every picture of one scene. `only`: just those at these seconds of the scene."""
    assert clip.spec is not None and clip.spec.moment is not None
    moment, fps = clip.spec.moment, timeline.fps
    size = RenderPreset.for_timeline(timeline, preset)
    tall = timeline.height > timeline.width
    first = round(clip.timeline_start_s * fps)
    last = max(first + 1, round(clip.timeline_end_s * fps))
    film, whole = _bare_film(timeline), _whole_clips(timeline)
    scene = _Scene(
        moment=moment,
        place=clip.spec.place,
        tall=tall,
        scale=size.width / (1080 if tall else 1920),
        face="ur" if clip.spec.language.lower().startswith("ur") else "en",
        length=(last - first) / fps,
    )
    under = clip_at(timeline, clip.timeline_start_s + 0.05)
    scene.person = speaks(under)
    if moment.kind == "beside" or (moment.kind in SIDE and scene.person):
        assert under is not None
        scene.at_once = clip.timeline_start_s - under.timeline_start_s < 0.06
        shown_until = under.timeline_start_s + under.timeline_duration_s
        scene.returns = shown_until - clip.timeline_end_s > 0.1
        following = clip_at(timeline, moment.pictures_at_s[0]) if moment.pictures_at_s else None
        scene.views = _upright_view(under), _upright_view(following)
        scene.pictures = [
            _one(source, media, preset, moment.pictures_at_s[0], work / f"next{n}.mp4")
            for n, source in enumerate((film, whole) if tall else (film,))
            if moment.pictures_at_s
        ]
    if moment.kind in ("preview", "swing"):
        scene.pictures = [
            _one(film, media, preset, at, work / f"at{n}.mp4")
            for n, at in enumerate(moment.pictures_at_s)
        ]
    if moment.logo is not None and moment.logo.artifact is not None:
        file = media[moment.logo.artifact.artifact_id]
        sign = cv2.imdecode(np.frombuffer(file.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
        if sign is None or sign.ndim != 3 or sign.dtype != np.uint8:
            raise GraphicsError(f"The logo of {moment.logo.name!r} is no usable picture")
        clear = np.full((*sign.shape[:2], 1), 255, np.uint8)
        scene.sign = sign if sign.shape[2] == 4 else np.dstack([sign, clear])
    needs, paint = _SCENES[moment.kind]
    if wanted := needs(scene):
        scene.drawn = _draw(wanted, scene.face, scene.scale, fonts, work)

    def pictures(start: int, stop: int) -> Iterator[Picture]:
        under = _frames(film, media, preset, start, stop, work / f"film{start}.mp4")
        beside = (
            _frames(whole, media, preset, start, stop, work / f"clip{start}.mp4")
            if moment.kind in NEEDS_CLIP or (tall and moment.kind == "beside")
            else None
        )
        for number, picture in zip(range(start, stop), under, strict=True):
            scene.film = picture
            if beside is not None:
                scene.clip = next(beside)
            at_s = (number - first) / fps
            yield _with_sign(scene, paint(scene, at_s), at_s)

    if only is None:
        yield from pictures(first, last)
    else:
        for at in only:
            number = min(last - 1, first + round(at * fps))
            yield from pictures(number, number + 1)


def moments_of(timeline: Timeline) -> list[GraphicsClip]:
    return [g for g in timeline.graphics_clips if g.spec and g.spec.moment]


def logos_of(timeline: Timeline) -> list[ArtifactRef]:
    """The genuine logo files that the scenes of this film need."""
    logos = [g.spec.moment.logo for g in moments_of(timeline) if g.spec and g.spec.moment]
    return [logo.artifact for logo in logos if logo is not None and logo.artifact is not None]


def paint_scenes(
    timeline: Timeline, media: dict[str, Path], *, preset: str, fonts: Path, work: Path
) -> list[TextLayer]:
    """One layer for each scene of the film, in the order of time."""
    size = RenderPreset.for_timeline(timeline, preset)

    def made(number: int, clip: GraphicsClip) -> TextLayer:
        fps = timeline.fps
        first = round(clip.timeline_start_s * fps)
        last = max(first + 1, round(clip.timeline_end_s * fps))
        target = work / f"scene_{number}.mp4"
        with tempfile.TemporaryDirectory(
            prefix="scene_", dir=work, ignore_cleanup_errors=True
        ) as folder:
            pictures = scene_pictures(
                timeline, clip, media, preset=preset, fonts=fonts, work=Path(folder)
            )
            encode_raw_frames(
                (np.ascontiguousarray(p).tobytes() for p in pictures),
                ["-f", "rawvideo", "-pix_fmt", "bgr24", "-video_size",
                 f"{size.width}x{size.height}", "-framerate", f"{fps:g}", "-i", "-",
                 "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd,"
                 "format=yuv444p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:"
                 "color_trc=bt709",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", str(target)],
                timeout_s=growing_limit_s((last - first) / fps, PAINT_LIMIT_PER_S, 600.0),
            )  # fmt: skip
        return TextLayer(target, 0, 0, first / fps, last / fps)

    scenes = moments_of(timeline)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        return list(pool.map(made, range(len(scenes)), scenes))
