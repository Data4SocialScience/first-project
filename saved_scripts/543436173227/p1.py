from pathlib import Path
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
a=s.index("def _claims_in("); b=s.index("def _supported(")
s=s[:a]+'''def _claims_in(prompt: str) -> list[tuple[str, str]]:
    return re.findall(r"^- \\[(c\\w+)\\] (.*)$", prompt, re.MULTILINE)


'''+s[b:]
s=s.replace("import json\nfrom collections","import json\nimport re\nfrom collections")
p.write_text(s,encoding="utf-8",newline="\n")
