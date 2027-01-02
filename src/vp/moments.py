"""Drawn scenes: the AI editor names them, this file decides whether they may stand in the film.

The rule for facts: every word on the screen is spoken in the film, in the same order and at the
same moment. Numbers, years, places on the map and the count of chapters are worked out here from
those words, never taken from the editor's answer. What cannot be checked is left out.
"""

# ruff: noqa: RUF001, SIM905
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any

from vp.domain.timeline import Moment
from vp.places import spot_of
from vp.recipes import tokens
from vp.writing_marks import without_marks

Span = tuple[float, float]

ASK = """
Before each sentence stands its number, as in [s3]. The numbers are not spoken.
Also choose drawn scenes for these sentences: "scenes": [{"s": 3, "kind": "...",
"words": ["..."], "moods": [], "marked": "", "reason": "..."}], in the order of the film.
Each scene must make its sentence clearer or stronger. Use them sparingly: many sentences stay with
their plain picture, and two scenes of one kind never follow each other. Prefer a strong scene for
the first sentence and for the last one.
words: copied exactly as they stand in the sentence or the one right after it, in the same order.
Never other words, never a translation, never a number that is not spoken.
kinds:
"message" the sentence quotes what somebody writes or says to a person: 1 to 3 pieces of the quote,
each at most 8 words. marked: the words in it that give it away. For a later answer to the same
message: "again": true, and words is only the one strong word that is stamped on it.
"stamp" one verdict or warning of 1 to 3 words, may be preceded by a short call ("stop").
"big_words" 1 to 3 short pieces of at most 4 words that stand against each other, or one question.
moods: for each piece "good", "bad" or "plain".
"chapter" the film goes through 3 to 9 ways, steps or reasons: one scene where each of them begins,
words: its name in 1 to 3 words. All of them or none.
"preview" a quick look ahead at the chapters, in the sentence before the first one. No words.
"route" places in the world: 1 to 3 names of cities or countries.
"count" a number that matters: first piece the number with what is counted, then up to 2 more
pieces of things that are also needed. Also "ten times": the picture is then shown ten times.
"player" something is a video or is watched online. words: the two possible answers or results if
the sentence names them (moods good and bad), else none.
"writing" somebody writes something: first piece what is written, then up to 3 results.
"circle" one thing in the picture deserves a closer look. No words.
"share" a part is taken away or belongs to somebody: 1 to 3 words.
"pages" time passes: the words that say how much.
"notice" something arrives: an order, a payment, an answer. 2 to 4 words.
"swing" an energetic sentence with several pictures. No words.
reason: at most 12 words, why this scene helps exactly this sentence.
Also "brands": [{"s": 3, "word": "...", "company": "YouTube", "about": "video platform"}]: each time
a sentence is about a company, platform or product, so that its real logo can be shown. word: its
name exactly as spoken there. company: its usual English name. about: what it is, in a few words.
Not when it is only named in passing. And "warn": [2, 19]: the numbers of all sentences that speak
of fraud, crime, danger or of something wrong, so that no logo stands there."""

# A logo: from just before the name on, long enough to be recognised, never like an advertisement.
LOGO_BEFORE_S, LOGO_S, LOGO_LEAST_S, LOGO_AFTER_SENTENCE_S = 0.15, 2.4, 1.1, 1.5
LOGO_GONE_S = 0.3  # before a sentence about fraud begins
LOGO_AGAIN_S = 6.0  # not the same one again within this time
# Words of fraud and harm. The editor marks such sentences too; either one is enough.
_HARM = frozenset(
    """scam scams scammer scammers fraud fraudster fraudsters swindler swindlers cheat cheated cheating
    fake stolen steal thief thieves crime criminal criminals illegal trap blackmail hack hacked
    hacker hackers phishing danger dangerous victim victims
    فراڈ فراڈیا فراڈیے فراڈیوں دھوکہ دھوکا دھوکے دھوکہ باز جعلی جعلساز ٹھگ چور چوری جرم مجرم
    غیرقانونی بلیک میل ہیک ہیکر خطرہ خطرناک نقصان لوٹ لوٹتے""".split()
)

