from pathlib import Path
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
def sub(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:80]); s=s.replace(a,b)
sub('''        lambda _i, _t: {"status": "unsupported", "source_ids": [], "quote": ""},
    )
    assert sent == [cited]
    assert statuses == {cited: "unsupported", plain: "opinion"}
''','''        lambda _i, text: {
            "status": "unsupported" if text == cited else "opinion",
            "source_ids": [],
            "quote": "",
        },
    )
    assert sent == [cited, plain]
    assert statuses == {cited: "unsupported", plain: "opinion"}
''')
sub('''def test_an_invented_address_is_refused_in_a_news_script(''','''def test_the_script_stage_hands_the_clients_call_to_action_to_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From the brief through the real script stage to the real check."""
    closing = "Order today at example.com/noor."
    body = " ".join(["The app plans homework time for families."] * 16)
    written = [
        {"segment_id": "a", "text": body, "kind": "narration", "source_ids": ["src_offer_1"]},
        {"segment_id": "b", "text": closing, "kind": "cta", "source_ids": [], "is_opinion": True},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        prompt = json.loads(request.content)["messages"][-1]["content"]
        reply: Any = {"segments": written}
        if "Factual Claims:" in prompt:
            assert "The client asked for this call to action" in prompt
            fact = "The app plans homework time for families."
            reply = [
                {"claim_id": claim_id, "status": "opinion", "source_ids": [], "quote": ""}
                if text.startswith("Order")
                else {"claim_id": claim_id, **_supported(fact, "src_offer_1")}
                for claim_id, text in _claims_in(prompt)
            ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = make_ctx(tmp_path, "run_fact", httpx.MockTransport(handler), monkeypatch)
    brief = {
        "topic": "Homework app",
        "language": "en",
        "target_duration_s": 45.0,
        "script_style": "marketing",
        "cta": "Order at example.com/noor",
    }
    research = ctx.write_artifact(json.dumps({"sources": OFFER_SOURCES}).encode("utf-8"))
    script = OllamaCloudScript(ctx).execute(
        ScriptWritingRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            brief_ref=ctx.write_artifact(json.dumps(brief).encode("utf-8")),
            research_ref=research,
            params={"script_style": "marketing", "repair_instruction": "Edit the script."},
        )
    )
    checked = OllamaCloudEvidenceReview(ctx).execute(
        EvidenceReviewRequest(
            tenant_id="tenant_default",
            job_id="job_fact",
            claims_ref=script["artifacts"][0],
            sources_ref=research,
            allow_search=False,
        )
    )
    verdicts = {c.sentence: str(c.status) for c in checked["claim_map"]}
    assert verdicts[closing] == "opinion"


def test_an_invented_address_is_refused_in_a_news_script(''')
sub("import EvidenceReviewRequest, ResearchRequest\n","import EvidenceReviewRequest, ResearchRequest, ScriptWritingRequest\n")
sub("    OllamaCloudResearch,\n","    OllamaCloudResearch,\n    OllamaCloudScript,\n")
p.write_text(s,encoding="utf-8",newline="\n")
