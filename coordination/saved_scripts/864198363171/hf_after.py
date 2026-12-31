import datetime
from huggingface_hub import HfApi
a = HfApi(); w = a.whoami(); au = w.get("auth", {})
print("name:", w.get("name"), "| pro:", w.get("isPro"), "| can pay:", w.get("canPay"), "| login type:", au.get("type"), "| ends:", au.get("expiresAt"))
for kind in ("model", "dataset"):
    f = a.list_models if kind == "model" else a.list_datasets
    r = list(f(author=w["name"], limit=20))
    print(kind + "s:", len(r), "private:", sum(bool(x.private) for x in r))
