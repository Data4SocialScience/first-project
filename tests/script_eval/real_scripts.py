"""Write real scripts about real topics, old way and new way, from the same saved pages.

    uv run python -m tests.script_eval.real_scripts                                 # free: the plan
    uv run python -m tests.script_eval.real_scripts --paid --run-id ID --out DIR    # paid
    ... --spoken-urdu    # only Urdu: today's way against the new way, on three topics
    ... --count FILE...  # free: how much a saved script looks like speech

The paid run needs the owner's approval file ID and the shared spend record. It stops itself
before a step that could pass --limit-cents. `scripts.md` shows the scripts without saying who
wrote them; `key.json` says it. Nothing here approves spending.
"""

from __future__ import annotations

import argparse
import json
import os
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from tests.script_eval.fact_check_eval import (
    MUST_CATCH_ALL,
    Outcome,
    _MemoryContext,
    load,
    score,
)

from vp.contracts.capabilities import (
    BriefNormalizationRequest,
    EvidenceReviewRequest,
    ResearchRequest,
    ScriptWritingRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.profiles.targets import load_targets_document, resolve_targets
from vp.providers.ollama import (
    OllamaCloudEvidenceReview,
    OllamaCloudResearch,
    OllamaCloudScript,
    chars_per_second_for,
    spoken_char_budget,
)
from vp.script_styles import load_script_style_guide
from vp.scripting.adapters import (
    OPENROUTER_CHECKER,
    CountedModel,
    ScriptStage,
    ScriptStageEvidence,
    ScriptStagePlan,
)
from vp.scripting.check import check_items
from vp.scripting.models import FactCard
from vp.scripting.spoken import spoken_counts
from vp.source_gate import extract_source_claims, spoken_pieces, write_char_budget

ROOT = Path(__file__).resolve().parents[2]
LUNA, SOL = "openai/gpt-6-luna", "openai/gpt-6.2-sol"
CHECKERS = (OPENROUTER_CHECKER, "google/gemini-3.5-flash-lite")
TOLERANCE = 0.15
IDS = {"tenant_id": "tenant_default", "job_id": "script_eval"}
# The topic the owner chose for the test videos (28 December), in both languages.
TOPICS: dict[str, dict[str, Any]] = {
    "ai_ur": {
        "topic": "معاشرے پر مصنوعی ذہانت کے اثرات",
        "topic_en": "The impact of AI on society",
        "language": "ur",
        "script_style": "explainer",
        "audience_region": "Pakistan",
        "time_sensitive": False,
        "target_duration_s": 60,
    },
    "ai_en": {
        "topic": "The impact of AI on society",
        "language": "en",
        "script_style": "explainer",
        "audience_region": "",
        "time_sensitive": False,
        "target_duration_s": 60,
    },
}

# Does the new way sound more spoken? One language, one writing model, so only the way differs.
SPOKEN_TOPICS: dict[str, dict[str, Any]] = {
    "ai_ur": TOPICS["ai_ur"],
    "solar_ur": {
        **TOPICS["ai_ur"],
        "topic": "سولر پینل بجلی کیسے بناتے ہیں",
        "topic_en": "How solar panels make electricity",
    },
    "flood_ur": {
        **TOPICS["ai_ur"],
        "topic": "تیز بارش میں شہر کیوں ڈوب جاتے ہیں",
        "topic_en": "Why cities flood in heavy rain",
    },
}
SPOKEN_WRITERS = ("new_luna", "old_luna")


def rate(language: str) -> float:
    """Characters a second, from the same settings as a real video."""
    doc = load_targets_document(ROOT / "config" / "targets.yaml")
    return chars_per_second_for(resolve_targets(doc, fmt="long_form"), language)


def _saved(ctx: _MemoryContext, data: Any) -> Any:
    return ctx.write_artifact(json.dumps(data, ensure_ascii=False).encode("utf-8"))


def _read(ctx: _MemoryContext, result: dict[str, Any]) -> dict[str, Any]:
    return dict(json.loads(ctx.read_bytes(result["artifacts"][0].artifact_id)))


def _refused(result: dict[str, Any]) -> list[str]:
    bad = ("unsupported", "conflicting")
    return [f"{e.statement} | {e.note}" for e in result["claim_map"] if e.status.value in bad]


def material(ctx: _MemoryContext, brief: dict[str, Any]) -> dict[str, Any]:
    """One plan and one set of pages, so every writer works from the same facts."""
    os.environ["VP_M1_MODEL"] = LUNA
    brief_ref = _saved(ctx, brief)
    params = {
        "request": brief["topic"],
        "chars_per_second": rate(brief["language"]),
        "time_sensitive": brief["time_sensitive"],
    }
    planned = ScriptStagePlan(ctx).execute(  # type: ignore[arg-type]
        BriefNormalizationRequest(raw_brief_ref=brief_ref, params=params, **IDS)
    )
    plan = _read(ctx, planned)
    policy = {k: v for k, v in brief.items() if k not in ("topic", "target_duration_s")}
    research = OllamaCloudResearch(ctx).execute(  # type: ignore[arg-type]
        ResearchRequest(
            topic=brief["topic"], format_policy=policy, queries=tuple(plan["questions"]), **IDS
        )
    )
    return {
        "brief": brief_ref,
        "research": research["artifacts"][0],
        "params": {**params, "plan_artifact_id": planned["artifacts"][0].artifact_id},
    }


def write_new(ctx: _MemoryContext, found: dict[str, Any], model: str) -> dict[str, Any]:
    os.environ["VP_M1_MODEL"] = model
    # The comparison names who writes. A storyteller tells here only when somebody sets one.
    os.environ.setdefault("VP_STORYTELLER", "")
    made = ScriptStage(ctx).execute(  # type: ignore[arg-type]
        ScriptWritingRequest(
            brief_ref=found["brief"],
            research_ref=found["research"],
            params=found["params"],
            **IDS,
        )
    )
    checked = ScriptStageEvidence(ctx).execute(  # type: ignore[arg-type]
        EvidenceReviewRequest(claims_ref=made["artifacts"][0], sources_ref=found["research"], **IDS)
    )
    return {**_read(ctx, made), "refused": _refused(checked)}


def write_old(ctx: _MemoryContext, found: dict[str, Any], model: str) -> dict[str, Any]:
    """The old writer and its fact check once, without the search-and-rewrite round."""
    os.environ["VP_M1_MODEL"] = model
    brief = json.loads(ctx.read_bytes(found["brief"].artifact_id))
    sources = json.loads(ctx.read_bytes(found["research"].artifact_id))["sources"]
    for source in sources:
        page = ctx.read_bytes(source["excerpt_ref"]["artifact_id"])
        source["excerpt"] = page.decode("utf-8")[:2000]
    guide = load_script_style_guide(ROOT / "config", brief["script_style"], brief["language"])
    speed = rate(brief["language"])
    longest = spoken_char_budget(float(brief["target_duration_s"]), speed, TOLERANCE)[2]
    params = {
        "urdu_chars_per_second": speed,
        "spoken_duration_tolerance_pct": TOLERANCE,
        "style_guide": guide.text,
        "script_prompt_version": guide.prompt_version,
        "script_style": brief["script_style"],
        "source_claims": extract_source_claims(sources),
        "spoken_char_cap": longest,
        "max_spoken_chars": write_char_budget(longest),
    }
    made = OllamaCloudScript(ctx).execute(  # type: ignore[arg-type]
        ScriptWritingRequest(
            brief_ref=found["brief"], research_ref=found["research"], params=params, **IDS
        )
    )
    checked = OllamaCloudEvidenceReview(ctx).execute(  # type: ignore[arg-type]
        EvidenceReviewRequest(
            claims_ref=made["artifacts"][0],
            sources_ref=found["research"],
            allow_repair=False,
            **IDS,
        )
    )
    return {**_read(ctx, made), "refused": _refused(checked)}


WRITERS: dict[str, tuple[Callable[..., dict[str, Any]], str, int]] = {
    # name: how, model, the most cents one script may still cost before it starts
    "new_sol": (write_new, SOL, 34),
    "new_luna": (write_new, LUNA, 20),  # one for the picture notes, three for the ear
    "old_luna": (write_old, LUNA, 10),
}


def planted_errors(ctx: _MemoryContext, model: str) -> tuple[list[Outcome], list[str]]:
    """The new stage's checker on the 120 planted sentences, with one card for each source line."""
    checker = CountedModel(ctx, "openrouter", model)  # type: ignore[arg-type]
    outcomes: list[Outcome] = []
    unusable: list[str] = []
    for group, sentences in load():
        kind = "client" if group["style"] == "marketing" else "world"
        cards: list[FactCard] = []
        for number, source in enumerate(group["sources"], start=1):
            for piece in spoken_pieces({"text": source["text"]}):
                cards.append(
                    FactCard.model_validate(
                        {
                            "card_id": f"w{len(cards) + 1}",
                            "kind": kind,
                            "fact": piece["text"],
                            "quote": piece["text"],
                            "source_id": f"p{number}",
                            "date": source.get("date"),
                        }
                    )
                )
        items = {f"s{n:02d}": s.text for n, s in enumerate(sentences, start=1)}
        try:
            found = check_items(items, cards, checker)
        except PipelineFailure as failure:
            if failure.failure_type != FailureType.INTEGRITY_FAILED:
                raise
            unusable.append(group["id"])
            continue
        refused = {r.item_id: r.reason for r in found}
        outcomes += [
            Outcome(s, name not in refused, refused.get(name, ""))
            for name, s in zip(items, sentences, strict=True)
        ]
    return outcomes, unusable


def judged(checker: str, outcomes: list[Outcome], unusable: list[str]) -> dict[str, Any]:
    result = score(outcomes)
    result.pop("model_alone")
    result["groups_without_a_usable_reply"] = sorted(set(unusable))
    result["passed"] = result["passed"] and not unusable
    return {"checker": checker, "must_catch_all": MUST_CATCH_ALL, **result}


def both_together(answers: list[tuple[list[Outcome], list[str]]]) -> dict[str, Any]:
    """What two checkers would let through if both had to agree. It costs nothing extra."""
    passed_by: dict[Any, list[Outcome]] = {}
    for outcomes, _ in answers:
        for outcome in outcomes:
            passed_by.setdefault(outcome.sentence, []).append(outcome)
    together = [
        Outcome(sentence, all(o.passed for o in found), "; ".join(o.note for o in found if o.note))
        for sentence, found in passed_by.items()
        if len(found) == len(answers)
    ]
    return judged("both must agree", together, [group for _, bad in answers for group in bad])


def readable(
    scripts: dict[str, dict[str, dict[str, Any]]], topics: dict[str, dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    """The scripts under letters, in an order that gives nothing away."""
    page, key = ["# Which script would you publish?\n"], {}
    for topic, versions in scripts.items():
        page.append(f"\n## {topics[topic]['topic']}\n")
        names = sorted(versions)
        random.Random(f"{topic}-order").shuffle(names)
        for letter, name in zip("ABCDEF", names, strict=False):
            lines = [segment["text"] for segment in versions[name]["segments"]]
            seconds = sum(len(line) for line in lines) / rate(topics[topic]["language"])
            page += [f"\n### {letter} ({seconds:.0f} seconds)\n", "\n\n".join(lines), ""]
            key[f"{topic}/{letter}"] = {
                "written_by": name,
                "refused": versions[name]["refused"],
                "spoken_counts": spoken_counts(lines, topics[topic]["language"]),
            }
    return "\n".join(page), key


def run(
    run_id: str,
    out: Path,
    limit: int,
    transport: httpx.BaseTransport | None = None,
    *,
    spoken_urdu: bool = False,
) -> dict[str, Any]:
    from vp.ledger import shared

    topics = SPOKEN_TOPICS if spoken_urdu else TOPICS
    writers = {name: WRITERS[name] for name in (SPOKEN_WRITERS if spoken_urdu else WRITERS)}
    checkers = () if spoken_urdu else CHECKERS
    out.mkdir(parents=True, exist_ok=True)
    ctx = _MemoryContext(run_id, transport)
    start = shared.status(400, 300)["total_minor"]
    log: dict[str, Any] = {"cents": {}, "failed": {}, "checkers": []}
    scripts: dict[str, dict[str, dict[str, Any]]] = {}

    def step(name: str, worst: int, work: Callable[[], Any]) -> Any:
        before = shared.status(400, 300)["total_minor"]
        if before - start + worst > limit:
            log["failed"][name] = f"not started: {before - start} of {limit} cents used"
            return None
        try:
            return work()
        except PipelineFailure as failure:
            log["failed"][name] = f"{failure.failure_type.value}: {failure.message}"
            return None
        finally:
            log["cents"][name] = shared.status(400, 300)["total_minor"] - before

    def save() -> None:
        # After every step, so a stop never loses a result that was paid for.
        log["cents_together"] = shared.status(400, 300)["total_minor"] - start
        page, key = readable(scripts, topics)
        (out / "scripts.md").write_text(page, encoding="utf-8")
        for file, data in (("key.json", key), ("scripts.json", scripts), ("log.json", log)):
            text = json.dumps(data, ensure_ascii=False, indent=2)
            (out / file).write_text(text, encoding="utf-8")
        for name, data in ctx.saved.items():
            (out / f"{name}.txt").write_bytes(data)

    for topic, brief in topics.items():
        found = step(f"{topic}/pages", 12, lambda brief=brief: material(ctx, brief))
        save()
        if found is None:
            continue
        scripts[topic] = {}
        for name, (write, model, worst) in writers.items():
            made = step(f"{topic}/{name}", worst, lambda: write(ctx, found, model))  # noqa: B023
            if made is not None:
                scripts[topic][name] = made
            save()
    answers = []
    for model in checkers:
        answer = step(f"planted/{model}", 14, lambda model=model: planted_errors(ctx, model))
        if answer is not None:
            answers.append(answer)
            log["checkers"].append(judged(model, *answer))
        save()
    if answers and len(answers) == len(checkers):
        log["checkers"].append(both_together(answers))
        save()
    return log


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--paid", action="store_true", help="really call the models")
    parser.add_argument("--run-id", default="", help="name of the owner's approval file")
    parser.add_argument("--limit-cents", type=int, default=95)
    parser.add_argument("--out", type=Path, help="a folder outside the repository")
    parser.add_argument("--spoken-urdu", action="store_true", help="only the test of spoken Urdu")
    parser.add_argument("--count", type=Path, nargs="+", help="saved scripts to count, free")
    args = parser.parse_args()
    if args.count:
        for file in args.count:
            saved = json.loads(file.read_text(encoding="utf-8"))
            lines = [segment["text"] for segment in saved["segments"]]
            language = "ur" if any("\u0600" <= char <= "\u06ff" for char in lines[0]) else "en"
            print(file.name, json.dumps(spoken_counts(lines, language), ensure_ascii=False))
        return 0
    if not args.paid and args.spoken_urdu:
        print(f"Topics: {', '.join(SPOKEN_TOPICS)}. Writers: {', '.join(SPOKEN_WRITERS)}.")
        print("Nothing was sent.")
        return 0
    if not args.paid:
        print(f"Topics: {', '.join(TOPICS)}. Writers: {', '.join(WRITERS)}.")
        print(f"Then 120 planted sentences for each checker: {', '.join(CHECKERS)}.")
        print("Nothing was sent.")
        return 0
    if not args.run_id or args.out is None:
        parser.error("--paid needs --run-id and --out")
    os.environ["VP_M1_PROVIDER"] = "openrouter"
    log = run(args.run_id, args.out, args.limit_cents, spoken_urdu=args.spoken_urdu)
    print(json.dumps(log, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
