"""Animated text on screen: captions, openings, numbers, lists and chapters.

Chrome or Edge draws the text, because only a browser shapes Urdu Nastaliq
well and also gives free layout. A picture is a pure function of the clip and
the time, so the same timeline gives the same frames. Many states are drawn on
one tall sheet, cut apart by FFmpeg and joined to a small transparent film that
the renderer lays over the video.

Only bundled fonts are used and the browser gets no network. If no browser is
installed the render stops with a clear message; text is never left out quietly.
"""

from __future__ import annotations

import html
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from vp.domain.timeline import CaptionClip, GraphicsClip, GraphicSpec, Timeline
from vp.failures import FailureType, PipelineFailure
from vp.media.ffmpeg import encode_raw_frames, growing_limit_s, run_ffmpeg

if TYPE_CHECKING:
    from vp.profiles.style_profile import StyleProfile

CAPTION_TEMPLATES = ("box_word", "pop_word", "calm_plate")
BROWSER_TIMEOUT_S = 60.0
SHEETS_AT_ONCE = 3
# The film is written while its sheets are drawn. 1200 s in 9:16 took 718 s on the busy PC.
FILM_LIMIT_PER_S = 4.0
MAX_SHEET_PX = 7800  # browsers stop drawing above 8192 on some graphics cards
RED, YELLOW = "#E3262E", "#FFDF80"
_FONTS = {
    "nastaliq": ("NotoNastaliqUrdu-VF.ttf", "400 700"),
    "latin": ("NotoSans-Regular.ttf", "400"),
}


class GraphicsError(RuntimeError):
    pass


@dataclass(frozen=True)
class TextLayer:
    """A transparent film and its place on the video."""

    path: Path
    x: int
    y: int
    start_s: float
    end_s: float


@dataclass(frozen=True)
class _Box:
    x: int
    y: int
    w: int
    h: int


# The part above the captions; a smaller picture also draws faster.
_TEXT_WIDE, _TEXT_TALL = _Box(0, 0, 1920, 760), _Box(0, 160, 1080, 960)
_BELOW = 20  # the edge and the shadow of a text


def _text_box(spec: GraphicSpec, tall: bool) -> _Box:
    """Where a text is drawn. It goes down with a text that stands lower than usual."""
    box = _TEXT_TALL if tall else _TEXT_WIDE
    if not spec.place or spec.template == "chapter":
        return box
    low = math.ceil((spec.place[1] + spec.place[3]) * (1920 if tall else 1080)) + _BELOW
    lower = max(0, low - box.y - box.h)
    return _Box(box.x, box.y + math.ceil(lower / 4) * 4, box.w, box.h)


def needs_browser(timeline: Timeline) -> bool:
    return any(g.spec for g in timeline.graphics_clips) or any(
        c.animation in CAPTION_TEMPLATES for c in timeline.caption_clips
    )


def find_browser() -> Path:
    """`VP_BROWSER`, else an installed Chrome or Edge."""
    named = os.environ.get("VP_BROWSER")
    if named:
        if Path(named).is_file():
            return Path(named)
        raise GraphicsError(f"VP_BROWSER points at a missing file: {named}")
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge"):
        if found := shutil.which(name):
            return Path(found)
    for root in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        for tail in (
            "Google/Chrome/Application/chrome.exe",
            "Microsoft/Edge/Application/msedge.exe",
        ):
            candidate = Path(os.environ.get(root, "")) / tail
            if os.environ.get(root) and candidate.is_file():
                return candidate
    raise GraphicsError(
        "Text on screen needs Google Chrome or Microsoft Edge. Install one, or set VP_BROWSER."
    )


