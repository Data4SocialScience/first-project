"""Makes picture_trial.html: one page for the owner from the free proof. Pictures inside the file."""
import base64
from pathlib import Path
H = Path(__file__).parent
img = lambda n: f'<img alt="{n}" src="data:image/jpeg;base64,{base64.b64encode((H / f"{n}.jpg").read_bytes()).decode()}">'
(H / 'picture_trial.html').write_text(f'''<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Picture trial: old and new pictures</title>
<style>body{{font:17px/1.5 "Segoe UI",sans-serif;max-width:1200px;margin:32px auto;padding:0 20px;color:#111;background:#fff}}h1{{font-size:28px;margin:0 0 8px}}
h2{{font-size:20px;margin:32px 0 6px}}img{{width:100%;height:auto;border:1px solid #ddd}}p,li{{max-width:75ch}}</style>
<h1>Does the film show its subject?</h1>
<p>You said that pictures of artificial intelligence were missing in the first test video. Below are the old and the new pictures.
<b>In this free test Claude judged the pictures. In a real video the picture model does it, and that is not tested yet.</b></p>
<h2>1. The impact of AI on society: old and new</h2>
<p>The subject is seen in 9 of 18 shots. Before, it was 1 of 18.</p>{img('ai')}
<h2>2. How bees make honey</h2><p>New topic, so there are no old pictures. The subject is seen in 7 of 8 shots.</p>{img('bees')}
<h2>3. Why prices rise</h2><p>New topic, so there are no old pictures. The subject is seen in 5 of 8 shots.</p>{img('prices')}
<h2>The paid trial</h2>
<ul><li><b>What it shows:</b> whether the real picture model finds pictures as fitting as these by itself, for these three topics.</li>
<li><b>What it does not show:</b> how a finished video looks and sounds, or how well it works for other topics.</li>
<li><b>Cost:</b> about 18 cents expected. It stops by itself before it passes 25 cents.</li>
<li><b>Only pictures:</b> no voice, no presenter, no video is made. The searches at Pixabay are free (at most 150).</li></ul></html>''', encoding='utf-8')
