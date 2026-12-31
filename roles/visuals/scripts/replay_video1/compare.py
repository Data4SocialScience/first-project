"""Did two replays ask the same, load the same and choose the same?   compare.py one.json four.json"""
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
for name in ('clips', 'checks', 'questions', 'files', 'booked', 'exact', 'states', 'failure'): print(f'{name:10}', 'same' if a[name] == b[name] else 'DIFFERENT')
print('seconds', a['seconds'], '->', b['seconds'])
