import sys,struct,pathlib
def needed(p):
    b=pathlib.Path(p).read_bytes()
    if b[:4]!=b'\x7fELF': return None
    off=struct.unpack_from('<Q',b,40)[0]; es,n,_=struct.unpack_from('<HHH',b,58)
    secs=[struct.unpack_from('<IIQQQQIIQQ',b,off+i*es) for i in range(n)]
    for s in secs:
        if s[1]==6:
            st=secs[s[6]]; r=[]
            for i in range(s[5]//16):
                t,v=struct.unpack_from('<qQ',b,s[4]+16*i)
                if t==1: e=b.index(b'\0',st[4]+v); r.append(b[st[4]+v:e].decode())
            return r
for p in pathlib.Path(sys.argv[1]).rglob('*.so*'): print(p.name, needed(p))
