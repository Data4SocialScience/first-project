from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:90]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/pipeline.py",('''            stage_params = {
''','''            stage_params = {
                # The saved brief keeps only 80 characters of what the client asked for.
                "request": str(brief.get("topic") or ""),
'''))
edit("src/vp/scripting/adapters.py",('''            "request": str(data.get("topic") or data.get("title") or ""),
''','''            "request": str(request.params["request"]),
'''))
