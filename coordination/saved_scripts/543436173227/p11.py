from pathlib import Path
import sys
which=sys.argv[1]
if which=="tests":
    p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
    a="def test_a_known_bad_claim_id_is_refused_without_a_paid_call("; assert s.count(a)==1
    s=s.replace(a,'''def test_a_short_sentence_is_not_hidden_by_a_longer_one_that_says_the_opposite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = "Doctors deny it works."
    _, sent = _review(
        tmp_path,
        monkeypatch,
        [_segment(f"{listed} It works.", sentences=[{"sentence": listed, "claim_id": "claim_1"}])],
        lambda _i, _t: {"status": "unsupported", "source_ids": [], "quote": ""},
    )
    assert sent == [listed, "It works."]


def test_a_claim_with_a_question_behind_it_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "Harvard proved that homework cures anxiety. Surprised?"
    true = "Teachers suggest a quiet place."
    segments = [
        _segment(true),
        {"segment_id": "s2", "text": text, "sentences": [{"sentence": text, "claim_id": ""}]},
    ]
    statuses, sent = _review(
        tmp_path,
        monkeypatch,
        segments,
        lambda _i, said: (
            _supported(TRUE_QUOTE)
            if said == true
            else {"status": "unsupported", "source_ids": [], "quote": ""}
        ),
    )
    assert text in sent
    assert statuses[text] == "unsupported"


'''+a)
else:
    p=Path("src/vp/source_gate.py"); s=p.read_text(encoding="utf-8")
    def sub(a,b):
        global s
        assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
    sub('''    known = [f" {_plain(item['text'])} " for item in kept]
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        plain = _plain(sentence)
        if plain and not any(f" {plain} " in entry for entry in known):
''','''    known = {_plain(part) for item in kept for part in _SENTENCE_END.split(item["text"])}
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        plain = _plain(sentence)
        if plain and plain not in known:
''')
    sub('''    """A question that names no source and holds no number has nothing to compare."""
    return _is_question(text) and not cites and not numbers_in(text)
''','''    """A single question that names no source and holds no number has nothing to compare."""
    alone = len(_SENTENCE_END.split(text.strip())) == 1
    return alone and _is_question(text) and not cites and not numbers_in(text)
''')
p.write_text(s,encoding="utf-8",newline="\n")
