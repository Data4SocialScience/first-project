from pathlib import Path
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
i=s.index("def test_an_unreadable_reply_stops_the_run("); j=s.index("# --- Marketing ---",i)
new='''def _reply_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replies: list[Any]
) -> tuple[list[str], Callable[[], Any]]:
    """Review two true sentences while the model gives these replies, the last one repeatedly."""
    prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        prompts.append(json.loads(request.content)["messages"][-1]["content"])
        reply = replies[min(len(prompts), len(replies)) - 1]
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(200, json={"message": {"content": content}})

    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    script = {
        "source_claims": extract_source_claims(WEB_SOURCES),
        "segments": [_segment("Teachers suggest a quiet place. A fixed time helps too.")],
    }
    request = EvidenceReviewRequest(
        tenant_id="tenant_default",
        job_id="job_fact",
        claims_ref=ctx.write_artifact(json.dumps(script).encode("utf-8")),
        sources_ref=ctx.write_artifact(json.dumps({"sources": WEB_SOURCES}).encode("utf-8")),
    )
    return prompts, lambda: OllamaCloudEvidenceReview(ctx).execute(request)


GOOD = [{"claim_id": claim_id, **_supported(TRUE_QUOTE)} for claim_id in ("c1", "c2")]


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param("All sentences are fine.", id="prose"),
        pytest.param("", id="empty"),
        pytest.param(json.dumps(GOOD)[:-20], id="cut off"),
        pytest.param([], id="no sentences"),
        pytest.param(GOOD[:1], id="one sentence left out"),
        pytest.param([GOOD[0], GOOD[0]], id="one sentence twice, one left out"),
        pytest.param([*GOOD, GOOD[1]], id="one sentence twice"),
        pytest.param([GOOD[0], {**GOOD[1], "claim_id": "c9"}], id="unknown sentence"),
        pytest.param(["c1", "c2"], id="ids without a verdict"),
        pytest.param({"c1": "supported", "c2": "supported"}, id="not a list"),
    ],
)
def test_a_missing_incomplete_or_unreadable_reply_accepts_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reply: Any
) -> None:
    prompts, review = _reply_with(tmp_path, monkeypatch, [reply])
    with pytest.raises(PipelineFailure) as stopped:
        review()
    assert stopped.value.failure_type == FailureType.INTEGRITY_FAILED
    assert len(prompts) == 2, "one question and one retry, never more"


def test_one_check_never_makes_more_than_two_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unreadable first, incomplete second: there is no third paid call."""
    prompts, review = _reply_with(tmp_path, monkeypatch, ["no JSON", GOOD[:1], GOOD])
    with pytest.raises(PipelineFailure):
        review()
    assert len(prompts) == 2


@pytest.mark.parametrize("first", ["no JSON", GOOD[:1]])
def test_the_retry_asks_for_everything_the_check_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: Any
) -> None:
    prompts, review = _reply_with(tmp_path, monkeypatch, [first, GOOD])
    assert [str(c.status) for c in review()["claim_map"]] == ["supported", "supported"]
    added = prompts[1].removeprefix(prompts[0])
    for needed in ("c1", "c2", "claim_id", "status", "source_ids", "quote"):
        assert needed in added


@pytest.mark.parametrize("verdict", [None, "", "SUPPORTED?", "true"])
def test_a_sentence_without_a_real_verdict_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict: Any
) -> None:
    _, review = _reply_with(tmp_path, monkeypatch, [[GOOD[0], {**GOOD[1], "status": verdict}]])
    assert [str(c.status) for c in review()["claim_map"]] == ["supported", "unsupported"]


@pytest.mark.parametrize("source_ids", [None, "src_a", 7, {"src_a": 1}])
def test_a_source_list_in_the_wrong_shape_proves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source_ids: Any
) -> None:
    broken = {**GOOD[1], "source_ids": source_ids}
    _, review = _reply_with(tmp_path, monkeypatch, [[GOOD[0], broken]])
    assert [str(c.status) for c in review()["claim_map"]] == ["supported", "unsupported"]


def test_the_search_after_refusals_has_a_fixed_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pipeline asks two questions per refused sentence. Ten refusals must not mean 20 searches."""
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/web_search"):
            asked.append(json.loads(request.content)["query"])
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"message": {"content": "[]"}})

    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    queries = [q for n in range(10) for q in (f"claim {n}", f"claim {n} refuted")]
    request = ResearchRequest(
        tenant_id="tenant_default",
        job_id="job_fact",
        topic="Homework",
        queries=tuple(queries),
        is_supplemental=True,
    )
    with contextlib.suppress(PipelineFailure):
        OllamaCloudResearch(ctx).execute(request)
    assert asked == queries[:8]


'''
s=s[:i]+new+s[j:]
s=s.replace("import json\nimport re\n","import contextlib\nimport json\nimport re\n",1)
s=s.replace("import EvidenceReviewRequest\n","import EvidenceReviewRequest, ResearchRequest\n",1)
s=s.replace("from vp.failures import PipelineFailure\n","from vp.failures import FailureType, PipelineFailure\n",1)
s=s.replace("from vp.providers.ollama import (\n","from vp.providers.ollama import (\n    OllamaCloudResearch,\n",1)
p.write_text(s,encoding="utf-8",newline="\n")
