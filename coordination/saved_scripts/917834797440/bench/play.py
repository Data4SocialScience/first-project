"""Real Chrome, real clock: does each page video load, and does it carry sound at 20 s?"""
import sys,subprocess,time,re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
import threading
from vp.media.graphics import find_browser
S=Path(sys.argv[1]); D='E:/content-engine/coordination/roles/editing/blind_test/'; got=[]
class H(BaseHTTPRequestHandler):
    def do_POST(s): got.append(s.rfile.read(int(s.headers['Content-Length'])).decode()); s.send_response(200); s.send_header('Access-Control-Allow-Origin','*'); s.end_headers()
    def log_message(s,*a): pass
srv=HTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
h=Path(D+'index.html').read_text(encoding='utf-8').replace('<meta charset="utf-8">',f'<meta charset="utf-8"><base href="file:///{D}">',1)
h=h.replace('</html>','''<script>(async()=>{const r=[];for(const v of document.querySelectorAll('video')){await new Promise(q=>{if(v.readyState)q();v.onloadedmetadata=q;setTimeout(q,5000)});v.currentTime=20;const b=v.webkitAudioDecodedByteCount;try{await v.play();await new Promise(q=>setTimeout(q,1500))}catch(e){r.push(String(e))}r.push([decodeURI(v.src).split('/').pop(),v.duration,'at',v.currentTime.toFixed(1),'sound bytes',v.webkitAudioDecodedByteCount-b])}fetch('http://127.0.0.1:PORT',{method:'POST',body:JSON.stringify(r)})})()</script></html>'''.replace('PORT',str(srv.server_port)))
t=S/'bench'/'pagetest.html'; t.write_text(h,encoding='utf-8')
p=subprocess.Popen([str(find_browser()),'--headless=new','--mute-audio','--no-first-run',f'--user-data-dir={S/"bench"/"prof3"}','--autoplay-policy=no-user-gesture-required','--remote-debugging-port=0',t.as_uri()],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for _ in range(100):
    if got: break
    time.sleep(.5)
subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True); print(got or 'no answer')
