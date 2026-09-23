"""Local mock provider server (M4 tests).

A real ASGI application exercised through httpx's ASGITransport — genuine
HTTP request/response round-trips at the adapter boundary with zero external
network. Endpoints mirror the external providers' shapes: OpenAI-compatible
chat, TTS with timestamps, stock search/download, async generation
submit/status/fetch (including a reconciliation "lost" case).
"""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from fastapi import FastAPI, Request, Response

from vp.hashing import sha256_hex

app = FastAPI()


@app.post("/v1/chat/completions")
async def chat(req: Request) -> Response:
    body = await req.json()
    content = json.dumps(
        {
            "sources": [{"url": "mock://source-1", "title": "Mock source", "publisher": "mock"}],
            "summary": f"mock research for: {body['messages'][-1]['content'][:40]}",
        }
    )
    return Response(
        json.dumps(
            {
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"total_tokens": 42},
            }
        ),
        media_type="application/json",
        headers={"x-request-id": "mock_req_" + hashlib.sha256(content.encode()).hexdigest()[:8]},
    )


@app.post("/v1/tts/with-timestamps")
async def tts(req: Request) -> Response:
    body = await req.json()
    words = body["text"].split()[:8]
    timings = [
        {"word": w, "start_s": round(i * 0.4, 3), "end_s": round(i * 0.4 + 0.35, 3)}
        for i, w in enumerate(words)
    ]
    wav = base64.b64encode(b"RIFFmock-audio").decode()
    return Response(
        json.dumps(
            {"audio_base64": wav, "word_timings": timings, "alignment": {"provider": "mock"}}
        ),
        media_type="application/json",
        headers={"x-request-id": "mock_tts_1"},
    )


@app.get("/stock/search")
async def stock_search(q: str) -> Response:
    return Response(
        json.dumps(
            {
                "results": [
                    {
                        "id": f"clip_{abs(hash(q)) % 1000}",
                        "licence_type": "royalty-free (mock)",
                        "attribution_required": False,
                        "duration_s": 5.0,
                        "download_path": f"/stock/download/{abs(hash(q)) % 1000}",
                    }
                ]
            }
        ),
        media_type="application/json",
    )


@app.get("/stock/download/{clip_id}")
async def stock_download(clip_id: str) -> Response:
    data = f"mock-clip-bytes-{clip_id}".encode()
    return Response(data, media_type="video/mp4")


_GEN_JOBS: dict[str, dict[str, Any]] = {}


@app.post("/gen/submit")
async def gen_submit(req: Request) -> Response:
    body = await req.json()
    job_id = "gen_" + sha256_hex(json.dumps(body, sort_keys=True).encode())[:10]
    if job_id not in _GEN_JOBS:
        _GEN_JOBS[job_id] = {"state": "done", "prompt": body.get("prompt", "")}
    return Response(
        json.dumps({"job_id": job_id, "provider_request_id": f"preq_{job_id}"}),
        media_type="application/json",
    )


@app.get("/gen/status/{job_id}")
async def gen_status(job_id: str) -> Response:
    state = _GEN_JOBS.get(job_id, {}).get("state", "lost")
    return Response(json.dumps({"state": state}), media_type="application/json")


@app.get("/gen/fetch/{job_id}")
async def gen_fetch(job_id: str) -> Response:
    prompt = _GEN_JOBS.get(job_id, {}).get("prompt", "")
    data = f"mock-generated-video:{prompt[:32]}".encode()
    return Response(data, media_type="video/mp4")
