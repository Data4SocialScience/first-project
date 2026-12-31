from pathlib import Path
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
a="# --- Marketing ---"; assert s.count(a)==1
s=s.replace(a,'''def _paid_ctx(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], httpx.Response],
) -> Any:
    ctx = make_ctx(tmp_path, "run_paid", httpx.MockTransport(handler), monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "fake_openai_key")
    monkeypatch.delenv("VP_M1_MODEL", raising=False)
    return ctx


def test_every_paid_call_is_in_the_spend_record_before_it_is_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check, its one retry, and the search after a refusal."""
    booked_when_sent: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        booked_when_sent.append(shared.status(400, 300)["total_minor"])
        usage = {"prompt_tokens": 20_000, "completion_tokens": 1_000}
        if request.url.path.endswith("/responses"):
            return httpx.Response(200, json={"output": [], "usage": usage})
        content = "no JSON" if len(booked_when_sent) == 1 else json.dumps(GOOD)
        body = {"choices": [{"message": {"content": content}}], "usage": usage}
        return httpx.Response(200, json=body)

    ctx = _paid_ctx(tmp_path, monkeypatch, handler)
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Teachers suggest a quiet place. A fixed time helps too.")],
    }
    OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
            sources_ref=ctx.write_artifact(json.dumps({"sources": WEB_SOURCES}).encode("utf-8")),
        )
    )
    OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            topic="Homework",
            queries=("claim", "claim refuted"),
            is_supplemental=True,
        )
    )
    assert len(booked_when_sent) == 3
    assert 0 < booked_when_sent[0] < booked_when_sent[1] < booked_when_sent[2]


def test_a_full_day_stops_the_check_before_anything_is_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("no paid call may leave when the day is stopped")

    ctx = _paid_ctx(tmp_path, monkeypatch, handler)
    shared.set_kill_switch(True, reason="test", by="test")
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Teachers suggest a quiet place.")],
    }
    with pytest.raises(PipelineFailure) as stopped:
        OllamaCloudEvidenceReview(ctx).execute(
            EvidenceReviewRequest(
                tenant_id="tenant_default",
                job_id="job_fact",
                claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
                sources_ref=ctx.write_artifact(
                    json.dumps({"sources": WEB_SOURCES}).encode("utf-8")
                ),
            )
        )
    assert stopped.value.failure_type == FailureType.BUDGET_BLOCKED


'''+a)
s=s.replace("from vp.failures import FailureType, PipelineFailure\n","from vp.failures import FailureType, PipelineFailure\nfrom vp.ledger import shared\n",1)
s=s.replace("test_a_full_day_stops_the_check_before","test_the_kill_switch_stops_the_check_before").replace("no paid call may leave when the day is stopped","no paid call may leave when spending is stopped")
p.write_text(s,encoding="utf-8",newline="\n")
