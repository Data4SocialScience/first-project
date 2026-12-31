"""plan.py <scratch> <look> <seconds> <dir>: does the film show at every frame what the plan says? Pictures compared by content."""
import sys,subprocess,hashlib
S=sys.argv[1]; D=sys.argv[4]; sys.path.insert(0,S+'/fast'); from prof import *
st=states(); first=round(st[0][0]*30); film=[l.split(',')[-1].strip() for l in subprocess.run(['ffmpeg','-v','error','-i',f'{S}/fast/{D}/text_layer_0.mov','-pix_fmt','rgba','-f','framemd5','-'],capture_output=True,text=True).stdout.splitlines() if l[0]!='#']
n=len(film); at={}
for t,c in st: at[min(first+n-1,max(first,round(t*30)))-first]=c
want=[];cur=None
for i in range(n): cur=at.get(i,cur); want.append(cur)
pic={};bad=0
import collections
votes=collections.defaultdict(collections.Counter)
for w_,f in zip(want,film): votes[w_][f]+=1
pic={k:v.most_common(1)[0][0] for k,v in votes.items()}
print(D,n,'frames,',len(pic),'pictures; frames that do not show the planned picture:',sum(pic[a]!=b for a,b in zip(want,film)))