# For each kind: seconds before its first word and after its last one, shortest and longest.
_TIMES = {
    "message": (0.15, 1.3, 2.6, 7.0), "stamp": (0.1, 1.0, 1.4, 3.5),
    "big_words": (0.15, 0.8, 1.5, 5.0), "chapter": (0.2, 1.0, 1.6, 3.2),
    "route": (0.3, 1.5, 3.0, 6.5), "count": (0.4, 1.0, 2.2, 6.0),
    "player": (0.6, 0.9, 2.4, 5.0), "writing": (0.35, 0.9, 2.4, 6.0),
    "circle": (0.1, 1.2, 1.8, 2.6), "share": (0.6, 0.9, 1.4, 3.0),
    "pages": (0.1, 1.2, 1.7, 3.0), "notice": (0.05, 1.3, 1.5, 3.0),
}  # fmt: skip
_PIECES = {
    "message": (1, 3, 9), "stamp": (1, 2, 3), "big_words": (1, 3, 4), "chapter": (1, 1, 4),
    "route": (1, 3, 3), "count": (1, 3, 5), "player": (0, 2, 3), "writing": (1, 4, 6),
    "circle": (0, 0, 0), "share": (1, 1, 3), "pages": (1, 1, 3), "notice": (1, 1, 5),
    "preview": (0, 0, 0), "swing": (0, 0, 0),
}  # fmt: skip
# These lie on the picture; the others fill the screen.
ON_PICTURE = frozenset({"stamp", "circle", "pages", "notice", "swing", "logo"})
OPENERS = frozenset(
    {"message", "big_words", "count", "route", "beside"}
)  # may take the opening text's place
# Of these only the words are shown when the speaking person is on the screen: on the other half.
WORDS_BESIDE = frozenset({"big_words", "stamp", "chapter", "share", "pages", "notice"})
SIDE = frozenset({"message", "writing"})  # they stand on one half anyway
ALONE_S, BESIDE_LEAST_S, LAST_WORD_S = 0.9, 1.8, 0.8
TOUCHES_S = 0.6
OPENING_S = 3.2
OPENED_S = 0.8  # a scene that comes later would leave the first second without anything
# Left out first when there is too much of it.
_LEAST_NEEDED = ("notice", "circle", "pages", "share", "writing", "player", "count", "route",
                 "big_words", "stamp", "message")  # fmt: skip
MOST_OF_THE_FILM = 0.66  # of a short film; the rest belongs to the pictures alone
MOST_OF_A_LONG_FILM = 0.35  # from five minutes on, where it would become tiring
SHORT_FILM_S, LONG_FILM_S = 90.0, 300.0
MOST_OF_A_KIND_PER_MIN = 2
SHEET_S, SWING_S, LOOK_S = 1.6, 0.36, 0.3
LEAST_OF_ITS_TIME = 0.7  # a scene between two others may be this much shorter than usual
GAP_S = 0.8  # a picture that is seen for less between two scenes only flickers
CUT_S = 0.4
WORDS_SHOWN = 0.5  # of the words that are spoken meanwhile: then the captions would say it twice

# A sentence with one of these says less than a piece of it would: a denial, a doubt
# or condition, a source, a limit. Word lists are never complete, so numbers and
# statements stay off the screen until the fact check marks every sentence.
GUARD = frozenset(
    """not no never none nor without cannot false wrong untrue deny denies denied reject rejected
    refute refuted hoax rumour rumor may might could would should if unless whether perhaps possibly
    probably likely unlikely alleged allegedly suspected expected planned claim claims claimed say
    says said according report reports reported reportedly sources about around almost nearly
    roughly over under least most than up until only
    نہیں نہ بغیر غلط جھوٹ جھوٹی افواہ افواہیں تردید مسترد شاید ممکن ممکنہ مبینہ امکان خدشہ خدشات اگر
    سکتا سکتی سکتے گا گی گے چاہیے متوقع مطابق دعویٰ دعوی بقول ذرائع اطلاعات تک تقریباً تقریبا قریب
    زائد زیادہ کم تجاوز صرف""".split()
)
TAKES_BACK = frozenset(
    "false wrong untrue hoax rumour rumor denied غلط جھوٹ جھوٹی افواہ تردید".split()
)
# These limit the whole sentence, the others only the words between two commas.
_SOURCES = frozenset(
    """alleged allegedly suspected claim claims claimed say says said according report reports
    reported reportedly sources hoax rumour rumor perhaps possibly probably
    افواہ افواہیں مبینہ مطابق دعویٰ دعوی بقول ذرائع اطلاعات شاید ممکنہ""".split()
)
_NAMES_ONLY = frozenset({"chapter", "route", "player"})  # the other kinds state something
_MONEY = frozenset(
    """money earn earning earnings income salary paid pay cash profit rupees dollars
    پیسے پیسہ پیسوں کمانے کمائی کماتے آمدنی تنخواہ روپے منافع ڈالر""".split()
)
_TIMES_WORDS = frozenset("times time بار دفعہ مرتبہ".split())
_PERCENT = frozenset("percent فیصد".split())
_UNITS = {
    w: n
    for n, w in enumerate(
        """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
        fifteen sixteen seventeen eighteen nineteen twenty""".split()
    )
}
_UNITS |= {
    w: n
    for n, w in enumerate(
        "صفر ایک دو تین چار پانچ چھ سات آٹھ نو دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس بیس".split()
    )
}
_UNITS |= {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80}
_UNITS |= {"ninety": 90, "پچیس": 25, "تیس": 30, "پینتیس": 35, "چالیس": 40, "پینتالیس": 45}
_UNITS |= {"پچاس": 50, "ساٹھ": 60, "ستر": 70, "پچھتر": 75, "اسی": 80, "نوے": 90}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 10**6, "billion": 10**9}
_SCALES |= {"سو": 100, "ہزار": 1000, "لاکھ": 10**5, "کروڑ": 10**7, "ارب": 10**9, "ملین": 10**6}
_ENDS = re.compile(r"[.!?؟۔][\"'”’»)]*$")
_EDGES = "،۔,.:;!؛…\"'“”«»()"


