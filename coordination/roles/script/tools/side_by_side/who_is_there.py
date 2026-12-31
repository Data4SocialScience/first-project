"""Free: does the library have the people a sentence means? Counts films with every word in the tags. Run in a temporary folder."""
import json, os, time, urllib.request, urllib.parse
def key():
    for l in open('E:/content-engine/keys/keys.env', encoding='utf-8-sig'):
        n, s, v = l.strip().removeprefix('export ').partition('=')
        if n.strip() == 'PIXABAY_API_KEY': return v.strip().strip('"\'')
Q = '''indian farmer;farmer india;india village;indian man;indian woman;india phone;pakistan;pakistani;pakistan village;indian student;india school;india people;bangladesh;farmer phone;farmer smartphone;farmer tablet;old man phone;man phone;woman phone;village phone;poor family;slum;africa student;african school;africa phone;nigeria;india street;india market;asian farmer;rice farmer;drone field;drone farmer;face recognition;voice assistant;self driving car;robot arm;robot vacuum;humanoid robot'''.split(';')
K = key(); f = 'who.json'; web = json.load(open(f)) if os.path.exists(f) else {}
for q in Q:
    if q in web: continue
    u = 'https://pixabay.com/api/videos/?' + urllib.parse.urlencode({'key': K, 'q': q, 'per_page': 40, 'safesearch': 'true', 'video_type': 'film'})
    try: j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'content-engine'}), timeout=30).read())
    except Exception as e: print('failed', q, type(e).__name__, getattr(e, 'code', '')); continue
    web[q] = {'total': j['total'], 'hits': j['hits']}; time.sleep(.3)
json.dump(web, open(f, 'w'))
def words(h): return h['tags'].lower().replace(',', ' ').split()
def ok(h, q): return not h.get('isAiGenerated') and all(any(t == w or t.rstrip('s') == w.rstrip('s') for t in words(h)) for w in q.split())
for q in Q:
    if q in web: print(f"{q:20} {sum(ok(h, q) for h in web[q]['hits']):3} of {len(web[q]['hits'])}", [h['id'] for h in web[q]['hits'] if ok(h, q)][:8])
