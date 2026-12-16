"""Mark subtitle cut points inside long segments of a root text (subtitle-markers skill, step 2).

A segment runs from the previous ^id tag or heading to its ^id tag and may span lines. Segments over --max
non-space characters get ' ↩️' after the last word of each piece; pieces aim for --min..--max, cutting at
sentence ends, then ; : –, then commas / …pe…, never mid-word. Removing every ' ↩️' restores the input.
usage: split_root.py <root.md> <out.md> [--min 90] [--max 120]"""
import re,sys
sys.stdout.reconfigure(encoding='utf-8')
import argparse
ap=argparse.ArgumentParser(description="Insert ' ↩️' subtitle break markers into long segments of a root text.")
ap.add_argument('src'); ap.add_argument('dst')
ap.add_argument('--min',type=int,default=90,help='preferred minimum piece length, non-space characters (default 90)')
ap.add_argument('--max',type=int,default=120,help='hard maximum piece length, non-space characters (default 120)')
a=ap.parse_args()
MAX=a.max; MIN=a.min; MARK=' ↩️'
src,dst=a.src,a.dst
text=open(src,encoding='utf-8').read()
lines=text.split('\n')
FN=re.compile(r'\[\^[^\]]+\]')
SID=re.compile(r'\s*\^[A-Za-z0-9-]+\s*$')
def vis(s): return len(FN.sub('',s).replace(' ',''))
def brk_cost(prev,nxt):
    if not prev or not nxt: return None
    p=FN.sub('',prev)
    if re.match(r'^[–…\W]+$',nxt) or nxt.startswith('…'): return None
    if re.match(r'^\(\w+\)$',p): return None
    if re.search(r'[.?!]["’”]?(ti)?$',p) and not p.endswith('…'): return 0
    if p.endswith(';') or p.endswith(':') or p.endswith('ः'): return 2
    if p=='–' or p.endswith('–'): return 3
    if p.endswith(','): return 9
    if p.endswith('…'): return 7
    if p in('vā','ca','pi') : return 20
    return 40
out=list(lines); stats=[0,0]; chunks=[]
def process(idxs):
    # idxs: line indices of one segment (non-blank text lines)
    toks=[]   # (line, pos, token, eol)
    parts={}
    for li in idxs:
        l=lines[li]; m=SID.search(l)
        body,tail=(l[:m.start()],l[m.start():]) if m else (l.rstrip(' '),l[len(l.rstrip(' ')):])
        ts=body.split(' '); parts[li]=[ts,tail]
        for k,t in enumerate(ts): toks.append((li,k,t,k==len(ts)-1))
    n=len(toks); L=[vis(t[2]) for t in toks]
    if sum(L)<=MAX: chunks.append(sum(L)); return
    INF=1e9; best=[INF]*(n+1); back=[0]*(n+1); best[0]=0
    for j in range(1,n+1):
        ln=0
        for i in range(j-1,-1,-1):
            ln+=L[i]
            if ln>MAX and i<j-1: break
            if best[i]>=INF: continue
            if j<n:
                if toks[j-1][3]:
                    c=0 if re.search(r'[.?!…]\W*$',toks[j-1][2]) else 2
                else:
                    c=brk_cost(toks[j-1][2],toks[j][2])
                    if c is None: continue
            else: c=0
            cost=best[i]+4+c+(((MIN-ln)/10)**2*3 if ln<MIN else 0)
            if cost<best[j]: best[j]=cost; back[j]=i
    assert best[n]<INF, idxs
    j=n; cuts=[]
    while j>0: cuts.append(j); j=back[j]
    cuts=sorted(cuts); prev=0
    for c in cuts:
        chunks.append(sum(L[prev:c])); prev=c
        if c<n:
            li,k,_,_=toks[c-1]; parts[li][0][k]+=MARK; stats[1]+=1
    stats[0]+=1
    for li in idxs: out[li]=' '.join(parts[li][0])+parts[li][1]
infm=False; cur=[]
for idx,l in enumerate(lines):
    if idx==0 and l=='---': infm=True; continue
    if infm:
        if l=='---': infm=False
        continue
    if l.startswith('[^'):
        if cur: process(cur); cur=[]
        continue
    if l.startswith('#'):
        if cur: process(cur); cur=[]
        continue
    if not l.strip(): continue
    cur.append(idx)
    if SID.search(l): process(cur); cur=[]
if cur: process(cur)
res='\n'.join(out)
assert res.replace(MARK,'')==text
open(dst,'w',encoding='utf-8',newline='\n').write(res)
print('segments split',stats[0],'markers',stats[1],'chunks',len(chunks),'max',max(chunks),'avg',sum(chunks)/len(chunks))
print('<90:',sum(1 for c in chunks if c<90),'<60:',sum(1 for c in chunks if c<60),'>120:',sum(1 for c in chunks if c>120))
