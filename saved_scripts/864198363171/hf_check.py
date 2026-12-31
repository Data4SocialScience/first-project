import sys, pathlib
from huggingface_hub import HfApi, __version__
print("hub", __version__)
tok = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").strip()
try:
    w = HfApi().whoami(token=tok)
    a = w.get("auth", {})
    print("name:", w.get("name"), "| pro:", w.get("isPro"), "| canPay:", w.get("canPay"), "| orgs:", [o.get("name") for o in w.get("orgs", [])])
    print("auth type:", a.get("type"), "| expires:", a.get("expiresAt"))
    at = a.get("accessToken") or {}
    print("role:", at.get("role"), "| scopes:", a.get("scopes") or at.get("fineGrained"))
except Exception as e:
    r = getattr(e, "response", None)
    print("login check failed:", type(e).__name__, getattr(r, "status_code", ""))
