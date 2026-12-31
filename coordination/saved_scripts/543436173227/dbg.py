from pathlib import Path
s=Path("tests/test_fact_check_reads_sources.py").read_text(encoding="utf-8")
s=s.replace('    checked = OllamaCloudEvidenceReview(ctx).execute(','    saved = json.loads(ctx.read_bytes(script["artifacts"][0]["artifact_id"] if isinstance(script["artifacts"][0], dict) else script["artifacts"][0].artifact_id))\n    print("SAVED", [(x["segment_id"], x["kind"], x["text"][-60:]) for x in saved["segments"]], repr(saved["call_to_action"]), saved["warnings"])\n    print("CLAIMS", [(c["claim_id"], c["statement"], c.get("segment_id")) for c in extract_atomic_claims(saved)][-3:])\n    checked = OllamaCloudEvidenceReview(ctx).execute(',1)
Path("tests/dbg_tmp.py").write_text(s,encoding="utf-8")
