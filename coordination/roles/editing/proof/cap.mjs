import {spawn} from "node:child_process";import fs from "node:fs";
const D=process.cwd().replace(/\\/g,"/");
const p=spawn("C:/Program Files/Google/Chrome/Application/chrome.exe",["--headless=new","--remote-debugging-port=9333","--user-data-dir="+D+"/prof","--hide-scrollbars","--allow-file-access-from-files","about:blank"],{stdio:"ignore"});
let v;for(let i=0;i<60;i++){try{v=await(await fetch("http://127.0.0.1:9333/json")).json();if(v.length)break}catch{}await new Promise(r=>setTimeout(r,200))}
const ws=new WebSocket(v.find(x=>x.type=="page").webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
let id=0;const pend={};ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id)pend[m.id](m)};
const s=(method,params={})=>new Promise(r=>{const i=++id;pend[i]=r;ws.send(JSON.stringify({id:i,method,params}))});
await s("Page.enable");await s("Emulation.setDeviceMetricsOverride",{width:1080,height:1920,deviceScaleFactor:1,mobile:false});
await s("Emulation.setDefaultBackgroundColorOverride",{color:{r:0,g:0,b:0,a:0}});
await s("Page.navigate",{url:"file:///"+D+"/cap.html"});await new Promise(r=>setTimeout(r,800));await s("Runtime.evaluate",{expression:"document.fonts.ready.then(()=>1)",awaitPromise:true});
fs.mkdirSync("fr",{recursive:true});const N=60,t0=Date.now();
for(let f=0;f<N;f++){await s("Runtime.evaluate",{expression:`seek(${f/30})`});const r=await s("Page.captureScreenshot",{format:"png",optimizeForSpeed:true});fs.writeFileSync(`fr/${String(f).padStart(4,"0")}.png`,Buffer.from(r.result.data,"base64"))}
console.log("ms per frame",(Date.now()-t0)/N);await s("Browser.close");p.kill();process.exit(0);
