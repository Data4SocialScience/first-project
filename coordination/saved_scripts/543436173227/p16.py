from pathlib import Path
p=Path("tests/script_eval/fact_check_eval.py"); s=p.read_text(encoding="utf-8")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:80]); s=s.replace(a,b)
sub("# One group is one call. A bad reply may cost two more, each at most about 10 cents.\nWORST_GROUP_CENTS = 30\n",
    "# One group is one call, and one more after a bad reply, each at most about 10 cents.\nWORST_GROUP_CENTS = 20\nACCEPTING = (\"supported\", \"opinion\")\n")
sub('''    passed: bool
    note: str
''','''    passed: bool
    note: str
    # What the model itself said. None: code decided, and the sentence was never sent.
    model_accepts: bool | None = None
''')
sub('''    rows = defaultdict(list)
''','''    said = model_verdicts(ctx.saved[f"art_{len(ctx.saved)}"])
    rows = defaultdict(list)
''')
sub('''        outcomes.append(Outcome(sentence, not refused, note))
''','''        verdicts = [said[e.claim_id] for e in found if e.claim_id in said]
        accepts = all(v in ACCEPTING for v in verdicts) if verdicts else None
        outcomes.append(Outcome(sentence, not refused, note, accepts))
''')
sub('''def score(outcomes: list[Outcome]) -> dict[str, Any]:
''','''def model_verdicts(saved_review: bytes) -> dict[str, str]:
    """The model's own verdicts, before code overruled any of them."""
    raw = str(json.loads(saved_review)["raw"])
    start, end = raw.find("["), raw.rfind("]")
    rows = json.loads(raw[start : end + 1]) if 0 <= start < end else []
    return {str(row.get("claim_id")): str(row.get("status")).lower() for row in rows}


def score(outcomes: list[Outcome]) -> dict[str, Any]:
''')
sub('''    refused = len(wrongly_refused) / len(true) if true else 1.0
''','''    refused = len(wrongly_refused) / len(true) if true else 1.0
    judged = [o for o in false if o.model_accepts is not None]
    model_missed = [o for o in judged if o.model_accepts]
    model_share = 1 - len(model_missed) / len(judged) if judged else 0.0
''')
sub('''        "caught_share": round(caught, 3),
''','''        "caught_share": round(caught, 3),
        "model_alone": {
            "false_sentences_judged": len(judged),
            "caught_share": round(model_share, 3),
            "missed_but_code_caught": [
                [o.sentence.kind, o.sentence.group, o.sentence.text]
                for o in model_missed
                if not o.passed
            ],
        },
''')
i=s.index("    used = 0\n"); j=s.index('\n\nif __name__')
s=s[:i]+'''    used = 0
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
'''+s[j:]
sub("from vp.contracts.capabilities import EvidenceReviewRequest\n","from vp.contracts.capabilities import EvidenceReviewRequest\nfrom vp.failures import FailureType, PipelineFailure\n")
p.write_text(s,encoding="utf-8",newline="\n")

p=Path("tests/test_fact_check_eval.py"); s=p.read_text(encoding="utf-8")
sub('''    missed = result["missed"]
''','''    alone = result["model_alone"]
    assert isinstance(alone, dict)
    assert alone["caught_share"] == 0.0, "code must not hide what the model itself let through"
    assert alone["missed_but_code_caught"]
    missed = result["missed"]
''')
s+='''

def _paid_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str | None, limit: int = 1000
) -> tuple[int, dict[str, object]]:
    """The paid command with a pretend checker that is always right. One group may break."""

    def check(
        group: dict[str, object], sentences: list[ev.Sentence], *, run_id: str
    ) -> list[ev.Outcome]:
        shared.reserve(
            entry_key=f"{run_id}:{group['id']}",
            job_id=run_id,
            provider_id="openai",
            amount_minor=3,
            daily_cap_minor=400,
        )
        if group["id"] == broken:
            raise PipelineFailure(FailureType.INTEGRITY_FAILED, "unusable reply")
        return [ev.Outcome(s, s.should_pass, "", s.should_pass) for s in sentences]

    monkeypatch.setattr(ev, "check_group", check)
    out = tmp_path / "result.json"
    code = ev.main(["--paid", "--run-id", "r", "--out", str(out), "--limit-cents", str(limit)])
    return code, json.loads(out.read_text(encoding="utf-8"))


def test_a_perfect_complete_run_passes_and_counts_its_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, report = _paid_run(tmp_path, monkeypatch, broken=None)
    assert (code, report["passed"], report["cents"]) == (0, True, 36)


def test_an_unusable_reply_keeps_the_other_results_but_never_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = str(GROUPS[3][0]["id"])
    code, report = _paid_run(tmp_path, monkeypatch, broken=broken)
    assert code == 1
    assert report["passed"] is False
    assert report["groups_without_a_usable_reply"] == [broken]
    assert report["sentences"] == 110


def test_a_run_that_reaches_its_limit_stops_and_never_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, report = _paid_run(tmp_path, monkeypatch, broken=None, limit=25)
    assert code == 1
    assert report["passed"] is False
    assert report["cents"] == 6
'''
s=s.replace("from vp.source_gate import","from vp.failures import FailureType, PipelineFailure\nfrom vp.ledger import shared\nfrom vp.source_gate import",1)
p.write_text(s,encoding="utf-8",newline="\n")

p=Path("tests/script_eval/README.md"); s=p.read_text(encoding="utf-8")
sub('''## The test for at most $1.00
''','''**The model and the code are reported apart.** `caught_share` is what the whole check catches. `model_alone` is
what the model said before code overruled it, so a miss by the model stays visible even when code repairs it.
The free tests use replies written by hand. They cannot show whether `gpt-4o` catches false sentences; only
the paid run can.

An unusable reply accepts nothing, is listed, and means the run has not passed. The result is saved after every group.

## The test for at most $1.00
''')
p.write_text(s,encoding="utf-8",newline="\n")