def require_caption_browser(style: StyleProfile) -> None:
    """Stop before anything is paid when this computer cannot draw the style's captions."""
    looks = [c.style for c in (style.captions, style.shorts_captions) if c]
    if not any(look in CAPTION_TEMPLATES for look in looks):
        return
    try:
        find_browser()
    except GraphicsError as exc:
        raise PipelineFailure(
            FailureType.USER_INPUT,
            f"The style {style.name!r} needs Google Chrome or Microsoft Edge to draw its captions, "
            "and neither was found on this computer. Install one of them, then start again. "
            f"Nothing was paid for this step. ({exc})",
        ) from exc


# --- movement ---------------------------------------------------------------


def _clamp(p: float) -> float:
    return min(1.0, max(0.0, p))


def _out(p: float) -> float:
    return 1 - (1 - _clamp(p)) ** 3


def _back(p: float) -> float:
    """Shoots a little past its place, then settles."""
    q = _clamp(p) - 1
    return 1 + 2.4 * q**3 + 1.4 * q**2


def _style(**css: object) -> str:
    return ";".join(f"{k.replace('_', '-')}:{v}" for k, v in css.items())


# --- text -------------------------------------------------------------------


def _face(language: str) -> str:
    return "ur" if language.lower().startswith("ur") else "en"


def _words(text: str, accent: Sequence[str], style: Callable[[int], str] | None = None) -> str:
    """Whole words only: Urdu letters join, so a word is never cut apart."""
    marked = {_bare(word) for phrase in accent for word in phrase.split()}
    drawn: list[str] = []
    for i, word in enumerate(text.split()):
        span = (
            f'<span class="w{" a" if _bare(word) in marked else ""}"'
            f' style="{style(i) if style else ""}">{html.escape(word)}</span>'
        )
        if drawn and _bare(word) == "آئی" and drawn[-1].endswith(">اے</span>"):
            # "AI" is one name: it never ends one line and begins the next.
            drawn[-1] = f"<nobr>{drawn[-1]} {span}</nobr>"
        else:
            drawn.append(span)
    return " ".join(drawn)


def _bare(word: str) -> str:
    return re.sub(r"^\W+|\W+$", "", word).lower()


def _grown(word: str, face: str, push: float) -> float:
    """A long English word grows less, or it would touch the words beside it."""
    if face != "en" or len(word) < 10:
        return push
    return min(push, 1 + 0.45 / len(word))


# --- captions ---------------------------------------------------------------


def _caption_states(clip: CaptionClip, tall: bool) -> list[tuple[float, str]]:
    """(time, html) for one phrase; whole words change, one at a time."""
    face, lines = _face(clip.language), 3 if tall else 2
    words = [w.word for w in clip.words] or clip.text.split()
    if clip.words:
        starts = [w.start_s for w in clip.words]
    else:
        step = (clip.timeline_end_s - clip.timeline_start_s) / max(1, len(words))
        starts = [clip.timeline_start_s + i * step for i in range(len(words))]
    kind = clip.animation

    def state(active: int, enter: float = 1.0, push: float = 1.0) -> str:
        spans = []
        for i, word in enumerate(words):
            css = ""
            name = "w"
            if i == active:
                name += " on"
                if kind == "pop_word":
                    css = _style(transform=f"scale({_grown(word, face, push):.3f})")
            elif i > active and kind == "calm_plate":
                css = _style(opacity=0.5)
            spans.append(f'<span class="{name}" style="{css}">{html.escape(word)}</span>')
        moved = _style(
            opacity=f"{_clamp(enter * 1.6):.3f}",
            transform=f"translateY({(1 - _out(enter)) * 26:.1f}px) scale({0.9 + 0.1 * _out(enter):.3f})",
        )
        return (
            f'<div class="cap {kind} {face}{" tall" if tall else ""}" style="{moved}">'
            f'<div class="fit" data-lines="{lines}">{" ".join(spans)}</div></div>'
        )

    first = min(clip.timeline_start_s, starts[0])
    states = [(first + n / 30, state(0, enter=(n + 1) / 4)) for n in range(3)]
    for i, start in enumerate(starts):
        at = max(start, first + 0.1) if i == 0 else max(start, states[-1][0] + 1e-3)
        if kind == "pop_word":
            states.append((at, state(i, push=1.2)))
            at += 0.07
        states.append((at, state(i, push=1.1)))
    return states


