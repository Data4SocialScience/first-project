"""Hear whether the voice said the script. The recogniser runs in its own program.

It only points at places a person should check by ear. It never orders a new recording,
never stops or changes a video, and its own failure is only noted: in two tests on real
recordings it named about half of the short mistakes for certain (docs/VOICE.md, part 4).

`compare` needs no model: it sets the heard words beside the words that were sent. Words
of about the same length are the same word spelled differently, so they are left out.

Whisper writes a passage that is said twice only once, and gives the time of the second
one to a word beside it. So a word with far more sound than its letters need is a place.
"""

# ruff: noqa: RUF001 - Urdu letters

from __future__ import annotations

import itertools
import json
import os
import queue
import subprocess
import tempfile
import threading
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, NamedTuple

from vp.voice.spoken import prepare

# Set to a folder, or to "off". Without it: the nearest `models/listener` folder
# above this repository. The folder is made by scripts/get_voice_listener.py.
FOLDER_VARIABLE = "VP_VOICE_LISTENER"
START_LIMIT_S = 300.0
LIMIT_PER_AUDIO_S = 10.0  # it needs 2 to 3 seconds for each second of speech

ANCHOR_LETTERS = 4  # shorter agreements between two differences are chance
SURE_LETTERS = 10  # about two words
OTHER_LENGTH = 3  # a name that is only spelled differently has about as many letters
MIN_HEARD_SHARE = 0.5
MIN_SURE = 0.5
SAME_WORD = 0.6
# Sound beyond what the letters need. Good recordings: at most 0.33 s for one word.
# Three words said twice: 0.40 s and more.
STRETCH_S = 0.4
STRETCH_SURE_S = 0.6
REPORTED_PLACES = 5

_SAME_LETTER = str.maketrans(
    {"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ە": "ہ", "ھ": "ہ", "ة": "ہ", "ۃ": "ہ", "ں": "ن"}
)
# A recogniser writes "2.8", which becomes the second word; a script may have the first.
_SAME_SPEECH = {"پوائنٹ": "اعشاریہ"}


class Heard(NamedTuple):
    word: str
    start_s: float
    end_s: float
    sure: float  # 0 to 1


class ListenerError(Exception):
    """The listener itself failed. It says nothing about the recording."""


@dataclass(frozen=True)
class Verdict:
    share: float  # of the letters that were sent and also heard
    # The surest first: what (missing, extra, twice, other, unclear), sure, written, heard,
    # start_s, end_s
    places: list[dict[str, Any]] = field(default_factory=list)


def letters_of(word: str) -> str:
    """Only what can be heard: no marks, no capitals, one form for each Urdu letter."""
    out = []
    for char in unicodedata.normalize("NFKD", _SAME_SPEECH.get(word, word).casefold()):
        if char.isdigit():
            out.append(str(unicodedata.digit(char)))
        elif char.isalnum():
            out.append(char)
    return "".join(out).translate(_SAME_LETTER)


def _spoken_form(heard: Sequence[Heard], language: str) -> list[Heard]:
    """A recogniser writes "$5"; write it out by the same rules as the script."""
    words = [one._replace(word=part) for one in heard for part in one.word.split()]
    out = []
    place = 0
    for token in prepare(" ".join(one.word for one in words), language):
        group = words[place : place + len(token.caption.split())]
        place += len(group)
        if group:
            sure = min(one.sure for one in group)
            out.append(Heard(token.spoken, group[0].start_s, group[-1].end_s, sure))
    return out


def _differences(sent: str, heard: str) -> tuple[list[tuple[int, int, int, int]], int]:
    """(from, to) in both texts for each difference, and how many letters agree."""
    blocks = SequenceMatcher(None, sent, heard, autojunk=False).get_matching_blocks()
    kept = [b for b in blocks if b.size >= min(ANCHOR_LETTERS, len(sent))]
    out = []
    i = j = 0
    for a, b, size in [*kept, (len(sent), len(heard), 0)]:
        if a > i or b > j:
            out.append((i, a, j, b))
        i, j = a + size, b + size
    return out, sum(b.size for b in kept)


