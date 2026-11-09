"""Tests for Task 11 Item 4: Database resolution tracking and stopping stray demo.db.

Requirements:
- vp run records which database the job lives in.
- vp resume, vp approve, vp approvals show and vp status must find a job in that database,
  or fail clearly with "job not found in <path>". They must never silently look somewhere else.
- Find out which command created artifacts/demo/demo.db in a folder where only vp run and
  vp resume had been used, and stop it.
- Test: with a stray artifacts/demo/demo.db present, every command still finds the job created by vp run.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from vp.cli import app


def test_stray_demo_db_does_not_divert_job_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a stray artifacts/demo/demo.db present, every command still finds the job created by vp run."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VP_DATABASE_URL", raising=False)

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    from alembic import command
    from alembic.config import Config

    # 1. Create a stray artifacts/demo/demo.db that does NOT contain our job
    stray_dir = tmp_path / "artifacts" / "demo"
    stray_dir.mkdir(parents=True, exist_ok=True)
    stray_db = stray_dir / "demo.db"
    stray_url = f"sqlite:///{stray_db.resolve()}"

    cfg_stray = Config(str(alembic_ini))
    cfg_stray.set_main_option("sqlalchemy.url", stray_url)
    command.upgrade(cfg_stray, "head")

    # 2. Run vp run on a sample brief, writing to an explicit actual_pipeline.db
    actual_db = tmp_path / "actual_pipeline.db"
    actual_url = f"sqlite:///{actual_db.resolve()}"

    brief_data = {
        "topic": "Solar power technology",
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
    # Run vp run with --db-url to create the job in actual_pipeline.db
    res_run = runner.invoke(app, ["run", str(brief_file), "--db-url", actual_url])
    assert res_run.exit_code == 0, res_run.stdout + (res_run.stderr or "")
    assert "JOB CREATED & WAITING FOR HUMAN APPROVAL" in res_run.stdout

    # Extract job_id from output
    import re

    match = re.search(r"Job ID:\s+(job_[a-f0-9]+)", res_run.stdout)
    assert match is not None, f"Could not find Job ID in output: {res_run.stdout}"
    job_id = match.group(1)

    # 3. With the stray demo.db present in cwd, test that vp status finds the job WITHOUT --db-url
    res_status = runner.invoke(app, ["status", job_id])
    assert res_status.exit_code == 0, f"vp status failed: {res_status.stdout}\n{res_status.stderr}"
    status_json = json.loads(res_status.stdout)
    assert status_json["job_id"] == job_id

    # 4. vp resume finds the job in the recorded database WITHOUT --db-url
    # Create fake approval file required for resume
    approvals_dir = tmp_path / "run_approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    appr_file = approvals_dir / f"{job_id}.json"
    appr_file.write_text(
        json.dumps(
            {
                "provider": "ollama_cloud_elevenlabs_pixabay",
                "max_budget_minor": 500,
                "currency": "USD",
                "approved_by": "owner",
                "purpose": "Test run",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    import httpx

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        url_str = str(request.url)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        if "/api/web_search" in url_str:
            return httpx.Response(
                200,
                json={"results": [{"url": "https://example.com/solar", "title": "Solar Energy"}]},
                request=request,
            )
        elif "/api/web_fetch" in url_str:
            return httpx.Response(
                200,
                json={"content": "Solar panels generate clean electricity from sunlight."},
                request=request,
            )
        elif "/api/chat" in url_str:
            messages = body.get("messages", [])
            all_text = " ".join(m.get("content", "") for m in messages).lower()
            if (
                "verified sources:" in all_text
                or "factual claims:" in all_text
                or "evidence" in all_text
            ):
                import re

                found_srcs = re.findall(r"\[(src_[a-f0-9]+)\]", all_text)
                src_id = found_srcs[0] if found_srcs else "src_1"
                found_claims = sorted(list(set(re.findall(r"\[(c\d+)\]", all_text))))
                if not found_claims:
                    found_claims = ["c1", "c2"]
                claims_payload = [
                    {
                        "claim_id": cid,
                        "statement": "شمسی توانائی ایک اہم اور مفید ذریعہ ہے",
                        "status": "supported",
                        "source_ids": [src_id],
                        "source": "https://example.com/solar",
                        "publication_date": "2026-01-01",
                        "note": f"Verified factual claim {cid}",
                    }
                    for cid in found_claims
                ]
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": json.dumps(claims_payload)}},
                    request=request,
                )
            elif "shot" in all_text or "visual_source" in all_text:
                shots_payload = {
                    "scenes": [
                        {
                            "scene_id": "sc_1",
                            "script_segment_ids": ["seg_1"],
                            "visual_source": "stock",
                            "visual_query": "solar panels roof sunny",
                            "reason": "solar panel scene",
                        },
                        {
                            "scene_id": "sc_2",
                            "script_segment_ids": ["seg_2"],
                            "visual_source": "stock",
                            "visual_query": "clean modern renewable energy",
                            "reason": "renewable energy",
                        },
                    ]
                }
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": json.dumps(shots_payload)}},
                    request=request,
                )
            elif "editorial" in all_text or "verdict" in all_text or "review script" in all_text:
                review_payload = {
                    "verdict": "approve",
                    "reasons": ["Script is factual and accurate"],
                }
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": json.dumps(review_payload)}},
                    request=request,
                )
            elif (
                "scriptwriter" in all_text
                or "target_duration_s" in all_text
                or "segments" in all_text
            ):
                # Script writing: return 2 realistic segments (~141s at 12 chars/s)
                t1 = (
                    "پاکستان میں شمسی توانائی کے استعمال میں حالیہ برسوں کے دوران غیر معمولی تیزی دیکھنے میں آئی ہے جس نے ملکی توانائی کے منظر نامے کو یکسر تبدیل کر دیا ہے۔ "
                    "بجلی کے بڑھتے ہوئے نرخوں اور لوڈ شیڈنگ کے مسائل سے نمٹنے کے لیے گھریلو اور تجارتی صارفین بڑی تعداد میں سولر پینلز کی تنصیب کو ترجیح دے رہے ہیں۔ "
                    "نیٹ میٹرنگ کی سہولت نے عام شہریوں کو نہ صرف اپنی ضروریات کے مطابق بجلی پیدا کرنے کے قابل بنایا ہے بلکہ اضافی بجلی قومی گرڈ کو فراہم کرنے کا موقع بھی دیا ہے۔ "
                    "صنعتی شعبے میں بھی پیداواری لاگت کو کم رکھنے کے لیے چھتوں پر شمسی پلانٹس لگانے کا رجحان تیزی سے فروغ پا رہا ہے جس سے کارخانوں کا انحصار روایتی ایندھن پر کم ہو گیا ہے۔ "
                    "توانائی کے ماہرین کا ماننا ہے کہ شمسی توانائی کا وسیع پیمانے پر فروغ ملکی معیشت پر درآمدی تیل کے بوجھ کو نمایاں حد تک کم کرنے میں کلیدی کردار ادا کر سکتا ہے۔ "
                    "دیہی علاقوں میں زرعی ٹیوب ویلوں کو شمسی توانائی پر منتقل کرنے سے کسانوں کے اخراجات میں نمایاں کمی واقع ہوئی ہے۔"
                )
                t2 = (
                    "حکومتی سطح پر بھی متبادل اور قابل تجدید توانائی کے قومی اہداف کو حاصل کرنے کے لیے ٹھوس پالیسی اقدامات اور قانونی اصلاحات کا سلسلہ جاری ہے۔ "
                    "ملک کے مختلف حصوں بالخصوص جنوبی پنجاب اور سندھ کے صحرائی علاقوں میں بڑے پیمانے پر سولر پارکس کے منصوبوں پر تیزی سے کام جاری ہے۔ "
                    "بین الاقوامی مالیاتی اداروں اور نجی سرمایہ کاروں نے پاکستان میں ماحول دوست توانائی کے منصوبوں میں گہری دلچسپی کا اظہار کیا ہے۔ "
                    "جدید سولر انورٹرز اور لیتھیم بیٹریوں کی فراہمی سے صارفین کے لیے توانائی کا ذخیرہ کرنا اور رات کے اوقات میں استعمال کرنا اب مزید آسان ہو چکا ہے۔ "
                    "ماحولیاتی آلودگی میں کمی اور پائیدار ترقی کے عالمی اہداف کی تکمیل کے لیے شمسی توانائی پاکستان کے لیے ایک روشن اور محفوظ مستقبل کی ضمانت فراہم کرتی ہے۔ "
                    "ماہرین نے زور دیا ہے کہ طویل مدتی توانائی منصوبوں میں مقامی سطح پر سولر پینلز کی تیاری کو بھی لازمی فروغ دیا جائے۔"
                )
                script_payload = {
                    "segments": [
                        {
                            "segment_id": "seg_1",
                            "text": t1,
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                        {
                            "segment_id": "seg_2",
                            "text": t2,
                            "target_duration_s": 75.0,
                            "source_ids": ["src_1"],
                            "is_opinion": False,
                        },
                    ]
                }
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(script_payload, ensure_ascii=False),
                        }
                    },
                    request=request,
                )
            elif "research" in all_text or "claim" in all_text:
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "شمسی توانائی کے اہم حقائق"}},
                    request=request,
                )
            else:
                return httpx.Response(
                    200, json={"message": {"role": "assistant", "content": "{}"}}, request=request
                )
        return httpx.Response(200, json={}, request=request)

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    res_resume = runner.invoke(app, ["resume", job_id])
    assert res_resume.exit_code == 0 or "PENDING HUMAN APPROVAL" in res_resume.stdout, (
        f"vp resume failed: {res_resume.stdout}\n{res_resume.stderr}"
    )

    # 5. vp approvals show finds the job WITHOUT --db-url
    res_show = runner.invoke(app, ["approvals", "show", job_id, "approval1"])
    assert res_show.exit_code == 0, (
        f"vp approvals show failed: {res_show.stdout}\n{res_show.stderr}"
    )
    assert "APPROVAL 1 REVIEW" in res_show.stdout

    # 6. vp approve finds the job WITHOUT --db-url
    res_appr = runner.invoke(app, ["approve", job_id, "approval1", "--by", "owner"])
    assert res_appr.exit_code == 0, f"vp approve failed: {res_appr.stdout}\n{res_appr.stderr}"
    assert f"Approved approval1 for job {job_id}" in res_appr.stdout


def test_command_fails_clearly_when_job_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Commands fail clearly with 'job not found in <path>' when job does not exist."""
    monkeypatch.chdir(tmp_path)
    dummy_db = tmp_path / "dummy.db"
    dummy_url = f"sqlite:///{dummy_db.resolve()}"
    monkeypatch.setenv("VP_DATABASE_URL", dummy_url)

    from alembic import command
    from alembic.config import Config

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", dummy_url)
    command.upgrade(cfg, "head")

    runner = CliRunner()
    missing_id = "job_nonexistent999"

    res_status = runner.invoke(app, ["status", missing_id])
    assert res_status.exit_code != 0
    assert "job not found in" in (res_status.stdout + res_status.stderr).lower()

    res_resume = runner.invoke(app, ["resume", missing_id])
    assert res_resume.exit_code != 0
    assert "job not found in" in (res_resume.stdout + res_resume.stderr).lower()

    res_show = runner.invoke(app, ["approvals", "show", missing_id, "approval1"])
    assert res_show.exit_code != 0
    assert "job not found in" in (res_show.stdout + res_show.stderr).lower()

    res_approve = runner.invoke(app, ["approve", missing_id, "approval1"])
    assert res_approve.exit_code != 0
    assert "job not found in" in (res_approve.stdout + res_approve.stderr).lower()


def test_approvals_show_does_not_create_stray_demo_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """vp approvals show in an empty directory does not create artifacts/demo/demo.db."""
    monkeypatch.chdir(tmp_path)
    dummy_db = tmp_path / "dummy.db"
    dummy_url = f"sqlite:///{dummy_db.resolve()}"
    monkeypatch.setenv("VP_DATABASE_URL", dummy_url)

    runner = CliRunner()
    # Call approvals show on a missing job
    runner.invoke(app, ["approvals", "show", "job_fake", "approval1"])

    stray_db = tmp_path / "artifacts" / "demo" / "demo.db"
    assert not stray_db.exists(), f"Stray demo.db was unexpectedly created at {stray_db}"
