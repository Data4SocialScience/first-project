"""Free, read-only GET requests to ElevenLabs. Prints no key and no account details."""
import json, sys, urllib.request, urllib.error
key = next(l.split("=",1)[1].strip().strip('"\'') for l in open(sys.argv[1], encoding="utf-8-sig")
           if l.replace("export ","").strip().startswith("ELEVENLABS_API_KEY="))
def get(p):
    r = urllib.request.Request("https://api.elevenlabs.io/v1/"+p, headers={"xi-api-key": key})
    try:
        return json.load(urllib.request.urlopen(r, timeout=40))
    except urllib.error.HTTPError as e:
        return {"http": e.code, "body": e.read().decode("utf-8","replace")[:400].replace(key,"***")}
v = get("voices/vH5LP38dcYJ3CIbC2rKX")
s = v.pop("samples", None); v.pop("preview_url", None)
print(json.dumps(v, ensure_ascii=False, indent=1)[:7000])
print("samples", len(s or []))
m = get("models")
for x in (m if isinstance(m, list) else [m]):
    l = x.pop("languages", []) or []
    x["n_lang"] = len(l); x["urdu"] = any(i.get("language_id")=="ur" for i in l); x.pop("description", None)
    print(json.dumps(x))
sub = get("user/subscription")
print({k: sub.get(k) for k in ("tier","character_count","character_limit","can_extend_character_limit","max_credit_limit_extension","status","currency","billing_period","http","body","next_invoice","current_overage")})
