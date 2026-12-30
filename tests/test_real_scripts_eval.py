"""A free rehearsal of the paid comparison of scripts. Every reply is made here."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.m1_helpers import make_ctx
from tests.script_eval import real_scripts
from tests.test_script_stage_connected import PAGES, _reply

OLD_TEXT = (
    "A clay pot has tiny holes and the water leaves slowly through them all day long. "
    "In humid air the effect is weak, and a glazed pot does not cool the water at all. "
)


def _old_reply(system: str, user: str) -> Any:
    sources = list(dict.fromkeys(re.findall(r"src_[0-9a-f]{8,}", user)))
    if "outline" in system[:200].lower() or "JSON outline only" in user:
        points = [{"point": OLD_TEXT, "source_ids": sources[:1]}] * 3
        return {
            key: points if key == "key_points" else {"text": "Why?", "source_ids": sources[:1]}
            for key in ["key_points", "hook", *re.findall(r"\b([a-z_]+)\b(?= ?[,.:(])", system)]
        }
    if "segments" in system or "segments" in user:
        segment = {"text": OLD_TEXT * 2, "source_ids": sources[:1], "claim_id": "claim_1"}
        return {
            "segments": [{**segment, "segment_id": f"s{n}", "kind": "narration"} for n in range(3)]
        }
    ids = list(dict.fromkeys(re.findall(r"\bc\d+\b", user)))
    return [{"claim_id": name, "status": "unsupported", "note": "not there"} for name in ids]


def _service(request: httpx.Request) -> httpx.Response:
    if request.method == "GET":
        text = PAGES["p1" if "one" in str(request.url) else "p2"]
        page = f"<html><body><article><p>{' '.join([text] * 6)}</p></article></body></html>"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=page)
    body = json.loads(request.content)
    usage = {"cost": 0.004}
    if request.url.path.endswith("/responses"):
        cited = [
            {"type": "url_citation", "url": url, "title": "Pots"}
            for url in ("https://one.example/pots", "https://two.example.org/pots")
        ]
        content = [{"type": "output_text", "text": "pots", "annotations": cited}]
        output = [{"type": "message", "content": content}]
        return httpx.Response(200, json={"model": body["model"], "output": output, "usage": usage})
    system, user = (m["content"] for m in body["messages"])
    old_check = system.startswith("You are a strict") and "Script items:" not in user
    reply = {"items": []} if old_check else _reply(system, user)
    if reply == {"items": []} and not system.startswith("Read this script aloud"):
        reply = _old_reply(system, user)
    for card in reply.get("cards", []) if isinstance(reply, dict) else []:
        ids = re.findall(r"^\[(src_\w+)\]", user, re.M)
        card["source_id"] = ids[0 if card["source_id"] == "p1" else 1]
    choices = [{"message": {"content": json.dumps(reply)}}]
    return httpx.Response(200, json={"model": body["model"], "choices": choices, "usage": usage})


@pytest.fixture
def approved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    make_ctx(tmp_path, "run_eval", httpx.MockTransport(_service), monkeypatch)
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("VP_M1_MODEL", real_scripts.LUNA)
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    english = {**real_scripts.TOPICS["ai_en"], "topic": "Why a clay pot cools water"}
    monkeypatch.setattr(real_scripts, "TOPICS", {"pots": english})
    return tmp_path / "out"


def test_the_whole_comparison_runs_and_hides_who_wrote_what(approved: Path) -> None:
    log = real_scripts.run("run_eval", approved, 95, httpx.MockTransport(_service))
    assert log["failed"] == {}
    key = json.loads((approved / "key.json").read_text(encoding="utf-8"))
    assert {row["written_by"] for row in key.values()} == set(real_scripts.WRITERS)
    page = (approved / "scripts.md").read_text(encoding="utf-8")
    assert not re.search(r"new_|old_|gpt|luna|sol\b", page)
    names = [c["checker"] for c in log["checkers"]]
    assert names == [*real_scripts.CHECKERS, "both must agree"]
    assert log["cents_together"] == sum(log["cents"].values()) > 0


def test_it_stops_before_a_step_that_could_pass_the_limit(approved: Path) -> None:
    log = real_scripts.run("run_eval", approved, 40, httpx.MockTransport(_service))
    assert log["cents_together"] <= 40
    assert any(note.startswith("not started") for note in log["failed"].values())


def test_the_urdu_test_compares_only_the_two_ways(
    approved: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pots = real_scripts.TOPICS["pots"]
    monkeypatch.setattr(real_scripts, "SPOKEN_TOPICS", {"one": pots, "two": pots})
    log = real_scripts.run(
        "run_eval", approved, 95, httpx.MockTransport(_service), spoken_urdu=True
    )
    assert log["failed"] == {} and log["checkers"] == []
    key = json.loads((approved / "key.json").read_text(encoding="utf-8"))
    assert sorted(row["written_by"] for row in key.values()) == ["new_luna"] * 2 + ["old_luna"] * 2
    assert all(row["spoken_counts"]["words"] > 0 for row in key.values())
    # The counts would give away who wrote what, so the reader does not see them.
    assert "words" not in (approved / "scripts.md").read_text(encoding="utf-8")


def test_the_urdu_test_changes_nothing_but_the_way() -> None:
    models = {real_scripts.WRITERS[name][1] for name in real_scripts.SPOKEN_WRITERS}
    assert models == {real_scripts.LUNA}
    assert {brief["language"] for brief in real_scripts.SPOKEN_TOPICS.values()} == {"ur"}


def test_two_checkers_together_refuse_what_either_refuses() -> None:
    _, sentences = real_scripts.load()[0]
    ok = [real_scripts.Outcome(s, True, "") for s in sentences]
    strict = [real_scripts.Outcome(s, s.should_pass, "no") for s in sentences]
    together = real_scripts.both_together([(ok, []), (strict, [])])
    assert together["caught_share"] == 1.0
    assert together["true_refused_share"] == 0.0
    assert real_scripts.both_together([(ok, []), (ok, ["g1"])])["passed"] is False


def test_each_language_is_planned_at_the_speed_of_a_real_video() -> None:
    assert real_scripts.rate("ur") == 13.5
    assert real_scripts.rate("en") == 16.0
