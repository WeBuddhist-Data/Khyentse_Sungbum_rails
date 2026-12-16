"""Bengali profile of align_translation.py (same usage). Adds: anchor alignment (? / Āmantā↔হ্যাঁ / (Ka)↔(ক) /
hevaṃ vattabbe↔বলা যায় না), no cut after a «…বাদী :» speaker label, zero weight for [[[ … ]]] commentary prefaces
and leading paragraph numbers, Pāḷi «–» matching Bengali «;»."""
import re,sys,json
sys.stdout.reconfigure(encoding='utf-8')
MARK=' ↩️'; MK='↩️'
pi_path,tr_path,dst=sys.argv[1:4]
FN=re.compile(r'\[\^[^\]]+\]')
SID=re.compile(r'\s*\^([A-Za-z0-9-]+)\s*$')
EMB=re.compile(r'^!\[\[([^#\]]+)#\^([A-Za-z0-9-]+)\]\]\s*$')
def vis(s): return len(FN.sub('',s).replace(' ','').replace(MK,''))
def segs(lines,want_emb=False):
    infm=False; cur=[]; emb=[]
    for i,l in enumerate(lines):
        if i==0 and l=='---': infm=True; continue
        if infm:
            if l=='---': infm=False
            continue
        m=EMB.match(l)
        if m: emb.append(m.group(2)); continue
        if l.startswith('[^') or l.startswith('![[') or not l.strip(): continue
        if l.startswith('#'): cur=[]; emb=[]; continue
        cur.append(i)
        m=SID.search(l)
        if m: yield (m.group(1),cur,emb) if want_emb else (m.group(1),cur); cur=[]; emb=[]
NUM=re.compile(r'^[\[(]?[\d০-৯๐-๙០-៩]+[\].)]?$|^\(.{1,3}\)$|^\[.{1,4}\]$')
def btype(tok,eol):
    t=FN.sub('',tok)
    if t.endswith('ฯลฯ') or t.endswith('។ល។') or re.search(r'(…|\.\.\.)$',t): return 'E'
    if re.search(r'([.?!]["’”»\')]*(ti)?|[।॥။។៕])$',t): return 'S'
    if t.endswith(';') or t.endswith(':') or t.endswith('ः') or t.endswith('៖'): return ';'
    if t=='–' or t.endswith('–') or t.endswith('—') or t=='-': return 'D'
    if t.endswith(',') or t.endswith('၊'): return ','
    if eol: return 'L'
    return 'W'
PA=[re.compile(r'\?'),re.compile(r'Āmantā'),re.compile(r'\((?:Ka|Kha|Ga|Gha)\)',re.I),re.compile(r'hevaṃ vattabb')]
BA=[re.compile(r'\?'),re.compile(r'হ্যাঁ'),re.compile(r'\((?:ক|খ|গ|ঘ)\)'),re.compile(r'বলা যায় না')]
NA=len(PA); AW=20
SPK=re.compile(r'বাদী:?$')
def acount(txt,pats): return [len(p.findall(txt)) for p in pats]
P=open(pi_path,encoding='utf-8').read().split('\n')
pinfo={}
for sid,idxs in segs(P):
    txt=' '.join(SID.sub('',P[i]) if i==idxs[-1] else P[i] for i in idxs)
    toks=txt.split(' '); chunks=[];cur=[];types=[]
    for t in toks:
        if t==MK: chunks.append(cur); types.append(btype(cur[-1],False)); cur=[]
        else: cur.append(t)
    chunks.append(cur)
    endt=btype(SID.sub('',P[idxs[-1]]).rstrip().split(' ')[-1],True)
    pinfo[sid]=([sum(vis(t) for t in c) for c in chunks],types,endt,[acount(' '.join(c),PA) for c in chunks])
T=open(tr_path,encoding='utf-8').read()
TL=T.split('\n'); out=list(TL)
NOSTART={'ๆ','ฯ','។','៕','៖','ៗ','।'}
STOP=set('''the a an of to and or in on at by for with from as is are that which who its their this these not no nor both either neither into one being
và của là các những sự được một không trong với cho có
และ หรือ กับ ของ ใน ที่ แห่ง ซึ่ง
និង ឬ នៃ ក្នុង ដែល ជា
ও এবং বা যে
හා හෝ ද'''.split())
def bcost(tok,nxt,eol):
    t=FN.sub('',tok)
    if t=='' : return None
    if NUM.match(t): return None
    if eol: return 0 if btype(tok,True) in 'SE' else 2
    if not nxt or re.match(r'^[–—…\W]+$',nxt) or nxt.startswith('...') or nxt.startswith('…'): return None
    if nxt=='បេ' or nxt=='។ល។': return None
    if nxt in NOSTART or re.match(r'^[,.;:!?।॥။၊)»”’ๆฯ។៕៖ៗ]',nxt): return None
    b=btype(tok,False)
    if re.match(r'^[\d০-৯๐-๙០-៩]+[).,។:;]*$',nxt): return 45
    return {'S':0,';':2,'D':3,'E':4,',':6}.get(b, 40 if t.lower() in STOP else 25)
