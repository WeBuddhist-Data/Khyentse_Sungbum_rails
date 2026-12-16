"""Print units side by side: each Pāḷi piece (all segments a unit covers) next to its translation piece.
usage: python3 -I side_by_side.py <marked-root.md> <marked-translation.md> <id> [<id> …]   (W=width env var)"""
import re,sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parent))
from verify_lib import units
MK='↩️'; SID=re.compile(r'\s*\^([A-Za-z0-9-]+)\s*$')
pi,tr=sys.argv[1:3]; ids=sys.argv[3:]
P=open(pi,encoding='utf-8').read().split('\n'); T=open(tr,encoding='utf-8').read().split('\n')
pt={s:' '.join(SID.sub('',P[i]) for i in ix) for s,ix,_ in units(P)}
tu={s:(' ⏎ '.join(SID.sub('',T[i]) for i in ix),emb) for s,ix,emb in units(T)}
W=int(__import__('os').environ.get('W','160'))
for i in ids:
    txt,emb=tu[i]; cover=emb or [i]
    pp=[]
    for c in cover: pp+= [x.strip() for x in pt[c].split(' '+MK)]
    tp=[x.strip() for x in txt.split(' '+MK)]
    print(f'===== {i} cover={cover} pi={len(pp)} tr={len(tp)}')
    for j in range(max(len(pp),len(tp))):
        print(f' P{j}: {pp[j][:W] if j<len(pp) else ""}')
        print(f' T{j}: {tp[j][:W] if j<len(tp) else ""}')
