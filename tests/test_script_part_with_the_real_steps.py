"""The script part with the main profile and its real steps; only the network is made up.

It replays what stopped test video 1 twice on 28 December 2026: a sentence that is refused
because it claims an order, a draft that is too long, and an editor who says no at first.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.script_eval import script_part

from vp.providers.http import ProviderHTTPClient

MODEL = "openai/gpt-6-luna"
PAGES = {
    "https://health.example.com/ai": "Hospitals use artificial intelligence to read patient "
    "scans, and doctors say the programs help them recognise signs of disease earlier.",
    "https://schools.example.org/ai": "Pupils can learn at their own speed with artificial "
    "intelligence while teachers give more attention to children who need help.",
    "https://work.example.net/ai": "In offices and factories machines carry out many tasks. Some "
    "old jobs shrink while the need for new skills grows, and experts warn about personal data.",
}
FIRST = "پہلا قدم ہسپتال ہے۔"  # noqa: RUF001
CLOSING = "اس لیے فائدے کے ساتھ خطرے کو بھی دیکھنا ضروری ہے۔"  # noqa: RUF001
PARTS = [
    "کیا مصنوعی ذہانت ہماری زندگی بدل رہی ہے؟",
    "مختصر جواب یہ ہے کہ وہ علاج، تعلیم اور کام کو بدل رہی ہے، مگر اس کے خطرے بھی ہیں۔ سوال یہ ہے کہ فائدہ کس کو ہوگا اور نقصان کس کو۔",  # noqa: RUF001
    "ہسپتالوں میں پروگرام مریضوں کی تصاویر پڑھتے ہیں۔ ڈاکٹر کہتے ہیں کہ بیماری کی علامات جلد پہچانی جاتی ہیں۔ یوں مریض کا علاج پہلے شروع ہو سکتا ہے اور ڈاکٹر کا وقت بھی بچتا ہے۔",  # noqa: RUF001
    "سکولوں میں بچے اپنی رفتار سے سیکھ سکتے ہیں۔ استاد کمزور بچوں پر زیادہ توجہ دے سکتے ہیں۔ جو بچہ پیچھے رہ جائے، اسے وہی سبق دوبارہ مل سکتا ہے۔",  # noqa: RUF001
    "دفتروں اور کارخانوں میں مشینیں بہت سے کام خود کرتی ہیں۔ کچھ پرانی نوکریاں کم ہوتی ہیں۔ نئے ہنر کی ضرورت بڑھتی ہے۔ جو سیکھتا رہے گا، وہ آگے رہے گا۔",  # noqa: RUF001
    f"ماہرین ذاتی معلومات کے بارے میں خبردار کرتے ہیں۔ {CLOSING}",  # noqa: RUF001
]
EXTRA = "ڈاکٹر، استاد اور مزدور سب اس تبدیلی کو محسوس کر رہے ہیں۔"  # noqa: RUF001
REASON = "The closing part repeats the opening."


def _script(*parts: str, ids: list[str], claims: list[str]) -> dict[str, Any]:
    return {
        "segments": [
            {
                "segment_id": f"seg_{n}",
                "text": text,
                "target_duration_s": 10.0,
                "source_ids": ids[:1],
                "is_opinion": False,
                "claim_id": claims[0] if claims else "",
                "visuals": ["doctor", "classroom", "factory", "office desk"],
            }
            for n, text in enumerate(parts, start=1)
        ]
    }


class _Models:
    def __init__(self, stubborn: bool) -> None:
        self.stubborn = stubborn
        self.asked: list[tuple[str, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in PAGES:
            page = f"<html><body><article><p>{' '.join([PAGES[url]] * 4)}</p></article></body></html>"
            return httpx.Response(200, headers={"content-type": "text/html"}, text=page)
        assert request.url.host == "openrouter.ai", f"nothing else may be called: {url}"
        usage = {"prompt_tokens": 2000, "completion_tokens": 500, "cost": 0.002}
        if url.endswith("/responses"):
            self.asked.append(("search", request.content.decode("utf-8")))
            cited = [{"type": "url_citation", "url": page, "title": "AI"} for page in PAGES]
            content = [{"type": "output_text", "text": "AI in society", "annotations": cited}]
            output = [{"type": "message", "content": content}]
            return httpx.Response(200, json={"model": MODEL, "output": output, "usage": usage})
        system, user = (m["content"] for m in json.loads(request.content)["messages"])
        step, answer = self.answer(system, user)
        self.asked.append((step, user))
        choices = [{"message": {"content": json.dumps(answer, ensure_ascii=False)}}]
        return httpx.Response(200, json={"model": MODEL, "choices": choices, "usage": usage})

    def answer(self, system: str, user: str) -> tuple[str, Any]:
        ids = list(dict.fromkeys(re.findall(r"\[(src_[0-9a-f]+)\]", user)))
        claims = re.findall(r"^- \[(claim_\d+)\]", user, re.M)
        if system.startswith("Build "):
            points = [{"point": str(n), "source_ids": ids[:1]} for n in range(3)]
            return "outline", {"hook": "?", "key_points": points, "takeaway": CLOSING}
        if "expert scriptwriter" in system:
            # The first draft claims an order and is far too long, as on 28 December.
            opened = [*PARTS[:2], f"{FIRST} {PARTS[2]}", *PARTS[3:]]
            if "SCRIPT LENGTH REPAIR" in user:
                return "shorten", _script(*opened, ids=ids, claims=claims)
            if "The editor read this script" in user:
                better = [*PARTS[:4], PARTS[4], f"{EXTRA} {CLOSING}"]
                return "improve", _script(*better, ids=ids, claims=claims)
            if "SCRIPT REPAIR INSTRUCTION" in user:
                # Asked to repair one sentence, it rewrites everything.
                rewritten = [f"{EXTRA} {EXTRA}" for _ in PARTS]
                rewritten[2] = PARTS[2]
                return "repair", _script(*rewritten, ids=ids, claims=claims)
            long = [f"{part} {EXTRA} {EXTRA}" for part in opened]
            return "write", _script(*long, ids=ids, claims=claims)
        if "strict fact checker" in system:
            source = dict(re.findall(r'- \[(src_[0-9a-f]+)\].*?"""\s*(.*?)\s*"""', user, re.S))
            name, body = next(iter(source.items()))
            quote = " ".join(body.split()[:8])
            rows = re.findall(r"^- \[(c\d+)\] (.*)$", user.split("Factual Claims:")[1], re.M)
            return "check", [
                {"claim_id": row, "status": "unsupported", "source_ids": [], "quote": ""}
                if text.strip() in FIRST
                else {"claim_id": row, "status": "supported", "source_ids": [name], "quote": quote}
                for row, text in rows
            ]
        if "editorial review expert" in system:
            text = user.split("=== CLAIM MAP")[0]
            yes = EXTRA in text and not self.stubborn
            scores = ("hook", "clarity", "spoken_naturalness", "neutrality", "structure")
            return "review", {
                "verdict": "approve" if yes else "reject",
                "reasons": [] if yes else [REASON],
                "scores": dict.fromkeys(scores, 8 if yes else 5),
            }
        return "shots", {
            "scenes": [
                {
                    "scene_id": f"scene_{n}",
                    "script_segment_ids": [f"seg_{n}"],
                    "visual_source": "stock",
                    "visual_query": subject,
                    "main_subject": subject,
                    "visual_queries": [subject, f"{subject} people"],
                    "alternates": ["office desk", "city street"],
                    "sentence": part,
                    "shot_size": "medium",
                    "exclude_terms": [],
                    "reason": "representational",
                }
                for n, (subject, part) in enumerate(
                    zip(
                        ("phone", "doctor", "nurse", "pupil", "robot", "laptop"), PARTS, strict=True
                    ),
                    start=1,
                )
            ]
        }


def _go(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stubborn: bool) -> tuple[Any, _Models]:
    models = _Models(stubborn)
    init = ProviderHTTPClient.__init__

    def without_network(own: Any, *args: Any, **kwargs: Any) -> None:
        init(own, *args, **{**kwargs, "transport": httpx.MockTransport(models)})

    monkeypatch.setattr(ProviderHTTPClient, "__init__", without_network)
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    approval = {
        "provider": script_part.PROFILE,
        "max_budget_minor": 100,
        "currency": "USD",
        "purpose": "free rehearsal",
        "approved_by": "test",
        "expires_at": "2099-01-01T00:00:00Z",
    }
    (approvals / "script_part_test.json").write_text(json.dumps(approval), encoding="utf-8")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OPENROUTER_API_KEY", "stand-in")
    for name in ("VP_M1_PROVIDER", "VP_M1_MODEL", "VP_SCRIPT_STAGE"):
        monkeypatch.setenv(name, "")
    return script_part.run("script_part_test", tmp_path / "out", "ur"), models


def test_what_stopped_the_first_video_is_repaired_on_the_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log, models = _go(tmp_path, monkeypatch, stubborn=False)
    steps = [step for step, _ in models.asked]
    assert log["result"] == "waiting_approval", (log, steps)
    assert "shorten" in steps, "a far too long draft goes back to the writer"
    assert steps.count("review") == 2 and steps.count("improve") == 1
    first_read, last_read = (user for step, user in models.asked if step == "review")
    assert FIRST not in first_read and CLOSING in first_read
    assert PARTS[3] in first_read, "the parts that nobody refused stayed word for word"
    assert script_part.TOPIC in first_read
    improve = next(user for step, user in models.asked if step == "improve")
    assert REASON in improve and "structure 5/10" in improve
    assert steps.index("improve") < len(steps) - 1 - steps[::-1].index("check"), "checked again"
    spoken = (tmp_path / "out" / "script.md").read_text(encoding="utf-8")
    assert EXTRA in spoken and CLOSING in spoken and EXTRA in last_read
    assert 0 < log["cents_booked"] <= 25


def test_an_editor_who_never_agrees_still_stops_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log, models = _go(tmp_path, monkeypatch, stubborn=True)
    steps = [step for step, _ in models.asked]
    assert "Editorial script review rejected" in log["result"] and REASON in log["result"]
    assert "shots" not in steps
    assert steps.count("improve") == 2
