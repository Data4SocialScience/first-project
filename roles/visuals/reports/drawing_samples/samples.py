"""Three samples: our own drawing over a real clip. Stills only, nothing paid, no search.

    samples.py pages     writes 1.html 2.html 3.html (to look at in a browser)
    samples.py draw      draws 1.jpg 2.jpg 3.jpg with Editing's drawing code. Start through pc_turn.py.
    samples.py versions  1 and 2 for the test sheet, wide and upright, with and without the drawing, both with the
                         captions of our program; number 1 wide also as a film. Into versions/. Through pc_turn.py.

Every word in a drawing comes from the sentence or the topic. What the sentence does not say
(which cure it was) is only shown as grey lines, never made up. All stays above the captions (y 720).
"""
import base64, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent; CODE = Path('E:/content-engine/work/visuals-next')
sys.path.insert(0, str(CODE / 'src'))
from vp.media import graphics as g  # noqa: E402
FONTS = CODE / 'config' / 'fonts'
pic = lambda n: 'data:image/jpeg;base64,' + base64.b64encode((HERE / 'src' / f'{n}.jpg').read_bytes()).decode()

CSS = '''<style>
.s{position:absolute;inset:0;color:#fff;font-weight:700}
.phone{position:absolute;width:520px;height:930px;top:28px;right:60px;transform:scale(.735);transform-origin:100% 0;background:#0b0d12;border-radius:64px;padding:26px 22px;box-shadow:0 24px 80px #000b}
.screen{position:absolute;inset:26px 22px;border-radius:44px;background:#eef1f5;overflow:hidden;color:#17202b}
.top{background:RED;color:#fff;height:128px;text-align:center;font-size:46px;line-height:112px}
.b{position:absolute;border-radius:34px;box-shadow:0 5px 16px #0003}
.out{background:#d9f2c9}.in{background:#fff}
.line{height:17px;border-radius:9px;background:#c3cad4;margin:20px 0}
.grid{display:grid;grid-template-columns:repeat(20,1fr);gap:11px 13px;direction:ltr}
.grid i{height:50px;border-radius:8px;border:4px solid #ffffff70;position:relative}
.grid i.y{background:YELLOW;border-color:YELLOW}
.grid i.y:after{content:"";position:absolute;inset:5px 4px 11px;background:#0b0d12;border-radius:3px}
.plate{position:absolute;background:#0b0d12e0;border-radius:44px}
.say{position:absolute;border-radius:54px;box-shadow:0 14px 44px #0009;padding:16px 58px 34px;font-size:66px;line-height:2;white-space:nowrap}
.say:after{content:"";position:absolute;bottom:-34px;border:36px solid transparent;border-bottom-width:0}
.q{background:#fff;color:#17202b}.q:after{display:none}
.a1{background:RED;color:#fff}.a1:after{border-top-color:RED;left:70px}
.dots{display:inline-flex;gap:14px;margin-right:34px;vertical-align:middle}.dots i{width:22px;height:22px;border-radius:50%;background:#fff}
</style>'''.replace('RED', g.RED).replace('YELLOW', g.YELLOW)

def farmer(at=9.0, place=''):
    out = lambda start, long=.35: 1 - (1 - max(0.0, min(1.0, (at - start) / long))) ** 3
    slide, photo, cure = out(.35, .5), out(1.1), out(2.7)
    lines = [out(2.9 + n * .25) for n in range(3)]
    return f'''<div class="s ur"><div style="position:absolute;inset:0;transform:translateX({(1 - slide) * 620:.0f}px)"><div class="phone" style="{place}"><div class="screen"><div class="top">مصنوعی ذہانت</div>
<div class="b out" style="right:22px;top:158px;width:400px;padding:14px;opacity:{photo:.3f};transform:translateY({(1 - photo) * 60:.0f}px)"><img src="{pic(73634)}" style="width:372px;height:232px;object-fit:cover;border-radius:24px;display:block">
<div style="font-size:42px;line-height:2.1;text-align:center">آم کے پودے بیمار ہیں</div></div>
<div class="b in" style="left:22px;top:540px;width:400px;padding:4px 30px 20px;opacity:{cure:.3f};transform:translateY({(1 - cure) * 60:.0f}px)"><div style="font-size:48px;line-height:2;color:{g.RED}">علاج</div>
<div class="line" style="width:{lines[0] * 100:.0f}%"></div><div class="line" style="width:{lines[1] * 100:.0f}%"></div><div class="line" style="width:{lines[2] * 62:.0f}%"></div></div></div></div></div></div>'''