def _without_doubles(
    states: list[tuple[float, str]], timeline: Timeline
) -> list[tuple[float, str]]:
    """No captions while a drawn scene already shows the same words large."""
    for graphic in timeline.graphics_clips:
        if not (graphic.spec and graphic.spec.moment and graphic.spec.moment.hides_captions):
            continue
        begins, ends = graphic.timeline_start_s, graphic.timeline_end_s
        before = [s for s in states if s[0] < begins - 1e-6]
        meanwhile = [s for s in states if begins - 1e-6 <= s[0] <= ends]
        after = [s for s in states if s[0] > ends]
        back = (meanwhile or before)[-1:]  # the caption that stands there when the scene ends
        states = [*before, (begins, ""), *((ends, s[1]) for s in back), *after]
    return states


# --- openings, numbers, lists, chapters ---------------------------------------


def _hook(template: str, clip: GraphicsClip, t: float, face: str, lines: int) -> str:
    spec = clip.spec
    assert spec is not None
    count = len(spec.text.split())
    if template == "hook_pop":

        def pop(i: int) -> str:
            p = (t - 0.11 * i) / 0.3
            return _style(
                opacity=f"{_clamp(p * 3):.3f}",
                transform=f"translateY({(1 - _out(p)) * 70:.1f}px) scale({0.55 + 0.45 * _back(p):.3f})",
            )

        shown = _style(opacity=f"{_clamp(t / 0.16):.3f}")
        return (
            f'<div class="card" style="{shown}"><div class="fit big" data-lines="{lines}">'
            f"{_words(spec.text, spec.accent, pop)}</div></div>"
        )
    if template == "hook_slam":
        p = t / 0.26
        css = _style(
            opacity=f"{_clamp(p * 1.6):.3f}", transform=f"scale({1 + 0.9 * (1 - _out(p)):.3f})"
        )
        return (
            f'<div class="card" style="{css}"><div class="fit big" data-lines="{lines}">'
            f"{_words(spec.text, spec.accent)}</div></div>"
        )
    side = "right" if face == "ur" else "left"
    if template == "hook_band":
        p, q = _out(t / 0.32), _out((t - 0.16) / 0.36)
        hidden = (1 - p) * 100
        clip_css = (
            f"inset(-9% -9% -9% {hidden * 1.09 - 9:.1f}%)"  # with the soft edge of the card
            if side == "right"
            else f"inset(-9% {hidden * 1.09 - 9:.1f}% -9% -9%)"
        )
        slide = (1 - q) * (60 if side == "right" else -60)
        text = _style(opacity=f"{q:.3f}", transform=f"translateX({slide:.1f}px)")
        return (
            f'<div class="card" style="clip-path:{clip_css}"><div class="fit big" '
            f'data-lines="{lines}" style="{text}">{_words(spec.text, spec.accent)}</div></div>'
        )

    def rise(i: int) -> str:
        p = (t - 0.09 * i) / 0.42
        cover = (1 - _out(p)) * 100
        return _style(
            clip_path=f"inset(-20% -10% {cover * 1.4 - 40:.1f}% -10%)",
            transform=f"translateY({(1 - _out(p)) * 90:.1f}px)",
        )

    line = _style(width=f"{_out((t - 0.09 * count) / 0.45) * 34:.1f}%")
    shown = _style(opacity=f"{_clamp(t / 0.16):.3f}")
    return (
        f'<div class="card" style="{shown}"><div class="fit big" data-lines="{lines}">'
        f'{_words(spec.text, spec.accent, rise)}</div><div class="line" style="{line}"></div></div>'
    )


