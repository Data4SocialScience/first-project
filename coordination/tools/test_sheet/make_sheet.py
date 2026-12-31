"""One standard test sheet for the owner (and, at large milestones, a professional video editor).

  uv run --no-project python E:/content-engine/coordination/tools/test_sheet/make_sheet.py sheet.json OUT.html

The page is one single file: pictures, films and sound are inside, nothing is sent anywhere. The answers are kept in
the browser and copied or saved as text at the end. `example.json` shows everything that is possible.

sheet.json:
  title, intro (two or three plain sentences), minutes (honest estimate), from (your role, e.g. "Editing")
  items: [{ "id": "P1", "title": "...",
            "words": "spoken words, optional", "words_en": "meaning in English, optional",
            "media": [{"label": "A", "file": "path from the folder of sheet.json"}],      one or more, mp4 jpg png mp3 wav
            "ask": [{"id": "better", "q": "Which one is better?", "type": "choice", "options": ["A", "B", "The same"]},
                    {"id": "score", "q": "Score", "type": "score"},                        1 to 10
                    {"id": "why", "q": "Why?", "type": "text"}] }]                          text is never a must
  overall: [questions like above for the end], optional

Blind test: label only A and B, mix them, keep the key outside the page. File names do not appear in it.
"""
import base64, hashlib, json, sys
from pathlib import Path

MIME = {'.mp4': 'video/mp4', '.webm': 'video/webm', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp',
        '.mp3': 'audio/mpeg', '.wav': 'audio/wav'}
MOST_MB = 60  # as a file on the disk; a browser gets slow above it


def stop(text: str) -> None:
    raise SystemExit('STOPPED: ' + text)


def check(questions: list, where: str) -> None:
    ids = [q['id'] for q in questions]
    if len(set(ids)) != len(ids): stop(f'{where}: two questions have the same id')
    for q in questions:
        if q['type'] not in ('choice', 'score', 'text'): stop(f'{where}: unknown type {q["type"]}')
        if q['type'] == 'choice' and len(q.get('options', [])) < 2: stop(f'{where}: a choice needs two or more options')


def main() -> None:
    if len(sys.argv) != 3: stop(__doc__)
    source, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    sheet = json.loads(source.read_text(encoding='utf-8'))
    ids = [i['id'] for i in sheet['items']]
    if not ids or len(set(ids)) != len(ids): stop('every item needs its own id')
    check(sheet.get('overall', []), 'overall')
    size = 0
    for item in sheet['items']:
        check(item['ask'], item['id'])
        for m in item.get('media', []):
            f = source.parent / m.pop('file')
            if not f.is_file(): stop(f'{item["id"]}: no file {f}')
            if f.suffix.lower() not in MIME: stop(f'{item["id"]}: {f.suffix} cannot be shown')
            raw = f.read_bytes(); size += len(raw) * 4 / 3
            m['kind'] = MIME[f.suffix.lower()].split('/')[0]
            m['src'] = f'data:{MIME[f.suffix.lower()]};base64,' + base64.b64encode(raw).decode()
    if size > MOST_MB * 1e6: stop(f'{size / 1e6:.0f} MB; make smaller copies (at most {MOST_MB} MB together), the same way for A and B')
    data = json.dumps(sheet, ensure_ascii=False)
    key = 'sheet-' + hashlib.sha256(data.encode()).hexdigest()[:12]
    page = (Path(__file__).parent / 'page.html').read_text(encoding='utf-8')
    page = page.replace('__KEY__', key).replace('__DATA__', data.replace('<', '\\u003c'))
    out.write_text(page, encoding='utf-8')
    print(f'{out}: {len(ids)} items, {out.stat().st_size / 1e6:.1f} MB')


main()
