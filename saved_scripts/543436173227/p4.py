from pathlib import Path
def sub(s,a,b,n=1):
    assert s.count(a)==n,(s.count(a),a[:80]); return s.replace(a,b)
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw
    s=raw.replace("\r\n","\n")
    for a,b in pairs: s=sub(s,a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/providers/ollama.py",
('''    extra = _inventable_tokens(statement) - _inventable_tokens(cited)
    if extra:
        return "unsupported"
    return "supported"
''','''    links = {t for t in _inventable_tokens(statement) if re.search(r"[a-z]", t)}
    if numbers_in(statement) - numbers_in(cited) or links - _inventable_tokens(cited):
        return "unsupported"
    return "supported"
'''),
('''    """Classify a marketing claim against offer facts without an LLM."""''',
'''    """Free first look at a marketing claim. Only ``unsupported`` is a final answer.

    It sees new figures and links. It cannot see an invented promise, so the evidence
    review still compares every other sentence with the offer facts.
    """'''),
('''    UNCHECKED,
    overrule_verdict,''','''    UNCHECKED,
    numbers_in,
    overrule_verdict,'''),
('''                            "Adds a figure or URL that is not in the cited offer fact",''',
'''                            "Adds a figure or link that is not in the cited offer fact, "
                            "or cites an offer fact that does not exist",'''),
)
edit("tests/test_m1_fail_early.py",
('def test_claim_review_maps_ids_and_leaves_questions_as_opinion() -> None:','def test_claim_review_never_supports_by_id_and_leaves_questions_as_opinion() -> None:'),
('["supported", "opinion", "unsupported"]','["unchecked", "opinion", "unsupported"]'))
edit("tests/test_r6_production_profile.py",
('''                "publication_date": "2026-10-10",
                "note": "Verified by Reuters coverage",
''','''                "publication_date": "2026-10-10",
                "quote": "Crude oil rose 3% on Friday because of the conflict in the Middle East",
                "note": "Verified by Reuters coverage",
'''),
('''                "title": "Middle East Oil Prices Rise",
                "publisher": "Reuters",
                "content_sha256": "abc123sha",
''','''                "title": "Middle East Oil Prices Rise",
                "publisher": "Reuters",
                "content_sha256": "abc123sha",
                "content": "Crude oil rose 3% on Friday because of the conflict in the Middle East.",
'''))
edit("tests/test_r13_b1_script_length.py",
('def test_marketing_offer_facts_are_classified_without_a_model_call(','def test_marketing_sentences_are_compared_with_the_offer_facts('),
('''        requests_received.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(500, json={"error": "no model call expected"})

    ctx = _make_ctx(tmp_path, "run_ev_offer"''','''        requests_received.append(json.loads(request.content.decode("utf-8")))
        reply = [
            {
                "claim_id": "c1",
                "status": "supported",
                "source_ids": ["src_offer_1"],
                "quote": "The first box is sent free.",
            },
            {"claim_id": "c2", "status": "opinion", "source_ids": [], "quote": ""},
        ]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = _make_ctx(tmp_path, "run_ev_offer"'''),
('''    assert requests_received == []
    by_status = {str(c.status): c.statement for c in res["claim_map"]}
''','''    assert len(requests_received) == 1
    prompt = requests_received[0]["messages"][-1]["content"]
    assert "The first box is sent free." in prompt
    assert "without paying for the first box" in prompt
    assert "Special flavours just for you" in prompt
    by_status = {str(c.status): c.statement for c in res["claim_map"]}
'''))
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
s=sub(s,'''# --- Splitting ---''','''def test_urdu_digits_match_the_same_number_in_the_offer() -> None:
    facts = {"src_offer_1": {"content": "Cleaning costs 1,500 rupees, with 10% off in January."}}
    for text, expected in (
        ("صفائی صرف ۱۵۰۰ روپے میں، جنوری میں ۱۰ فیصد کم۔", "supported"),  # noqa: RUF001
        ("صفائی صرف ۱۲۰۰ روپے میں۔", "unsupported"),  # noqa: RUF001
    ):
        claim = {"statement": text, "source_ids": ["src_offer_1"]}
        assert classify_offer_fact_claim(claim, facts) == expected


# --- Splitting ---''')
s=sub(s,"import OllamaCloudEvidenceReview, extract_atomic_claims","import (\n    OllamaCloudEvidenceReview,\n    classify_offer_fact_claim,\n    extract_atomic_claims,\n)")
p.write_text(s,encoding="utf-8",newline="\n")