def _count_up(value: str, p: float) -> str:
    """Count to the figure as written: 117, 2,345.60, 38%, $25."""
    match = re.search(r"\d+(?:,\d{3})*(?:\.\d+)?", value)
    if match is None or p >= 1:
        return value
    raw = match.group()
    decimals = len(raw.partition(".")[2])
    now = float(raw.replace(",", "")) * p
    shown = f"{now:,.{decimals}f}" if "," in raw else f"{now:.{decimals}f}"
    return value[: match.start()] + shown + value[match.end() :]


def _graphic(clip: GraphicsClip, t: float, tall: bool) -> str:
    spec = clip.spec
    assert spec is not None
    face, lines = _face(spec.language), 3 if tall else 2
    leave = clip.timeline_end_s - clip.timeline_start_s - t
    out = _clamp(leave / 0.2)
    if spec.template.startswith("hook_"):
        body = _hook(spec.template, clip, t, face, lines)
    elif spec.template == "number":
        p = _back(t / 0.3)
        number = _style(transform=f"scale({0.6 + 0.4 * p:.3f})", opacity=f"{_clamp(t / 0.1):.3f}")
        label = _out((t - 0.35) / 0.35)
        text = _style(opacity=f"{label:.3f}", transform=f"translateY({(1 - label) * 30:.1f}px)")
        body = (
            f'<div class="card" style="opacity:{_clamp(t / 0.1):.3f}">'
            f'<div class="fit num" data-lines="1" style="{number}"><bdi dir="ltr" class="w">'
            f"{html.escape(_count_up(spec.value, _out(t / 0.7)))}</bdi></div>"
            f'<div class="fit label" data-lines="2" style="{text}">'
            f"{_words(spec.text, spec.accent)}</div></div>"
        )
    elif spec.template == "list":
        rows = []
        for i, item in enumerate(spec.items):
            at = spec.item_times_s[i] if spec.item_times_s else 0.25 + 0.5 * i
            p = _out((t - at) / 0.35)
            shift = (1 - p) * (70 if face == "ur" else -70)
            css = _style(opacity=f"{p:.3f}", transform=f"translateX({shift:.1f}px)")
            rows.append(
                f'<div class="row" style="{css}">'
                f'<div class="fit item" data-lines="1">{_words(item, spec.accent)}</div></div>'
            )
        head = (
            f'<div class="row head" style="opacity:{_clamp(t / 0.2):.3f}">'
            f'<div class="fit" data-lines="1">{_words(spec.text, spec.accent)}</div></div>'
        )
        body = f'<div class="list">{head if spec.text else ""}{"".join(rows)}</div>'
    else:
        p = _out(t / 0.35)
        hidden = (1 - p) * 100
        side = f"inset(0 0 0 {hidden:.1f}%)" if face == "ur" else f"inset(0 {hidden:.1f}% 0 0)"
        chip = f"<b>{html.escape(spec.value)}</b>" if spec.value else ""
        body = (
            f'<div class="chapter" style="clip-path:{side}">{chip}'
            f'<div class="fit" data-lines="1">{_words(spec.text, spec.accent)}</div></div>'
        )
    kind = spec.template.partition("_")[0]
    where, name = "", "in"
    if spec.place and kind != "chapter":
        box = _text_box(spec, tall)
        screen_w, screen_h = (1080, 1920) if tall else (1920, 1080)
        x, y, w, h = spec.place
        name = "in placed"
        where = _style(
            left=f"{x * screen_w - box.x:.1f}px", top=f"{y * screen_h - box.y:.1f}px",
            width=f"{w * screen_w / spec.size:.1f}px", height=f"{h * screen_h / spec.size:.1f}px",
            transform=f"scale({spec.size:g})",
        )  # fmt: skip
    behind = ""  # over the whole picture
    if spec.template == "hook_slam":
        glow = max(0.0, 0.25 - max(0.0, t - 0.2) * 1.1) if t >= 0.2 else 0
        behind = f'<div class="flash" style="opacity:{glow:.3f}"></div>'
    if kind != "chapter":
        body = f'<div class="hold">{body}</div>'
    return (
        f'<div class="g {spec.tone or "light"} {face}{" tall" if tall else ""}" style="opacity:{out:.3f}">'
        f'{behind}<div class="{name}" style="{where}">{body}</div></div>'
    )


