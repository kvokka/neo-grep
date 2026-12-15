"""What else a result could show: the whole definition, or its neighbours by other rules. t3code, tuning half. From experiments/bench:
    mise x -- uv run --with numpy python ../031-accuracy-ties/context.py
"""
import math
import re

from lab import *  # noqa: F403

KIND=re.compile(r'^(function|class|interface|struct|enum|trait|type|module|const) (\S+)$')
def scope_run(chunks,c):
    """first,last chunk of the innermost scope of c, or c itself"""
    H=lambda i:[l for l in chunks[i][2].split('\n') if l]
    h=H(c); own=None
    if h and KIND.match(h[-1]): own=KIND.match(h[-1])[2]; h=h[:-1]
    n=len(chunks)
    # c opens a scope: the next chunk has one line more, with its name
    if own and c+1<n:
        x=H(c+1)
        if x[:len(h)]==h and len(x)>len(h) and own in x[len(h)] and not (KIND.match(x[len(h)]) and len(x)==len(h)+1 and not x[len(h)].startswith('class')):
            h=x[:len(h)+1]; last=c+1
            while last+1<n and H(last+1)[:len(h)]==h: last+=1
            return c,last
    if not h: return c,c
    a=b=c
    while b+1<n and H(b+1)[:len(h)]==h: b+=1
    while a>0 and H(a-1)[:len(h)]==h: a-=1
    if a>0:
        x=H(a-1)
        if x and KIND.match(x[-1]) and x[:-1]==h[:-1] and KIND.match(x[-1])[2] in h[-1]: a-=1
    return a,b
def window(chunks,c,cap):
    a=b=c; size=lambda a,b:chunks[b][1]-chunks[a][0]+1
    while True:
        o=[(size(x,y),x,y) for x,y in ((a-1,b),(a,b+1)) if x>=0 and y<len(chunks) and size(x,y)<=cap]
        if not o: return a,b
        _,a,b=min(o)
def apply(files,ranked,ext,k=10,top=99):
    out=[]
    for n,(p,c,v) in enumerate(ranked):
        ch=files[p][1]; a,b=ext(ch,c) if len(out)<top else (c,c)
        s,e=ch[a][0],ch[b][1]
        dup=next((o for o in out if o['path']==p and o['start_line']<=ch[c][0] and ch[c][1]<=o['end_line']),None)
        if dup: continue
        for o in out:   # never print a line twice
            if o['path']==p:
                if s<=o['end_line']<ch[c][0]: s=ch[a][0] if False else max(s,o['end_line']+1)
                if e>=o['start_line']>ch[c][1]: e=min(e,o['start_line']-1)
        out.append({'path':p,'start_line':s,'end_line':e})
        if len(out)==k: break
    return out
def scoped(cap):
    def f(ch,c):
        a,b=scope_run(ch,c)
        return (a,b) if ch[b][1]-ch[a][0]+1<=cap else (c,c)
    return f
V={'base':(lambda ch,c:(c,c),99)}
for cap in (30,40,60,80,120): V[f'scope{cap}']=(scoped(cap),99)
for cap in (60,120): V[f'scope{cap}-top1']=(scoped(cap),1); V[f'scope{cap}-top3']=(scoped(cap),3)
for cap in (15,20,25,30,40): V[f'win{cap}']=(lambda ch,c,cap=cap:window(ch,c,cap),99)
def ev(half):
    res={}
    for name,(ext,top) in V.items():
        rows=[]
        for repo,i,q in t3tasks(half):
            d=dump(repo); r=rank(d['files'],d['queries'][i],k=30)
            rows.append(t3.score(apply(d['files'],r,ext,top=top),q['relevant']))
        sem=defaultdict(list)
        for repo,i,t in tasks(half):
            d=dump(repo); r=rank(d['files'],d['queries'][i],k=30)
            sem[repo].append(bench.score_query(apply(d['files'],r,ext,top=top),t['targets'])[0])
        res[name]=rows
        print(f"{name:12} file {np.mean([r['file']['ndcg10'] for r in rows]):.4f} span {np.mean([r['span']['ndcg10'] for r in rows]):.4f} s1 {np.mean([r['span']['s1'] for r in rows]):.3f} r5 {np.mean([r['span']['r5'] for r in rows]):.3f} r100L {np.mean([r['span']['r100L'] for r in rows]):.3f} cov5 {np.mean([r['span']['cov5'] for r in rows]):.3f} lines5 {np.mean([r['lines5'] for r in rows]):.0f} semble {np.mean([np.mean(v) for v in sem.values()]):.4f}  d span {interval([a['span']['ndcg10']-b['span']['ndcg10'] for a,b in zip(rows,res['base'])])}")

