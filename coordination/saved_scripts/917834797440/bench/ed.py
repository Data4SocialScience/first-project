def ed(p,prs):
    s=open(p,encoding='utf-8').read()
    for a,b in prs:
        assert s.count(a)==1,(p,s.count(a),a[:80]); s=s.replace(a,b)
    open(p,'w',encoding='utf-8',newline='\n').write(s)
ed('src/vp/recipes.py',[
('                opens += (k - 1) * WINDOW_STEP_S\n',''),('WINDOW_STEP_S = 0.2\n',''),
('on a word the others join it quickly.','on a word the others join it.'),
])
ed('src/vp/media/renderer.py',[
('''            # The window slides up into place in a third of a second and slows down.
            p = f"min(max((t-{clip.timeline_start_s:.6f})/0.35,0),1)"
''','''            # The windows slide up into place one just after another, and slow down.
            begins = clip.timeline_start_s + 0.15 * max(0, clip.window.index - 1)
            p = f"min(max((t-{begins:.6f})/0.35,0),1)"
'''),
])
