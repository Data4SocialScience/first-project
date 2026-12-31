from pathlib import Path
p=Path("tests/script_eval/fact_check_eval.py"); s=p.read_text(encoding="utf-8")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
sub('''OUTPUT_TOKENS_PER_SENTENCE = 110
''','''OUTPUT_TOKENS_PER_SENTENCE = 110
# One group is one call. A bad reply may cost two more, each at most about 10 cents.
WORST_GROUP_CENTS = 30
''')
sub('default=45)','default=70)')
a=s.index('    start = shared.status('); b=s.index('    report = {"model"')
s=s[:a]+'''    used = 0
    outcomes: list[Outcome] = []
    for group, sentences in load():
        if used + WORST_GROUP_CENTS > args.limit_cents:
            print(f"Stopped at {used} cents, before {group['id']}: the limit is {args.limit_cents}.")
            break
        before = shared.status(400, 300)
        outcomes += check_group(group, sentences, run_id=args.run_id)
        after = shared.status(400, 300)
        # Another session's spending counts here too, and a new UTC day counts as the worst case.
        same_day = after["day_utc"] == before["day_utc"]
        used += after["total_minor"] - before["total_minor"] if same_day else WORST_GROUP_CENTS
'''+s[b:]
sub('''    report["cents"] = shared.status(400, 300)["total_minor"] - start
''','''    report["cents"] = used
''')
sub('''import argparse
import json
''','''import argparse
import io
import json
''')
sub('isinstance(sys.stdout, __import__("io").TextIOWrapper)','isinstance(sys.stdout, io.TextIOWrapper)')
sub('''estimated cost on gpt-4o: {estimate_cents(sizes):.0f} cents (not measured)''','''estimated cost on gpt-4o: {estimate_cents(sizes):.0f} cents (calculated, not measured)''')
p.write_text(s,encoding="utf-8",newline="\n")
