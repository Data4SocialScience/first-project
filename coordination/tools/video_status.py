"""Where a test video stands. Read only. Usage: video_status.py [folder name]"""
import glob, json, os, sqlite3, sys, time
runs = r'E:\content-engine\runs'  # the newest test video that has a run folder
videos = [os.path.join(runs, d) for d in os.listdir(runs) if d.startswith('test-video-')]
root = max((v for v in videos if any(d[0] == '2' for d in os.listdir(v))), key=lambda v: int(v.rsplit('-', 1)[1]))
name = sys.argv[1] if len(sys.argv) > 1 else sorted(d for d in os.listdir(root) if d[0] == '2')[-1]
D = os.path.join(root, name); print(time.strftime('%H:%M:%S'), os.path.basename(root), name)
log = os.path.join(D, 'vp-log.jsonl')
if os.path.exists(log):
    ev = [json.loads(l) for l in open(log, encoding='utf-8') if l.strip().startswith('{')]
    st = [e for e in ev if str(e.get('event', '')).startswith('stage.')]
    print(' > '.join(f"{e.get('stage')}:{e['event'][6:]}" for e in st[-10:]))
for f in glob.glob(D + r'\objects\checkpoints\*.json'):
    c = json.load(open(f, encoding='utf-8')); print(c.get('status'), c.get('failed_stage'), str(c.get('error') or '')[:600])
p = os.path.join(D, 'spend-stages.json')
if os.path.exists(p):
    d = json.load(open(p, encoding='utf-8')); print('cents', d['total_minor'], [(s['stage'], s['minor']) for s in d['stages']])
for f in glob.glob(D + r'\**\*.mp4', recursive=True):
    if os.path.getsize(f) > 3e6: print(time.strftime('%H:%M', time.localtime(os.path.getmtime(f))), os.path.getsize(f) // 1000000, 'MB', f)
