from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:90]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("src/vp/pipeline.py",
('''        """Hold the rest of the job to the length the script really has, never to a longer one.

        A person sees the shorter length at approval 1, before the voice is paid. The check
        on the finished voice then allows 15% less than this length, and still never more
        than 15% above what was asked.
        """
''','''        """Save the length the script really has next to the length that was asked.

        Approval 1 compares the script with what was asked, so a person sees that the video
        gets shorter before the voice is paid. The shot plan and the steps after approval
        use the promised length, which is never longer than the asked one.
        """
'''),
('''        length = {
            "target_duration_s": min(asked, float(script["spoken_seconds"])),
            "asked_duration_s": asked,
        }
''','''        promised = min(asked, float(script["spoken_seconds"]))
'''),
('data=json.dumps({**saved, **length}, ensure_ascii=False, indent=2).encode("utf-8"),','''data=json.dumps(
                {**saved, "target_duration_s": promised}, ensure_ascii=False, indent=2
            ).encode("utf-8"),'''),
('''            exact_params=length,
        )
        return {**brief, **length}, _as_ref''','''            exact_params={"asked_s": asked, "promised_s": promised},
        )
        brief = {**brief, "target_duration_s": asked, "promised_duration_s": promised}
        return brief, _as_ref'''),
('''            approval1_bundle["asked_duration_s"] = brief["asked_duration_s"]
''','''            approval1_bundle["promised_duration_s"] = brief["promised_duration_s"]
'''),
('''        # A job paused before the pace check existed can carry''','''        asked_duration_s = brief.get("target_duration_s")
        if promised := brief.get("promised_duration_s"):
            brief = {**brief, "target_duration_s": promised}
        # A job paused before the pace check existed can carry'''),
('''        max_dur = float(brief.get("asked_duration_s") or target_duration_s) * (1.0 + tol_pct)
''','''        max_dur = float(asked_duration_s or target_duration_s) * (1.0 + tol_pct)
'''))
edit("tests/test_script_stage_connected.py",
('''    assert bundle["_brief"].get("asked_duration_s") is None
''','''    assert "promised_duration_s" not in bundle["_brief"]
'''),
('''    assert bundle["asked_duration_s"] == 60
    promised = bundle["_brief"]["target_duration_s"]
    assert 10 < promised < 30
    assert any("not 60" in warning for warning in bundle["warnings"])
''','''    # `vp approvals show` compares the script with this number, so it stays what was asked.
    assert bundle["_brief"]["target_duration_s"] == 60
    assert bundle["estimated_spoken_duration_s"] < 30
    assert 10 < bundle["promised_duration_s"] < 30
    assert bundle["_brief"]["promised_duration_s"] == bundle["promised_duration_s"]
    assert any("not 60" in warning for warning in bundle["warnings"])
'''),
('''    assert bundle["_brief"]["target_duration_s"] <= 16
''','''    assert bundle["promised_duration_s"] <= 16
    assert bundle["_brief"]["target_duration_s"] == 16
'''))
edit("docs/M1_BRIEF_RESEARCH_SCRIPT.md",('''Too little material: the video gets shorter. Approval 1 shows this before
the voice is paid.''','''Too little material: the video gets shorter. Approval 1 compares the
script with the length that was asked, so a person sees this before the voice is paid.'''))