def _graphic_states(clip: GraphicsClip, tall: bool, fps: float) -> list[tuple[float, str]]:
    """One state per frame while something moves, one for the time in between."""
    length = clip.timeline_end_s - clip.timeline_start_s
    frames = max(1, round(length * fps))
    return [(clip.timeline_start_s + n / fps, _graphic(clip, n / fps, tall)) for n in range(frames)]


# --- drawing ------------------------------------------------------------------

# A thin dark line around every letter. It is measured: a softer or thinner one alone disappears
# on a white coat or desk.
_OUTLINE = ",".join(
    f"{0.086 * math.cos(math.tau * n / 16):.3f}em {0.086 * math.sin(math.tau * n / 16):.3f}em 0 #20252e"
    for n in range(16)
)

_CSS = """
*{box-sizing:border-box;margin:0}html,body{background:transparent;overflow:hidden}
.cell{position:absolute;overflow:hidden}
.ur{font-family:nastaliq;direction:rtl}.en{font-family:latin;direction:ltr}
.w{display:inline-block}.fit{text-wrap:balance;text-align:center}
.cap{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
 font-weight:700;color:#fff}
.cap .fit{max-width:86%;padding:0 20px}
.cap.en .fit{font-size:58px;line-height:1.32}.cap.ur .fit{font-size:62px;line-height:2.05}
.cap.en.tall .fit{font-size:74px}.cap.ur.tall .fit{font-size:76px}
.cap .w{padding:0 .16em;border-radius:.2em;text-shadow:OUTLINE,0 0 .14em #1c2028,0 .03em .3em #1c2028b0}
.cap.ur .w{line-height:1.8}.pop_word .w,.calm_plate .w{padding:0 .05em}
.box_word .on{background:RED;text-shadow:none}
.pop_word .on{color:YELLOW}
.calm_plate{font-weight:400}.calm_plate .fit{background:#0b0d12c4;border-radius:.35em;padding:.12em .5em}
.calm_plate .w{text-shadow:none}
.g{position:absolute;inset:0;color:#fff;font-weight:700}
.g .in{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;
 justify-content:center}
.g.tall .in{padding:0 5%}
.g .in.placed{right:auto;bottom:auto;padding:0;transform-origin:0 0}
.hold{position:relative;width:100%;flex:none;display:flex;flex-direction:column;align-items:center}
.placed .list{max-width:100%}.placed .fit.big,.placed .label{width:100%}
.light{--card:#fff8ecf4;--ink:#2b3038;--mark:#0c6f73;--edge:#2b303859;--glow:#1c202866}
.dark{--card:#33405af4;--ink:#fff;--mark:YELLOW;--edge:#ffffffa6;--glow:#1c202859}
.card,.row,.chapter{background:var(--card);color:var(--ink);border-radius:36px;
 box-shadow:0 0 0 3px var(--edge),0 8px 40px var(--glow)}
.card{padding:22px 64px 34px;max-width:100%;display:flex;flex-direction:column;align-items:center}
.ur .card{padding:26px 72px 44px}
.g .fit{width:100%}
.big{font-size:150px}.tall .big{font-size:158px;}
.en .big{line-height:1.12;letter-spacing:-.02em}.ur .big{line-height:1.85}
.a{color:var(--mark)}
.flash{position:absolute;inset:0;background:#fff}
.line{height:10px;border-radius:5px;background:var(--mark);margin-top:22px;align-self:center}
.num{font-family:latin;font-size:300px;line-height:1;color:var(--mark);letter-spacing:-.03em}.tall .num{font-size:270px}
.en .label{font-size:72px;line-height:1.25;margin-top:20px}.ur .label{font-size:74px;line-height:2}
.list{display:flex;flex-direction:column;align-items:flex-start;gap:22px;max-width:90%}
.list .fit{text-align:start;width:auto;white-space:nowrap}
.row.head{font-size:64px;color:var(--mark)}
.row{padding:16px 44px}
.item{font-size:84px;line-height:1.25}.tall .item{font-size:72px}.ur .item{line-height:2}.ur .row{padding:14px 44px 16px}
.chapter{position:absolute;bottom:0;inset-inline-start:0;display:flex;align-items:stretch;
 border-start-start-radius:0;border-end-start-radius:0;max-width:99%}
.chapter b{color:var(--mark);font:700 62px/1 latin;padding-inline-start:38px;display:flex;align-items:center}
.chapter .fit{width:auto;font-size:58px;padding:0 38px;white-space:nowrap}
.en .chapter .fit{line-height:1.9}.ur .chapter .fit{line-height:2.2;padding-top:12px}
"""