def row(top, name, count):
    cells = ''.join(f'<i class="{"y" if n < count else ""}"></i>' for n in range(100))
    return f'''<div style="position:absolute;top:{top}px;right:70px;width:270px;text-align:center"><div style="font-size:74px;line-height:1.9">{name}</div></div>
<div style="position:absolute;top:{top + 20}px;right:360px;width:270px;text-align:center;font:700 200px/1.1 latin;color:{g.YELLOW}">{count}</div>
<div class="grid" style="position:absolute;top:{top}px;left:70px;width:880px">{cells}</div>'''

def phones():
    return f'''<div class="s ur"><div class="plate" style="left:130px;right:130px;top:24px;height:900px;transform:scale(.765);transform-origin:50% 0">
<div style="text-align:center;font-size:58px;line-height:2;margin-top:34px">سو میں سے کتنوں کے پاس موبائل ہے</div>
{row(205, 'مرد', 93)}{row(550, 'عورتیں', 68)}</div></div>'''

def phones_tall():
    def block(top, name, count):
        cells = ''.join(f'<i class="{"y" if n < count else ""}"></i>' for n in range(100))
        return f'''<div style="position:absolute;top:{top}px;left:50px;right:50px;height:112px;font-size:64px;line-height:1.7">{name}<span style="position:absolute;left:0;top:0;font:700 104px/1 latin;color:{g.YELLOW}">{count}</span></div>
<style>.low i{{height:42px!important}}</style><div class="grid low" style="position:absolute;top:{top + 124}px;left:50px;right:50px;gap:8px 9px">{cells}</div>'''
    return f'''<div class="s ur"><div class="plate" style="left:50px;right:50px;top:10px;height:940px">
<div style="text-align:center;font-size:52px;line-height:2;margin-top:26px">سو میں سے کتنوں کے پاس موبائل ہے</div>{block(142, 'مرد', 93)}{block(540, 'عورتیں', 68)}</div></div>'''

def home():
    return '''<div class="s ur"><div class="say q" style="right:50px;top:40px;font-size:43px;border-radius:40px;padding:8px 44px 20px">آپ کے گھر میں یہ کس کس تک پہنچتی ہے؟</div>
<div class="say a1" style="right:50px;top:205px;font-size:56px;padding:8px 50px 26px;border-radius:44px">مصنوعی ذہانت<span class="dots"><i></i><i></i><i></i></span></div></div>'''

SAMPLES = {1: (243809, farmer), 2: (147122, phones), 3: (95393, home)}
if sys.argv[1:] == ['pages']:
    faces = ''.join(f"@font-face{{font-family:{f};src:url('data:font/ttf;base64,{base64.b64encode((FONTS / file).read_bytes()).decode()}');font-weight:{w}}}" for f, (file, w) in g._FONTS.items())
    css = g._CSS.replace('RED', g.RED).replace('YELLOW', g.YELLOW)
    for n, (clip, draw) in SAMPLES.items():
        (HERE / f'{n}.html').write_text(f'<!doctype html><meta charset=utf-8><style>{faces}{css}html{{zoom:.5}}</style>{CSS}<div class="cell" style="left:0;top:0;width:1920px;height:1080px"><img src="{pic(clip)}" style="position:absolute;inset:0;width:1920px;height:1080px">{draw()}</div>', encoding='utf-8')
elif sys.argv[1:] == ['draw']:
    import cv2, numpy as np
    with tempfile.TemporaryDirectory(prefix='samples_', ignore_cleanup_errors=True) as folder:
        for n, (clip, draw) in SAMPLES.items():
            sheet = g._draw_sheet(g.find_browser(), [CSS + draw()], g._Box(0, 0, 1920, 1080), 1.0, FONTS, Path(folder), f's{n}')
            top = cv2.imdecode(np.fromfile(sheet, np.uint8), cv2.IMREAD_UNCHANGED)[:1080, :1920]
            under = cv2.imread(str(HERE / 'src' / f'{clip}.jpg')).astype(np.float32); a = top[:, :, 3:].astype(np.float32) / 255
            cv2.imwrite(str(HERE / f'{n}.jpg'), (top[:, :, :3] * a + under * (1 - a)).astype(np.uint8), [1, 90]); print(n, float(a.mean()))
