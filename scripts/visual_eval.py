"""Test A: does the picture checker agree with a person?

    uv run python scripts/visual_eval.py frames --videos <folder> --work <folder>
    uv run python scripts/visual_eval.py labels <file with the text pasted by the owner>
    uv run python scripts/visual_eval.py plan  --work <folder>
    uv run python scripts/visual_eval.py run   --work <folder> --run-id <id>      (PAID)
    uv run python scripts/visual_eval.py score --work <folder>

`frames`, `labels`, `plan` and `score` are free and offline. `run` is the only paid step. It
needs the owner's 35 labels, a run approval file, the shared spend record and
VP_NETWORK_POLICY=allow_listed; it refuses when the worst case is above --max-cents. Every
reply is kept in the work folder, so a stopped run continues without paying twice.
The work folder holds media and replies: keep it outside the repository.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vp.providers.http import run_approval
from vp.visuals import judge
from vp.visuals.frames import shot_frames
from vp.visuals.judge import Item, Judgement, Line, Picture, Verdict
from vp.visuals.vision_model import MODELS, VisionModel, ask

DATA = Path(__file__).resolve().parents[1] / "tests" / "visual_eval"
OWNER_LABELS = DATA / "owner_labels.json"
BATCH = 8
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


def batches(found: Sequence[Case], size: int = BATCH) -> list[list[Case]]:
    """Mixed groups in a fixed order. One picture is never twice in a group."""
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


def _steps(found: Sequence[Case], pictures: dict[str, Picture]) -> Any:
    shown = list(pictures.values())
    describe = [shown[i : i + BATCH] for i in range(0, len(shown), BATCH)]
    items = [[Item(c.id, pictures[c.picture], c.line) for c in group] for group in batches(found)]
    return describe, items


def worst_cents(model: VisionModel, found: Sequence[Case], pictures: dict[str, Picture]) -> int:
    """The most one round can cost. Descriptions are taken as long as they may get."""
    describe, items = _steps(found, pictures)
    filler = {p: {"things": "x" * 500} for p in pictures}
    return sum(model.reserve_minor(judge.describe_request(g)) for g in describe) + sum(
        model.reserve_minor(judge.judge_request(g, filler)) for g in items
    )


def rounds(models: Sequence[str], repeat: Sequence[str]) -> list[tuple[str, int]]:
    return [(m, 1) for m in models] + [(m, 2) for m in repeat]


def _kept(path: Path, send: Any) -> str:
    if path.exists():
        return str(json.loads(path.read_text(encoding="utf-8"))["reply"])
    sent = path.with_suffix(".sent")
    if sent.exists():
        raise SystemExit(
            f"{sent} was sent before and its answer was never saved. It may have cost money and "
            "is not sent again. Tell the coordinator."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    sent.write_text("sent\n", encoding="utf-8")
    reply = send()
    kept = {"reply": reply.text, "input": reply.input_tokens, "output": reply.output_tokens}
    path.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    sent.unlink()
    return str(reply.text)


def run_round(
    model: VisionModel, number: int, found: Sequence[Case], pictures: dict[str, Picture],
    work: Path, *, run_id: str, transport: Any = None,
) -> dict[str, Judgement]:  # fmt: skip
    folder = work / "replies" / f"{model.name}_{number}"
    describe, items = _steps(found, pictures)

    def send(parts: list[judge.Part], name: str) -> str:
        return _kept(
            folder / f"{name}.json",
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
    (folder / "result.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return result


# --- score ----------------------------------------------------------------------------------


def real_dollars(folder: Path, model: VisionModel) -> float:
    """What the replies really cost at list price. The spend record counts the worst case."""
    kept = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in folder.glob("*.json")
        if p.name != "result.json"
    ]
    used_in, used_out = (sum(int(k[name]) for k in kept) for name in ("input", "output"))
    return round((used_in * model.input_usd + used_out * model.output_usd) / 1e6, 4)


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


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("frames", "plan", "run", "score"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--work", type=Path, required=True)
        if name == "frames":
            cmd.add_argument("--videos", type=Path, required=True)
        if name in ("plan", "run"):
            cmd.add_argument("--models", nargs="+", choices=sorted(MODELS), default=sorted(MODELS))
            cmd.add_argument("--repeat", nargs="*", choices=sorted(MODELS), default=[])
            cmd.add_argument("--max-cents", type=int, default=100)
        if name == "run":
            cmd.add_argument("--run-id", required=True)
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
    if args.command == "score":
        right = truth(found, owner_answers())
        for path in sorted((args.work / "replies").glob("*/result.json")):
            rows = json.loads(path.read_text(encoding="utf-8"))
            result = score(found, right, {k: v["verdict"] for k, v in rows.items()})
            result["real_dollars"] = real_dollars(
                path.parent, MODELS[path.parent.name.rpartition("_")[0]]
            )
            print(path.parent.name, json.dumps(result, ensure_ascii=False, indent=1))
        return

    pictures = load_pictures(args.work, found)
    todo = rounds(args.models, args.repeat)
    total = 0
    for name, number in todo:
        cents = worst_cents(MODELS[name], found, pictures)
        total += cents
        print(f"{name}, round {number}: at most {cents} cents")
    print(f"{len(found)} items, {len(pictures)} pictures, together at most {total} cents")
    if total > args.max_cents:
        sys.exit(f"refused: the worst case is above {args.max_cents} cents")
    if args.command == "plan":
        return
    if any(v == "open" for v in truth(found, owner_answers()).values()):
        sys.exit("refused: the owner's 35 labels are not there yet")
    if run_approval(args.run_id) is None:
        sys.exit(f"refused: no valid run approval for {args.run_id}")
    for name, number in todo:
        run_round(MODELS[name], number, found, pictures, args.work, run_id=args.run_id)
        print(f"{name}, round {number}: done")


if __name__ == "__main__":
    main()
