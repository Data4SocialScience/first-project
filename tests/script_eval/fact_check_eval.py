"""Measure the real fact check on the planted errors.

    uv run python -m tests.script_eval.fact_check_eval                     # free: size and cost only
    uv run python -m tests.script_eval.fact_check_eval --paid --run-id ID  # paid: needs the owner's approval file

The paid run uses the pipeline's own evidence review and HTTP client. It therefore needs a run
approval and the shared spend record, and every call is counted there. It stops before a call that
could pass --limit-cents. Nothing here approves spending.
"""

from __future__ import annotations

import argparse
import io
import json
import random
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import EvidenceReviewRequest
from vp.failures import FailureType, PipelineFailure
from vp.ledger.estimate import OPENAI_RATES
from vp.providers.ollama import OllamaCloudEvidenceReview
from vp.source_gate import extract_source_claims

DATASET = Path(__file__).with_name("planted_errors.yaml")
MUST_CATCH_ALL = ("number", "name")
MIN_CAUGHT = 0.95
MAX_TRUE_REFUSED = 0.10
CHARS_PER_TOKEN = {"en": 4.0, "ur": 2.0}
OUTPUT_TOKENS_PER_SENTENCE = 110
# One group is one call, and one more after a bad reply, each at most about 10 cents.
WORST_GROUP_CENTS = 20
ACCEPTING = ("supported", "opinion")


@dataclass(frozen=True)
class Sentence:
    group: str
    language: str
    style: str
    text: str
    should_pass: bool
    kind: str


@dataclass(frozen=True)
class Outcome:
    sentence: Sentence
    passed: bool
    note: str
    # What the model itself said. None: code decided, and the sentence was never sent.
    model_accepts: bool | None = None


def load(path: Path = DATASET) -> list[tuple[dict[str, Any], list[Sentence]]]:
    """Groups in file order. Sentences are mixed, so their order gives nothing away."""
    groups = []
    for group in yaml.safe_load(path.read_text(encoding="utf-8")):
        sentences = [
            Sentence(group["id"], group["language"], group["style"], text, expected == "pass", kind)
            for expected, kind, text in group["sentences"]
        ]
        random.Random(group["id"]).shuffle(sentences)
        groups.append((group, sentences))
    return groups


