from pathlib import Path
p=Path("src/vp/providers/ollama.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
a='''        claims_summary = "\\n".join(
            f"- [{c['claim_id']}] {c['statement']}" for c in claims_to_review
        )
'''
assert s.count(a)==1
s=s.replace(a,'''        # Splitting removes the question mark, and without it a question reads as a claim.
        claims_summary = "\\n".join(
            f"- [{c['claim_id']}] {c['statement']}"
            + ("?" if is_question(c.get("sentence")) and not is_question(c["statement"]) else "")
            for c in claims_to_review
        )
''')
s=s.replace("    extract_source_claims,\n    numbers_in,","    extract_source_claims,\n    is_question,\n    numbers_in,",1) if "    extract_source_claims,\n    numbers_in," in s else s.replace("from vp.source_gate import (\n    UNCHECKED,\n","from vp.source_gate import (\n    UNCHECKED,\n    is_question,\n",1)
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
p=Path("src/vp/source_gate.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
s=s.replace('def _is_question(text: str) -> bool:\n    stripped = text.strip()','def is_question(text: str | None) -> bool:\n    stripped = (text or "").strip()').replace("_is_question(","is_question(")
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
assert s.count('for families."] * 16)')==1; s=s.replace('for families."] * 16)','for families."] * 12)')
p.write_text(s,encoding="utf-8",newline="\n")
