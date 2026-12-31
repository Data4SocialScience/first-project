import sys,re
t=open(sys.argv[1],encoding='utf-8').read(); parts=re.split(r'\n(?=[a-zA-Z0-9])',t)
print('\n'.join(p for p in parts if not re.match(r'(torch|torchvision|nvidia|triton|cuda|#|antlr)',p,re.I)))
