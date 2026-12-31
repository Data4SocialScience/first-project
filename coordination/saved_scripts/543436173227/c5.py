from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:90]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/pipeline.py",
('''        max_dur = target_duration_s * (1.0 + tol_pct)
''','''        # A shorter script lowers only the lower limit. A slow voice may still fill the asked length.
        max_dur = float(brief.get("asked_duration_s") or target_duration_s) * (1.0 + tol_pct)
'''),
('''        A person sees the shorter length at approval 1, before the voice is paid. The check
        on the finished voice keeps its limits and compares with this length.
''','''        A person sees the shorter length at approval 1, before the voice is paid. The check
        on the finished voice then allows 15% less than this length, and still never more
        than 15% above what was asked.
'''))
