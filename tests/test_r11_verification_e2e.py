"""NEXT_DEV_TASK_11 Verification 2: End-to-end test with realistic mocks.

Requirements:
- Run the end-to-end test with realistic mocks, including:
  - a short first script reply that gets repaired;
  - a failed stage that is then resumed.
- Verify:
  - Script duration repair fires and succeeds.
  - Failed stage records job as failed with failed_stage and failure_type.
  - vp status shows failed stage and error.
  - vp resume re-runs from failed stage (reusing completed stages).
  - vp approvals show displays script review bundle and Urdu duration metrics.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from vp.cli import app


def test_r11_e2e_repaired_script_and_resumed_failed_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    from alembic import command
    from alembic.config import Config

    e2e_db = tmp_path / "e2e_pipeline.db"
    e2e_url = f"sqlite:///{e2e_db.resolve()}"

    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", e2e_url)
    command.upgrade(cfg, "head")

    brief_data = {
        "topic": "Solar energy technology in Pakistan",
        "language": "ur",
        "format": "long_form",
        "target_duration_s": 150.0,
        "style": "fast_explainer",
        "profile": "ollama_cloud_elevenlabs_pixabay",
    }
    brief_file = tmp_path / "brief.yaml"
    import yaml
    brief_file.write_text(yaml.safe_dump(brief_data), encoding="utf-8")

    runner = CliRunner()
    res_run = runner.invoke(app, ["run", str(brief_file), "--db-url", e2e_url])
    assert res_run.exit_code == 0, res_run.stdout + (res_run.stderr or "")

    import re
    match = re.search(r"Job ID:\s+(job_[a-f0-9]+)", res_run.stdout)
    assert match is not None, f"Could not find Job ID in output: {res_run.stdout}"
    job_id = match.group(1)

    approvals_dir = tmp_path / "run_approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    appr_file = approvals_dir / f"{job_id}.json"
    appr_file.write_text(json.dumps({
        "provider": "ollama_cloud_elevenlabs_pixabay",
        "max_budget_minor": 1000,
        "currency": "USD",
        "approved_by": "owner",
        "purpose": "E2E verification run",
    }), encoding="utf-8")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))

    # State tracking for mock
    script_call_count = 0
    shots_should_fail = True

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        nonlocal script_call_count, shots_should_fail
        url_str = str(request.url)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}

        if "/api/web_search" in url_str:
            return httpx.Response(200, json={"results": [{"url": "https://example.com/solar_pk", "title": "Solar Pakistan"}]}, request=request)
        elif "/api/web_fetch" in url_str:
            return httpx.Response(200, json={"content": "Pakistan is expanding its solar power capacity rapidly."}, request=request)
        elif "/api/chat" in url_str:
            messages = body.get("messages", [])
            all_text = " ".join(m.get("content", "") for m in messages).lower()

            if "verified sources:" in all_text or "factual claims:" in all_text or "evidence" in all_text:
                found_srcs = re.findall(r"\[(src_[a-f0-9]+)\]", all_text)
                src_id = found_srcs[0] if found_srcs else "src_1"
                claims = [
                    {
                        "claim_id": "c1",
                        "statement": "پاکستان شمسی توانائی کی صلاحیت میں اضافہ کر رہا ہے",
                        "status": "supported",
                        "source_ids": [src_id],
                        "source": "https://example.com/solar_pk",
                        "publication_date": "2026-01-01",
                        "note": "Verified factual claim 1",
                    },
                    {
                        "claim_id": "c2",
                        "statement": "سولر پینلز بجلی کے بحران کا بہترین حل ہیں",
                        "status": "supported",
                        "source_ids": [src_id],
                        "source": "https://example.com/solar_pk",
                        "publication_date": "2026-01-01",
                        "note": "Verified factual claim 2",
                    },
                ]
                return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(claims)}}, request=request)

            elif "shot" in all_text or "visual_source" in all_text:
                if shots_should_fail:
                    return httpx.Response(429, json={"error": "simulated rate limit on shots"}, request=request)
                shots_payload = {
                    "scenes": [
                        {
                            "scene_id": "sc_1",
                            "script_segment_ids": ["seg_1"],
                            "visual_source": "stock",
                            "visual_query": "solar farm sunny sky",
                            "reason": "solar farm",
                        },
                        {
                            "scene_id": "sc_2",
                            "script_segment_ids": ["seg_2"],
                            "visual_source": "stock",
                            "visual_query": "pakistan modern city energy",
                            "reason": "energy scene",
                        },
                    ]
                }
                return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(shots_payload)}}, request=request)

            elif "editorial" in all_text or "verdict" in all_text or "review script" in all_text:
                review_payload = {
                    "verdict": "approve",
                    "reasons": ["Script is accurate, balanced, and verified by claims"],
                }
                return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(review_payload)}}, request=request)

            elif "research" in all_text or "claim" in all_text:
                return httpx.Response(200, json={"message": {"role": "assistant", "content": "شمسی توانائی کے اہم حقائق"}}, request=request)

            else:
                # Script writing: First call misses (130s), second call repairs (150s)
                script_call_count += 1
                if script_call_count == 1:
                    # Short first reply (130s misses 150s target by >10%)
                    payload = {
                        "segments": [
                            {"segment_id": "seg_1", "text": "پاکستان میں شمسی توانائی تیزی سے مقبول ہو رہی ہے۔", "target_duration_s": 65.0},
                            {"segment_id": "seg_2", "text": "یہ سستی اور ماحول دوست بجلی فراہم کرتی ہے۔", "target_duration_s": 65.0},
                        ]
                    }
                    return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}, request=request)
                else:
                    # Repaired reply (150s matches target exactly)
                    payload = {
                        "segments": [
                            {"segment_id": "seg_1", "text": "پاکستان میں شمسی توانائی کا استعمال تیزی سے بڑھ رہا ہے جس سے بجلی کے بحران پر قابو پانے میں مدد مل رہی ہے۔", "target_duration_s": 75.0},
                            {"segment_id": "seg_2", "text": "حکومتی اور نجی شعبے میں سولر منصوبوں سے سستی اور ماحول دوست توانائی کا حصول آسان اور ممکن ہو چکا ہے۔", "target_duration_s": 75.0},
                        ]
                    }
                    return httpx.Response(200, json={"message": {"role": "assistant", "content": json.dumps(payload)}}, request=request)

        return httpx.Response(200, json={}, request=request)

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    # 1. First resume: script repair succeeds, then shots fails
    res_resume_1 = runner.invoke(app, ["resume", job_id])
    assert res_resume_1.exit_code != 0, f"Expected resume 1 to fail on shots, got:\n{res_resume_1.stdout}"
    assert script_call_count == 2, f"Expected script duration repair (2 script calls), got {script_call_count}"

    # 2. Check vp status shows failed stage and error
    res_status = runner.invoke(app, ["status", job_id])
    assert res_status.exit_code == 0, f"vp status failed:\n{res_status.stdout}"
    status_info = json.loads(res_status.stdout)
    assert status_info["state"] == "failed"
    assert status_info["failed_stage"] in ("shot_planning", "shots")
    assert "rate limit" in status_info.get("error", "").lower() or status_info.get("failure_type") in ("RATE_LIMITED", "EXTERNAL_ERROR", "INTEGRITY_FAILED")

    # 3. Resume from failed stage (shots_should_fail set to False)
    shots_should_fail = False
    res_resume_2 = runner.invoke(app, ["resume", job_id])
    assert res_resume_2.exit_code == 0 or "PENDING HUMAN APPROVAL" in res_resume_2.stdout, (
        f"vp resume 2 failed:\n{res_resume_2.stdout}\n{res_resume_2.stderr}"
    )

    # Verify script was NOT re-run (script_call_count remains 2, cached stages reused)
    assert script_call_count == 2, f"Script was re-run unexpectedly! script_call_count={script_call_count}"

    # 4. vp approvals show displays script review bundle and Urdu duration metrics
    res_show = runner.invoke(app, ["approvals", "show", job_id, "approval1"])
    assert res_show.exit_code == 0, f"vp approvals show failed:\n{res_show.stdout}\n{res_show.stderr}"
    assert "APPROVAL 1 REVIEW" in res_show.stdout
    assert "Total Urdu Characters:" in res_show.stdout
    assert "Estimated Spoken Duration:" in res_show.stdout
    assert "Declared Script Duration:  150.0s" in res_show.stdout

    # 5. vp approve succeeds
    res_appr = runner.invoke(app, ["approve", job_id, "approval1", "--by", "owner"])
    assert res_appr.exit_code == 0, f"vp approve failed:\n{res_appr.stdout}\n{res_appr.stderr}"
    assert f"Approved approval1 for job {job_id}" in res_appr.stdout
