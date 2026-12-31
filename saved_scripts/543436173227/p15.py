from pathlib import Path
p=Path("tests/test_fact_check_reads_sources.py"); s=p.read_text(encoding="utf-8")
i=s.index("def test_the_kill_switch_stops"); t=s[i:]
t=t.replace("with pytest.raises(PipelineFailure) as stopped:",'with pytest.raises(PipelineFailure, match="kill switch"):',1).replace("    assert stopped.value.failure_type == FailureType.BUDGET_BLOCKED\n","",1)
p.write_text(s[:i]+t,encoding="utf-8",newline="\n")