# Shrink until the text has its allowed number of lines and no word is too wide.
_FIT_JS = """
for(const e of document.querySelectorAll('.fit')){const n=+e.dataset.lines;
 let s=parseFloat(getComputedStyle(e).fontSize);const ok=()=>{
  const w=[...e.querySelectorAll('.w')];
  return new Set(w.map(x=>x.offsetTop)).size<=n&&e.scrollWidth<=e.clientWidth+1
   &&w.every(x=>x.offsetWidth<=e.clientWidth)
   &&(!e.closest('.cap')||e.offsetHeight<=e.closest('.cell').clientHeight-30)
   &&(!e.closest('.hold')||(e.closest('.row,.card')||e).offsetWidth<=e.closest('.hold').clientWidth)};
 while(s>24&&!ok()){s-=2;e.style.fontSize=s+'px'}}
// A balanced text leaves room at its sides: the card goes close around the words.
for(const c of document.querySelectorAll('.card')){let most=0;for(const e of c.querySelectorAll('.fit')){
  const w=[...e.querySelectorAll('.w')];if(!w.length)continue;
  most=Math.max(most,Math.max(...w.map(x=>x.offsetLeft+x.offsetWidth))-Math.min(...w.map(x=>x.offsetLeft)))}
 for(const e of c.querySelectorAll('.fit'))if(most)e.style.width=Math.ceil(most+2)+'px'}
for(const e of document.querySelectorAll('.hold')){
 const k=e.parentElement.clientHeight/e.offsetHeight;if(k<1)e.style.transform=`scale(${k})`}
"""


def _run_browser(command: list[str], sheet: Path) -> bool:
    """True once the picture is complete. The browser sometimes stays open after that."""

    def complete() -> bool:
        try:
            return sheet.read_bytes()[-8:-4] == b"IEND"
        except OSError:  # not there yet, or Windows locks it while the browser writes
            return False

    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + BROWSER_TIMEOUT_S
    while process.poll() is None and not complete() and time.monotonic() < deadline:
        time.sleep(0.05)
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    return complete()