def isdef(ch,c,defs):
    h=[l for l in ch[c][2].split('\n') if l]; m=h and KIND.match(h[-1])
    if not m: return False
    a,b=scope_run(ch,c); return a==b or a!=c   # whole
def apply2(files,ranked,q,cap,mode,k=10,skipdef=False):
    out=[]
    for n,(p,c,v) in enumerate(ranked):
        ch=files[p][1]; sc=dict((i,s) for i,s in q['files'][p][1])
        if any(o[0]==p and o[1]<=c<=o[2] for o in out): continue
        a=b=c; L=cap(len(out)) if callable(cap) else cap
        if not(skipdef and isdef(ch,c,files[p][2])):
          taken={i for o in out if o[0]==p for i in range(o[1],o[2]+1)}
          while True:
            o=[]
            for i,x,y in ((a-1,a-1,b),(b+1,a,b+1)):
                if not 0<=i<len(ch) or i in taken: continue
                size=ch[y][1]-ch[x][0]+1
                if size>L: continue
                if mode=='gap' and (ch[i][0]>ch[b][1]+3 and i>b): continue
                key={'small':(size,), 'next':(i<a,), 'prev':(i>a,), 'score':(-sc.get(i,0),size), 'header':(ch[i][2]!=ch[c][2],size)}[mode]
                if mode=='score+' and not sc.get(i): continue
                o.append((key,x,y))
            if not o: break
            _,a,b=min(o)
        out.append((p,a,b))
        if len(out)==k: break
    return [{'path':p,'start_line':files[p][1][a][0],'end_line':files[p][1][b][1]} for p,a,b in out]
V2={'base':dict(cap=0,mode='small')}
for m in ('small','next','prev','score','header'):
    for c in (15,20,25): V2[f'{m}{c}']=dict(cap=c,mode=m)
for c in (15,20,25,30): V2[f'score{c}-skipdef']=dict(cap=c,mode='score',skipdef=True)
V2['r30,20,20,0']=dict(cap=lambda n:[30,20,20,0,0][n] if n<5 else 0,mode='score')
V2['r40,20,10']=dict(cap=lambda n:[40,20,10,0,0][n] if n<5 else 0,mode='score')
V2['r30,30,30,0']=dict(cap=lambda n:30 if n<3 else 0,mode='score')
V2['r25x3']=dict(cap=lambda n:25 if n<3 else 0,mode='score')
V2['r20x3']=dict(cap=lambda n:20 if n<3 else 0,mode='score')
V2['r20x3,10']=dict(cap=lambda n:20 if n<3 else 10,mode='score')
V2['10']=dict(cap=10,mode='score')
def ev2(half,V2):
    res={}
    for name,a in V2.items():
        rows=[]
        for repo,i,q in t3tasks(half):
            d=dump(repo); dq=d['queries'][i]; r=rank(d['files'],dq,k=30)
            rows.append(t3.score(apply2(d['files'],r,dq,**a),q['relevant']))
        res[name]=rows
        m=lambda f:np.mean([f(r) for r in rows])
        cl=defaultdict(list)
        for (_,_,q),r in zip(t3tasks(half),rows): cl[q['class']].append(r['span']['ndcg10'])
        print(f"{name:18} file {m(lambda r:r['file']['ndcg10']):.4f} span {m(lambda r:r['span']['ndcg10']):.4f} s1 {m(lambda r:r['span']['s1']):.3f} r100L {m(lambda r:r['span']['r100L']):.3f} cov5 {m(lambda r:r['span']['cov5']):.3f} lines5 {m(lambda r:r['lines5']):.0f} d {interval([a['span']['ndcg10']-b['span']['ndcg10'] for a,b in zip(rows,res['base'])])} "+' '.join(f"{c[:4]}{c[-4:]} {np.mean(v):.3f}" for c,v in sorted(cl.items())))

if __name__ == '__main__':
    ev('dev')
    ev2('dev', V2)
    V={'base':dict(cap=0,mode='small')}
    for B in (20,30,40,50,60,80):
        for m in ('small','next','score','header'):
            V[f'{B}/rank {m}']=dict(cap=lambda n,B=B:B//(n+1),mode=m)
    for B in (30,40,50): V[f'{B}/sqrt']=dict(cap=lambda n,B=B:B/math.sqrt(n+1),mode='small')
    for B in (30,40): V[f'{B} top1']=dict(cap=lambda n,B=B:B if n<1 else 0,mode='small')
    ev2('dev',V)
