from pathlib import Path
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:90]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("tests/test_r14_strict_checks.py",
("4. Unsupported/conflicting claims in evidence review stop run with True and warn at approval 1 with False.","4. Unsupported/conflicting claims in evidence review stop the run, with True and with False."),
("def test_evidence_review_unsupported_claims_strict_vs_relaxed(","def test_evidence_review_unsupported_claims_stop_the_run_strict_and_relaxed("),
('''    """Unsupported claims stop the run with strict_checks: True and become warnings with False."""
''','''    """A sentence the fact check refused never reaches approval 1, whatever strict_checks says."""
'''),
('''    # 2. Test relaxed mode: passes and warns in approval1 bundle
''','''    # 2. Relaxed mode: the same stop, and nothing is saved for approval 1
'''),
('''    with session_scope(engine_r) as session:
        pipe = OfflinePipeline(session, reg_r, store_r, PipelinePaths(work_dir=work_rel, outputs_dir=work_rel / "outputs"))
        report = pipe.run(
            brief={"topic": "Claim Test", "language": "ur", "strict_checks": False},
            owner_inserts=[],
            style=StyleProfile(name="test"),
            auto_approve=False,
            stack_profile=prof_doc,
        )
        assert report.status == "waiting_approval"

    ckpt_raw = store_r.get(f"checkpoints/{report.job_id}.json")
    ckpt = json.loads(ckpt_raw.decode("utf-8"))
    bundle = ckpt.get("approval1_bundle", {})
    assert bundle.get("test_mode") is True
    warnings = bundle.get("warnings", [])
    assert any("Evidence review check" in w for w in warnings)
''','''    with pytest.raises(PipelineFailure) as relaxed:
        with session_scope(engine_r) as session:
            pipe = OfflinePipeline(session, reg_r, store_r, PipelinePaths(work_dir=work_rel, outputs_dir=work_rel / "outputs"))
            pipe.run(
                brief={"topic": "Claim Test", "language": "ur", "strict_checks": False},
                owner_inserts=[],
                style=StyleProfile(name="test"),
                auto_approve=False,
                stack_profile=prof_doc,
            )
    assert relaxed.value.failure_type == FailureType.POLICY_BLOCKED
    assert "failed closed" in str(relaxed.value).lower()
    assert not list((work_rel / "objects").rglob("*checkpoints*/*.json"))
'''))
p=Path("tests/test_scripting_stage.py"); s=p.read_text(encoding="utf-8")
i=s.index("def test_nothing_outside_the_package_uses_the_new_stage_yet()")
s=s[:i]+s[i:].replace("def test_nothing_outside_the_package_uses_the_new_stage_yet() -> None:","def test_only_the_pipeline_and_the_registration_know_the_new_stage() -> None:").replace("    assert users == []\n",'    # The switch in the pipeline is tested in test_script_stage_connected.py.\n    assert sorted(set(users)) == ["__init__.py", "pipeline.py"]\n')
p.write_text(s,encoding="utf-8",newline="\n")
edit("tests/test_script_stage_connected.py",('''def test_the_opening_text_reaches_the_finished_timeline_once(''','''@pytest.mark.parametrize(("asked", "stops"), [(60, False), (20, False), (16, True)])
def test_the_voice_may_fill_the_asked_length_but_not_pass_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, asked: int, stops: bool
) -> None:
    """The script promises about 17 s and the offline voice needs about 20 s."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")

    class AfterTheVoice(Exception):
        pass

    def reached(*_a: Any, **_k: Any) -> None:
        raise AfterTheVoice

    monkeypatch.setattr(pipeline_module, "effective_timeline_duration", reached)
    expected = PipelineFailure if stops else AfterTheVoice
    with pytest.raises(expected, match="outside allowed tolerance" if stops else None):
        _run(tmp_path, monkeypatch, approve=True, seconds=asked)


def test_the_opening_text_reaches_the_finished_timeline_once('''))
# one complete run, not part of the repository
t=Path("tests/test_script_stage_connected.py").read_text(encoding="utf-8")
t+='''

def test_zz_complete(tmp_path, monkeypatch):
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    report, _, store, _ = _run(tmp_path, monkeypatch, approve=True)
    print("COMPLETE", report.status, report.errors, report.warnings, report.metrics.get("actual_audio_duration_s"))
    print("FILES", [(p.name, p.stat().st_size) for p in (tmp_path / "outputs").rglob("*") if p.is_file()][:20])
    import shutil; shutil.copytree(tmp_path / "outputs", r"C:/Users/codex/AppData/Local/Temp/claude/s/543436173227/scratchpad/complete", dirs_exist_ok=True)
'''
Path("tests/tmp_complete.py").write_text(t,encoding="utf-8")
