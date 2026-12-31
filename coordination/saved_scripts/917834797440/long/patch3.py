import sys
p=sys.argv[1]; t=open(p,encoding='utf-8',newline='').read(); nl='\r\n' if '\r\n' in t else '\n'; t=t.replace('\r\n','\n')
def r(a,b):
    global t; assert t.count(a)==1,(t.count(a),a); t=t.replace(a,b)
r('''        for n in ends:
            end = moments[n]
            if not rest[i][0] - 1e-6 <= total_s - end <= rest[i][1] + 1e-6:
                continue
            if not early <= end <= late:
                continue
''','''        early = max(early, total_s - rest[i][1] - 1e-6)  # the rest must still fit
        late = min(late, total_s - rest[i][0] + 1e-6)
        possible = bisect_left(moments, early), bisect_right(moments, late)
        for n in ends[bisect_left(ends, possible[0]) : bisect_left(ends, possible[1])]:
            end = moments[n]
''')
open(p,'w',encoding='utf-8',newline='').write(t.replace('\n',nl))
