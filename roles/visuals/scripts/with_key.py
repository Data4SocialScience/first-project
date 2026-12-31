"""Runs scripts/visual_eval.py with one key in this process only. Never prints the key."""
import io, os, runpy, sys, traceback
NAME = "OPENROUTER_API_KEY"
found = []
with open("E:/content-engine/keys/keys.env", encoding="utf-8-sig") as f:
    for line in f:
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and name.strip() == NAME:
            found.append(value.strip().strip("\"'"))
if len(found) != 1 or not found[0]:
    sys.exit(f"{NAME}: expected one non-empty entry, found {len(found)}")
key = found[0]
class Clean(io.TextIOBase):
    def __init__(self, out): self.out = out
    def write(self, text): self.out.write(text.replace(key, "[key]")); return len(text)
    def flush(self): self.out.flush()
sys.stdout, sys.stderr = Clean(sys.stdout), Clean(sys.stderr)
os.environ[NAME] = key
os.environ["VP_NETWORK_POLICY"] = "allow_listed"
os.environ["VP_RUN_APPROVALS_DIR"] = "E:/content-engine/coordination/approvals"
script = "scripts/visual_eval.py"
sys.argv = [script, *sys.argv[1:]]
sys.path.insert(0, os.getcwd())
code = 0
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else (print(exc.code) or 1) if exc.code else 0
except BaseException:
    traceback.print_exc(); code = 1
sys.stdout.flush(); sys.stderr.flush()
os._exit(code)