def _draw_sheet(
    browser: Path, cells: Sequence[str], box: _Box, scale: float, fonts: Path, work: Path, name: str
) -> Path:
    """One browser start draws many states onto one sheet."""
    faces = "".join(
        f"@font-face{{font-family:{family};src:url('{(fonts / file).resolve().as_uri()}');"
        f"font-weight:{weight}}}"
        for family, (file, weight) in _FONTS.items()
    )
    columns = min(len(cells), _fits(box.w, scale))
    rows = math.ceil(len(cells) / columns)
    body = "".join(
        f'<div class="cell" style="left:{n % columns * box.w}px;top:{n // columns * box.h}px;'
        f'width:{box.w}px;height:{box.h}px">{cell}</div>'
        for n, cell in enumerate(cells)
    )
    css = _CSS.replace("RED", RED).replace("YELLOW", YELLOW).replace("OUTLINE", _OUTLINE)
    page = work / f"{name}.html"
    page.write_text(
        f"<!doctype html><meta charset=utf-8><style>{faces}{css}</style>{body}<script>"
        "Promise.all(['nastaliq','latin'].flatMap(f=>[400,700].map(w=>"
        f"document.fonts.load(w+' 40px '+f)))).then(()=>{{{_FIT_JS}}})</script>",
        encoding="utf-8",
    )
    sheet = work / f"{name}.png"
    command = [
        str(browser), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
        "--disable-extensions", "--disable-background-networking", "--disable-sync",
        "--host-resolver-rules=MAP * ~NOTFOUND", "--allow-file-access-from-files",
        f"--force-device-scale-factor={scale:g}", "--default-background-color=00000000",
        "--virtual-time-budget=8000", f"--window-size={box.w * columns},{box.h * rows}",
        f"--screenshot={sheet}",
    ]  # fmt: skip
    for attempt in range(2):
        profile = work / f"profile_{name}_{attempt}"
        if _run_browser([*command, f"--user-data-dir={profile}", page.as_uri()], sheet):
            break
    else:
        raise GraphicsError(f"The browser drew no text picture in {BROWSER_TIMEOUT_S:g} s, twice")
    return sheet


