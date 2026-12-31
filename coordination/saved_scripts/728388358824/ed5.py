def edit(p,a,b):
    s=open(p,encoding='utf-8',newline='').read(); crlf='\r\n' in s; s=s.replace('\r\n','\n')
    assert s.count(a)==1,(p,s.count(a)); s=s.replace(a,b)
    open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
edit('docs/PORTRAIT_PRESENTER_TOP.md','The landscape export remains the stock edit. ','''The landscape export remains the stock edit. So the person is only in the extra
vertical video of a long-form brief. When a presenter is asked for, a short, or
`render_short: false`, is refused before the script is paid: the finished video
would have no person. ''')
edit('docs/PROGRESS.md','## Changed\n\n','''## Changed

- **28 Dec 2026.** A run that asks for a presenter now stops when nothing in it would show the person: before the script is paid when the profile and style already make that certain, else right after the shot plan. It holds for new and resumed jobs and for every planner. Until a planner can plan the person, a real profile makes a presenter video only as split screen, in the extra vertical video of a long-form job.
''')
