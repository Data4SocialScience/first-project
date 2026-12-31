import re,sys
p=sys.argv[1]+'/docs/PROGRESS.md'; s=open(p,encoding='utf-8',newline='').read()
n=len(re.findall('^<<<<<<<',s,re.M)); assert n==1,n
s=re.sub(r'<<<<<<< [^\n]*\n(.*?)=======\r?\n(.*?)>>>>>>> [^\n]*\n',r'\1\2',s,flags=re.S)
assert '<<<<' not in s and '>>>>' not in s
open(p,'w',encoding='utf-8',newline='').write(s)
