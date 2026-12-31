"""The answer the NEW question asks for, written by hand. Shots without a thing keep the trial's own idea."""
import json
r=json.load(open('E:/content-engine/runs/picture-trial-20261230/report.json',encoding='utf-8'))['ai']['metrics']['picture_direction']
things=[("a robot moves, looks around or meets people","robot"),("a robotic arm works by itself","robotic arm"),("lines of program code run over a screen","programming code"),("rows of computers with blinking lights in a data centre","server room"),("a phone on which somebody chats with an AI assistant","smartphone app"),("students or engineers build and test a robot","robotics"),("glowing computer chip or circuit","artificial intelligence"),("a developer in front of screens full of code","software developer")]
own={1:(1,"A robot looks at the viewer or meets a person.",["finance office"]),3:(6,"Students build and test a small robot.",["classroom computer","teacher laptop"]),
 5:(2,"A robotic arm works precisely in a laboratory or clinic.",["healthcare worker","clinic computer"]),8:(5,"A young professional chats with an AI assistant on a phone.",["office laptop"]),
 9:(8,"A developer works in front of screens full of code.",["computer screen"]),13:(3,"Lines of program code run over a screen.",["data analysis"]),
 14:(4,"Long rows of servers with blinking lights.",["computer screen"]),16:(1,"People meet a robot in a public place.",["community meeting"]),18:(7,"A glowing computer chip.",["doctor patient"])}
shots=[]
for k,i in r['ideas'].items():
    n=int(k[6:]); t,see,more=own.get(n,(0,i['see'],[s for s in i['searches'] if not s.startswith('ai ')]))
    shots.append({"id":k,"see":see,"wrong":i.get('wrong',''),"thing":t,"local":i.get('local',''),"searches":more})
json.dump({"world":r['world'],"anywhere":list(r.get('anywhere') or ["office worker","classroom"]),"subject":{"things":[{"name":a,"search":b} for a,b in things],"symbols":["ai brain","digital network"]},"shots":shots},open('editor.json','w',encoding='utf-8'),indent=1)
json.dump({"topic":"the impact of AI on society","audience":"Pakistan"},open('about.json','w'))
