"""Free: what OpenRouter has really charged on this account so far. Read it before and after a run.

uv run --directory E:/content-engine/work/platform python E:/content-engine/coordination/first_video/openrouter_total.py
"""

import json
import urllib.request
from pathlib import Path

lines = Path("E:/content-engine/keys/keys.env").read_text(encoding="utf-8-sig").splitlines()
key = next(
    line.split("=", 1)[1].strip().strip("\"'")
    for line in lines
    if line.strip().startswith("OPENROUTER_API_KEY=")
)
request = urllib.request.Request(
    "https://openrouter.ai/api/v1/credits",
    headers={"Authorization": "Bearer " + key, "User-Agent": "content-engine/1.0"},
)
data = json.loads(urllib.request.urlopen(request, timeout=20).read())["data"]
print(f"total {data['total_credits']}  used {data['total_usage']:.4f}  left {data['total_credits'] - data['total_usage']:.4f}")
