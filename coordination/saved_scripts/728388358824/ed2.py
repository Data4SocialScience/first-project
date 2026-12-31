def edit(p,pairs):
    s=open(p,encoding='utf-8',newline='').read(); crlf='\r\n' in s; s=s.replace('\r\n','\n')
    for a,b in pairs:
        assert s.count(a)==1,(p,a,s.count(a)); s=s.replace(a,b)
    open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
edit('src/vp/session_driver.py',[
('''        mode = f"Profile: {resolved.stack_profile}\\n{model_line}Cap: ${dollars} ({cap} cents)\\n"
    return (
''','''        mode = f"Profile: {resolved.stack_profile}\\n{model_line}Cap: ${dollars} ({cap} cents)\\n"
    paid = not resolved.offline and _entrypoint(resolved.stack_profile) == "run"
    choices = "off (footage and photo are not connected yet)" if paid else "off, footage, or photo"
    return (
'''),
('''        "Options: off, footage, or photo\\n"
''','''        f"Options: {choices}\\n"
''')])
edit('tests/test_session_driver.py',[('''    assert seen[0] == command


''','''    assert seen[0] == command
    brief = yaml.safe_load((tmp_path / "work" / "brief.yaml").read_text(encoding="utf-8"))
    assert brief["presenter"] == ("off" if command == "run" else "photo")


''')])
edit('config/owner_profile.example.yaml',[('''# Quote it. Unquoted off is a YAML boolean and the run rejects it.
''','''# Quote it. Unquoted off is a YAML boolean and the run rejects it.
# For now only "off" starts a paid run here: footage and photo are not connected yet.
''')])
edit('docs/LIPSYNC_OPERATOR_GUIDE.md',[('''Hand-written briefs remain valid. Replace every absolute path and hash before
use.''','''Hand-written briefs remain valid. A brief with a `lipsync` part must also say
`presenter: footage` or `presenter: photo`; without it the brief is refused,
because the video would be made without the person. Replace every absolute path
and hash before use.''')])
edit('docs/PROGRESS.md',[('## Changed\n\n','''## Changed

- **27 Dec 2026.** A video no longer loses the person without a word in two cases. A brief with a `lipsync` part and no `presenter` line is refused, and the one-prompt session refuses `presenter footage` or `photo` (from the prompt or the owner profile) before anything is paid, until that route is connected. Still open, in `pipeline.py` and the text planner: the real shot planner always plans stock, so a full-frame video from a hand-written brief can still be made without the person.
''')])
