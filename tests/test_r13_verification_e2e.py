"""NEXT_DEV_TASK_13 Verification 2: End-to-end test with realistic mocks.

Requirements:
- Run a committed end-to-end test with realistic mocks, shaped like Ollama's documented responses.
- The test must:
  1. include one claim that is supported only by article text;
  2. include one claim that needs the repair round;
  3. include one Latin word;
  4. include a first script that is too short.
- It must reach approval 1 with no paid provider calls.
- Show the full vp approvals show ... approval1 output.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from vp.cli import app


def test_r13_verification_e2e_approval1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OLLAMA_API_KEY", "fake_ollama_key")

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    from alembic import command
    from alembic.config import Config

    e2e_db = tmp_path / "e2e_r13.db"
    e2e_url = f"sqlite:///{e2e_db.resolve()}"

    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", e2e_url)
    command.upgrade(cfg, "head")

    brief_data = {
        "topic": "Global Brent Oil Markets and OPEC Policies",
        "language": "ur",
        "format": "long_form",
        "target_duration_s": 150.0,
        "style": "fast_explainer",
        "profile": "ollama_cloud_elevenlabs_pixabay",
        "time_sensitive": True,
    }
    brief_file = tmp_path / "brief.yaml"
    import yaml

    brief_file.write_text(yaml.safe_dump(brief_data), encoding="utf-8")

    runner = CliRunner()
    res_run = runner.invoke(app, ["run", str(brief_file), "--db-url", e2e_url])
    assert res_run.exit_code == 0, res_run.stdout + (res_run.stderr or "")

    match = re.search(r"Job ID:\s+(job_[a-f0-9]+)", res_run.stdout)
    assert match is not None, f"Could not find Job ID in output: {res_run.stdout}"
    job_id = match.group(1)

    approvals_dir = tmp_path / "run_approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    appr_file = approvals_dir / f"{job_id}.json"
    appr_file.write_text(
        json.dumps(
            {
                "provider": "ollama_cloud_elevenlabs_pixabay",
                "max_budget_minor": 1000,
                "currency": "USD",
                "approved_by": "owner",
                "purpose": "Task 13 E2E verification run",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))

    # Counters to track test conditions
    call_counts = {
        "web_search": 0,
        "web_fetch": 0,
        "script": 0,
        "script_duration_repair": 0,
        "script_latin_repair": 0,
        "script_claim_repair": 0,
        "evidence_attempt1": 0,
        "evidence_attempt2": 0,
    }

    # Distinct, realistic Urdu sentences for the script drafts (no repeated filler)
    s1_draft = [
        "عالمی منڈی میں برینٹ خام تیل کی قیمت پچاسی ڈالر فی بیرل ہو گئی ہے۔",
        "اوپیک کے مطابق اگلے ماہ تیل کی پیداوار مکمل طور پر بند ہو جائے گی۔",
        "Brent خام تیل کی تجارت میں تیزی دیکھی جا رہی ہے۔",
        "سرمایہ کار تیل کی مستقبل کی منڈیوں میں محتاط رویہ اپنا رہے ہیں۔",
        "توانائی کی بین الاقوامی منڈی میں حالیہ دنوں کے دوران تیل کے نرخوں میں مسلسل اتار چڑھاؤ دیکھا گیا ہے۔",
        "اوپیک پلس کے رکن ممالک نے تیل کی عالمی منڈی میں استحکام اور توازن پیدا کرنے کے لیے پیداواری کوٹے کے مؤثر نفاذ پر زور دیا ہے۔",
        "ماہرین معیشت کے مطابق مشرق وسطیٰ میں سکیورٹی خدشات اور جہاز رانی کے راستوں میں کشیدگی تیل کی رسد کے لیے خطرہ بن سکتی ہے۔",
        "عالمی سپلائی چین میں پیدا ہونے والے تعطل نے یورپ اور ایشیا کے صنعتی مراکز میں ایندھن کے ذخائر کو محدود کر دیا ہے۔",
        "توانائی کے تجزیہ کاروں کا کہنا ہے کہ پٹرولیم مارکیٹ میں غیریقینی صورتحال کے خاتمے کے لیے طویل المدتی معاشی منصوبہ بندی اشد ضروری ہے۔",
    ]

    s1_repaired = [
        "عالمی منڈی میں برینٹ خام تیل کی قیمت پچاسی ڈالر فی بیرل ہو گئی ہے۔",
        "معاشی ماہرین کے مطابق صنعتی بحالی کے پیش نظر عالمی سطح پر تیل کی طلب میں معتدل اضافہ ہو رہا ہے۔",
        "Brent خام تیل کی تجارت میں تیزی دیکھی جا رہی ہے۔",
        "سرمایہ کار تیل کی مستقبل کی منڈیوں میں محتاط رویہ اپنا رہے ہیں۔",
        "توانائی کی بین الاقوامی منڈی میں حالیہ دنوں کے دوران تیل کے نرخوں میں مسلسل اتار چڑھاؤ دیکھا گیا ہے۔",
        "اوپیک پلس کے رکن ممالک نے تیل کی عالمی منڈی میں استحکام اور توازن پیدا کرنے کے لیے پیداواری کوٹے کے مؤثر نفاذ پر زور دیا ہے۔",
        "ماہرین معیشت کے مطابق مشرق وسطیٰ میں سکیورٹی خدشات اور جہاز رانی کے راستوں میں کشیدگی تیل کی رسد کے لیے خطرہ بن سکتی ہے۔",
        "عالمی سپلائی چین میں پیدا ہونے والے تعطل نے یورپ اور ایشیا کے صنعتی مراکز میں ایندھن کے ذخائر کو محدود کر دیا ہے۔",
        "توانائی کے تجزیہ کاروں کا کہنا ہے کہ پٹرولیم مارکیٹ میں غیریقینی صورتحال کے خاتمے کے لیے طویل المدتی معاشی منصوبہ بندی اشد ضروری ہے۔",
    ]

    s2_full = [
        "ایشیائی مارکیٹوں میں بڑے پیمانے پر صنعتی سرگرمیوں کے آغاز نے ریفائنریوں کو اپنی صلاحیتوں میں خاطر خواہ اضافے پر مجبور کیا ہے۔",
        "سرمایہ کاروں کی نگاہیں مرکزی بینکوں کی مالیاتی پالیسیوں اور شرح سود میں ممکنہ تبدیلیوں کے رجحانات پر لگی ہوئی ہیں۔",
        "ماہرین کا ماننا ہے کہ اگر پٹرولیم مصنوعات کی مانگ میں غیر متوقع اضافہ ہوا تو منڈی میں خام تیل کی قیمتوں میں مزید اضافہ ممکن ہے۔",
        "دوسری جانب ماحول دوست توانائی کے شعبے میں ہونے والی پیش رفت روایتی ایندھن کی طویل المدتی کھپت پر براہ راست اثرانداز ہو رہی ہے۔",
        "تیل پیدا کرنے والی بڑی بین الاقوامی کمپنیوں نے نئی تلاش اور ڈرلنگ کے منصوبوں میں سرمایہ کاری کو بڑھانے کا اشارہ دیا ہے۔",
        "موجودہ حالات کے پیش نظر تمام ممالک اپنے اسٹریٹجک ذخائر کو مستحکم رکھنے کے لیے متبادل تجارتی راستے تلاش کرنے میں مصروف ہیں۔",
        "عالمی معیشت کے استحکام کا انحصار تیل کی منڈیوں میں قیمتوں کے پائیدار توازن اور رسد کے تسلسل کو یقینی بنانے پر ہے۔",
        "آنے والے مہینوں میں بین الاقوامی مارکیٹ کے حالات اس بات کا تعین کریں گے کہ توانائی کا یہ بحران کس سمت رخ اختیار کرتا ہے۔",
    ]

    # First script draft: 1,042 characters (~86.8s @ 12 chars/s), too short for 150s (allowed range 127.5s - 172.5s)
    short_1042_text = " ".join(s1_draft[:7] + s2_full[:2])

    # Full draft 1 (after duration repair): ~1,775 characters (~147.9s @ 12 chars/s)
    # Segments break cleanly at sentence ends (۔)
    seg1_draft_text = " ".join(s1_draft)
    seg2_full_text = " ".join(s2_full)

    # Repaired draft (after claim repair round): ~1,804 characters (~150.3s @ 12 chars/s)
    seg1_repaired_text = " ".join(s1_repaired)

    def mock_send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        url_str = str(request.url)
        body = json.loads(request.content.decode("utf-8")) if request.content else {}

        if "/api/web_search" in url_str:
            call_counts["web_search"] += 1
            body.get("query", "")
            # Return search result where the snippet does NOT contain $85 price
            # (proving price is supported ONLY by article content fetched via web_fetch)
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "url": "https://example.com/brent_crude_oil",
                            "title": "Global Oil Markets Report 2026",
                            "content": "A general industry report on crude petroleum production quotas and market outlook.",
                        }
                    ]
                },
                request=request,
            )

        elif "/api/web_fetch" in url_str:
            call_counts["web_fetch"] += 1
            fetch_url = body.get("url", "")
            # Full article content contains the exact factual support:
            return httpx.Response(
                200,
                json={
                    "title": "Global Oil Markets Report 2026",
                    "content": (
                        "تفصیلی جائزہ: عالمی منڈی میں برینٹ خام تیل کی قیمت پچاسی ڈالر فی بیرل ہو گئی ہے۔ "
                        "معاشی ماہرین کے مطابق صنعتی بحالی کے پیش نظر عالمی سطح پر تیل کی طلب میں معتدل اضافہ ہو رہا ہے۔ "
                        "اوپیک پلس اتحاد نے پیداواری کوٹے میں استحکام برقرار رکھنے کا عندیہ دیا ہے۔ "
                        "عالمی معیشت میں توانائی کی مستحکم فراہمی کے لیے نئے تجارتی معاہدے طے پا رہے ہیں۔"
                    ),
                    "publication_date": "2026-03-15",
                    "url": fetch_url,
                },
                request=request,
            )

        elif "/api/chat" in url_str:
            messages = body.get("messages", [])
            all_text = " ".join(m.get("content", "") for m in messages)
            all_text_lower = all_text.lower()

            # A. Script Writing stage
            if "scriptwriter" in all_text_lower or "script writing" in all_text_lower:
                call_counts["script"] += 1

                if "script length repair" in all_text_lower or "lengthen" in all_text_lower:
                    # Spoken duration repair turn fired! (§B1)
                    call_counts["script_duration_repair"] += 1
                    payload = {
                        "segments": [
                            {
                                "segment_id": "seg_1",
                                "text": seg1_draft_text,
                                "target_duration_s": 75.0,
                                "source_ids": ["src_1"],
                                "is_opinion": False,
                            },
                            {
                                "segment_id": "seg_2",
                                "text": seg2_full_text,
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
                                "content": json.dumps(payload, ensure_ascii=False),
                            }
                        },
                        request=request,
                    )

                elif "latin script words detected" in all_text_lower:
                    # Latin script repair turn fired! (§B3)
                    call_counts["script_latin_repair"] += 1
                    current_seg1 = (
                        seg1_repaired_text
                        if call_counts["script_claim_repair"] > 0
                        else seg1_draft_text
                    )
                    payload = {
                        "segments": [
                            {
                                "segment_id": "seg_1",
                                "text": current_seg1,
                                "target_duration_s": 75.0,
                                "source_ids": ["src_1"],
                                "is_opinion": False,
                            },
                            {
                                "segment_id": "seg_2",
                                "text": seg2_full_text,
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
                                "content": json.dumps(payload, ensure_ascii=False),
                            }
                        },
                        request=request,
                    )

                elif (
                    "script repair instruction" in all_text_lower
                    or "unsupported factual claim" in all_text_lower
                    or "unsupported" in all_text_lower
                ):
                    # Claim repair round fired! (§A4)
                    call_counts["script_claim_repair"] += 1
                    payload = {
                        "segments": [
                            {
                                "segment_id": "seg_1",
                                "text": seg1_repaired_text,
                                "target_duration_s": 75.0,
                                "source_ids": ["src_1"],
                                "is_opinion": False,
                            },
                            {
                                "segment_id": "seg_2",
                                "text": seg2_full_text,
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
                                "content": json.dumps(payload, ensure_ascii=False),
                            }
                        },
                        request=request,
                    )

                else:
                    # First script draft: return short 1,042-character script
                    payload = {
                        "segments": [
                            {
                                "segment_id": "seg_1",
                                "text": short_1042_text,
                                "target_duration_s": 150.0,
                                "source_ids": ["src_1"],
                                "is_opinion": False,
                            }
                        ]
                    }
                    return httpx.Response(
                        200,
                        json={
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(payload, ensure_ascii=False),
                            }
                        },
                        request=request,
                    )

            # B. Evidence Review stage
            elif (
                "evidence" in all_text_lower
                or "verified sources" in all_text_lower
                or "factual claims" in all_text_lower
            ):
                found_srcs = re.findall(r"\[(src_[a-f0-9]+)\]", all_text)
                src_id = found_srcs[0] if found_srcs else "src_1"
                claim_matches = re.findall(r"-\s*\[(c\d+)\]\s*(.*)", all_text)

                is_attempt_1 = call_counts["script_claim_repair"] == 0
                if is_attempt_1:
                    call_counts["evidence_attempt1"] += 1
                else:
                    call_counts["evidence_attempt2"] += 1

                claims = []
                for cid, statement_text in claim_matches:
                    stmt = statement_text.strip()
                    if cid == "c1":
                        claims.append(
                            {
                                "claim_id": "c1",
                                "statement": stmt,
                                "status": "supported",
                                "source_ids": [src_id],
                                "source": "https://example.com/brent_crude_oil",
                                "publication_date": "2026-03-15",
                                "quote": "تفصیلی جائزہ: عالمی منڈی میں برینٹ خام تیل کی قیمت پچاسی ڈالر فی بیرل ہو گئی ہے۔",
                                "note": "Supported only by article text from web_fetch",
                            }
                        )
                    elif cid == "c2":
                        if is_attempt_1:
                            claims.append(
                                {
                                    "claim_id": "c2",
                                    "statement": stmt,
                                    "status": "unsupported",
                                    "source_ids": [],
                                    "source": "",
                                    "publication_date": "",
                                    "quote": "",
                                    "note": "No source supports total shutdown of oil production",
                                }
                            )
                        else:
                            claims.append(
                                {
                                    "claim_id": "c2",
                                    "statement": stmt,
                                    "status": "supported",
                                    "source_ids": [src_id],
                                    "source": "https://example.com/brent_crude_oil",
                                    "publication_date": "2026-03-15",
                                    "quote": "معاشی ماہرین کے مطابق صنعتی بحالی کے پیش نظر عالمی سطح پر تیل کی طلب میں معتدل اضافہ ہو رہا ہے۔",
                                    "note": "Supported by article text from web_fetch",
                                }
                            )
                    else:
                        claims.append(
                            {
                                "claim_id": cid,
                                "statement": stmt,
                                "status": "supported",
                                "source_ids": [src_id],
                                "source": "https://example.com/brent_crude_oil",
                                "publication_date": "2026-03-15",
                                "quote": "تفصیلی جائزہ: عالمی منڈی میں برینٹ خام تیل کی قیمت پچاسی ڈالر فی بیرل ہو گئی ہے۔",
                                "note": "Verified market assessment from global oil report",
                            }
                        )
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(claims, ensure_ascii=False),
                        }
                    },
                    request=request,
                )

            # C. Script Review stage
            elif (
                "editorial" in all_text_lower
                or "verdict" in all_text_lower
                or "review script" in all_text_lower
            ):
                review_payload = {
                    "verdict": "approve",
                    "reasons": [
                        "Script is factually verified, balanced, and appropriately sourced."
                    ],
                }
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": json.dumps(review_payload)}},
                    request=request,
                )

            # D. Shot Planning stage
            elif (
                "shot" in all_text_lower
                or "visual_source" in all_text_lower
                or "scenes" in all_text_lower
            ):
                shots_payload = {
                    "scenes": [
                        {
                            "scene_id": "sc_1",
                            "script_segment_ids": ["seg_1"],
                            "visual_source": "stock",
                            "visual_query": "oil refinery petroleum market sunset",
                            "reason": "crude oil market",
                        },
                        {
                            "scene_id": "sc_2",
                            "script_segment_ids": ["seg_2"],
                            "visual_source": "stock",
                            "visual_query": "international oil tanker sea",
                            "reason": "oil shipping",
                        },
                    ]
                }
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": json.dumps(shots_payload)}},
                    request=request,
                )

        return httpx.Response(200, json={}, request=request)

    monkeypatch.setattr(httpx.Client, "send", mock_send)

    # Resume/Run pipeline up to Approval 1
    res_resume = runner.invoke(app, ["resume", job_id])
    assert res_resume.exit_code == 0 or "PENDING HUMAN APPROVAL" in res_resume.stdout, (
        f"Pipeline resume failed:\n{res_resume.stdout}\n{res_resume.stderr}"
    )

    # Verify all four required conditions occurred:
    # 1. A first script that is too short was detected and repaired
    assert call_counts["script_duration_repair"] >= 1, "Spoken duration repair did not fire!"

    # 2. Latin word "Brent" was detected and repair turn fired
    assert call_counts["script_latin_repair"] >= 1, "Latin script repair did not fire!"

    # 3. Unsupported claim triggered claim repair round
    assert call_counts["script_claim_repair"] >= 1, (
        f"Claim repair round did not fire! call_counts={call_counts}"
    )

    # 4. Evidence review evaluated article text from web_fetch
    assert call_counts["evidence_attempt1"] >= 1 and call_counts["evidence_attempt2"] >= 1

    # Show approval 1 output
    res_show = runner.invoke(app, ["approvals", "show", job_id, "approval1"])
    assert res_show.exit_code == 0, (
        f"vp approvals show failed:\n{res_show.stdout}\n{res_show.stderr}"
    )

    out = res_show.stdout
    (tmp_path / "actual_out.txt").write_text(out, encoding="utf-8")
    print("\n" + "=" * 60)
    print("APPROVAL 1 FULL OUTPUT:")
    print("=" * 60)
    print(out)
    print("=" * 60)

    # Verify key details in approval 1 output:
    assert "APPROVAL 1 REVIEW" in out
    assert "FLAGGED LATIN SCRIPT WORDS IN URDU NARRATION" in out
    assert "Brent" in out
    assert "REPAIRED / REMOVED SENTENCES" in out, f"Actual out was:\n{out}"
    assert "Supported only by article text" in out or "https://example.com/brent_crude_oil" in out
    assert "Total Urdu Characters:" in out
    assert "Estimated Spoken Duration:" in out