def _stretched(
    said: Sequence[Heard],
    changes: Sequence[tuple[int, int, int, int]],
    pauses: Sequence[tuple[float, float]],
    audio_s: float,
) -> list[tuple[float, int]]:
    """(seconds too many, index of the heard word), the pauses in the sound taken out."""

    def sent_place(place: int, last: bool) -> int:
        """Where a letter of the heard text stands in the sent text; in a difference, its edge."""
        shift = 0
        for a, a_end, b, b_end in changes:
            if place < b or (place == b and not last):
                break
            if place < b_end or (place == b_end and last):
                return a_end if last else a
            shift = a_end - b_end
        return place + shift

    spans, letters = [], []
    place = 0
    for k, one in enumerate(said):
        end = said[k + 1].start_s if k + 1 < len(said) else audio_s
        quiet = sum(max(0.0, min(end, b) - max(one.start_s, a)) for a, b in pauses)
        spans.append(max(0.0, end - one.start_s - quiet))
        size = len(letters_of(one.word))
        sent = sent_place(place + size, True) - sent_place(place, False)
        letters.append(max(size, sent))  # words that were not recognised need time too
        place += size
    pace = sum(spans) / max(1, sum(letters))
    # One letter more: short words take longer than their letters say.
    return [
        (span - pace * (n + 1), k) for k, (span, n) in enumerate(zip(spans, letters, strict=True))
    ]


def compare(
    text: str,
    heard: Sequence[Heard],
    *,
    language: str,
    audio_s: float,
    chars_per_second: float,
    pauses: Sequence[tuple[float, float]] | None = None,
) -> Verdict:
    """`text` is what was sent to the voice, with its numbers written out.

    `pauses` are the measured quiet places (Sound.quiet), also at both ends. Without them
    nothing is said about words that are too long.
    """
    words = text.split()
    said = _spoken_form(heard, language)
    sent_at = [i for i, word in enumerate(words) for _ in letters_of(word)]
    heard_at = [i for i, one in enumerate(said) for _ in letters_of(one.word)]
    sent = "".join(map(letters_of, words))
    got = "".join(letters_of(one.word) for one in said)
    if not sent:
        return Verdict(1.0)
    places: list[dict[str, Any]] = []

    def note(what: str, sure: bool, written: str, hears: str, begin: float, end: float) -> None:
        places.append(
            {
                "what": what,
                "sure": sure,
                "written": written,
                "heard": hears,
                "start_s": round(begin, 3),
                "end_s": round(max(begin, end), 3),
            }
        )

    if not got:
        note("unclear", True, "", "", 0.0, audio_s)
        return Verdict(0.0, places)

    changes, agreed = _differences(sent, got)
    for a, a_end, b, b_end in changes:
        before = said[heard_at[b - 1]].end_s if b else 0.0
        after = said[heard_at[b_end]].start_s if b_end < len(got) else audio_s
        written = words[sent_at[a] : sent_at[a_end - 1] + 1] if a_end > a else []
        group = said[heard_at[b] : heard_at[b_end - 1] + 1] if b_end > b else []
        passage = " ".join(written)
        extra = " ".join(one.word for one in group)
        begin = group[0].start_s if group else before
        end = group[-1].end_s if group else after
        fewer = (a_end - a) - (b_end - b)
        if fewer >= SURE_LETTERS:
            # Skipped words leave no time. With time there, they were said but not recognised.
            if after - before < 0.5 * len(passage) / chars_per_second:
                note("missing", True, passage, extra, begin, end)
                continue
        elif -fewer >= SURE_LETTERS and sum(one.sure for one in group) / len(group) >= MIN_SURE:
            note("extra", True, passage, extra, begin, end)
            continue
        alike = SequenceMatcher(None, sent[a:a_end], got[b:b_end], autojunk=False).ratio()
        if alike >= SAME_WORD or max(a_end - a, b_end - b) < 2:
            continue
        if b_end == b:  # two letters gone can be "no"
            if not _written_once(words, sent_at[a], sent_at[a_end - 1], a_end - a):
                note("missing", False, passage, "", begin, end)
        elif a_end == a:
            note("extra", False, "", extra, begin, end)
        elif abs(fewer) >= OTHER_LENGTH:
            note("other", False, passage, extra, begin, end)
    for extra_s, k in _stretched(said, changes, pauses, audio_s) if pauses is not None else ():
        if extra_s >= STRETCH_S:
            end = said[k + 1].start_s if k + 1 < len(said) else audio_s
            sure = extra_s >= STRETCH_SURE_S
            note("twice", sure, said[k].word, f"{extra_s:.1f}s too much", said[k].start_s, end)
    share = agreed / len(sent)
    if share < MIN_HEARD_SHARE and len(sent) >= 4 * SURE_LETTERS:
        note("unclear", True, "", "", 0.0, audio_s)
    return Verdict(round(share, 3), surest_first(places))


