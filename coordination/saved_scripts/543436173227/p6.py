from pathlib import Path
import sys
p=Path(sys.argv[1]); s=p.read_text(encoding="utf-8")
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]); s=s.replace(a,b)
sub('''    draft = _Draft(
        opening,
        cut_to_length(
            _sentences(written),
            target_seconds=brief.target_seconds,
            chars_per_second=brief.chars_per_second,
        ),
    )

    def refused() -> list[Refusal]:
        return check_items(''','''    draft = _Draft(opening, _sentences(written))

    def refused() -> list[Refusal]:
        # Cut first, so the text that was checked is exactly the text that is kept.
        draft.sentences = cut_to_length(
            draft.sentences,
            target_seconds=brief.target_seconds,
            chars_per_second=brief.chars_per_second,
        )
        return check_items(''')
sub('''        cut_to_length(
            draft.sentences,
            target_seconds=brief.target_seconds,
            chars_per_second=brief.chars_per_second,
        ),
        presenter=''','''        draft.sentences,
        presenter=''')
p.write_text(s,encoding="utf-8",newline="\n")