@dataclass(frozen=True)
class Said:
    """One spoken sentence, with the moments of its words."""

    words: tuple[str, ...]
    starts: tuple[float, ...]
    ends: tuple[float, ...]

    @property
    def text(self) -> str:
        return " ".join(self.words)


@dataclass(frozen=True)
class _Piece:
    text: str
    first: int  # of all words of the film
    last: int


@dataclass
class _Wish:
    """One scene on its way into the film."""

    number: int  # of the sentence
    kind: str
    begins: float
    ends: float
    fields: dict[str, Any]
    said_s: tuple[float, ...]  # when each line is spoken, in seconds of the film
    reason: str
    beside: bool = False  # it shares the screen with the speaking person


def spoken_sentences(words: Sequence[dict[str, Any]]) -> list[Said]:
    """What the voice says, sentence by sentence, as the captions have it."""
    found: list[Said] = []
    now: list[tuple[str, float, float]] = []
    for word in words:
        text = without_marks(str(word.get("word", ""))).strip()
        if text:
            now.append((text, float(word["start_s"]), float(word["end_s"])))
        if now and (_ENDS.search(text) or len(now) >= 40):
            found.append(Said(*(tuple(c) for c in zip(*now, strict=True))))
            now = []
    if now:
        found.append(Said(*(tuple(c) for c in zip(*now, strict=True))))
    return found


def number_in(words: Sequence[str]) -> tuple[float, int, int] | None:
    """The one number in these words and where it stands: 1,000, "two hundred", "دس"."""
    found: list[tuple[float, int, int]] = []
    at = 0
    while at < len(words):
        bare = words[at].strip(_EDGES + "%؟?$").replace(",", "")
        if re.fullmatch(r"\d+(\.\d+)?", bare):
            value, end = float(bare), at
            while (
                end + 1 < len(words) and (next_ := words[end + 1].strip(_EDGES).lower()) in _SCALES
            ):
                value, end = value * _SCALES[next_], end + 1
            found.append((value, at, end))
            at = end + 1
            continue
        total, part, end = 0.0, 0.0, at
        while end < len(words):
            word = words[end].strip(_EDGES).lower()
            if word in _UNITS:
                part += _UNITS[word]
            elif word in _SCALES and _SCALES[word] == 100:
                part = (part or 1) * 100
            elif word in _SCALES:
                total, part = total + (part or 1) * _SCALES[word], 0.0
            else:
                break
            end += 1
        if end > at:
            found.append((total + part, at, end - 1))
        at = max(end, at + 1)
    return found[0] if len(found) == 1 else None


def _year(sentences: Sequence[Said]) -> int | None:
    years = {
        int(bare)
        for s in sentences
        for w in s.words
        if re.fullmatch(r"(1[5-9]|20)\d\d", bare := w.strip(_EDGES))
    }
    return years.pop() if len(years) == 1 else None


def _find(piece: str, words: Sequence[str], after: int, until: int) -> _Piece | None:
    """These words where the voice says them, one after the other and complete."""
    wanted = tokens(piece)
    spoken = [(t, n) for n in range(after, until) for t in tokens(words[n])]
    for at in range(len(spoken) - len(wanted) + 1):
        if wanted and [t for t, _ in spoken[at : at + len(wanted)]] == wanted:
            first, last = spoken[at][1], spoken[at + len(wanted) - 1][1]
            whole = [t for n in range(first, last + 1) for t in tokens(words[n])]
            if whole != wanted:
                continue  # it begins or ends in the middle of a word
            return _Piece(" ".join(words[first : last + 1]).strip(_EDGES + " "), first, last)
    return None


def _bent(pieces: Sequence[_Piece], sentences: Sequence[Said], n: int) -> str:
    """The word that limits or denies these pieces and is not shown with them."""
    shown = {t for p in pieces for t in tokens(p.text)}
    first = sum(len(s.words) for s in sentences[:n])
    for sentence in sentences[n : n + 2]:
        words, last = sentence.words, first + len(sentence.words) - 1
        here = [p for p in pieces if first <= p.first <= last]
        limits = _SOURCES & set(tokens(sentence.text)) if here else set()
        for piece in here:
            a, b = piece.first - first, min(piece.last - first, len(words) - 1)
            while a > 0 and not re.search(r"[،,.!?؟۔;:]$", words[a - 1]):
                a -= 1
            while b < len(words) - 1 and not re.search(r"[،,.!?؟۔;:]$", words[b]):
                b += 1
            limits |= GUARD & set(tokens(" ".join(words[a : b + 1])))
        if limits - shown:
            return ", ".join(sorted(limits - shown))
        first = last + 1
    after = sentences[n + 1 : n + 2]
    if after and not any(p.first >= first - len(after[0].words) for p in pieces):
        return ", ".join(sorted(TAKES_BACK & set(tokens(after[0].text))))
    return ""