elif sys.argv[1:] == ['versions']:
    import subprocess
    import cv2, numpy as np
    from vp.domain.timeline import CaptionClip
    out = HERE / 'versions'; out.mkdir(exist_ok=True); FROM, LONG, FPS = 12.2, 4.5, 30
    def caption(text, start, end): return CaptionClip(**(CAPTION | {'text': text, 'timeline_start_s': start, 'timeline_end_s': end}))
    CAPTION = {'clip_id': 'c', 'track_id': 'captions', 'language': 'ur', 'animation': 'box_word', 'words': ()}
    SAID = [('اس نے فون سے تصویر بھیجی،', 0.0, 2.1), ('اور ایک ایپ نے علاج بتا دیا۔', 2.1, LONG)]
    HAVE = 'مگر عورتوں میں صرف اڑسٹھ کے پاس۔'
    def paste(under, sheet, box):
        top = cv2.imdecode(np.fromfile(sheet, np.uint8), cv2.IMREAD_UNCHANGED)[:box.h, :box.w]; a = top[:, :, 3:].astype(np.float32) / 255
        part = under[box.y:box.y + box.h, box.x:box.x + box.w]; part[:] = top[:, :, :3] * a + part * (1 - a)
    with tempfile.TemporaryDirectory(prefix='samples_', ignore_cleanup_errors=True) as folder:
        work = Path(folder); browser = g.find_browser(); clip = str(HERE / 'src' / '243809.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '16.4', '-i', clip, '-frames:v', '1', str(work / 'f.png')], check=True)
        still = {1: cv2.imread(str(work / 'f.png')), 2: cv2.imread(str(HERE / 'src' / '147122.jpg'))}
        TALL = 'top:8px;right:32px;transform:scale(.8)'; CROP = {1: 60, 2: 656}
        for name, n, tall, draw in (('1_tall', 1, True, farmer(place=TALL)), ('2_wide', 2, False, phones()), ('2_tall', 2, True, phones_tall())):
            text, cap = (g._TEXT_TALL, g._Box(0, 1160, 1080, 520)) if tall else (g._TEXT_WIDE, g._Box(0, 720, 1920, 320))
            states = g._caption_states(caption(SAID[1][0] if n == 1 else HAVE, 0, 2), tall)
            pics = [g._draw_sheet(browser, [CSS + draw], text, 1.0, FONTS, work, name), g._draw_sheet(browser, [states[-3][1]], cap, 1.0, FONTS, work, name + 'c')]
            picture = still[n]
            if tall: picture = cv2.resize(picture[:, CROP[n]:CROP[n] + 608], (1080, 1920), interpolation=cv2.INTER_CUBIC)
            for kind in ('clip', 'drawing'):
                under = picture.astype(np.float32).copy()
                if kind == 'drawing': paste(under, pics[0], text)
                paste(under, pics[1], cap); small = cv2.resize(under.astype(np.uint8), None, fx=2 / 3, fy=2 / 3, interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(out / f'{name}_{kind}.jpg'), small, [1, 88])
        frames = [(n / FPS, CSS + farmer(n / FPS)) for n in range(round(LONG * FPS))]
        phone = g._film(frames, LONG, g._TEXT_WIDE, 1.0, FPS, browser, FONTS, work, 'phone')
        words = g._film([s for c in SAID for s in g._caption_states(caption(*c), False)], LONG, g._Box(0, 720, 1920, 320), 1.0, FPS, browser, FONTS, work, 'words')
        for kind, layers in (('clip', [words]), ('drawing', [phone, words])):
            chain = '[0:v]null[v0];' + ''.join(f'[v{i}][{i + 1}:v]overlay={l.x}:{l.y}:eof_action=repeat[v{i + 1}];' for i, l in enumerate(layers)) + f'[v{len(layers)}]scale=1280:-2[v]'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(FROM), '-t', str(LONG), '-i', clip, *[x for l in layers for x in ('-i', str(l.path))], '-filter_complex', chain, '-map', '[v]', '-an', '-t', str(LONG), '-c:v', 'libx264', '-crf', '23', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out / f'1_wide_{kind}.mp4')], check=True)
        for t in (0.6, 1.8, 3.9): subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', str(out / '1_wide_drawing.mp4'), '-frames:v', '1', str(out / f'look_{t}.jpg')], check=True)
    print('done', *sorted(f'{p.name} {p.stat().st_size // 1000}k' for p in out.iterdir()))
else: sys.exit(__doc__)
