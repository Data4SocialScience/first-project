from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw
    s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/providers/ollama.py",
('"Sentences to check:\\n"','"Factual Claims:\\n"'),
('''            "- claim_id: string matching the claim ID\\n"
            "- statement: string of the claim statement\\n"
            "- status: one of 'supported', 'conflicting', 'unsupported', 'opinion'\\n"
            "- source_ids: array of source identifiers matching the verified sources (e.g. ['src_1234'])\\n"
            "- quote: for''','''            "- claim_id: string matching the claim ID\\n"
            "- status: one of 'supported', 'conflicting', 'unsupported', 'opinion'\\n"
            "- source_ids: array of source identifiers matching the verified sources (e.g. ['src_1234'])\\n"
            "- quote: for'''))
edit("src/vp/source_gate.py",
('''    ascii_text = re.sub(r"(?<=\\d)[,\\u066c](?=\\d{2,3}(?!\\d))", "", ascii_text)
''','''    ascii_text = _GROUPED.sub(lambda m: re.sub(r"[,\\u066c]", "", m.group()), ascii_text)
'''),
('''_NUMBER = re.compile(r"\\d+(?:\\.\\d+)?")
''','''_NUMBER = re.compile(r"\\d+(?:\\.\\d+)?")
# 1,200,000 and the South Asian 12,00,000, but not the list 10,12,15.
_GROUPED = re.compile(r"(?<!\\d)\\d{1,3}(?:[,\\u066c]\\d{2,3})*[,\\u066c]\\d{3}(?!\\d)")
'''))
edit("tests/test_r11_item4_db_resolution.py",('''                        "note": f"Verified factual claim {cid}",
''','''                        "note": f"Verified factual claim {cid}",
                        "quote": "Solar panels generate clean electricity from sunlight.",
'''))
edit("tests/test_r11_verification_e2e.py",('''                        "note": f"Verified factual claim {cid}",
''','''                        "note": f"Verified factual claim {cid}",
                        "quote": "Pakistan is expanding its solar power capacity rapidly.",
'''))
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
a="# --- Splitting ---"
assert s.count(a)==1
s=s.replace(a,'''@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1,200,000 people", {"1200000"}),
        ("12,00,000 rupees", {"1200000"}),
        ("۱٬۵۰۰ روپے", {"1500"}),
        ("classes 10,12,15", {"10", "12", "15"}),
        ("9.50 and 09", {"9.5", "9"}),
        ("no number", set()),
    ],
)
def test_numbers_are_read_the_same_in_both_scripts(text: str, expected: set[str]) -> None:
    assert numbers_in(text) == expected


'''+a)
s=s.replace("import extract_source_claims, review_script_claims","import extract_source_claims, numbers_in, review_script_claims")
p.write_text(s,encoding="utf-8",newline="\n")
