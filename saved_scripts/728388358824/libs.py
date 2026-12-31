import sys,pathlib; sys.argv=[sys.argv[0],sys.argv[1]]
src=open('needed.py').read().split('for p in pathlib')[0]; exec(src)
root=pathlib.Path(sys.argv[1]); have={p.name for p in root.rglob('*.so*')}
import re,collections; miss=collections.defaultdict(set)
ok=re.compile(r'(libc|libm|libdl|librt|libpthread|libstdc\+\+|libgcc_s|ld-linux-x86-64|libutil|libz|libresolv|libcrypt|libnsl)\.so')
for p in root.rglob('*.so*'):
    for n in needed(p) or []:
        if n not in have and not ok.match(n): miss[n].add(str(p.relative_to(root)).split('\\')[0])
print(root.name,{k:sorted(v) for k,v in miss.items()})