def surest_first(places: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(places, key=lambda one: (not one["sure"], one["start_s"]))


def _written_once(words: Sequence[str], first: int, last: int, gone: int) -> bool:
    """The script says a word twice on purpose ("ساتھ ساتھ") and the recogniser wrote one."""
    near = words[max(0, first - 1) : last + 2]
    return any(one == two and len(letters_of(one)) == gone for one, two in itertools.pairwise(near))


_SAYS = {
    "missing": "words may be missing: “{written}”",
    "extra": "words may be too many: “{heard}”",
    "twice": "words may be said twice, near “{written}”",
    "other": "other words may be said: “{written}” sounds like “{heard}”",
    "unclear": "hardly to be understood until {end}",
}


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def for_report(timings: bytes) -> dict[str, Any] | None:
    """What the owner's report says about the voice, from the word-time file. Never raises.

    None when the file says nothing about listening, as with a client's own recording.
    """
    try:
        listened = json.loads(timings).get("listened")
        if not listened:
            return None
        if not listened["done"]:
            return {"listened": False, "why": str(listened["why"])}
        places = listened.get("places", [])
        shown = [
            f"{_clock(one['start_s'])} {'' if one['sure'] else 'less sure: '}"
            + _SAYS[one["what"]].format(**{**one, "end": _clock(one["end_s"])})
            for one in places[:REPORTED_PLACES]
        ]
        return {"listened": True, "check_by_ear": shown, "more": len(places) - len(shown)}
    except Exception:  # a note for a person must never stop a film
        return {"listened": False, "why": "its notes could not be read"}


def find() -> Listener | None:
    """The installed listener, or None."""
    chosen = os.environ.get(FOLDER_VARIABLE, "")
    if chosen.lower() == "off":
        return None
    above = Path(__file__).resolve().parents[3].parents
    for folder in [Path(chosen)] if chosen else [p / "models" / "listener" for p in above]:
        if (folder / "ready.json").is_file():
            ready = json.loads((folder / "ready.json").read_text(encoding="utf-8"))
            # -P: without it Python takes our numbers.py, beside the worker, for its own.
            worker = str(Path(__file__).with_name("listen_worker.py"))
            return Listener([str(folder / ready["python"]), "-P", worker], folder / ready["model"])
    return None


class Listener:
    """Starts with the first recording and keeps its model until `close`."""

    def __init__(self, command: list[str], model: Path) -> None:
        self._command = [*command, str(model)]
        self._process: subprocess.Popen[str] | None = None
        self._lines: queue.Queue[str] = queue.Queue()

    def _start(self) -> subprocess.Popen[str]:
        # No keys for a program that needs none, and no network for the model library.
        safe = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG"}
        env = {k: v for k, v in os.environ.items() if k.upper() in safe}
        env |= {"PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
        try:
            process = subprocess.Popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                env=env,
            )
        except OSError as exc:
            raise ListenerError(f"it could not be started: {exc}") from exc
        stream, lines = process.stdout, self._lines
        assert stream is not None

        def read() -> None:
            for line in stream:
                lines.put(line)
            lines.put("")

        threading.Thread(target=read, daemon=True).start()
        return process

    def hear(self, audio: bytes, language: str, audio_s: float) -> list[Heard]:
        if self._process is None:
            self._process = self._start()
        assert self._process.stdin is not None
        with tempfile.TemporaryDirectory(prefix="vp-listen-") as folder:
            path = Path(folder) / "part.wav"
            path.write_bytes(audio)
            try:
                self._process.stdin.write(
                    json.dumps({"path": str(path), "language": language}) + "\n"
                )
                self._process.stdin.flush()
                line = self._lines.get(timeout=START_LIMIT_S + LIMIT_PER_AUDIO_S * audio_s)
            except queue.Empty:
                self.close()
                raise ListenerError("it took too long") from None
            except OSError as exc:
                self.close()
                raise ListenerError("it stopped") from exc
        if not line:
            self.close()
            raise ListenerError("it stopped without an answer")
        try:
            answer = json.loads(line)
            if "error" in answer:
                raise ListenerError(str(answer["error"]))
            return [Heard(str(w), float(s), float(e), float(p)) for w, s, e, p in answer["words"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise ListenerError("its answer could not be read") from exc

    def close(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process.wait()
            self._process = None
            self._lines = queue.Queue()
