"""The client's own address and phone number stay; anybody else's is still stopped."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.m1_helpers import make_ctx

from vp.adapters.supplied_narration import SuppliedScript
from vp.contracts.capabilities import EvidenceReviewRequest, ScriptSegment, ScriptWritingRequest
from vp.providers.ollama import OllamaCloudEvidenceReview, drop_unsourced_number_sentences

CTA = "Order at https://www.example.com/noor or call 0300 1234567"
PAGE = "A regular time and a quiet place are often suggested by teachers."
FACT = "Teachers often suggest a quiet place."


@pytest.mark.parametrize(
    ("line", "stays"),
    [
        ("Order today at example.com/noor.", True),
        ("Order today at www.example.com/noor!", True),
        ("Have you seen example.com/noor?", True),
        ("آج ہی example.com/noor۔", True),  # noqa: RUF001
        ("Call us on 0300-1234567.", True),
        ("ابھی ۰۳۰۰ ۱۲۳۴۵۶۷ پر فون کریں۔", True),  # noqa: RUF001
        ("Order today at example.com/other.", False),
        ("Order today at example.com/noor-sale.", False),
        ("Order today at fake-shop.com.", False),
        ("Call us on 0300 7654321.", False),
        ("ابھی ۰۳۰۰ ۷۶۵۴۳۲۱ پر فون کریں۔", False),  # noqa: RUF001
    ],
)
def test_the_script_writer_keeps_only_the_clients_own_address(line: str, stays: bool) -> None:
    segment = ScriptSegment(segment_id="s1", text=line, kind="cta")
    kept = drop_unsourced_number_sentences([segment], f"{PAGE}\n{CTA}")
    assert [s.text for s in kept] == ([line] if stays else [])


def _check_own_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str, cta: str
) -> dict[str, str]:
    """A client's finished text, from the brief through the real adapter to the real check."""

    def handler(request: httpx.Request) -> httpx.Response:
        prompt = json.loads(request.content)["messages"][-1]["content"]
        reply = []
        for row in prompt.split("Factual Claims:\n", 1)[1].splitlines():
            if not row.startswith("- [c"):
                continue
            claim_id, text = row[3:].split("] ", 1)
            proven = "Teachers" in text
            source = prompt.split("- [", 1)[1].split("]", 1)[0]
            reply.append(
                {
                    "claim_id": claim_id,
                    "status": "supported" if proven else "opinion",
                    "source_ids": [source] if proven else [],
                    "quote": PAGE if proven else "",
                }
            )
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx: Any = make_ctx(tmp_path, "run_own", httpx.MockTransport(handler), monkeypatch)
    save = ctx.write_artifact
    monkeypatch.setattr(
        ctx, "write_artifact", lambda data, synthetic=None, **k: save(data, **k), raising=False
    )
    text = ctx.write_artifact(f"{FACT} {line}".encode())
    monkeypatch.setattr(
        "vp.adapters.supplied_narration._read", lambda c, ref: c.read_bytes(ref["artifact_id"])
    )
    brief = {"topic": "Homework", "language": "en", **({"cta": cta} if cta else {})}
    ids = {"tenant_id": "tenant_default", "job_id": "job_own"}
    research = {
        "sources": [
            {"identifier": "src_a", "url": "https://a.edu/x", "title": "A", "content": PAGE}
        ]
    }
    research_ref = ctx.write_artifact(json.dumps(research).encode())
    refs = {"transcript": {"artifact_id": text.artifact_id}}
    script = SuppliedScript(ctx).execute(
        ScriptWritingRequest(
            brief_ref=ctx.write_artifact(json.dumps(brief).encode()),
            research_ref=research_ref,
            params={"supplied_narration": {"refs": refs, "duration_s": 9.0}},
            **ids,
        )
    )
    result = OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(claims_ref=script["artifacts"][0], sources_ref=research_ref, **ids)
    )
    return {c.sentence: c.status.value for c in result["claim_map"]}


@pytest.mark.parametrize(
    ("line", "cta", "passes"),
    [
        ("Order today at example.com/noor.", CTA, True),
        ("Call us on 0300 1234567.", CTA, True),
        ("Call us on 0300-1234567.", CTA, True),
        ("Call us on +92 300 1234567.", CTA, True),
        ("Call us on ۰۳۰۰ ۱۲۳۴۵۶۷.", CTA, True),
        ("Order today at example.com/other.", CTA, False),
        ("Order today at fake-shop.com.", CTA, False),
        ("Call us on 0300 7654321.", CTA, False),
        ("Call us on 0300 1234567 and save 9000 rupees.", CTA, False),
        ("Save 1234567 rupees today.", CTA, False),
        ("Order today at example.com/noor.", "", False),
        ("Call us on 0300 1234567.", "", False),
    ],
)
def test_a_clients_own_text_may_name_only_what_the_brief_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str, cta: str, passes: bool
) -> None:
    verdicts = _check_own_text(tmp_path, monkeypatch, line, cta)
    assert verdicts[FACT] == "supported"
    others = [status for text, status in verdicts.items() if text != FACT]
    assert (others == ["opinion"]) is passes
    assert ("unsupported" in others) is not passes
