from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw
    s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("tests/test_r7_verification_e2e.py",('''                            "source_ids": [chosen_src],
                            "note": f"Verified against source {chosen_src}",
''','''                            "source_ids": [chosen_src],
                            "quote": saved_text[chosen_src],
                            "note": f"Verified against source {chosen_src}",
'''),('''                claim_matches = re.findall(r"\\[(c\\d+)\\]\\s*([^\\n]+)", user_msg)
                if not claim_matches:
                    claim_matches = [("c1", "مشرق وسطی میں تیل کی فراہمی")]
''','''                saved_text = dict(
                    re.findall(r\'- \\[(src_[a-f0-9]+)\\].*?"""\\n\\s*(.*?)\\n\\s*"""\', user_msg, re.DOTALL)
                )
                claim_matches = re.findall(r"\\[(c\\d+)\\]\\s*([^\\n]+)", user_msg)
                if not claim_matches:
                    claim_matches = [("c1", "مشرق وسطی میں تیل کی فراہمی")]
'''))
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
s=s.replace('''        ("۱٬۵۰۰ روپے", {"1500"}),''','''        ("۱٬۵۰۰ روپے", {"1500"}),  # noqa: RUF001''')
p.write_text(s,encoding="utf-8",newline="\n")
