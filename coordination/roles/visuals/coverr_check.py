"""Three free Coverr searches and one clip. Loads one key into this process; never prints it.

Needs a run approval (provider "coverr"), like every live call. From work\\visuals:
    .venv/Scripts/python.exe E:/content-engine/coordination/roles/visuals/coverr_check.py <empty folder> <run id>
"""
import json, os, sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
out = Path(sys.argv[1]); RUN = sys.argv[2]; sys.path.insert(0, "src")
found = []
for line in open("E:/content-engine/keys/keys.env", encoding="utf-8-sig"):
    name, sep, value = line.strip().removeprefix("export ").partition("=")
    if sep and name.strip() == "COVERR_API_KEY": found.append(value.strip().strip("\"'"))
if len(found) != 1 or not found[0]: sys.exit(f"expected one key, found {len(found)}")
key = found[0]
def say(*parts): print(" ".join(str(p) for p in parts).replace(key, "[key]"))
os.environ["VP_NETWORK_POLICY"] = "allow_listed"
os.environ["VP_RUN_APPROVALS_DIR"] = "E:/content-engine/coordination/approvals"
from vp.providers import coverr
client = coverr.coverr_client(RUN)
raw_pages = []
class Spy:
    def request_json(self, *a, **k):
        body, call = client.request_json(*a, **k); raw_pages.append(body); return body, call
best = None
for query, aspect in (("herbs", "16:9"), ("morning walk", "16:9"), ("pouring coffee", "9:16")):
    n = len(raw_pages)
    try: hits = coverr.search_coverr(Spy(), key, query, aspect)
    except Exception as exc: say(query, "FAILED", type(exc).__name__, exc); continue
    if len(raw_pages) == n: say(query, aspect, "no answer (refused or broken)"); continue
    body = raw_pages[-1]; items = body.get("hits") or []
    say(query, aspect, "| total", body.get("total"), "| on page", len(items), "| usable", len(hits))
    if items:
        i = items[0]
        say("  fields:", {k: type(v).__name__ for k, v in i.items()})
        say("  ai:", Counter(str(x.get("is_ai_generated")) for x in items), "premium:", Counter(str(x.get("is_premium")) for x in items), "vertical:", Counter(str(x.get("is_vertical")) for x in items))
        say("  hosts:", Counter(urlsplit(str(u)).hostname for x in items for u in [x.get("thumbnail"), x.get("poster"), *((x.get("urls") or {}).values())] if u))
    for h in hits[:4]: say("  ", h["id"], h["duration"], h["width"], h["height"], h["tags"][:90])
    if hits and best is None: best = hits[0]
if best:
    r = client.request("GET", best["download_url"], estimated_minor=0, provider_id="coverr")
    say("clip", best["id"], "status", r.status, "bytes", len(r.body or b""))
    if r.status == 200 and r.body: (out / "clip.mp4").write_bytes(r.body)