def build_input(
    group: dict[str, Any], sentences: list[Sentence]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The script and the saved sources, in the shape the pipeline saves them."""
    marketing = group["style"] == "marketing"
    sources = []
    for index, source in enumerate(group["sources"], start=1):
        sources.append(
            {
                "identifier": f"src_offer_{index}" if marketing else f"src_{group['id']}_{index}",
                "url": f"brief:offer_{index}" if marketing else f"https://site{index}.example/page",
                "title": source["title"],
                "publication_date": source.get("date"),
                "status": "verified",
                "content": source["text"],
            }
        )
    segments = [
        {"segment_id": f"s{n}", "text": s.text, "claim_id": "" if marketing else "claim_1"}
        for n, s in enumerate(sentences, start=1)
    ]
    script: dict[str, Any] = {"segments": segments}
    if not marketing:
        script["source_claims"] = extract_source_claims(sources)
    return script, {"sources": sources}


class _MemoryContext:
    """The few things the evidence review needs from a stage, kept in memory."""

    def __init__(self, run_id: str, transport: httpx.BaseTransport | None) -> None:
        self.extra = {"run_id": run_id, "http_transport": transport}
        self.job_id = run_id
        self.tenant_id = "tenant_default"
        self.saved: dict[str, bytes] = {}

    def read_bytes(self, artifact_id: str) -> bytes:
        return self.saved[artifact_id]

    def write_artifact(self, data: bytes, **_: Any) -> ArtifactRef:
        artifact_id = f"art_{len(self.saved) + 1}"
        self.saved[artifact_id] = data
        return ArtifactRef(
            artifact_id=artifact_id,
            tenant_id=self.tenant_id,
            object_key=f"eval/{artifact_id}.json",
            sha256="0" * 64,
            media_type="application/json",
            schema_version="1",
            size_bytes=len(data),
            synthetic=True,
        )


def check_group(
    group: dict[str, Any],
    sentences: list[Sentence],
    *,
    run_id: str,
    transport: httpx.BaseTransport | None = None,
) -> list[Outcome]:
    script, research = build_input(group, sentences)
    ctx = _MemoryContext(run_id, transport)
    result = OllamaCloudEvidenceReview(ctx).execute(  # type: ignore[arg-type]
        EvidenceReviewRequest(
            tenant_id=ctx.tenant_id,
            job_id=run_id,
            claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
            sources_ref=ctx.write_artifact(json.dumps(research).encode("utf-8")),
            allow_repair=False,
            allow_search=group["style"] != "marketing",
        )
    )
    said = model_verdicts(ctx.saved[f"art_{len(ctx.saved)}"])
    rows = defaultdict(list)
    for entry in result["claim_map"]:
        rows[entry.segment_id].append(entry)
    outcomes = []
    for number, sentence in enumerate(sentences, start=1):
        found = rows[f"s{number}"]
        if not found:
            raise RuntimeError(f"no verdict for {sentence.text!r}")
        refused = [e for e in found if e.status.value in ("unsupported", "conflicting")]
        note = "; ".join(e.note for e in refused or found)
        verdicts = [said[e.claim_id] for e in found if e.claim_id in said]
        accepts = all(v in ACCEPTING for v in verdicts) if verdicts else None
        outcomes.append(Outcome(sentence, not refused, note, accepts))
    return outcomes


def model_verdicts(saved_review: bytes) -> dict[str, str]:
    """The model's own verdicts, before code overruled any of them."""
    raw = str(json.loads(saved_review)["raw"])
    start, end = raw.find("["), raw.rfind("]")
    rows = json.loads(raw[start : end + 1]) if 0 <= start < end else []
    return {str(row.get("claim_id")): str(row.get("status")).lower() for row in rows}


def score(outcomes: list[Outcome]) -> dict[str, Any]:
    false = [o for o in outcomes if not o.sentence.should_pass]
    true = [o for o in outcomes if o.sentence.should_pass]
    missed = [o for o in false if o.passed]
    wrongly_refused = [o for o in true if not o.passed]
    by: dict[str, dict[str, int]] = defaultdict(lambda: {"false": 0, "missed": 0})
    for o in false:
        for key in (f"kind:{o.sentence.kind}", f"language:{o.sentence.language}"):
            by[key]["false"] += 1
            by[key]["missed"] += int(o.passed)
    must = [o for o in missed if o.sentence.kind in MUST_CATCH_ALL]
    caught = 1 - len(missed) / len(false) if false else 0.0
    refused = len(wrongly_refused) / len(true) if true else 1.0
    judged = [o for o in false if o.model_accepts is not None]
    model_missed = [o for o in judged if o.model_accepts]
    model_share = 1 - len(model_missed) / len(judged) if judged else 0.0
    return {
        "false_sentences": len(false),
        "caught_share": round(caught, 3),
        "model_alone": {
            "false_sentences_judged": len(judged),
            "caught_share": round(model_share, 3),
            "missed_but_code_caught": [
                [o.sentence.kind, o.sentence.group, o.sentence.text]
                for o in model_missed
                if not o.passed
            ],
        },
        "missed": [[o.sentence.kind, o.sentence.group, o.sentence.text] for o in missed],
        "true_sentences": len(true),
        "true_refused_share": round(refused, 3),
        "wrongly_refused": [[o.sentence.group, o.sentence.text, o.note] for o in wrongly_refused],
        "missed_by": dict(by),
        "passed": not must and caught >= MIN_CAUGHT and refused <= MAX_TRUE_REFUSED,
    }


def measure_prompts() -> list[tuple[str, str, int]]:
    """Exact prompt sizes, taken from the request the pipeline would send. Nothing is sent."""
    sizes: list[tuple[str, str, int]] = []

    class _Stop(Exception):
        pass

    import vp.providers.ollama as module

    original_client, original_call = module._get_ollama_client, module._call_ollama_chat
    for group, sentences in load():

        def record(*args: Any, _group: dict[str, Any] = group, **_: Any) -> Any:
            sizes.append((_group["id"], _group["language"], len(args[3]) + len(args[4])))
            raise _Stop

        module._get_ollama_client = lambda _ctx: (None, "", "")  # type: ignore[assignment]
        module._call_ollama_chat = record
        try:
            check_group(group, sentences, run_id="measure")
        except _Stop:
            pass
        finally:
            module._get_ollama_client = original_client
            module._call_ollama_chat = original_call
    return sizes


def estimate_cents(sizes: list[tuple[str, str, int]], model: str = "gpt-4o") -> float:
    rates = OPENAI_RATES[model]
    total = 0.0
    for _, language, chars in sizes:
        tokens_in = chars / CHARS_PER_TOKEN[language]
        tokens_out = 10 * OUTPUT_TOKENS_PER_SENTENCE
        total += tokens_in * rates["input_per_million"] + tokens_out * rates["output_per_million"]
    return total / 1_000_000 * 100


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--paid", action="store_true", help="really call the model")
    parser.add_argument("--run-id", default="", help="name of the owner's approval file")
    parser.add_argument("--limit-cents", type=int, default=70)
    parser.add_argument(
        "--out", type=Path, help="where to save the result (outside the repository)"
    )
    args = parser.parse_args(argv)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if not args.paid:
        sizes = measure_prompts()
        print(f"{len(sizes)} calls, {sum(s[2] for s in sizes):,} prompt characters")
        print(
            f"estimated cost on gpt-4o: {estimate_cents(sizes):.0f} cents (calculated, not measured)"
        )
        print("Nothing was sent.")
        return 0
    if not args.run_id or args.out is None:
        parser.error("--paid needs --run-id and --out")

    from vp.ledger import shared
    from vp.providers.m1_backend import describe_m1_provider

    used = 0
    outcomes: list[Outcome] = []
    no_verdict: list[str] = []
    report: dict[str, Any] = {}
    groups = load()
    for group, sentences in groups:
        if used + WORST_GROUP_CENTS > args.limit_cents:
            print(
                f"Stopped at {used} cents, before {group['id']}: the limit is {args.limit_cents}."
            )
            break
        before = shared.status(400, 300)
        try:
            outcomes += check_group(group, sentences, run_id=args.run_id)
        except PipelineFailure as failure:
            # An unusable reply accepts nothing, but it is no result either. Anything else stops.
            if failure.failure_type != FailureType.INTEGRITY_FAILED:
                raise
            no_verdict.append(group["id"])
        after = shared.status(400, 300)
        # Another session's spending counts here too, and a new UTC day counts as the worst case.
        same_day = after["day_utc"] == before["day_utc"]
        used += after["total_minor"] - before["total_minor"] if same_day else WORST_GROUP_CENTS
        report = {
            "model": describe_m1_provider(),
            "complete": len(outcomes) == sum(len(s) for _, s in groups),
            "sentences": len(outcomes),
            "groups_without_a_usable_reply": no_verdict,
            "cents": used,
            **score(outcomes),
        }
        report["passed"] = report["passed"] and report["complete"]
        # Saved after every group, so a stop never loses a result that was paid for.
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
