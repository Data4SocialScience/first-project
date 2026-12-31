from pathlib import Path
import re
def edit(path,*pairs):
    p=Path(path); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
    for a,b in pairs:
        assert s.count(a)==1,(path,s.count(a),a[:80]); s=s.replace(a,b)
    p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
edit("tests/test_m1_fail_early.py",
("def test_claim_review_never_supports_by_id_and_leaves_questions_as_opinion()","def test_claim_review_never_supports_by_id_and_checks_questions()"),
('== ["unchecked", "opinion", "unsupported"]','== ["unchecked", "unchecked", "unsupported"]'))
edit("tests/test_r13_b1_script_length.py",
("def test_evidence_review_marks_questions_as_opinion_without_sending_them_to_the_model(","def test_evidence_review_sends_questions_to_the_model_and_keeps_a_plain_one_as_opinion("),
('''                        [
                            {
                                "claim_id": "c2",
                                "statement": "Wind blowing over the sea surface creates waves.",''','''                        [
                            {"claim_id": "c1", "status": "opinion", "source_ids": [], "quote": ""},
                            {
                                "claim_id": "c2",
                                "statement": "Wind blowing over the sea surface creates waves.",'''),
('    assert sent_prompts and "How do ocean waves form?" not in sent_prompts[0]\n','    assert len(sent_prompts) == 1 and "How do ocean waves form?" in sent_prompts[0]\n'))
