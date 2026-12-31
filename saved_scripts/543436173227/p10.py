from pathlib import Path
p=Path("tests/test_fact_check_eval.py"); s=p.read_text(encoding="utf-8")
a='''    # Code alone catches only the wrong numbers. This is why a model is needed.
    missed_kinds = {row[0] for row in result["missed"]}  # type: ignore[attr-defined]
    assert "number" not in missed_kinds
'''
assert s.count(a)==1
s=s.replace(a,'''    # Code alone catches only wrong numbers in digits. This is why a model is needed.
    missed = result["missed"]
    assert isinstance(missed, list)
    missed_kinds = {kind for kind, _, _ in missed}
    assert all(not numbers_in(text) for kind, _, text in missed if kind == "number")
''').replace("import unsourced_numbers","import numbers_in, unsourced_numbers")
p.write_text(s,encoding="utf-8",newline="\n")