def _read(
    row: dict[str, Any], sentences: Sequence[Said], starts: Sequence[int], earlier: list[_Wish]
) -> _Wish | str:
    """A checked scene, or why it is left out."""
    n, kind = row.get("s"), str(row.get("kind") or "")
    if type(n) is not int or not 1 <= n <= len(sentences):
        return f"sentence {n!r} does not exist"
    if kind not in _PIECES:
        return f"{kind!r} is not on the menu"
    words = [w for s in sentences for w in s.words]
    begins = [t for s in sentences for t in s.starts]
    ends = [t for s in sentences for t in s.ends]
    first = starts[n - 1]
    last = (starts[n + 1] if n + 1 < len(starts) else len(words)) - 1
    wanted = [str(w) for w in row.get("words") or [] if str(w).strip()]
    least, most, longest = _PIECES[kind]
    again = kind == "message" and row.get("again") is True
    if again:
        least, most = 1, 1
    if most == 0:
        wanted = []
    if not least <= len(wanted) <= most:
        return f"it needs {least} to {most} pieces of the sentence"
    pieces: list[_Piece] = []
    for text in wanted:
        after = pieces[-1].last + 1 if pieces else first
        piece = _find(text, words, after, last + 1)
        if piece is None:
            return f"{text!r} is not spoken there"
        if len(piece.text.split()) > longest:
            return f"{text!r} is too long"
        pieces.append(piece)
    if pieces and pieces[0].first >= starts[n - 1] + len(sentences[n - 1].words):
        n += 1  # miscounted by one: the words decide
    # A word that the editor marks as the bad side is shown crossed out, not as a statement.
    moods = [str(m) for m in row.get("moods") or []]
    crossed = kind == "big_words" and len(moods) == len(pieces)
    states = [p for k, p in enumerate(pieces) if not (crossed and moods[k] == "bad")]
    if kind not in _NAMES_ONLY and (bend := _bent(states, sentences, n - 1)):
        return f"its words alone would say something else ({bend})"
    lines = [p.text for p in pieces]
    said = [begins[p.first] for p in pieces]
    fields: dict[str, Any] = {}
    if kind in ("big_words", "player"):
        good = len(moods) == len(lines) and set(moods) <= {"good", "bad", "plain"}
        fields["moods"] = tuple(moods) if good else ("plain",) * len(lines)
    here = sentences[n - 1]
    if kind == "big_words":
        fields["look"] = "question" if re.search(r"[?؟]$", lines[0]) and len(lines) == 1 else ""
        clause = {t for w in words[first : last + 1] for t in tokens(w)}
        fields["value"] = 1.0 if clause & _MONEY else None
    elif kind == "message":
        marked = tokens(str(row.get("marked") or ""))
        known = {t for line in lines for t in tokens(line)}
        if marked and set(marked) <= known:
            fields["marked"] = tuple(marked)
        if again:
            before = [w for w in earlier if w.kind == "message" and not w.fields.get("look")]
            if not before:
                return "there is no message before it"
            old = before[-1]
            kept = list(old.fields["lines"])[-2:]
            fields = {"marked": old.fields.get("marked", ()), "look": lines[0], "again": True}
            lines, said = [*kept, lines[0]], [here.starts[0]] * len(kept) + said
    elif kind == "route":
        spots = [spot_of(line) for line in lines]
        if None in spots:
            return f"{lines[spots.index(None)]!r} is not on the map"
        fields["spots"] = tuple(spots)
        year = _year(sentences[n - 1 : n])
        fields["value"] = float(year) if year else None
    elif kind == "count":
        bare = lines[0].split()
        number = number_in(bare)
        if number is None:
            return "its first piece has no single number"
        value, a, b = number
        said[0] = begins[pieces[0].first + a]
        rest = bare[b + 1 :] or bare[:a]
        fields["value"] = value
        sign = "%" in bare[b]
        if rest and _TIMES_WORDS & set(tokens(rest[0])) and value.is_integer() and 2 <= value <= 12:
            fields["look"] = "times"
        elif sign or (rest and rest[0].strip(_EDGES).lower() in _PERCENT):
            fields["look"], rest = "percent", rest if sign else rest[1:] or bare[:a]
        if not rest:
            return "nobody would know what is counted"
        lines[0] = lines[0] if fields.get("look") == "times" else " ".join(rest).strip(_EDGES + " ")
    elif kind == "share":
        number = number_in(here.words)
        percent = "%" in here.text or _PERCENT & set(tokens(here.text))
        fields["value"] = number[0] if number and percent and 0 < number[0] < 100 else None
    before_s, after_s, shortest, longest_s = _TIMES.get(kind, (0.0, 0.0, 0.0, 99.0))
    a_s = said[0] if said else here.starts[0]
    b_s = ends[pieces[-1].last] if pieces else here.ends[-1]
    if kind in ("route", "player") or again or not pieces:
        a_s = min(a_s, max(here.starts[0], a_s - 1.6))
    if kind == "message" and fields.get("marked") and not again:
        after_s += 1.0
    begin = max(0.0, a_s - before_s)
    end = min(begin + longest_s, max(begin + shortest, b_s + after_s))
    fields["lines"] = tuple(lines)
    reason = " ".join(str(row.get("reason") or "").split())[:120]
    return _Wish(n, kind, begin, end, fields, tuple(said), reason)


