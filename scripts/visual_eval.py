"""Test A: does the picture checker agree with a person, and which model is good enough?

    uv run python scripts/visual_eval.py frames --videos <folder> --work <folder>
    uv run python scripts/visual_eval.py labels <file with the text pasted by the owner>
    uv run python scripts/visual_eval.py plan   --work <folder>
    uv run python scripts/visual_eval.py trial  --work <folder> --run-id <id>      (PAID)
    uv run python scripts/visual_eval.py run    --work <folder> --run-id <id>      (PAID)
    uv run python scripts/visual_eval.py report --work <folder>

Everything but `trial` and `run` is free and offline. The rule for choosing is in
tests/visual_eval/RULE.md and was written before the first paid call. Both paid commands need the
owner's 35 labels, a run approval file, the shared spend record, OPENROUTER_API_KEY and
VP_NETWORK_POLICY=allow_listed, and refuse when the worst case is above --max-cents. Every reply
is kept in the work folder, so a stopped run continues without paying twice. The work folder
holds media and replies: keep it outside the repository.

`trial` sends one small call to each model, with a picture that is not in the test, and stops at
the first one that fails. It never repeats a call by itself: `--again <model>` does it once, after
a repair. `run` starts only when every model's trial has worked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vp.failures import PipelineFailure
from vp.media.ffmpeg import run_ffmpeg
from vp.providers.http import run_approval
from vp.visuals import judge
from vp.visuals.frames import shot_frames
from vp.visuals.judge import Item, Judgement, Line, Picture, Verdict
from vp.visuals.vision_model import (
    CREDIT_FEE,
    MODELS,
    THINKING,
    MaybePaid,
    Refused,
    Reply,
    VisionModel,
    ask,
    cents,
)

DATA = Path(__file__).resolve().parents[1] / "tests" / "visual_eval"
OWNER_LABELS = DATA / "owner_labels.json"
RULE = DATA / "RULE.md"
PAIR = ("gpt-6-luna", "claude-haiku-5.5")
ROUNDS = (1, 2)
SHOTS_A_MINUTE = 17
BATCH = 8
TRIAL_COLOURS = ("red", "green", "blue")
FPS = 30
MIN_BAD_REJECTED = 0.95
MAX_GOOD_REJECTED = 0.15


@dataclass(frozen=True)
class Case:
    id: str
    picture: str
    line: Line
    lead: str  # the lead's label: yes or no
    kind: str  # real, card, near, far, good
    known_bad: bool = False
    lang: str = "en"


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((DATA / name).read_text(encoding="utf-8"))
    return data


def _line(shot: dict[str, Any], topic: str) -> Line:
    return Line(shot["words"], shot.get("before", ""), shot.get("after", ""), topic)


def cases() -> list[Case]:
    found = [
        Case(s["id"], s["id"], _line(s, v["title"]), s["lead"], "real", s.get("known_bad", False))
        for v in _load("real_shots.json")["videos"]
        for s in v["shots"]
    ]
    extra = _load("extra_pairs.json")
    cards = extra["cards"]
    found += [
        Case(s["id"], s["id"], _line(s, cards["topic"]), s["expect"], "card", True)
        for s in cards["shots"]
    ]
    found += [
        Case(
            p["id"],
            p["picture"],
            Line(p["words"]),
            p["expect"],
            p["kind"],
            lang=p.get("lang", "en"),
        )
        for p in extra["pairs"]
    ]
    return found


def truth(found: Sequence[Case], owner: dict[str, str]) -> dict[str, str]:
    """The owner decides the real shots. The rest was written to be beyond doubt."""
    return {c.id: owner.get(c.id, "open") if c.kind == "real" else c.lead for c in found}


def batches(found: Sequence[Case], number: int = 1, size: int = BATCH) -> list[list[Case]]:
    """Mixed groups in a fixed order. One picture is never twice in a group.

    In round 2 the order is another one, and no two cases meet again.
    """
    if number == 1:
        return _first_groups(found, size)
    first = _first_groups(found, size)
    for seed in range(1000):
        dice = random.Random(number * 1000 + seed)
        mixed = [dice.sample(group, len(group)) for group in first]
        dice.shuffle(mixed)
        groups: list[list[Case]] = [[] for _ in mixed]
        for g, group in enumerate(mixed):
            for place, case in enumerate(group):
                groups[(g + place) % len(groups)].append(case)
        if all(len({c.picture for c in g}) == len(g) <= size for g in groups):
            for group in groups:
                dice.shuffle(group)
            return groups
    raise ValueError("no second grouping found")


def _first_groups(found: Sequence[Case], size: int) -> list[list[Case]]:
    rest = list(found)
    random.Random(7).shuffle(rest)
    count = -(-len(rest) // size)
    groups: list[list[Case]] = [[] for _ in range(count)]
    for case in rest:
        open_groups = [
            g for g in groups if len(g) < size and all(c.picture != case.picture for c in g)
        ]
        if not open_groups:
            raise ValueError(f"no group left for {case.id}")
        min(open_groups, key=len).append(case)
    return groups


def picture_groups(ids: Sequence[str], number: int = 1, size: int = BATCH) -> list[list[str]]:
    """The groups for the description step, again others in round 2."""
    shown = sorted(ids)
    if number == 1:
        return [shown[i : i + size] for i in range(0, len(shown), size)]
    count = -(-len(shown) // size)
    groups = [shown[i::count] for i in range(count)]
    for group in groups:
        random.Random(number).shuffle(group)
    return groups


# --- owner labels ---------------------------------------------------------------------------


def read_owner_text(text: str) -> dict[str, dict[str, str]]:
    """The text that the label page copies. Every real shot must be there once."""
    wanted = {c.id for c in cases() if c.kind == "real"}
    found: dict[str, dict[str, str]] = {}
    for raw in text.splitlines():
        match = re.fullmatch(r"\s*([A-Z]\d+)=(yes|no|unsure|open)(?:\s+#\s*(.*))?\s*", raw)
        if not match:
            continue
        shot, answer, note = match.groups()
        if shot in found:
            raise ValueError(f"{shot} appears twice")
        found[shot] = {"answer": answer} | ({"note": note} if note else {})
    missing = sorted(wanted - {k for k, v in found.items() if v["answer"] != "open"})
    if missing or set(found) - wanted:
        raise ValueError(f"no answer for: {missing}; unknown: {sorted(set(found) - wanted)}")
    return found


def owner_answers() -> dict[str, str]:
    if not OWNER_LABELS.exists():
        return {}
    data = json.loads(OWNER_LABELS.read_text(encoding="utf-8"))
    return {k: v["answer"] for k, v in data["labels"].items()}


# --- frames ---------------------------------------------------------------------------------


def cut_frames(videos: Path, work: Path) -> None:
    real = _load("real_shots.json")
    hide = tuple(real["caption_box"])
    cards = _load("extra_pairs.json")["cards"]
    jobs = [(v["file"], s) for v in real["videos"] for s in v["shots"]]
    jobs += [(cards["file"], s) for s in cards["shots"]]

    def one(job: tuple[str, dict[str, Any]]) -> None:
        file, shot = job
        margin = 6 / FPS if shot.get("fade_in") or shot.get("fade_out") else 2 / FPS
        shot_frames(
            videos / file, shot["start"] + margin, shot["end"] - margin,
            work / "frames" / shot["id"], hide=hide,  # type: ignore[arg-type]
        )  # fmt: skip

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, jobs))


def load_pictures(work: Path, found: Sequence[Case]) -> dict[str, Picture]:
    ids = sorted({c.picture for c in found})
    return {
        i: Picture(
            i, tuple((work / "frames" / i / f"frame_{n}.jpg").read_bytes() for n in range(3))
        )
        for i in ids
    }


# --- plan and run ---------------------------------------------------------------------------


def _steps(found: Sequence[Case], pictures: dict[str, Picture], number: int) -> Any:
    describe = [[pictures[i] for i in group] for group in picture_groups(list(pictures), number)]
    items = [
        [Item(c.id, pictures[c.picture], c.line) for c in group] for group in batches(found, number)
    ]
    return describe, items


def worst_cents(
    model: VisionModel, found: Sequence[Case], pictures: dict[str, Picture], number: int = 1
) -> int:
    """The most one round can cost. Descriptions are taken as long as they may get."""
    describe, items = _steps(found, pictures, number)
    filler = {p: {"things": "x" * 500} for p in pictures}
    return sum(model.reserve_minor(judge.describe_request(g)) for g in describe) + sum(
        model.reserve_minor(judge.judge_request(g, filler)) for g in items
    )


class RoundStopped(Exception):
    """This round has no complete set of answers and gets none by itself."""


class Wallet:
    """What this test has cost so far, from the work folder. Lost answers count in full."""

    def __init__(self, work: Path, limit: int):
        self.replies, self.limit = work / "replies", limit

    def spent(self) -> int:
        saved = [p for p in self.replies.glob("*/*.json") if p.name != "result.json"]
        return sum(
            int(json.loads(p.read_text(encoding="utf-8"))["booked"])
            for p in [*saved, *self.replies.glob("*/*.sent")]
        )

    def check(self, reserve: int) -> None:
        spent = self.spent()
        if spent + reserve > self.limit:
            sys.exit(f"stopped: {spent} cents are used and the next call may take {reserve}")


def _write(path: Path, row: dict[str, Any]) -> None:
    """All or nothing, so that a crash never leaves half an answer."""
    fresh = path.with_suffix(path.suffix + ".new")
    fresh.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
    fresh.replace(path)


def _kept(path: Path, reserve: int, wallet: Wallet, send: Callable[[], Reply]) -> str:
    """The saved answer, or one new call. A call that may have been paid is never sent again."""
    if path.exists():
        return str(json.loads(path.read_text(encoding="utf-8"))["reply"])
    sent = path.with_suffix(".sent")
    if sent.exists():
        raise RoundStopped(f"{path.stem} was sent before and its answer is lost; not sent again")
    wallet.check(reserve)
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(sent, {"booked": reserve, "why": "sent, no answer saved"})
    try:
        reply = send()
    except MaybePaid as exc:
        _write(sent, {"booked": exc.booked_minor, "why": str(exc)})
        raise RoundStopped(f"{path.stem}: {exc}; not sent again") from exc
    except (Refused, PipelineFailure):
        sent.unlink()  # nothing went out, or nothing was charged
        raise
    _write(
        path,
        {
            "reply": reply.text,
            "input": reply.input_tokens,
            "output": reply.output_tokens,
            "cost_usd": reply.cost_usd,
            "booked": reply.booked_minor,
            "cut_off": reply.cut_off,
        },
    )
    sent.unlink()
    return reply.text


# --- trial ----------------------------------------------------------------------------------


def trial_parts(work: Path) -> list[judge.Part]:
    """Three plain pictures and a question that is not from the test."""
    folder = work / "trial"
    folder.mkdir(parents=True, exist_ok=True)
    parts: list[judge.Part] = [
        "You see three pictures. Each is one plain colour. Name the colours in the order of the "
        "pictures, in simple English words. Answer only with JSON in this form: "
        '{"clips": [{"id": "trial", "colours": ["...", "...", "..."]}]}'
    ]
    for colour in TRIAL_COLOURS:
        path = folder / f"{colour}.jpg"
        if not path.exists():
            source = f"color=c={colour}:s=768x432"
            run_ffmpeg(["-f", "lavfi", "-i", source, "-frames:v", "1", str(path)])
        parts.append(path.read_bytes())
    return parts


def trial_attempts(work: Path, name: str) -> list[dict[str, Any]]:
    """Every trial call of this model, the last one at the end. A lost answer is a failed one."""
    rows = []
    folder = work / "replies" / "trial"
    while True:
        path = folder / f"{name}_{len(rows) + 1}.json"
        path = path if path.exists() else path.with_suffix(".sent")
        if not path.exists():
            return rows
        rows.append({"ok": False} | json.loads(path.read_text(encoding="utf-8")))


def trial_cents(work: Path) -> int:
    """What the trials have cost, and the most that the missing ones can cost."""
    parts = trial_parts(work)
    total = 0
    for name, model in MODELS.items():
        rows = trial_attempts(work, name)
        total += sum(int(r["booked"]) for r in rows)
        if not (rows and rows[-1]["ok"]):
            total += model.reserve_minor(parts)
    return total


def trial_fault(model: VisionModel, parts: list[judge.Part], reply: Reply) -> str:
    """What is wrong with the connection, or nothing."""
    if reply.cost_usd is None:
        return "no usable cost in the reply"
    if cents(reply.cost_usd) > model.reserve_minor(parts):
        return f"it cost ${reply.cost_usd}, more than our worst case"
    if reply.input_tokens > model.most_input_tokens(parts):
        return f"{reply.input_tokens} input tokens, more than our worst case"
    if reply.cut_off:
        return "the answer hit the length limit"
    shown = Picture("trial", tuple(p for p in parts if isinstance(p, bytes)))
    answer = judge.read_descriptions(reply.text, [shown]).get("trial", {}).get("colours")
    if not isinstance(answer, list) or len(answer) != len(TRIAL_COLOURS):
        return f"the answer cannot be read: {reply.text[:200]!r}"
    if not all(want in str(got).lower() for want, got in zip(TRIAL_COLOURS, answer, strict=True)):
        return f"the pictures did not arrive as sent: {answer}"
    return ""


def one_trial(
    model: VisionModel, work: Path, *, run_id: str, max_cents: int, transport: Any
) -> dict[str, Any]:
    """One call. Whatever comes back is kept, also a refusal, so that nothing repeats it."""
    parts = trial_parts(work)
    number = len(trial_attempts(work, model.name)) + 1
    path = work / "replies" / "trial" / f"{model.name}_{number}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    reserve = model.reserve_minor(parts)
    Wallet(work, max_cents).check(reserve)
    sent = path.with_suffix(".sent")
    _write(sent, {"booked": reserve, "why": "sent, no answer saved"})
    try:
        reply = ask(model, parts, run_id=run_id, purpose=f"trial:{number}", transport=transport)
    except MaybePaid as exc:
        row: dict[str, Any] = {"ok": False, "why": str(exc), "booked": exc.booked_minor}
    except Refused as exc:
        row = {"ok": False, "why": f"refused without charge: {exc}", "booked": 0}
    except PipelineFailure:
        sent.unlink()  # our own rules stopped it; nothing went out
        raise
    else:
        fault = trial_fault(model, parts, reply)
        row = {
            "ok": not fault, "why": fault, "booked": reply.booked_minor, "reply": reply.text,
            "input": reply.input_tokens, "output": reply.output_tokens, "cost_usd": reply.cost_usd,
        }  # fmt: skip
    _write(path, row)
    sent.unlink()
    return row


def run_trials(
    work: Path, *, run_id: str, max_cents: int, again: str | None = None, transport: Any = None
) -> None:
    """One call for each model that has none yet. The first failure stops the others."""
    if again:
        before = trial_attempts(work, again)
        if not before or before[-1]["ok"]:
            sys.exit(f"refused: {again} has no failed trial to repeat")
    for name, model in MODELS.items():
        rows = trial_attempts(work, name)
        if not rows or (again == name and not rows[-1]["ok"]):
            rows.append(
                one_trial(model, work, run_id=run_id, max_cents=max_cents, transport=transport)
            )
        last = rows[-1]
        if not last["ok"]:
            sys.exit(
                f"stopped: the trial of {name} FAILED: {last['why']}. The other models wait for "
                f"the coordinator. After a repair: trial --again {name}"
            )
        print(
            f"{name}: trial worked, {last['input']} tokens in, {last['output']} out, "
            f"${last['cost_usd']} reported, {last['booked']} cent(s) booked"
        )


# --- rounds ---------------------------------------------------------------------------------


def round_folder(work: Path, name: str, number: int) -> Path:
    return work / "replies" / f"{name}_{number}"


def run_round(
    model: VisionModel, number: int, found: Sequence[Case], pictures: dict[str, Picture],
    work: Path, *, run_id: str, max_cents: int = 250, transport: Any = None,
) -> dict[str, Judgement]:  # fmt: skip
    folder = round_folder(work, model.name, number)
    wallet = Wallet(work, max_cents)
    describe, items = _steps(found, pictures, number)

    def send(parts: list[judge.Part], name: str) -> str:
        return _kept(
            folder / f"{name}.json",
            model.reserve_minor(parts),
            wallet,
            lambda: ask(
                model, parts, run_id=run_id, purpose=f"{name}:{number}", transport=transport
            ),
        )

    seen: dict[str, dict[str, Any]] = {}
    for n, group in enumerate(describe):
        seen |= judge.read_descriptions(send(judge.describe_request(group), f"describe_{n}"), group)
    result: dict[str, Judgement] = {}
    for n, group in enumerate(items):
        reply = send(judge.judge_request(group, seen), f"judge_{n}")
        result |= judge.read_judgements(reply, group)
    rows = {
        k: {"verdict": v.verdict, "reason": v.reason, "answers": v.answers}
        for k, v in result.items()
    }
    _write(folder / "result.json", rows)
    return result


def fingerprint(found: Sequence[Case], pictures: dict[str, Picture]) -> str:
    """Everything that may not change once the first answer is there."""

    def text(path: Path) -> str:
        return path.read_text(encoding="utf-8").replace("\r\n", "\n")

    digest = hashlib.sha256()
    for part in (
        repr(sorted(truth(found, owner_answers()).items())),
        repr([(c.id, c.picture, c.line, c.kind, c.known_bad) for c in found]),
        repr((MIN_BAD_REJECTED, MAX_GOOD_REJECTED, PAIR, ROUNDS, THINKING)),
        # The rest of a model's entry belongs to the connection: see `connection`.
        repr([(m.name, m.maker, m.max_output_tokens) for m in MODELS.values()]),
        repr([[[c.id for c in g] for g in batches(found, n)] for n in ROUNDS]),
        text(RULE),
        text(Path(judge.__file__)),
    ):
        digest.update(part.encode("utf-8") + b"\0")
    for key in sorted(pictures):
        for frame in pictures[key].frames:
            digest.update(hashlib.sha256(frame).digest())
    return digest.hexdigest()


def connection() -> str:
    """May be repaired after the trial calls, but not once the test itself has begun."""
    return hashlib.sha256(repr(list(MODELS.values())).encode("utf-8")).hexdigest()


def freeze(work: Path, mark: str, *, start: bool, name: str = "frozen") -> None:
    """Remember the state at the first paid call, and refuse any other state afterwards."""
    path = work / f"{name}.json"
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8"))["fingerprint"] != mark:
            sys.exit(
                "refused: the questions, limits, pictures, labels, models or the rule are not the ones "
                "from the first paid call"
            )
    elif start:
        _write(path, {"fingerprint": mark})


def run_test(
    found: Sequence[Case], pictures: dict[str, Picture], work: Path,
    *, run_id: str, max_cents: int, transport: Any = None,
) -> None:  # fmt: skip
    """Round 1 for every model, then round 2 for those that passed and for the pair (RULE.md)."""
    right = truth(found, owner_answers())
    for number in ROUNDS:
        for name, model in MODELS.items():
            before = number == 1 or passed(work, found, right, name, number - 1)
            if not before and name not in PAIR:
                print(f"{name}, round {number}: not needed, round {number - 1} was not passed")
                continue
            try:
                run_round(
                    model, number, found, pictures, work,
                    run_id=run_id, max_cents=max_cents, transport=transport,
                )  # fmt: skip
            except RoundStopped as exc:
                print(f"{name}, round {number}: NOT FINISHED, {exc}")
            except Refused as exc:
                print(f"{name}, round {number}: NOT FINISHED, refused without charge: {exc}")
            else:
                print(f"{name}, round {number}: done")


# --- score ----------------------------------------------------------------------------------


def saved_calls(folder: Path) -> dict[str, dict[str, Any]]:
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(folder.glob("*.json"))
        if p.name != "result.json"
    }


def verdicts_of(work: Path, name: str, number: int) -> dict[str, str] | None:
    path = round_folder(work, name, number) / "result.json"
    if not path.exists():
        return None
    return {k: v["verdict"] for k, v in json.loads(path.read_text(encoding="utf-8")).items()}


def score(found: Sequence[Case], right: dict[str, str], verdicts: dict[str, str]) -> dict[str, Any]:
    """Compare with the person. 'unsure' shots are left out; no answer counts as rejected."""
    fits = {c.id: verdicts.get(c.id) == Verdict.FITS for c in found}
    bad = [c for c in found if right[c.id] == "no"]
    good = [c for c in found if right[c.id] == "yes"]
    if any(right[c.id] == "open" for c in found):
        raise ValueError("the owner's labels are not complete")
    passed_bad = [c.id for c in bad if fits[c.id]]
    known_passed = [c.id for c in found if c.known_bad and fits[c.id]]
    lost_good = [c.id for c in good if not fits[c.id]]
    bad_rejected = 1 - len(passed_bad) / len(bad)
    good_rejected = len(lost_good) / len(good)
    # On the list of faults, but the owner now says it fits. The strict rule stays: such a shot
    # must be rejected. Only the owner can take it off the list.
    disputed = [c.id for c in found if c.known_bad and right[c.id] == "yes"]
    unchecked = [c.id for c in found if verdicts.get(c.id, Verdict.UNCHECKED) == Verdict.UNCHECKED]
    return {
        "passes": not known_passed
        and bad_rejected >= MIN_BAD_REJECTED
        and good_rejected <= MAX_GOOD_REJECTED,
        "bad": len(bad), "good": len(good),
        "known_bad_passed": known_passed, "known_bad_disputed": disputed,
        "bad_rejected": round(bad_rejected, 3), "bad_passed": passed_bad,
        "good_rejected": round(good_rejected, 3), "good_lost": lost_good,
        "urdu_wrong": [c.id for c in bad + good if c.lang == "ur" and fits[c.id] != (right[c.id] == "yes")],
        "unchecked": unchecked,
    }  # fmt: skip


def passed(
    work: Path, found: Sequence[Case], right: dict[str, str], name: str, number: int
) -> bool:
    given = verdicts_of(work, name, number)
    return given is not None and bool(score(found, right, given)["passes"])


def both(first: dict[str, str], second: dict[str, str]) -> dict[str, str]:
    """The pair: a clip fits only if both models say so."""
    fits = str(Verdict.FITS)
    return {
        k: fits if first.get(k) == fits and second.get(k) == fits else str(Verdict.WRONG)
        for k in first.keys() | second.keys()
    }


def dollars(work: Path, name: str, number: int) -> dict[str, float]:
    """Real cost with the credit fee, and what checking a finished minute once would cost."""
    calls = saved_calls(round_folder(work, name, number))
    cost = {k: float(c["cost_usd"] or c["booked"] / 100 / CREDIT_FEE) for k, c in calls.items()}
    describe = sum(v for k, v in cost.items() if k.startswith("describe")) * CREDIT_FEE
    check = sum(v for k, v in cost.items() if k.startswith("judge")) * CREDIT_FEE
    found = cases()
    shots, shown = len(found), len({c.picture for c in found})
    return {
        "round": describe + check,
        "minute": SHOTS_A_MINUTE * (describe / shown + check / shots),
    }


def decide_winner(work: Path, found: Sequence[Case], right: dict[str, str]) -> dict[str, Any]:
    """RULE.md, points 5, 6 and 8."""
    good = [n for n in MODELS if all(passed(work, found, right, n, r) for r in ROUNDS)]
    if good:
        cost = {n: sum(dollars(work, n, r)["round"] for r in ROUNDS) for n in good}
        return {"winner": min(good, key=lambda n: cost[n]), "rounds": list(ROUNDS)}
    answered = [
        (r, a, b)
        for r in ROUNDS
        if (a := verdicts_of(work, PAIR[0], r)) and (b := verdicts_of(work, PAIR[1], r))
    ]
    results = {r: score(found, right, both(a, b)) for r, a, b in answered}
    if 1 in results and all(r["passes"] for r in results.values()):
        return {"winner": " + ".join(PAIR), "rounds": sorted(results), "pair": results}
    return {"winner": None, "rounds": sorted(results), "pair": results}


def report(work: Path, found: Sequence[Case], right: dict[str, str]) -> str:
    urdu = {c.id for c in found if c.lang == "ur"}
    lines = [
        "| Model | Round | Result | Bad clips let through | Good clips lost | Urdu mistakes "
        "| No usable answer | Real cost | One check of a finished minute |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    def row(name: str, number: int | str, s: dict[str, Any], cost: dict[str, float] | None) -> str:
        def listed(ids: list[str], total: int) -> str:
            return f"{len(ids)} of {total}" + (f" ({', '.join(ids)})" if ids else "")

        faults = f"; on the list of faults: {', '.join(s['known_bad_passed'])}"
        return (
            f"| {name} | {number} | {'passed' if s['passes'] else 'not passed'} "
            f"| {listed(s['bad_passed'], s['bad'])}{faults if s['known_bad_passed'] else ''} "
            f"| {listed(s['good_lost'], s['good'])} | {listed(s['urdu_wrong'], len(urdu))} "
            f"| {len(s['unchecked'])} "
            + (f"| ${cost['round']:.4f} | ${cost['minute']:.4f} |" if cost else "| - | - |")
        )

    changed = []
    for name in MODELS:
        given = {n: verdicts_of(work, name, n) for n in ROUNDS}
        for number, found_verdicts in given.items():
            if found_verdicts is not None:
                result = score(found, right, found_verdicts)
                alone = number == 1 or passed(work, found, right, name, number - 1)
                shown = f"{number}" if alone else f"{number} (only for the pair)"
                lines.append(row(name, shown, result, dollars(work, name, number)))
            elif round_folder(work, name, number).exists():
                lines.append(f"| {name} | {number} | **not finished** | | | | | | |")
        one, two = given[1], given[2]
        if one and two:
            fits = str(Verdict.FITS)
            differ = [k for k in one if (one[k] == fits) != (two.get(k) == fits)]
            changed.append(
                f"- {name}: {len(differ)} of {len(one)} answers changed between the rounds"
                + (f" ({', '.join(differ)})" if differ else "")
            )
    end = decide_winner(work, found, right)
    for number, result in end.get("pair", {}).items():
        lines.append(row("pair: " + " + ".join(PAIR), number, result, None))
    winner = f"**Winner by the rule: {end['winner']}**" if end["winner"] else "**No model passes.**"
    if end["winner"] and end["rounds"] == [1]:
        winner += " Weaker proof: only round 1 has answers from both."
    booked = Wallet(work, 0).spent()
    cut = sum(
        bool(c["cut_off"])
        for f in (work / "replies").glob("*_[12]")
        for c in saved_calls(f).values()
    )
    return "\n".join(
        [winner, "", *lines, "", *changed, f"- Booked in the spend record, with the trial calls: {booked} cents",
         f"- Answers that hit the length limit: {cut}"]
    )  # fmt: skip


def main(argv: Sequence[str] | None = None, *, transport: Any = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("frames", "plan", "trial", "run", "report"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--work", type=Path, required=True)
        if name == "frames":
            cmd.add_argument("--videos", type=Path, required=True)
        if name in ("plan", "trial", "run"):
            cmd.add_argument("--max-cents", type=int, default=250)
        if name in ("trial", "run"):
            cmd.add_argument("--run-id", required=True)
        if name == "trial":
            cmd.add_argument("--again", choices=list(MODELS), help="repeat one failed trial")
    labels = sub.add_parser("labels")
    labels.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    found = cases()

    if args.command == "frames":
        cut_frames(args.videos, args.work)
        print(
            f"frames for {len(load_pictures(args.work, found))} pictures in {args.work / 'frames'}"
        )
        return
    if args.command == "labels":
        answers = read_owner_text(args.file.read_text(encoding="utf-8"))
        OWNER_LABELS.write_text(
            json.dumps({"about": "The owner's own answers from the label page.", "labels": answers},
                       ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )  # fmt: skip
        print(f"{len(answers)} labels saved in {OWNER_LABELS}")
        return

    pictures = load_pictures(args.work, found)
    right = truth(found, owner_answers())
    if args.command == "report":
        freeze(args.work, fingerprint(found, pictures), start=False)
        print(report(args.work, found, right))
        return

    total = 0
    for name, model in MODELS.items():
        cost = [worst_cents(model, found, pictures, n) for n in ROUNDS]
        total += sum(cost)
        print(f"{name}: at most {cost[0]} cents in round 1 and {cost[1]} in round 2")
    print(
        f"{len(found)} items, {len(pictures)} pictures, both rounds together at most {total} cents"
    )
    trials = trial_cents(args.work)
    total += trials
    print(f"trial calls: at most {trials} cents; everything together at most {total} cents")
    if total > args.max_cents:
        sys.exit(f"refused: the worst case is above {args.max_cents} cents")
    if args.command == "plan":
        return
    if any(v == "open" for v in right.values()):
        sys.exit("refused: the owner's 35 labels are not there yet")
    if run_approval(args.run_id) is None:
        sys.exit(f"refused: no valid run approval for {args.run_id}")
    if args.command == "trial":
        freeze(args.work, fingerprint(found, pictures), start=True)
        run_trials(
            args.work,
            run_id=args.run_id, max_cents=args.max_cents, again=args.again, transport=transport,
        )  # fmt: skip
        return
    waiting = [n for n in MODELS if not (t := trial_attempts(args.work, n)) or not t[-1]["ok"]]
    if waiting:
        sys.exit(f"refused: no trial call has worked yet for {', '.join(waiting)}")
    freeze(args.work, fingerprint(found, pictures), start=True)
    freeze(args.work, connection(), start=True, name="frozen_connection")
    run_test(
        found, pictures, args.work,
        run_id=args.run_id, max_cents=args.max_cents, transport=transport,
    )  # fmt: skip
    print(report(args.work, found, right))


if __name__ == "__main__":
    main()