units=[];empty=[];short=[];missing=[];nonseg=[]
for sid,idxs,emb in segs(TL,True):
    cover=emb if emb else [sid]
    if sid not in cover: cover=cover+[sid]  # safety
    L=[];types=[];bad=False;AC=[]
    for j,c in enumerate(cover):
        if c not in pinfo: nonseg.append((sid,c)); continue
        Lc,tc,endt,ac=pinfo[c]
        if L: types.append(prev_end)
        L+=Lc; types+=tc; prev_end=endt; AC+=ac
    if not L: missing.append(sid); continue
    k=len(L)-1
    tot=sum(L); fr=[];acc=0
    for x in L[:-1]: acc+=x; fr.append(acc/tot)
    toks=[];parts={}
    for li in idxs:
        l=TL[li]; m=SID.search(l)
        body,tail=(l[:m.start()],l[m.start():]) if m else (l.rstrip(' '),l[len(l.rstrip(' ')):])
        ts=body.split(' '); parts[li]=[ts,tail]
        for j,t in enumerate(ts): toks.append((li,j,t,j==len(ts)-1))
    units.append((sid,cover,k))
    if k==0: continue
    if sum(vis(t[2]) for t in toks if t[2]!='-')==0: empty.append(sid); units[-1]=(sid,cover,0); continue
    n=len(toks); Lt=[vis(t[2]) for t in toks]
    # translator's commentary prefaces [[[ ... ]]] (bn-5): zero weight, no cuts inside, no anchors
    masked=[False]*n; i0=None
    for g,t in enumerate(toks):
        if t[2].startswith('[[[') and i0 is None: i0=g
        if t[2].endswith(']]]'):
            st=i0 if i0 is not None else next(h for h in range(g+1) if toks[h][0]==t[0])
            for h in range(st,g+1): masked[h]=True
            i0=None
    for g in range(n):
        if masked[g]: Lt[g]=0
    first=next((g for g in range(n) if not masked[g]),0)
    if NUM.match(FN.sub('',toks[first][2])) and n>first+1: Lt[first]=0  # leading paragraph number
    tt=sum(Lt) or 1
    # anchors: cumulative pali counts per boundary, bengali counts per token
    ptot=[sum(a[x] for a in AC) for x in range(NA)]
    pcum=[];accv=[0]*NA
    for a in AC[:-1]:
        accv=[accv[x]+a[x] for x in range(NA)]; pcum.append(accv)
    utxt='';tend=[]
    for g,t in enumerate(toks): utxt+=(' ' if utxt else '')+('#'*len(t[2]) if masked[g] else t[2]); tend.append(len(utxt))
    bpos=[[m.end() for m in BA[x].finditer(utxt)] for x in range(NA)]
    active=[x for x in range(NA) if ptot[x]>0 and ptot[x]==len(bpos[x])]
    import bisect
    def bcnt(g): return [bisect.bisect_right(bpos[x],tend[g]) for x in range(NA)]
    cum=[];a=0
    for x in Lt: a+=x; cum.append(a/tt)
    depth=[];dd=0
    for t in toks:
        dd=max(0,dd+t[2].count('(')-t[2].count(')')); depth.append(dd)
    cand=[]
    for g in range(n-1):
        c=bcost(toks[g][2],toks[g+1][2],toks[g][3])
        tg=FN.sub('',toks[g][2])
        if masked[g] and not tg.endswith(']]]'): c=None
        if tg==':' and g>0 and SPK.search(FN.sub('',toks[g-1][2])): c=None  # dangling speaker label
        if tg.endswith(':') and SPK.search(tg): c=None
        if c is not None and depth[g]>0: c+=30
        if c is not None: cand.append((g,c,btype(toks[g][2],toks[g][3]),bcnt(g)))
    if len(cand)<k: short.append((sid,k,len(cand))); units[-1]=(sid,cover,-k); continue
    INF=1e18; m_=len(cand)
    def cost(r,ci):
        g,c,bt,bc=cand[ci]; d=(cum[g]-fr[r])*100
        match=(-12 if bt in 'SDE;' else -4) if (bt==types[r] or (bt=='L' and types[r]=='S') or (types[r]=='D' and FN.sub('',toks[g][2]).endswith(';'))) else 0
        an=sum(abs(pcum[r][x]-bc[x]) for x in active)*AW
        return d*d*0.15+c+match+an
    prev=[cost(0,ci) for ci in range(m_)]; bks=[]
    for r in range(1,k):
        cur=[INF]*m_; bk=[-1]*m_; best=INF; bi=-1
        for ci in range(m_):
            if ci>0 and prev[ci-1]<best: best=prev[ci-1]; bi=ci-1
            if bi>=0: cur[ci]=best+cost(r,ci); bk[ci]=bi
        bks.append(bk); prev=cur
    ci=min(range(m_),key=lambda c:prev[c]); sel=[cand[ci][0]]
    for r in range(k-2,-1,-1): ci=bks[r][ci]; sel.append(cand[ci][0])
    for g in sel:
        li,j,_,_=toks[g]; parts[li][0][j]+=MARK
    for li in idxs: out[li]=' '.join(parts[li][0])+parts[li][1]
res='\n'.join(out)
assert res.replace(MARK,'')==T
RL=res.split('\n')
exp={s:abs(k) if k>0 else 0 for s,c,k in units}
bad=[]
for s,ix,e in segs(RL,True):
    cnt=' '.join(RL[i] for i in ix).count(MK)
    if s in exp and cnt!=exp[s] : bad.append(s)
assert sum(1 for _ in segs(RL))==sum(1 for _ in segs(TL))
open(dst,'w',encoding='utf-8',newline='\n').write(res)
st=dict(units=len(units),merged=sum(1 for u in units if len(u[1])>1),split=sum(1 for u in units if u[2]>0),markers=res.count(MK),short=len(short),nonseg=len(nonseg),missing=len(missing),empty=len(empty),bad=len(bad))
print(json.dumps(dict(file=tr_path,stats=st,short=[x[0] for x in short],short_detail=short[:40],nonseg=nonseg[:20],missing=missing[:20],bad=bad[:10]),ensure_ascii=False))