def _with_chapters(
    wishes: list[_Wish], sentences: Sequence[Said], notes: list[str], asked: int
) -> list[_Wish]:
    """The chapters get their numbers and two looks in turn; fewer than three are none.

    `asked`: how many the editor named. If one of them was not usable, the numbers would lie."""
    chapters = [w for w in wishes if w.kind == "chapter"]
    each = len({w.number for w in chapters}) == len(chapters) == asked
    if not each or not 3 <= len(chapters) <= 9:
        if chapters:
            notes.append("no chapters: a film needs 3 to 9, all usable, each in its own sentence")
        return [w for w in wishes if w.kind not in ("chapter", "preview")]
    for n, wish in enumerate(chapters):
        paper = n % 2 == 0
        here = sentences[wish.number - 1]
        begin = (
            max(here.starts[0] - 0.15, 0.0)
            if wish.said_s[0] - here.starts[0] < 1.5
            else wish.begins
        )
        wish.begins = begin
        wish.ends = begin + SHEET_S if paper else min(begin + 3.2, max(begin + 2.4, here.ends[-1]))
        wish.ends = max(wish.ends, wish.said_s[0] + 1.0)
        wish.fields |= {
            "value": float(n + 1), "of": len(chapters), "look": "paper" if paper else "window"
        }  # fmt: skip
    looks = [w for w in wishes if w.kind == "preview"]
    for wish in looks:
        first = chapters[0].begins
        wish.begins, wish.ends = first - LOOK_S * len(chapters), first
        wish.fields["pictures_at_s"] = tuple(round(c.ends + 0.4, 3) for c in chapters)
        if wish is not looks[0] or wish.begins < OPENING_S or wish.number >= chapters[0].number:
            notes.append("no preview: there was no room before the first chapter")
            wishes = [w for w in wishes if w is not wish]
    return wishes


def _swings(wish: _Wish, sentence: Said, cuts: Sequence[Span]) -> list[_Wish]:
    """One swing at each change of the picture while this sentence is spoken."""
    found = []
    for n, (a, b) in enumerate(cuts):
        middle = (a + b) / 2
        if sentence.starts[0] + 0.2 < middle < sentence.ends[-1] - 0.1:
            look = "back" if n % 2 else ""
            edge = max(SWING_S, b - a + 0.06) / 2
            at = (round(a - 0.05, 3), round(b + 0.05, 3))
            fields = {"lines": (), "look": look, "pictures_at_s": at}
            found.append(_Wish(wish.number, "swing", middle - edge, middle + edge, fields, (),
                               wish.reason))  # fmt: skip
    return found


def _most(total_s: float) -> float:
    """The seconds of a film that may belong to drawn scenes."""
    long = min(1.0, max(0.0, (total_s - SHORT_FILM_S) / (LONG_FILM_S - SHORT_FILM_S)))
    return total_s * (MOST_OF_THE_FILM + (MOST_OF_A_LONG_FILM - MOST_OF_THE_FILM) * long)


def _with_the_person(wish: _Wish, persons: Sequence[Span]) -> _Wish:
    """A scene for a sentence that the speaking person says on the screen: beside them, or as it
    was when it does not fit there, and then it is left out."""
    first, last = (wish.said_s[0], wish.said_s[-1]) if wish.said_s else (wish.begins, wish.ends)
    for a, b in persons:  # one that only touches their shot begins after it, or ends before it
        if b - TOUCHES_S <= wish.begins < b <= first + 0.05:
            wish = replace(wish, begins=b)
        elif last + TOUCHES_S <= a < wish.ends <= a + TOUCHES_S:
            wish = replace(wish, ends=a)
    over = [(a, b) for a, b in persons if wish.begins < b - 0.1 and wish.ends > a + 0.1]
    if len(over) != 1 or not wish.said_s or wish.kind not in WORDS_BESIDE | SIDE:
        return wish
    a, b = over[0]
    if first < a - 0.05 or last > b - LAST_WORD_S:
        return wish
    if wish.kind in SIDE:
        begins, ends = max(a, wish.begins), min(b, wish.ends)
        ends = b if b - ends < ALONE_S else ends  # the person would be back for a blink only
        if ends - begins < LEAST_OF_ITS_TIME * _TIMES[wish.kind][2]:
            return wish
        return replace(wish, begins=begins, ends=ends, beside=True)
    begins = first - 0.35 if first - 0.35 - a >= ALONE_S else a
    if b - begins < BESIDE_LEAST_S:
        return wish
    fields = {k: v for k, v in wish.fields.items() if k in ("lines", "moods")}
    if wish.kind == "chapter":
        fields["value"] = wish.fields["value"]
    return replace(wish, kind="beside", begins=begins, ends=b, fields=fields, beside=True)


