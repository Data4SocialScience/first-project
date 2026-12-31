from pathlib import Path
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
def sub(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:80]); s=s.replace(a,b)
sub('''    allow_search: bool = True,
) -> tuple[dict[str, str], list[str]]:''','''    allow_search: bool = True,
    call_to_action: str = "",
) -> tuple[dict[str, str], list[str]]:''')
sub('''    script: dict[str, Any] = {"segments": segments}
    if claim_ids:''','''    script: dict[str, Any] = {"segments": segments, "call_to_action": call_to_action}
    if claim_ids:''')
sub('''def test_urdu_digits_match_the_same_number_in_the_offer() -> None:''','''def _closing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    *,
    kind: str = "cta",
    source_ids: tuple[str, ...] = (),
    call_to_action: str = "",
    reply: dict[str, Any] | None = None,
) -> str:
    """The writer marks the line as opinion and the model agrees, unless a reply is given."""
    line = {"text": text, "source_ids": list(source_ids), "is_opinion": True}
    said = reply or {"status": "opinion", "source_ids": [], "quote": ""}
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [{"segment_id": "s9", "kind": kind, **line, "sentences": [line]}],
        lambda _i, _t: said,
        sources=OFFER_SOURCES,
        claim_ids=False,
        allow_search=False,
        call_to_action=call_to_action,
    )
    return "unsupported" if "unsupported" in statuses.values() else "accepted"


INVENTED_OFFERS = [
    "Get 50% off today.",
    "Call now and save 9000 rupees.",
    "Order today, 100% cure guaranteed.",
    "Order today, results guaranteed.",
    "Order today and get half price.",
    "Buy now, your money back if it fails.",
    "Order now, approved by doctors.",
    "Call 0300 1234567 and save 9000 rupees.",
    "Call 0800 78601 500 rupees off today.",
    "Visit fake-shop.com today.",
    "Visit www.fake-shop.com/sale today.",
    "Visit fake-shop dot com today.",
    "Write to help@fake-shop.com today.",
    "آج ہی ۵۰ فیصد رعایت حاصل کریں۔",  # noqa: RUF001
    "آج ہی آرڈر کریں، نتیجے کی گارنٹی ہے۔",  # noqa: RUF001
    "ابھی فون کریں اور ۹۰۰۰ روپے بچائیں۔",  # noqa: RUF001
]


@pytest.mark.parametrize("text", INVENTED_OFFERS)
@pytest.mark.parametrize("kind", ["cta", "narration"])
@pytest.mark.parametrize("source_ids", [(), ("src_offer_2",)])
def test_an_invented_offer_is_refused_in_the_closing_line_too(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    kind: str,
    source_ids: tuple[str, ...],
) -> None:
    got = _closing(tmp_path, monkeypatch, text, kind=kind, source_ids=source_ids)
    assert got == "unsupported"


@pytest.mark.parametrize("text", ["Our app is approved by doctors.", "Success is guaranteed."])
def test_a_real_quote_about_something_else_does_not_carry_a_promise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    reply = _supported("The first month is free.", "src_offer_2")
    assert _closing(tmp_path, monkeypatch, text, kind="narration", reply=reply) == "unsupported"


@pytest.mark.parametrize(
    "text",
    [
        "Start planning today.",
        "Feel free to call us.",
        "Try the first month free.",
        "پہلا مہینہ مفت آزمائیں۔",  # noqa: RUF001
        "Call 0300 1234567 today.",
        "Call +92 300 1234567 today.",
        "Call 111-222-333 today.",
        "آج ہی ۰۳۰۰ ۱۲۳۴۵۶۷ پر فون کریں۔",  # noqa: RUF001
    ],
)
def test_an_honest_closing_line_still_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    assert _closing(tmp_path, monkeypatch, text) == "accepted"


@pytest.mark.parametrize("source_ids", [(), ("src_offer_2",)])
def test_the_clients_own_call_to_action_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source_ids: tuple[str, ...]
) -> None:
    own = "Get 20% off at https://www.example.com/noor this week, money-back guarantee"
    for text, expected in (
        ("Get 20% off this week at example.com/noor.", "accepted"),
        ("Your money back, guaranteed.", "accepted"),
        ("Visit example.com today.", "accepted"),
        ("Get 30% off this week.", "unsupported"),
        ("Visit example.com/other today.", "unsupported"),
    ):
        got = _closing(
            tmp_path, monkeypatch, text, source_ids=source_ids, call_to_action=own
        )
        assert (text, got) == (text, expected)


def test_an_invented_address_is_refused_in_a_news_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "Read more at fake-news.com today."
    statuses, _ = _review(
        tmp_path,
        monkeypatch,
        [_segment(text)],
        lambda _i, _t: {"status": "opinion", "source_ids": [], "quote": ""},
    )
    assert statuses == {text: "unsupported"}


def test_an_uncited_question_goes_to_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden = "Did you know that homework cures anxiety?"
    plain = "How do you start?"
    segments = [
        _segment("Teachers suggest a quiet place."),
        {"segment_id": "s2", "text": hidden, "claim_id": ""},
        {"segment_id": "s3", "text": plain, "claim_id": ""},
    ]
    replies = {
        hidden: {"status": "unsupported", "source_ids": [], "quote": ""},
        plain: {"status": "opinion", "source_ids": [], "quote": ""},
    }
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        segments,
        lambda _i, text: replies.get(text, _supported(TRUE_QUOTE)),
    )
    assert {hidden, plain} <= set(sent)
    assert statuses[hidden] == "unsupported"
    assert statuses[plain] == "opinion"


def test_urdu_digits_match_the_same_number_in_the_offer() -> None:''')
p.write_text(s,encoding="utf-8",newline="\n")