def _cut_sheet(sheet: Path, count: int, columns: int, w: int, h: int) -> list[bytes]:
    """The pictures of one sheet as raw ARGB, without a file for each of them."""
    sheet_w = int.from_bytes(sheet.read_bytes()[16:20], "big")  # from the PNG header
    raw = sheet.with_suffix(".raw")
    run_ffmpeg(["-i", str(sheet), "-f", "rawvideo", "-pix_fmt", "argb", str(raw)], timeout_s=120)
    pixels = memoryview(raw.read_bytes())
    raw.unlink()
    pictures = []
    for n in range(count):
        corner = (n // columns * h * sheet_w + n % columns * w) * 4
        rows = range(corner, corner + h * sheet_w * 4, sheet_w * 4)
        pictures.append(b"".join(pixels[at : at + w * 4] for at in rows))
    return pictures


def _fits(side: int, scale: float) -> int:
    """How many pictures fit next to each other on one sheet."""
    return max(1, int(MAX_SHEET_PX // (side * max(1.0, scale))))


def _scaled(value: int, scale: float) -> int:
    return math.floor(value * scale + 1e-6)


def _film(
    states: list[tuple[float, str]], end_s: float, box: _Box, scale: float, fps: float,
    browser: Path, fonts: Path, work: Path, name: str,
) -> TextLayer:  # fmt: skip
    """Draw every different state once and hold it until the next one."""
    first = round(states[0][0] * fps)
    last = max(first + 1, round(end_s * fps))
    at_frame: dict[int, str] = {}
    for time_s, cell in states:
        at_frame[min(last - 1, max(first, round(time_s * fps)))] = cell
    different = list(dict.fromkeys(at_frame.values()))
    per_sheet = _fits(box.w, scale) * _fits(box.h, scale)
    parts = [different[n : n + per_sheet] for n in range(0, len(different), per_sheet)]

    w, h = _scaled(box.w, scale), _scaled(box.h, scale)

    def draw(number: int) -> Path:
        return _draw_sheet(browser, parts[number], box, scale, fonts, work, f"{name}_{number}")

    def cut(number: int) -> list[bytes]:
        columns = min(len(parts[number]), _fits(box.w, scale))
        return _cut_sheet(sheets[number].result(), len(parts[number]), columns, w, h)

    order = sorted(at_frame)
    last_use = {at_frame[frame]: frame for frame in order}

    def frames() -> Iterator[bytes]:
        """Every picture as long as it is seen; the next sheet is read ahead, no more."""
        ready: dict[str, bytes] = {}
        opened = 0
        coming = reader.submit(cut, 0)
        for frame, following in zip(order, [*order[1:], last], strict=True):
            cell = at_frame[frame]
            while cell not in ready:
                ready.update(zip(parts[opened], coming.result(), strict=True))
                opened += 1
                if opened < len(parts):
                    coming = reader.submit(cut, opened)
            for _ in range(following - frame):
                yield ready[cell]
            if last_use[cell] == frame:
                del ready[cell]

    film = work / f"{name}.mov"
    # Saving one large picture keeps one processor core busy, so a few run side by side,
    # and the film is written while the later sheets are still being drawn.
    painters, reader = ThreadPoolExecutor(SHEETS_AT_ONCE), ThreadPoolExecutor(1)
    try:
        sheets = [painters.submit(draw, number) for number in range(len(parts))]
        encode_raw_frames(
            frames(),
            ["-f", "rawvideo", "-pix_fmt", "argb", "-video_size", f"{w}x{h}", "-framerate", f"{fps:g}",
             "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", str(film)],
            timeout_s=growing_limit_s((last - first) / fps, FILM_LIMIT_PER_S, 900.0),
        )  # fmt: skip
    finally:
        painters.shutdown(cancel_futures=True)
        reader.shutdown(cancel_futures=True)
    return TextLayer(film, _scaled(box.x, scale), _scaled(box.y, scale), first / fps, last / fps)


def draw_text_layers(
    timeline: Timeline, *, width: int, height: int, fonts: Path, work: Path
) -> list[TextLayer]:
    """Draw all browser-made text of a timeline for one output size, lowest first."""
    if not needs_browser(timeline):
        return []
    for file, _ in _FONTS.values():
        if not (fonts / file).is_file():
            raise GraphicsError(f"Bundled font is missing: {file}")
    browser = find_browser()
    tall = height > width
    scale = width / (1080 if tall else 1920)
    layers: list[TextLayer] = []
    # The browser may hold its profile a moment longer than its picture on Windows.
    with tempfile.TemporaryDirectory(
        prefix="text_", dir=work, ignore_cleanup_errors=True
    ) as folder:
        scratch = Path(folder)
        for n, graphic in enumerate(timeline.graphics_clips):
            if graphic.spec is None or graphic.spec.moment is not None:
                continue  # `vp.media.paint` paints the scenes
            box = _text_box(graphic.spec, tall)
            if graphic.spec.template == "chapter":
                box = _Box(0, 304, 1080, 160) if tall else _Box(0, 96, 1200, 160)
                if _face(graphic.spec.language) == "ur" and not tall:
                    box = _Box(720, 96, 1200, 160)
                if graphic.spec.place:
                    top = round(graphic.spec.place[1] * (1920 if tall else 1080))
                    box = _Box(box.x, top, box.w, box.h)
            layers.append(
                _film(
                    _graphic_states(graphic, tall, timeline.fps), graphic.timeline_end_s, box,
                    scale, timeline.fps, browser, fonts, scratch, f"graphic{n}",
                )
            )  # fmt: skip
        captions = [c for c in timeline.caption_clips if c.animation in CAPTION_TEMPLATES]
        if captions:
            # Tall videos: above the buttons and title of the phone app.
            box = _Box(0, 1160, 1080, 520) if tall else _Box(0, 720, 1920, 320)
            states: list[tuple[float, str]] = []
            for clip, following in zip(captions, [*captions[1:], None], strict=True):
                states += _caption_states(clip, tall)
                if following is None or following.timeline_start_s > clip.timeline_end_s + 0.02:
                    states.append((clip.timeline_end_s, ""))
            states = _without_doubles(states, timeline)
            layers.append(
                _film(
                    states, captions[-1].timeline_end_s, box, scale, timeline.fps, browser,
                    fonts, scratch, "captions",
                )
            )  # fmt: skip
        kept = []
        for n, layer in enumerate(layers):
            target = work / f"text_layer_{n}.mov"
            shutil.move(str(layer.path), target)
            kept.append(TextLayer(target, layer.x, layer.y, layer.start_s, layer.end_s))
    return kept