def _fitted(
    wishes: list[_Wish], total_s: float, blocked: Sequence[Span], cuts: Sequence[Span],
    notes: list[str], persons: Sequence[Span] = (),
) -> list[_Wish]:  # fmt: skip
    """No two at once, no flicker between them, none over the speaking person, not too many."""
    wishes = [_with_the_person(wish, persons) for wish in wishes]

    def leave(wish: _Wish, why: str) -> None:
        notes.append(f"sentence {wish.number}: no {wish.kind}, {why}")

    kept: list[_Wish] = []
    counted: dict[str, int] = {}
    most = max(2, round(total_s / 60 * MOST_OF_A_KIND_PER_MIN))
    for wish in sorted(wishes, key=lambda w: (w.begins, w.kind)):
        wish.ends = min(wish.ends, total_s)
        shortest = _TIMES.get(wish.kind, (0, 0, 0.2, 0))[2]
        chapter = wish.kind in ("chapter", "preview")
        opens = wish.kind in OPENERS and wish.begins < OPENED_S
        if wish.begins < OPENING_S and not opens:
            leave(wish, "the first seconds belong to the opening text")
            continue
        if any(wish.begins < b and wish.ends > a for a, b in blocked) or (
            not wish.beside and any(wish.begins < b and wish.ends > a for a, b in persons)
        ):
            leave(wish, "the speaking person or a list stands there")
            continue
        if kept and wish.begins < kept[-1].ends and "beside" in (wish.kind, kept[-1].kind):
            leave(wish, f"a {kept[-1].kind} stands there")
            continue
        if not chapter and wish.kind != "swing":
            if counted.get(wish.kind, 0) >= most:
                leave(wish, "there are enough of them")
                continue
            if kept and kept[-1].kind == wish.kind and wish.kind != "message":
                leave(wish, "the one before is of the same kind")
                continue
        if kept and wish.begins < kept[-1].ends:
            other = kept[-1]
            # The one before may end early, this one may begin late: both only as far as their
            # words are seen when they are spoken, and both long enough to be understood.
            least = LEAST_OF_ITS_TIME * _TIMES.get(other.kind, (0, 0, 0.3, 0))[2]
            heard = max(other.said_s, default=other.begins) + 0.6
            change = max(wish.begins, heard, other.begins + least)
            if other.kind in ("chapter", "preview"):
                change = other.ends
            change = min(change, other.ends)
            late = wish.said_s[-1] if wish.fields.get("again") else min(wish.said_s, default=change)
            if (
                late >= change - 0.1
                and wish.ends - change >= LEAST_OF_ITS_TIME * shortest
                and (wish.kind != "preview" or change == wish.begins)
            ):
                other.ends = wish.begins = change
            elif other.kind == "swing" or (chapter and other.kind not in ("chapter", "preview")):
                leave(other, f"a {wish.kind} stands there")
                kept.pop()
                counted[other.kind] = counted.get(other.kind, 1) - 1
                if kept and wish.begins < kept[-1].ends:
                    leave(wish, "another scene stands there")
                    continue
            else:
                leave(wish, f"a {other.kind} stands there")
                continue
        kept.append(wish)
        counted[wish.kind] = counted.get(wish.kind, 0) + 1
    while sum(
        (w.ends - w.begins) * (0.5 if w.kind in ON_PICTURE else 1) for w in kept
    ) > _most(total_s):  # fmt: skip
        # Leave one out where they stand closest, so that no part of the film stays plain too long.
        around = [
            (max(0.0, b.begins - a.ends) + max(0.0, c.begins - b.ends), b)
            for a, b, c in zip(kept, kept[1:], kept[2:], strict=False)
            if b.kind in _LEAST_NEEDED
        ]
        if not around:
            break
        _, extra = min(around, key=lambda x: x[0] + 0.5 * _LEAST_NEEDED.index(x[1].kind))
        leave(extra, "the plain pictures need their time")
        kept.remove(extra)
    # A scene begins and ends where the picture changes anyway, or right beside the next scene.
    for n, wish in enumerate(kept):
        if wish.kind in ("swing", "preview", "beside"):
            continue
        floor = kept[n - 1].ends if n else 0.0
        near = [b for a, b in cuts if wish.begins - CUT_S <= (a + b) / 2 <= wish.begins]
        if near and min(near) >= floor and wish.kind not in ON_PICTURE:
            wish.begins = min(wish.begins, min(near))
    for n, wish in enumerate(kept):
        if wish.kind in ("swing", "preview", "beside"):
            continue
        ceiling = kept[n + 1].begins if n + 1 < len(kept) else total_s
        after = [a for a, b in cuts if wish.ends <= (a + b) / 2 <= wish.ends + CUT_S]
        if wish.kind not in ON_PICTURE:
            if ceiling - wish.ends < GAP_S and (n + 1 == len(kept) or kept[n + 1].kind != "swing"):
                wish.ends = ceiling
            elif after and wish.kind != "chapter":
                wish.ends = min(ceiling, max(after) + 0.05)
    return kept


