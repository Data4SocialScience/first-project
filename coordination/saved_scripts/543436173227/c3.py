from pathlib import Path
import textwrap
p=Path("src/vp/pipeline.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
i=s.index('''                        claims_list = [
                            getattr(c, "statement", "") or getattr(c, "claim_id", "")
                            for c in final_unsupported
                        ]
                        claims_str'''); j=s.index("                        # A refused sentence always stops the run",i)
print(s[i-120:j])
k=s.index("                            claim_rows = []\n",j); e=s.index("                        else:\n",k); f=s.index("        review_res = self._run(\n",e)
body=s[k:e]
body="".join((line[4:] if line.strip() else line) for line in body.splitlines(True))
s=s[:i]+"                        # A refused sentence always stops the run; strict_checks is about length.\n"+body+"\n"+s[f:]
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
p=Path("src/vp/scripting/adapters.py"); s=p.read_text(encoding="utf-8")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:80]); s=s.replace(a,b)
sub("from vp.providers.config import get_provider_config\nfrom vp.providers.http import ProviderHTTPClient\nfrom vp.providers.m1_backend import chat_completion, resolve_m1_provider, text_client\n","")
sub("``script_stage_evidence``: no model. It compares the saved verdicts with the saved pages.\n","``script_stage_evidence``: no model. It compares the saved verdicts with the saved pages.\n\n``vp.providers`` registers these adapters, so provider code is imported where it is used.\n")
sub("        self._client: ProviderHTTPClient\n        self._client,","        from vp.providers.m1_backend import text_client\n\n        self._client,")
sub("        text, _ = chat_completion(","        from vp.providers.m1_backend import chat_completion\n\n        text, _ = chat_completion(")
sub('''    """Both companies, before the first paid call, so a missing key costs nothing."""
''','''    """Both companies, before the first paid call, so a missing key costs nothing."""
    from vp.providers.m1_backend import resolve_m1_provider

''')
sub("        hosts = [h for name","        from vp.providers.config import get_provider_config\n\n        hosts = [h for name")
p.write_text(s,encoding="utf-8",newline="\n")