def _moment(wish: _Wish, sentences: Sequence[Said]) -> dict[str, Any]:
    """The scene as the edit plan holds it; the words are counted against the captions."""
    spoken = [
        t
        for s in sentences
        for w, a, b in zip(s.words, s.starts, s.ends, strict=True)
        if a < wish.ends - 0.1 and b > wish.begins + 0.1
        for t in tokens(w)
    ]
    shown = {t for line in wish.fields["lines"] for t in tokens(line)}
    both = sum(t in shown for t in spoken)
    hides = bool(spoken) and wish.kind not in ON_PICTURE and both / len(spoken) >= WORDS_SHOWN
    fields = {k: v for k, v in wish.fields.items() if v not in (None, "", ()) and k != "again"}
    times = [round(max(0.0, t - wish.begins), 3) for t in wish.said_s]
    length = wish.ends - wish.begins
    if wish.kind == "route" and times and length - times[-1] >= 2.3:
        fields["pictures_at_s"] = (round(times[-1] + 1.3, 3),)  # then the picture, as a photo
    made = Moment.model_validate(
        {"kind": wish.kind, **fields, "times_s": times, "hides_captions": hides}
    )
    return made.model_dump(mode="json", exclude_defaults=True)


def _with_logos(
    wishes: list[_Wish], brands: Any, warn: Any, sentences: Sequence[Said], total_s: float,
    blocked: Sequence[Span], notes: list[str],
) -> list[_Wish]:  # fmt: skip
    """The sign of each named company while its name is spoken: on its own over the picture, or as
    a part of the scene that fills the screen just then. Never beside a word of fraud or harm."""
    marked = {n for n in warn if type(n) is int} if isinstance(warn, list) else set()
    harm = [
        (s.starts[0] - LOGO_GONE_S, s.ends[-1])
        for n, s in enumerate(sentences, 1)
        if n in marked or _HARM & set(tokens(s.text))
    ]
    kept = list(wishes)
    last_seen: dict[str, float] = {}

    def leave(name: str, number: Any, why: str) -> None:
        notes.append(f"sentence {number}: no logo of {name!r}, {why}")

    rows = [r for r in brands if isinstance(r, dict)] if isinstance(brands, list) else []
    for row in sorted(rows, key=lambda r: r["s"] if type(r.get("s")) is int else 0):
        n, word = row.get("s"), str(row.get("word") or "").strip()
        if type(n) is not int or not 1 <= n <= len(sentences) or not word:
            leave(word, n, "it is not clear where it is named")
            continue
        here = sentences[n - 1]
        piece = _find(word, here.words, 0, len(here.words))
        if piece is None or len(piece.text) > 40:
            leave(word, n, "it is not spoken there")
            continue
        company = " ".join(str(row.get("company") or "").split())[:60]
        said, key = here.starts[piece.first], (company or piece.text).lower()
        begin = max(0.0, said - LOGO_BEFORE_S)
        end = min(total_s, begin + LOGO_S, here.ends[-1] + LOGO_AFTER_SENTENCE_S)
        if begin - last_seen.get(key, -99.0) < LOGO_AGAIN_S:
            continue
        for a, b in harm:
            if begin < b and end > a:
                end = min(end, a)
        brand = {
            "name": piece.text, "company": company,
            "about": " ".join(str(row.get("about") or "").split())[:120],
        }  # fmt: skip
        # A scene that fills the screen takes the logo in.
        full = [
            w
            for w in kept
            if w.kind not in ON_PICTURE and w.kind not in ("preview", "logo", "beside")
        ]
        over = [w for w in full if w.begins <= said < w.ends - 0.5]
        if over and "logo" not in over[0].fields:
            scene = over[0]
            clear = min([scene.ends, *(a for a, b in harm if b > said)])
            if clear - begin < LOGO_LEAST_S:
                leave(piece.text, n, "the film speaks of fraud or harm there")
                continue
            at = 0.0 if scene.kind == "chapter" else round(max(0.0, begin - scene.begins), 3)
            scene.fields["logo"] = {**brand, "at_s": at, "until_s": round(clear - scene.begins, 3)}
            last_seen[key] = said
            continue
        for wish in [w for w in kept if w.begins < end and w.ends > begin]:
            if wish.kind in ("swing", "circle", "pages", "notice"):
                kept.remove(wish)
                notes.append(f"sentence {wish.number}: no {wish.kind}, a logo stands there")
            elif wish.begins > said:
                end = min(end, wish.begins)
            else:
                begin = max(begin, wish.ends)
        begin = max(begin, 0.0 if kept and kept[0].begins < OPENED_S else OPENING_S)
        if end - begin < LOGO_LEAST_S:
            harmful = any(said < b and begin + LOGO_LEAST_S > a for a, b in harm)
            leave(piece.text, n, "the film speaks of fraud or harm there" if harmful else "no time")
            continue
        if any(begin < b and end > a for a, b in blocked):
            leave(piece.text, n, "the speaking person or a list stands there")
            continue
        kept.append(_Wish(n, "logo", begin, end, {"lines": (), "logo": brand}, (), "it is named"))
        last_seen[key] = said
    return sorted(kept, key=lambda w: w.begins)


def add_scenes(
    plan: list[dict[str, Any]], answer: Any, params: dict[str, Any],
    person: Callable[[dict[str, Any]], bool], brands: Any = None, warn: Any = None,
) -> tuple[list[dict[str, Any]], list[str]]:  # fmt: skip
    """Put the checked scenes into the edit plan. Returns what was taken and what was not."""
    notes: list[str] = []
    rows = answer if isinstance(answer, list) else []
    sentences = spoken_sentences(params.get("word_timings", []))
    if not (rows or brands) or not sentences:
        return [], notes
    total_s = float(params["total_duration_s"])
    starts = [0]
    for sentence in sentences[:-1]:
        starts.append(starts[-1] + len(sentence.words))
    wishes: list[_Wish] = []
    for row in sorted(
        (r for r in rows if isinstance(r, dict)),
        key=lambda r: r["s"] if type(r.get("s")) is int else 0,
    ):
        wish = _read(row, sentences, starts, wishes)
        if isinstance(wish, str):
            notes.append(f"sentence {row.get('s')}: no {row.get('kind')}, {wish}")
        else:
            wishes.append(wish)
    spans = [
        (float(r["timeline_start_s"]), float(r["timeline_start_s"]) + float(r["target_duration_s"]))
        for r in plan
    ]
    # Where one picture becomes the next: a cut, or the whole time of a soft change.
    windows = [bool(r.get("window")) for r in plan]
    cuts = [
        (b[0], max(b[0], a[1]))
        for (a, in_a), (b, in_b) in pairwise(list(zip(spans, windows, strict=True)))
        if not in_a and not in_b
    ]
    persons = [s for s, r in zip(spans, plan, strict=True) if person(r)]
    blocked: list[Span] = []
    for span, r in zip(spans, plan, strict=True):
        for g in r.get("graphics") or []:
            at = span[0] + float(g.get("at_s", 0.0))
            blocked.append((at - 0.2, at + float(g.get("hold_s", 2.6)) + 0.2))
    asked = sum(isinstance(r, dict) and r.get("kind") == "chapter" for r in rows)
    wishes = _with_chapters(wishes, sentences, notes, asked)
    for wish in [w for w in wishes if w.kind == "swing"]:
        wishes.remove(wish)
        found = _swings(wish, sentences[wish.number - 1], cuts)
        wishes += found
        if not found:
            notes.append(f"sentence {wish.number}: no swing, its picture does not change")
    taken = []
    fitted = _fitted(wishes, total_s, blocked, cuts, notes, persons)
    blocked += persons
    for wish in _with_logos(fitted, brands, warn, sentences, total_s, blocked, notes):
        moment = _moment(wish, sentences)
        row = [r for r in plan if float(r["timeline_start_s"]) <= wish.begins + 1e-6][-1]
        row["graphics"] = [
            *(row.get("graphics") or []),
            {
                "template": "moment", "moment": moment,
                "at_s": round(wish.begins - float(row["timeline_start_s"]), 3),
                "hold_s": round(wish.ends - wish.begins, 3),
            },
        ]  # fmt: skip
        logo = {"logo": wish.fields["logo"]["name"]} if "logo" in wish.fields else {}
        taken.append(
            {
                **logo,
                "sentence": wish.number, "kind": wish.kind, "from_s": round(wish.begins, 2),
                "to_s": round(wish.ends, 2), "words": list(wish.fields["lines"]),
                "reason": wish.reason,
            }
        )  # fmt: skip
    return taken, notes


def with_numbers(texts: Sequence[str], params: dict[str, Any]) -> tuple[list[str], str]:
    """These texts with the number of each spoken sentence before it, as in "[s3] And then". From a
    sentence on that is not found there, the rest comes back as a numbered list."""
    sentences = spoken_sentences(params.get("word_timings", []))
    marked: list[str] = []
    n = 0
    for text in texts:
        words, found = text.split(), list[str]()
        for at, word in enumerate(words):
            if n < len(sentences):
                own = sentences[n].words
                if tokens(" ".join(words[at : at + len(own)])) == tokens(" ".join(own)):
                    n += 1
                    found.append(f"[s{n}]")
            found.append(word)
        marked.append(" ".join(found))
    return marked, "\n".join(f"[s{k}] {s.text}" for k, s in enumerate(sentences[n:], n + 1))
